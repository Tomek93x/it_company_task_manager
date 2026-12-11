from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Prefetch, Q
from django.utils import timezone
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from catalog import permissions
from catalog.forms import ProjectForm, TeamForm
from catalog.models import Project, Task, Team, Worker
from catalog.views.mixins import AdminRequiredMixin, FormUserMixin, ProjectCreatorRequiredMixin
from catalog.views.tasks import task_queryset


def with_progress(queryset):
    """Annotate task counts: total, done and overdue (one query for any number of rows)."""
    done = Q(tasks__status=Task.Status.DONE)
    overdue = Q(tasks__deadline__lt=timezone.localdate()) & ~done
    return queryset.annotate(
        task_total=Count("tasks", distinct=True),
        task_done=Count("tasks", filter=done, distinct=True),
        task_overdue=Count("tasks", filter=overdue, distinct=True),
    )


class ProjectListView(LoginRequiredMixin, ListView):
    template_name = "projects/project_list.html"
    context_object_name = "projects"

    def get_queryset(self):
        qs = with_progress(Project.objects.select_related("team__leader"))
        status = self.request.GET.get("status")
        if status in Project.Status.values:
            qs = qs.filter(status=status)
        return qs.order_by("status", "deadline", "name")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["statuses"] = Project.Status.choices
        context["current_status"] = self.request.GET.get("status", "")
        context["can_create"] = permissions.can_create_project(self.request.user)
        return context


class ProjectDetailView(LoginRequiredMixin, DetailView):
    template_name = "projects/project_detail.html"
    context_object_name = "project"

    def get_queryset(self):
        return with_progress(Project.objects.select_related("team__leader"))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        project = self.object
        tasks = task_queryset().filter(project=project)
        counts = dict(
            Task.objects.filter(project=project)
            .values_list("status")
            .annotate(n=Count("pk"))
            .values_list("status", "n")
        )
        context["status_counts"] = [
            (value, label, counts.get(value, 0)) for value, label in Task.Status.choices
        ]
        context["open_tasks"] = tasks.exclude(status=Task.Status.DONE)
        context["members"] = (
            project.team.members.select_related("position")
            if project.team
            else Worker.objects.none()
        )
        context["can_edit"] = permissions.can_edit_project(self.request.user, project)
        context["can_add_task"] = permissions.can_create_task(self.request.user, project)
        return context


class ProjectCreateView(ProjectCreatorRequiredMixin, FormUserMixin, CreateView):
    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def get_success_url(self):
        messages.success(self.request, "Project created.")
        return self.object.get_absolute_url()


class ProjectUpdateView(LoginRequiredMixin, FormUserMixin, UpdateView):
    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def get_object(self, queryset=None):
        project = super().get_object(queryset)
        if not permissions.can_edit_project(self.request.user, project):
            raise PermissionDenied
        return project

    def get_success_url(self):
        messages.success(self.request, "Project updated.")
        return self.object.get_absolute_url()


class TeamListView(LoginRequiredMixin, ListView):
    template_name = "teams/team_list.html"
    context_object_name = "teams"

    def get_queryset(self):
        return (
            Team.objects.select_related("leader")
            .prefetch_related(Prefetch("members", queryset=Worker.objects.filter(is_active=True)))
            .annotate(
                project_count=Count("projects", distinct=True),
                open_tasks=Count(
                    "projects__tasks",
                    filter=~Q(projects__tasks__status=Task.Status.DONE),
                    distinct=True,
                ),
            )
        )


class TeamDetailView(LoginRequiredMixin, DetailView):
    template_name = "teams/team_detail.html"
    context_object_name = "team"

    def get_queryset(self):
        return Team.objects.select_related("leader")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        open_filter = ~Q(tasks__status=Task.Status.DONE)
        context["members"] = (
            self.object.members.filter(is_active=True)
            .select_related("position")
            .annotate(open_tasks=Count("tasks", filter=open_filter, distinct=True))
        )
        context["projects"] = with_progress(self.object.projects.all())
        return context


class TeamCreateView(AdminRequiredMixin, CreateView):
    model = Team
    form_class = TeamForm
    template_name = "teams/team_form.html"

    def get_success_url(self):
        messages.success(self.request, "Team created.")
        return self.object.get_absolute_url()


class TeamUpdateView(AdminRequiredMixin, UpdateView):
    model = Team
    form_class = TeamForm
    template_name = "teams/team_form.html"

    def get_success_url(self):
        messages.success(self.request, "Team updated.")
        return self.object.get_absolute_url()
