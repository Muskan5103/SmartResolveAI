
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db import models, transaction
from .models import Department, AgentProfile

User = get_user_model()


class AdminDepartmentForm(forms.ModelForm):

    class Meta:
        model = Department
        fields = [
            "name",
            "description",
            "email",
            "manager",
            "is_active",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter department name",
            }),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Describe this department",
            }),
            "email": forms.EmailInput(attrs={
                "class": "form-control",
                "placeholder": "department@example.com",
            }),
            "manager": forms.Select(attrs={
                "class": "form-select",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["manager"].queryset = User.objects.filter(
            role=User.Role.MANAGER,
            is_active=True
        ).order_by("username")

        self.fields["manager"].required = False
        self.fields["manager"].empty_label = "No manager assigned"


class AdminAgentCreateForm(forms.Form):

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter username",
        })
    )

    first_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter first name",
        })
    )

    last_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter last name",
        })
    )

    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "Enter email",
        })
    )

    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter phone number",
        })
    )

    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Enter password",
        })
    )

    password2 = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Confirm password",
        })
    )

    employee_code = forms.CharField(
        max_length=30,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter employee code",
        })
    )

    department = forms.ModelChoiceField(
        queryset=Department.objects.filter(is_active=True),
        widget=forms.Select(attrs={
            "class": "form-select",
        })
    )

    availability = forms.ChoiceField(
        choices=AgentProfile.Availability.choices,
        widget=forms.Select(attrs={
            "class": "form-select",
        })
    )

    max_workload = forms.IntegerField(
        min_value=1,
        initial=10,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "min": 1,
        })
    )

    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={
            "class": "form-check-input",
        })
    )

    def clean_username(self):
        username = self.cleaned_data["username"]

        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("This username already exists.")

        return username

    def clean_employee_code(self):
        employee_code = self.cleaned_data["employee_code"]

        if AgentProfile.objects.filter(
            employee_code__iexact=employee_code
        ).exists():
            raise ValidationError("This employee code already exists.")

        return employee_code

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            raise ValidationError("Passwords do not match.")

        if password1:
            validate_password(password1)

        return password2

    @transaction.atomic
    def save(self):
        data = self.cleaned_data

        user = User.objects.create_user(
            username=data["username"],
            email=data["email"],
            password=data["password1"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            phone=data["phone"],
            role=User.Role.AGENT,
            is_active=data["is_active"],
        )

        AgentProfile.objects.create(
            user=user,
            employee_code=data["employee_code"],
            department=data["department"],
            availability=data["availability"],
            max_workload=data["max_workload"],
            is_active=data["is_active"],
        )

        return user

class AdminAgentUpdateForm(forms.ModelForm):
    first_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control"})
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"})
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"class": "form-control"})
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"})
    )

    class Meta:
        model = AgentProfile
        fields = [
            "employee_code",
            "department",
            "availability",
            "max_workload",
            "is_active",
        ]
        widgets = {
            "employee_code": forms.TextInput(attrs={"class": "form-control"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "availability": forms.Select(attrs={"class": "form-select"}),
            "max_workload": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 1,
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["department"].queryset = Department.objects.filter(
            models.Q(is_active=True) |
            models.Q(pk=self.instance.department_id)
        )

        if self.instance and self.instance.pk:
            user = self.instance.user
            self.fields["first_name"].initial = user.first_name
            self.fields["last_name"].initial = user.last_name
            self.fields["email"].initial = user.email
            self.fields["phone"].initial = user.phone

    def clean_employee_code(self):
        code = self.cleaned_data["employee_code"]

        if AgentProfile.objects.filter(
            employee_code__iexact=code
        ).exclude(pk=self.instance.pk).exists():
            raise ValidationError("This employee code already exists.")

        return code

    @transaction.atomic
    def save(self, commit=True):
        profile = super().save(commit=False)

        user = profile.user
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]
        user.phone = self.cleaned_data["phone"]

        # Keep account and agent profile activation in sync.
        user.is_active = profile.is_active

        if commit:
            user.save()
            profile.save()

        return profile

