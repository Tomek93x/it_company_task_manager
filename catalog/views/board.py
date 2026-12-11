import datetime
import json

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseBadRequest
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from catalog import permissions, services
from catalog.models import Project, Task, Worker
from catalog.views.mixins import is_htmx
from catalog.views.tasks import task_queryset

DONE_WINDOW_DAYS = 14


class BoardView(LoginRequiredMixin, TemplateView):
    """Kanban board: one column per status, cards moved with drag and drop."""

    template_name = "board/board.html"

    def get_template_names(self):
        if is_htmx(self.request):
            return ["board/_columns.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tasks = task_queryset().order_by("board_order", "-priority", "deadline", "pk")
        project = self.request.GET.get("project", "")
        if project.isdigit():
            tasks = tasks.filter(project_id=project)
        person = self.request.GET.get("assignee", "")
        if person == "me":
            tasks = tasks.filter(assignees=self.request.user)
        elif person.isdigit():
            tasks = tasks.filter(assignees__pk=person)
        # Only recently finished work, or the Done column grows forever.
        since = timezone.now() - datetime.timedelta(days=DONE_WINDOW_DAYS)
        tasks = tasks.exclude(status=Task.Status.DONE, completed_at__lt=since)

        by_status = {value: [] for value in Task.Status.values}
        for task in tasks:
            by_status[task.status].append(task)
        context["columns"] = [
            {"status": value, "label": label, "tasks": by_status[value]}
            for value, label in Task.Status.choices
        ]
        context["projects"] = Project.objects.exclude(status=Project.Status.COMPLETED)
        context["people"] = Worker.objects.filter(is_active=True)
        context["current_project"] = project
        context["current_assignee"] = person
        context["done_window"] = DONE_WINDOW_DAYS
        return context


class BoardMoveView(LoginRequiredMixin, View):
    """Save a column after a drop: its status and the order of its cards.

    POST status=<column> order=<id>&order=<id>... (the column's cards, top to
    bottom, including the one just dropped). Cards whose status differs from
    the column's were moved into it.
    """

    def post(self, request):
        status = request.POST.get("status")
        if status not in Task.Status.values:
            return HttpResponseBadRequest("Unknown status.")
        try:
            ordered = [int(pk) for pk in request.POST.getlist("order")]
        except ValueError:
            return HttpResponseBadRequest("Invalid order.")

        tasks = {
            task.pk: task
            for task in Task.objects.filter(pk__in=ordered)
            .select_related("project")
            .prefetch_related("assignees")
        }
        moved = [task for task in tasks.values() if task.status != status]
        # A move needs edit rights on the moved cards; a reorder inside one
        # column needs them on at least one card of that column.
        allowed = (
            all(permissions.can_edit_task(request.user, task) for task in moved)
            if moved
            else any(permissions.can_edit_task(request.user, task) for task in tasks.values())
        )
        if not allowed:
            raise PermissionDenied
        for task in moved or list(tasks.values())[:1]:
            services.move_task(task, status, ordered, actor=request.user)

        response = HttpResponse(status=204)
        if moved:
            label = Task.Status(status).label
            message = (
                f"“{moved[0].name}” moved to {label}."
                if len(moved) == 1
                else f"{len(moved)} tasks moved to {label}."
            )
            response["HX-Trigger"] = json.dumps({"toast": {"message": message, "level": "success"}})
        return response
