import datetime

from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.views.generic import TemplateView

from catalog.models import Activity, Project, Task, Worker
from catalog.views.projects import with_progress
from catalog.views.tasks import task_queryset

TREND_DAYS = 14
WORKLOAD_PEOPLE = 10


def dashboard_data(user):
    """Everything the dashboard shows, in a fixed number of queries."""
    today = timezone.localdate()
    now = timezone.now()
    open_tasks = Task.objects.exclude(status=Task.Status.DONE)

    week = (today, today + datetime.timedelta(days=7))
    # distinct: the "mine" filter joins the assignees table, which repeats rows.
    kpis = open_tasks.aggregate(
        open=Count("pk", distinct=True),
        overdue=Count("pk", filter=Q(deadline__lt=today), distinct=True),
        due_week=Count("pk", filter=Q(deadline__range=week), distinct=True),
        mine=Count("pk", filter=Q(assignees=user), distinct=True),
    )
    kpis["done_week"] = Task.objects.filter(
        status=Task.Status.DONE, completed_at__gte=now - datetime.timedelta(days=7)
    ).count()

    status_counts = dict(
        Task.objects.values_list("status").annotate(n=Count("pk")).values_list("status", "n")
    )
    total = sum(status_counts.values())
    statuses = [
        {"value": value, "label": label, "count": status_counts.get(value, 0)}
        for value, label in Task.Status.choices
    ]
    for item in statuses:
        item["percent"] = round(100 * item["count"] / total) if total else 0

    # Open tasks per person, split by priority (stacked bars).
    open_q = ~Q(tasks__status=Task.Status.DONE)
    people = (
        Worker.objects.filter(is_active=True)
        .annotate(
            total=Count("tasks", filter=open_q, distinct=True),
            **{
                f"p{value}": Count("tasks", filter=open_q & Q(tasks__priority=value), distinct=True)
                for value in Task.Priority.values
            },
        )
        .filter(total__gt=0)
        .order_by("-total", "first_name")[:WORKLOAD_PEOPLE]
    )
    workload = {
        "labels": [str(person) for person in people],
        "series": [
            {
                "label": label,
                "data": [getattr(person, f"p{value}") for person in people],
            }
            for value, label in Task.Priority.choices
        ],
    }

    # Tasks completed per day.
    start = today - datetime.timedelta(days=TREND_DAYS - 1)
    per_day = dict(
        Task.objects.filter(status=Task.Status.DONE, completed_at__date__gte=start)
        .annotate(day=TruncDate("completed_at"))
        .values_list("day")
        .annotate(n=Count("pk"))
        .values_list("day", "n")
    )
    days = [start + datetime.timedelta(days=i) for i in range(TREND_DAYS)]
    trend = {
        "labels": [day.strftime("%d %b") for day in days],
        "data": [per_day.get(day, 0) for day in days],
    }

    return {
        "kpis": kpis,
        "statuses": statuses,
        "status_total": total,
        "workload": workload,
        "trend": trend,
        "projects": with_progress(
            Project.objects.filter(status=Project.Status.ACTIVE).select_related("team")
        ).order_by("deadline", "name"),
        "overdue": task_queryset()
        .exclude(status=Task.Status.DONE)
        .filter(deadline__lt=today)
        .order_by("deadline", "-priority")[:8],
        "my_tasks": task_queryset()
        .filter(assignees=user)
        .exclude(status=Task.Status.DONE)
        .order_by("deadline", "-priority")[:6],
        "recent": Activity.objects.select_related("actor", "task").order_by("-created_at")[:8],
    }


class HomeView(LoginRequiredMixin, TemplateView):
    """Dashboard: deadlines, workload and project progress."""

    template_name = "dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(dashboard_data(self.request.user))
        context["trend_days"] = TREND_DAYS
        return context
