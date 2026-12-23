from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ConversationMessage:
    role: str  # "user" | "assistant"
    text: str
    created_at: datetime = field(default_factory=_now)


@dataclass
class SessionState:
    session_id: str
    user_id: str
    messages: list[ConversationMessage] = field(default_factory=list)
    last_preview: dict[str, Any] | None = None
    last_cart: dict[str, Any] | None = None
    last_order_id: str | None = None
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    def add_message(self, role: str, text: str, max_messages: int = 40) -> None:
        self.messages.append(ConversationMessage(role=role, text=text))
        if len(self.messages) > max_messages:
            self.messages = self.messages[-max_messages:]
        self.updated_at = _now()


class SessionStore:
    """Thread-safe in-memory conversation store isolated strictly by user_id."""

    def __init__(self, max_messages_per_session: int = 40):
        self._lock = Lock()
        self._sessions: dict[str, SessionState] = {}
        self._max_messages = max_messages_per_session

    def get_or_create(self, user_id: str, session_id: str | None = None) -> SessionState:
        with self._lock:
            if session_id:
                existing = self._sessions.get(session_id)
                if existing is not None:
                    if existing.user_id != user_id:
                        raise PermissionError(
                            "Access denied: session belongs to a different user."
                        )
                    return existing
                created = SessionState(session_id=session_id, user_id=user_id)
                self._sessions[session_id] = created
                return created

            new_id = f"sess_{uuid4().hex}"
            created = SessionState(session_id=new_id, user_id=user_id)
            self._sessions[new_id] = created
            return created

    def get_for_user(self, user_id: str, session_id: str) -> SessionState | None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if session.user_id != user_id:
                raise PermissionError("Access denied: session belongs to a different user.")
            return session

    def record_turn(self, session: SessionState, role: str, text: str) -> None:
        with self._lock:
            session.add_message(role, text, max_messages=self._max_messages)

    def clear_session(self, user_id: str, session_id: str) -> bool:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return False
            if session.user_id != user_id:
                raise PermissionError("Access denied: session belongs to a different user.")
            del self._sessions[session_id]
            return True
