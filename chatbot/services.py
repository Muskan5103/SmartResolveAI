
import re

from django.utils import timezone

from complaints.models import Complaint


COMPLAINT_NUMBER_PATTERN = re.compile(
    r"\bSR-\d{8}-[A-F0-9]{8}\b",
    re.IGNORECASE
)

STATUS_KEYWORDS = (
    "status",
    "track",
    "tracking",
    "progress",
    "update",
    "where is my complaint",
    "my complaint",
)


def get_complaint_status_reply(user, message):
    """
    Return a factual complaint status response.

    Customers can only retrieve complaints belonging to themselves.
    Returns None when the message is not a status enquiry.
    """

    normalized_message = message.lower()

    complaint_number_match = COMPLAINT_NUMBER_PATTERN.search(message)

    is_status_question = any(
        keyword in normalized_message
        for keyword in STATUS_KEYWORDS
    )

    if not complaint_number_match and not is_status_question:
        return None

    # This lookup is currently implemented for customers only.
    if user.role != "USER":
        return (
            "Complaint tracking for your role is not enabled yet. "
            "I can still help you with general questions about "
            "the complaint management system."
        )

    if not complaint_number_match:
        return (
            "Sure! I can help you check your complaint status. "
            "Please provide your complaint reference number, "
            "for example SR-20261119-DE59823B."
        )

    complaint_number = complaint_number_match.group(0).upper()

    # Critical security check: only retrieve this user's complaint.
    complaint = (
        Complaint.objects
        .select_related("category", "department")
        .filter(
            complaint_number__iexact=complaint_number,
            user=user
        )
        .first()
    )

    if complaint is None:
        return (
            "I couldn't find a complaint with that reference number "
            "in your account. Please check the number and try again."
        )

    updated_at = timezone.localtime(
        complaint.updated_at
    ).strftime("%d %b %Y, %I:%M %p")

    return (
        f"Here is the latest information for your complaint "
        f"{complaint.complaint_number}:\n\n"
        f"Title: {complaint.title}\n"
        f"Category: {complaint.category.name}\n"
        f"Department: {complaint.department.name}\n"
        f"Status: {complaint.get_status_display()}\n"
        f"Priority: {complaint.get_priority_display()}\n"
        f"Last updated: {updated_at}\n\n"
        "This information is retrieved directly from your "
        "complaint record."
    )
