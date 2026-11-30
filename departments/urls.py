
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

]
