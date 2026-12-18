from django.urls import path
from . import views

app_name = "feedback"

urlpatterns = [
    path(
        "contact/",
        views.contact_view,
        name="contact"
    ),

    path(
        "admin/messages/",
        views.admin_contact_list,
        name="admin_contact_list"
    ),

    path(
        "admin/messages/<int:message_id>/",
        views.admin_contact_detail,
        name="admin_contact_detail"
    ),

    path(
        "admin/messages/<int:message_id>/toggle-read/",
        views.admin_contact_toggle_read,
        name="admin_contact_toggle_read"
    ),

    path(
        "admin/messages/<int:message_id>/delete/",
        views.admin_contact_delete,
        name="admin_contact_delete"
    ),

    path(
        "admin/messages/<int:message_id>/reply/",
        views.admin_contact_reply,
        name="admin_contact_reply"
    ),
]
