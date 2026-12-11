"""Regression tests for bugs found in the original code."""

import pytest
from django.urls import reverse

from catalog.models import Task, TaskComment
from catalog.tests.factories import TaskFactory

pytestmark = pytest.mark.django_db


def test_posting_a_comment_saves_it_and_redirects(client_logged, worker):
    # Was: NameError on `redirect` (HTTP 500) after the comment was saved.
    task = TaskFactory()
    url = reverse("task_detail", args=[task.pk])

    response = client_logged.post(url, {"text": "On it"})

    assert response.status_code == 302
    assert response.url == url
    comment = TaskComment.objects.get()
    assert (comment.task, comment.author, comment.text) == (task, worker, "On it")


def test_invalid_comment_shows_the_form_again(client_logged):
    task = TaskFactory()

    response = client_logged.post(reverse("task_detail", args=[task.pk]), {"text": ""})

    assert response.status_code == 200
    assert response.context["form"].errors
    assert not TaskComment.objects.exists()


@pytest.mark.parametrize("sort", ["foo", "password", "assignees__password", "-"])
def test_unknown_sort_parameter_is_ignored(client_logged, sort):
    # Was: the value went straight into order_by() -> FieldError (HTTP 500)
    # and allowed ordering by any field, including related users' passwords.
    TaskFactory()

    response = client_logged.get(reverse("tasks"), {"sort": sort})

    assert response.status_code == 200


def test_priority_sorts_by_importance_not_alphabetically(client_logged):
    # Was: a CharField, so "high" < "low" < "normal" < "urgent".
    for priority in (
        Task.Priority.LOW,
        Task.Priority.URGENT,
        Task.Priority.NORMAL,
        Task.Priority.HIGH,
    ):
        TaskFactory(name=priority.label, priority=priority)

    response = client_logged.get(reverse("tasks"), {"sort": "-priority"})

    names = [task.name for task in response.context["tasks"]]
    assert names == ["Urgent", "High", "Normal", "Low"]


def test_default_ordering_puts_urgent_first_within_a_day():
    low = TaskFactory(priority=Task.Priority.LOW)
    urgent = TaskFactory(priority=Task.Priority.URGENT, deadline=low.deadline)

    assert list(Task.objects.all()) == [urgent, low]
