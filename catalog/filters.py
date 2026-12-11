"""Task search and filters, shared by the task list page and the REST API."""

import datetime

import django_filters
from django.db.models import Case, Q, When
from django.utils import timezone

from catalog.models import Label, Project, Task, Worker


class TaskFilter(django_filters.FilterSet):
    DUE_CHOICES = [
        ("overdue", "Overdue"),
        ("today", "Due today"),
        ("week", "Due in 7 days"),
        ("month", "Due in 30 days"),
    ]
    SORT_CHOICES = [
        ("deadline", "Deadline ↑"),
        ("-deadline", "Deadline ↓"),
        ("-priority", "Priority: urgent first"),
        ("priority", "Priority: low first"),
        ("-created_at", "Newest"),
        ("name", "Name A–Z"),
    ]

    q = django_filters.CharFilter(method="search", label="Search")
    status = django_filters.MultipleChoiceFilter(choices=Task.Status.choices)
    priority = django_filters.MultipleChoiceFilter(choices=Task.Priority.choices)
    assignee = django_filters.ModelChoiceFilter(
        queryset=Worker.objects.filter(is_active=True), field_name="assignees", label="Assignee"
    )
    project = django_filters.ModelChoiceFilter(queryset=Project.objects.all())
    label = django_filters.ModelChoiceFilter(
        queryset=Label.objects.all(), field_name="labels", label="Label"
    )
    due = django_filters.ChoiceFilter(choices=DUE_CHOICES, method="filter_due", label="Deadline")
    deadline_after = django_filters.DateFilter(field_name="deadline", lookup_expr="gte")
    deadline_before = django_filters.DateFilter(field_name="deadline", lookup_expr="lte")
    mine = django_filters.BooleanFilter(method="filter_mine", label="Only my tasks")
    sort = django_filters.OrderingFilter(
        fields=(
            ("deadline", "deadline"),
            ("priority", "priority"),
            ("created_at", "created_at"),
            ("name", "name"),
        ),
        label="Sort",
    )

    class Meta:
        model = Task
        fields = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        fields = self.form.fields
        for name in ("project", "assignee", "label", "due", "sort"):
            fields[name].widget.attrs["class"] = "input"
        fields["project"].empty_label = "All projects"
        fields["assignee"].empty_label = "Anyone"
        fields["label"].empty_label = "Any label"
        fields["due"].widget.choices = [("", "Any deadline"), *self.DUE_CHOICES]
        fields["sort"].widget.choices = [("", "Sort: deadline"), *self.SORT_CHOICES]
        for name in ("status", "priority"):
            fields[name].widget = django_filters.widgets.forms.CheckboxSelectMultiple(
                attrs={"class": "checkbox"}, choices=fields[name].choices
            )
        for name in ("deadline_after", "deadline_before"):
            fields[name].widget.input_type = "date"
            fields[name].widget.attrs["class"] = "input"
        fields["mine"].widget = django_filters.widgets.forms.CheckboxInput(
            attrs={"class": "checkbox"}
        )

    def search(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(
            Q(name__icontains=value)
            | Q(description__icontains=value)
            | Q(project__name__icontains=value)
        )

    def filter_due(self, queryset, name, value):
        today = timezone.localdate()
        open_tasks = queryset.exclude(status=Task.Status.DONE)
        if value == "overdue":
            return open_tasks.filter(deadline__lt=today)
        if value == "today":
            return open_tasks.filter(deadline=today)
        days = 7 if value == "week" else 30
        return open_tasks.filter(deadline__range=(today, today + datetime.timedelta(days=days)))

    def filter_mine(self, queryset, name, value):
        user = getattr(self.request, "user", None)
        if value and user is not None and user.is_authenticated:
            return queryset.filter(assignees=user)
        return queryset

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        if not self.form.cleaned_data.get("sort"):
            # Default: open tasks first, then by deadline and priority.
            queryset = queryset.order_by(
                Case(When(status=Task.Status.DONE, then=1), default=0),
                "deadline",
                "-priority",
                "pk",
            )
        return queryset

    @property
    def qs(self):
        # Filtering by an M2M (assignee, label) can repeat rows.
        queryset = super().qs
        cleaned = getattr(self.form, "cleaned_data", {})
        if cleaned.get("assignee") or cleaned.get("label"):
            queryset = queryset.distinct()
        return queryset
