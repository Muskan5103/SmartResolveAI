from django.urls import path
from . import views

from complaints import views as complaint_admin_views


app_name = "complaints"

urlpatterns = [

path(
    "admin/categories/",
    complaint_admin_views.admin_category_list,
    name="admin_category_list"
),
path(
    "admin/categories/create/",
    complaint_admin_views.admin_category_create,
    name="admin_category_create"
),
path(
    "admin/categories/<int:category_id>/edit/",
    complaint_admin_views.admin_category_edit,
    name="admin_category_edit"
),
path(
    "admin/categories/<int:category_id>/toggle-status/",
    complaint_admin_views.admin_category_toggle_status,
    name="admin_category_toggle_status"
),
]
