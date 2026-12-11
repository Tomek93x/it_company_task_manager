"""Demo data: a small software house with teams, projects, people and tasks.

`seed()` is idempotent (safe on every deploy); `reset()` wipes everything
and seeds again (nightly in production, so visitors always see clean data).
Dates are relative to today, so the demo never goes stale.
"""

import datetime
import itertools
import random

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from catalog.models import (
    Activity,
    Attachment,
    Label,
    Position,
    Project,
    Task,
    TaskComment,
    TaskType,
    Team,
    Worker,
)

COMPANY = "Nimbus Software"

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

LABELS = [
    ("backend", Label.Color.VIOLET),
    ("frontend", Label.Color.SKY),
    ("mobile", Label.Color.PINK),
    ("security", Label.Color.RED),
    ("performance", Label.Color.AMBER),
    ("tech-debt", Label.Color.SLATE),
    ("customer", Label.Color.GREEN),
]

# name, description, lead username
TEAMS = [
    ("Web & Mobile", "Customer portal, mobile apps and the design system.", "demo"),
    ("Platform", "APIs, billing and integrations with payment providers.", "anna.nowak"),
    ("Quality & Ops", "Test automation, CI/CD, infrastructure and monitoring.", "jakub.wojcik"),
]

# username, first name, last name, position, team, role
PEOPLE = [
    ("demo", "Alex", "Morgan", "Engineering Manager", "Web & Mobile", Worker.Role.LEAD),
    ("anna.nowak", "Anna", "Nowak", "Backend Developer", "Platform", Worker.Role.LEAD),
    ("jakub.wojcik", "Jakub", "Wójcik", "DevOps Engineer", "Quality & Ops", Worker.Role.LEAD),
    ("ewa.dabrowska", "Ewa", "Dąbrowska", "Product Owner", None, Worker.Role.ADMIN),
    ("maria.kowalczyk", "Maria", "Kowalczyk", "Frontend Developer", "Web & Mobile", None),
    ("tomasz.lewandowski", "Tomasz", "Lewandowski", "Frontend Developer", "Web & Mobile", None),
    ("michal.szymanski", "Michał", "Szymański", "Mobile Developer", "Web & Mobile", None),
    ("ola.kaminska", "Aleksandra", "Kamińska", "UX Designer", "Web & Mobile", None),
    ("piotr.wisniewski", "Piotr", "Wiśniewski", "Backend Developer", "Platform", None),
    ("lukas.meyer", "Lukas", "Meyer", "Backend Developer", "Platform", None),
    ("kasia.zielinska", "Katarzyna", "Zielińska", "QA Engineer", "Quality & Ops", None),
    ("sofia.rossi", "Sofia", "Rossi", "QA Engineer", "Quality & Ops", None),
]

# name, team, status, days from today to the deadline, description
PROJECTS = [
    (
        "Customer Portal 2.0",
        "Web & Mobile",
        Project.Status.ACTIVE,
        24,
        "New self-service portal: invoices, users and usage reports.",
    ),
    (
        "Mobile App",
        "Web & Mobile",
        Project.Status.ACTIVE,
        45,
        "iOS and Android app for field technicians.",
    ),
    (
        "Payments API",
        "Platform",
        Project.Status.ACTIVE,
        12,
        "Second payment provider, webhooks and refunds.",
    ),
    (
        "Billing Revamp",
        "Platform",
        Project.Status.ON_HOLD,
        70,
        "Splitting billing out of the monolith.",
    ),
    (
        "CI/CD & Observability",
        "Quality & Ops",
        Project.Status.ACTIVE,
        30,
        "Faster pipelines, dashboards and alerting.",
    ),
]

S = Task.Status
P = Task.Priority
# name, project, type, priority, status, days to deadline, labels
TASKS = [
    (
        "Invoice list with filters",
        "Customer Portal 2.0",
        "Feature",
        P.HIGH,
        S.IN_PROGRESS,
        4,
        ["frontend", "customer"],
    ),
    (
        "Dark mode for the portal",
        "Customer Portal 2.0",
        "Feature",
        P.NORMAL,
        S.TODO,
        20,
        ["frontend"],
    ),
    (
        "Fix rounding of VAT on invoices",
        "Customer Portal 2.0",
        "Bug",
        P.URGENT,
        S.IN_PROGRESS,
        -2,
        ["backend", "customer"],
    ),
    (
        "Accessibility audit of the checkout",
        "Customer Portal 2.0",
        "QA",
        P.HIGH,
        S.TODO,
        -5,
        ["frontend"],
    ),
    (
        "Usage report charts",
        "Customer Portal 2.0",
        "Feature",
        P.NORMAL,
        S.REVIEW,
        6,
        ["frontend", "customer"],
    ),
    (
        "Design system: button variants",
        "Customer Portal 2.0",
        "Design",
        P.LOW,
        S.DONE,
        -7,
        ["frontend"],
    ),
    (
        "Export reports to CSV",
        "Customer Portal 2.0",
        "Feature",
        P.NORMAL,
        S.DONE,
        -10,
        ["customer"],
    ),
    ("Session timeout warning", "Customer Portal 2.0", "Feature", P.LOW, S.TODO, 15, ["security"]),
    ("Onboarding screens", "Mobile App", "Design", P.NORMAL, S.IN_PROGRESS, 12, ["mobile"]),
    ("Push notifications on Android 15", "Mobile App", "Bug", P.HIGH, S.TODO, 1, ["mobile"]),
    (
        "Offline mode for work orders",
        "Mobile App",
        "Feature",
        P.HIGH,
        S.TODO,
        28,
        ["mobile", "performance"],
    ),
    (
        "Crash on login with expired token",
        "Mobile App",
        "Bug",
        P.URGENT,
        S.DONE,
        -1,
        ["mobile", "security"],
    ),
    (
        "Photo upload compression",
        "Mobile App",
        "Feature",
        P.NORMAL,
        S.REVIEW,
        3,
        ["mobile", "performance"],
    ),
    ("Retry failed webhooks", "Payments API", "Feature", P.URGENT, S.IN_PROGRESS, 3, ["backend"]),
    ("Refunds endpoint", "Payments API", "Feature", P.HIGH, S.TODO, 8, ["backend", "customer"]),
    (
        "Idempotency keys for payments",
        "Payments API",
        "Feature",
        P.HIGH,
        S.REVIEW,
        2,
        ["backend", "security"],
    ),
    ("Provider sandbox contract tests", "Payments API", "QA", P.NORMAL, S.TODO, 9, ["backend"]),
    (
        "Rate limiting per merchant",
        "Payments API",
        "Feature",
        P.NORMAL,
        S.DONE,
        -4,
        ["backend", "security"],
    ),
    (
        "Split the billing module",
        "Billing Revamp",
        "Refactoring",
        P.NORMAL,
        S.TODO,
        60,
        ["backend", "tech-debt"],
    ),
    (
        "Remove unused feature toggles",
        "Billing Revamp",
        "Refactoring",
        P.LOW,
        S.DONE,
        -3,
        ["tech-debt"],
    ),
    ("Evaluate an event bus", "Billing Revamp", "Research", P.LOW, S.TODO, 40, ["backend"]),
    (
        "Migrate CI to GitHub Actions",
        "CI/CD & Observability",
        "DevOps",
        P.HIGH,
        S.IN_PROGRESS,
        5,
        ["performance"],
    ),
    (
        "Database backups to object storage",
        "CI/CD & Observability",
        "DevOps",
        P.URGENT,
        S.TODO,
        2,
        ["security"],
    ),
    (
        "Load test the reporting API",
        "CI/CD & Observability",
        "QA",
        P.HIGH,
        S.TODO,
        -1,
        ["performance"],
    ),
    (
        "Grafana dashboard for API latency",
        "CI/CD & Observability",
        "DevOps",
        P.NORMAL,
        S.REVIEW,
        7,
        ["performance"],
    ),
    (
        "Upgrade Django to 5.2 LTS",
        "CI/CD & Observability",
        "DevOps",
        P.HIGH,
        S.DONE,
        -14,
        ["backend", "tech-debt"],
    ),
    ("Flaky end-to-end tests", "CI/CD & Observability", "QA", P.NORMAL, S.TODO, 10, ["tech-debt"]),
    ("Customer interviews summary", None, "Research", P.LOW, S.TODO, 25, ["customer"]),
]

COMMENTS = [
    "I can take this one after the sprint review.",
    "Blocked by the API change, waiting for the backend.",
    "Pushed a first version, please have a look.",
    "Reproduced on staging, the logs are in the ticket.",
    "Let's pair on this tomorrow morning.",
    "Done on my side, moving it to review.",
    "The customer confirmed the expected behaviour.",
]


def demo_username():
    return settings.DEMO_USERNAME


@transaction.atomic
def seed():
    """Create the demo company unless it already exists. Returns True if created."""
    if Worker.objects.filter(username=demo_username()).exists():
        return False
    rng = random.Random(42)
    today = timezone.localdate()
    now = timezone.now()

    positions = {name: Position.objects.get_or_create(name=name)[0] for name in POSITIONS}
    types = {name: TaskType.objects.get_or_create(name=name)[0] for name in TASK_TYPES}
    labels = {
        name: Label.objects.get_or_create(name=name, defaults={"color": color})[0]
        for name, color in LABELS
    }
    teams = {
        name: Team.objects.create(name=name, description=description)
        for name, description, _lead in TEAMS
    }

    people = {}
    for username, first, last, position, team, role in PEOPLE:
        worker = Worker(
            username=demo_username() if username == "demo" else username,
            first_name=first,
            last_name=last,
            email=f"{username}@nimbus.example",
            position=positions[position],
            team=teams.get(team),
            role=role or Worker.Role.MEMBER,
        )
        # Nobody logs in with a password: the demo uses the one-click button.
        worker.set_unusable_password()
        worker.save()
        people[username] = worker
    for name, _description, lead in TEAMS:
        teams[name].leader = people[lead]
        teams[name].save(update_fields=["leader"])

    projects = {
        name: Project.objects.create(
            name=name,
            team=teams[team],
            status=status,
            start_date=today - datetime.timedelta(days=30),
            deadline=today + datetime.timedelta(days=days),
            description=description,
        )
        for name, team, status, days, description in PROJECTS
    }

    order = {}
    for name, project_name, type_name, priority, status, days, label_names in TASKS:
        project = projects.get(project_name)
        team = project.team if project else teams["Web & Mobile"]
        members = list(team.members.all())
        created = now - datetime.timedelta(days=rng.randint(3, 20), hours=rng.randint(0, 8))
        key = (status, project_name)
        order[key] = order.get(key, 0) + 1
        task = Task.objects.create(
            name=name,
            description=(
                f"{name}.\n\nAcceptance criteria and designs are linked in the "
                "project wiki. Ping the team lead if anything is unclear."
            ),
            deadline=today + datetime.timedelta(days=days),
            priority=priority,
            status=status,
            task_type=types[type_name],
            project=project,
            board_order=order[key],
            created_by=team.leader,
            created_at=created,
        )
        task.labels.set(labels[label] for label in label_names)
        assignees = rng.sample(members, k=min(len(members), rng.randint(1, 2)))
        task.assignees.set(assignees)
        _history(task, team.leader, assignees, created, rng)
    _notifications(people["demo"])
    return True


def _notifications(demo_user):
    """A few unread notifications, so the bell has something to show."""
    from notifications.models import Notification
    from notifications.tasks import send_deadline_reminders

    send_deadline_reminders()
    comments = (
        TaskComment.objects.filter(task__created_by=demo_user)
        .exclude(author=demo_user)
        .select_related("author", "task")
        .order_by("-created")[:3]
    )
    Notification.objects.bulk_create(
        Notification(
            recipient=demo_user,
            actor=comment.author,
            kind=Notification.Kind.COMMENT,
            task=comment.task,
            message=f"{comment.author} commented on “{comment.task.name}”",
            created_at=comment.created,
        )
        for comment in comments
    )


def _history(task, lead, assignees, created, rng):
    """A believable activity log: created, assigned, moved, comments."""
    entries = [Activity(task=task, actor=lead, verb=Activity.Verb.CREATED, created_at=created)]
    entries.append(
        Activity(
            task=task,
            actor=lead,
            verb=Activity.Verb.UPDATED,
            changes={"assignees": {"added": [str(p) for p in assignees], "removed": []}},
            created_at=created + datetime.timedelta(minutes=5),
        )
    )
    steps = {
        Task.Status.IN_PROGRESS: ["To do", "In progress"],
        Task.Status.REVIEW: ["To do", "In progress", "Review"],
        Task.Status.DONE: ["To do", "In progress", "Review", "Done"],
    }.get(task.status, ["To do"])
    moment = created + datetime.timedelta(hours=2)
    for old, new in itertools.pairwise(steps):
        moment += datetime.timedelta(hours=rng.randint(4, 30))
        entries.append(
            Activity(
                task=task,
                actor=rng.choice(assignees),
                verb=Activity.Verb.MOVED,
                changes={"status": [old, new]},
                created_at=min(moment, timezone.now()),
            )
        )
    moment = max(entries[-1].created_at, created + datetime.timedelta(hours=1))
    for text in rng.sample(COMMENTS, k=rng.randint(0, 3)):
        author = rng.choice([*assignees, lead])
        moment = min(moment + datetime.timedelta(hours=rng.randint(1, 20)), timezone.now())
        TaskComment.objects.create(task=task, author=author, text=text, created=moment)
        entries.append(
            Activity(
                task=task,
                actor=author,
                verb=Activity.Verb.COMMENTED,
                changes={"text": text},
                created_at=moment,
            )
        )
    Activity.objects.bulk_create(entries)
    if task.status == Task.Status.DONE:
        # Finished when it was moved to Done, not when the demo was loaded.
        done_at = max(e.created_at for e in entries if e.verb == Activity.Verb.MOVED)
        Task.objects.filter(pk=task.pk).update(completed_at=done_at)


@transaction.atomic
def reset():
    """Delete all data except superusers and seed again."""
    for attachment in Attachment.objects.all():
        attachment.delete()  # also removes the file (signal)
    Task.objects.all().delete()
    Project.objects.all().delete()
    Team.objects.all().delete()
    Worker.objects.filter(is_superuser=False).delete()
    for model in (Label, TaskType, Position):
        model.objects.all().delete()
    seed()
    return True
