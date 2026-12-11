"""Celery app: workers run `celery -A it_company_task_manager worker`, beat runs the schedule."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "it_company_task_manager.settings")

app = Celery("it_company_task_manager")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
