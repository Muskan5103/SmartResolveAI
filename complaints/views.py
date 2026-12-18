from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Count
from django.utils import timezone
from departments.models import Department
from assignments.models import Assignment
from .models import Complaint, Category, StatusHistory
from django.db import transaction
from django.utils import timezone
from django.contrib import messages
from audit.models import AuditLog
from audit.services import log_activity
from accounts.models import User
from assignments.models import Assignment
from assignments.services import (
    manual_assign_complaint,
    reassign_complaint,
)
from notifications.services import notify_status_updated
from departments.models import Department, AgentProfile
from .forms import AdminCategoryForm
from django.core.exceptions import ValidationError

def is_system_admin(user):
    return user.is_authenticated and (
        user.is_superuser or user.role == "ADMIN"
    )


@login_required
def admin_category_list(request):
    if not is_system_admin(request.user):
        raise PermissionDenied

    categories = Category.objects.select_related(
        "department"
    ).all()

    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()

    if search:
        categories = categories.filter(
            Q(name__icontains=search) |
            Q(department__name__icontains=search)
        )

    if status == "active":
        categories = categories.filter(is_active=True)
    elif status == "inactive":
        categories = categories.filter(is_active=False)

    context = {
        "categories": categories,
        "search": search,
        "selected_status": status,
        "total_categories": Category.objects.count(),
        "active_categories": Category.objects.filter(
            is_active=True
        ).count(),
        "inactive_categories": Category.objects.filter(
            is_active=False
        ).count(),
    }

    return render(
        request,
        "accounts/admin/category_list.html",
        context
    )


@login_required
def admin_category_create(request):
    if not is_system_admin(request.user):
        raise PermissionDenied

    if request.method == "POST":
        form = AdminCategoryForm(request.POST)

        if form.is_valid():

            category = form.save()

            log_activity(
                user=request.user,
                action=AuditLog.Action.CREATE,
                module="Category Management",
                description=(
                    f"Created category '{category.name}' "
                    f"under department '{category.department.name}'."
                ),
                request=request,
                object_id=category.pk
            )
            messages.success(
                request,
                "Category created successfully."
            )
            return redirect("accounts:admin_category_list")
    else:
        form = AdminCategoryForm()

    return render(
        request,
        "accounts/admin/category_form.html",
        {
            "form": form,
            "page_title": "Create Category",
        }
    )


@login_required
def admin_category_edit(request, category_id):
    if not is_system_admin(request.user):
        raise PermissionDenied

    category = get_object_or_404(
        Category,
        pk=category_id
    )
    old_name = category.name
    old_department_id = category.department_id
    old_is_active = category.is_active

    if request.method == "POST":
        form = AdminCategoryForm(
            request.POST,
            instance=category
        )

        if form.is_valid():
            category = form.save()
            category.refresh_from_db()

            changes = []

            if old_name != category.name:
                changes.append(
                    f"Name changed from '{old_name}' to '{category.name}'"
                )

            if old_department_id != category.department_id:
                changes.append("Category department changed")

            if old_is_active != category.is_active:
                changes.append(
                    f"Active status changed to {category.is_active}"
                )

            log_activity(
                user=request.user,
                action=AuditLog.Action.UPDATE,
                module="Category Management",
                description=(
                    f"Updated category '{category.name}'. "
                    + (
                        "; ".join(changes)
                        if changes
                        else "Category details updated."
                    )
                ),
                request=request,
                object_id=category.pk
            )
            messages.success(
                request,
                "Category updated successfully."
            )
            return redirect("accounts:admin_category_list")
    else:
        form = AdminCategoryForm(instance=category)

    return render(
        request,
        "accounts/admin/category_form.html",
        {
            "form": form,
            "page_title": "Edit Category",
            "category": category,
        }
    )


@login_required
def admin_category_toggle_status(request, category_id):
    if not is_system_admin(request.user):
        raise PermissionDenied

    if request.method != "POST":
        raise PermissionDenied

    category = get_object_or_404(
        Category,
        pk=category_id
    )

    category.is_active = not category.is_active
    category.save(update_fields=["is_active"])
    log_activity(
    user=request.user,
    action=AuditLog.Action.UPDATE,
    module="Category Management",
    description=(
        f"{'Activated' if category.is_active else 'Deactivated'} "
        f"category '{category.name}'."
    ),
    request=request,
    object_id=category.pk
)

    messages.success(
        request,
        "Category activated successfully."
        if category.is_active
        else "Category deactivated successfully."
    )

    return redirect("accounts:admin_category_list")




@login_required
def admin_complaint_list(request):
    if not is_system_admin(request.user):
        raise PermissionDenied

    complaints = Complaint.objects.select_related(
        "user",
        "category",
        "department"
    ).all().order_by("-created_at")

    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    priority = request.GET.get("priority", "").strip()
    department = request.GET.get("department", "").strip()

    if search:
        complaints = complaints.filter(
            Q(complaint_number__icontains=search) |
            Q(title__icontains=search) |
            Q(user__username__icontains=search) |
            Q(user__email__icontains=search) |
            Q(department__name__icontains=search) |
            Q(category__name__icontains=search)
        )

    if status in Complaint.Status.values:
        complaints = complaints.filter(status=status)

    if priority in Complaint.Priority.values:
        complaints = complaints.filter(priority=priority)

    if department.isdigit():
        complaints = complaints.filter(
            department_id=int(department)
        )

    # Dashboard statistics
    context = {
        "complaints": complaints,

        "search": search,
        "selected_status": status,
        "selected_priority": priority,
        "selected_department": department,

        "status_choices": Complaint.Status.choices,
        "priority_choices": Complaint.Priority.choices,

        "departments": Department.objects.all().order_by("name"),

        "total_complaints": Complaint.objects.count(),

        "pending_complaints": Complaint.objects.filter(
            status__in=[
                Complaint.Status.SUBMITTED,
                Complaint.Status.UNDER_REVIEW,
            ]
        ).count(),

        "in_progress_complaints": Complaint.objects.filter(
            status__in=[
                Complaint.Status.ASSIGNED,
                Complaint.Status.IN_PROGRESS,
                Complaint.Status.WAITING_FOR_USER,
                Complaint.Status.REOPENED,
            ]
        ).count(),

        "resolved_complaints": Complaint.objects.filter(
            status=Complaint.Status.RESOLVED
        ).count(),

        "closed_complaints": Complaint.objects.filter(
            status=Complaint.Status.CLOSED
        ).count(),
    }

    return render(
        request,
        "accounts/admin/complaint_list.html",
        context
    )


@login_required
def admin_complaint_detail(request, complaint_id):
    if not is_system_admin(request.user):
        raise PermissionDenied

    complaint = get_object_or_404(
        Complaint.objects.select_related(
            "user",
            "category",
            "department"
        ).prefetch_related(
            "attachments",
            "comments",
            "status_history"
        ),
        pk=complaint_id
    )
        # Admin status transitions
    allowed_transitions = {
        Complaint.Status.SUBMITTED: [
            Complaint.Status.UNDER_REVIEW,
        ],
        Complaint.Status.UNDER_REVIEW: [
            Complaint.Status.SUBMITTED,
        ],
        Complaint.Status.ASSIGNED: [
            Complaint.Status.IN_PROGRESS,
        ],
        Complaint.Status.IN_PROGRESS: [
            Complaint.Status.WAITING_FOR_USER,
            Complaint.Status.RESOLVED,
        ],
        Complaint.Status.WAITING_FOR_USER: [
            Complaint.Status.IN_PROGRESS,
            Complaint.Status.RESOLVED,
        ],
        Complaint.Status.RESOLVED: [
            Complaint.Status.CLOSED,
            Complaint.Status.REOPENED,
        ],
        Complaint.Status.CLOSED: [
            Complaint.Status.REOPENED,
        ],
        Complaint.Status.REOPENED: [
            Complaint.Status.IN_PROGRESS,
        ],
    }

    if request.method == "POST":

        action = request.POST.get("action", "").strip()
        remarks = request.POST.get("remarks", "").strip()

        try:

            # 1. Assign complaint
            if action == "assign":

                agent_id = request.POST.get("agent_id")

                if not agent_id:
                    raise ValidationError("Please select an agent.")

                manual_assign_complaint(
                    complaint_id=complaint.id,
                    agent_id=agent_id,
                    assigned_by=request.user,
                    remarks=remarks
                )

                messages.success(
                    request,
                    "Complaint successfully assigned."
                )

            # 2. Reassign complaint
            elif action == "reassign":

                agent_id = request.POST.get("agent_id")

                if not agent_id:
                    raise ValidationError("Please select an agent.")

                reassign_complaint(
                    complaint_id=complaint.id,
                    new_agent_id=agent_id,
                    assigned_by=request.user,
                    remarks=remarks
                )

                messages.success(
                    request,
                    "Complaint successfully reassigned."
                )

            # 3. Update complaint status
            elif action == "update_status":

                new_status = request.POST.get(
                    "new_status", ""
                ).strip()

                with transaction.atomic():

                    locked_complaint = (
                        Complaint.objects
                        .select_for_update()
                        .get(pk=complaint.id)
                    )

                    allowed = allowed_transitions.get(
                        locked_complaint.status, []
                    )

                    if new_status not in allowed:
                        raise ValidationError(
                            "This status transition is not allowed."
                        )

                    old_status = locked_complaint.status

                    locked_complaint.status = new_status

                    if new_status == Complaint.Status.RESOLVED:
                        locked_complaint.resolved_at = timezone.now()

                    elif new_status in [
                        Complaint.Status.REOPENED,
                        Complaint.Status.IN_PROGRESS,
                    ]:
                        locked_complaint.resolved_at = None

                    locked_complaint.save(
                        update_fields=[
                            "status",
                            "resolved_at",
                            "updated_at",
                        ]
                    )

                    StatusHistory.objects.create(
                        complaint=locked_complaint,
                        old_status=old_status,
                        new_status=new_status,
                        changed_by=request.user,
                        remarks=remarks
                    )

                    log_activity(
                        user=request.user,
                        action=AuditLog.Action.STATUS_CHANGE,
                        module="Complaint Management",
                        description=(
                            f"Admin '{request.user.username}' changed "
                            f"complaint '{locked_complaint.complaint_number}' "
                            f"status from '{old_status}' to '{new_status}'."
                        ),
                        request=request,
                        object_id=locked_complaint.pk
                    )

                    notify_status_updated(
                        locked_complaint,
                        new_status
                    )

                messages.success(
                    request,
                    "Complaint status updated successfully."
                )

            else:
                raise ValidationError("Invalid admin action.")

        except ValidationError as error:
            messages.error(
                request,
                " ".join(error.messages)
            )

        return redirect(
            "accounts:admin_complaint_detail",
            complaint_id=complaint.id
        )

    # Current and historical assignments
    assignments = Assignment.objects.filter(
        complaint=complaint
    ).select_related(
        "agent",
        "assigned_by"
    ).order_by("-assigned_at")

    current_assignment = assignments.filter(
        is_current=True
    ).first()

    # Complete status history
    status_history = StatusHistory.objects.filter(
        complaint=complaint
    ).select_related(
        "changed_by"
    ).order_by("-created_at")

    # Admin can see both internal and public comments
    comments = complaint.comments.select_related(
        "user"
    ).order_by("-created_at")

    agent_profiles = AgentProfile.objects.filter(
        department=complaint.department,
        is_active=True,
        availability=AgentProfile.Availability.AVAILABLE,
        user__is_active=True,
        user__role=User.Role.AGENT,
    ).select_related(
        "user",
        "department"
    ).order_by("user__username")
    allowed_status_choices = [
    (value, label)
    for value, label in Complaint.Status.choices
    if value in allowed_transitions.get(complaint.status, [])
]
    context = {
        "complaint": complaint,
        "attachments": complaint.attachments.all(),
        "assignments": assignments,
        "current_assignment": current_assignment,
        "status_history": status_history,
        "comments": comments,
                "agent_profiles": agent_profiles,
        "allowed_status_choices": allowed_status_choices,

    }

    return render(
        request,
        "accounts/admin/complaint_detail.html",
        context
    )
