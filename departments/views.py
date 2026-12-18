
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import render
from audit.models import AuditLog
from audit.services import log_activity
from assignments.models import Assignment
from complaints.models import Complaint
from departments.models import Department, AgentProfile
from django.contrib import messages
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages

from .models import Department
from .forms import (
    AdminDepartmentForm,
    AdminAgentCreateForm,
    AdminAgentUpdateForm,
)

from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.utils import timezone
from datetime import date
from complaints.models import StatusHistory



@login_required
def agent_list(request):

    user = request.user

    # Department-level access control
    if user.is_superuser or user.role == "ADMIN":
        departments = Department.objects.filter(is_active=True)

    elif user.role == "MANAGER":
        departments = Department.objects.filter(
            manager=user,
            is_active=True
        )

    else:
        raise PermissionDenied(
            "You are not authorized to access agent management."
        )

    # Get agents belonging to managed departments
    agents = (
        AgentProfile.objects
        .filter(department__in=departments)
        .select_related("user", "department")
        .order_by("user__username")
    )

    # Search
    search = request.GET.get("search", "").strip()

    if search:
        agents = agents.filter(
            Q(user__username__icontains=search) |
            Q(employee_code__icontains=search) |
            Q(department__name__icontains=search)
        )

    # Availability filter
    availability = request.GET.get("availability", "")

    if availability in AgentProfile.Availability.values:
        agents = agents.filter(availability=availability)

    # Active / inactive filter
    active_filter = request.GET.get("active", "")

    if active_filter == "active":
        agents = agents.filter(is_active=True)

    elif active_filter == "inactive":
        agents = agents.filter(is_active=False)

    active_statuses = [
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
        Complaint.Status.WAITING_FOR_USER,
        Complaint.Status.REOPENED,
    ]

    # Calculate agent workload
    agent_data = []

    for profile in agents:

        workload = Assignment.objects.filter(
            agent=profile.user,
            is_current=True,
            complaint__status__in=active_statuses,
            complaint__department=profile.department
        ).count()

        maximum = profile.max_workload

        utilization = (
            round((workload / maximum) * 100, 1)
            if maximum > 0 else 0
        )

        agent_data.append({
            "profile": profile,
            "user": profile.user,
            "department": profile.department,
            "workload": workload,
            "max_workload": maximum,
            "utilization": utilization,
        })

    context = {
        "agent_data": agent_data,
        "total_agents": AgentProfile.objects.filter(
            department__in=departments
        ).count(),

        "available_agents": AgentProfile.objects.filter(
            department__in=departments,
            is_active=True,
            availability=AgentProfile.Availability.AVAILABLE
        ).count(),

        "busy_agents": AgentProfile.objects.filter(
            department__in=departments,
            is_active=True,
            availability=AgentProfile.Availability.BUSY
        ).count(),

        "offline_agents": AgentProfile.objects.filter(
            department__in=departments,
            availability=AgentProfile.Availability.OFFLINE
        ).count(),

        "search": search,
        "selected_availability": availability,
        "selected_active": active_filter,
        "availability_choices": AgentProfile.Availability.choices,
    }

    return render(
        request,
        "departments/agent_list.html",
        context
    )



@login_required
def agent_detail(request, agent_id):

    user = request.user

    # Authorization
    if user.is_superuser or user.role == "ADMIN":
        departments = Department.objects.filter(is_active=True)

    elif user.role == "MANAGER":
        departments = Department.objects.filter(
            manager=user,
            is_active=True
        )

    else:
        raise PermissionDenied(
            "You are not authorized to access agent details."
        )

    # Fetch agent only from managed departments
    profile = get_object_or_404(
        AgentProfile.objects.select_related(
            "user", "department"
        ).filter(
            department__in=departments
        ),
        pk=agent_id
    )

    # Handle availability update
    if request.method == "POST":

        new_availability = request.POST.get("availability")

        if new_availability not in AgentProfile.Availability.values:
            messages.error(request, "Invalid availability selected.")

        elif not profile.is_active:
            messages.error(
                request,
                "Inactive agents cannot have their availability changed."
            )

        else:
            profile.availability = new_availability
            profile.save(update_fields=["availability"])

            messages.success(
                request,
                "Agent availability updated successfully."
            )

            return redirect(
                "departments:agent_detail",
                agent_id=profile.id
            )

    # Active complaint statuses
    active_statuses = [
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
        Complaint.Status.WAITING_FOR_USER,
        Complaint.Status.REOPENED,
    ]

    # Calculate workload
    workload = Assignment.objects.filter(
        agent=profile.user,
        is_current=True,
        complaint__status__in=active_statuses,
        complaint__department=profile.department
    ).count()

    maximum = profile.max_workload

    utilization = (
        round((workload / maximum) * 100, 1)
        if maximum > 0 else 0
    )

    # Current assignments
    current_assignments = (
        Assignment.objects.filter(
            agent=profile.user,
            is_current=True,
            complaint__department=profile.department
        )
        .select_related("complaint")
        .order_by("-assigned_at")
    )

    context = {
        "profile": profile,
        "workload": workload,
        "maximum": maximum,
        "utilization": utilization,
        "current_assignments": current_assignments,
        "availability_choices": AgentProfile.Availability.choices,
    }

    return render(
        request,
        "departments/agent_detail.html",
        context
    )






@login_required
def agent_performance(request):

    user = request.user

    # ----------------------------------
    # 1. DEPARTMENT-LEVEL AUTHORIZATION
    # ----------------------------------

    if user.is_superuser or user.role == "ADMIN":

        departments = Department.objects.filter(
            is_active=True
        )

    elif user.role == "MANAGER":

        departments = Department.objects.filter(
            manager=user,
            is_active=True
        )

    else:
        raise PermissionDenied(
            "You are not authorized to view agent performance."
        )

    # ----------------------------------
    # 2. FETCH ACTIVE AGENT PROFILES
    # ----------------------------------

    agent_profiles = list(
        AgentProfile.objects.filter(
            department__in=departments,
            is_active=True,
            user__is_active=True
        ).select_related(
            "user",
            "department"
        ).order_by("user__username")
    )

    active_statuses = [
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
        Complaint.Status.WAITING_FOR_USER,
        Complaint.Status.REOPENED,
    ]

    performance_data = []

    total_assigned_all = 0
    total_resolved_all = 0
    total_active_all = 0

    # ----------------------------------
    # 3. CALCULATE INDIVIDUAL PERFORMANCE
    # ----------------------------------

    for profile in agent_profiles:

        agent = profile.user

        # Total distinct complaints assigned historically
        total_assigned = (
            Assignment.objects.filter(
                agent=agent,
                complaint__department=profile.department
            )
            .values("complaint_id")
            .distinct()
            .count()
        )

        # ----------------------------------
        # 4. RESOLVED COMPLAINTS
        # ----------------------------------

        resolved_history = (
            StatusHistory.objects.filter(
                new_status=Complaint.Status.RESOLVED,
                complaint__department=profile.department,
                changed_by=agent
            )
            .select_related("complaint")
            .order_by("-created_at", "-id")
        )

        resolved_complaints = set()
        resolution_minutes = []

        for history in resolved_history:

            complaint = history.complaint

            # Count each complaint only once per agent
            if complaint.id in resolved_complaints:
                continue

            # Find the latest assignment to ANY agent
            # before the resolution event
            latest_assignment = (
                Assignment.objects.filter(
                    complaint=complaint,
                    assigned_at__lte=history.created_at
                )
                .order_by("-assigned_at", "-id")
                .first()
            )

            if latest_assignment is None:
                continue

            # Credit resolution only to the agent
            # who owned the complaint at resolution time
            if latest_assignment.agent_id != agent.id:
                continue

            resolved_complaints.add(complaint.id)

            # Calculate handling time
            duration = (
                history.created_at -
                latest_assignment.assigned_at
            )

            if duration.total_seconds() >= 0:

                resolution_minutes.append(
                    duration.total_seconds() / 60
                )

        total_resolved = len(resolved_complaints)

        # ----------------------------------
        # 5. CURRENT ACTIVE WORKLOAD
        # ----------------------------------

        total_active = Assignment.objects.filter(
            agent=agent,
            is_current=True,
            complaint__department=profile.department,
            complaint__status__in=active_statuses
        ).count()

        # ----------------------------------
        # 6. RESOLUTION RATE
        # ----------------------------------

        resolution_rate = (
            round(
                (total_resolved / total_assigned) * 100,
                1
            )
            if total_assigned > 0 else 0
        )

        # ----------------------------------
        # 7. AVERAGE RESOLUTION TIME
        # ----------------------------------

        average_resolution_hours = (
            round(
                sum(resolution_minutes) /
                len(resolution_minutes) / 60,
                2
            )
            if resolution_minutes else 0
        )

        # ----------------------------------
        # 8. STORE AGENT PERFORMANCE
        # ----------------------------------

        performance_data.append({

            "agent": agent,

            "department": profile.department,

            "employee_code": profile.employee_code,

            "availability": profile.availability,

            "total_assigned": total_assigned,

            "total_resolved": total_resolved,

            "total_active": total_active,

            "resolution_rate": resolution_rate,

            "average_resolution_hours": average_resolution_hours,

        })

        # Update overall statistics
        total_assigned_all += total_assigned
        total_resolved_all += total_resolved
        total_active_all += total_active

    # ----------------------------------
    # 9. RANK AGENTS
    # ----------------------------------

    performance_data.sort(
        key=lambda item: (
            item["resolution_rate"],
            item["total_resolved"],
            -item["average_resolution_hours"]
            if item["average_resolution_hours"] > 0
            else 0
        ),
        reverse=True
    )

    for index, item in enumerate(
        performance_data,
        start=1
    ):
        item["rank"] = index

    # ----------------------------------
    # 10. MONTHLY RESOLUTION TRENDS
    # ----------------------------------

    today = timezone.localdate()

    months = []

    for offset in range(5, -1, -1):

        month_index = (
            today.year * 12 +
            today.month - 1 - offset
        )

        year, month = divmod(month_index, 12)

        months.append(
            date(year, month + 1, 1)
        )

    first_month = months[0]

    # Count resolutions across managed departments
    monthly_resolutions = (
        StatusHistory.objects.filter(
            new_status=Complaint.Status.RESOLVED,
            complaint__department__in=departments,
            created_at__date__gte=first_month
        )
        .annotate(
            month=TruncMonth("created_at")
        )
        .values("month")
        .annotate(
            total=Count("complaint_id", distinct=True)
        )
        .order_by("month")
    )

    monthly_lookup = {
        item["month"].strftime("%Y-%m"): item["total"]
        for item in monthly_resolutions
    }

    monthly_labels = [
        month.strftime("%b %Y")
        for month in months
    ]

    monthly_data = [
        monthly_lookup.get(
            month.strftime("%Y-%m"),
            0
        )
        for month in months
    ]

    # ----------------------------------
    # 11. DASHBOARD CONTEXT
    # ----------------------------------

    context = {

        "performance_data": performance_data,

        "total_agents": len(agent_profiles),

        "total_assigned": total_assigned_all,

        "total_resolved": total_resolved_all,

        "total_active": total_active_all,

        "monthly_labels": monthly_labels,

        "monthly_data": monthly_data,

    }

    # ----------------------------------
    # 12. RENDER PERFORMANCE DASHBOARD
    # ----------------------------------

    return render(
        request,
        "departments/agent_performance.html",
        context
    )




@login_required
def agent_profile_detail(request, agent_id):

    user = request.user

    # ----------------------------------
    # 1. AUTHORIZATION
    # ----------------------------------

    if user.is_superuser or user.role == "ADMIN":

        departments = Department.objects.filter(
            is_active=True
        )

    elif user.role == "MANAGER":

        departments = Department.objects.filter(
            manager=user,
            is_active=True
        )

    else:
        raise PermissionDenied(
            "You are not authorized to view agent profiles."
        )

    # ----------------------------------
    # 2. GET AGENT PROFILE
    # ----------------------------------

    profile = get_object_or_404(
        AgentProfile.objects.select_related(
            "user",
            "department"
        ).filter(
            department__in=departments
        ),
        user_id=agent_id
    )

    agent = profile.user

    # ----------------------------------
    # 3. ACTIVE COMPLAINT STATUSES
    # ----------------------------------

    active_statuses = [
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
        Complaint.Status.WAITING_FOR_USER,
        Complaint.Status.REOPENED,
    ]

    # ----------------------------------
    # 4. CURRENT ASSIGNMENTS
    # ----------------------------------

    current_assignments = (
        Assignment.objects.filter(
            agent=agent,
            is_current=True,
            complaint__department=profile.department,
            complaint__status__in=active_statuses
        )
        .select_related(
            "complaint",
            "complaint__category",
            "complaint__user"
        )
        .order_by("-assigned_at")
    )

    total_active = current_assignments.count()

    # ----------------------------------
    # 5. TOTAL ASSIGNED COMPLAINTS
    # ----------------------------------

    total_assigned = (
        Assignment.objects.filter(
            agent=agent,
            complaint__department=profile.department
        )
        .values("complaint_id")
        .distinct()
        .count()
    )

    # ----------------------------------
    # 6. RESOLVED COMPLAINTS
    # ----------------------------------

    resolved_history = (
        StatusHistory.objects.filter(
            changed_by=agent,
            new_status=Complaint.Status.RESOLVED,
            complaint__department=profile.department
        )
        .select_related("complaint")
        .order_by("-created_at", "-id")
    )

    resolved_complaints = []
    resolved_ids = set()

    for history in resolved_history:

        complaint = history.complaint

        if complaint.id in resolved_ids:
            continue

        latest_assignment = (
            Assignment.objects.filter(
                complaint=complaint,
                assigned_at__lte=history.created_at
            )
            .order_by("-assigned_at", "-id")
            .first()
        )

        if (
            latest_assignment is None
            or latest_assignment.agent_id != agent.id
        ):
            continue

        resolved_ids.add(complaint.id)
        resolved_complaints.append(complaint)

    total_resolved = len(resolved_complaints)

    # ----------------------------------
    # 7. WORKLOAD UTILIZATION
    # ----------------------------------

    max_workload = profile.max_workload

    utilization = (
        round((total_active / max_workload) * 100, 1)
        if max_workload > 0 else 0
    )

    # ----------------------------------
    # 8. RESOLUTION RATE
    # ----------------------------------

    resolution_rate = (
        round((total_resolved / total_assigned) * 100, 1)
        if total_assigned > 0 else 0
    )

    # ----------------------------------
    # 9. ASSIGNMENT HISTORY
    # ----------------------------------

    assignment_history = (
        Assignment.objects.filter(
            agent=agent,
            complaint__department=profile.department
        )
        .select_related(
            "complaint",
            "assigned_by"
        )
        .order_by("-assigned_at")
    )

    # ----------------------------------
    # 10. PROFILE CONTEXT
    # ----------------------------------

    context = {

        "profile": profile,

        "agent": agent,

        "department": profile.department,

        "current_assignments": current_assignments,

        "assignment_history": assignment_history,

        "resolved_complaints": resolved_complaints,

        "total_assigned": total_assigned,

        "total_resolved": total_resolved,

        "total_active": total_active,

        "max_workload": max_workload,

        "utilization": utilization,

        "resolution_rate": resolution_rate,

    }

    return render(
        request,
        "departments/agent_profile_detail.html",
        context
    )


def is_system_admin(user):
    return user.is_authenticated and (
        user.is_superuser or user.role == "ADMIN"
    )


@login_required
def admin_department_list(request):
    if not is_system_admin(request.user):
        raise PermissionDenied

    departments = Department.objects.select_related(
        "manager"
    ).all()

    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()

    if search:
        departments = departments.filter(
            Q(name__icontains=search) |
            Q(email__icontains=search) |
            Q(manager__username__icontains=search)
        )

    if status == "active":
        departments = departments.filter(is_active=True)
    elif status == "inactive":
        departments = departments.filter(is_active=False)

    context = {
        "departments": departments,
        "search": search,
        "selected_status": status,
        "total_departments": Department.objects.count(),
        "active_departments": Department.objects.filter(
            is_active=True
        ).count(),
        "inactive_departments": Department.objects.filter(
            is_active=False
        ).count(),
    }

    return render(
        request,
        "accounts/admin/department_list.html",
        context
    )


@login_required
def admin_department_create(request):
    if not is_system_admin(request.user):
        raise PermissionDenied

    if request.method == "POST":
        form = AdminDepartmentForm(request.POST)

        if form.is_valid():
            department = form.save()
            log_activity(
    user=request.user,
    action=AuditLog.Action.CREATE,
    module="Department Management",
    description=f"Created department '{department.name}'.",
    request=request,
    object_id=department.pk
)

            messages.success(
                request,
                "Department created successfully."
            )
            return redirect("accounts:admin_department_list")
    else:
        form = AdminDepartmentForm()

    return render(
        request,
        "accounts/admin/department_form.html",
        {
            "form": form,
            "page_title": "Create Department",
        }
    )


@login_required
def admin_department_edit(request, department_id):
    if not is_system_admin(request.user):
        raise PermissionDenied

    department = get_object_or_404(
        Department,
        pk=department_id
    )
    old_name = department.name
    old_manager_id = department.manager_id
    old_is_active = department.is_active

    if request.method == "POST":
        form = AdminDepartmentForm(
            request.POST,
            instance=department
        )

        if form.is_valid():
            form.save()
            department.refresh_from_db()

            changes = []

            if old_name != department.name:
                changes.append(
                    f"Name changed from '{old_name}' to '{department.name}'"
                )

            if old_manager_id != department.manager_id:
                changes.append("Department manager changed")

            if old_is_active != department.is_active:
                changes.append(
                    f"Active status changed to {department.is_active}"
                )

            log_activity(
                user=request.user,
                action=AuditLog.Action.UPDATE,
                module="Department Management",
                description=(
                    f"Updated department '{department.name}'. "
                    + ("; ".join(changes) if changes else "Department details updated.")
                ),
                request=request,
                object_id=department.pk
            )

            messages.success(
                request,
                "Department updated successfully."
            )
            return redirect("accounts:admin_department_list")
    else:
        form = AdminDepartmentForm(instance=department)

    return render(
        request,
        "accounts/admin/department_form.html",
        {
            "form": form,
            "page_title": "Edit Department",
            "department": department,
        }
    )


@login_required
def admin_department_toggle_status(request, department_id):
    if not is_system_admin(request.user):
        raise PermissionDenied

    if request.method != "POST":
        raise PermissionDenied

    department = get_object_or_404(
        Department,
        pk=department_id
    )

    department.is_active = not department.is_active
    department.save(update_fields=["is_active", "updated_at"])
    log_activity(
    user=request.user,
    action=AuditLog.Action.UPDATE,
    module="Department Management",
    description=(
        f"{'Activated' if department.is_active else 'Deactivated'} "
        f"department '{department.name}'."
    ),
    request=request,
    object_id=department.pk
)

    messages.success(
        request,
        "Department activated successfully."
        if department.is_active
        else "Department deactivated successfully."
    )

    return redirect("accounts:admin_department_list")



def is_system_admin(user):
    return user.is_authenticated and (
        user.is_superuser or user.role == "ADMIN"
    )


@login_required
def admin_agent_list(request):
    if not is_system_admin(request.user):
        raise PermissionDenied

    agents = AgentProfile.objects.select_related(
        "user", "department"
    ).all()

    search = request.GET.get("q", "").strip()
    availability = request.GET.get("availability", "")
    status = request.GET.get("status", "")

    if search:
        agents = agents.filter(
            Q(user__username__icontains=search) |
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(user__email__icontains=search) |
            Q(employee_code__icontains=search) |
            Q(department__name__icontains=search)
        )

    if availability in AgentProfile.Availability.values:
        agents = agents.filter(availability=availability)

    if status == "active":
        agents = agents.filter(is_active=True)
    elif status == "inactive":
        agents = agents.filter(is_active=False)

    return render(request, "accounts/admin/agent_list.html", {
        "agents": agents,
        "search": search,
        "selected_availability": availability,
        "selected_status": status,
        "total_agents": AgentProfile.objects.count(),
        "active_agents": AgentProfile.objects.filter(is_active=True).count(),
        "inactive_agents": AgentProfile.objects.filter(is_active=False).count(),
        "availability_choices": AgentProfile.Availability.choices,
    })


@login_required
def admin_agent_create(request):
    if not is_system_admin(request.user):
        raise PermissionDenied

    if request.method == "POST":
        form = AdminAgentCreateForm(request.POST)

        if form.is_valid():
            form.save()
            agent_profile = form.save()

            log_activity(
                user=request.user,
                action=AuditLog.Action.CREATE,
                module="Agent Management",
                description=(
                    f"Created agent '{agent_profile.user.username}' "
                    f"in department '{agent_profile.department.name}'."
                ),
                request=request,
                object_id=agent_profile.pk
            )
            messages.success(request, "Agent created successfully.")
            return redirect("accounts:admin_agent_list")
    else:
        form = AdminAgentCreateForm()

    return render(request, "accounts/admin/agent_form.html", {
        "form": form,
        "page_title": "Create Agent",
    })


@login_required
def admin_agent_edit(request, agent_id):
    if not is_system_admin(request.user):
        raise PermissionDenied

    profile = get_object_or_404(
        AgentProfile.objects.select_related("user"),
        pk=agent_id
    )
    old_department_id = profile.department_id
    old_availability = profile.availability
    old_max_workload = profile.max_workload
    old_is_active = profile.is_active

    if request.method == "POST":
        form = AdminAgentUpdateForm(request.POST, instance=profile)

        if form.is_valid():
            form.save()
            profile.refresh_from_db()

            changes = []

            if old_department_id != profile .department_id:
                changes.append("Department changed")

            if old_availability != profile.availability:
                changes.append(
                    f"Availability changed from {old_availability} "
                    f"to {profile.availability}"
                )

            if old_max_workload != profile.max_workload:
                changes.append(
                    f"Maximum workload changed from {old_max_workload} "
                    f"to {profile.max_workload}"
                )

            if old_is_active != profile.is_active:
                changes.append(
                    f"Active status changed to {profile.is_active}"
                )

            log_activity(
                user=request.user,
                action=AuditLog.Action.UPDATE,
                module="Agent Management",
                description=(
                    f"Updated agent '{profile.user.username}'. "
                    + (
                        "; ".join(changes)
                        if changes
                        else "Agent profile details updated."
                    )
                ),
                request=request,
                object_id=profile.pk
            )
            messages.success(request, "Agent updated successfully.")
            return redirect("accounts:admin_agent_list")
    else:
        form = AdminAgentUpdateForm(instance=profile)

    return render(request, "accounts/admin/agent_form.html", {
        "form": form,
        "page_title": "Edit Agent",
        "agent": profile,
    })


@login_required
@require_POST
def admin_agent_toggle_status(request, agent_id):
    if not is_system_admin(request.user):
        raise PermissionDenied

    profile = get_object_or_404(AgentProfile, pk=agent_id)

    profile.is_active = not profile.is_active
    profile.user.is_active = profile.is_active

    profile.save(update_fields=["is_active"])
    profile.user.save(update_fields=["is_active"])
    log_activity(
    user=request.user,
    action=AuditLog.Action.UPDATE,
    module="Agent Management",
    description=(
        f"{'Activated' if profile.is_active else 'Deactivated'} "
        f"agent '{profile.user.username}'."
    ),
    request=request,
    object_id=profile.pk
)

    messages.success(
        request,
        "Agent activated successfully."
        if profile.is_active
        else "Agent deactivated successfully."
    )

    return redirect("accounts:admin_agent_list")
