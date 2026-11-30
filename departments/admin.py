
from django.contrib import admin
from .models import Department, AgentProfile


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'manager',
        'email',
        'is_active',
        'created_at'
    )

    search_fields = ('name', 'email')

    list_filter = ('is_active',)


@admin.register(AgentProfile)
class AgentProfileAdmin(admin.ModelAdmin):

    list_display = (
        'user',
        'department',
        'employee_code',
        'availability',
        'max_workload',
        'is_active'
    )

    search_fields = (
        'user__username',
        'employee_code'
    )

    list_filter = (
        'department',
        'availability',
        'is_active'
    )
