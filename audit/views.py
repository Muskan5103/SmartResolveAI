
import csv
from io import BytesIO

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from .models import AuditLog


def require_audit_admin(user):
    if not (
        user.is_authenticated
        and (
            user.is_superuser
            or user.role == "ADMIN"
        )
    ):
        raise PermissionDenied(
            "Only administrators can access audit logs."
        )


def get_filtered_audit_logs(request):
    logs = AuditLog.objects.select_related("user").all()

    search = request.GET.get("q", "").strip()
    action = request.GET.get("action", "").strip()
    module = request.GET.get("module", "").strip()
    start_date = request.GET.get("start_date", "").strip()
    end_date = request.GET.get("end_date", "").strip()

    if search:
        logs = logs.filter(
            Q(user__username__icontains=search)
            | Q(description__icontains=search)
            | Q(object_id__icontains=search)
            | Q(ip_address__icontains=search)
        )

    if action in AuditLog.Action.values:
        logs = logs.filter(action=action)

    if module:
        logs = logs.filter(module=module)

    if start_date:
        parsed_start = parse_date(start_date)
        if parsed_start:
            logs = logs.filter(
                created_at__date__gte=parsed_start
            )

    if end_date:
        parsed_end = parse_date(end_date)
        if parsed_end:
            logs = logs.filter(
                created_at__date__lte=parsed_end
            )

    return logs


@login_required
def admin_audit_list(request):
    require_audit_admin(request.user)

    logs = get_filtered_audit_logs(request)

    paginator = Paginator(logs, 20)
    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    context = {
        "page_obj": page_obj,
        "logs": page_obj.object_list,
        "total_logs": AuditLog.objects.count(),
        "login_logs": AuditLog.objects.filter(
            action=AuditLog.Action.LOGIN
        ).count(),
        "status_logs": AuditLog.objects.filter(
            action=AuditLog.Action.STATUS_CHANGE
        ).count(),
        "modules": AuditLog.objects.order_by(
            "module"
        ).values_list(
            "module", flat=True
        ).distinct(),
        "action_choices": AuditLog.Action.choices,
        "search": request.GET.get("q", "").strip(),
        "selected_action": request.GET.get("action", "").strip(),
        "selected_module": request.GET.get("module", "").strip(),
        "start_date": request.GET.get("start_date", "").strip(),
        "end_date": request.GET.get("end_date", "").strip(),
    }

    return render(
        request,
        "audit/admin_audit_list.html",
        context
    )


def audit_export_rows(request):
    logs = get_filtered_audit_logs(request)

    for log in logs.iterator():
        yield [
            timezone.localtime(log.created_at).strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            log.user.username if log.user else "System",
            log.action,
            log.module,
            log.description,
            log.object_id,
            str(log.ip_address or ""),
        ]


EXPORT_HEADERS = [
    "Date & Time",
    "Username",
    "Action",
    "Module",
    "Description",
    "Object ID",
    "IP Address",
]


def safe_export_value(value):
    """
    Prevent spreadsheet formula injection in exported audit data.
    """
    value = str(value if value is not None else "")

    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value

    return value


@login_required
def export_audit_csv(request):
    require_audit_admin(request.user)

    response = HttpResponse(
        content_type="text/csv; charset=utf-8"
    )
    response["Content-Disposition"] = (
        'attachment; filename="audit_logs.csv"'
    )

    response.write("\ufeff")

    writer = csv.writer(response)
    writer.writerow(EXPORT_HEADERS)

    for row in audit_export_rows(request):
        writer.writerow([
            safe_export_value(value)
            for value in row
        ])

    return response


@login_required
def export_audit_excel(request):
    require_audit_admin(request.user)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Audit Logs"

    sheet.append(EXPORT_HEADERS)

    header_fill = PatternFill(
        start_color="17365D",
        end_color="17365D",
        fill_type="solid"
    )

    for cell in sheet[1]:
        cell.font = Font(
            bold=True,
            color="FFFFFF"
        )
        cell.fill = header_fill
        cell.alignment = Alignment(
            horizontal="center"
        )

    for row in audit_export_rows(request):
        sheet.append([
            safe_export_value(value)
            for value in row
        ])

    widths = [22, 22, 20, 26, 65, 18, 20]

    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[
            get_column_letter(index)
        ].width = width

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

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
        'attachment; filename="audit_logs.xlsx"'
    )

    return response
