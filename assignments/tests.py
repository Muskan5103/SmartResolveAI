
from django.test import SimpleTestCase
from types import SimpleNamespace

from assignments.permissions import can_manage_complaint


class ComplaintPermissionTests(SimpleTestCase):

    def setUp(self):
        self.manager = SimpleNamespace(
            id=1,
            is_authenticated=True,
            is_superuser=False,
            role="MANAGER"
        )

        self.complaint = SimpleNamespace(
            department=SimpleNamespace(manager_id=1)
        )

    def test_superuser_can_manage_complaint(self):
        user = SimpleNamespace(
            id=10,
            is_authenticated=True,
            is_superuser=True,
            role="USER"
        )

        self.assertTrue(
            can_manage_complaint(user, self.complaint)
        )

    def test_admin_can_manage_complaint(self):
        user = SimpleNamespace(
            id=2,
            is_authenticated=True,
            is_superuser=False,
            role="ADMIN"
        )

        self.assertTrue(
            can_manage_complaint(user, self.complaint)
        )

    def test_department_manager_can_manage_own_department(self):
        self.assertTrue(
            can_manage_complaint(
                self.manager,
                self.complaint
            )
        )

    def test_manager_cannot_manage_other_department(self):
        self.complaint.department.manager_id = 5

        self.assertFalse(
            can_manage_complaint(
                self.manager,
                self.complaint
            )
        )

    def test_agent_cannot_manage_complaint(self):
        agent = SimpleNamespace(
            id=3,
            is_authenticated=True,
            is_superuser=False,
            role="AGENT"
        )

        self.assertFalse(
            can_manage_complaint(agent, self.complaint)
        )

    def test_user_cannot_manage_complaint(self):
        user = SimpleNamespace(
            id=4,
            is_authenticated=True,
            is_superuser=False,
            role="USER"
        )

        self.assertFalse(
            can_manage_complaint(user, self.complaint)
        )

    def test_unauthenticated_user_cannot_manage(self):
        user = SimpleNamespace(
            is_authenticated=False
        )

        self.assertFalse(
            can_manage_complaint(user, self.complaint)
        )
