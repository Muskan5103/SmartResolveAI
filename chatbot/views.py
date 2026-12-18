
import json
from .context import get_database_context
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect

from ai_engine.exceptions import (
    AIConfigurationError,
    AIServiceError,
)
from ai_engine.services import generate_ai_response

from .models import ChatSession, ChatMessage
from .services import get_complaint_status_reply
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages



def get_role(user):
    if user.is_superuser:
        return "ADMIN"

    role = getattr(user, "role", "USER")

    if hasattr(role, "value"):
        role = role.value

    return str(role).upper()


def get_instant_reply(message, role):
    """Handle common questions without calling Gemini."""

    text = message.lower().strip()
    text = text.replace("?", "").replace("!", "").strip()

    # Greetings
    greetings = {
        "hi",
        "hello",
        "hey",
        "good morning",
        "good afternoon",
        "good evening",
    }

    if text in greetings:
        greetings_by_role = {
            "USER": (
                "Hello! Welcome to SmartResolve AI. "
                "I can help you submit complaints, track their status, "
                "and understand the complaint process. How can I help?"
            ),
            "AGENT": (
                "Hello! I'm SmartResolve AI. "
                "I can help you understand complaint workflows, "
                "status updates, and support procedures."
            ),
            "MANAGER": (
                "Hello! I'm SmartResolve AI. "
                "I can assist with department complaint workflows, "
                "assignments, and management guidance."
            ),
            "ADMIN": (
                "Hello, Administrator! I'm SmartResolve AI. "
                "I can assist with system workflows, user roles, "
                "and complaint management guidance."
            ),
        }

        return greetings_by_role.get(
            role,
            "Hello! How can I help you today?"
        )

    # Thanks
    if text in {"thanks", "thank you", "thankyou"}:
        return "You're welcome! I'm happy to help."

    # Help
    if text in {"help", "what can you do"}:
        if role == "USER":
            return (
                "I can help you submit a complaint, understand complaint "
                "statuses, and track your complaint using its reference number."
            )

        if role == "AGENT":
            return (
                "I can explain complaint handling, status updates, "
                "and support workflows. I can also help you understand "
                "your responsibilities as a support agent."
            )

        if role == "MANAGER":
            return (
                "I can explain department complaint management, "
                "assignment workflows, and complaint status procedures."
            )

        if role == "ADMIN":
            return (
                "I can explain system administration, user roles, "
                "department workflows, and complaint management."
            )

    # Complaint submission FAQ
    if (
        role == "USER"
        and any(
            phrase in text
            for phrase in (
                "how to submit complaint",
                "how do i submit complaint",
                "how can i file complaint",
                "how to file complaint",
            )
        )
    ):
        return (
            "To submit a complaint:\n"
            "1. Open Submit Complaint from your dashboard.\n"
            "2. Enter the complaint title and description.\n"
            "3. Select the appropriate category.\n"
            "4. Attach supporting files if needed.\n"
            "5. Submit the form.\n\n"
            "You can track your complaint using its reference number."
        )

    return None


@login_required
@require_POST
@csrf_protect
def send_message(request):

    try:
        data = json.loads(request.body)

        message = data.get("message", "").strip()
        session_id = data.get("session_id")

        if not message:
            return JsonResponse(
                {"error": "Please enter a message."},
                status=400
            )

        if len(message) > 4000:
            return JsonResponse(
                {"error": "Message cannot exceed 4000 characters."},
                status=400
            )

        # Only access sessions belonging to the logged-in user.
        if session_id:
            try:
                chat_session = ChatSession.objects.get(
                    id=session_id,
                    user=request.user
                )
            except ChatSession.DoesNotExist:
                return JsonResponse(
                    {"error": "Chat session not found."},
                    status=404
                )
        else:
            chat_session = ChatSession.objects.create(
                user=request.user,
                title=message[:50]
            )

        # Load conversation history before saving the new message.
        previous_messages = list(
            chat_session.messages.order_by("-created_at")[:20]
        )

        previous_messages.reverse()

        conversation_history = [
            {
                "role": (
                    "user"
                    if item.role == ChatMessage.Role.USER
                    else "model"
                ),
                "content": item.content
            }
            for item in previous_messages
        ]

        # Save user message.
        ChatMessage.objects.create(
            session=chat_session,
            role=ChatMessage.Role.USER,
            content=message
        )

        user_role = get_role(request.user)

        # 1. Check complaint records first.
        # This function must enforce complaint ownership and role permissions.
        complaint_reply = get_complaint_status_reply(
            request.user,
            message
        )

        if complaint_reply is not None:
            ai_reply = complaint_reply

        else:
            # 2. Handle common messages without Gemini.
            ai_reply = get_instant_reply(
                message,
                user_role
            )

            # 3. Use Gemini only for complex questions.
            if ai_reply is None:
                try:
                    database_context = get_database_context(request.user)

                    ai_reply = generate_ai_response(
                        message,
                        conversation_history=conversation_history,
                        user_role=user_role,
                        database_context=database_context
                    )

                except (AIServiceError, AIConfigurationError):
                    ai_reply = (
                        "I'm temporarily unable to connect to my AI service. "
                        "I can still help with common questions and "
                        "complaint tracking. Please try your question again shortly."
                    )

        # Save assistant response.
        ChatMessage.objects.create(
            session=chat_session,
            role=ChatMessage.Role.ASSISTANT,
            content=ai_reply
        )

        chat_session.save(update_fields=["updated_at"])

        return JsonResponse({
            "success": True,
            "session_id": chat_session.id,
            "message": message,
            "reply": ai_reply,
        })

    except json.JSONDecodeError:
        return JsonResponse(
            {"error": "Invalid request data."},
            status=400
        )

    except Exception:
        return JsonResponse(
            {"error": "Something went wrong. Please try again."},
            status=500
        )


@login_required
def chat_history(request, session_id):

    try:
        chat_session = ChatSession.objects.get(
            id=session_id,
            user=request.user
        )

    except ChatSession.DoesNotExist:
        return JsonResponse(
            {"error": "Chat session not found."},
            status=404
        )

    messages = [
        {
            "role": item.role,
            "content": item.content,
            "created_at": item.created_at.isoformat()
        }
        for item in chat_session.messages.all()
    ]

    return JsonResponse({
        "session_id": chat_session.id,
        "title": chat_session.title,
        "messages": messages
    })


@login_required
def chat_sessions(request):

    sessions = ChatSession.objects.filter(
        user=request.user
    ).values(
        "id",
        "title",
        "created_at",
        "updated_at"
    )

    return JsonResponse({
        "sessions": list(sessions)
    })



