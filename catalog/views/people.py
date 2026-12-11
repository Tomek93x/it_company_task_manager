from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from catalog.forms import LabelForm, PositionForm, TaskTypeForm, WorkerForm, WorkerUpdateForm
from catalog.models import Label, Position, Task, TaskType, Worker
from catalog.views.mixins import AdminRequiredMixin
from catalog.views.tasks import task_queryset

OPEN = ~Q(tasks__status=Task.Status.DONE)


class WorkerListView(LoginRequiredMixin, ListView):
    template_name = "people/worker_list.html"
    context_object_name = "workers"
    paginate_by = 24

    def get_queryset(self):
        qs = (
            Worker.objects.filter(is_active=True)
            .select_related("position", "team")
            .annotate(open_tasks=Count("tasks", filter=OPEN, distinct=True))
            .order_by("first_name", "last_name", "username")
        )
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(username__icontains=q)
                | Q(position__name__icontains=q)
                | Q(team__name__icontains=q)
            )
        return qs


class WorkerDetailView(LoginRequiredMixin, DetailView):
    model = Worker
    template_name = "people/worker_detail.html"
    context_object_name = "worker"

    def get_queryset(self):
        return Worker.objects.select_related("position", "team")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tasks = task_queryset().filter(assignees=self.object)
        context["open_tasks"] = tasks.exclude(status=Task.Status.DONE)
        context["done_tasks"] = tasks.filter(status=Task.Status.DONE).order_by("-completed_at")[:10]
        return context


class AddWorkerView(AdminRequiredMixin, CreateView):
    model = Worker
    form_class = WorkerForm
    template_name = "people/worker_form.html"

    def get_success_url(self):
        messages.success(self.request, f"{self.object} added.")
        return self.object.get_absolute_url()


class WorkerUpdateView(AdminRequiredMixin, UpdateView):
    model = Worker
    form_class = WorkerUpdateForm
    template_name = "people/worker_form.html"

    def get_success_url(self):
        messages.success(self.request, "Profile updated.")
        return self.object.get_absolute_url()


class SettingsView(AdminRequiredMixin, TemplateView):
    """Dictionaries: positions, task types and labels."""

    template_name = "people/settings.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["positions"] = Position.objects.annotate(count=Count("workers"))
        context["task_types"] = TaskType.objects.annotate(count=Count("tasks"))
        context["labels"] = Label.objects.annotate(count=Count("tasks"))
        return context


class DictionaryCreateView(AdminRequiredMixin, CreateView):
    template_name = "people/dictionary_form.html"
    success_url = reverse_lazy("settings")
    title = ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = self.title
        return context

    def form_valid(self, form):
        messages.success(self.request, f"{self.title} “{form.instance}” added.")
        return super().form_valid(form)


class AddPositionView(DictionaryCreateView):
    model = Position
    form_class = PositionForm
    title = "Position"


class AddTaskTypeView(DictionaryCreateView):
    model = TaskType
    form_class = TaskTypeForm
    title = "Task type"


class AddLabelView(DictionaryCreateView):
    model = Label
    form_class = LabelForm
    title = "Label"
