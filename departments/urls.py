
from django.urls import path
from . import views

app_name = "departments"

urlpatterns = [
    path(
        "manager/agents/",
        views.agent_list,
        name="agent_list"
    ),

    path(
        "manager/agents/<int:agent_id>/",
        views.agent_detail,
        name="agent_detail"
    ),

path(
    "manager/agents/performance/",
    views.agent_performance,
    name="agent_performance"
),
path(
    "manager/agents/<int:agent_id>/",
    views.agent_profile_detail,
    name="agent_profile_detail"
),
path(
    "admin/departments/",
    views.admin_department_list,
    name="admin_department_list"
),
path(
    "admin/departments/create/",
    views.admin_department_create,
    name="admin_department_create"
),
path(
    "admin/departments/<int:department_id>/edit/",
    views.admin_department_edit,
    name="admin_department_edit"
),
path(
    "admin/departments/<int:department_id>/toggle-status/",
    views.admin_department_toggle_status,
    name="admin_department_toggle_status"
),
]
