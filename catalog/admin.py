from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    Activity,
    Attachment,
    Label,
    Position,
    Project,
    Task,
    TaskComment,
    TaskType,
    Team,
    Worker,
)

admin.site.register(Position)
admin.site.register(TaskType)


@admin.register(Worker)
class WorkerAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "position", "team", "role", "is_staff")
    list_filter = ("role", "team", "position", "is_staff", "is_active")
    list_select_related = ("position", "team")
    fieldsets = (
        *UserAdmin.fieldsets,
        ("Company", {"fields": ("position", "team", "role")}),
    )
    add_fieldsets = (
        *UserAdmin.add_fieldsets,
        ("Company", {"fields": ("first_name", "last_name", "position", "team", "role")}),
    )


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "leader")
    list_select_related = ("leader",)
    search_fields = ("name",)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "team", "status", "deadline")
    list_filter = ("status", "team")
    list_select_related = ("team",)
    search_fields = ("name",)


@admin.register(Label)
class LabelAdmin(admin.ModelAdmin):
    list_display = ("name", "color")


class CommentInline(admin.TabularInline):
    model = TaskComment
    extra = 0
    raw_id_fields = ("author",)


class AttachmentInline(admin.TabularInline):
    model = Attachment
    extra = 0
    raw_id_fields = ("uploaded_by",)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "status", "priority", "deadline")
    list_filter = ("status", "priority", "project", "task_type", "labels")
    list_select_related = ("project",)
    search_fields = ("name", "description")
    filter_horizontal = ("assignees", "labels")
    raw_id_fields = ("created_by",)
    date_hierarchy = "deadline"
    inlines = (CommentInline, AttachmentInline)


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "verb", "task")
    list_filter = ("verb",)
    list_select_related = ("actor", "task")
    raw_id_fields = ("task", "actor")
