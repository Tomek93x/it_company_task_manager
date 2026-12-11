from django.urls import path

from notifications import views

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="notifications"),
    path("bell/", views.bell, name="notifications_bell"),
    path("read-all/", views.NotificationReadAllView.as_view(), name="notifications_read_all"),
    path("<int:pk>/", views.NotificationOpenView.as_view(), name="notification_open"),
]
