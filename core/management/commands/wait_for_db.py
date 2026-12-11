import time

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.utils import OperationalError


class Command(BaseCommand):
    help = (
        "Wait until the database answers; with --migrated also until every "
        "migration is applied (init container of the web and Celery pods)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--timeout", type=int, default=120)
        parser.add_argument("--interval", type=float, default=2.0)
        parser.add_argument("--migrated", action="store_true")

    def handle(self, *args, timeout, interval, migrated, **options):
        deadline = time.monotonic() + timeout
        while True:
            state = self.db_state(migrated)
            if state is None:
                self.stdout.write(self.style.SUCCESS("database ready"))
                return
            if time.monotonic() > deadline:
                raise CommandError(f"database not ready: {state}")
            self.stdout.write(f"waiting: {state}")
            time.sleep(interval)

    def db_state(self, migrated):
        try:
            connection.ensure_connection()
            if migrated:
                executor = MigrationExecutor(connection)
                plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
                if plan:
                    return f"{len(plan)} migrations pending"
        except OperationalError as error:
            connection.close()
            return str(error).strip().splitlines()[0]
        return None
