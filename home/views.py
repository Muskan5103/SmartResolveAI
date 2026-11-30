from django.shortcuts import render, redirect
from django.contrib import messages

from feedback.forms import ContactMessageForm


def landing_page(request):

    if request.method == "POST" and request.POST.get("form_type") == "contact":

        form = ContactMessageForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                "Your message has been sent successfully! We'll get back to you soon."
            )

            return redirect("home:landing")

    else:
        form = ContactMessageForm()

    return render(request, "home/landing.html", {
        "contact_form": form,
    })
