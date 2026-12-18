
document.addEventListener("DOMContentLoaded", function () {

    const launcher = document.getElementById("chat-launcher");
    const chatWindow = document.getElementById("chat-window");

    if (!launcher || !chatWindow) return;

    const closeButton = document.getElementById("chat-close");
    const chatForm = document.getElementById("chat-form");
    const chatInput = document.getElementById("chat-input");
    const chatMessages = document.getElementById("chat-messages");
    const chatStatus = document.getElementById("chat-status");
    const sendButton = document.getElementById("chat-send");

    const chatContainer = document.getElementById("smartresolve-chat");
    const userId = chatContainer.dataset.userId;

    const storageKey = `smartresolve_chat_${userId}`;

    let sessionId = sessionStorage.getItem(storageKey);
    let sending = false;

    // Display a message safely.
    function addMessage(content, role) {

        const messageElement = document.createElement("div");

        messageElement.className =
            "chat-message " +
            (role === "USER" ? "user-message" : "assistant-message");

        messageElement.textContent = content;

        chatMessages.appendChild(messageElement);

        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    // Open chat window.
    function openChat() {

        chatWindow.hidden = false;
        launcher.style.display = "none";

        chatInput.focus();
    }

    // Close chat window.
    function closeChat() {

        chatWindow.hidden = true;
        launcher.style.display = "block";
    }

    // Load previous conversation.
    async function loadHistory() {

        if (!sessionId) return;

        try {

            const response = await fetch(
                `/chatbot/history/${encodeURIComponent(sessionId)}/`,
                {
                    method: "GET",
                    credentials: "same-origin"
                }
            );

            if (!response.ok) {

                sessionStorage.removeItem(storageKey);
                sessionId = null;

                return;
            }

            const data = await response.json();

            chatMessages.innerHTML = "";

            data.messages.forEach(function (item) {

                addMessage(item.content, item.role);

            });

        } catch (error) {

            console.error("Unable to load chat history:", error);

        }
    }

    // Button events.
    launcher.addEventListener("click", openChat);

    closeButton.addEventListener("click", closeChat);

    // Send a new message.
    chatForm.addEventListener("submit", async function (event) {

        event.preventDefault();

        if (sending) return;

        const message = chatInput.value.trim();

        if (!message) return;

        const csrfInput = chatForm.querySelector(
            '[name="csrfmiddlewaretoken"]'
        );

        if (!csrfInput) {

            chatStatus.textContent =
                "Security token missing. Please refresh the page.";

            return;
        }

        // Display user message.
        addMessage(message, "USER");

        chatInput.value = "";

        chatStatus.textContent = "SmartResolve AI is typing...";

        sendButton.disabled = true;
        sending = true;

        try {

            const response = await fetch("/chatbot/send/", {

                method: "POST",

                credentials: "same-origin",

                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfInput.value
                },

                body: JSON.stringify({
                    message: message,
                    session_id: sessionId
                })

            });

            const data = await response.json();

            console.log("Chat API response:", data);

            if (!response.ok) {

                throw new Error(
                    data.error || "Unable to send message."
                );

            }

            sessionId = data.session_id;

            sessionStorage.setItem(storageKey, sessionId);

            // Display assistant response.
            if (data.reply) {

                addMessage(data.reply, "ASSISTANT");

            } else {

                addMessage(
                    "I couldn't generate a response. Please try again.",
                    "ASSISTANT"
                );

            }

        } catch (error) {

            console.error("Chat error:", error);

            addMessage(
                error.message ||
                "Sorry, I'm temporarily unavailable. Please try again.",
                "ASSISTANT"
            );

        } finally {

            chatStatus.textContent = "";

            sending = false;

            sendButton.disabled = false;

            chatInput.focus();

        }

    });

    // Restore previous messages.
    loadHistory();

});
