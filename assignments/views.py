
from datetime import date

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.shortcuts import render
from django.shortcuts import render, get_object_or_404
from complaints.models import Complaint
from assignments.models import Assignment
from departments.models import Department, AgentProfile

from django.contrib import messages
from django.shortcuts import redirect
from django.core.exceptions import ValidationError

from accounts.models import User
from departments.models import AgentProfile

from assignments.services import (
    manual_assign_complaint,
    reassign_complaint,
)

def get_user_departments(user):
    """Return departments the user is allowed to manage."""

    if user.is_superuser or user.role == "ADMIN":
        return Department.objects.filter(is_active=True)

    if user.role == "MANAGER":
        return Department.objects.filter(
            manager=user,
            is_active=True
        )

    raise PermissionDenied(
        "You are not authorized to access the manager dashboard."
    )


@login_required
def manager_dashboard(request):

    departments = get_user_departments(request.user)

    complaints = Complaint.objects.filter(
        department__in=departments
    )

    # ----------------------------------
# ASSIGNMENT OVERSIGHT
# ----------------------------------

    completed_statuses = [
        Complaint.Status.RESOLVED,
        Complaint.Status.CLOSED,
    ]

    # Complaints without a current assignment
    unassigned_complaints = (
        complaints
        .exclude(status__in=completed_statuses)
        .filter(
            ~Q(assignments__is_current=True)
        )
        .distinct()
        .select_related(
            "user",
            "department",
            "category",
        )
        .order_by("-created_at")
    )

    unassigned_count = unassigned_complaints.count()

    # Current automatic assignments
    automatic_assignment_count = Assignment.objects.filter(
        complaint__department__in=departments,
        is_current=True,
        assignment_type=Assignment.AssignmentType.AUTOMATIC,
    ).count()

    # Current manual assignments
    manual_assignment_count = Assignment.objects.filter(
        complaint__department__in=departments,
        is_current=True,
        assignment_type=Assignment.AssignmentType.MANUAL,
    ).count()

    # Complaints requiring Manager attention
    manager_attention_complaints = unassigned_complaints[:10]

    # ----------------------------------
    # 1. COMPLAINT STATISTICS
    # ----------------------------------

    statistics = complaints.aggregate(
        total=Count("id"),
        submitted=Count(
            "id",
            filter=Q(status=Complaint.Status.SUBMITTED)
        ),
        assigned=Count(
            "id",
            filter=Q(status=Complaint.Status.ASSIGNED)
        ),
        in_progress=Count(
            "id",
            filter=Q(status=Complaint.Status.IN_PROGRESS)
        ),
        resolved=Count(
            "id",
            filter=Q(status=Complaint.Status.RESOLVED)
        ),
        closed=Count(
            "id",
            filter=Q(status=Complaint.Status.CLOSED)
        ),
    )

    # ----------------------------------
    # 2. RECENT COMPLAINTS
    # ----------------------------------

    recent_complaints = (
        complaints
        .select_related(
            "user",
            "department",
            "category"
        )
        .order_by("-created_at")[:10]
    )

    # ----------------------------------
    # 3. STATUS CHART DATA
    # ----------------------------------

    status_counts = {
        item["status"]: item["total"]
        for item in complaints.values("status").annotate(
            total=Count("id")
        )
    }

    status_chart_labels = [
        label for value, label in Complaint.Status.choices
    ]

    status_chart_data = [
        status_counts.get(value, 0)
        for value, label in Complaint.Status.choices
    ]

    # ----------------------------------
    # 4. PRIORITY CHART DATA
    # ----------------------------------

    priority_counts = {
        item["priority"]: item["total"]
        for item in complaints.values("priority").annotate(
            total=Count("id")
        )
    }

    priority_chart_labels = [
        label for value, label in Complaint.Priority.choices
    ]

    priority_chart_data = [
        priority_counts.get(value, 0)
        for value, label in Complaint.Priority.choices
    ]

    # ----------------------------------
    # 5. MONTHLY COMPLAINT TRENDS
    # ----------------------------------

    today = date.today()

    months = []

    for offset in range(5, -1, -1):

        month_index = today.year * 12 + today.month - 1 - offset

        year, month = divmod(month_index, 12)

        months.append(date(year, month + 1, 1))

    first_month = months[0]

    monthly_counts = (
        complaints
        .filter(created_at__date__gte=first_month)
        .annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(total=Count("id"))
        .order_by("month")
    )

    monthly_lookup = {
        item["month"].strftime("%Y-%m"): item["total"]
        for item in monthly_counts
    }

    monthly_chart_labels = [
        month.strftime("%b %Y")
        for month in months
    ]

    monthly_chart_data = [
        monthly_lookup.get(month.strftime("%Y-%m"), 0)
        for month in months
    ]

    # ----------------------------------
    # 6. AGENT WORKLOAD STATISTICS
    # ----------------------------------

    agent_profiles = (
        AgentProfile.objects
        .filter(
            department__in=departments,
            is_active=True
        )
        .select_related("user", "department")
    )

    active_statuses = [
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
        Complaint.Status.WAITING_FOR_USER,
        Complaint.Status.REOPENED,
    ]

    agent_workloads = []

    for profile in agent_profiles:

        workload = Assignment.objects.filter(
            agent=profile.user,
            is_current=True,
            complaint__status__in=active_statuses,
            complaint__department=profile.department
        ).count()

        agent_workloads.append({
            "agent": profile.user,
            "department": profile.department,
            "workload": workload,
            "max_workload": profile.max_workload,
            "availability": profile.availability,
        })

    # Agent chart data

    agent_chart_labels = [
        item["agent"].username
        for item in agent_workloads
    ]

    agent_chart_data = [
        item["workload"]
        for item in agent_workloads
    ]

    agent_max_workload_data = [
        item["max_workload"]
        for item in agent_workloads
    ]

    # ----------------------------------
    # 7. DASHBOARD CONTEXT
    # ----------------------------------

    context = {
        **statistics,
        "total_complaints": statistics["total"],

        "recent_complaints": recent_complaints,

        "agent_workloads": agent_workloads,
        "total_agents": len(agent_workloads),

        "departments": departments,

        # Status chart
        "status_chart_labels": status_chart_labels,
        "status_chart_data": status_chart_data,

        # Priority chart
        "priority_chart_labels": priority_chart_labels,
        "priority_chart_data": priority_chart_data,

        # Monthly chart
        "monthly_chart_labels": monthly_chart_labels,
        "monthly_chart_data": monthly_chart_data,

        # Agent workload chart
        "agent_chart_labels": agent_chart_labels,
        "agent_chart_data": agent_chart_data,
        "agent_max_workload_data": agent_max_workload_data,
        # Assignment oversight
"unassigned_complaints": manager_attention_complaints,
"unassigned_count": unassigned_count,
"automatic_assignment_count": automatic_assignment_count,
"manual_assignment_count": manual_assignment_count,
    }

    return render(
        request,
        "assignments/manager_dashboard.html",
        context
    )


@login_required
def complaint_list(request):

    departments = get_user_departments(request.user)

    complaints = (
        Complaint.objects
        .filter(department__in=departments)
        .select_related(
            "user",
            "department",
            "category"
        )
        .order_by("-created_at")
    )

    # Search
    search = request.GET.get("search", "").strip()

    if search:
        complaints = complaints.filter(
            Q(complaint_number__icontains=search) |
            Q(title__icontains=search) |
            Q(user__username__icontains=search)
        )

    # Status filter
    status = request.GET.get("status", "")

    if status in Complaint.Status.values:
        complaints = complaints.filter(status=status)

    # Priority filter
    priority = request.GET.get("priority", "")

    if priority in Complaint.Priority.values:
        complaints = complaints.filter(priority=priority)

    context = {

        "complaints": complaints,
        "search": search,
        "selected_status": status,
        "selected_priority": priority,
        "status_choices": Complaint.Status.choices,
        "priority_choices": Complaint.Priority.choices,
    }

    return render(
        request,
        "assignments/complaint_list.html",
        context
    )

from django.contrib import messages
from django.shortcuts import redirect
from django.core.exceptions import ValidationError

from accounts.models import User
from departments.models import AgentProfile

from assignments.services import (
    manual_assign_complaint,
    reassign_complaint,
)

@login_required
def complaint_detail(request, complaint_id):

    departments = get_user_departments(request.user)

    # Restrict complaint access to managed departments
    complaint = get_object_or_404(
        Complaint.objects.filter(
            department__in=departments
        ).select_related(
            "user",
            "department",
            "category"
        ),
        pk=complaint_id
    )

    # Handle assignment form submission
    if request.method == "POST":

        action = request.POST.get("action")
        agent_id = request.POST.get("agent_id")
        remarks = request.POST.get("remarks", "").strip()

        try:

            if complaint.status in [
                Complaint.Status.RESOLVED,
                Complaint.Status.CLOSED,
            ]:
                raise ValidationError(
                    "Completed complaints cannot be assigned or reassigned."
                )

            if not agent_id:
                raise ValidationError(
                    "Please select an agent."
                )

            if action == "assign":

                manual_assign_complaint(
                    complaint_id=complaint.id,
                    agent_id=agent_id,
                    assigned_by=request.user,
                    remarks=remarks
                )

                messages.success(
                    request,
                    "Complaint successfully assigned to the selected agent."
                )

            elif action == "reassign":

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

            else:
                raise ValidationError(
                    "Invalid assignment action."
                )

            return redirect(
                "assignments:complaint_detail",
                complaint_id=complaint.id
            )

        except ValidationError as error:

            messages.error(
                request,
                " ".join(error.messages)
            )

    # Current assignment
    current_assignment = (
        Assignment.objects
        .filter(
            complaint=complaint,
            is_current=True
        )
        .select_related("agent")
        .first()
    )

    # Assignment history
    assignment_history = (
        Assignment.objects
        .filter(complaint=complaint)
        .select_related("agent", "assigned_by")
        .order_by("-assigned_at")
    )

    # Status history
    status_history = (
        complaint.status_history
        .select_related("changed_by")
        .order_by("-created_at")
    )

    # Comments
    comments = (
        complaint.comments
        .select_related("user")
        .order_by("-created_at")
    )

    # Available agents in this department
    agent_profiles = (
        AgentProfile.objects
        .filter(
            department=complaint.department,
            is_active=True,
            availability=AgentProfile.Availability.AVAILABLE,
            user__is_active=True,
            user__role=User.Role.AGENT,
        )
        .select_related("user", "department")
        .order_by("user__username")
    )

    active_statuses = [
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
        Complaint.Status.WAITING_FOR_USER,
        Complaint.Status.REOPENED,
    ]

    agent_options = []

    for profile in agent_profiles:

        workload = Assignment.objects.filter(
            agent=profile.user,
            is_current=True,
            complaint__status__in=active_statuses,
        ).count()

        agent_options.append({
            "profile": profile,
            "workload": workload,
            "max_workload": profile.max_workload,
            "has_capacity": workload < profile.max_workload,
        })

    context = {
        "complaint": complaint,
        "current_assignment": current_assignment,
        "assignment_history": assignment_history,
        "status_history": status_history,
        "comments": comments,
        "agent_options": agent_options,
    }

    return render(
        request,
        "assignments/complaint_detail.html",
        context
    )
