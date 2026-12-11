import pytest
from django.core.management import call_command
from django.utils import timezone

from catalog import demo
from catalog.models import Task, TaskComment, Worker
from catalog.tests.factories import WorkerFactory

pytestmark = pytest.mark.django_db


def test_seed_creates_the_demo_company(capsys):
    call_command("seed_demo")

    assert "loaded" in capsys.readouterr().out
    assert Worker.objects.count() == len(demo.PEOPLE)
    assert Task.objects.count() == len(demo.TASKS)
    assert TaskComment.objects.exists()
    assert Task.objects.filter(
        deadline__lt=timezone.localdate(), status__in=["todo", "in_progress"]
    ).exists()
    assert not Worker.objects.get(username="demo").has_usable_password()


def test_seed_is_idempotent(capsys):
    call_command("seed_demo")
    call_command("seed_demo")

    assert "nothing to do" in capsys.readouterr().out
    assert Task.objects.count() == len(demo.TASKS)


def test_reset_restores_clean_data_and_keeps_superusers():
    admin = WorkerFactory(username="root", is_superuser=True, is_staff=True)
    demo.seed()
    Task.objects.all().delete()
    WorkerFactory(username="visitor")

    call_command("seed_demo", "--reset")

    assert Task.objects.count() == len(demo.TASKS)
    assert not Worker.objects.filter(username="visitor").exists()
    assert Worker.objects.filter(pk=admin.pk).exists()
