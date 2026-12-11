import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from catalog import services
from catalog.models import Task
from catalog.tests.factories import TaskFactory, WorkerFactory
from notifications import tasks
from notifications.models import Notification
from notifications.services import notify

pytestmark = pytest.mark.django_db


def test_notify_skips_the_actor_and_inactive_people(worker):
    other = WorkerFactory()
    inactive = WorkerFactory(is_active=False)

    notify([worker, other, inactive, None], "assigned", "Hi", actor=worker)

    assert list(Notification.objects.values_list("recipient", flat=True)) == [other.pk]


def test_assignment_comment_and_move_notify_followers(worker):
    author = WorkerFactory(username="author")
    dev = WorkerFactory(username="dev")
    task = TaskFactory(created_by=author, assignees=[dev], name="API")

    services._on_assigned(task, author, {dev})
    services.add_comment(task, dev, "Started")
    services.move_task(task, Task.Status.REVIEW, [task.pk], actor=dev)

    messages = list(
        Notification.objects.order_by("pk").values_list("recipient__username", "kind", "message")
    )
    assert messages == [
        ("dev", "assigned", "Alex? assigned you to “API”".replace("Alex?", str(author))),
        ("author", "comment", f"{dev} commented on “API”"),
        ("author", "status", f"{dev} moved “API” to Review"),
    ]


def test_deadline_reminders_are_sent_once(worker):
    today = timezone.localdate()
    due = TaskFactory(deadline=today, assignees=[worker], name="Due")
    tomorrow = TaskFactory(deadline=today + datetime.timedelta(days=1), assignees=[worker])
    late = TaskFactory(deadline=today - datetime.timedelta(days=3), assignees=[worker])
    TaskFactory(deadline=today, assignees=[worker], status=Task.Status.DONE)
    TaskFactory(deadline=today + datetime.timedelta(days=5), assignees=[worker])

    assert tasks.send_deadline_reminders() == 3
    assert tasks.send_deadline_reminders() == 0  # hourly job: no duplicates

    kinds = dict(Notification.objects.values_list("task_id", "kind"))
    assert kinds == {due.pk: "due_soon", tomorrow.pk: "due_soon", late.pk: "overdue"}
    assert Notification.objects.get(task=due).message == "“Due” is due today"

    # A new deadline is a new reminder.
    Task.objects.filter(pk=due.pk).update(deadline=today + datetime.timedelta(days=1))
    assert tasks.send_deadline_reminders() == 1


def test_purge_removes_only_old_read_notifications(worker):
    old = timezone.now() - datetime.timedelta(days=40)
    Notification.objects.create(
        recipient=worker, kind="assigned", message="a", read_at=old, created_at=old
    )
    Notification.objects.create(recipient=worker, kind="assigned", message="b", created_at=old)
    Notification.objects.create(recipient=worker, kind="assigned", message="c", read_at=old)

    assert tasks.purge_old_notifications() == 1
    assert Notification.objects.count() == 2


def test_reset_demo_data(settings):
    settings.DEMO_ENABLED = False
    assert tasks.reset_demo_data() is False
    settings.DEMO_ENABLED = True
    assert tasks.reset_demo_data.delay().get() is True  # eager in tests
    assert Task.objects.exists()


def test_beat_schedule_lists_the_jobs(settings):
    from it_company_task_manager.celery import app

    names = {entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
    assert "notifications.tasks.send_deadline_reminders" in names
    app.loader.import_default_modules()
    assert "notifications.tasks.send_deadline_reminders" in app.tasks


class TestViews:
    def make(self, user, **kwargs):
        task = kwargs.pop("task", None) or TaskFactory()
        return Notification.objects.create(
            recipient=user, kind="assigned", message="You got a task", task=task, **kwargs
        )

    def test_bell_shows_unread_count(self, client_logged, worker):
        self.make(worker)
        self.make(worker, read_at=timezone.now())
        self.make(WorkerFactory())

        response = client_logged.get(reverse("notifications_bell"))

        assert response.context["unread"] == 1
        assert len(response.context["latest"]) == 2
        assert b"1 unread" in response.content

    def test_bell_for_anonymous(self, client):
        assert client.get(reverse("notifications_bell")).context["unread"] == 0

    def test_open_marks_read_and_redirects(self, client_logged, worker):
        notification = self.make(worker)

        response = client_logged.get(reverse("notification_open", args=[notification.pk]))

        assert response.url == notification.task.get_absolute_url()
        notification.refresh_from_db()
        assert notification.is_read

    def test_cannot_open_someone_elses(self, client_logged):
        other = self.make(WorkerFactory())
        assert client_logged.get(reverse("notification_open", args=[other.pk])).status_code == 404

    def test_open_without_task_goes_to_the_list(self, client_logged, worker):
        notification = Notification.objects.create(recipient=worker, kind="assigned", message="x")
        response = client_logged.get(reverse("notification_open", args=[notification.pk]))
        assert response.url == reverse("notifications")

    def test_list_and_read_all(self, client_logged, worker):
        self.make(worker)
        self.make(worker, read_at=timezone.now())

        response = client_logged.get(reverse("notifications"), {"unread": 1})
        assert len(response.context["notifications"]) == 1

        response = client_logged.post(
            reverse("notifications_read_all"), {"next": "https://evil.example.com/"}
        )
        assert response.url == reverse("notifications")
        assert not Notification.objects.filter(read_at__isnull=True).exists()

    def test_read_all_over_htmx_returns_the_bell(self, client_logged, worker):
        self.make(worker)
        response = client_logged.post(reverse("notifications_read_all"), HTTP_HX_REQUEST="true")
        assert response.context["unread"] == 0

    def test_empty_list(self, client_logged):
        assert b"No notifications" in client_logged.get(reverse("notifications")).content
