
from django.db.models import Count
from django.db.models import Count, Q
from complaints.models import Complaint
from assignments.models import Assignment
from departments.models import Department, AgentProfile


def get_role(user):
    return str(getattr(user, "role", "USER")).upper()


def get_database_context(user):
    """
    Return read-only complaint statistics and summaries
    filtered by the logged-in user's role.
    """

    role = get_role(user)

    # ADMIN: system-wide information.
    if role == "ADMIN" or user.is_superuser:
        complaints = Complaint.objects.all()

        status_counts = dict(
            complaints.values_list("status")
            .annotate(total=Count("id"))
        )

        department_counts = list(
            Department.objects.annotate(
                complaint_count=Count("complaints")
            ).values(
                "name",
                "complaint_count"
            )
        )

        return {
            "role": "ADMIN",
            "total_complaints": complaints.count(),
            "status_counts": status_counts,
            "department_counts": department_counts,
        }

    # CUSTOMER: only their own complaints.
    if role == "USER":
        complaints = Complaint.objects.filter(user=user)

        status_counts = dict(
            complaints.values_list("status")
            .annotate(total=Count("id"))
        )

        recent = list(
            complaints.select_related(
                "category",
                "department"
            ).order_by("-created_at").values(
                "complaint_number",
                "title",
                "status",
                "priority",
                "category__name",
                "department__name",
                "created_at",
            )[:5]
        )

        return {
            "role": "USER",
            "total_complaints": complaints.count(),
            "status_counts": status_counts,
            "recent_complaints": recent,
        }

    # AGENT: only complaints with their current assignments.
    if role == "AGENT":
        assignments = Assignment.objects.filter(
            agent=user,
            is_current=True
        ).select_related(
            "complaint",
            "complaint__category",
            "complaint__department",
        )

        complaints = Complaint.objects.filter(
            assignments__in=assignments
        ).distinct()

        status_counts = dict(
            complaints.values_list("status")
            .annotate(total=Count("id"))
        )

        recent = list(
            complaints.order_by("-updated_at").values(
                "complaint_number",
                "title",
                "status",
                "priority",
                "department__name",
            )[:10]
        )

        return {
            "role": "AGENT",
            "current_assigned_count": assignments.count(),
            "status_counts": status_counts,
            "assigned_complaints": recent,
        }

    # MANAGER: only departments managed by this user.
    if role == "MANAGER":
        departments = Department.objects.filter(
            manager=user,
            is_active=True
        )

        complaints = Complaint.objects.filter(
            department__in=departments
        )

        status_counts = dict(
            complaints.values_list("status")
            .annotate(total=Count("id"))
        )

        department_data = list(
            departments.annotate(
                complaint_count=Count("complaints")
            ).values(
                "name",
                "complaint_count"
            )
        )

        agent_data = list(
            AgentProfile.objects.filter(
                department__in=departments,
                is_active=True
            ).annotate(
                current_workload=Count(
                    "user__complaint_assignments",
                    filter=Q(
                        user__complaint_assignments__is_current= True
                    )
                )
            ).values(
                "user__username",
                "department__name",
                "availability",
                "max_workload",
                "current_workload",
            )
        )

        return {
            "role": "MANAGER",
            "total_complaints": complaints.count(),
            "status_counts": status_counts,
            "departments": department_data,
            "agent_workloads": agent_data,
        }

    # Unknown roles receive no database information.
    return {
        "role": role,
        "message": "No database context is available for this role."
    }
