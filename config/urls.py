
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),

    path("assignments/", include("assignments.urls")),

    path("departments/", include("departments.urls")),

    path("accounts/", include("accounts.urls")),
    path(
    "notifications/",
    include("notifications.urls")
),
path("", include("home.urls")),
path("feedback/", include("feedback.urls")),
]
