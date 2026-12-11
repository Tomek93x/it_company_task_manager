"""Background jobs (Celery beat schedule in settings.CELERY_BEAT_SCHEDULE)."""

import datetime
import logging

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from catalog.models import Task
from notifications.models import Notification
from notifications.services import notify

logger = logging.getLogger(__name__)


@shared_task
def send_deadline_reminders():
    """Tell assignees about tasks due today or tomorrow, and about overdue ones.

    Runs every hour; each reminder is sent once per task and deadline.
    """
    today = timezone.localdate()
    tomorrow = today + datetime.timedelta(days=1)
    open_tasks = (
        Task.objects.exclude(status=Task.Status.DONE)
        .filter(deadline__lte=tomorrow)
        .prefetch_related("assignees")
    )
    sent = 0
    for task in open_tasks:
        if task.deadline < today:
            kind, text = Notification.Kind.OVERDUE, f"“{task.name}” is overdue"
        else:
            when = "today" if task.deadline == today else "tomorrow"
            kind, text = Notification.Kind.DUE_SOON, f"“{task.name}” is due {when}"
        key = f"{kind}:{task.pk}:{task.deadline.isoformat()}"
        sent += len(notify(task.assignees.all(), kind, text, task=task, dedupe_key=key))
    logger.info("deadline reminders: %s new", sent)
    return sent


@shared_task
def purge_old_notifications(days=30):
    """Read notifications older than `days` are deleted."""
    cutoff = timezone.now() - datetime.timedelta(days=days)
    deleted, _ = Notification.objects.filter(read_at__isnull=False, created_at__lt=cutoff).delete()
    return deleted


@shared_task
def reset_demo_data():
    """Nightly: restore the demo company, so every visitor starts clean."""
    if not settings.DEMO_ENABLED:
        return False
    from catalog import demo

    demo.reset()
    send_deadline_reminders()
    logger.info("demo data reset")
    return True
