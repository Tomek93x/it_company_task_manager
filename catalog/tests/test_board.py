import datetime
import json

import pytest
from django.urls import reverse
from django.utils import timezone

from catalog.models import Activity, Task
from catalog.tests.factories import TaskFactory, WorkerFactory

pytestmark = pytest.mark.django_db


def test_board_groups_tasks_by_status(client_logged):
    todo = TaskFactory(status=Task.Status.TODO)
    review = TaskFactory(status=Task.Status.REVIEW)
    TaskFactory(status=Task.Status.DONE)
    old = TaskFactory(status=Task.Status.DONE)
    Task.objects.filter(pk=old.pk).update(completed_at=timezone.now() - datetime.timedelta(days=30))

    response = client_logged.get(reverse("board"))

    columns = {c["status"]: c["tasks"] for c in response.context["columns"]}
    assert columns["todo"] == [todo]
    assert columns["review"] == [review]
    assert len(columns["done"]) == 1  # finished more than 14 days ago is hidden


def test_board_filters_and_htmx_partial(client_logged, worker, team_setup):
    mine = TaskFactory(project=team_setup["project"], assignees=[worker])
    TaskFactory(project=team_setup["project"])
    TaskFactory()

    response = client_logged.get(
        reverse("board"), {"project": team_setup["project"].pk, "assignee": "me"}
    )
    assert response.context["columns"][0]["tasks"] == [mine]

    response = client_logged.get(reverse("board"), {"assignee": worker.pk}, HTTP_HX_REQUEST="true")
    assert response.templates[0].name == "board/_columns.html"


def test_drop_into_another_column(client, team_setup):
    member = team_setup["member"]
    a = TaskFactory(status=Task.Status.REVIEW, board_order=1, assignees=[member])
    moved = TaskFactory(status=Task.Status.TODO, assignees=[member], name="Drag me")
    client.force_login(member)

    response = client.post(reverse("board_move"), {"status": "review", "order": [moved.pk, a.pk]})

    assert response.status_code == 204
    toast = json.loads(response["HX-Trigger"])["toast"]
    assert toast["message"] == "“Drag me” moved to Review."
    moved.refresh_from_db()
    a.refresh_from_db()
    assert (moved.status, moved.board_order, a.board_order) == ("review", 1, 2)
    assert moved.activities.get().verb == Activity.Verb.MOVED


def test_reorder_within_a_column(client_logged, worker):
    a = TaskFactory(board_order=1, assignees=[worker])
    b = TaskFactory(board_order=2, assignees=[worker])

    response = client_logged.post(reverse("board_move"), {"status": "todo", "order": [b.pk, a.pk]})

    assert response.status_code == 204
    assert "HX-Trigger" not in response
    assert Task.objects.get(pk=b.pk).board_order == 1


def test_move_without_permission_is_refused(client, team_setup):
    task = TaskFactory(project=team_setup["project"])  # not assigned to the member
    client.force_login(WorkerFactory(username="stranger"))

    response = client.post(reverse("board_move"), {"status": "done", "order": [task.pk]})
    assert response.status_code == 403
    task.refresh_from_db()
    assert task.status == Task.Status.TODO

    response = client.post(reverse("board_move"), {"status": "todo", "order": [task.pk]})
    assert response.status_code == 403


@pytest.mark.parametrize(
    "data", [{"status": "nope", "order": [1]}, {"status": "todo", "order": ["x"]}]
)
def test_bad_requests(client_logged, data):
    assert client_logged.post(reverse("board_move"), data).status_code == 400


def test_moving_many_cards_at_once(client_logged, worker):
    tasks = TaskFactory.create_batch(2, assignees=[worker])

    response = client_logged.post(
        reverse("board_move"), {"status": "done", "order": [t.pk for t in tasks]}
    )

    assert json.loads(response["HX-Trigger"])["toast"]["message"] == "2 tasks moved to Done."
