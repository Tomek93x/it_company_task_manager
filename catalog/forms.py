from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import Position, Task, TaskComment, TaskType, Worker


class PositionForm(forms.ModelForm):
    class Meta:
        model = Position
        fields = ["name"]


class WorkerForm(forms.ModelForm):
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
        fields = ["username", "first_name", "last_name", "email", "position", "password"]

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


class TaskTypeForm(forms.ModelForm):
    class Meta:
        model = TaskType
        fields = ["name"]


class TaskForm(forms.ModelForm):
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
            "deadline": forms.DateInput(attrs={"type": "date"}),
        }


class TaskCommentForm(forms.ModelForm):
    class Meta:
        model = TaskComment
        fields = ["text"]
        widgets = {
            "text": forms.Textarea(
                attrs={"rows": 2, "class": "form-control", "placeholder": "Enter your comment"}
            ),
        }
