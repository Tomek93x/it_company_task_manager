from rest_framework import serializers

from catalog import permissions as rules
from catalog.models import Activity, Label, Project, Task, TaskComment, TaskType, Team, Worker
from notifications.models import Notification


class WorkerSummarySerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="__str__", read_only=True)

    class Meta:
        model = Worker
        fields = ["id", "username", "name"]


class WorkerSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="__str__", read_only=True)
    position = serializers.StringRelatedField()
    team = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = Worker
        fields = ["id", "username", "name", "first_name", "last_name", "email", "position",
                  "team", "role"]  # fmt: skip


class LabelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Label
        fields = ["id", "name", "color"]


class TaskTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskType
        fields = ["id", "name"]


class TeamSerializer(serializers.ModelSerializer):
    leader = WorkerSummarySerializer(read_only=True)
    leader_id = serializers.PrimaryKeyRelatedField(
        source="leader", queryset=Worker.objects.all(), write_only=True, required=False,
        allow_null=True,
    )  # fmt: skip
    members = WorkerSummarySerializer(many=True, read_only=True)

    class Meta:
        model = Team
        fields = ["id", "name", "description", "leader", "leader_id", "members"]


class ProjectSerializer(serializers.ModelSerializer):
    task_total = serializers.IntegerField(read_only=True)
    task_done = serializers.IntegerField(read_only=True)
    progress = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = ["id", "name", "description", "team", "status", "start_date", "deadline",
                  "task_total", "task_done", "progress"]  # fmt: skip

    def get_progress(self, project) -> int:
        total = getattr(project, "task_total", 0)
        return round(100 * project.task_done / total) if total else 0

    def validate_team(self, team):
        user = self.context["request"].user
        if not rules.is_admin(user) and (team is None or team.leader_id != user.pk):
            raise serializers.ValidationError("Team leads manage projects of their own teams.")
        return team

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("deadline", getattr(self.instance, "deadline", None))
        if start and end and end < start:
            raise serializers.ValidationError({"deadline": "Cannot be before the start date."})
        return attrs


class TaskSerializer(serializers.ModelSerializer):
    assignees = WorkerSummarySerializer(many=True, read_only=True)
    assignee_ids = serializers.PrimaryKeyRelatedField(
        source="assignees", queryset=Worker.objects.filter(is_active=True), many=True,
        write_only=True, required=False,
    )  # fmt: skip
    labels = LabelSerializer(many=True, read_only=True)
    label_ids = serializers.PrimaryKeyRelatedField(
        source="labels", queryset=Label.objects.all(), many=True, write_only=True, required=False
    )
    project_name = serializers.CharField(source="project.name", read_only=True, default=None)
    created_by = WorkerSummarySerializer(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    url = serializers.CharField(source="get_absolute_url", read_only=True)

    class Meta:
        model = Task
        fields = [
            "id", "name", "description", "status", "priority", "deadline", "project",
            "project_name", "task_type", "assignees", "assignee_ids", "labels", "label_ids",
            "created_by", "created_at", "updated_at", "completed_at", "is_overdue", "url",
        ]  # fmt: skip
        read_only_fields = ["created_at", "updated_at", "completed_at"]

    def validate(self, attrs):
        # A task without a project: only admins and team leads.
        user = self.context["request"].user
        if self.instance is None and "project" not in attrs and not rules.can_create_task(user):
            raise serializers.ValidationError({"project": "Choose a project of your team."})
        return attrs

    def validate_project(self, project):
        user = self.context["request"].user
        current = getattr(self.instance, "project", None)
        if project != current and not rules.can_create_task(user, project):
            raise serializers.ValidationError("You cannot add tasks to this project.")
        return project


class MoveSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Task.Status.choices)
    position = serializers.IntegerField(
        min_value=0, required=False, help_text="Index in the target column (0 = top); default last."
    )


class CommentSerializer(serializers.ModelSerializer):
    author = WorkerSummarySerializer(read_only=True)

    class Meta:
        model = TaskComment
        fields = ["id", "author", "text", "created"]
        read_only_fields = ["created"]


class ActivitySerializer(serializers.ModelSerializer):
    actor = WorkerSummarySerializer(read_only=True)

    class Meta:
        model = Activity
        fields = ["id", "actor", "verb", "changes", "created_at"]


class NotificationSerializer(serializers.ModelSerializer):
    actor = WorkerSummarySerializer(read_only=True)
    is_read = serializers.BooleanField(read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "kind", "message", "task", "actor", "is_read", "read_at", "created_at"]
