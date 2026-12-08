# assistant/exceptions.py
class AssistantDomainError(Exception):
    """Base exception for all predictable assistant failures."""

class MediaValidationError(AssistantDomainError):
    """Raised when an uploaded image or audio clip fails safety or size checks."""

class QuotaExceededError(AssistantDomainError):
    """Raised when a guest session or IP exceeds daily generation limits."""

class AIServiceError(AssistantDomainError):
    """Raised when the upstream Gemini API fails or returns an invalid payload."""
