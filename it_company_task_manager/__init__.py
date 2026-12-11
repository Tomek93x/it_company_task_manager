# Load Celery with Django, so @shared_task uses this app.
from it_company_task_manager.celery import app as celery_app

__all__ = ["celery_app"]
