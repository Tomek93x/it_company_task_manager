from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.models import Position, Task, TaskType, Worker

User = get_user_model()


class PositionModelTest(TestCase):
    def test_str(self):
        position = Position.objects.create(name="Developer")
        self.assertEqual(str(position), "Developer")


class WorkerVisibilityTest(TestCase):
    """Managing workers is reserved for admins.

    In the first version only staff saw the worker list on the home page.
    Now everyone sees the People directory, and adding workers stays with admins.
    """

    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin", password="adminpass", is_staff=True, role=Worker.Role.ADMIN
        )
        self.user = User.objects.create_user(username="user", password="userpass")
        self.position = Position.objects.create(name="Dev")
        Worker.objects.create(
            username="jan", first_name="Jan", last_name="Kowalski", position=self.position
        )

    def test_workers_visible_for_admin(self):
        self.client.login(username="admin", password="adminpass")
        response = self.client.get(reverse("workers"))
        self.assertContains(response, "Add worker")
        self.assertContains(response, "Jan Kowalski")
        self.assertEqual(self.client.get(reverse("add_worker")).status_code, 200)

    def test_workers_hidden_for_normal_user(self):
        self.client.login(username="user", password="userpass")
        response = self.client.get(reverse("workers"))
        self.assertNotContains(response, "Add worker")
        self.assertEqual(self.client.get(reverse("add_worker")).status_code, 403)


class TaskModelTest(TestCase):
    def setUp(self):
        self.type = TaskType.objects.create(name="Bugfix")
        self.task = Task.objects.create(
            name="Fix bug", deadline="2025-12-01", priority=Task.Priority.LOW, task_type=self.type
        )

    def test_str(self):
        self.assertIn("Fix bug", str(self.task))
