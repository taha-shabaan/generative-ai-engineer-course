# assistant/sessions.py
from django.http import HttpRequest

from assistant.models import ConversationThread


def get_or_create_guest_session_key(request: HttpRequest) -> str:
    """Ensures the visitor has a persisted Django session cookie and returns its key."""
    if not request.session.session_key:
        request.session.create()
    return str(request.session.session_key)


def get_or_create_active_thread(
    request: HttpRequest,
    thread_id: str | None = None,
) -> ConversationThread:
    """
    Returns an existing thread owned by this guest session, or creates a new one.
    Scoping by session_key prevents Visitor A from ever reading Visitor B's thread.
    """
    session_key = get_or_create_guest_session_key(request)

    if thread_id:
        existing = ConversationThread.objects.filter(
            id=thread_id,
            session_key=session_key,
        ).first()
        if existing is not None:
            return existing

    latest = ConversationThread.objects.filter(session_key=session_key).first()
    if latest is not None:
        return latest

    return ConversationThread.objects.create(session_key=session_key)
