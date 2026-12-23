from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent.genie_agent import AgentTurnResult, GenieAgent
from backend.app.config import get_settings
from backend.app.db.models import User
from backend.app.deps import get_current_user

router = APIRouter(prefix="/api/chat", tags=["chat"])

_default_agent: GenieAgent | None = None


def get_genie_agent() -> GenieAgent:
    global _default_agent
    if _default_agent is None:
        settings = get_settings()
        _default_agent = GenieAgent(
            mcp_url=settings.mcp_server_url,
            gemini_api_key=settings.gemini_api_key,
            gemini_model=settings.gemini_model,
        )
    return _default_agent


def set_genie_agent_for_tests(agent: GenieAgent | None) -> None:
    global _default_agent
    _default_agent = agent


def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token.",
        )
    return auth_header[7:].strip()


def _user_profile_dict(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "name": user.name,
        "diet": user.diet,
        "allergens": list(user.allergens or []),
        "city": user.city,
        "budget": user.budget,
        "default_address": user.default_address,
        "lat": user.lat,
        "lng": user.lng,
    }


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=128)
    explicit_confirm: bool = False
    explicit_high_value_confirm: bool = False


class ToolCallOut(BaseModel):
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]
    is_error: bool


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    tool_calls: list[ToolCallOut] = Field(default_factory=list)
    awaiting_confirmation: bool = False
    requires_high_value_confirm: bool = False
    preview: dict[str, Any] | None = None
    order: dict[str, Any] | None = None
    model: str = ""
    error: str | None = None


def _to_chat_response(result: AgentTurnResult) -> ChatResponse:
    return ChatResponse(
        session_id=result.session_id,
        reply=result.reply,
        tool_calls=[
            ToolCallOut(
                name=tc.name,
                arguments=tc.arguments,
                result=tc.result,
                is_error=tc.is_error,
            )
            for tc in result.tool_calls
        ],
        awaiting_confirmation=result.awaiting_confirmation,
        requires_high_value_confirm=result.requires_high_value_confirm,
        preview=result.preview,
        order=result.order,
        model=result.model,
        error=result.error,
    )


@router.post("", response_model=ChatResponse)
async def chat_turn(
    payload: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    agent: GenieAgent = Depends(get_genie_agent),
) -> ChatResponse:
    bearer_token = _extract_bearer_token(request)
    try:
        result = await agent.run_turn(
            bearer_token=bearer_token,
            user_profile=_user_profile_dict(current_user),
            user_message=payload.message,
            session_id=payload.session_id,
            explicit_confirm=payload.explicit_confirm,
            explicit_high_value_confirm=payload.explicit_high_value_confirm,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return _to_chat_response(result)


@router.post("/stream")
async def chat_turn_stream(
    payload: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    agent: GenieAgent = Depends(get_genie_agent),
) -> StreamingResponse:
    bearer_token = _extract_bearer_token(request)

    async def event_generator():
        try:
            async for evt in agent.run_turn_stream(
                bearer_token=bearer_token,
                user_profile=_user_profile_dict(current_user),
                user_message=payload.message,
                session_id=payload.session_id,
                explicit_confirm=payload.explicit_confirm,
                explicit_high_value_confirm=payload.explicit_high_value_confirm,
            ):
                yield f"event: {evt['event']}\ndata: {json.dumps(evt['data'])}\n\n"
        except PermissionError as exc:
            yield f"event: error\ndata: {json.dumps({'detail': str(exc)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/sessions/{session_id}")
def get_chat_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    agent: GenieAgent = Depends(get_genie_agent),
) -> dict[str, Any]:
    try:
        session = agent.session_store.get_for_user(current_user.id, session_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    return {
        "session_id": session.session_id,
        "messages": [
            {"role": m.role, "text": m.text, "created_at": m.created_at.isoformat()}
            for m in session.messages
        ],
        "last_preview": session.last_preview,
        "last_order_id": session.last_order_id,
    }


@router.delete("/sessions/{session_id}")
def delete_chat_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    agent: GenieAgent = Depends(get_genie_agent),
) -> dict[str, bool]:
    try:
        deleted = agent.session_store.clear_session(current_user.id, session_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    return {"deleted": True}
