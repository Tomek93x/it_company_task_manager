from django.apps import AppConfig


class CatalogConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "catalog"
    verbose_name = "Task manager"

    def ready(self):
        from catalog import signals  # noqa: F401  (registers the receivers)
