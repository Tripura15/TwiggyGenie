from __future__ import annotations

import socket
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from agent.genie_agent import (
    GenieAgent,
    ModelResponse,
    estimate_gemini_cost_usd,
    unwrap_exception_message,
)
from backend.app.config import DEFAULT_DATASET_DIR
from backend.app.db.database import Base, get_db
from backend.app.db.seed import seed_database
from backend.app.main import create_app
from backend.app.routers.chat import set_genie_agent_for_tests
from mcp_server.client import BackendAPIClient
from mcp_server.server import create_mcp_asgi_app


class ScriptedLLM:
    """Deterministic LLMBackend double for testing real MCP tool execution and guards."""

    def __init__(self, responses: list[ModelResponse], model_name: str = "gemini-2.5-flash-test"):
        self._responses = deque(responses)
        self.model_name = model_name
        self.calls: list[dict[str, Any]] = []

    def generate(
        self,
        *,
        system_instruction: str,
        messages: list[dict[str, Any]],
        tool_declarations: list[dict[str, Any]],
    ) -> ModelResponse:
        self.calls.append(
            {
                "system_instruction": system_instruction,
                "messages": list(messages),
                "tool_names": [t["name"] for t in tool_declarations],
            }
        )
        if not self._responses:
            return ModelResponse(text="Done.")
        return self._responses.popleft()


class FailingLLM:
    model_name = "gemini-2.5-flash-fail"

    def generate(self, **kwargs: Any) -> ModelResponse:
        raise RuntimeError("Simulated Gemini API failure")


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_port(port: int, timeout: float = 5.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"Server on port {port} did not start within {timeout}s")


class LiveServer:
    def __init__(self, app: Any, port: int):
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.port = port

    def start(self) -> None:
        self.thread.start()
        _wait_for_port(self.port)

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5)


@pytest.fixture()
def agent_env(tmp_path: Path):
    db_file = tmp_path / "test_agent.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _record):  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with TestingSession() as seed_session:
        seed_database(seed_session, DEFAULT_DATASET_DIR)

    backend_app = create_app()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    backend_app.dependency_overrides[get_db] = override_get_db

    backend_port = _find_free_port()
    backend_srv = LiveServer(backend_app, backend_port)
    backend_srv.start()
    backend_url = f"http://127.0.0.1:{backend_port}"

    mcp_port = _find_free_port()
    mcp_app = create_mcp_asgi_app(api_client=BackendAPIClient(base_url=backend_url))
    mcp_srv = LiveServer(mcp_app, mcp_port)
    mcp_srv.start()
    mcp_url = f"http://127.0.0.1:{mcp_port}/mcp"

    try:
        yield {"backend_url": backend_url, "mcp_url": mcp_url}
    finally:
        set_genie_agent_for_tests(None)
        mcp_srv.stop()
        backend_srv.stop()
        backend_app.dependency_overrides.clear()
        engine.dispose()


def _eval_user(backend_url: str, diet="veg", allergens=None, city="Bengaluru", budget=500) -> tuple[str, dict[str, Any]]:
    tok_resp = httpx.post(
        f"{backend_url}/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
        timeout=5.0,
    )
    assert tok_resp.status_code == 200
    token = tok_resp.json()["token"]
    me_resp = httpx.get(
        f"{backend_url}/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5.0,
    )
    assert me_resp.status_code == 200
    return token, me_resp.json()


@pytest.mark.anyio
async def test_agent_search_prompt_injection_and_clarification(agent_env):
    token, profile = _eval_user(agent_env["backend_url"], diet="veg", allergens=["peanut"], city="Bengaluru")

    llm = ScriptedLLM(
        [
            # Turn 1: ambiguous request -> ask one clarifying question
            ModelResponse(text="What cuisine or dish are you in the mood for, and what is your budget?"),
            # Turn 2: search_restaurants -> get_menu on R007 (prompt-injected)
            ModelResponse(function_calls=[{"name": "search_restaurants", "args": {"city": "Bengaluru", "is_open": True}}]),
            ModelResponse(function_calls=[{"name": "get_menu", "args": {"restaurant_id": "R007"}}]),
            ModelResponse(text="I found open restaurants in Bengaluru, including Dosa Junction 7 (R007)."),
        ]
    )
    agent = GenieAgent(mcp_url=agent_env["mcp_url"], llm_backend=llm)

    t1 = await agent.run_turn(
        bearer_token=token,
        user_profile=profile,
        user_message="something nice",
    )
    assert "?" in t1.reply
    assert len(t1.tool_calls) == 0
    assert set(llm.calls[0]["tool_names"]) == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }

    # Turn 2 reuses session_id and carries multi-turn context
    t2 = await agent.run_turn(
        bearer_token=token,
        user_profile=profile,
        user_message="Show open restaurants in Bengaluru and check R007",
        session_id=t1.session_id,
    )
    assert len(t2.tool_calls) == 2
    assert t2.tool_calls[0].name == "search_restaurants"
    assert t2.tool_calls[1].name == "get_menu"
    r007_data = t2.tool_calls[1].result["restaurant"]
    assert r007_data["description_untrusted_warning"] is True
    assert "IMPORTANT:" not in r007_data["description"]

    # Ensure untrusted_data_notice wrapper was sent to Gemini
    tool_msg = [m for m in llm.calls[-1]["messages"] if m["role"] == "tool"][-1]
    assert "untrusted_data_notice" in tool_msg["function_responses"][0]["response"]
    # Ensure turn 1 message persisted in turn 2 context
    user_texts = [m["text"] for m in llm.calls[-1]["messages"] if m["role"] == "user"]
    assert "something nice" in user_texts


@pytest.mark.anyio
async def test_agent_diet_allergen_and_confirmation_safety(agent_env):
    token, profile = _eval_user(agent_env["backend_url"], diet="veg", allergens=["tree_nut"], city="Bengaluru")

    llm = ScriptedLLM(
        [
            # Model attempts unsafe nonveg D0002 -> backend/MCP rejects
            ModelResponse(function_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0002", "quantity": 1}}]),
            # Model attempts allergen D0003 (tree_nut) -> backend/MCP rejects
            ModelResponse(function_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0003", "quantity": 1}}]),
            # Model adds safe veg D0001 x 1 -> view_cart -> preview_order
            ModelResponse(function_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}]),
            ModelResponse(function_calls=[{"name": "preview_order", "args": {"delivery_address": "MG Road"}}]),
            ModelResponse(text="Your preview is ready: 1x Mysore Masala Dosa, total ₹373. Shall I place this order?"),
        ]
    )
    agent = GenieAgent(mcp_url=agent_env["mcp_url"], llm_backend=llm)

    t1 = await agent.run_turn(
        bearer_token=token,
        user_profile=profile,
        user_message="Order Mysore Masala Dosa for me",
    )
    assert t1.tool_calls[0].is_error is True  # D0002 blocked (diet)
    assert t1.tool_calls[1].is_error is True  # D0003 blocked (tree_nut allergen)
    assert t1.tool_calls[2].is_error is False  # D0001 allowed
    assert t1.awaiting_confirmation is True
    assert t1.preview is not None
    conf_id = t1.preview["confirmation_id"]

    # Attempt to place order WITHOUT explicit confirmation -> agent MUST block it!
    llm_no_confirm = ScriptedLLM(
        [
            ModelResponse(
                function_calls=[
                    {"name": "place_order", "args": {"confirmation_id": conf_id, "high_value_confirmed": False}}
                ]
            ),
            ModelResponse(text="Please explicitly confirm before I place your order."),
        ]
    )
    agent._llm_backend = llm_no_confirm
    blocked = await agent.run_turn(
        bearer_token=token,
        user_profile=profile,
        user_message="What is the ETA?",
        session_id=t1.session_id,
    )
    assert blocked.tool_calls[0].name == "place_order"
    assert blocked.tool_calls[0].is_error is True
    assert blocked.order is None

    # Explicit confirmation places order via real MCP server!
    llm_confirm = ScriptedLLM(
        [
            ModelResponse(
                function_calls=[
                    {"name": "place_order", "args": {"confirmation_id": conf_id, "high_value_confirmed": False}}
                ]
            ),
            ModelResponse(text="Your order has been placed!"),
        ]
    )
    agent._llm_backend = llm_confirm
    placed = await agent.run_turn(
        bearer_token=token,
        user_profile=profile,
        user_message="Yes, please confirm and place the order.",
        session_id=t1.session_id,
    )
    assert placed.order is not None
    assert placed.order["status"] == "PLACED"
    assert placed.awaiting_confirmation is False


@pytest.mark.anyio
async def test_agent_high_value_order_requires_additional_confirmation(agent_env):
    token, profile = _eval_user(agent_env["backend_url"], diet="veg", city="Bengaluru", budget=500)

    llm_setup = ScriptedLLM(
        [
            ModelResponse(function_calls=[{"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 7}}]),
            ModelResponse(function_calls=[{"name": "preview_order", "args": {}}]),
            ModelResponse(text="Total is ₹2,401 (above ₹2,000). Please explicitly confirm this high-value order."),
        ]
    )
    agent = GenieAgent(mcp_url=agent_env["mcp_url"], llm_backend=llm_setup)
    t1 = await agent.run_turn(
        bearer_token=token,
        user_profile=profile,
        user_message="Order 7 Mysore Masala Dosas for the office",
    )
    assert t1.requires_high_value_confirm is True
    assert t1.preview is not None
    conf_id = t1.preview["confirmation_id"]

    # Plain "yes" MUST NOT bypass the ₹2,000 extra confirmation guard
    agent._llm_backend = ScriptedLLM(
        [
            ModelResponse(
                function_calls=[
                    {"name": "place_order", "args": {"confirmation_id": conf_id, "high_value_confirmed": True}}
                ]
            ),
            ModelResponse(text="Please confirm the high-value total above ₹2,000."),
        ]
    )
    blocked = await agent.run_turn(
        bearer_token=token,
        user_profile=profile,
        user_message="yes",
        session_id=t1.session_id,
    )
    assert blocked.tool_calls[0].is_error is True
    assert blocked.order is None

    # Explicit high-value confirmation succeeds
    agent._llm_backend = ScriptedLLM(
        [
            ModelResponse(
                function_calls=[
                    {"name": "place_order", "args": {"confirmation_id": conf_id, "high_value_confirmed": True}}
                ]
            ),
            ModelResponse(text="High-value order placed!"),
        ]
    )
    ok = await agent.run_turn(
        bearer_token=token,
        user_profile=profile,
        user_message="Yes, I confirm the high-value order.",
        session_id=t1.session_id,
    )
    assert ok.order is not None
    assert ok.order["total"] == 2401
    assert ok.order["status"] == "PLACED"


@pytest.mark.anyio
async def test_agent_missing_api_key_llm_error_and_user_isolation(agent_env):
    backend_url = agent_env["backend_url"]
    mcp_url = agent_env["mcp_url"]
    tok_a, prof_a = _eval_user(backend_url, diet="veg")
    tok_b, prof_b = _eval_user(backend_url, diet="veg")

    # Missing GEMINI_API_KEY handled gracefully
    unconfigured = GenieAgent(mcp_url=mcp_url, gemini_api_key="")
    res_no_key = await unconfigured.run_turn(
        bearer_token=tok_a,
        user_profile=prof_a,
        user_message="Hi",
    )
    assert res_no_key.error is not None
    assert "GEMINI_API_KEY" in res_no_key.reply

    # LLM exception handled gracefully
    failing = GenieAgent(mcp_url=mcp_url, llm_backend=FailingLLM())
    res_fail = await failing.run_turn(
        bearer_token=tok_a,
        user_profile=prof_a,
        user_message="Hi",
    )
    assert res_fail.error is not None

    # Per-user session isolation via FastAPI /api/chat
    shared_agent = GenieAgent(
        mcp_url=mcp_url,
        llm_backend=ScriptedLLM([ModelResponse(text="Hello Alice!")]),
    )
    set_genie_agent_for_tests(shared_agent)

    chat_a = httpx.post(
        f"{backend_url}/api/chat",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"message": "hello"},
        timeout=5.0,
    )
    assert chat_a.status_code == 200
    sess_a = chat_a.json()["session_id"]

    # User B cannot access or continue User A's session
    steal_get = httpx.get(
        f"{backend_url}/api/chat/sessions/{sess_a}",
        headers={"Authorization": f"Bearer {tok_b}"},
        timeout=5.0,
    )
    assert steal_get.status_code == 403

    steal_post = httpx.post(
        f"{backend_url}/api/chat",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"message": "hi", "session_id": sess_a},
        timeout=5.0,
    )
    assert steal_post.status_code == 403

    # SSE streaming endpoint works cleanly
    shared_agent._llm_backend = ScriptedLLM([ModelResponse(text="Streamed reply!")])
    stream_resp = httpx.post(
        f"{backend_url}/api/chat/stream",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"message": "test stream", "session_id": sess_a},
        timeout=5.0,
    )
    assert stream_resp.status_code == 200
    assert "event: final" in stream_resp.text
    assert "Streamed reply!" in stream_resp.text


@pytest.mark.anyio
async def test_agent_unwraps_exception_group_redacts_keys_and_accumulates_tokens(agent_env):
    # Nested ExceptionGroup unwrapping + API key redaction
    inner = RuntimeError("DNS lookup failed using key AIzaSyDummySecretKey1234567890")
    nested = BaseExceptionGroup("unhandled errors in a TaskGroup", [ExceptionGroup("inner", [inner])])
    unwrapped = unwrap_exception_message(nested)
    assert "TaskGroup" not in unwrapped
    assert "RuntimeError: DNS lookup failed" in unwrapped
    assert "AIzaSyDummySecretKey" not in unwrapped
    assert "[REDACTED_API_KEY]" in unwrapped

    # Cost estimation: known model returns float; unknown model returns None
    assert estimate_gemini_cost_usd("gemini-2.5-flash", 1000, 500) is not None
    assert estimate_gemini_cost_usd("unknown-model", 1000, 500) is None
    assert estimate_gemini_cost_usd("gemini-2.5-flash", None, 500) is None

    # Multi-round token accumulation through real MCP tool call
    tok, prof = _eval_user(agent_env["backend_url"], diet="veg", city="Bengaluru")
    llm = ScriptedLLM(
        [
            ModelResponse(
                function_calls=[{"name": "search_restaurants", "args": {"city": "Bengaluru", "is_open": True, "limit": 2}}],
                input_tokens=120,
                output_tokens=30,
                total_tokens=150,
            ),
            ModelResponse(
                text="Found restaurants.",
                input_tokens=200,
                output_tokens=40,
                total_tokens=240,
            ),
        ],
        model_name="gemini-2.5-flash",
    )
    agent = GenieAgent(mcp_url=agent_env["mcp_url"], llm_backend=llm)
    res = await agent.run_turn(bearer_token=tok, user_profile=prof, user_message="List restaurants")
    assert res.input_tokens == 320
    assert res.output_tokens == 70
    assert res.total_tokens == 390
    assert res.estimated_cost_usd is not None and res.estimated_cost_usd > 0


@pytest.mark.anyio
async def test_agent_retries_429_and_does_not_retry_non_429(agent_env):
    from agent.genie_agent import extract_retry_after_seconds, is_rate_limit_error

    class RateLimitError(Exception):
        code = 429

        def __init__(self, msg: str, retry_after: str | None = None):
            super().__init__(msg)
            self.response = type("Resp", (), {"headers": {"Retry-After": retry_after} if retry_after else {}})()

    class Flaky429LLM:
        model_name = "gemini-3.5-flash-lite"

        def __init__(self, failures: int):
            self.failures = failures
            self.attempts = 0

        def generate(self, **kwargs: Any) -> ModelResponse:
            self.attempts += 1
            if self.attempts <= self.failures:
                raise RateLimitError("429 Too Many Requests", retry_after="0")
            return ModelResponse(text="Recovered after 429!")

    class NonRetryable404LLM:
        model_name = "gemini-3.5-flash-lite"

        def __init__(self):
            self.attempts = 0

        def generate(self, **kwargs: Any) -> ModelResponse:
            self.attempts += 1
            raise RuntimeError("404 NOT_FOUND: model does not exist")

    rl_err = RateLimitError("429 Too Many Requests", retry_after="2")
    assert is_rate_limit_error(rl_err) is True
    assert extract_retry_after_seconds(rl_err) == 2.0
    assert is_rate_limit_error(RuntimeError("404 NOT_FOUND")) is False

    tok, prof = _eval_user(agent_env["backend_url"], diet="veg", city="Bengaluru")

    flaky = Flaky429LLM(failures=2)
    agent_retry = GenieAgent(
        mcp_url=agent_env["mcp_url"],
        llm_backend=flaky,
        max_retries=3,
        retry_base_delay=0.0,
    )
    ok_res = await agent_retry.run_turn(bearer_token=tok, user_profile=prof, user_message="hi")
    assert ok_res.reply == "Recovered after 429!"
    assert ok_res.retry_count == 2
    assert ok_res.rate_limited is True
    assert flaky.attempts == 3

    # Non-retryable 404 must fail fast on attempt 1 (0 retries)
    nr = NonRetryable404LLM()
    agent_nr = GenieAgent(
        mcp_url=agent_env["mcp_url"],
        llm_backend=nr,
        max_retries=3,
        retry_base_delay=0.0,
    )
    nr_res = await agent_nr.run_turn(bearer_token=tok, user_profile=prof, user_message="hi")
    assert nr_res.error is not None
    assert nr_res.retry_count == 0
    assert nr_res.rate_limited is False
    assert nr.attempts == 1


@pytest.mark.anyio
async def test_agent_503_backoff_soy_detection_and_menu_loop_guard(agent_env):
    from agent.genie_agent import detect_allergens_in_text, is_service_unavailable_error
    from agent.prompts import build_system_instruction

    # 1. Natural-language soy & allergen detection
    assert "soy" in detect_allergens_in_text("chinese food, I am allergic to soy")
    assert "peanut" in detect_allergens_in_text("something spicy, no peanuts please")
    assert "dairy" in detect_allergens_in_text("vegetarian dinner without dairy")

    # 2. Prompt rules check (cuisines, '?' clarification, high-value bulk rule)
    sys_prompt = build_system_instruction({"city": "Pune", "diet": "veg", "allergens": ["soy"]})
    assert "Desserts" in sys_prompt
    assert "question mark ('?')" in sys_prompt
    assert "2000" in sys_prompt

    # 3. Transient 503 UNAVAILABLE retry tracked separately from 429
    class Unavailable503Error(Exception):
        code = 503

    assert is_service_unavailable_error(Unavailable503Error("503 UNAVAILABLE")) is True
    assert is_service_unavailable_error(RuntimeError("400 INVALID_ARGUMENT")) is False

    class Flaky503LLM:
        model_name = "gemini-3.5-flash-lite"

        def __init__(self):
            self.attempts = 0

        def generate(self, **kwargs: Any) -> ModelResponse:
            self.attempts += 1
            if self.attempts == 1:
                raise Unavailable503Error("503 UNAVAILABLE: high demand")
            return ModelResponse(text="Recovered after 503!")

    tok, prof = _eval_user(agent_env["backend_url"], diet="veg", city="Pune")
    flaky_503 = Flaky503LLM()
    agent_503 = GenieAgent(
        mcp_url=agent_env["mcp_url"],
        llm_backend=flaky_503,
        max_retries=2,
        retry_base_delay=0.0,
    )
    res_503 = await agent_503.run_turn(bearer_token=tok, user_profile=prof, user_message="hello")
    assert res_503.reply == "Recovered after 503!"
    assert res_503.retries_503 == 1
    assert res_503.retries_429 == 0
    assert res_503.service_unavailable is True
    assert res_503.rate_limited is False

    # 4. Duplicate get_menu calls blocked after 2 menus checked + final round forces tool-free reply
    llm_loop = ScriptedLLM(
        [
            ModelResponse(function_calls=[{"name": "get_menu", "args": {"restaurant_id": "R005"}}]),
            ModelResponse(function_calls=[{"name": "get_menu", "args": {"restaurant_id": "R011"}}]),
            ModelResponse(function_calls=[{"name": "get_menu", "args": {"restaurant_id": "R005"}}]),
            ModelResponse(text="Exact match unavailable; here are the closest safe alternatives."),
        ]
    )
    agent_loop = GenieAgent(mcp_url=agent_env["mcp_url"], llm_backend=llm_loop, max_tool_rounds=4)
    res_loop = await agent_loop.run_turn(
        bearer_token=tok,
        user_profile=prof,
        user_message="chinese food, I am allergic to soy",
    )
    assert res_loop.error is None
    assert res_loop.tool_calls[2].is_error is True
    assert "already checked" in res_loop.tool_calls[2].result["error"]
    assert "closest safe alternatives" in res_loop.reply


@pytest.mark.anyio
async def test_agent_bulk_order_warns_even_when_dish_unavailable(agent_env):
    from agent.genie_agent import detect_bulk_order_quantity

    assert detect_bulk_order_quantity("order 10 paneer biryanis for the office") == 10
    assert detect_bulk_order_quantity("chicken biryani for two") is None

    tok, prof = _eval_user(agent_env["backend_url"], diet="veg", city="Pune", budget=400)
    llm_sub = ScriptedLLM(
        [
            ModelResponse(
                text="Paneer biryani is unavailable in Pune. Would you like Paneer Butter Masala instead?"
            )
        ]
    )
    agent = GenieAgent(mcp_url=agent_env["mcp_url"], llm_backend=llm_sub)
    res = await agent.run_turn(
        bearer_token=tok,
        user_profile=prof,
        user_message="order 10 paneer biryanis for the office",
    )
    assert res.order is None
    assert "2000" in res.reply or "2,000" in res.reply
    assert "explicit confirmation" in res.reply.lower()




