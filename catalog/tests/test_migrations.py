import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

pytestmark = pytest.mark.django_db(transaction=True)


def migrate_to(target):
    executor = MigrationExecutor(connection)
    executor.migrate([target])
    executor.loader.build_graph()
    return executor.loader.project_state([target]).apps


@pytest.fixture(autouse=True)
def _back_to_latest():
    yield
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())


def test_priority_migration_maps_text_values_to_numbers():
    old_apps = migrate_to(("catalog", "0003_alter_position_options_alter_task_options_and_more"))
    OldTask = old_apps.get_model("catalog", "Task")  # noqa: N806
    for value in ("low", "normal", "high", "urgent"):
        OldTask.objects.create(name=value, description="", deadline="2030-01-01", priority=value)

    new_apps = migrate_to(("catalog", "0004_priority_as_integer"))
    NewTask = new_apps.get_model("catalog", "Task")  # noqa: N806

    assert dict(NewTask.objects.values_list("name", "priority")) == {
        "low": 1,
        "normal": 2,
        "high": 3,
        "urgent": 4,
    }


def test_completion_flag_and_manager_group_are_migrated():
    old_apps = migrate_to(("catalog", "0004_priority_as_integer"))
    OldTask = old_apps.get_model("catalog", "Task")  # noqa: N806
    Worker = old_apps.get_model("catalog", "Worker")
    Group = old_apps.get_model("auth", "Group")
    OldTask.objects.create(name="done", description="", deadline="2030-01-01", is_completed=True)
    OldTask.objects.create(name="open", description="", deadline="2030-01-01")
    manager = Worker.objects.create(username="boss")
    manager.groups.add(Group.objects.create(name="Manager"))
    Worker.objects.create(username="root", is_superuser=True)
    Worker.objects.create(username="dev")

    new_apps = migrate_to(("catalog", "0005_teams_projects_labels_status_roles"))
    Task = new_apps.get_model("catalog", "Task")
    NewWorker = new_apps.get_model("catalog", "Worker")  # noqa: N806

    assert dict(Task.objects.values_list("name", "status")) == {"done": "done", "open": "todo"}
    assert Task.objects.get(name="done").completed_at is not None
    assert dict(NewWorker.objects.values_list("username", "role")) == {
        "boss": "lead",
        "root": "admin",
        "dev": "member",
    }
