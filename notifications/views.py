from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import ListView

from notifications.models import Notification


def user_notifications(user):
    return Notification.objects.filter(recipient=user).select_related("actor", "task")


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = "notifications/list.html"
    context_object_name = "notifications"
    paginate_by = 30

    def get_queryset(self):
        qs = user_notifications(self.request.user)
        if self.request.GET.get("unread"):
            qs = qs.filter(read_at__isnull=True)
        return qs


class NotificationOpenView(LoginRequiredMixin, View):
    """Mark as read and go to the task."""

    def get(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        if notification.task_id:
            return redirect("task_detail", pk=notification.task_id)
        return redirect("notifications")


class NotificationReadAllView(LoginRequiredMixin, View):
    def post(self, request):
        Notification.objects.filter(recipient=request.user, read_at__isnull=True).update(
            read_at=timezone.now()
        )
        if request.headers.get("HX-Request") == "true":
            return bell(request)
        target = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(target, {request.get_host()}):
            target = "notifications"
        return redirect(target)


def bell(request):
    """The bell with the unread count and the latest few (polled by HTMX)."""
    if not request.user.is_authenticated:
        return render(request, "notifications/_bell.html", {"unread": 0, "latest": []})
    notifications = user_notifications(request.user)
    return render(
        request,
        "notifications/_bell.html",
        {
            "unread": notifications.filter(read_at__isnull=True).count(),
            "latest": notifications[:6],
        },
    )
