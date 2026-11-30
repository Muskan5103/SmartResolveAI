
from django.contrib import admin

from .models import (
    Category,
    Complaint,
    Attachment,
    Comment,
    StatusHistory
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'department',
        'is_active',
        'created_at'
    )

    search_fields = ('name',)

    list_filter = ('department', 'is_active')


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):

    list_display = (
        'complaint_number',
        'title',
        'user',
        'category',
        'priority',
        'status',
        'created_at'
    )

    search_fields = (
        'complaint_number',
        'title',
        'description'
    )

    list_filter = (
        'priority',
        'status',
        'category',
        'department'
    )

    readonly_fields = (
        'complaint_number',
        'created_at',
        'updated_at',
        'resolved_at'
    )


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):

    list_display = (
        'file_name',
        'complaint',
        'uploaded_at'
    )


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):

    list_display = (
        'complaint',
        'user',
        'is_internal',
        'created_at'
    )


@admin.register(StatusHistory)
class StatusHistoryAdmin(admin.ModelAdmin):

    list_display = (
        'complaint',
        'old_status',
        'new_status',
        'changed_by',
        'created_at'
    )

    readonly_fields = (
        'complaint',
        'old_status',
        'new_status',
        'changed_by',
        'remarks',
        'created_at'
    )
