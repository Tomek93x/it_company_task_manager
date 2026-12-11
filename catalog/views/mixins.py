from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from catalog import permissions


def is_htmx(request):
    return request.headers.get("HX-Request") == "true"


class AdminRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """People and dictionaries: admins only (was: the "Manager" group)."""

    def test_func(self):
        return permissions.can_manage_people(self.request.user)


class TaskCreatorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return permissions.can_create_task(self.request.user) or self.request.user.team_id


class ProjectCreatorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return permissions.can_create_project(self.request.user)


class FormUserMixin:
    """Pass the signed-in user to forms that check permissions."""

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs
