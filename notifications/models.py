
from django.db import models
from django.conf import settings


class Notification(models.Model):

    class NotificationType(models.TextChoices):
        COMPLAINT_ASSIGNED = "COMPLAINT_ASSIGNED", "Complaint Assigned"
        COMPLAINT_REASSIGNED = "COMPLAINT_REASSIGNED", "Complaint Reassigned"
        STATUS_UPDATED = "STATUS_UPDATED", "Status Updated"
        PUBLIC_UPDATE = "PUBLIC_UPDATE", "New Public Update"
        ANNOUNCEMENT = "ANNOUNCEMENT", "Announcement"
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications"
    )

    complaint = models.ForeignKey(
        "complaints.Complaint",
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True
    )

    notification_type = models.CharField(
        max_length=30,
        choices=NotificationType.choices
    )

    title = models.CharField(max_length=200)

    message = models.TextField()

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["recipient", "is_read"]
            ),
            models.Index(
                fields=["recipient", "-created_at"]
            ),
        ]

    def __str__(self):
        return f"{self.title} - {self.recipient.username}"


class Announcement(models.Model):

    class TargetRole(models.TextChoices):
        ALL = "ALL", "All Users"
        ADMIN = "ADMIN", "Administrators"
        MANAGER = "MANAGER", "Managers"
        AGENT = "AGENT", "Agents"
        USER = "USER", "Customers"

    title = models.CharField(max_length=200)

    message = models.TextField()

    target_role = models.CharField(
        max_length=20,
        choices=TargetRole.choices,
        default=TargetRole.ALL
    )

    department = models.ForeignKey(
        "departments.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="announcements"
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_announcements"
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title
