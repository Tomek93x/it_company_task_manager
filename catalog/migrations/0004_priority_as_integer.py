"""Store Task.priority as a number so the database sorts it by importance.

The old CharField sorted alphabetically (high < low < normal < urgent).
Three steps keep existing data: add a new column, copy values, swap columns.
"""

from django.db import migrations, models

TO_INT = {"low": 1, "normal": 2, "high": 3, "urgent": 4}
TO_STR = {value: key for key, value in TO_INT.items()}


def forwards(apps, schema_editor):
    Task = apps.get_model("catalog", "Task")
    for old, new in TO_INT.items():
        Task.objects.filter(priority=old).update(priority_new=new)


def backwards(apps, schema_editor):
    Task = apps.get_model("catalog", "Task")
    for old, new in TO_STR.items():
        Task.objects.filter(priority_new=old).update(priority=new)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0003_alter_position_options_alter_task_options_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="task",
            name="priority_new",
            field=models.PositiveSmallIntegerField(default=2),
        ),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(model_name="task", name="priority"),
        migrations.RenameField(model_name="task", old_name="priority_new", new_name="priority"),
        migrations.AlterField(
            model_name="task",
            name="priority",
            field=models.PositiveSmallIntegerField(
                choices=[(1, "Low"), (2, "Normal"), (3, "High"), (4, "Urgent")], default=2
            ),
        ),
        migrations.AlterModelOptions(
            name="task",
            options={
                "ordering": ["deadline", "-priority", "pk"],
                "verbose_name": "Task",
                "verbose_name_plural": "Tasks",
            },
        ),
    ]
