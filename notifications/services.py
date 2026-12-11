"""Creating notifications. Called from catalog.services and the Celery reminders."""

from notifications.models import Notification


def notify(recipients, kind, message, task=None, actor=None, dedupe_key=""):
    """One notification per recipient, never to the person who caused it.

    With a dedupe_key, a recipient who already has that key is skipped
    (database constraint), so reminders can run as often as needed.
    """
    people = {p for p in recipients if p is not None and p.is_active}
    if dedupe_key:
        # Skip those who already have it; the unique constraint covers races.
        done = set(
            Notification.objects.filter(dedupe_key=dedupe_key).values_list(
                "recipient_id", flat=True
            )
        )
        people = {p for p in people if p.pk not in done}
    rows = [
        Notification(
            recipient=person,
            actor=actor,
            kind=kind,
            task=task,
            message=message[:255],
            dedupe_key=dedupe_key,
        )
        for person in people
        if actor is None or person.pk != actor.pk
    ]
    return Notification.objects.bulk_create(rows, ignore_conflicts=bool(dedupe_key))


def task_followers(task):
    """People who care about a task: its assignees and its author."""
    people = set(task.assignees.all())
    if task.created_by_id:
        people.add(task.created_by)
    return people


def on_assigned(task, actor, new_people):
    if new_people:
        notify(
            new_people,
            Notification.Kind.ASSIGNED,
            f"{actor} assigned you to “{task.name}”",
            task=task,
            actor=actor,
        )


def on_commented(task, comment):
    notify(
        task_followers(task),
        Notification.Kind.COMMENT,
        f"{comment.author} commented on “{task.name}”",
        task=task,
        actor=comment.author,
    )


def on_status_changed(task, actor, old_status):
    notify(
        task_followers(task),
        Notification.Kind.STATUS,
        f"{actor} moved “{task.name}” to {task.get_status_display()}",
        task=task,
        actor=actor,
    )
