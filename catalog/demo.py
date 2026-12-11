"""Demo data: a small software house with people, tasks and comments.

`seed()` is idempotent (safe on every deploy); `reset()` wipes everything
and seeds again (nightly in production, so visitors always see clean data).
Deadlines are relative to today, so the demo never goes stale.
"""

import datetime
import random

from django.contrib.auth.models import Group
from django.db import transaction
from django.utils import timezone

from catalog.models import Position, Task, TaskComment, TaskType, Worker

COMPANY = "Nimbus Software"
DEMO_USERNAME = "demo"

POSITIONS = [
    "Engineering Manager",
    "Backend Developer",
    "Frontend Developer",
    "Mobile Developer",
    "QA Engineer",
    "DevOps Engineer",
    "UX Designer",
    "Product Owner",
]

TASK_TYPES = ["Feature", "Bug", "Refactoring", "Research", "DevOps", "Design", "QA"]

# username, first name, last name, position
PEOPLE = [
    ("demo", "Alex", "Morgan", "Engineering Manager"),
    ("anna.nowak", "Anna", "Nowak", "Backend Developer"),
    ("piotr.wisniewski", "Piotr", "Wiśniewski", "Backend Developer"),
    ("maria.kowalczyk", "Maria", "Kowalczyk", "Frontend Developer"),
    ("tomasz.lewandowski", "Tomasz", "Lewandowski", "Frontend Developer"),
    ("kasia.zielinska", "Katarzyna", "Zielińska", "QA Engineer"),
    ("jakub.wojcik", "Jakub", "Wójcik", "DevOps Engineer"),
    ("ola.kaminska", "Aleksandra", "Kamińska", "UX Designer"),
    ("michal.szymanski", "Michał", "Szymański", "Mobile Developer"),
    ("ewa.dabrowska", "Ewa", "Dąbrowska", "Product Owner"),
    ("lukas.meyer", "Lukas", "Meyer", "Backend Developer"),
    ("sofia.rossi", "Sofia", "Rossi", "QA Engineer"),
]

# name, type, priority, days to deadline, done
TASKS = [
    ("Payment gateway: retry failed webhooks", "Feature", 4, 3, False),
    ("Fix rounding of VAT on invoices", "Bug", 4, -2, False),
    ("Migrate CI to GitHub Actions", "DevOps", 3, 5, False),
    ("Onboarding screens for the mobile app", "Design", 2, 12, False),
    ("Search: filter by date range", "Feature", 3, 9, False),
    ("Dark mode for the customer portal", "Feature", 2, 20, False),
    ("Load test the reporting API", "QA", 3, 6, False),
    ("Split the monolith's billing module", "Refactoring", 2, 30, False),
    ("Evaluate a feature-flag service", "Research", 1, 15, False),
    ("Push notifications on Android 15", "Bug", 3, 1, False),
    ("Accessibility audit of the checkout", "QA", 2, -5, False),
    ("Database backups to object storage", "DevOps", 4, 2, False),
    ("Export reports to CSV", "Feature", 2, -10, True),
    ("Remove unused feature toggles", "Refactoring", 1, -3, True),
    ("Design system: button variants", "Design", 2, -7, True),
    ("Upgrade Django to 5.2 LTS", "DevOps", 3, -14, True),
    ("Crash on login with expired token", "Bug", 4, -1, True),
    ("Customer interviews summary", "Research", 1, 25, False),
]

COMMENTS = [
    "I can take this one after the sprint review.",
    "Blocked by the API change, waiting for the backend.",
    "Pushed a first version, please have a look.",
    "Reproduced on staging, the logs are in the ticket.",
    "Let's pair on this tomorrow morning.",
    "Done on my side, moving it to review.",
]


@transaction.atomic
def seed():
    """Create the demo company unless it already exists. Returns True if created."""
    if Worker.objects.filter(username=DEMO_USERNAME).exists():
        return False
    rng = random.Random(42)
    today = timezone.localdate()

    positions = {name: Position.objects.get_or_create(name=name)[0] for name in POSITIONS}
    types = {name: TaskType.objects.get_or_create(name=name)[0] for name in TASK_TYPES}
    managers, _ = Group.objects.get_or_create(name="Manager")

    people = []
    for username, first, last, position in PEOPLE:
        worker = Worker(
            username=username,
            first_name=first,
            last_name=last,
            email=f"{username}@nimbus.example",
            position=positions[position],
        )
        # Nobody logs in with a password: the demo uses the one-click button.
        worker.set_unusable_password()
        worker.save()
        people.append(worker)
    demo = people[0]
    demo.groups.add(managers)

    for name, type_name, priority, days, done in TASKS:
        task = Task.objects.create(
            name=name,
            description=f"{name}. Acceptance criteria are in the project wiki.",
            deadline=today + datetime.timedelta(days=days),
            priority=priority,
            task_type=types[type_name],
            is_completed=done,
        )
        team = rng.sample(people[1:], k=rng.randint(1, 3))
        if rng.random() < 0.3:
            team.append(demo)
        task.assignees.set(team)
        for text in rng.sample(COMMENTS, k=rng.randint(0, 3)):
            TaskComment.objects.create(task=task, author=rng.choice(team), text=text)
    return True


@transaction.atomic
def reset():
    """Delete all demo data (not superusers) and seed again."""
    TaskComment.objects.all().delete()
    Task.objects.all().delete()
    Worker.objects.filter(is_superuser=False).delete()
    TaskType.objects.all().delete()
    Position.objects.all().delete()
    return seed()
