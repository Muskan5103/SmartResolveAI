from django.urls import path
from . import views

app_name = "analytics"

urlpatterns = [
    path(
        "admin/analytics/",
        views.admin_analytics,
        name="admin_analytics"
    ),

    path(
        "admin/analytics/export/excel/",
        views.export_analytics_excel,
        name="export_analytics_excel"
    ),

    path(
        "admin/analytics/export/pdf/",
        views.export_analytics_pdf,
        name="export_analytics_pdf"
    ),
]
