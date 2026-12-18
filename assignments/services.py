
from django.db import transaction
from django.core.exceptions import ValidationError
from notifications.services import (
    notify_complaint_assigned,
    notify_complaint_reassigned,
)
from accounts.models import User
from complaints.models import Complaint, StatusHistory
from departments.models import AgentProfile
from assignments.models import Assignment
from assignments.permissions import can_manage_complaint
from audit.models import AuditLog
from audit.services import log_activity
ACTIVE_STATUSES = [
    Complaint.Status.ASSIGNED,
    Complaint.Status.IN_PROGRESS,
    Complaint.Status.WAITING_FOR_USER,
    Complaint.Status.REOPENED,
]


@transaction.atomic
def auto_assign_complaint(complaint, assigned_by=None):

    # Lock complaint to prevent simultaneous assignments
    complaint = Complaint.objects.select_for_update().get(
        pk=complaint.pk
    )

    if complaint.status in [
        Complaint.Status.RESOLVED,
        Complaint.Status.CLOSED,
    ]:
        raise ValidationError(
            "Resolved or closed complaints cannot be assigned."
        )

    # Find available agents in the complaint's department
    agents = list(
        AgentProfile.objects.select_for_update()
        .filter(
            department=complaint.department,
            is_active=True,
            availability=AgentProfile.Availability.AVAILABLE,
            user__is_active=True,
            user__role=User.Role.AGENT,
        )
        .select_related('user')
        .order_by('created_at', 'id')
    )

    if not agents:
        raise ValidationError(
            "No available agents found in this department."
        )

    eligible_agents = []

    # Calculate current workload
    for profile in agents:

        workload = Assignment.objects.filter(
            agent=profile.user,
            is_current=True,
            complaint__status__in=ACTIVE_STATUSES,
        ).count()

        if workload < profile.max_workload:
            eligible_agents.append(
                (profile, workload)
            )

    if not eligible_agents:
        raise ValidationError(
            "All available agents have reached maximum workload."
        )

    # Select agent with lowest workload
    selected_profile, selected_workload = min(
        eligible_agents,
        key=lambda item: (item[1], item[0].id)
    )

    # Deactivate previous assignment if reassigning
    Assignment.objects.filter(
        complaint=complaint,
        is_current=True,
    ).update(is_current=False)

    # Create new assignment
    assignment = Assignment.objects.create(
        complaint=complaint,
        agent=selected_profile.user,
        assigned_by=assigned_by,
        assignment_type=Assignment.AssignmentType.AUTOMATIC,
        is_current=True,
    )
    notify_complaint_assigned(
    complaint,
    selected_profile.user
)

    # Update complaint status
    complaint.status = Complaint.Status.ASSIGNED
    complaint.save(update_fields=['status', 'updated_at'])

    log_activity(
        user=assigned_by,
        action=AuditLog.Action.ASSIGN,
        module="Assignment Management",
        description=(
            f"Complaint '{complaint.complaint_number}' "
            f"automatically assigned to agent "
            f"'{selected_profile.user.username}'."
        ),
        object_id=complaint.pk
    )

    return assignment


@transaction.atomic
def manual_assign_complaint(
    complaint_id,
    agent_id,
    assigned_by,
    remarks=""
):
    """
    Manually assign an unassigned complaint to an agent.
    """

    if assigned_by is None or not assigned_by.is_authenticated:
        raise ValidationError(
            "An authenticated manager is required."
        )

    # Lock complaint
    complaint = (
        Complaint.objects
        .select_for_update()
        .get(pk=complaint_id)
    )

    # Verify manager authorization
    if not can_manage_complaint(assigned_by, complaint):
        raise ValidationError(
            "You are not authorized to manage this complaint."
        )

    # Validate complaint status
    if complaint.status in [
        Complaint.Status.RESOLVED,
        Complaint.Status.CLOSED,
    ]:
        raise ValidationError(
            "Completed complaints cannot be assigned."
        )

    # Check existing assignment
    if Assignment.objects.filter(
        complaint=complaint,
        is_current=True
    ).exists():
        raise ValidationError(
            "Complaint is already assigned. Use reassignment instead."
        )

    # Lock selected agent profile
    profile = (
        AgentProfile.objects
        .select_for_update()
        .select_related("user", "department")
        .filter(user_id=agent_id)
        .first()
    )

    if profile is None:
        raise ValidationError(
            "Selected agent profile does not exist."
        )

    # Validate agent
    if (
        not profile.is_active
        or not profile.user.is_active
        or profile.user.role != User.Role.AGENT
    ):
        raise ValidationError(
            "Selected agent is inactive or invalid."
        )

    if profile.availability != AgentProfile.Availability.AVAILABLE:
        raise ValidationError(
            "Selected agent is not available."
        )

    if profile.department_id != complaint.department_id:
        raise ValidationError(
            "Agent must belong to the complaint's department."
        )

    # Calculate current workload
    workload = Assignment.objects.filter(
        agent=profile.user,
        is_current=True,
        complaint__status__in=ACTIVE_STATUSES,
    ).count()

    if workload >= profile.max_workload:
        raise ValidationError(
            "Selected agent has reached maximum workload."
        )

    # Create assignment
    assignment = Assignment.objects.create(
        complaint=complaint,
        agent=profile.user,
        assigned_by=assigned_by,
        assignment_type=Assignment.AssignmentType.MANUAL,
        is_current=True,
    )

    notify_complaint_assigned(
    complaint,
    profile.user
)

    old_status = complaint.status

    complaint.status = Complaint.Status.ASSIGNED

    complaint.save(
        update_fields=["status", "updated_at"]
    )

    # Record status history
    StatusHistory.objects.create(
        complaint=complaint,
        old_status=old_status,
        new_status=Complaint.Status.ASSIGNED,
        changed_by=assigned_by,
        remarks=remarks or "Complaint manually assigned.",
    )

    log_activity(
        user=assigned_by,
        action=AuditLog.Action.ASSIGN,
        module="Assignment Management",
        description=(
            f"Complaint '{complaint.complaint_number}' "
            f"manually assigned to agent "
            f"'{profile.user.username}' "
            f"by '{assigned_by.username}'."
        ),
        object_id=complaint.pk
    )


    return assignment



@transaction.atomic
def reassign_complaint(
    complaint_id,
    new_agent_id,
    assigned_by,
    remarks=""
):
    """
    Manually reassign a complaint to another agent.
    Preserves the complete assignment history.
    """

    if assigned_by is None or not assigned_by.is_authenticated:
        raise ValidationError(
            "An authenticated manager is required."
        )

    # Lock complaint
    complaint = (
        Complaint.objects
        .select_for_update()
        .get(pk=complaint_id)
    )
    # Verify manager/admin authorization
    if not can_manage_complaint(assigned_by, complaint):
        raise ValidationError(
            "You are not authorized to manage this complaint."
        )

    # Prevent reassignment of completed complaints
    if complaint.status in [
        Complaint.Status.RESOLVED,
        Complaint.Status.CLOSED,
    ]:
        raise ValidationError(
            "Resolved or closed complaints cannot be reassigned."
        )

    # Find and lock the new agent profile
    profile = (
        AgentProfile.objects
        .select_for_update()
        .select_related("user", "department")
        .filter(user_id=new_agent_id)
        .first()
    )

    if profile is None:
        raise ValidationError(
            "The selected user does not have an agent profile."
        )

    # Validate agent
    if (
    not profile.is_active
    or not profile.user.is_active
    or profile.user.role != User.Role.AGENT
):
        raise ValidationError(
        "Selected agent is inactive or invalid."
    )

    if profile.availability != AgentProfile.Availability.AVAILABLE:
        raise ValidationError("Selected agent is not available.")

    if profile.department_id != complaint.department_id:
        raise ValidationError(
            "Agent must belong to the complaint's department."
        )

    # Find current assignment
    current_assignment = (
        Assignment.objects
        .select_for_update()
        .filter(
            complaint=complaint,
            is_current=True
        )
        .first()
    )

    if current_assignment is None:
        raise ValidationError(
            "No current assignment exists for this complaint."
        )

    if current_assignment.agent_id == profile.user_id:
        raise ValidationError(
            "Complaint is already assigned to this agent."
        )

    # Calculate new agent's active workload
    active_statuses = [
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
        Complaint.Status.WAITING_FOR_USER,
        Complaint.Status.REOPENED,
    ]

    workload = Assignment.objects.filter(
        agent=profile.user,
        is_current=True,
        complaint__status__in=active_statuses,
    ).count()

    if workload >= profile.max_workload:
        raise ValidationError(
            "Selected agent has reached maximum workload."
        )

    # Preserve old assignment in history
    current_assignment.is_current = False
    current_assignment.save(update_fields=["is_current"])

    # Create new manual assignment
    new_assignment = Assignment.objects.create(
        complaint=complaint,
        agent=profile.user,
        assigned_by=assigned_by,
        assignment_type=Assignment.AssignmentType.MANUAL,
        is_current=True,
    )
    notify_complaint_reassigned(
    complaint,
    new_agent=profile.user,
    old_agent=current_assignment.agent
)

    # Update complaint status
    old_status = complaint.status
    complaint.status = Complaint.Status.ASSIGNED
    complaint.save(update_fields=["status", "updated_at"])

    # Record status history
    StatusHistory.objects.create(
        complaint=complaint,
        old_status=old_status,
        new_status=Complaint.Status.ASSIGNED,
        changed_by=assigned_by,
        remarks=remarks or "Complaint manually reassigned.",
    )


    log_activity(
        user=assigned_by,
        action=AuditLog.Action.REASSIGN,
        module="Assignment Management",
        description=(
            f"Complaint '{complaint.complaint_number}' "
            f"reassigned from agent "
            f"'{current_assignment.agent.username}' "
            f"to '{profile.user.username}' "
            f"by '{assigned_by.username}'."
        ),
        object_id=complaint.pk
    )

    return new_assignment
