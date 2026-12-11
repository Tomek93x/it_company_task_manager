import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from catalog.models import Project, Task
from catalog.tests.factories import ProjectFactory, TaskFactory, WorkerFactory

pytestmark = pytest.mark.django_db


def test_kpis_are_not_inflated_by_assignee_joins(client_logged, worker):
    today = timezone.localdate()
    others = WorkerFactory.create_batch(3)
    TaskFactory(assignees=[worker, *others], deadline=today - datetime.timedelta(days=1))
    TaskFactory(assignees=others, deadline=today + datetime.timedelta(days=3))
    TaskFactory(status=Task.Status.DONE, assignees=[worker])

    kpis = client_logged.get(reverse("home")).context["kpis"]

    assert kpis == {"open": 2, "overdue": 1, "due_week": 1, "mine": 1, "done_week": 1}


def test_charts_data(client_logged, worker):
    TaskFactory(assignees=[worker], priority=Task.Priority.URGENT)
    TaskFactory(assignees=[worker], priority=Task.Priority.LOW)
    TaskFactory(assignees=[worker], status=Task.Status.DONE)

    context = client_logged.get(reverse("home")).context

    assert context["workload"]["labels"] == [str(worker)]
    by_label = {s["label"]: s["data"] for s in context["workload"]["series"]}
    assert by_label == {"Low": [1], "Normal": [0], "High": [0], "Urgent": [1]}
    assert len(context["trend"]["data"]) == 14
    assert context["trend"]["data"][-1] == 1
    assert sum(s["count"] for s in context["statuses"]) == 3
    assert b'id="workload-data"' in client_logged.get(reverse("home")).content


def test_lists(client_logged, worker):
    overdue = TaskFactory(deadline=timezone.localdate() - datetime.timedelta(days=2))
    ProjectFactory(name="Live")
    ProjectFactory(name="Paused", status=Project.Status.ON_HOLD)

    context = client_logged.get(reverse("home")).context

    assert list(context["overdue"]) == [overdue]
    assert [p.name for p in context["projects"]] == ["Live"]


def test_empty_dashboard(client_logged):
    response = client_logged.get(reverse("home"))
    assert b"Nothing overdue" in response.content
    assert b"Nobody has open tasks" in response.content
