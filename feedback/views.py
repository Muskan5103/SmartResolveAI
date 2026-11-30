from django.shortcuts import render, redirect
from django.contrib import messages
from .forms import ContactMessageForm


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
