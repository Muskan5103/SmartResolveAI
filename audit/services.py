
from .models import AuditLog


def get_client_ip(request):
    if request is None:
        return None

    return request.META.get("REMOTE_ADDR")


def log_activity(
    *,
    user,
    action,
    module,
    description,
    request=None,
    object_id=""
):
    """
    Save an activity to the audit log.
    """

    return AuditLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action=action,
        module=module,
        description=description,
        object_id=str(object_id) if object_id else "",
        ip_address=get_client_ip(request)
    )
