from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from catalog import permissions, services
from catalog.filters import TaskFilter
from catalog.forms import AttachmentForm, TaskCommentForm, TaskForm
from catalog.models import Attachment, Project, Task
from catalog.views.mixins import FormUserMixin, TaskCreatorRequiredMixin, is_htmx


def task_queryset():
    """Tasks with everything a task card or row shows, in a fixed number of queries."""
    return (
        Task.objects.select_related("project", "task_type")
        .prefetch_related("assignees", "labels")
        .annotate(comment_count=Count("comments", distinct=True))
        # Explicit: with GROUP BY (the annotation) Meta.ordering is not applied.
        .order_by(*Task._meta.ordering)
    )


class TaskListView(LoginRequiredMixin, ListView):
    model = Task
    template_name = "tasks/task_list.html"
    context_object_name = "tasks"
    paginate_by = 20

    def get_queryset(self):
        self.filterset = TaskFilter(
            self.request.GET, queryset=task_queryset(), request=self.request
        )
        return self.filterset.qs

    def get_template_names(self):
        if is_htmx(self.request) and not self.request.headers.get("HX-Boosted"):
            return ["tasks/_task_results.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter"] = self.filterset
        context["q"] = self.request.GET.get("q", "")
        context["sort"] = self.request.GET.get("sort", "")
        context["active_filters"] = sum(
            1
            for key in ("status", "priority", "assignee", "project", "label", "due", "mine")
            if self.request.GET.getlist(key) not in ([], [""])
        )
        return context


class TaskDetailView(LoginRequiredMixin, DetailView):
    model = Task
    template_name = "tasks/task_detail.html"
    context_object_name = "task"

    def get_queryset(self):
        return Task.objects.select_related(
            "project__team", "task_type", "created_by"
        ).prefetch_related("assignees", "labels")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        task = self.object
        context["comments"] = task.comments.select_related("author").order_by("-created")
        context["attachments"] = task.attachments.select_related("uploaded_by")
        context["activities"] = task.activities.select_related("actor")[:50]
        context.setdefault("form", TaskCommentForm())
        context.setdefault("attachment_form", AttachmentForm())
        context["can_edit"] = permissions.can_edit_task(self.request.user, task)
        context["can_delete"] = permissions.can_delete_task(self.request.user, task)
        context["max_upload"] = settings.ATTACHMENT_MAX_BYTES
        return context

    def post(self, request, *args, **kwargs):
        """Add a comment (plain form post; with HTMX only the comments part is returned)."""
        self.object = self.get_object()
        form = TaskCommentForm(request.POST)
        if form.is_valid():
            services.add_comment(self.object, request.user, form.cleaned_data["text"])
            if is_htmx(request):
                return render_comments(request, self.object, TaskCommentForm())
            return redirect("task_detail", pk=self.object.pk)
        if is_htmx(request):
            return render_comments(request, self.object, form)
        return self.render_to_response(self.get_context_data(form=form))


def render_comments(request, task, form):
    response = render(
        request,
        "tasks/_comments.html",
        {
            "task": task,
            "comments": task.comments.select_related("author").order_by("-created"),
            "form": form,
        },
    )
    response["HX-Trigger"] = "activity-changed"
    return response


class TaskCreateView(TaskCreatorRequiredMixin, FormUserMixin, CreateView):
    model = Task
    form_class = TaskForm
    template_name = "tasks/task_form.html"

    def get_initial(self):
        initial = super().get_initial()
        project = self.request.GET.get("project")
        if project and project.isdigit():
            initial["project"] = get_object_or_404(Project, pk=project)
        if self.request.GET.get("status") in Task.Status.values:
            initial["status"] = self.request.GET["status"]
        initial["assignees"] = [self.request.user]
        return initial

    def form_valid(self, form):
        self.object = services.create_task(form, actor=self.request.user)
        messages.success(self.request, "Task created.")
        return redirect(self.object)


class TaskUpdateView(LoginRequiredMixin, FormUserMixin, UpdateView):
    model = Task
    form_class = TaskForm
    template_name = "tasks/task_form.html"

    def get_object(self, queryset=None):
        task = super().get_object(queryset)
        if not permissions.can_edit_task(self.request.user, task):
            raise PermissionDenied
        return task

    def form_valid(self, form):
        self.object = services.update_task(self.object, form, actor=self.request.user)
        messages.success(self.request, "Task updated.")
        return redirect(self.object)


class TaskDeleteView(LoginRequiredMixin, DeleteView):
    model = Task
    template_name = "tasks/task_confirm_delete.html"
    success_url = reverse_lazy("tasks")

    def get_object(self, queryset=None):
        task = super().get_object(queryset)
        if not permissions.can_delete_task(self.request.user, task):
            raise PermissionDenied
        return task

    def form_valid(self, form):
        messages.success(self.request, f"Task “{self.object.name}” deleted.")
        return super().form_valid(form)


class AttachmentUploadView(LoginRequiredMixin, View):
    def post(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        form = AttachmentForm(request.POST, request.FILES)
        if form.is_valid():
            services.add_attachment(task, form.cleaned_data["file"], request.user)
            if not is_htmx(request):
                messages.success(request, "File uploaded.")
        elif not is_htmx(request):
            messages.error(request, " ".join(form.errors.get("file", ["Upload failed."])))
        if is_htmx(request):
            response = render(
                request,
                "tasks/_attachments.html",
                {
                    "task": task,
                    "attachments": task.attachments.select_related("uploaded_by"),
                    "attachment_form": form if form.errors else AttachmentForm(),
                    "max_upload": settings.ATTACHMENT_MAX_BYTES,
                },
            )
            response["HX-Trigger"] = "activity-changed"
            return response
        return redirect(task)


class AttachmentDownloadView(LoginRequiredMixin, View):
    """Files are not public: only signed-in users can download them."""

    def get(self, request, pk):
        attachment = get_object_or_404(Attachment, pk=pk)
        return FileResponse(
            attachment.file.open("rb"), as_attachment=True, filename=attachment.name
        )


class AttachmentDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        attachment = get_object_or_404(Attachment.objects.select_related("task"), pk=pk)
        if not permissions.can_delete_attachment(request.user, attachment):
            raise PermissionDenied
        task = attachment.task
        services.delete_attachment(attachment, request.user)
        if is_htmx(request):
            response = HttpResponse("")
            response["HX-Trigger"] = "activity-changed"
            return response
        messages.success(request, "File removed.")
        return redirect(task)


class TaskActivityView(LoginRequiredMixin, View):
    """The activity timeline alone (refreshed by HTMX after a change)."""

    def get(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        return render(
            request,
            "tasks/_activity.html",
            {"task": task, "activities": task.activities.select_related("actor")[:50]},
        )


def legacy_task_list(request):
    """/tasks-list/ from the first version."""
    query = request.GET.urlencode()
    return redirect(reverse("tasks") + (f"?{query}" if query else ""), permanent=True)
