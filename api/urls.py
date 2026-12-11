from django.urls import include, path
from drf_spectacular.utils import extend_schema
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.routers import DefaultRouter

from api import views

router = DefaultRouter()
router.register("tasks", views.TaskViewSet, basename="task")
router.register("projects", views.ProjectViewSet, basename="project")
router.register("teams", views.TeamViewSet, basename="team")
router.register("workers", views.WorkerViewSet, basename="worker")
router.register("labels", views.LabelViewSet, basename="label")
router.register("task-types", views.TaskTypeViewSet, basename="tasktype")
router.register("notifications", views.NotificationViewSet, basename="notification")


@extend_schema(tags=["auth"], summary="Exchange username and password for an API token")
class TokenView(ObtainAuthToken):
    pass


urlpatterns = [
    path("", include(router.urls)),
    path("me/", views.MeView.as_view(), name="api-me"),
    path("auth/token/", TokenView.as_view(), name="api-token"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
