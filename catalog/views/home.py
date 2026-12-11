from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView

from catalog.models import Task
from catalog.views.tasks import task_queryset


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["my_tasks"] = (
            task_queryset().filter(assignees=self.request.user).exclude(status=Task.Status.DONE)
        )
        return context
