"""Task operations shared by the HTML views and the REST API.

Every change goes through here, so the activity log (and the notifications
hooked into these functions) look the same whichever client made it.
"""

from django.db import transaction
from django.db.models import Max

from catalog.models import Activity, Attachment, Task, TaskComment
from notifications import services as notifications

# Fields recorded in the activity log, with their labels.
TRACKED_FIELDS = {
    "name": "name",
    "description": "description",
    "deadline": "deadline",
    "priority": "priority",
    "status": "status",
    "project": "project",
    "task_type": "type",
}
TRACKED_M2M = {"assignees": "assignees", "labels": "labels"}


def _display(task, field):
    if field == "description":
        return None  # long text: record only that it changed
    if field in ("priority", "status"):
        return getattr(task, f"get_{field}_display")()
    value = getattr(task, field)
    if value is None:
        return "—"
    return str(value)


def snapshot(task):
    """The tracked state of a saved task: plain values, comparable with ==."""
    state = {field: _display(task, field) for field in TRACKED_FIELDS}
    state["_description"] = task.description
    for field in TRACKED_M2M:
        state[field] = sorted(str(obj) for obj in getattr(task, field).all())
    return state


def diff(before, after):
    changes = {}
    for field, label in TRACKED_FIELDS.items():
        if field == "description":
            if before["_description"] != after["_description"]:
                changes[label] = None
        elif before[field] != after[field]:
            changes[label] = [before[field], after[field]]
    for field, label in TRACKED_M2M.items():
        removed = [x for x in before[field] if x not in after[field]]
        added = [x for x in after[field] if x not in before[field]]
        if added or removed:
            changes[label] = {"added": added, "removed": removed}
    return changes


def next_board_order(status, project_id):
    top = Task.objects.filter(status=status, project_id=project_id).aggregate(m=Max("board_order"))
    return (top["m"] or 0) + 1


@transaction.atomic
def create_task(form_or_serializer, actor):
    """Save a new task from a validated ModelForm or DRF serializer."""
    task = _save(form_or_serializer, created_by=actor)
    if not task.board_order:
        task.board_order = next_board_order(task.status, task.project_id)
        task.save(update_fields=["board_order"])
    Activity.objects.create(task=task, actor=actor, verb=Activity.Verb.CREATED)
    _on_assigned(task, actor, new_people=set(task.assignees.all()))
    return task


@transaction.atomic
def update_task(task, form_or_serializer, actor):
    """Save changes to an existing task and log what changed."""
    # Validation (ModelForm.is_valid, serializer.is_valid) has already copied the
    # new values onto `task`, so the old state comes from a fresh database copy.
    stored = Task.objects.select_related("project", "task_type").get(pk=task.pk)
    before = snapshot(stored)
    old_people = set(stored.assignees.all())
    old_status = stored.status
    task = _save(form_or_serializer)
    after = snapshot(task)
    changes = diff(before, after)
    if changes:
        Activity.objects.create(task=task, actor=actor, verb=Activity.Verb.UPDATED, changes=changes)
    _on_assigned(task, actor, new_people=set(task.assignees.all()) - old_people)
    if task.status != old_status:
        _on_status_changed(task, actor, old_status)
    return task


@transaction.atomic
def move_task(task, status, ordered_ids, actor):
    """Kanban drop: put `task` in `status`, columns ordered as `ordered_ids`.

    `ordered_ids` are the ids of the target column after the drop, top to
    bottom; ids from other columns are ignored.
    """
    old_status = task.status
    if status != old_status:
        task.status = status
        task.save(update_fields=["status", "updated_at"])
        Activity.objects.create(
            task=task,
            actor=actor,
            verb=Activity.Verb.MOVED,
            changes={
                "status": [Task.Status(old_status).label, Task.Status(status).label],
            },
        )
        _on_status_changed(task, actor, old_status)
    column = {
        pk: order for order, pk in enumerate(ordered_ids, start=1) if isinstance(pk, int) and pk > 0
    }
    to_update = []
    for item in Task.objects.filter(pk__in=column, status=status):
        item.board_order = column[item.pk]
        to_update.append(item)
    Task.objects.bulk_update(to_update, ["board_order"])
    return task


@transaction.atomic
def add_comment(task, author, text):
    comment = TaskComment.objects.create(task=task, author=author, text=text)
    Activity.objects.create(
        task=task, actor=author, verb=Activity.Verb.COMMENTED, changes={"text": text[:140]}
    )
    _on_commented(task, comment)
    return comment


@transaction.atomic
def add_attachment(task, uploaded_file, actor):
    attachment = Attachment.objects.create(
        task=task,
        file=uploaded_file,
        name=uploaded_file.name[:255],
        size=uploaded_file.size,
        uploaded_by=actor,
    )
    Activity.objects.create(
        task=task, actor=actor, verb=Activity.Verb.ATTACHED, changes={"name": attachment.name}
    )
    return attachment


@transaction.atomic
def delete_attachment(attachment, actor):
    Activity.objects.create(
        task=attachment.task,
        actor=actor,
        verb=Activity.Verb.DETACHED,
        changes={"name": attachment.name},
    )
    attachment.delete()


def _save(form_or_serializer, **extra):
    if hasattr(form_or_serializer, "cleaned_data"):  # ModelForm
        task = form_or_serializer.save(commit=False)
        for key, value in extra.items():
            setattr(task, key, value)
        task.save()
        form_or_serializer.save_m2m()
        return task
    return form_or_serializer.save(**extra)  # DRF serializer


# In-app notifications (notifications.services).
def _on_assigned(task, actor, new_people):
    notifications.on_assigned(task, actor, new_people)


def _on_commented(task, comment):
    notifications.on_commented(task, comment)


def _on_status_changed(task, actor, old_status):
    notifications.on_status_changed(task, actor, old_status)
