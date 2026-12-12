"""Main URL configuration for IT Company Task Manager."""

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("api.urls")),
    path("notifications/", include("notifications.urls")),
    path("", include("catalog.urls")),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="login.html",
            redirect_authenticated_user=True,
            extra_context={"demo_enabled": settings.DEMO_ENABLED},
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(template_name="logged_out.html"), name="logout"),
]
