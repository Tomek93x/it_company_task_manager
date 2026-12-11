import datetime

import pytest
from django.template import Context, Template
from django.test import RequestFactory
from django.utils import timezone

from catalog.models import Activity, Task
from catalog.templatetags import ui
from catalog.tests.factories import LabelFactory, TaskFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("days", "status", "text"),
    [
        (-3, "todo", "3d overdue"),
        (0, "todo", "Due today"),
        (2, "review", "In 2d"),
        (-3, "done", ""),
    ],
)
def test_deadline_badge(days, status, text):
    task = TaskFactory(deadline=timezone.localdate() + datetime.timedelta(days=days), status=status)
    html = ui.deadline_badge(task)
    assert text in html
    if status == "done":
        assert "badge-slate" in html


def test_badges():
    task = TaskFactory(priority=Task.Priority.URGENT, status=Task.Status.REVIEW)
    assert "Urgent" in ui.priority_badge(task)
    assert "dot-review" in ui.status_badge(task)
    assert "badge-red" in ui.label_badge(LabelFactory(name="bug", color="red"))


@pytest.mark.parametrize(
    ("size", "text"), [(10, "10 B"), (2048, "2.0 KB"), (3 * 1024 * 1024, "3.0 MB")]
)
def test_filesize(size, text):
    assert ui.filesize(size) == text


def test_percent():
    assert ui.percent(1, 4) == 25
    assert ui.percent(1, 0) == 0


def test_activity_lines():
    def lines(verb, changes):
        return ui.activity_lines(Activity(verb=verb, changes=changes))

    assert lines("commented", {"text": "Hi"}) == ["“Hi”"]
    assert lines("attached", {"name": "a.pdf"}) == ["a.pdf"]
    assert lines("updated", {"description": None}) == ["changed the description"]
    assert lines("updated", {"assignees": {"added": ["Ann"], "removed": ["Bob"]}}) == [
        "added Ann to assignees",
        "removed Bob from assignees",
    ]
    assert lines("moved", {"status": ["To do", "Done"]}) == ["status: To do → Done"]
    assert ui.activity_style(Activity(verb="unknown"))[0] == "pencil"


def test_query_tag_replaces_parameters():
    request = RequestFactory().get("/tasks/", {"q": "api", "page": "2"})
    template = Template("{% load ui %}{% query page=3 %}|{% query page=None q='' %}")
    assert template.render(Context({"request": request})) == "?q=api&amp;page=3|?"


def test_nav_current():
    request = RequestFactory().get("/tasks/")
    request.resolver_match = type("Match", (), {"url_name": "tasks"})()
    template = Template('{% load ui %}{% nav_current "tasks" %}|{% nav_current "home" %}')
    assert template.render(Context({"request": request})) == 'aria-current="page"|'


def test_permission_filters(worker):
    task = TaskFactory(assignees=[worker])
    assert ui.can_edit(worker, task)
    assert not ui.can_delete(worker, task)
