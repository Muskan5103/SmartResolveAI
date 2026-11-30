
from django.test import TestCase
from django.core.exceptions import ValidationError

from accounts.models import User
from complaints.models import Complaint, Category, StatusHistory
from departments.models import Department, AgentProfile
from assignments.models import Assignment
from assignments.services import (
    manual_assign_complaint,
    reassign_complaint,
)


class AssignmentServiceTests(TestCase):

    def setUp(self):
        # Create manager
        self.manager = User.objects.create_user(
            username="test_manager",
            password="testpassword123",
            role=User.Role.MANAGER
        )

        # Create department
        self.department = Department.objects.create(
            name="IT Support",
            manager=self.manager
        )

        # Create first agent
        self.agent1 = User.objects.create_user(
            username="agent_one",
            password="testpassword123",
            role=User.Role.AGENT
        )

        self.profile1 = AgentProfile.objects.create(
            user=self.agent1,
            department=self.department,
            employee_code="EMP001",
            availability=AgentProfile.Availability.AVAILABLE,
            max_workload=5
        )

        # Create second agent
        self.agent2 = User.objects.create_user(
            username="agent_two",
            password="testpassword123",
            role=User.Role.AGENT
        )

        self.profile2 = AgentProfile.objects.create(
            user=self.agent2,
            department=self.department,
            employee_code="EMP002",
            availability=AgentProfile.Availability.AVAILABLE,
            max_workload=5
        )

        # Create category
        self.category = Category.objects.create(
            name="Technical Support",
            department=self.department
        )

        # Create complaint
        self.complaint = self.create_complaint()

    def create_complaint(self, title="Test Complaint"):
        return Complaint.objects.create(
            user=self.manager,
            title=title,
            description="Test complaint description",
            category=self.category,
            department=self.department
        )

    def test_manual_assignment_success(self):
        assignment = manual_assign_complaint(
            complaint_id=self.complaint.id,
            agent_id=self.agent1.id,
            assigned_by=self.manager,
            remarks="Assigned for testing"
        )

        self.complaint.refresh_from_db()

        self.assertEqual(assignment.agent, self.agent1)
        self.assertTrue(assignment.is_current)

        self.assertEqual(
            self.complaint.status,
            Complaint.Status.ASSIGNED
        )

        self.assertEqual(
            Assignment.objects.filter(
                complaint=self.complaint,
                is_current=True
            ).count(),
            1
        )

        self.assertEqual(
            StatusHistory.objects.filter(
                complaint=self.complaint
            ).count(),
            1
        )

    def test_manual_assignment_rejects_already_assigned_complaint(self):
        manual_assign_complaint(
            complaint_id=self.complaint.id,
            agent_id=self.agent1.id,
            assigned_by=self.manager
        )

        with self.assertRaises(ValidationError):
            manual_assign_complaint(
                complaint_id=self.complaint.id,
                agent_id=self.agent2.id,
                assigned_by=self.manager
            )

    def test_reassignment_success_preserves_history(self):
        old_assignment = manual_assign_complaint(
            complaint_id=self.complaint.id,
            agent_id=self.agent1.id,
            assigned_by=self.manager
        )

        new_assignment = reassign_complaint(
            complaint_id=self.complaint.id,
            new_agent_id=self.agent2.id,
            assigned_by=self.manager,
            remarks="Reassigned for workload balancing"
        )

        self.complaint.refresh_from_db()
        old_assignment.refresh_from_db()

        self.assertFalse(old_assignment.is_current)
        self.assertTrue(new_assignment.is_current)

        self.assertEqual(new_assignment.agent, self.agent2)

        self.assertEqual(
            self.complaint.status,
            Complaint.Status.ASSIGNED
        )

        self.assertEqual(
            Assignment.objects.filter(
                complaint=self.complaint
            ).count(),
            2
        )

        self.assertEqual(
            Assignment.objects.filter(
                complaint=self.complaint,
                is_current=True
            ).count(),
            1
        )

        self.assertEqual(
            StatusHistory.objects.filter(
                complaint=self.complaint
            ).count(),
            2
        )

    def test_reassignment_to_same_agent_is_rejected(self):
        manual_assign_complaint(
            complaint_id=self.complaint.id,
            agent_id=self.agent1.id,
            assigned_by=self.manager
        )

        with self.assertRaises(ValidationError):
            reassign_complaint(
                complaint_id=self.complaint.id,
                new_agent_id=self.agent1.id,
                assigned_by=self.manager
            )

    def test_assignment_rejected_when_agent_reaches_maximum_workload(self):
        self.profile1.max_workload = 1
        self.profile1.save()

        # Assign another active complaint to agent1
        existing_complaint = self.create_complaint(
            title="Existing Complaint"
        )

        manual_assign_complaint(
            complaint_id=existing_complaint.id,
            agent_id=self.agent1.id,
            assigned_by=self.manager
        )

        # Attempt to assign another complaint to the same agent
        with self.assertRaises(ValidationError):
            manual_assign_complaint(
                complaint_id=self.complaint.id,
                agent_id=self.agent1.id,
                assigned_by=self.manager
            )

    def test_completed_complaints_cannot_be_assigned(self):
        for status in [
            Complaint.Status.RESOLVED,
            Complaint.Status.CLOSED
        ]:
            with self.subTest(status=status):
                complaint = self.create_complaint(
                    title=f"Complaint {status}"
                )

                complaint.status = status
                complaint.save()

                with self.assertRaises(ValidationError):
                    manual_assign_complaint(
                        complaint_id=complaint.id,
                        agent_id=self.agent1.id,
                        assigned_by=self.manager
                    )

    def test_unauthorized_agent_cannot_assign_complaint(self):
        with self.assertRaises(ValidationError):
            manual_assign_complaint(
                complaint_id=self.complaint.id,
                agent_id=self.agent1.id,
                assigned_by=self.agent1
            )

    def test_inactive_agent_cannot_receive_assignment(self):
        self.profile1.is_active = False
        self.profile1.save()

        with self.assertRaises(ValidationError):
            manual_assign_complaint(
                complaint_id=self.complaint.id,
                agent_id=self.agent1.id,
                assigned_by=self.manager
            )

    def test_agent_from_another_department_cannot_receive_assignment(self):
        another_department = Department.objects.create(
            name="HR Support"
        )

        another_agent = User.objects.create_user(
            username="other_agent",
            password="testpassword123",
            role=User.Role.AGENT
        )

        AgentProfile.objects.create(
            user=another_agent,
            department=another_department,
            employee_code="EMP003"
        )

        with self.assertRaises(ValidationError):
            manual_assign_complaint(
                complaint_id=self.complaint.id,
                agent_id=another_agent.id,
                assigned_by=self.manager
            )
