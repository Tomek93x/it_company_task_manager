import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from catalog import services
from catalog.forms import TaskForm
from catalog.models import Activity, Attachment, Task
from catalog.tests.factories import LabelFactory, ProjectFactory, TaskFactory, WorkerFactory

pytestmark = pytest.mark.django_db


def task_data(task=None, **changes):
    data = {
        "name": "Write docs",
        "description": "README",
        "deadline": "2030-01-10",
        "priority": Task.Priority.NORMAL,
        "status": Task.Status.TODO,
        "assignees": [],
        "labels": [],
    }
    if task is not None:
        data.update(
            name=task.name,
            description=task.description,
            deadline=task.deadline.isoformat(),
            priority=task.priority,
            status=task.status,
            project=task.project_id or "",
            task_type=task.task_type_id or "",
            assignees=[p.pk for p in task.assignees.all()],
            labels=[label.pk for label in task.labels.all()],
        )
    data.update(changes)
    return data


def test_create_task_logs_activity_and_orders_it_last(worker):
    project = ProjectFactory()
    TaskFactory(project=project, board_order=7)
    form = TaskForm(data=task_data(project=project.pk, assignees=[worker.pk]))
    assert form.is_valid(), form.errors

    task = services.create_task(form, actor=worker)

    assert task.created_by == worker
    assert task.board_order == 8
    assert list(task.assignees.all()) == [worker]
    assert task.activities.get().verb == Activity.Verb.CREATED


def test_update_task_records_what_changed(worker):
    task = TaskFactory(name="Old", description="text")
    other = WorkerFactory(first_name="Ola", last_name="K")
    label = LabelFactory(name="ux")
    form = TaskForm(
        data=task_data(
            task,
            name="New",
            description="longer text",
            priority=Task.Priority.URGENT,
            assignees=[other.pk],
            labels=[label.pk],
        ),
        instance=task,
    )
    assert form.is_valid(), form.errors

    services.update_task(task, form, actor=worker)

    activity = task.activities.get()
    assert activity.verb == Activity.Verb.UPDATED
    assert activity.changes == {
        "name": ["Old", "New"],
        "description": None,
        "priority": ["Normal", "Urgent"],
        "assignees": {"added": ["Ola K"], "removed": []},
        "labels": {"added": ["ux"], "removed": []},
    }


def test_update_without_changes_logs_nothing(worker):
    task = TaskFactory()
    form = TaskForm(data=task_data(task), instance=task)
    assert form.is_valid(), form.errors

    services.update_task(task, form, actor=worker)

    assert not task.activities.exists()


def test_move_task_changes_status_and_reorders_the_column(worker):
    project = ProjectFactory()
    a = TaskFactory(project=project, status=Task.Status.REVIEW, board_order=1)
    b = TaskFactory(project=project, status=Task.Status.REVIEW, board_order=2)
    moved = TaskFactory(project=project, status=Task.Status.TODO)

    services.move_task(moved, Task.Status.REVIEW, [b.pk, moved.pk, a.pk, "x", -1], actor=worker)

    orders = dict(Task.objects.values_list("pk", "board_order"))
    assert (orders[b.pk], orders[moved.pk], orders[a.pk]) == (1, 2, 3)
    moved.refresh_from_db()
    assert moved.status == Task.Status.REVIEW
    assert moved.activities.get().changes == {"status": ["To do", "Review"]}


def test_reordering_within_a_column_is_not_logged(worker):
    a = TaskFactory(status=Task.Status.TODO, board_order=1)
    b = TaskFactory(status=Task.Status.TODO, board_order=2)

    services.move_task(a, Task.Status.TODO, [b.pk, a.pk], actor=worker)

    assert not Activity.objects.exists()
    assert Task.objects.get(pk=a.pk).board_order == 2


def test_comment_and_attachment_are_logged(worker, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    task = TaskFactory()

    services.add_comment(task, worker, "Looks fine")
    attachment = services.add_attachment(
        task, SimpleUploadedFile("spec.pdf", b"%PDF-1.4 data"), worker
    )
    path = attachment.file.path
    services.delete_attachment(attachment, worker)

    verbs = list(task.activities.order_by("pk").values_list("verb", flat=True))
    assert verbs == ["commented", "attached", "detached"]
    assert not Attachment.objects.exists()
    import os

    assert not os.path.exists(path)
