
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.shortcuts import render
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

                    if new_status != Complaint.Status.RESOLVED:
                        notify_status_updated(complaint, new_status)
                    else:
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
        if request.user.role == User.Role.AGENT:
            return redirect("accounts:agent_dashboard")

        if request.user.role in [User.Role.ADMIN, User.Role.MANAGER]:
            return redirect("assignments:manager_dashboard")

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

            if user.role == User.Role.AGENT:
                return redirect("accounts:agent_dashboard")

            if user.role in [User.Role.ADMIN, User.Role.MANAGER]:
                return redirect("assignments:manager_dashboard")
            if user.role == User.Role.USER:
                return redirect("accounts:customer_dashboard")

            messages.error(
                request,
                "Your account does not have an assigned dashboard."
            )
            logout(request)
            return redirect("accounts:login")

        messages.error(request, "Invalid username or password.")

    return render(request, "accounts/login.html")


@require_POST
def user_logout(request):
    logout(request)
    return redirect("home:landing")





def customer_register(request):

    if request.user.is_authenticated:

        if request.user.role == User.Role.AGENT:
            return redirect("accounts:agent_dashboard")

        if request.user.role == User.Role.USER:
            return redirect("accounts:customer_dashboard")

        if request.user.role in [User.Role.ADMIN, User.Role.MANAGER]:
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
