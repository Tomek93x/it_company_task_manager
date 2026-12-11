from pathlib import Path

from django import forms
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.template.defaultfilters import filesizeformat

from . import permissions
from .models import Label, Position, Project, Task, TaskComment, TaskType, Team, Worker


class StyledFormMixin:
    """Design-system classes on every widget, aria-invalid on fields with errors."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxSelectMultiple | forms.CheckboxInput):
                widget.attrs.setdefault("class", "checkbox")
            else:
                widget.attrs.setdefault("class", "input")
            if isinstance(widget, forms.Textarea):
                widget.attrs.setdefault("rows", 4)

    def full_clean(self):
        # Not in __init__: reading self.errors there would validate the form
        # before subclasses finish setting it up (querysets, the user).
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                self.fields[name].widget.attrs["aria-invalid"] = "true"


class PositionForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Position
        fields = ["name"]


class WorkerForm(StyledFormMixin, forms.ModelForm):
    username = forms.CharField(max_length=16)
    password = forms.CharField(
        widget=forms.PasswordInput(),
        help_text=(
            "Password must be at least 8 characters long, "
            "contain an uppercase letter, a lowercase letter, and a digit."
        ),
    )

    class Meta:
        model = Worker
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "position",
            "team",
            "role",
            "password",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].required = False

    def clean_role(self):
        return self.cleaned_data.get("role") or Worker.Role.MEMBER

    def clean_password(self):
        # The same rules as everywhere else: settings.AUTH_PASSWORD_VALIDATORS.
        password = self.cleaned_data.get("password")
        validate_password(password)
        return password

    def _post_clean(self):
        super()._post_clean()
        # Validators comparing the password with user attributes need them set.
        password = self.cleaned_data.get("password")
        if password:
            try:
                validate_password(password, self.instance)
            except ValidationError as error:
                self.add_error("password", error)

    def save(self, commit=True):
        worker = super().save(commit=False)
        worker.set_password(self.cleaned_data["password"])
        if commit:
            worker.save()
        return worker


class WorkerUpdateForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Worker
        fields = ["first_name", "last_name", "email", "position", "team", "role"]


class TaskTypeForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = TaskType
        fields = ["name"]


class LabelForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Label
        fields = ["name", "color"]


class TaskForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Task
        fields = [
            "name",
            "description",
            "project",
            "status",
            "priority",
            "deadline",
            "task_type",
            "assignees",
            "labels",
        ]
        widgets = {
            "deadline": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "assignees": forms.CheckboxSelectMultiple,
            "labels": forms.CheckboxSelectMultiple,
            "description": forms.Textarea(attrs={"rows": 6}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        # Open projects, plus the current one when editing a task of a finished project.
        self.fields["project"].queryset = Project.objects.filter(
            ~Q(status=Project.Status.COMPLETED) | Q(pk=self.instance.project_id or 0)
        )
        self.fields["assignees"].queryset = Worker.objects.filter(is_active=True).select_related(
            "team"
        )
        self.fields["task_type"].empty_label = "No type"
        self.fields["project"].empty_label = "No project"

    def clean_project(self):
        project = self.cleaned_data.get("project")
        if self.user is None or project == self.instance.project:
            return project
        if not permissions.can_create_task(self.user, project):
            raise ValidationError("You cannot add tasks to this project.")
        return project


class TaskCommentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = TaskComment
        fields = ["text"]
        labels = {"text": "Comment"}
        widgets = {
            "text": forms.Textarea(attrs={"rows": 3, "placeholder": "Write a comment…"}),
        }


class AttachmentForm(forms.Form):
    file = forms.FileField()

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > settings.ATTACHMENT_MAX_BYTES:
            raise ValidationError(
                f"The file is too large (max {filesizeformat(settings.ATTACHMENT_MAX_BYTES)})."
            )
        extension = Path(upload.name).suffix.lower().lstrip(".")
        if extension not in settings.ATTACHMENT_EXTENSIONS:
            raise ValidationError(f"Files of type .{extension or '?'} are not allowed.")
        return upload


class ProjectForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Project
        fields = ["name", "description", "team", "status", "start_date", "deadline"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "deadline": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None and not permissions.is_admin(user):
            # Team leads create and move projects only within their own teams.
            self.fields["team"].queryset = Team.objects.filter(leader=user)
            self.fields["team"].required = True

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("deadline")
        if start and end and end < start:
            self.add_error("deadline", "The deadline cannot be before the start date.")
        return cleaned


class TeamForm(StyledFormMixin, forms.ModelForm):
    members = forms.ModelMultipleChoiceField(
        queryset=Worker.objects.filter(is_active=True),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Team
        fields = ["name", "description", "leader"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["members"].initial = self.instance.members.all()

    def save(self, commit=True):
        team = super().save(commit=commit)
        if commit:
            members = set(self.cleaned_data["members"])
            if team.leader:
                members.add(team.leader)
            team.members.exclude(pk__in=[m.pk for m in members]).update(team=None)
            Worker.objects.filter(pk__in=[m.pk for m in members]).update(team=team)
            if team.leader and team.leader.role == Worker.Role.MEMBER:
                team.leader.role = Worker.Role.LEAD
                team.leader.save(update_fields=["role"])
        return team
