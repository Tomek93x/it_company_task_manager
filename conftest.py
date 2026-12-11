import pytest

from catalog.tests.factories import WorkerFactory


@pytest.fixture
def worker(db):
    return WorkerFactory(username="jan")


@pytest.fixture
def client_logged(client, worker):
    client.force_login(worker)
    return client


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


@pytest.fixture
def team_setup(db):
    """A team with a lead and a member, and a project of that team."""
    from catalog.models import Worker
    from catalog.tests.factories import ProjectFactory, TeamFactory

    team = TeamFactory(name="Core")
    lead = WorkerFactory(username="lead", role=Worker.Role.LEAD, team=team)
    team.leader = lead
    team.save()
    member = WorkerFactory(username="member", team=team)
    project = ProjectFactory(name="Apollo", team=team)
    return {"team": team, "lead": lead, "member": member, "project": project}
