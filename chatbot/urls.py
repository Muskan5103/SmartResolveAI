
from django.urls import path

from . import views

app_name = "chatbot"

urlpatterns = [
    path(
        "send/",
        views.send_message,
        name="send_message"
    ),
    path(
        "history/<int:session_id>/",
        views.chat_history,
        name="chat_history"
    ),
    path(
        "sessions/",
        views.chat_sessions,
        name="chat_sessions"
    ),
]
