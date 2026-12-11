from django.core.management.base import BaseCommand

from catalog import demo


class Command(BaseCommand):
    help = "Load the demo company (idempotent); --reset wipes the data first."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete all tasks, workers (except superusers) and dictionaries first.",
        )

    def handle(self, *args, reset, **options):
        created = demo.reset() if reset else demo.seed()
        if created:
            self.stdout.write(self.style.SUCCESS(f"Demo data for {demo.COMPANY} loaded."))
        else:
            self.stdout.write("Demo data already present, nothing to do.")
