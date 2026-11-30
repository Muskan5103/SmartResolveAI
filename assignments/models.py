
from django.conf import settings
from django.db import models

from complaints.models import Complaint


class Assignment(models.Model):

    class AssignmentType(models.TextChoices):
        AUTOMATIC = 'AUTOMATIC', 'Automatic'
        MANUAL = 'MANUAL', 'Manual'

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.PROTECT,
        related_name='assignments'
    )

    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='complaint_assignments'
    )

    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='made_assignments'
    )

    assignment_type = models.CharField(
        max_length=20,
        choices=AssignmentType.choices,
        default=AssignmentType.AUTOMATIC
    )

    assigned_at = models.DateTimeField(
        auto_now_add=True
    )

    is_current = models.BooleanField(default=True)


    class Meta:
        ordering = ['-assigned_at']

        indexes = [
            models.Index(
                fields=['agent', 'is_current']
            ),
            models.Index(
                fields=['complaint', 'is_current']
            ),
        ]

        constraints = [
            models.UniqueConstraint(
                fields=['complaint'],
                condition=models.Q(is_current=True),
                name='unique_current_assignment_per_complaint'
            )
        ]


    def __str__(self):
        return (
            f"{self.complaint.complaint_number} "
            f"-> {self.agent.username}"
        )
