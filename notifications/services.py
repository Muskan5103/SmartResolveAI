from notifications.models import Notification

def create_notification(
    recipient,
    notification_type,
    title,
    message,
    complaint=None
):
    """
    Create a notification for a user.
    """

    if recipient is None or not recipient.is_active:
        return None

    return Notification.objects.create(
        recipient=recipient,
        complaint=complaint,
        notification_type=notification_type,
        title=title,
        message=message
    )


def notify_complaint_assigned(complaint, agent):
    """Notify the assigned agent and customer."""

    create_notification(
        recipient=agent,
        notification_type=Notification.NotificationType.COMPLAINT_ASSIGNED,
        title="New Complaint Assigned",
        message=(
            f"Complaint {complaint.complaint_number} "
            f"has been assigned to you."
        ),
        complaint=complaint
    )

    if complaint.user:
        create_notification(
            recipient=complaint.user,
            notification_type=Notification.NotificationType.COMPLAINT_ASSIGNED,
            title="Support Agent Assigned",
            message=(
                f"Your complaint {complaint.complaint_number} "
                f"has been assigned to {agent.get_full_name() or agent.username}."
            ),
            complaint=complaint
        )


def notify_complaint_reassigned(complaint, new_agent, old_agent=None):
    """Notify relevant users when a complaint is reassigned."""

    create_notification(
        recipient=new_agent,
        notification_type=Notification.NotificationType.COMPLAINT_REASSIGNED,
        title="Complaint Reassigned to You",
        message=(
            f"Complaint {complaint.complaint_number} "
            "has been reassigned to you."
        ),
        complaint=complaint
    )

    if old_agent and old_agent.pk != new_agent.pk:
        create_notification(
            recipient=old_agent,
            notification_type=Notification.NotificationType.COMPLAINT_REASSIGNED,
            title="Complaint Reassigned",
            message=(
                f"Complaint {complaint.complaint_number} "
                "has been reassigned to another agent."
            ),
            complaint=complaint
        )

    if complaint.user:
        create_notification(
            recipient=complaint.user,
            notification_type=Notification.NotificationType.COMPLAINT_REASSIGNED,
            title="Complaint Assignment Updated",
            message=(
                f"The support agent for complaint "
                f"{complaint.complaint_number} has changed."
            ),
            complaint=complaint
        )


def notify_status_updated(complaint, new_status):
    """Notify the customer when their complaint status changes."""

    if complaint.user:
        create_notification(
            recipient=complaint.user,
            notification_type=Notification.NotificationType.STATUS_UPDATED,
            title="Complaint Status Updated",
            message=(
                f"Your complaint {complaint.complaint_number} "
                f"status is now {complaint.get_status_display()}."
            ),
            complaint=complaint
        )


def notify_public_update(complaint):
    """Notify the customer when an agent posts a public update."""

    if complaint.user:
        create_notification(
            recipient=complaint.user,
            notification_type=Notification.NotificationType.PUBLIC_UPDATE,
            title="New Update from Support Team",
            message=(
                f"The support team has posted a new update "
                f"for complaint {complaint.complaint_number}."
            ),
            complaint=complaint
        )
