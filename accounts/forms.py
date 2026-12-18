
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.db import transaction
from departments.models import Department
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



from django import forms
from django.contrib.auth.password_validation import validate_password

from .models import User


class AdminUserCreateForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
        validators=[validate_password]
    )
    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "role",
            "is_active",
        ]

    def clean(self):
        cleaned_data = super().clean()

        if cleaned_data.get("password1") != cleaned_data.get("password2"):
            self.add_error("password2", "Passwords do not match.")

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])

        if commit:
            user.save()

        return user


class AdminUserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "role",
            "is_active",
        ]


class AdminManagerCreateForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Password",
        validators=[validate_password],
        widget=forms.PasswordInput(attrs={"class": "form-control"})
    )
    password2 = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={"class": "form-control"})
    )

    departments = forms.ModelMultipleChoiceField(
        queryset=Department.objects.filter(is_active=True),
        required=False,
        widget=forms.SelectMultiple(attrs={"class": "form-select"})
    )

    class Meta:
        model = User
        fields = [
            "username", "first_name", "last_name",
            "email", "phone", "is_active"
        ]
        widgets = {
            "username": forms.TextInput(attrs={"class": "form-control"}),
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean(self):
        cleaned_data = super().clean()

        if cleaned_data.get("password1") != cleaned_data.get("password2"):
            self.add_error("password2", "Passwords do not match.")

        departments = cleaned_data.get("departments", [])
        for department in departments:
            if department.manager_id:
                self.add_error(
                    "departments",
                    f"{department.name} already has a manager assigned."
                )

        return cleaned_data

    @transaction.atomic
    def save(self, commit=True):
        manager = super().save(commit=False)
        manager.role = User.Role.MANAGER
        manager.set_password(self.cleaned_data["password1"])

        if commit:
            manager.save()
            for department in self.cleaned_data["departments"]:
                department.manager = manager
                department.save(update_fields=["manager"])

        return manager


class AdminManagerUpdateForm(forms.ModelForm):
    departments = forms.ModelMultipleChoiceField(
        queryset=Department.objects.filter(is_active=True),
        required=False,
        widget=forms.SelectMultiple(attrs={"class": "form-select"})
    )

    class Meta:
        model = User
        fields = [
            "username", "first_name", "last_name",
            "email", "phone", "is_active"
        ]
        widgets = {
            "username": forms.TextInput(attrs={"class": "form-control"}),
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["departments"].queryset = Department.objects.filter(
            is_active=True
        )

        if self.instance and self.instance.pk:
            self.fields["departments"].initial = Department.objects.filter(
                manager=self.instance,
                is_active=True
            )

    def clean(self):
        cleaned_data = super().clean()

        departments = cleaned_data.get("departments", [])
        for department in departments:
            if department.manager_id and department.manager_id != self.instance.pk:
                self.add_error(
                    "departments",
                    f"{department.name} is assigned to another manager."
                )

        return cleaned_data

    @transaction.atomic
    def save(self, commit=True):
        manager = super().save(commit=commit)

        if commit:
            selected_departments = self.cleaned_data["departments"]

            # Remove this manager from departments no longer selected.
            Department.objects.filter(
                manager=manager
            ).exclude(
                pk__in=selected_departments.values_list("pk", flat=True)
            ).update(manager=None)

            # Assign selected departments to this manager.
            selected_departments.update(manager=manager)

        return manager
