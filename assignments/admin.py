
from django.contrib import admin
from .models import Assignment


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):

    list_display = (
        'complaint',
        'agent',
        'assignment_type',
        'assigned_by',
        'assigned_at',
        'is_current',
    )

    search_fields = (
        'complaint__complaint_number',
        'agent__username',
    )

    list_filter = (
        'assignment_type',
        'is_current',
        'assigned_at',
    )

    readonly_fields = ('assigned_at',)
