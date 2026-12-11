import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Position(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Position"
        verbose_name_plural = "Positions"

    def __str__(self):
        return self.name


class TaskType(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Task Type"
        verbose_name_plural = "Task Types"

    def __str__(self):
        return self.name


class Worker(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        LEAD = "lead", "Team lead"
        MEMBER = "member", "Member"

    position = models.ForeignKey(
        Position,
        on_delete=models.SET_NULL,
        related_name="workers",
        null=True,
        blank=True,
    )
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    team = models.ForeignKey(
        "Team",
        on_delete=models.SET_NULL,
        related_name="members",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["username"]
        verbose_name = "Worker"
        verbose_name_plural = "Workers"

    def __str__(self):
        full_name = f"{self.first_name} {self.last_name}".strip()
        return full_name if full_name else self.username

    def get_absolute_url(self):
        return reverse("worker_detail", args=[self.pk])

    @property
    def is_admin(self):
        return self.is_superuser or self.role == self.Role.ADMIN

    @property
    def is_lead(self):
        return self.role == self.Role.LEAD

    @property
    def initials(self):
        letters = (self.first_name[:1] + self.last_name[:1]) or self.username[:2]
        return letters.upper()


class Team(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    leader = models.ForeignKey(
        Worker,
        on_delete=models.SET_NULL,
        related_name="led_teams",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("team_detail", args=[self.pk])


class Project(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ON_HOLD = "on_hold", "On hold"
        COMPLETED = "completed", "Completed"

    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True)
    team = models.ForeignKey(
        Team,
        on_delete=models.SET_NULL,
        related_name="projects",
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    start_date = models.DateField(null=True, blank=True)
    deadline = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("project_detail", args=[self.pk])


class Label(models.Model):
    class Color(models.TextChoices):
        SLATE = "slate", "Slate"
        RED = "red", "Red"
        AMBER = "amber", "Amber"
        GREEN = "green", "Green"
        SKY = "sky", "Sky"
        VIOLET = "violet", "Violet"
        PINK = "pink", "Pink"

    name = models.CharField(max_length=40, unique=True)
    color = models.CharField(max_length=10, choices=Color.choices, default=Color.SLATE)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Task(models.Model):
    class Status(models.TextChoices):
        TODO = "todo", "To do"
        IN_PROGRESS = "in_progress", "In progress"
        REVIEW = "review", "Review"
        DONE = "done", "Done"

    class Priority(models.IntegerChoices):
        # Stored as numbers so the database orders them by importance.
        LOW = 1, "Low"
        NORMAL = 2, "Normal"
        HIGH = 3, "High"
        URGENT = 4, "Urgent"

    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    deadline = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.TODO)
    priority = models.PositiveSmallIntegerField(
        choices=Priority.choices,
        default=Priority.NORMAL,
    )
    task_type = models.ForeignKey(
        TaskType,
        on_delete=models.SET_NULL,
        related_name="tasks",
        null=True,
        blank=True,
    )
    assignees = models.ManyToManyField(
        Worker,
        related_name="tasks",
        blank=True,
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="tasks",
        null=True,
        blank=True,
    )
    labels = models.ManyToManyField(Label, related_name="tasks", blank=True)
    # Position inside its Kanban column (lower first).
    board_order = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(
        Worker,
        on_delete=models.SET_NULL,
        related_name="created_tasks",
        null=True,
        blank=True,
    )
    # A default instead of auto_now_add: existing rows get the migration time.
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["deadline", "-priority", "pk"]
        verbose_name = "Task"
        verbose_name_plural = "Tasks"
        indexes = [
            models.Index(fields=["status", "deadline"]),
            models.Index(fields=["project", "status", "board_order"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.get_priority_display()})"

    def save(self, *args, **kwargs):
        # completed_at always matches the status (dashboard: "done this week").
        if self.status == self.Status.DONE and self.completed_at is None:
            self.completed_at = timezone.now()
        elif self.status != self.Status.DONE:
            self.completed_at = None
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "status" in update_fields:
            kwargs["update_fields"] = {*update_fields, "completed_at"}
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("task_detail", args=[self.pk])

    @property
    def is_completed(self):
        """Kept from the first version, where completion was a boolean."""
        return self.status == self.Status.DONE

    @property
    def is_overdue(self):
        return not self.is_completed and self.deadline < timezone.localdate()

    @property
    def is_due_soon(self):
        days_left = (self.deadline - timezone.localdate()).days
        return not self.is_completed and 0 <= days_left <= 2


class TaskComment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments"
    )
    text = models.TextField()
    created = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-created"]
        verbose_name = "Task Comment"
        verbose_name_plural = "Task Comments"

    def __str__(self):
        return f"{self.author}: {self.text[:30]}"


def attachment_path(instance, filename):
    return f"attachments/{instance.task_id}/{uuid.uuid4().hex[:12]}/{filename}"


class Attachment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to=attachment_path, max_length=255)
    name = models.CharField(max_length=255)
    size = models.PositiveIntegerField()
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="attachments",
        null=True,
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.name


class Activity(models.Model):
    """One entry of a task's change history (activity log)."""

    class Verb(models.TextChoices):
        CREATED = "created", "created the task"
        UPDATED = "updated", "updated"
        MOVED = "moved", "moved"
        COMMENTED = "commented", "commented"
        ATTACHED = "attached", "attached a file"
        DETACHED = "detached", "removed a file"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="activities")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="activities",
        null=True,
    )
    verb = models.CharField(max_length=12, choices=Verb.choices)
    # {"field label": [old, new]} for updates; {"name": ...} for files.
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name_plural = "Activities"

    def __str__(self):
        return f"{self.actor} {self.get_verb_display()} {self.task}"
