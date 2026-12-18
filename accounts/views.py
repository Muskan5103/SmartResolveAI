
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.shortcuts import render
from httpcore2 import request
from accounts.models import User
from assignments.models import Assignment
from complaints.models import Complaint
from departments.models import AgentProfile
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from .forms import CustomerRegistrationForm
from complaints.models import StatusHistory, Comment
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST
from django.db import transaction
from complaints.models import Attachment
from .forms import ComplaintSubmissionForm
from django.core.exceptions import ValidationError
from assignments.services import auto_assign_complaint
import os
from notifications.services import notify_status_updated
from notifications.services import notify_public_update
from departments.models import Department
from .forms import AdminManagerCreateForm, AdminManagerUpdateForm
from django.db.models import Q
from django.core.exceptions import PermissionDenied
from audit.services import log_activity
from audit.models import AuditLog


from .forms import AdminUserCreateForm, AdminUserUpdateForm

ACTIVE_STATUSES = [
    Complaint.Status.ASSIGNED,
    Complaint.Status.IN_PROGRESS,
    Complaint.Status.WAITING_FOR_USER,
    Complaint.Status.REOPENED,
]


@login_required
def agent_dashboard(request):
    """
    Display dashboard for the logged-in support agent.
    """

    # Role-based access control
    if request.user.role != "AGENT":
        raise PermissionDenied(
            "Only support agents can access this dashboard."
        )

    # Get agent profile
    profile = AgentProfile.objects.filter(
    user=request.user
).select_related("department").first()

    if profile is None:
        raise PermissionDenied("Agent profile does not exist.")

    # Current assignments
    current_assignments = (
        Assignment.objects
        .filter(
            agent=request.user,
            is_current=True,
            complaint__department=profile.department
        )
        .select_related(
            "complaint",
            "complaint__category",
            "complaint__department",
            "complaint__user"
        )
        .order_by("-assigned_at")
    )

    # Active workload
    active_assignments = current_assignments.filter(
        complaint__status__in=ACTIVE_STATUSES
    )

    # Dashboard statistics
    total_assigned = current_assignments.count()

    total_active = active_assignments.count()

    total_resolved = Assignment.objects.filter(
        agent=request.user,
        complaint__status=Complaint.Status.RESOLVED
    ).values("complaint_id").distinct().count()

    total_waiting = active_assignments.filter(
        complaint__status=Complaint.Status.WAITING_FOR_USER
    ).count()

    total_in_progress = active_assignments.filter(
        complaint__status=Complaint.Status.IN_PROGRESS
    ).count()

    # Workload utilization
    max_workload = profile.max_workload

    utilization = (
        round((total_active / max_workload) * 100, 1)
        if max_workload > 0
        else 0
    )

    # Recent assigned complaints
    recent_complaints = current_assignments[:10]

    context = {
        "profile": profile,
        "department": profile.department,

        "total_assigned": total_assigned,
        "total_active": total_active,
        "total_resolved": total_resolved,
        "total_waiting": total_waiting,
        "total_in_progress": total_in_progress,

        "max_workload": max_workload,
        "utilization": utilization,

        "recent_complaints": recent_complaints,
    }

    return render(
        request,
        "accounts/agent_dashboard.html",
        context
    )

@login_required
def admin_dashboard(request):
    """System-wide dashboard for administrators."""

    if not (request.user.is_superuser or request.user.role == User.Role.ADMIN):
        raise PermissionDenied(
            "Only administrators can access this dashboard."
        )

    complaints = Complaint.objects.all()

    context = {
        "total_users": User.objects.filter(
            is_superuser=False
        ).count(),

        "total_customers": User.objects.filter(
            role=User.Role.USER
        ).count(),

        "total_agents": User.objects.filter(
            role=User.Role.AGENT
        ).count(),

        "total_managers": User.objects.filter(
            role=User.Role.MANAGER
        ).count(),

        "total_departments": Department.objects.count(),

        "active_departments": Department.objects.filter(
            is_active=True
        ).count(),

        "total_complaints": complaints.count(),

        "submitted_complaints": complaints.filter(
            status=Complaint.Status.SUBMITTED
        ).count(),

        "in_progress_complaints": complaints.filter(
            status=Complaint.Status.IN_PROGRESS
        ).count(),

        "resolved_complaints": complaints.filter(
            status=Complaint.Status.RESOLVED
        ).count(),

        "closed_complaints": complaints.filter(
            status=Complaint.Status.CLOSED
        ).count(),

        "recent_complaints": complaints.select_related(
            "user", "department", "category"
        ).order_by("-created_at")[:8],
    }

    return render(
        request,
        "accounts/admin_dashboard.html",
        context
    )

@login_required
def agent_complaints(request):
    """Show complaints currently assigned to the logged-in agent."""

    if request.user.role != User.Role.AGENT:
        raise PermissionDenied(
            "Only support agents can access this page."
        )

    profile = AgentProfile.objects.filter(
        user=request.user,
        is_active=True,
        department__is_active=True
    ).select_related("department").first()

    if profile is None:
        raise PermissionDenied(
            "Your active agent profile was not found."
        )

    assignments = (
        Assignment.objects
        .filter(
            agent=request.user,
            is_current=True,
            complaint__department=profile.department
        )
        .select_related(
            "complaint",
            "complaint__category",
            "complaint__department",
            "complaint__user"
        )
        .order_by("-assigned_at")
    )

    status = request.GET.get("status", "").strip()
    priority = request.GET.get("priority", "").strip()
    search = request.GET.get("q", "").strip()

    valid_statuses = Complaint.Status.values
    valid_priorities = Complaint.Priority.values

    if status in valid_statuses:
        assignments = assignments.filter(
            complaint__status=status
        )

    if priority in valid_priorities:
        assignments = assignments.filter(
            complaint__priority=priority
        )

    if search:
        assignments = assignments.filter(
            complaint__complaint_number__icontains=search
        ) | assignments.filter(
            complaint__title__icontains=search
        )

    context = {
        "assignments": assignments,
        "selected_status": status,
        "selected_priority": priority,
        "search_query": search,
        "status_choices": Complaint.Status.choices,
        "priority_choices": Complaint.Priority.choices,
    }

    return render(
        request,
        "accounts/agent_complaints.html",
        context
    )



@login_required
def agent_complaint_detail(request, complaint_id):
    """Allow an agent to view and update their assigned complaint."""

    if request.user.role != User.Role.AGENT:
        raise PermissionDenied(
            "Only support agents can access complaint details."
        )

    profile = AgentProfile.objects.filter(
        user=request.user,
        is_active=True,
        department__is_active=True
    ).first()

    if profile is None:
        raise PermissionDenied("Active agent profile not found.")

    assignment = get_object_or_404(
        Assignment.objects.select_related("complaint"),
        complaint_id=complaint_id,
        agent=request.user,
        is_current=True,
        complaint__department=profile.department
    )

    complaint = assignment.complaint

    allowed_transitions = {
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
        Complaint.Status.REOPENED: [
            Complaint.Status.IN_PROGRESS,
        ],
    }

    if request.method == "POST":

        action = request.POST.get("action", "").strip()

        # 1. Update complaint status
        if action == "update_status":

            new_status = request.POST.get(
                "new_status", ""
            ).strip()

            remarks = request.POST.get(
                "remarks", ""
            ).strip()

            with transaction.atomic():

                complaint = (
                    Complaint.objects
                    .select_for_update()
                    .get(pk=complaint_id)
                )

                locked_assignment = (
                    Assignment.objects
                    .select_for_update()
                    .filter(
                        pk=assignment.pk,
                        complaint=complaint,
                        agent=request.user,
                        is_current=True
                    )
                    .first()
                )

                if locked_assignment is None:
                    raise PermissionDenied(
                        "You are no longer assigned to this complaint."
                    )

                allowed = allowed_transitions.get(
                    complaint.status, []
                )

                if new_status not in allowed:
                    messages.error(
                        request,
                        "This status transition is not allowed."
                    )
                else:
                    old_status = complaint.status

                    complaint.status = new_status

                    if new_status == Complaint.Status.RESOLVED:
                        complaint.resolved_at = timezone.now()
                    else:
                        complaint.resolved_at = None

                    complaint.save(
                        update_fields=[
                            "status",
                            "resolved_at",
                            "updated_at"
                        ]
                    )

                    StatusHistory.objects.create(
                        complaint=complaint,
                        old_status=old_status,
                        new_status=new_status,
                        changed_by=request.user,
                        remarks=remarks
                    )

# Audit log: Agent complaint status update
                    log_activity(
                        user=request.user,
                        action=AuditLog.Action.STATUS_CHANGE,
                        module="Complaint Management",
                        description=(
                            f"Agent '{request.user.username}' changed "
                            f"complaint '{complaint.complaint_number}' "
                            f"status from '{old_status}' to '{new_status}'."
                        ),
                        request=request,
                        object_id=complaint.pk
                    )


                    notify_status_updated(complaint, new_status)



                    

                    messages.success(
                        request,
                        "Complaint status updated successfully."
                    )

        # 2. Add internal note
        elif action == "add_comment":

            message = request.POST.get(
                "message", ""
            ).strip()

            if not message:
                messages.error(
                    request,
                    "Please enter a comment."
                )

            elif len(message) > 5000:
                messages.error(
                    request,
                    "Comment cannot exceed 5000 characters."
                )

            else:
                Comment.objects.create(
                    complaint=complaint,
                    user=request.user,
                    message=message,
                    is_internal=True
                )

                log_activity(
                    user=request.user,
                    action=AuditLog.Action.CREATE,
                    module="Complaint Comments",
                    description=(
                        f"Agent '{request.user.username}' added "
                        f"an internal note to complaint "
                        f"'{complaint.complaint_number}'."
                    ),
                    request=request,
                    object_id=complaint.pk
                )

                notify_public_update(complaint)

                messages.success(
                    request,
                    "Internal note added successfully."
                )

        # 3. Send public update to customer
        elif action == "add_public_update":

            message = request.POST.get(
                "message", ""
            ).strip()

            if not message:
                messages.error(
                    request,
                    "Please enter a public update."
                )

            elif len(message) > 5000:
                messages.error(
                    request,
                    "Public update cannot exceed 5000 characters."
                )

            else:
                Comment.objects.create(
                    complaint=complaint,
                    user=request.user,
                    message=message,
                    is_internal=False
                )

                messages.success(
                    request,
                    "Public update sent to the customer successfully."
                )

        else:
            messages.error(
                request,
                "Invalid action."
            )

        return redirect(
            "accounts:agent_complaint_detail",
            complaint_id=complaint_id
        )

    status_history = complaint.status_history.select_related(
        "changed_by"
    ).all()

    comments = complaint.comments.select_related(
        "user"
    ).all()

    context = {
        "complaint": complaint,
        "assignment": assignment,
        "status_history": status_history,
        "status_choices": Complaint.Status.choices,
        "comments": comments,
        "allowed_statuses": allowed_transitions.get(
            complaint.status, []
        ),
    }

    return render(
        request,
        "accounts/agent_complaint_detail.html",
        context
    )



def user_login(request):

    if request.user.is_authenticated:
        if request.user.is_superuser or request.user.role == User.Role.ADMIN:
            return redirect("accounts:admin_dashboard")

        if request.user.role == User.Role.MANAGER:
            return redirect("assignments:manager_dashboard")

        if request.user.role == User.Role.AGENT:
            return redirect("accounts:agent_dashboard")

        if request.user.role == User.Role.USER:
            return redirect("accounts:customer_dashboard")

    if request.method == "POST":

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None:

            if not user.is_active:
                messages.error(request, "Your account is inactive.")
                return redirect("accounts:login")

            login(request, user)
            log_activity(
    user=user,
    action=AuditLog.Action.LOGIN,
    module="Authentication",
    description=f"User {user.username} logged in successfully.",
    request=request,
    object_id=user.pk
)

            if user.is_superuser or user.role == User.Role.ADMIN:
                return redirect("accounts:admin_dashboard")

            if user.role == User.Role.MANAGER:
                return redirect("assignments:manager_dashboard")

            if user.role == User.Role.AGENT:
                return redirect("accounts:agent_dashboard")

            if user.role == User.Role.USER:
                return redirect("accounts:customer_dashboard")

            logout(request)
            messages.error(
                request,
                "Your account does not have an assigned dashboard."
            )
            return redirect("accounts:login")

        messages.error(request, "Invalid username or password.")

    return render(request, "accounts/login.html")


@require_POST
def user_logout(request):
    logout(request)
    if request.user.is_authenticated:
        log_activity(
            user=request.user,
            action=AuditLog.Action.LOGOUT,
            module="Authentication",
            description=f"User {request.user.username} logged out.",
            request=request,
            object_id=request.user.pk
        )
    return redirect("home:landing")





def customer_register(request):

    if request.user.is_authenticated:

        if request.user.role == User.Role.AGENT:
            return redirect("accounts:agent_dashboard")

        if request.user.role == User.Role.USER:
            return redirect("accounts:customer_dashboard")

        if request.user.is_superuser or request.user.role == User.Role.ADMIN:
            return redirect("accounts:admin_dashboard")

        if request.user.role == User.Role.MANAGER:
            return redirect("assignments:manager_dashboard")

        messages.info(
            request,
            "You are already logged in."
        )
        return redirect("accounts:login")

    if request.method == "POST":

        form = CustomerRegistrationForm(request.POST)

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Your account has been created successfully. Please log in."
            )

            return redirect("accounts:login")

    else:
        form = CustomerRegistrationForm()

    return render(
        request,
        "accounts/customer_register.html",
        {"form": form}
    )



@login_required
def customer_dashboard(request):
    """Dashboard for registered customers."""

    if request.user.role != User.Role.USER:
        raise PermissionDenied(
            "Only registered customers can access this dashboard."
        )

    # Fetch only complaints submitted by this customer.
    complaints = Complaint.objects.filter(
        user=request.user
    ).select_related(
        "category",
        "department"
    ).order_by("-created_at")

    total_complaints = complaints.count()

    pending_complaints = complaints.filter(
        status__in=[
            Complaint.Status.SUBMITTED,
            Complaint.Status.UNDER_REVIEW,
            Complaint.Status.ASSIGNED,
            Complaint.Status.IN_PROGRESS,
            Complaint.Status.WAITING_FOR_USER,
            Complaint.Status.REOPENED,
        ]
    ).count()

    resolved_complaints = complaints.filter(
        status=Complaint.Status.RESOLVED
    ).count()

    closed_complaints = complaints.filter(
        status=Complaint.Status.CLOSED
    ).count()

    recent_complaints = complaints[:5]

    context = {
        "total_complaints": total_complaints,
        "pending_complaints": pending_complaints,
        "resolved_complaints": resolved_complaints,
        "closed_complaints": closed_complaints,
        "recent_complaints": recent_complaints,
    }

    return render(
        request,
        "accounts/customer_dashboard.html",
        context
    )




@login_required
def customer_complaints(request):
    """Display complaints submitted by the logged-in customer."""

    if request.user.role != User.Role.USER:
        raise PermissionDenied(
            "Only customers can access this page."
        )

    complaints = Complaint.objects.filter(
        user=request.user
    ).select_related(
        "category",
        "department"
    ).order_by("-created_at")

    status = request.GET.get("status", "").strip()
    search = request.GET.get("q", "").strip()

    if status in Complaint.Status.values:
        complaints = complaints.filter(status=status)

    if search:
        complaints = complaints.filter(
            Q(complaint_number__icontains=search) |
            Q(title__icontains=search)
        )

    # Get current assignments for these complaints.
    current_assignments = Assignment.objects.filter(
        complaint__in=complaints,
        is_current=True
    ).select_related("agent")

    # Map each complaint to its current assignment.
    assignment_map = {
        assignment.complaint_id: assignment
        for assignment in current_assignments
    }

    # Attach the current assignment to each complaint.
    for complaint in complaints:
        complaint.current_assignment = assignment_map.get(
            complaint.id
        )

    context = {
        "complaints": complaints,
        "status_choices": Complaint.Status.choices,
        "selected_status": status,
        "search_query": search,
    }

    return render(
        request,
        "accounts/customer_complaints.html",
        context
    )



@login_required
def customer_complaint_detail(request, complaint_id):
    """Show a customer the tracking details of their own complaint."""

    if request.user.role != User.Role.USER:
        raise PermissionDenied(
            "Only customers can view this page."
        )

    complaint = get_object_or_404(
        Complaint.objects.select_related(
            "category",
            "department",
            "user"
        ).prefetch_related(
            "attachments",
            "status_history",
            "comments"
        ),
        pk=complaint_id,
        user=request.user
    )
    current_assignment = (
    complaint.assignments
    .filter(is_current=True)
    .select_related("agent")
    .first()
)
    # Show status transitions, but not internal remarks.
    status_history = complaint.status_history.select_related(
        "changed_by"
    ).order_by("created_at")

    # Only public comments are visible to customers.
    public_comments = complaint.comments.filter(
        is_internal=False
    ).select_related("user").order_by("created_at")

    context = {
        "complaint": complaint,
        "current_assignment": current_assignment,
        "status_history": status_history,
        "public_comments": public_comments,
        "attachments": complaint.attachments.all(),
    }

    return render(
        request,
        "accounts/customer_complaint_detail.html",
        context
    )




@login_required
def customer_submit_complaint(request):
    """Allow a customer to submit a complaint with attachments."""

    if request.user.role != User.Role.USER:
        raise PermissionDenied(
            "Only registered customers can submit complaints."
        )

    if request.method == "POST":
        form = ComplaintSubmissionForm(request.POST)
        uploaded_files = request.FILES.getlist("attachments")

        allowed_extensions = {
            ".pdf", ".png", ".jpg", ".jpeg",
            ".doc", ".docx"
        }

        errors = []

        if len(uploaded_files) > 5:
            errors.append(
                "You can upload a maximum of 5 files."
            )

        for uploaded_file in uploaded_files:
            extension = os.path.splitext(
                uploaded_file.name
            )[1].lower()

            if extension not in allowed_extensions:
                errors.append(
                    f"{uploaded_file.name}: Unsupported file type."
                )

            if uploaded_file.size > 5 * 1024 * 1024:
                errors.append(
                    f"{uploaded_file.name}: File size cannot exceed 5 MB."
                )

        if form.is_valid() and not errors:

            assignment_created = False
            assignment_message = ""

            with transaction.atomic():

                complaint = form.save(commit=False)

                complaint.user = request.user
                complaint.department = complaint.category.department
                complaint.status = Complaint.Status.SUBMITTED

                complaint.save()

                for uploaded_file in uploaded_files:
                    Attachment.objects.create(
                        complaint=complaint,
                        file=uploaded_file,
                        file_name=os.path.basename(
                            uploaded_file.name
                        )
                    )

                # Try automatic agent assignment.
                try:
                    auto_assign_complaint(
                        complaint=complaint,
                        assigned_by=None
                    )

                    assignment_created = True

                except ValidationError as exc:
                    assignment_message = "; ".join(
                        exc.messages
                    )

            messages.success(
                request,
                f"Complaint {complaint.complaint_number} submitted successfully."
            )

            if assignment_created:
                messages.success(
                    request,
                    "Your complaint has been automatically assigned to a support agent."
                )
            else:
                messages.info(
                    request,
                    "Your complaint is awaiting agent assignment. Our support manager will assign it shortly."
                )

            return redirect(
                "accounts:customer_complaints"
            )

        for error in errors:
            messages.error(request, error)

    else:
        form = ComplaintSubmissionForm()

    return render(
        request,
        "accounts/customer_submit_complaint.html",
        {"form": form}
    )



def require_admin(user):
    return user.is_authenticated and (
        user.is_superuser or user.role == User.Role.ADMIN
    )


@login_required
def admin_user_list(request):
    if not require_admin(request.user):
        raise PermissionDenied

    users = User.objects.filter(
        is_superuser=False
    ).order_by("-date_joined")

    search = request.GET.get("q", "").strip()
    role = request.GET.get("role", "").strip()
    status = request.GET.get("status", "").strip()

    if search:
        users = users.filter(
            Q(username__icontains=search) |
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search) |
            Q(email__icontains=search)
        )

    if role in User.Role.values:
        users = users.filter(role=role)

    if status == "active":
        users = users.filter(is_active=True)
    elif status == "inactive":
        users = users.filter(is_active=False)

    context = {
        "users": users,
        "search": search,
        "selected_role": role,
        "selected_status": status,
        "role_choices": User.Role.choices,
        "total_users": User.objects.filter(
            is_superuser=False
        ).count(),
        "active_users": User.objects.filter(
            is_superuser=False,
            is_active=True
        ).count(),
        "inactive_users": User.objects.filter(
            is_superuser=False,
            is_active=False
        ).count(),
    }

    return render(
        request,
        "accounts/admin/user_list.html",
        context
    )


@login_required
def admin_user_create(request):
    if not require_admin(request.user):
        raise PermissionDenied

    if request.method == "POST":
        form = AdminUserCreateForm(request.POST)

        if form.is_valid():

            user = form.save()

            log_activity(
                user=request.user,
                action=AuditLog.Action.CREATE,
                module="User Management",
                description=(
                    f"Created user '{user.username}' "
                    f"with role '{user.role}'."
                ),
                request=request,
                object_id=user.pk
            )



            messages.success(
                request,
                "User account created successfully."
            )
            return redirect("accounts:admin_user_list")
    else:
        form = AdminUserCreateForm()

    return render(
        request,
        "accounts/admin/user_form.html",
        {
            "form": form,
            "page_title": "Create User",
            "is_create": True,
        }
    )


@login_required
def admin_user_edit(request, user_id):
    if not require_admin(request.user):
        raise PermissionDenied

    target_user = get_object_or_404(
        User,
        pk=user_id,
        is_superuser=False
    )
    old_role = target_user.role
    old_username = target_user.username
    old_is_active = target_user.is_active

    if request.method == "POST":
        form = AdminUserUpdateForm(
            request.POST,
            instance=target_user
        )

        if form.is_valid():
            # Prevent an administrator from locking themselves
            # out by changing their own role or active status.
            if target_user.pk == request.user.pk:
                if (
                    form.cleaned_data["role"] != User.Role.ADMIN
                    or not form.cleaned_data["is_active"]
                ):
                    messages.error(
                        request,
                        "You cannot remove your own administrator access."
                    )
                    return redirect(
                        "accounts:admin_user_edit",
                        user_id=target_user.pk
                    )

            form.save()
            changes = []

            if old_role != target_user.role:
                changes.append(
                    f"Role changed from {old_role} to {target_user.role}"
                )

            if old_username != target_user.username:
                changes.append(
                    f"Username changed from {old_username} to {target_user.username}"
                )

            if old_is_active != target_user.is_active:
                changes.append(
                    f"Account active status changed to {target_user.is_active}"
                )

            log_activity(
                user=request.user,
                action=AuditLog.Action.UPDATE,
                module="User Management",
                description=(
                    f"Updated user '{target_user.username}'. "
                    + ("; ".join(changes) if changes else "Profile information updated.")
                ),
                request=request,
                object_id=target_user.pk
            )

            messages.success(
                request,
                "User details updated successfully."
            )
            return redirect("accounts:admin_user_list")
    else:
        form = AdminUserUpdateForm(instance=target_user)

    return render(
        request,
        "accounts/admin/user_form.html",
        {
            "form": form,
            "page_title": "Edit User",
            "is_create": False,
            "target_user": target_user,
        }
    )



@login_required
def admin_user_toggle_status(request, user_id):
    if not require_admin(request.user):
        raise PermissionDenied

    if request.method != "POST":
        raise PermissionDenied

    target_user = get_object_or_404(
        User,
        pk=user_id,
        is_superuser=False
    )

    if target_user.pk == request.user.pk:
        messages.error(
            request,
            "You cannot deactivate your own account."
        )

    else:
        target_user.is_active = not target_user.is_active
        target_user.save(update_fields=["is_active"])

        # Record activation/deactivation in audit logs
        log_activity(
            user=request.user,
            action=AuditLog.Action.UPDATE,
            module="User Management",
            description=(
                f"{'Activated' if target_user.is_active else 'Deactivated'} "
                f"user '{target_user.username}'."
            ),
            request=request,
            object_id=target_user.pk
        )

        messages.success(
            request,
            "User account activated successfully."
            if target_user.is_active
            else "User account deactivated successfully."
        )

    return redirect("accounts:admin_user_list")




@login_required
def admin_manager_list(request):
    if not require_admin(request.user):
        raise PermissionDenied

    managers = User.objects.filter(
        role=User.Role.MANAGER,
        is_superuser=False
    ).prefetch_related("managed_departments").order_by("username")

    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")

    if search:
        managers = managers.filter(
            Q(username__icontains=search) |
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search) |
            Q(email__icontains=search) |
            Q(managed_departments__name__icontains=search)
        ).distinct()

    if status == "active":
        managers = managers.filter(is_active=True)
    elif status == "inactive":
        managers = managers.filter(is_active=False)

    return render(request, "accounts/admin/manager_list.html", {
        "managers": managers,
        "search": search,
        "selected_status": status,
        "total_managers": User.objects.filter(
            role=User.Role.MANAGER,
            is_superuser=False
        ).count(),
        "active_managers": User.objects.filter(
            role=User.Role.MANAGER,
            is_active=True,
            is_superuser=False
        ).count(),
        "inactive_managers": User.objects.filter(
            role=User.Role.MANAGER,
            is_active=False,
            is_superuser=False
        ).count(),
    })


@login_required
def admin_manager_create(request):
    if not require_admin(request.user):
        raise PermissionDenied

    if request.method == "POST":
        form = AdminManagerCreateForm(request.POST)

        if form.is_valid():
            form.save()
            manager = form.save()

            log_activity(
                user=request.user,
                action=AuditLog.Action.CREATE,
                module="Manager Management",
                description=(
                    f"Created manager '{manager.username}'. "
                    f"Assigned departments: "
                    f"{', '.join(manager.managed_departments.values_list('name', flat=True)) or 'None'}."
                ),
                request=request,
                object_id=manager.pk
            )
            messages.success(request, "Manager created successfully.")
            return redirect("accounts:admin_manager_list")
    else:
        form = AdminManagerCreateForm()

    return render(request, "accounts/admin/manager_form.html", {
        "form": form,
        "page_title": "Create Manager",
    })


@login_required
def admin_manager_edit(request, manager_id):
    if not require_admin(request.user):
        raise PermissionDenied

    manager = get_object_or_404(
        User,
        pk=manager_id,
        role=User.Role.MANAGER,
        is_superuser=False
    )
    old_username = manager.username
    old_email = manager.email
    old_is_active = manager.is_active

    old_departments = set(
        manager.managed_departments.values_list("name", flat=True)
    )

    if request.method == "POST":
        form = AdminManagerUpdateForm(
            request.POST,
            instance=manager
        )

        if form.is_valid():
            form.save()
            manager.refresh_from_db()

            new_departments = set(
                manager.managed_departments.values_list("name", flat=True)
            )

            changes = []

            if old_username != manager.username:
                changes.append(
                    f"Username changed from '{old_username}' to '{manager.username}'"
                )

            if old_email != manager.email:
                changes.append("Email address updated")

            if old_is_active != manager.is_active:
                changes.append(
                    f"Account active status changed to {manager.is_active}"
                )

            added_departments = sorted(new_departments - old_departments)
            removed_departments = sorted(old_departments - new_departments)

            if added_departments:
                changes.append(
                    f"Assigned departments: {', '.join(added_departments)}"
                )

            if removed_departments:
                changes.append(
                    f"Removed departments: {', '.join(removed_departments)}"
                )

            log_activity(
                user=request.user,
                action=AuditLog.Action.UPDATE,
                module="Manager Management",
                description=(
                    f"Updated manager '{manager.username}'. "
                    + (
                        "; ".join(changes)
                        if changes
                        else "Manager details updated."
                    )
                ),
                request=request,
                object_id=manager.pk
)
            messages.success(request, "Manager updated successfully.")
            return redirect("accounts:admin_manager_list")
    else:
        form = AdminManagerUpdateForm(instance=manager)

    return render(request, "accounts/admin/manager_form.html", {
        "form": form,
        "page_title": "Edit Manager",
        "manager": manager,
    })


@login_required
@require_POST
def admin_manager_toggle_status(request, manager_id):
    if not require_admin(request.user):
        raise PermissionDenied

    manager = get_object_or_404(
        User,
        pk=manager_id,
        role=User.Role.MANAGER,
        is_superuser=False
    )

    manager.is_active = not manager.is_active
    manager.save(update_fields=["is_active"])
    log_activity(
    user=request.user,
    action=AuditLog.Action.UPDATE,
    module="Manager Management",
    description=(
        f"{'Activated' if manager.is_active else 'Deactivated'} "
        f"manager '{manager.username}'."
    ),
    request=request,
    object_id=manager.pk
)

    messages.success(
        request,
        "Manager activated successfully."
        if manager.is_active
        else "Manager deactivated successfully."
    )

    return redirect("accounts:admin_manager_list")
