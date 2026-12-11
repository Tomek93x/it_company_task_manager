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
