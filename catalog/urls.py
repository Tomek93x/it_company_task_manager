"""URL configuration for the catalog app."""

from django.urls import path
from django.views.generic import RedirectView

from catalog import views

urlpatterns = [
    path("", views.home, name="home"),
    path("demo/", views.demo_login, name="demo_login"),
    # Kanban board
    path("board/", views.BoardView.as_view(), name="board"),
    path("board/move/", views.BoardMoveView.as_view(), name="board_move"),
    # Tasks
    path("tasks/", views.TaskListView.as_view(), name="tasks"),
    path("tasks/new/", views.TaskCreateView.as_view(), name="add_task"),
    path("tasks/<int:pk>/", views.TaskDetailView.as_view(), name="task_detail"),
    path("tasks/<int:pk>/edit/", views.TaskUpdateView.as_view(), name="task_edit"),
    path("tasks/<int:pk>/delete/", views.TaskDeleteView.as_view(), name="task_delete"),
    path("tasks/<int:pk>/activity/", views.TaskActivityView.as_view(), name="task_activity"),
    path(
        "tasks/<int:pk>/attachments/",
        views.AttachmentUploadView.as_view(),
        name="attachment_upload",
    ),
    path(
        "attachments/<int:pk>/",
        views.AttachmentDownloadView.as_view(),
        name="attachment_download",
    ),
    path(
        "attachments/<int:pk>/delete/",
        views.AttachmentDeleteView.as_view(),
        name="attachment_delete",
    ),
    # Projects and teams
    path("projects/", views.ProjectListView.as_view(), name="projects"),
    path("projects/new/", views.ProjectCreateView.as_view(), name="project_create"),
    path("projects/<int:pk>/", views.ProjectDetailView.as_view(), name="project_detail"),
    path("projects/<int:pk>/edit/", views.ProjectUpdateView.as_view(), name="project_edit"),
    path("teams/", views.TeamListView.as_view(), name="teams"),
    path("teams/new/", views.TeamCreateView.as_view(), name="team_create"),
    path("teams/<int:pk>/", views.TeamDetailView.as_view(), name="team_detail"),
    path("teams/<int:pk>/edit/", views.TeamUpdateView.as_view(), name="team_edit"),
    # People and dictionaries
    path("people/", views.WorkerListView.as_view(), name="workers"),
    path("people/new/", views.AddWorkerView.as_view(), name="add_worker"),
    path("people/<int:pk>/", views.WorkerDetailView.as_view(), name="worker_detail"),
    path("people/<int:pk>/edit/", views.WorkerUpdateView.as_view(), name="worker_edit"),
    path("settings/", views.SettingsView.as_view(), name="settings"),
    path("settings/positions/new/", views.AddPositionView.as_view(), name="add_position"),
    path("settings/task-types/new/", views.AddTaskTypeView.as_view(), name="add_task_type"),
    path("settings/labels/new/", views.AddLabelView.as_view(), name="add_label"),
    # Addresses from the first version
    path("tasks-list/", views.legacy_task_list),
    path("add-task/", RedirectView.as_view(pattern_name="add_task", permanent=True)),
    path("add-worker/", RedirectView.as_view(pattern_name="add_worker", permanent=True)),
    path("add-position/", RedirectView.as_view(pattern_name="add_position", permanent=True)),
    path("add-task-type/", RedirectView.as_view(pattern_name="add_task_type", permanent=True)),
]
