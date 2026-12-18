from django.urls import path
from . import views

app_name = "audit"

urlpatterns = [
    path(
        "admin/logs/",
        views.admin_audit_list,
        name="admin_audit_list"
    ),
    path(
        "admin/logs/export/csv/",
        views.export_audit_csv,
        name="export_audit_csv"
    ),
    path(
        "admin/logs/export/excel/",
        views.export_audit_excel,
        name="export_audit_excel"
    ),
]
