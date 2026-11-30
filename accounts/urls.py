from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path(
        "login/",
        views.user_login,
        name="login"
    ),

    path(
        "logout/",
        views.user_logout,
        name="logout"
    ),

    path(
        "agent/dashboard/",
        views.agent_dashboard,
        name="agent_dashboard"
    ),
     path(
        "agent/complaints/",
        views.agent_complaints,
        name="agent_complaints"
    ),
    path(
    "agent/complaints/<int:complaint_id>/",
    views.agent_complaint_detail,
    name="agent_complaint_detail"
),
path(
    "register/",
    views.customer_register,
    name="customer_register"
),
path(
    "customer/dashboard/",
    views.customer_dashboard,
    name="customer_dashboard"
),
path(
    "customer/complaints/",
    views.customer_complaints,
    name="customer_complaints"
),
path(
    "customer/complaints/submit/",
    views.customer_submit_complaint,
    name="customer_submit_complaint"
),
path(
    "customer/complaints/<int:complaint_id>/",
    views.customer_complaint_detail,
    name="customer_complaint_detail"
),
]
