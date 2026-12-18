
from django.db import models
from django.conf import settings


class AuditLog(models.Model):

    class Action(models.TextChoices):
        CREATE = "CREATE", "Created"
        UPDATE = "UPDATE", "Updated"
        DELETE = "DELETE", "Deleted"
        LOGIN = "LOGIN", "Login"
        LOGOUT = "LOGOUT", "Logout"
        STATUS_CHANGE = "STATUS_CHANGE", "Status Changed"
        ASSIGN = "ASSIGN", "Assigned"
        REASSIGN = "REASSIGN", "Reassigned"
        ANNOUNCEMENT = "ANNOUNCEMENT", "Announcement Sent"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs"
    )

    action = models.CharField(
        max_length=30,
        choices=Action.choices
    )

    module = models.CharField(max_length=100)

    description = models.TextField()

    object_id = models.CharField(
        max_length=100,
        blank=True
    )

    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(fields=["-created_at"]),
            models.Index(fields=["action", "-created_at"]),
            models.Index(fields=["module", "-created_at"]),
        ]

    def __str__(self):
        username = self.user.username if self.user else "System"
        return f"{username} - {self.action} - {self.module}"
