from django.shortcuts import render, redirect
from django.contrib import messages
from .forms import ContactMessageForm
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from django.db.models import Q
from django.utils import timezone

from .models import ContactMessage
def is_system_admin(user):
    return (
        user.is_authenticated
        and (
            user.is_superuser
            or user.role == "ADMIN"
        )
    )

def contact_view(request):

    if request.method == "POST":
        form = ContactMessageForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                "Your message has been sent successfully! We'll get back to you soon."
            )

            return redirect("feedback:contact")

        messages.error(request, "Please correct the errors below.")

    else:
        form = ContactMessageForm()

    return render(request, "feedback/contact.html", {
        "form": form
    })


@login_required
def admin_contact_list(request):

    if not is_system_admin(request.user):
        raise PermissionDenied

    contact_messages = ContactMessage.objects.all()

    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()

    if search:
        contact_messages = contact_messages.filter(
            Q(name__icontains=search)
            | Q(email__icontains=search)
            | Q(subject__icontains=search)
        )

    if status == "unread":
        contact_messages = contact_messages.filter(is_read=False)

    elif status == "read":
        contact_messages = contact_messages.filter(is_read=True)

    context = {
        "contact_messages": contact_messages,
        "search": search,
        "status": status,
        "total_messages": ContactMessage.objects.count(),
        "unread_messages": ContactMessage.objects.filter(
            is_read=False
        ).count(),
        "read_messages": ContactMessage.objects.filter(
            is_read=True
        ).count(),
    }

    return render(
        request,
        "feedback/admin/contact_list.html",
        context
    )

@login_required
def admin_contact_detail(request, message_id):

    if not is_system_admin(request.user):
        raise PermissionDenied

    contact_message = get_object_or_404(
        ContactMessage,
        pk=message_id
    )

    if not contact_message.is_read:
        contact_message.is_read = True
        contact_message.save(update_fields=["is_read"])

    return render(
        request,
        "feedback/admin/contact_detail.html",
        {"contact_message": contact_message}
    )


@login_required
@require_POST
def admin_contact_toggle_read(request, message_id):

    if not is_system_admin(request.user):
        raise PermissionDenied

    contact_message = get_object_or_404(
        ContactMessage,
        pk=message_id
    )

    contact_message.is_read = not contact_message.is_read

    contact_message.save(update_fields=["is_read"])

    return redirect("feedback:admin_contact_list")


@login_required
@require_POST
def admin_contact_delete(request, message_id):

    if not is_system_admin(request.user):
        raise PermissionDenied

    contact_message = get_object_or_404(
        ContactMessage,
        pk=message_id
    )

    contact_message.delete()

    messages.success(
        request,
        "Contact message deleted successfully."
    )

    return redirect("feedback:admin_contact_list")


@login_required
@require_POST
def admin_contact_reply(request, message_id):

    if not is_system_admin(request.user):
        raise PermissionDenied

    contact_message = get_object_or_404(
        ContactMessage,
        pk=message_id
    )

    reply = request.POST.get("reply", "").strip()

    if not reply:
        messages.error(request, "Please enter a reply.")
        return redirect(
            "feedback:admin_contact_detail",
            message_id=message_id
        )

    if len(reply) > 10000:
        messages.error(request, "Reply cannot exceed 10,000 characters.")
        return redirect(
            "feedback:admin_contact_detail",
            message_id=message_id
        )

    try:
        sent = send_mail(
            subject=f"Re: {contact_message.subject}",
            message=reply,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[contact_message.email],
            fail_silently=False,
        )

        if sent:
            messages.success(request, "Reply sent successfully.")
        else:
            messages.error(request, "The email could not be sent.")

    except Exception:
        messages.error(
            request,
            "Email delivery failed. Please check your email configuration."
        )

    return redirect(
        "feedback:admin_contact_detail",
        message_id=message_id
    )
