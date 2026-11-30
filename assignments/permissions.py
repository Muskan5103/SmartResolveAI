
def can_manage_complaint(user, complaint):
    """
    Check whether a user can manage a complaint.
    """

    if not user or not user.is_authenticated:
        return False

    # Superuser has full access
    if user.is_superuser:
        return True

    # System administrator
    if user.role == "ADMIN":
        return True

    # Department manager can manage only their department
    if user.role == "MANAGER":
        return complaint.department.manager_id == user.id

    return False
