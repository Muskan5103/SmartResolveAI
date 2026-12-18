
import os
import django

# Initialize Django before importing Django-dependent services.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from ai_engine.services import generate_ai_response


test_cases = {
    "USER": "How can I submit and track my complaint?",
    "AGENT": "How should I handle an assigned complaint?",
    "MANAGER": "How can I monitor my department's complaints?",
    "ADMIN": "What administrative tasks can I perform?"
}


for role, question in test_cases.items():

    print("\n" + "=" * 60)
    print(f"Testing role: {role}")
    print(f"Question: {question}")

    try:
        response = generate_ai_response(
            message=question,
            conversation_history=[],
            user_role=role
        )

        print("\nGemini Response:")
        print(response)

    except Exception as error:
        print(f"\nError: {error}")
