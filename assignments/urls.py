
from django.urls import path

from . import views

app_name = "assignments"

urlpatterns = [
    path(
        "manager/",
        views.manager_dashboard,
        name="manager_dashboard"
    ),

    path(
        "manager/complaints/",
        views.complaint_list,
        name="complaint_list"
    ),

    path(
        "manager/complaints/<int:complaint_id>/",
        views.complaint_detail,
        name="complaint_detail"
    ),
]
