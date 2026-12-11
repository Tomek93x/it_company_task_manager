import pytest
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from catalog.models import Activity, Project, Task, Worker
from catalog.tests.factories import (
    LabelFactory,
    ProjectFactory,
    TaskFactory,
    TeamFactory,
    WorkerFactory,
)
from notifications.models import Notification

pytestmark = pytest.mark.django_db


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def as_user(api):
    def login(user):
        api.force_authenticate(user)
        return api

    return login


class TestAuth:
    def test_anonymous_is_rejected(self, api):
        assert api.get("/api/tasks/").status_code == 401

    def test_token_flow(self, api):
        WorkerFactory(username="ola", password="Secret123x")

        response = api.post("/api/auth/token/", {"username": "ola", "password": "Secret123x"})
        token = response.json()["token"]
        api.credentials(HTTP_AUTHORIZATION=f"Token {token}")

        assert api.get("/api/me/").json()["username"] == "ola"
        assert Token.objects.filter(key=token).exists()

    def test_bad_credentials(self, api):
        assert api.post("/api/auth/token/", {"username": "x", "password": "y"}).status_code == 400

    def test_docs_and_schema(self, client, worker):
        client.force_login(worker)
        assert client.get(reverse("swagger-ui")).status_code == 200
        assert client.get(reverse("redoc")).status_code == 200
        schema = client.get(reverse("schema"), {"format": "json"}).json()
        assert "/api/tasks/{id}/move/" in schema["paths"]


class TestTasks:
    def test_list_filters_and_pagination(self, as_user, worker):
        api = as_user(worker)
        TaskFactory(name="Fix login", status="review", assignees=[worker])
        TaskFactory(name="Docs", status="done")

        data = api.get("/api/tasks/", {"q": "login", "status": "review", "mine": "true"}).json()

        assert data["count"] == 1
        task = data["results"][0]
        assert task["name"] == "Fix login"
        assert task["assignees"][0]["username"] == worker.username
        assert task["url"] == f"/tasks/{task['id']}/"

    def test_member_creates_task_in_team_project(self, as_user, team_setup):
        api = as_user(team_setup["member"])
        label = LabelFactory()

        response = api.post(
            "/api/tasks/",
            {
                "name": "API task",
                "deadline": "2030-01-01",
                "project": team_setup["project"].pk,
                "priority": 4,
                "assignee_ids": [team_setup["lead"].pk],
                "label_ids": [label.pk],
            },
            format="json",
        )

        assert response.status_code == 201, response.json()
        task = Task.objects.get(name="API task")
        assert task.created_by == team_setup["member"]
        assert list(task.labels.all()) == [label]
        assert task.activities.get().verb == Activity.Verb.CREATED
        assert Notification.objects.get().recipient == team_setup["lead"]

    def test_member_cannot_create_without_project_or_in_foreign_one(self, as_user, team_setup):
        api = as_user(team_setup["member"])
        data = {"name": "x", "deadline": "2030-01-01"}
        assert api.post("/api/tasks/", data, format="json").status_code == 400
        foreign = ProjectFactory(name="Foreign")
        response = api.post("/api/tasks/", {**data, "project": foreign.pk}, format="json")
        assert "project" in response.json()

    def test_update_logs_changes_and_respects_permissions(self, as_user, team_setup):
        member = team_setup["member"]
        task = TaskFactory(project=team_setup["project"], name="Old")
        url = f"/api/tasks/{task.pk}/"

        assert as_user(member).patch(url, {"name": "New"}, format="json").status_code == 403

        task.assignees.add(member)
        response = as_user(member).patch(url, {"name": "New"}, format="json")
        assert response.status_code == 200
        assert task.activities.get().changes == {"name": ["Old", "New"]}

    def test_delete_only_for_leads(self, as_user, team_setup):
        task = TaskFactory(project=team_setup["project"], assignees=[team_setup["member"]])
        url = f"/api/tasks/{task.pk}/"
        assert as_user(team_setup["member"]).delete(url).status_code == 403
        assert as_user(team_setup["lead"]).delete(url).status_code == 204

    def test_move_to_position(self, as_user, worker):
        top = TaskFactory(status="review", board_order=1)
        task = TaskFactory(assignees=[worker])

        response = as_user(worker).post(
            f"/api/tasks/{task.pk}/move/", {"status": "review", "position": 0}, format="json"
        )

        assert response.json()["status"] == "review"
        top.refresh_from_db()
        task.refresh_from_db()
        assert (task.board_order, top.board_order) == (1, 2)

    def test_move_validation_and_permission(self, as_user, worker):
        task = TaskFactory()
        api = as_user(worker)
        assert api.post(f"/api/tasks/{task.pk}/move/", {"status": "done"}).status_code == 403
        task.assignees.add(worker)
        assert api.post(f"/api/tasks/{task.pk}/move/", {"status": "nope"}).status_code == 400

    def test_comments_and_activity(self, as_user, worker):
        task = TaskFactory()  # anyone may comment
        api = as_user(worker)

        response = api.post(f"/api/tasks/{task.pk}/comments/", {"text": "Hello"})
        assert response.status_code == 201
        assert api.get(f"/api/tasks/{task.pk}/comments/").json()[0]["text"] == "Hello"
        assert api.post(f"/api/tasks/{task.pk}/comments/", {"text": ""}).status_code == 400
        assert api.get(f"/api/tasks/{task.pk}/activity/").json()[0]["verb"] == "commented"


class TestProjectsTeamsPeople:
    def test_projects_with_progress(self, as_user, worker):
        project = ProjectFactory()
        TaskFactory(project=project, status="done")
        TaskFactory(project=project)

        result = as_user(worker).get("/api/projects/").json()["results"][0]

        assert (result["task_total"], result["task_done"], result["progress"]) == (2, 1, 50)

    def test_project_permissions(self, as_user, team_setup):
        data = {"name": "Zeus", "team": team_setup["team"].pk, "status": "active"}
        assert as_user(team_setup["member"]).post("/api/projects/", data).status_code == 403

        lead = as_user(team_setup["lead"])
        assert lead.post("/api/projects/", data).status_code == 201
        other = TeamFactory(name="Other")
        response = lead.post("/api/projects/", {**data, "name": "Hera", "team": other.pk})
        assert "team" in response.json()

        url = f"/api/projects/{Project.objects.get(name='Zeus').pk}/"
        response = lead.patch(url, {"start_date": "2030-02-01", "deadline": "2030-01-01"})
        assert "deadline" in response.json()
        assert lead.delete(url).status_code == 403

    def test_admin_manages_teams_and_labels(self, as_user, worker):
        admin = WorkerFactory(role=Worker.Role.ADMIN)
        assert as_user(worker).post("/api/labels/", {"name": "x"}).status_code == 403
        assert as_user(admin).post("/api/labels/", {"name": "x", "color": "red"}).status_code == 201
        response = as_user(admin).post("/api/teams/", {"name": "Ops", "leader_id": worker.pk})
        assert response.json()["leader"]["username"] == worker.username
        assert as_user(worker).get("/api/teams/").json()["count"] == 1

    def test_read_only_lists(self, as_user, worker):
        api = as_user(worker)
        assert api.get("/api/workers/", {"search": worker.username}).json()["count"] == 1
        assert api.get("/api/task-types/").status_code == 200
        assert api.post("/api/workers/", {}).status_code == 405


class TestNotifications:
    def test_own_notifications_only(self, as_user, worker):
        mine = Notification.objects.create(recipient=worker, kind="assigned", message="a")
        other = Notification.objects.create(recipient=WorkerFactory(), kind="assigned", message="b")
        api = as_user(worker)

        assert [n["id"] for n in api.get("/api/notifications/").json()["results"]] == [mine.pk]
        assert api.post(f"/api/notifications/{other.pk}/read/").status_code == 404
        assert api.post(f"/api/notifications/{mine.pk}/read/").json()["is_read"] is True
        assert api.get("/api/notifications/", {"unread": "1"}).json()["count"] == 0

    def test_read_all(self, as_user, worker):
        Notification.objects.create(recipient=worker, kind="assigned", message="a")
        assert as_user(worker).post("/api/notifications/read-all/").json() == {"updated": 1}


def test_api_task_list_has_constant_queries(as_user, worker, django_assert_max_num_queries):
    for _ in range(15):
        TaskFactory(assignees=WorkerFactory.create_batch(2), labels=[LabelFactory()],
                    project=ProjectFactory())  # fmt: skip
    api = as_user(worker)
    with django_assert_max_num_queries(8):
        assert api.get("/api/tasks/").status_code == 200
