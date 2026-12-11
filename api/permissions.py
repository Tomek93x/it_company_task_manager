"""DRF permission classes over the shared rules in catalog.permissions."""

from rest_framework import permissions

from catalog import permissions as rules


class TaskPermission(permissions.IsAuthenticated):
    """Read: everyone signed in. Change: as in the UI. Delete: admins and team leads."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if view.action == "destroy":
            return rules.can_delete_task(request.user, obj)
        if view.action in ("comments", "activity"):
            return True
        return rules.can_edit_task(request.user, obj)


class ProjectPermission(permissions.IsAuthenticated):
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if view.action == "create":
            return rules.can_create_project(request.user)
        return True

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if view.action == "destroy":
            return rules.is_admin(request.user)
        return rules.can_edit_project(request.user, obj)


class AdminWriteOrReadOnly(permissions.IsAuthenticated):
    """Teams and labels: everyone reads, admins change."""

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.method in permissions.SAFE_METHODS or rules.is_admin(request.user)
