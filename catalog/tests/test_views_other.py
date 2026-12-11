import pytest
from django.urls import reverse

from catalog.models import Label, Position, Project, Task, TaskType, Team, Worker
from catalog.tests.factories import ProjectFactory, TaskFactory, TeamFactory, WorkerFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client(client):
    client.force_login(WorkerFactory(username="admin", role=Worker.Role.ADMIN))
    return client


class TestProjects:
    def test_list_with_progress_and_status_filter(self, client_logged):
        project = ProjectFactory(name="Apollo")
        TaskFactory(project=project, status=Task.Status.DONE)
        TaskFactory(project=project, deadline="2020-01-01")
        ProjectFactory(name="Old", status=Project.Status.COMPLETED)

        response = client_logged.get(reverse("projects"), {"status": "active"})

        [listed] = response.context["projects"]
        assert listed == project
        assert (listed.task_total, listed.task_done, listed.task_overdue) == (2, 1, 1)
        assert b"50%" in response.content

    def test_detail(self, client, team_setup):
        TaskFactory(project=team_setup["project"], name="Open one")
        client.force_login(team_setup["member"])

        response = client.get(team_setup["project"].get_absolute_url())

        assert b"Open one" in response.content
        assert response.context["can_add_task"] is True
        assert response.context["can_edit"] is False

    def test_lead_creates_project_only_for_own_team(self, client, team_setup):
        other = TeamFactory(name="Other")
        client.force_login(team_setup["lead"])
        url = reverse("project_create")

        response = client.post(url, {"name": "Gemini", "team": other.pk, "status": "active"})
        assert "team" in response.context["form"].errors

        response = client.post(
            url, {"name": "Gemini", "team": team_setup["team"].pk, "status": "active"}
        )
        assert response.status_code == 302
        assert Project.objects.filter(name="Gemini").exists()

    def test_deadline_before_start_is_rejected(self, admin_client):
        response = admin_client.post(
            reverse("project_create"),
            {"name": "X", "status": "active", "start_date": "2030-02-01", "deadline": "2030-01-01"},
        )
        assert "deadline" in response.context["form"].errors

    def test_member_cannot_create_or_edit(self, client, team_setup):
        client.force_login(team_setup["member"])
        assert client.get(reverse("project_create")).status_code == 403
        edit = reverse("project_edit", args=[team_setup["project"].pk])
        assert client.get(edit).status_code == 403
        client.force_login(team_setup["lead"])
        assert (
            client.post(
                edit, {"name": "Renamed", "team": team_setup["team"].pk, "status": "on_hold"}
            ).status_code
            == 302
        )


class TestTeams:
    def test_list_and_detail(self, client, team_setup):
        TaskFactory(project=team_setup["project"], assignees=[team_setup["member"]])
        client.force_login(team_setup["member"])

        response = client.get(reverse("teams"))
        [team] = response.context["teams"]
        assert (team.project_count, team.open_tasks) == (1, 1)

        response = client.get(team.get_absolute_url())
        member = next(m for m in response.context["members"] if m == team_setup["member"])
        assert member.open_tasks == 1

    def test_admin_creates_team_and_sets_members(self, admin_client):
        lead = WorkerFactory(username="newlead")
        dev = WorkerFactory(username="dev")

        response = admin_client.post(
            reverse("team_create"),
            {"name": "Data", "description": "", "leader": lead.pk, "members": [dev.pk]},
        )

        team = Team.objects.get(name="Data")
        assert response.status_code == 302
        assert set(team.members.all()) == {lead, dev}
        lead.refresh_from_db()
        assert lead.role == Worker.Role.LEAD

    def test_editing_removes_members(self, admin_client, team_setup):
        team = team_setup["team"]
        admin_client.post(
            reverse("team_edit", args=[team.pk]),
            {"name": team.name, "description": "", "leader": team_setup["lead"].pk, "members": []},
        )
        team_setup["member"].refresh_from_db()
        assert team_setup["member"].team is None
        assert admin_client.get(reverse("team_edit", args=[team.pk])).status_code == 200

    def test_only_admin_manages_teams(self, client, team_setup):
        client.force_login(team_setup["lead"])
        assert client.get(reverse("team_create")).status_code == 403


class TestPeopleAndSettings:
    def test_directory_search_and_profile(self, client_logged):
        dev = WorkerFactory(first_name="Zofia", last_name="Nowak")
        TaskFactory(assignees=[dev])
        TaskFactory(assignees=[dev], status=Task.Status.DONE)

        response = client_logged.get(reverse("workers"), {"q": "zofia"})
        assert [w.open_tasks for w in response.context["workers"]] == [1]

        response = client_logged.get(dev.get_absolute_url())
        assert len(response.context["open_tasks"]) == 1
        assert len(response.context["done_tasks"]) == 1

    def test_admin_adds_and_edits_worker(self, admin_client):
        response = admin_client.post(
            reverse("add_worker"),
            {
                "username": "nina",
                "first_name": "Nina",
                "last_name": "K",
                "email": "n@example.com",
                "password": "Str0ngPassw0rd",
            },
        )
        nina = Worker.objects.get(username="nina")
        assert response.url == nina.get_absolute_url()
        assert nina.role == Worker.Role.MEMBER

        response = admin_client.post(
            reverse("worker_edit", args=[nina.pk]),
            {"first_name": "Nina", "last_name": "K", "email": "n@example.com", "role": "lead"},
        )
        nina.refresh_from_db()
        assert nina.role == Worker.Role.LEAD

    def test_settings_dictionaries(self, admin_client):
        assert admin_client.get(reverse("settings")).status_code == 200
        admin_client.post(reverse("add_position"), {"name": "SRE"})
        admin_client.post(reverse("add_task_type"), {"name": "Spike"})
        admin_client.post(reverse("add_label"), {"name": "infra", "color": "green"})
        assert Position.objects.filter(name="SRE").exists()
        assert TaskType.objects.filter(name="Spike").exists()
        assert Label.objects.get(name="infra").color == "green"

    def test_settings_admin_only(self, client_logged):
        assert client_logged.get(reverse("settings")).status_code == 403

    @pytest.mark.parametrize(
        ("old", "new"),
        [
            ("/add-task/", "/tasks/new/"),
            ("/add-worker/", "/people/new/"),
            ("/add-position/", "/settings/positions/new/"),
            ("/add-task-type/", "/settings/task-types/new/"),
        ],
    )
    def test_old_addresses_redirect(self, client_logged, old, new):
        response = client_logged.get(old)
        assert (response.status_code, response.url) == (301, new)


def test_home_lists_my_open_tasks(client_logged, worker):
    TaskFactory(name="Mine", assignees=[worker])
    TaskFactory(name="Mine done", assignees=[worker], status=Task.Status.DONE)
    TaskFactory(name="Not mine")

    response = client_logged.get(reverse("home"))

    assert [t.name for t in response.context["my_tasks"]] == ["Mine"]


def test_error_pages_render(client_logged, settings):
    settings.DEBUG = False
    response = client_logged.get("/does-not-exist/")
    assert response.status_code == 404
    assert b"This page does not exist" in response.content


def test_login_page(client):
    response = client.get(reverse("login"))
    assert b"Welcome back" in response.content
    response = client.post(reverse("login"), {"username": "x", "password": "y"})
    assert b"Invalid username or password" in response.content
