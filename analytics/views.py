from datetime import date

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.shortcuts import render

from accounts.models import User
from complaints.models import Complaint
from departments.models import Department, AgentProfile
from assignments.models import Assignment
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
def is_admin_user(user):
    return (
        user.is_authenticated
        and (
            user.is_superuser
            or user.role == User.Role.ADMIN
        )
    )

@login_required
def admin_analytics(request):

    # Admin-only access
    if not (
        request.user.is_superuser
        or request.user.role == User.Role.ADMIN
    ):
        raise PermissionDenied(
            "Only administrators can access analytics."
        )

    # ----------------------------------
    # 1. COMPLAINT STATISTICS
    # ----------------------------------

    complaints = Complaint.objects.all()

    statistics = complaints.aggregate(
        total=Count("id"),
        submitted=Count(
            "id",
            filter=Q(status=Complaint.Status.SUBMITTED)
        ),
        under_review=Count(
            "id",
            filter=Q(status=Complaint.Status.UNDER_REVIEW)
        ),
        assigned=Count(
            "id",
            filter=Q(status=Complaint.Status.ASSIGNED)
        ),
        in_progress=Count(
            "id",
            filter=Q(status=Complaint.Status.IN_PROGRESS)
        ),
        waiting=Count(
            "id",
            filter=Q(status=Complaint.Status.WAITING_FOR_USER)
        ),
        resolved=Count(
            "id",
            filter=Q(status=Complaint.Status.RESOLVED)
        ),
        closed=Count(
            "id",
            filter=Q(status=Complaint.Status.CLOSED)
        ),
        reopened=Count(
            "id",
            filter=Q(status=Complaint.Status.REOPENED)
        ),
    )

    completed = (
        statistics["resolved"] + statistics["closed"]
    )

    resolution_rate = (
        round(completed / statistics["total"] * 100, 2)
        if statistics["total"] else 0
    )

    # ----------------------------------
    # 2. STATUS DISTRIBUTION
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
    # 3. PRIORITY DISTRIBUTION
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
    # 4. DEPARTMENT PERFORMANCE
    # ----------------------------------

    departments = Department.objects.annotate(
    total_complaints=Count("complaints"),
    resolved_complaints=Count(
        "complaints",
        filter=Q(
            complaints__status__in=[
                Complaint.Status.RESOLVED,
                Complaint.Status.CLOSED,
            ]
        )
    )
).order_by("-total_complaints")

    department_data = []

    for department in departments:

        total = department.total_complaints
        resolved = department.resolved_complaints

        rate = (
            round(resolved / total * 100, 2)
            if total else 0
        )

        department_data.append({
            "department": department.name,
            "total": total,
            "resolved": resolved,
            "resolution_rate": rate,
        })

    # ----------------------------------
    # 5. AGENT PERFORMANCE
    # ----------------------------------

    agent_profiles = AgentProfile.objects.filter(
        is_active=True
    ).select_related(
        "user",
        "department"
    )

    active_statuses = [
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
        Complaint.Status.WAITING_FOR_USER,
        Complaint.Status.REOPENED,
    ]

    agent_data = []

    for profile in agent_profiles:

        current_assignments = Assignment.objects.filter(
            agent=profile.user,
            is_current=True
        )

        workload = current_assignments.filter(
            complaint__status__in=active_statuses
        ).count()

        resolved_count = Assignment.objects.filter(
    agent=profile.user,
    is_current=True,
    complaint__status__in=[
        Complaint.Status.RESOLVED,
        Complaint.Status.CLOSED,
    ]
).values("complaint").distinct().count()

        agent_data.append({
            "name": profile.user.get_full_name()
                    or profile.user.username,
            "department": profile.department.name,
            "workload": workload,
            "max_workload": profile.max_workload,
            "resolved": resolved_count,
            "availability": profile.get_availability_display(),
        })

    # ----------------------------------
    # 6. MONTHLY COMPLAINT TRENDS
    # ----------------------------------

    today = date.today()

    months = []

    for offset in range(5, -1, -1):

        month_index = (
            today.year * 12 + today.month - 1 - offset
        )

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
    # 7. DASHBOARD CONTEXT
    # ----------------------------------

    context = {
        **statistics,

        "completed": completed,
        "resolution_rate": resolution_rate,

        "status_chart_labels": status_chart_labels,
        "status_chart_data": status_chart_data,

        "priority_chart_labels": priority_chart_labels,
        "priority_chart_data": priority_chart_data,

        "department_data": department_data,
        "agent_data": agent_data,

        "monthly_chart_labels": monthly_chart_labels,
        "monthly_chart_data": monthly_chart_data,
    }

    return render(
        request,
        "analytics/admin_analytics.html",
        context
    )


@login_required
def export_analytics_excel(request):

    if not is_admin_user(request.user):
        raise PermissionDenied(
            "Only administrators can export reports."
        )

    complaints = Complaint.objects.all()

    workbook = Workbook()

    # --------------------------------
    # Sheet 1: Summary
    # --------------------------------

    summary = workbook.active
    summary.title = "Summary"

    summary.append(["SmartResolve AI - Analytics Report"])
    summary.append(["Generated At", timezone.localtime().strftime("%d-%m-%Y %H:%M")])
    summary.append([])
    summary.append(["Metric", "Count"])

    metrics = [
        ("Total Complaints", complaints.count()),
        ("Submitted", complaints.filter(status=Complaint.Status.SUBMITTED).count()),
        ("Under Review", complaints.filter(status=Complaint.Status.UNDER_REVIEW).count()),
        ("Assigned", complaints.filter(status=Complaint.Status.ASSIGNED).count()),
        ("In Progress", complaints.filter(status=Complaint.Status.IN_PROGRESS).count()),
        ("Waiting for User", complaints.filter(status=Complaint.Status.WAITING_FOR_USER).count()),
        ("Resolved", complaints.filter(status=Complaint.Status.RESOLVED).count()),
        ("Closed", complaints.filter(status=Complaint.Status.CLOSED).count()),
        ("Reopened", complaints.filter(status=Complaint.Status.REOPENED).count()),
    ]

    for metric in metrics:
        summary.append(metric)

    # --------------------------------
    # Sheet 2: Departments
    # --------------------------------

    department_sheet = workbook.create_sheet("Departments")

    department_sheet.append([
        "Department",
        "Total Complaints",
        "Resolved / Closed",
        "Resolution Rate (%)",
    ])

    departments = Department.objects.annotate(
        total_complaints=Count("complaints"),
        resolved_complaints=Count(
            "complaints",
            filter=Q(
                complaints__status__in=[
                    Complaint.Status.RESOLVED,
                    Complaint.Status.CLOSED,
                ]
            )
        )
    )

    for department in departments:

        total = department.total_complaints
        resolved = department.resolved_complaints

        rate = round(resolved / total * 100, 2) if total else 0

        department_sheet.append([
            department.name,
            total,
            resolved,
            rate,
        ])

    # --------------------------------
    # Sheet 3: Agents
    # --------------------------------

    agent_sheet = workbook.create_sheet("Agents")

    agent_sheet.append([
        "Agent",
        "Department",
        "Active Workload",
        "Maximum Workload",
        "Resolved / Closed",
        "Availability",
    ])

    active_statuses = [
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
        Complaint.Status.WAITING_FOR_USER,
        Complaint.Status.REOPENED,
    ]

    for profile in AgentProfile.objects.filter(
        is_active=True
    ).select_related("user", "department"):

        assignments = Assignment.objects.filter(
            agent=profile.user,
            is_current=True
        )

        workload = assignments.filter(
            complaint__status__in=active_statuses
        ).count()

        resolved = assignments.filter(
            complaint__status__in=[
                Complaint.Status.RESOLVED,
                Complaint.Status.CLOSED,
            ]
        ).values("complaint").distinct().count()

        agent_sheet.append([
            profile.user.get_full_name() or profile.user.username,
            profile.department.name,
            workload,
            profile.max_workload,
            resolved,
            profile.get_availability_display(),
        ])

    # --------------------------------
    # Format worksheets
    # --------------------------------

    for sheet in workbook.worksheets:

        sheet.freeze_panes = "A2"

        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(
                start_color="243B64",
                end_color="243B64",
                fill_type="solid"
            )

        for column in sheet.columns:
            max_length = max(
                len(str(cell.value or ""))
                for cell in column
            )
            sheet.column_dimensions[
                column[0].column_letter
            ].width = min(max_length + 4, 35)

    # Summary title formatting
    summary["A1"].font = Font(
        bold=True,
        size=16,
        color="243B64"
    )

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )

    response["Content-Disposition"] = (
        'attachment; filename="SmartResolve_Analytics.xlsx"'
    )

    return response

@login_required
def export_analytics_pdf(request):

    if not is_admin_user(request.user):
        raise PermissionDenied(
            "Only administrators can export reports."
        )

    complaints = Complaint.objects.all()

    output = BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        rightMargin=30,
        leftMargin=30,
        topMargin=30,
        bottomMargin=30,
    )

    styles = getSampleStyleSheet()
    elements = []

    elements.append(
        Paragraph(
            "SmartResolve AI - Analytics Report",
            styles["Title"]
        )
    )

    elements.append(
        Paragraph(
            f"Generated: {timezone.localtime().strftime('%d-%m-%Y %H:%M')}",
            styles["Normal"]
        )
    )

    elements.append(Spacer(1, 20))

    # Complaint summary
    elements.append(
        Paragraph("Complaint Statistics", styles["Heading2"])
    )

    summary_data = [
        ["Metric", "Count"],
        ["Total Complaints", complaints.count()],
        ["Submitted", complaints.filter(status=Complaint.Status.SUBMITTED).count()],
        ["Under Review", complaints.filter(status=Complaint.Status.UNDER_REVIEW).count()],
        ["Assigned", complaints.filter(status=Complaint.Status.ASSIGNED).count()],
        ["In Progress", complaints.filter(status=Complaint.Status.IN_PROGRESS).count()],
        ["Waiting for User", complaints.filter(status=Complaint.Status.WAITING_FOR_USER).count()],
        ["Resolved", complaints.filter(status=Complaint.Status.RESOLVED).count()],
        ["Closed", complaints.filter(status=Complaint.Status.CLOSED).count()],
        ["Reopened", complaints.filter(status=Complaint.Status.REOPENED).count()],
    ]

    summary_table = Table(summary_data, repeatRows=1)

    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B64")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))

    elements.append(summary_table)
    elements.append(Spacer(1, 20))

    # Department performance
    elements.append(
        Paragraph("Department Performance", styles["Heading2"])
    )

    department_data = [[
        "Department",
        "Total",
        "Resolved / Closed",
        "Resolution Rate (%)",
    ]]

    departments = Department.objects.annotate(
        total_complaints=Count("complaints"),
        resolved_complaints=Count(
            "complaints",
            filter=Q(
                complaints__status__in=[
                    Complaint.Status.RESOLVED,
                    Complaint.Status.CLOSED,
                ]
            )
        )
    )

    for department in departments:

        total = department.total_complaints
        resolved = department.resolved_complaints

        rate = round(resolved / total * 100, 2) if total else 0

        department_data.append([
            department.name,
            total,
            resolved,
            f"{rate}%",
        ])

    department_table = Table(
        department_data,
        repeatRows=1,
        colWidths=[200, 90, 130, 130]
    )

    department_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B64")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))

    elements.append(department_table)

    document.build(elements)

    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type="application/pdf"
    )

    response["Content-Disposition"] = (
        'attachment; filename="SmartResolve_Analytics.pdf"'
    )

    return response
