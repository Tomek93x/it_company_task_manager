"""N+1 guards: a page must run the same number of queries for 1 and many rows."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from catalog.tests.factories import TaskCommentFactory, TaskFactory, WorkerFactory

pytestmark = pytest.mark.django_db


def count_queries(client, url):
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200
    return len(ctx.captured_queries)


def assert_constant_queries(client, url, make_rows):
    make_rows(1)
    few = count_queries(client, url)
    make_rows(15)
    many = count_queries(client, url)
    assert many == few, f"{url}: {few} queries for 1 row, {many} for 16 (N+1)"


@pytest.fixture
def admin_client(client):
    admin = WorkerFactory(username="boss", is_staff=True, is_superuser=True)
    client.force_login(admin)
    return client


def make_tasks(n):
    for _ in range(n):
        TaskFactory(assignees=WorkerFactory.create_batch(2))


def test_home_page(admin_client):
    assert_constant_queries(admin_client, reverse("home"), make_tasks)


def test_task_list(admin_client):
    assert_constant_queries(admin_client, reverse("tasks"), make_tasks)


def test_task_detail_comments(admin_client):
    task = TaskFactory(assignees=WorkerFactory.create_batch(2))
    url = reverse("task_detail", args=[task.pk])
    assert_constant_queries(
        admin_client, url, lambda n: TaskCommentFactory.create_batch(n, task=task)
    )
