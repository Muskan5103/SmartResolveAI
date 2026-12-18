
from django.urls import path
from . import views

app_name = "notifications"

urlpatterns = [
    path(
        "",
        views.notification_list,
        name="list"
    ),

    path(
        "<int:notification_id>/read/",
        views.mark_notification_read,
        name="mark_read"
    ),

    path(
        "mark-all-read/",
        views.mark_all_notifications_read,
        name="mark_all_read"
    ),
    path(
    "admin/announcements/",
    views.admin_announcement_list,
    name="admin_announcement_list"
),

path(
    "admin/announcements/create/",
    views.admin_announcement_create,
    name="admin_announcement_create"
),

path(
    "admin/announcements/<int:announcement_id>/edit/",
    views.admin_announcement_edit,
    name="admin_announcement_edit"
),

path(
    "admin/announcements/<int:announcement_id>/toggle-status/",
    views.admin_announcement_toggle_status,
    name="admin_announcement_toggle_status"
),

path(
    "admin/announcements/<int:announcement_id>/delete/",
    views.admin_announcement_delete,
    name="admin_announcement_delete"
),
]
