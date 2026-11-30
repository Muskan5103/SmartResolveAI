
from django import forms
from django.contrib.auth.forms import UserCreationForm

from accounts.models import User
from complaints.models import Category, Complaint

class CustomerRegistrationForm(UserCreationForm):

    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    phone = forms.CharField(max_length=15, required=False)

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
        ]

    def save(self, commit=True):
        user = super().save(commit=False)

        user.role = User.Role.USER

        if commit:
            user.save()

        return user


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.fields.values():
            field.widget.attrs.update({
                "class": "form-control"
            })


class ComplaintSubmissionForm(forms.ModelForm):

    class Meta:
        model = Complaint
        fields = [
            "title",
            "description",
            "category",
            "priority",
        ]

        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter complaint title"
            }),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 5,
                "placeholder": "Describe your issue in detail"
            }),
            "category": forms.Select(attrs={
                "class": "form-select"
            }),
            "priority": forms.Select(attrs={
                "class": "form-select"
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["category"].queryset = (
            Category.objects.filter(
                is_active=True,
                department__is_active=True
            ).select_related("department").order_by("name")
        )

    def clean_category(self):
        category = self.cleaned_data["category"]

        if not category.is_active or not category.department.is_active:
            raise forms.ValidationError(
                "This category is currently unavailable."
            )

        return category
