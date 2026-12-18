from django import forms

from .models import Announcement
from departments.models import Department


class AdminAnnouncementForm(forms.ModelForm):

    class Meta:
        model = Announcement

        fields = [
            "title",
            "message",
            "target_role",
            "department",
            "is_active",
        ]

        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter announcement title",
            }),

            "message": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 5,
                "placeholder": "Write your announcement...",
            }),

            "target_role": forms.Select(attrs={
                "class": "form-select",
            }),

            "department": forms.Select(attrs={
                "class": "form-select",
            }),

            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

        labels = {
            "title": "Announcement Title",
            "message": "Announcement Message",
            "target_role": "Send To",
            "department": "Target Department",
            "is_active": "Active Announcement",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["department"].queryset = (
            Department.objects.filter(is_active=True).order_by("name")
        )

        self.fields["department"].required = False

    def clean(self):
        cleaned_data = super().clean()

        target_role = cleaned_data.get("target_role")
        department = cleaned_data.get("department")

        if department and target_role != Announcement.TargetRole.AGENT:
            raise forms.ValidationError(
                "Department targeting is currently supported only for agents."
            )

        return cleaned_data
