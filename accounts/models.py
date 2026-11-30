from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):

    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Admin'
        MANAGER = 'MANAGER', 'Department Manager'
        AGENT = 'AGENT', 'Support Agent'
        USER = 'USER', 'Registered User'

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.USER
    )

    phone = models.CharField(
        max_length=15,
        blank=True,
        null=True
    )

    def __str__(self):
        return f"{self.username} ({self.role})"
