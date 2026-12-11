import pytest
from django.contrib.auth.models import AnonymousUser

from catalog import permissions as perms
from catalog.models import Worker
from catalog.tests.factories import ProjectFactory, TaskFactory, TeamFactory, WorkerFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def team():
    return TeamFactory()


@pytest.fixture
def lead(team):
    lead = WorkerFactory(role=Worker.Role.LEAD, team=team)
    team.leader = lead
    team.save()
    return lead


@pytest.fixture
def member(team):
    return WorkerFactory(team=team)


@pytest.fixture
def outsider():
    return WorkerFactory(team=TeamFactory())


@pytest.fixture
def admin():
    return WorkerFactory(role=Worker.Role.ADMIN)


@pytest.fixture
def project(team):
    return ProjectFactory(team=team)


def test_only_admins_manage_people(admin, lead, member):
    assert perms.can_manage_people(admin)
    assert not perms.can_manage_people(lead)
    assert not perms.can_manage_people(member)
    assert not perms.can_manage_people(AnonymousUser())


def test_projects(admin, lead, member, outsider, project):
    assert perms.can_create_project(admin) and perms.can_create_project(lead)
    assert not perms.can_create_project(member)
    assert perms.can_edit_project(lead, project)
    assert not perms.can_edit_project(member, project)
    other_lead = WorkerFactory(role=Worker.Role.LEAD, team=outsider.team)
    assert not perms.can_edit_project(other_lead, project)


def test_creating_tasks(admin, lead, member, outsider, project):
    assert perms.can_create_task(admin)
    assert perms.can_create_task(lead) and perms.can_create_task(lead, project)
    assert perms.can_create_task(member, project)
    assert not perms.can_create_task(member)
    assert not perms.can_create_task(outsider, project)
    assert not perms.can_create_task(AnonymousUser(), project)


def test_editing_and_deleting_tasks(admin, lead, member, outsider, project):
    task = TaskFactory(project=project)
    assigned = TaskFactory(project=project, assignees=[member])
    own = TaskFactory(project=project, created_by=member)

    assert perms.can_edit_task(admin, task) and perms.can_edit_task(lead, task)
    assert not perms.can_edit_task(member, task)
    assert perms.can_edit_task(member, assigned) and perms.can_edit_task(member, own)
    assert not perms.can_edit_task(outsider, assigned)
    assert not perms.can_edit_task(AnonymousUser(), task)

    assert perms.can_delete_task(lead, task) and perms.can_delete_task(admin, task)
    assert not perms.can_delete_task(member, own)


def test_task_without_project_is_editable_by_admin_and_people_on_it(lead, member):
    task = TaskFactory(project=None, assignees=[member])

    assert perms.can_edit_task(member, task)
    assert not perms.can_edit_task(lead, task)
