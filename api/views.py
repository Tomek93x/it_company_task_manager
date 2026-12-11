from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import filters, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api import serializers
from api.permissions import AdminWriteOrReadOnly, ProjectPermission, TaskPermission
from catalog import services
from catalog.filters import TaskFilter
from catalog.models import Label, Project, Task, TaskType, Team, Worker
from catalog.views.projects import with_progress
from catalog.views.tasks import task_queryset
from notifications.models import Notification


@extend_schema(tags=["me"])
class MeView(APIView):
    """The signed-in user."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=serializers.WorkerSerializer)
    def get(self, request):
        user = Worker.objects.select_related("position").get(pk=request.user.pk)
        return Response(serializers.WorkerSerializer(user).data)


@extend_schema_view(
    list=extend_schema(summary="List tasks (search, filters, sorting)"),
    create=extend_schema(summary="Create a task"),
    retrieve=extend_schema(summary="Get a task"),
    partial_update=extend_schema(summary="Change some fields of a task"),
    update=extend_schema(summary="Replace a task"),
    destroy=extend_schema(summary="Delete a task (admins and team leads)"),
)
@extend_schema(tags=["tasks"])
class TaskViewSet(viewsets.ModelViewSet):
    """Tasks. Changes are recorded in the activity log and notify the people involved."""

    serializer_class = serializers.TaskSerializer
    permission_classes = [TaskPermission]
    filter_backends = [DjangoFilterBackend]
    filterset_class = TaskFilter

    def get_queryset(self):
        return task_queryset().select_related("created_by")

    def perform_create(self, serializer):
        serializer.instance = services.create_task(serializer, actor=self.request.user)

    def perform_update(self, serializer):
        services.update_task(serializer.instance, serializer, actor=self.request.user)

    @extend_schema(
        summary="Move a task to a column (Kanban)",
        request=serializers.MoveSerializer,
        responses=serializers.TaskSerializer,
    )
    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        task = self.get_object()
        data = serializers.MoveSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        target = data.validated_data["status"]
        column = list(
            Task.objects.filter(status=target, project_id=task.project_id)
            .exclude(pk=task.pk)
            .order_by("board_order", "pk")
            .values_list("pk", flat=True)
        )
        position = data.validated_data.get("position", len(column))
        column.insert(min(position, len(column)), task.pk)
        services.move_task(task, target, column, actor=request.user)
        return Response(self.get_serializer(self.get_queryset().get(pk=task.pk)).data)

    @extend_schema(
        summary="Comments of a task; POST adds one",
        request=serializers.CommentSerializer,
        responses=serializers.CommentSerializer(many=True),
    )
    @action(detail=True, methods=["get", "post"])
    def comments(self, request, pk=None):
        task = self.get_object()
        if request.method == "POST":
            data = serializers.CommentSerializer(data=request.data)
            data.is_valid(raise_exception=True)
            comment = services.add_comment(task, request.user, data.validated_data["text"])
            return Response(
                serializers.CommentSerializer(comment).data, status=status.HTTP_201_CREATED
            )
        comments = task.comments.select_related("author").order_by("-created")
        return Response(serializers.CommentSerializer(comments, many=True).data)

    @extend_schema(
        summary="Activity log of a task", responses=serializers.ActivitySerializer(many=True)
    )
    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        task = self.get_object()
        entries = task.activities.select_related("actor")[:100]
        return Response(serializers.ActivitySerializer(entries, many=True).data)


@extend_schema(tags=["projects"])
class ProjectViewSet(viewsets.ModelViewSet):
    """Projects with task counts. Team leads manage their own teams' projects."""

    serializer_class = serializers.ProjectSerializer
    permission_classes = [ProjectPermission]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "deadline", "status"]

    def get_queryset(self):
        return with_progress(Project.objects.all()).order_by("name")


@extend_schema(tags=["teams"])
class TeamViewSet(viewsets.ModelViewSet):
    serializer_class = serializers.TeamSerializer
    permission_classes = [AdminWriteOrReadOnly]

    def get_queryset(self):
        return Team.objects.select_related("leader").prefetch_related(
            Prefetch("members", queryset=Worker.objects.filter(is_active=True))
        )


@extend_schema(tags=["people"])
class WorkerViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = serializers.WorkerSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter]
    search_fields = ["username", "first_name", "last_name"]

    def get_queryset(self):
        return Worker.objects.filter(is_active=True).select_related("position")


@extend_schema(tags=["dictionaries"])
class LabelViewSet(viewsets.ModelViewSet):
    queryset = Label.objects.all()
    serializer_class = serializers.LabelSerializer
    permission_classes = [AdminWriteOrReadOnly]
    pagination_class = None


@extend_schema(tags=["dictionaries"])
class TaskTypeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = TaskType.objects.all()
    serializer_class = serializers.TaskTypeSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None


@extend_schema(tags=["notifications"])
class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """The signed-in user's notifications."""

    queryset = Notification.objects.none()  # for the schema; see get_queryset
    serializer_class = serializers.NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Notification.objects.filter(recipient=self.request.user).select_related("actor")
        if self.request.query_params.get("unread") in ("1", "true"):
            qs = qs.filter(read_at__isnull=True)
        return qs

    @extend_schema(
        summary="Mark one as read", request=None, responses=serializers.NotificationSerializer
    )
    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        notification = get_object_or_404(self.get_queryset(), pk=pk)
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response(self.get_serializer(notification).data)

    @extend_schema(
        summary="Mark all as read",
        request=None,
        responses={200: OpenApiResponse(description='{"updated": <count>}')},
    )
    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        updated = self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response({"updated": updated})
