from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.core.management import call_command
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View
from django.views.decorators.http import require_POST

from catalog.models import Project, Task, Team, Worker
from catalog.views.home import HomeView

FEATURES = [
    ("kanban", "Kanban board", "Drag tasks between columns; every move is saved and logged."),
    (
        "dashboard",
        "Dashboard",
        "Overdue work, workload per person and project progress at a glance.",
    ),
    (
        "users",
        "Teams and roles",
        "Admins, team leads and members, each with the right permissions.",
    ),
    (
        "bell",
        "Notifications",
        "Assignments, comments and deadline reminders sent in the background.",
    ),
    (
        "history",
        "Activity log",
        "Comments, attachments and a full history of changes on every task.",
    ),
    ("code", "REST API", "Token-authenticated API with OpenAPI docs and interactive Swagger UI."),
]

STACK = ["Django 5.2", "PostgreSQL", "HTMX", "Tailwind CSS", "Celery + Redis", "DRF + OpenAPI",
         "Chart.js", "Docker", "Kubernetes (k3s)", "GitHub Actions"]  # fmt: skip


def home(request):
    """Signed in: the dashboard. Anonymous: the landing page."""
    if request.user.is_authenticated:
        return HomeView.as_view()(request)
    stats = {
        "tasks": Task.objects.count(),
        "projects": Project.objects.count(),
        "teams": Team.objects.count(),
        "people": Worker.objects.filter(is_active=True).count(),
    }
    return render(
        request,
        "landing.html",
        {"features": FEATURES, "stack": STACK, "stats": stats, "demo": settings.DEMO_ENABLED},
    )


class DemoLoginView(View):
    """One click: signed in as the demo team lead (no password on that account)."""

    def post(self, request):
        if not settings.DEMO_ENABLED:
            raise Http404
        user = Worker.objects.filter(username=settings.DEMO_USERNAME, is_active=True).first()
        if user is None:
            # First visit after a fresh deploy: load the demo company.
            call_command("seed_demo", verbosity=0)
            user = Worker.objects.get(username=settings.DEMO_USERNAME)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, f"Welcome! You are {user}, team lead of {user.team}.")
        return redirect("home")


demo_login = require_POST(DemoLoginView.as_view())
