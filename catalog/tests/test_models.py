import datetime

import pytest
from django.utils import timezone

from catalog.models import Task, Worker
from catalog.tests.factories import TaskFactory, WorkerFactory

pytestmark = pytest.mark.django_db


def test_completed_at_follows_the_status():
    task = TaskFactory()
    assert task.completed_at is None

    task.status = Task.Status.DONE
    task.save(update_fields=["status"])
    task.refresh_from_db()
    assert task.completed_at is not None
    assert task.is_completed

    task.status = Task.Status.REVIEW
    task.save()
    assert task.completed_at is None


def test_overdue_and_due_soon():
    today = timezone.localdate()
    overdue = TaskFactory(deadline=today - datetime.timedelta(days=1))
    soon = TaskFactory(deadline=today + datetime.timedelta(days=2))
    later = TaskFactory(deadline=today + datetime.timedelta(days=3))
    done = TaskFactory(deadline=today - datetime.timedelta(days=1), status=Task.Status.DONE)

    assert overdue.is_overdue and not overdue.is_due_soon
    assert soon.is_due_soon and not soon.is_overdue
    assert not later.is_due_soon
    assert not done.is_overdue


def test_worker_roles_and_initials():
    admin = WorkerFactory(role=Worker.Role.ADMIN, first_name="Ewa", last_name="Dąbrowska")
    superuser = WorkerFactory(is_superuser=True)
    lead = WorkerFactory(role=Worker.Role.LEAD)

    assert admin.is_admin and superuser.is_admin and not lead.is_admin
    assert lead.is_lead
    assert admin.initials == "ED"
    assert WorkerFactory(username="zed", first_name="", last_name="").initials == "ZE"


def test_absolute_url():
    task = TaskFactory()
    assert task.get_absolute_url() == f"/tasks/{task.pk}/"
