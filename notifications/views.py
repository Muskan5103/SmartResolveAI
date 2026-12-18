
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from .models import Notification
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.contrib.auth import get_user_model
from django.shortcuts import render, redirect, get_object_or_404

from accounts.models import User
from departments.models import AgentProfile
from .models import Notification, Announcement
from .forms import AdminAnnouncementForm

def is_system_admin(user):
    return (
        user.is_authenticated
        and (
            user.is_superuser
            or user.role == User.Role.ADMIN
        )
    )

@login_required
def notification_list(request):
    notifications = Notification.objects.filter(
        recipient=request.user
    )

    unread_count = notifications.filter(
        is_read=False
    ).count()

    context = {
        "notifications": notifications,
        "unread_count": unread_count,
    }

    return render(
        request,
        "notifications/notification_list.html",
        context
    )


@login_required
@require_POST
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(
        Notification,
        id=notification_id,
        recipient=request.user
    )

    notification.is_read = True
    notification.save(update_fields=["is_read"])

    return redirect("notifications:list")


@login_required
@require_POST
def mark_all_notifications_read(request):
    Notification.objects.filter(
        recipient=request.user,
        is_read=False
    ).update(is_read=True)

    return redirect("notifications:list")


def get_announcement_recipients(announcement):

    UserModel = get_user_model()

    recipients = UserModel.objects.filter(
        is_active=True
    )

    if announcement.target_role == Announcement.TargetRole.ALL:
        return recipients

    recipients = recipients.filter(
        role=announcement.target_role
    )

    if (
        announcement.target_role == Announcement.TargetRole.AGENT
        and announcement.department
    ):
        recipients = recipients.filter(
            agent_profile__department=announcement.department,
            agent_profile__is_active=True,
            agent_profile__department__is_active=True
        )

    if announcement.target_role == Announcement.TargetRole.MANAGER:
        recipients = recipients.filter(
            managed_departments__is_active=True
        ).distinct()

    return recipients

@login_required
def admin_announcement_list(request):

    if not is_system_admin(request.user):
        raise PermissionDenied(
            "Only administrators can manage announcements."
        )

    announcements = Announcement.objects.select_related(
        "created_by",
        "department"
    ).all()

    context = {
        "announcements": announcements,
    }

    return render(
        request,
        "notifications/admin/announcement_list.html",
        context
    )

@login_required
def admin_announcement_create(request):

    if not is_system_admin(request.user):
        raise PermissionDenied(
            "Only administrators can create announcements."
        )

    if request.method == "POST":

        form = AdminAnnouncementForm(request.POST)

        if form.is_valid():

            with transaction.atomic():

                announcement = form.save(commit=False)
                announcement.created_by = request.user
                announcement.save()

                if announcement.is_active:

                    recipients = get_announcement_recipients(
                        announcement
                    )

                    notifications = [
                        Notification(
                            recipient=recipient,
                            notification_type=(
                                Notification.NotificationType.ANNOUNCEMENT
                            ),
                            title=announcement.title,
                            message=announcement.message,
                            complaint=None
                        )
                        for recipient in recipients.iterator()
                    ]

                    Notification.objects.bulk_create(
                        notifications,
                        batch_size=500
                    )

            messages.success(
                request,
                "Announcement created successfully."
            )

            return redirect(
                "notifications:admin_announcement_list"
            )

    else:
        form = AdminAnnouncementForm()

    return render(
        request,
        "notifications/admin/announcement_form.html",
        {"form": form, "page_title": "Create Announcement"}
    )

@login_required
def admin_announcement_edit(request, announcement_id):

    if not is_system_admin(request.user):
        raise PermissionDenied(
            "Only administrators can edit announcements."
        )

    announcement = get_object_or_404(
        Announcement,
        pk=announcement_id
    )

    if request.method == "POST":

        form = AdminAnnouncementForm(
            request.POST,
            instance=announcement
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Announcement updated successfully."
            )

            return redirect(
                "notifications:admin_announcement_list"
            )

    else:
        form = AdminAnnouncementForm(instance=announcement)

    return render(
        request,
        "notifications/admin/announcement_form.html",
        {
            "form": form,
            "page_title": "Edit Announcement",
            "announcement": announcement,
        }
    )

@login_required
@require_POST
def admin_announcement_toggle_status(request, announcement_id):

    if not is_system_admin(request.user):
        raise PermissionDenied(
            "Only administrators can manage announcements."
        )

    announcement = get_object_or_404(
        Announcement,
        pk=announcement_id
    )

    announcement.is_active = not announcement.is_active

    announcement.save(update_fields=["is_active", "updated_at"])

    messages.success(
        request,
        "Announcement status updated successfully."
    )

    return redirect(
        "notifications:admin_announcement_list"
    )

@login_required
@require_POST
def admin_announcement_delete(request, announcement_id):

    if not is_system_admin(request.user):
        raise PermissionDenied(
            "Only administrators can delete announcements."
        )

    announcement = get_object_or_404(
        Announcement,
        pk=announcement_id
    )

    announcement.delete()

    messages.success(
        request,
        "Announcement deleted successfully."
    )

    return redirect(
        "notifications:admin_announcement_list"
    )
