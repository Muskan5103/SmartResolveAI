class AIEngineError(Exception):
    """Base exception for AI engine errors."""


class AIConfigurationError(AIEngineError):
    """Raised when AI configuration is missing."""


class AIServiceError(AIEngineError):
    """Raised when the AI provider fails."""
