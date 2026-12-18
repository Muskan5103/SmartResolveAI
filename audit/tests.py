
from django.test import TestCase, RequestFactory
from django.urls import reverse
from django.contrib.auth import get_user_model

from audit.models import AuditLog
from audit.services import log_activity, get_client_ip


User = get_user_model()


class AuditLogTests(TestCase):

    def setUp(self):
        self.admin_user = User.objects.create_user(
            username="audit_admin",
            password="TestPassword123!",
            role=User.Role.ADMIN
        )

        self.normal_user = User.objects.create_user(
            username="audit_customer",
            password="TestPassword123!",
            role=User.Role.USER
        )

        self.factory = RequestFactory()

    def test_audit_log_creation(self):
        log_activity(
            user=self.admin_user,
            action=AuditLog.Action.CREATE,
            module="User Management",
            description="Created a test user.",
            object_id="100"
        )

        self.assertEqual(AuditLog.objects.count(), 1)

        audit = AuditLog.objects.first()

        self.assertEqual(audit.user, self.admin_user)
        self.assertEqual(audit.action, AuditLog.Action.CREATE)
        self.assertEqual(audit.module, "User Management")
        self.assertEqual(audit.object_id, "100")

    def test_anonymous_system_audit(self):
        log_activity(
            user=None,
            action=AuditLog.Action.ASSIGN,
            module="Assignment Management",
            description="System automatically assigned a complaint."
        )

        audit = AuditLog.objects.get()

        self.assertIsNone(audit.user)
        self.assertEqual(audit.action, AuditLog.Action.ASSIGN)

    def test_ip_address_recording(self):
        request = self.factory.get(
            "/",
            REMOTE_ADDR="192.0.2.10"
        )

        log_activity(
            user=self.admin_user,
            action=AuditLog.Action.LOGIN,
            module="Authentication",
            description="Admin logged in.",
            request=request
        )

        audit = AuditLog.objects.get()

        self.assertEqual(audit.ip_address, "192.0.2.10")
        self.assertEqual(get_client_ip(request), "192.0.2.10")

    def test_admin_can_access_audit_dashboard(self):
        self.client.force_login(self.admin_user)

        response = self.client.get(
            reverse("audit:admin_audit_list")
        )

        self.assertEqual(response.status_code, 200)

    def test_normal_user_cannot_access_audit_dashboard(self):
        self.client.force_login(self.normal_user)

        response = self.client.get(
            reverse("audit:admin_audit_list")
        )

        self.assertEqual(response.status_code, 403)



from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model

from audit.models import AuditLog
from assignments.models import Assignment
from assignments.services import (
    manual_assign_complaint,
    reassign_complaint,
)
from complaints.models import Complaint, Category
from departments.models import Department, AgentProfile

from django.core.exceptions import ValidationError


User = get_user_model()


class ComplaintAuditIntegrationTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.admin = User.objects.create_user(
            username="integration_admin",
            password="TestPassword123!",
            role=User.Role.ADMIN
        )

        cls.manager = User.objects.create_user(
            username="integration_manager",
            password="TestPassword123!",
            role=User.Role.MANAGER
        )

        cls.customer = User.objects.create_user(
            username="integration_customer",
            password="TestPassword123!",
            role=User.Role.USER
        )

        cls.agent1 = User.objects.create_user(
            username="integration_agent1",
            password="TestPassword123!",
            role=User.Role.AGENT
        )

        cls.agent2 = User.objects.create_user(
            username="integration_agent2",
            password="TestPassword123!",
            role=User.Role.AGENT
        )

        cls.department = Department.objects.create(
            name="Integration Test IT",
            manager=cls.manager,
            is_active=True
        )

        cls.category = Category.objects.create(
            name="Integration Test Software",
            department=cls.department
        )

        AgentProfile.objects.create(
            user=cls.agent1,
            department=cls.department,
            employee_code="TEST-AGENT-001",
            availability=AgentProfile.Availability.AVAILABLE,
            max_workload=10,
            is_active=True
        )

        AgentProfile.objects.create(
            user=cls.agent2,
            department=cls.department,
            employee_code="TEST-AGENT-002",
            availability=AgentProfile.Availability.AVAILABLE,
            max_workload=10,
            is_active=True
        )

    def setUp(self):
        self.complaint = Complaint.objects.create(
            user=self.customer,
            title="Software installation problem",
            description="Unable to install required software.",
            category=self.category,
            department=self.department,
            priority=Complaint.Priority.MEDIUM,
            status=Complaint.Status.SUBMITTED
        )

    def audit_count(self, action):
        return AuditLog.objects.filter(
            action=action,
            object_id=str(self.complaint.pk)
        ).count()

    # TEST 1: Successful status change
    def test_successful_status_change_creates_audit(self):

        self.client.force_login(self.admin)

        response = self.client.post(
            reverse(
                "accounts:admin_complaint_detail",
                args=[self.complaint.pk]
            ),
            {
                "action": "update_status",
                "new_status": Complaint.Status.UNDER_REVIEW,
                "remarks": "Complaint under review."
            }
        )

        self.assertEqual(response.status_code, 302)

        self.complaint.refresh_from_db()

        self.assertEqual(
            self.complaint.status,
            Complaint.Status.UNDER_REVIEW
        )

        self.assertEqual(
            self.audit_count(AuditLog.Action.STATUS_CHANGE),
            1
        )

    # TEST 2: Invalid status change
    def test_invalid_status_change_creates_no_audit(self):

        self.client.force_login(self.admin)

        response = self.client.post(
            reverse(
                "accounts:admin_complaint_detail",
                args=[self.complaint.pk]
            ),
            {
                "action": "update_status",
                "new_status": Complaint.Status.RESOLVED,
                "remarks": "Invalid direct resolution."
            }
        )

        self.assertEqual(response.status_code, 302)

        self.complaint.refresh_from_db()

        self.assertEqual(
            self.complaint.status,
            Complaint.Status.SUBMITTED
        )

        self.assertEqual(
            self.audit_count(AuditLog.Action.STATUS_CHANGE),
            0
        )

    # TEST 3: Manual assignment
    def test_manual_assignment_creates_one_audit(self):

        assignment = manual_assign_complaint(
            complaint_id=self.complaint.pk,
            agent_id=self.agent1.pk,
            assigned_by=self.manager,
            remarks="Assigning complaint for testing."
        )

        self.assertEqual(assignment.agent, self.agent1)

        self.assertTrue(assignment.is_current)

        self.assertEqual(
            self.audit_count(AuditLog.Action.ASSIGN),
            1
        )

    # TEST 4: Reassignment
    def test_reassignment_creates_one_audit(self):

        manual_assign_complaint(
            complaint_id=self.complaint.pk,
            agent_id=self.agent1.pk,
            assigned_by=self.manager
        )

        new_assignment = reassign_complaint(
            complaint_id=self.complaint.pk,
            new_agent_id=self.agent2.pk,
            assigned_by=self.manager,
            remarks="Reassigning to another agent."
        )

        self.assertEqual(new_assignment.agent, self.agent2)

        self.assertEqual(
            self.audit_count(AuditLog.Action.REASSIGN),
            1
        )

        self.assertEqual(
            Assignment.objects.filter(
                complaint=self.complaint,
                is_current=True
            ).count(),
            1
        )

    # TEST 5: Failed assignment
    def test_failed_assignment_creates_no_audit(self):

        with self.assertRaises(ValidationError):
            manual_assign_complaint(
                complaint_id=self.complaint.pk,
                agent_id=999999,
                assigned_by=self.manager
            )

        self.assertEqual(
            self.audit_count(AuditLog.Action.ASSIGN),
            0
        )

        self.assertFalse(
            Assignment.objects.filter(
                complaint=self.complaint,
                is_current=True
            ).exists()
        )




import csv
from io import BytesIO, StringIO

from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model

from openpyxl import load_workbook

from audit.models import AuditLog


User = get_user_model()


class AuditExportTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="export_admin",
            password="TestPassword123!",
            role=User.Role.ADMIN
        )

        cls.customer = User.objects.create_user(
            username="export_customer",
            password="TestPassword123!",
            role=User.Role.USER
        )

        AuditLog.objects.create(
            user=cls.admin,
            action=AuditLog.Action.LOGIN,
            module="Authentication",
            description="Administrator logged in.",
            object_id="1",
            ip_address="127.0.0.1"
        )

        AuditLog.objects.create(
            user=cls.admin,
            action=AuditLog.Action.UPDATE,
            module="User Management",
            description="Updated a user account.",
            object_id="2",
            ip_address="127.0.0.1"
        )

    def test_csv_export_downloads(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("audit:export_audit_csv")
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "text/csv",
            response["Content-Type"]
        )
        self.assertIn(
            "attachment",
            response["Content-Disposition"]
        )

        content = response.content.decode("utf-8-sig")
        rows = list(csv.reader(StringIO(content)))

        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0][0], "Date & Time")

    def test_excel_export_downloads(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("audit:export_audit_excel")
        )

        self.assertEqual(response.status_code, 200)

        workbook = load_workbook(
            BytesIO(response.content),
            read_only=True
        )

        try:
            sheet = workbook.active

            self.assertEqual(sheet.max_row, 3)
            self.assertEqual(
                sheet.cell(1, 1).value,
                "Date & Time"
            )
        finally:
            workbook.close()

    def test_csv_export_respects_action_filter(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("audit:export_audit_csv"),
            {"action": AuditLog.Action.LOGIN}
        )

        rows = list(
            csv.reader(
                StringIO(
                    response.content.decode("utf-8-sig")
                )
            )
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][2], AuditLog.Action.LOGIN)

    def test_excel_export_respects_module_filter(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("audit:export_audit_excel"),
            {"module": "User Management"}
        )

        workbook = load_workbook(
            BytesIO(response.content),
            read_only=True
        )

        try:
            sheet = workbook.active

            self.assertEqual(sheet.max_row, 2)
            self.assertEqual(
                sheet.cell(2, 4).value,
                "User Management"
            )
        finally:
            workbook.close()

    def test_normal_user_cannot_export(self):
        self.client.force_login(self.customer)

        for url_name in [
            "audit:export_audit_csv",
            "audit:export_audit_excel"
        ]:
            response = self.client.get(
                reverse(url_name)
            )

            self.assertEqual(response.status_code, 403)

    def test_csv_formula_injection_protection(self):
        AuditLog.objects.create(
            user=self.admin,
            action=AuditLog.Action.UPDATE,
            module="Security Testing",
            description="=1+1"
        )

        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("audit:export_audit_csv"),
            {"module": "Security Testing"}
        )

        rows = list(
            csv.reader(
                StringIO(
                    response.content.decode("utf-8-sig")
                )
            )
        )

        self.assertEqual(rows[1][4], "'=1+1")



from datetime import timedelta
from io import BytesIO

from django.test import TestCase
from django.urls import reverse
from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook

from audit.models import AuditLog
from audit.services import log_activity


class AdvancedAuditSecurityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth import get_user_model

        User = get_user_model()

        cls.admin = User.objects.create_user(
            username="security_admin",
            password="TestPassword123!",
            role=User.Role.ADMIN
        )

    # TEST 1: Anonymous access protection
    def test_anonymous_users_cannot_access_audit(self):

        urls = [
            "audit:admin_audit_list",
            "audit:export_audit_csv",
            "audit:export_audit_excel",
        ]

        for url_name in urls:
            response = self.client.get(
                reverse(url_name)
            )

            self.assertEqual(response.status_code, 302)

            self.assertIn(
                "/login",
                response.url
            )

    # TEST 2: Date filtering
    def test_date_filtering_in_csv_export(self):

        old_log = AuditLog.objects.create(
            user=self.admin,
            action=AuditLog.Action.LOGIN,
            module="Authentication",
            description="Old login activity."
        )

        recent_log = AuditLog.objects.create(
            user=self.admin,
            action=AuditLog.Action.UPDATE,
            module="User Management",
            description="Recent update activity."
        )

        old_date = timezone.now() - timedelta(days=10)

        AuditLog.objects.filter(
            pk=old_log.pk
        ).update(created_at=old_date)

        self.client.force_login(self.admin)

        today = timezone.localdate()

        response = self.client.get(
            reverse("audit:export_audit_csv"),
            {
                "start_date": today.isoformat(),
                "end_date": today.isoformat(),
            }
        )

        content = response.content.decode("utf-8-sig")

        self.assertIn(
            "Recent update activity.",
            content
        )

        self.assertNotIn(
            "Old login activity.",
            content
        )

    # TEST 3: Transaction rollback
    def test_audit_log_rollback_on_failure(self):

        initial_count = AuditLog.objects.count()

        try:
            with transaction.atomic():
                log_activity(
                    user=self.admin,
                    action=AuditLog.Action.UPDATE,
                    module="Security Testing",
                    description="This log should be rolled back."
                )

                raise ValueError(
                    "Simulated operation failure"
                )

        except ValueError:
            pass

        self.assertEqual(
            AuditLog.objects.count(),
            initial_count
        )

    # TEST 4: Excel formula injection protection
    def test_excel_formula_injection_protection(self):

        AuditLog.objects.create(
            user=self.admin,
            action=AuditLog.Action.UPDATE,
            module="Security Testing",
            description="=1+1"
        )

        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("audit:export_audit_excel"),
            {"module": "Security Testing"}
        )

        workbook = load_workbook(
            BytesIO(response.content),
            read_only=True
        )

        try:
            sheet = workbook.active

            self.assertEqual(
                sheet.cell(2, 5).value,
                "'=1+1"
            )

        finally:
            workbook.close()
