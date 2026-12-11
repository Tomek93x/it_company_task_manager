"""N+1 guards: a page must run the same number of queries for 1 and many rows."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from catalog.tests.factories import TaskCommentFactory, TaskFactory, WorkerFactory

pytestmark = pytest.mark.django_db


def count_queries(client, url):
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200
    return len(ctx.captured_queries)


def assert_constant_queries(client, url, make_rows):
    make_rows(1)
    few = count_queries(client, url)
    make_rows(15)
    many = count_queries(client, url)
    assert many == few, f"{url}: {few} queries for 1 row, {many} for 16 (N+1)"


@pytest.fixture
def admin_client(client):
    admin = WorkerFactory(username="boss", is_staff=True, is_superuser=True)
    client.force_login(admin)
    return client


def make_tasks(n):
    for _ in range(n):
        TaskFactory(assignees=WorkerFactory.create_batch(2))


def test_dashboard(admin_client):
    assert_constant_queries(admin_client, reverse("home"), make_tasks)


def test_task_list(admin_client):
    assert_constant_queries(admin_client, reverse("tasks"), make_tasks)


def test_task_detail_comments(admin_client):
    task = TaskFactory(assignees=WorkerFactory.create_batch(2))
    url = reverse("task_detail", args=[task.pk])
    assert_constant_queries(
        admin_client, url, lambda n: TaskCommentFactory.create_batch(n, task=task)
    )


def test_task_list_with_labels_and_comments(admin_client):
    from catalog.tests.factories import LabelFactory, ProjectFactory

    def rows(n):
        for _ in range(n):
            task = TaskFactory(
                project=ProjectFactory(),
                assignees=WorkerFactory.create_batch(2),
                labels=LabelFactory.create_batch(2),
            )
            TaskCommentFactory(task=task)

    assert_constant_queries(admin_client, reverse("tasks"), rows)


def test_task_detail_history_and_files(admin_client, settings, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from catalog.models import Activity, Attachment

    settings.MEDIA_ROOT = tmp_path
    task = TaskFactory()

    def rows(n):
        for i in range(n):
            person = WorkerFactory()
            Activity.objects.create(task=task, actor=person, verb="updated")
            Attachment.objects.create(
                task=task,
                file=SimpleUploadedFile(f"f{i}.txt", b"x"),
                name="f.txt",
                size=1,
                uploaded_by=person,
            )

    assert_constant_queries(admin_client, reverse("task_detail", args=[task.pk]), rows)


def test_projects_teams_and_people(admin_client):
    from catalog.tests.factories import ProjectFactory, TeamFactory

    def rows(n):
        for _ in range(n):
            team = TeamFactory(leader=WorkerFactory())
            WorkerFactory.create_batch(2, team=team)
            project = ProjectFactory(team=team)
            TaskFactory(project=project, assignees=[team.leader])

    for name in ("projects", "teams", "workers"):
        assert_constant_queries(admin_client, reverse(name), rows)


def test_project_and_team_detail(admin_client):
    from catalog.tests.factories import ProjectFactory, TeamFactory

    team = TeamFactory()
    project = ProjectFactory(team=team)

    def rows(n):
        for _ in range(n):
            person = WorkerFactory(team=team)
            TaskFactory(project=project, assignees=[person])

    assert_constant_queries(admin_client, project.get_absolute_url(), rows)
    assert_constant_queries(admin_client, team.get_absolute_url(), rows)


def test_board(admin_client):
    from catalog.tests.factories import LabelFactory, ProjectFactory

    def rows(n):
        for i in range(n):
            TaskFactory(
                status=["todo", "in_progress", "review", "done"][i % 4],
                project=ProjectFactory(),
                assignees=WorkerFactory.create_batch(2),
                labels=[LabelFactory()],
            )

    assert_constant_queries(admin_client, reverse("board"), rows)


def test_notifications_bell_and_list(client):
    from notifications.models import Notification

    user = WorkerFactory(username="reader")
    client.force_login(user)

    def rows(n):
        for _ in range(n):
            Notification.objects.create(
                recipient=user,
                actor=WorkerFactory(),
                kind="assigned",
                message="m",
                task=TaskFactory(),
            )

    assert_constant_queries(client, reverse("notifications"), rows)
    assert_constant_queries(client, reverse("notifications_bell"), rows)
