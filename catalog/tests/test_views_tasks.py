import datetime

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from catalog.models import Activity, Attachment, Task, Worker
from catalog.tests.factories import LabelFactory, TaskFactory, WorkerFactory

pytestmark = pytest.mark.django_db
HTMX = {"HTTP_HX_REQUEST": "true"}


def form_data(**overrides):
    data = {
        "name": "Ship it",
        "description": "",
        "status": Task.Status.TODO,
        "priority": Task.Priority.HIGH,
        "deadline": (timezone.localdate() + datetime.timedelta(days=3)).isoformat(),
    }
    data.update(overrides)
    return data


def test_pages_require_login(client):
    task = TaskFactory()
    for url in (reverse("tasks"), reverse("task_detail", args=[task.pk]), reverse("add_task")):
        response = client.get(url)
        assert response.status_code == 302
        assert response.url.startswith(reverse("login"))


class TestTaskList:
    def test_filters_combine(self, client_logged, worker):
        label = LabelFactory(name="api")
        match = TaskFactory(name="Fix API", status=Task.Status.IN_PROGRESS, labels=[label])
        match.assignees.add(worker)
        TaskFactory(name="Fix API docs", status=Task.Status.DONE, labels=[label])
        TaskFactory(name="Other", status=Task.Status.IN_PROGRESS)

        response = client_logged.get(
            reverse("tasks"),
            {"q": "api", "status": ["in_progress", "todo"], "label": label.pk, "mine": "true"},
        )

        assert list(response.context["tasks"]) == [match]
        assert response.context["active_filters"] == 3

    def test_due_filters(self, client_logged):
        today = timezone.localdate()
        overdue = TaskFactory(deadline=today - datetime.timedelta(days=1))
        TaskFactory(deadline=today - datetime.timedelta(days=1), status=Task.Status.DONE)
        due_today = TaskFactory(deadline=today)
        in_five = TaskFactory(deadline=today + datetime.timedelta(days=5))
        TaskFactory(deadline=today + datetime.timedelta(days=20))

        def names(due):
            response = client_logged.get(reverse("tasks"), {"due": due})
            return set(response.context["tasks"])

        assert names("overdue") == {overdue}
        assert names("today") == {due_today}
        assert names("week") == {due_today, in_five}
        assert len(names("month")) == 3

    def test_default_order_puts_done_tasks_last(self, client_logged):
        done = TaskFactory(status=Task.Status.DONE, deadline="2020-01-01")
        todo = TaskFactory(deadline="2030-01-01")

        response = client_logged.get(reverse("tasks"))

        assert list(response.context["tasks"]) == [todo, done]

    def test_htmx_returns_only_the_results(self, client_logged):
        TaskFactory(name="Visible")

        response = client_logged.get(reverse("tasks"), {"q": "vis"}, **HTMX)

        assert response.templates[0].name == "tasks/_task_results.html"
        assert b"<html" not in response.content
        assert b"Visible" in response.content

    def test_empty_states(self, client_logged):
        assert b"No tasks yet" in client_logged.get(reverse("tasks")).content
        response = client_logged.get(reverse("tasks"), {"q": "nothing"})
        assert b"No tasks match" in response.content

    def test_pagination_keeps_filters(self, client_logged):
        TaskFactory.create_batch(25, name="Bulk")

        response = client_logged.get(reverse("tasks"), {"q": "Bulk"})

        assert b"?q=Bulk&amp;page=2" in response.content

    def test_legacy_url_redirects(self, client_logged):
        response = client_logged.get("/tasks-list/?q=x")
        assert response.status_code == 301
        assert response.url == "/tasks/?q=x"


class TestCreateAndEdit:
    def test_lead_creates_a_task_in_own_project(self, client, team_setup):
        client.force_login(team_setup["lead"])
        project = team_setup["project"]

        response = client.post(
            reverse("add_task"),
            form_data(project=project.pk, assignees=[team_setup["member"].pk]),
        )

        task = Task.objects.get()
        assert response.status_code == 302
        assert response.url == task.get_absolute_url()
        assert task.created_by == team_setup["lead"]
        assert task.activities.filter(verb=Activity.Verb.CREATED).exists()

    def test_create_form_prefills_project_and_status(self, client, team_setup):
        client.force_login(team_setup["member"])
        project = team_setup["project"]

        response = client.get(reverse("add_task"), {"project": project.pk, "status": "review"})

        assert response.context["form"].initial["project"] == project
        assert response.context["form"].initial["status"] == "review"

    def test_member_cannot_add_to_another_teams_project(self, client, team_setup):
        from catalog.tests.factories import ProjectFactory

        client.force_login(team_setup["member"])
        foreign = ProjectFactory(name="Foreign")

        response = client.post(reverse("add_task"), form_data(project=foreign.pk))

        assert response.status_code == 200
        assert "project" in response.context["form"].errors
        assert not Task.objects.exists()

    def test_member_without_team_cannot_open_the_form(self, client_logged):
        assert client_logged.get(reverse("add_task")).status_code == 403

    def test_edit_requires_permission(self, client, team_setup):
        task = TaskFactory(project=team_setup["project"])
        outsider = WorkerFactory(username="outsider")
        client.force_login(outsider)

        assert client.get(reverse("task_edit", args=[task.pk])).status_code == 403

    def test_assignee_edits_and_change_is_logged(self, client, team_setup):
        member = team_setup["member"]
        task = TaskFactory(project=team_setup["project"], assignees=[member], name="Old")
        client.force_login(member)

        response = client.post(
            reverse("task_edit", args=[task.pk]),
            form_data(name="New", project=task.project_id, assignees=[member.pk]),
        )

        assert response.status_code == 302
        assert task.activities.get().changes["name"] == ["Old", "New"]

    def test_delete(self, client, team_setup):
        task = TaskFactory(project=team_setup["project"])
        client.force_login(team_setup["member"])
        assert client.post(reverse("task_delete", args=[task.pk])).status_code == 403

        client.force_login(team_setup["lead"])
        assert client.get(reverse("task_delete", args=[task.pk])).status_code == 200
        response = client.post(reverse("task_delete", args=[task.pk]))
        assert response.status_code == 302
        assert not Task.objects.exists()


class TestDetail:
    def test_shows_history_and_buttons_by_permission(self, client, team_setup):
        task = TaskFactory(project=team_setup["project"])
        Activity.objects.create(task=task, actor=team_setup["lead"], verb="created")
        client.force_login(team_setup["member"])

        response = client.get(task.get_absolute_url())

        assert b"created the task" in response.content
        assert response.context["can_edit"] is False
        assert reverse("task_edit", args=[task.pk]).encode() not in response.content

    def test_htmx_comment_returns_the_comment_list(self, client_logged):
        task = TaskFactory()

        response = client_logged.post(task.get_absolute_url(), {"text": "Hi there"}, **HTMX)

        assert response.status_code == 200
        assert b"Hi there" in response.content
        assert response["HX-Trigger"] == "activity-changed"
        assert task.activities.get().verb == Activity.Verb.COMMENTED

    def test_htmx_invalid_comment_shows_error(self, client_logged):
        task = TaskFactory()

        response = client_logged.post(task.get_absolute_url(), {"text": ""}, **HTMX)

        assert b"This field is required" in response.content

    def test_activity_partial(self, client_logged, worker):
        task = TaskFactory()
        Activity.objects.create(
            task=task, actor=worker, verb="updated", changes={"status": ["To do", "Done"]}
        )

        response = client_logged.get(reverse("task_activity", args=[task.pk]))

        assert "status: To do → Done" in response.content.decode()


class TestAttachments:
    def upload(self, client, task, name="spec.pdf", content=b"%PDF", **extra):
        return client.post(
            reverse("attachment_upload", args=[task.pk]),
            {"file": SimpleUploadedFile(name, content)},
            **extra,
        )

    def test_upload_download_delete(self, client_logged, media):
        task = TaskFactory()

        response = self.upload(client_logged, task, **HTMX)
        assert response.status_code == 200
        assert b"spec.pdf" in response.content
        attachment = Attachment.objects.get()

        download = client_logged.get(reverse("attachment_download", args=[attachment.pk]))
        assert download.status_code == 200
        assert b"".join(download.streaming_content) == b"%PDF"
        assert "attachment" in download["Content-Disposition"]

        response = client_logged.post(reverse("attachment_delete", args=[attachment.pk]), **HTMX)
        assert response.status_code == 200
        assert not Attachment.objects.exists()

    def test_rejects_disallowed_type_and_size(self, client_logged, media, settings):
        task = TaskFactory()
        response = self.upload(client_logged, task, name="run.exe", **HTMX)
        assert b"not allowed" in response.content

        settings.ATTACHMENT_MAX_BYTES = 3
        response = self.upload(client_logged, task, content=b"1234")
        assert response.status_code == 302
        assert not Attachment.objects.exists()

    def test_plain_post_redirects(self, client_logged, media):
        task = TaskFactory()
        response = self.upload(client_logged, task)
        assert response.status_code == 302
        attachment = Attachment.objects.get()
        response = client_logged.post(reverse("attachment_delete", args=[attachment.pk]))
        assert response.status_code == 302

    def test_download_requires_login(self, client, media):
        task = TaskFactory()
        attachment = Attachment.objects.create(
            task=task, file=SimpleUploadedFile("a.txt", b"x"), name="a.txt", size=1
        )
        response = client.get(reverse("attachment_download", args=[attachment.pk]))
        assert response.status_code == 302

    def test_only_uploader_or_lead_deletes(self, client, media, team_setup):
        task = TaskFactory(project=team_setup["project"])
        owner = WorkerFactory(username="owner")
        attachment = Attachment.objects.create(
            task=task,
            file=SimpleUploadedFile("a.txt", b"x"),
            name="a.txt",
            size=1,
            uploaded_by=owner,
        )
        client.force_login(team_setup["member"])
        url = reverse("attachment_delete", args=[attachment.pk])
        assert client.post(url).status_code == 403
        client.force_login(team_setup["lead"])
        assert client.post(url).status_code == 302


def test_admin_role_is_enough_for_everything(client):
    admin = WorkerFactory(role=Worker.Role.ADMIN)
    task = TaskFactory()
    client.force_login(admin)
    assert client.get(reverse("task_edit", args=[task.pk])).status_code == 200
    assert client.get(reverse("task_delete", args=[task.pk])).status_code == 200
