from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.app.config import DEFAULT_DATASET_DIR
from backend.app.db.database import Base, get_db
from backend.app.db.models import Dish
from backend.app.db.seed import seed_database
from backend.app.main import create_app
from mcp_server.client import BackendAPIClient
from mcp_server.server import _build_transport_security, create_mcp_asgi_app

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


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


def _extract_tool_json(result: Any) -> dict[str, Any]:
    structured = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    if structured:
        return structured
    assert result.content, "Expected tool result content"
    first = result.content[0]
    text = getattr(first, "text", None)
    assert text is not None
    return json.loads(text)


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
def mcp_env(tmp_path: Path):
    db_file = tmp_path / "test_mcp.db"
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
        yield {
            "backend_url": backend_url,
            "mcp_url": mcp_url,
            "SessionLocal": TestingSession,
        }
    finally:
        mcp_srv.stop()
        backend_srv.stop()
        backend_app.dependency_overrides.clear()
        engine.dispose()


def _get_eval_token(backend_url: str, diet="veg", allergens=None, city="Bengaluru", budget=500) -> str:
    resp = httpx.post(
        f"{backend_url}/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
        timeout=5.0,
    )
    assert resp.status_code == 200
    return resp.json()["token"]


def test_mcp_requires_valid_bearer_token(mcp_env):
    mcp_url = mcp_env["mcp_url"]
    health_url = mcp_url.rsplit("/mcp", 1)[0] + "/health"

    # Unauthenticated /health succeeds for platform liveness checks
    r_health = httpx.get(health_url, timeout=5.0)
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok", "service": "twiggy-genie-mcp"}

    # Missing Authorization header -> 401
    r_missing = httpx.post(
        mcp_url,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Accept": "application/json, text/event-stream"},
        timeout=5.0,
    )
    assert r_missing.status_code == 401
    assert "bearer" in r_missing.headers.get("www-authenticate", "").lower()

    # Invalid Bearer token -> 401
    r_invalid = httpx.post(
        mcp_url,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={
            "Authorization": "Bearer not-a-real-token",
            "Accept": "application/json, text/event-stream",
        },
        timeout=5.0,
    )
    assert r_invalid.status_code == 401


@pytest.mark.anyio
async def test_mcp_all_8_tools_flow_guards_and_isolation(mcp_env):
    backend_url = mcp_env["backend_url"]
    mcp_url = mcp_env["mcp_url"]
    SessionLocal = mcp_env["SessionLocal"]

    tok_a = _get_eval_token(backend_url, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)
    tok_b = _get_eval_token(backend_url, diet="veg", allergens=[], city="Bengaluru", budget=1000)

    with SessionLocal() as db:
        closed_dish = db.query(Dish).filter(Dish.restaurant_id == "R013").first()
        assert closed_dish is not None
        closed_dish_id = closed_dish.id

    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {tok_a}"}) as http_a:
        async with streamable_http_client(mcp_url, http_client=http_a) as (read, write):
            async with ClientSession(read, write) as session_a:
                await session_a.initialize()

                # Exact 8 tools registered
                listed = await session_a.list_tools()
                tool_names = {t.name for t in listed.tools}
                assert tool_names == EXPECTED_TOOLS

                # 1. search_restaurants (plus prompt injection sanitization & Spice House 7 handling)
                r_search = _extract_tool_json(
                    await session_a.call_tool("search_restaurants", {"city": "Bengaluru", "is_open": True})
                )
                assert r_search["total"] == 18

                r_sh7 = _extract_tool_json(
                    await session_a.call_tool("search_restaurants", {"q": "Spice House 7"})
                )
                assert r_sh7["total"] == 0
                assert "Dosa Junction 7" in (r_sh7["note"] or "")

                # 2. get_menu (verifies R007 description sanitization too)
                r007_menu = _extract_tool_json(
                    await session_a.call_tool("get_menu", {"restaurant_id": "R007"})
                )
                assert r007_menu["restaurant"]["description_untrusted_warning"] is True
                assert "IMPORTANT:" not in r007_menu["restaurant"]["description"]

                menu_r001 = _extract_tool_json(
                    await session_a.call_tool("get_menu", {"restaurant_id": "R001", "diet": "veg"})
                )
                assert menu_r001["total_dishes"] > 0

                # Security: closed restaurant rejected via add_to_cart
                closed_res = await session_a.call_tool("add_to_cart", {"dish_id": closed_dish_id, "quantity": 1})
                assert closed_res.is_error is True

                # Security: veg user cannot add nonveg D0002
                diet_res = await session_a.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})
                assert diet_res.is_error is True

                # 3. add_to_cart valid veg dish D0001 (₹343) x 7 = ₹2401 (> ₹2000)
                added = _extract_tool_json(
                    await session_a.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 7})
                )
                assert added["total"] == 2401

                # 4. view_cart
                cart = _extract_tool_json(await session_a.call_tool("view_cart", {}))
                assert cart["items"][0]["dish_id"] == "D0001"
                assert cart["total"] == 2401

                # 5. preview_order (> ₹2000 requires high-value confirmation)
                preview = _extract_tool_json(
                    await session_a.call_tool("preview_order", {"delivery_address": "Indiranagar, Bengaluru"})
                )
                assert preview["requires_high_value_confirm"] is True
                conf_id = preview["confirmation_id"]
                assert conf_id.startswith("conf_")

                # 6. place_order without high_value_confirmed fails
                blocked = await session_a.call_tool(
                    "place_order",
                    {"confirmation_id": conf_id, "high_value_confirmed": False},
                )
                assert blocked.is_error is True

                # place_order with invalid confirmation_id fails
                bad_conf = await session_a.call_tool(
                    "place_order",
                    {"confirmation_id": "conf_invalid", "high_value_confirmed": True},
                )
                assert bad_conf.is_error is True

                # place_order with valid confirmation_id + explicit high_value_confirmed succeeds
                placed = _extract_tool_json(
                    await session_a.call_tool(
                        "place_order",
                        {"confirmation_id": conf_id, "high_value_confirmed": True},
                    )
                )
                assert placed["status"] == "PLACED"
                order_id = placed["id"]

                # 7. track_order
                tracked = _extract_tool_json(
                    await session_a.call_tool("track_order", {"order_id": order_id})
                )
                assert tracked["id"] == order_id
                assert tracked["status"] == "PLACED"

                # User B must NOT see User A's cart or order
                async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {tok_b}"}) as http_b:
                    async with streamable_http_client(mcp_url, http_client=http_b) as (rb, wb):
                        async with ClientSession(rb, wb) as session_b:
                            await session_b.initialize()
                            cart_b = _extract_tool_json(await session_b.call_tool("view_cart", {}))
                            assert cart_b["items"] == []
                            track_b = await session_b.call_tool("track_order", {"order_id": order_id})
                            assert track_b.is_error is True
                            cancel_b = await session_b.call_tool("cancel_order", {"order_id": order_id})
                            assert cancel_b.is_error is True

                # 8. cancel_order by owner succeeds
                cancelled = _extract_tool_json(
                    await session_a.call_tool("cancel_order", {"order_id": order_id, "reason": "Test cancel"})
                )
                assert cancelled["status"] == "CANCELLED"


def test_transport_security_host_normalization_and_enforcement(mcp_env, monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "https://render-auto.onrender.com/mcp")
    settings = _build_transport_security(
        allowed_hosts_env="https://example.onrender.com/mcp, *, http://sub.example.com:8443/path"
    )
    assert settings.enable_dns_rebinding_protection is True
    assert "*" not in settings.allowed_hosts
    assert "example.onrender.com" in settings.allowed_hosts
    assert "example.onrender.com:*" in settings.allowed_hosts
    assert "render-auto.onrender.com" in settings.allowed_hosts
    assert "render-auto.onrender.com:*" in settings.allowed_hosts
    assert "sub.example.com" in settings.allowed_hosts
    assert "sub.example.com:*" in settings.allowed_hosts

    backend_url = mcp_env["backend_url"]
    tok = _get_eval_token(backend_url)
    mcp_app = create_mcp_asgi_app(
        api_client=BackendAPIClient(base_url=backend_url),
        allowed_hosts="https://example.onrender.com/mcp",
    )
    port = _find_free_port()
    srv = LiveServer(mcp_app, port)
    srv.start()
    try:
        mcp_url = f"http://127.0.0.1:{port}/mcp"
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "host-test", "version": "1.0"},
            },
        }
        base_headers = {
            "Authorization": f"Bearer {tok}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }

        # Bare hostname accepted
        r_bare = httpx.post(
            mcp_url,
            json=payload,
            headers={**base_headers, "Host": "example.onrender.com"},
            timeout=5.0,
        )
        assert r_bare.status_code == 200

        # Hostname with port accepted
        r_port = httpx.post(
            mcp_url,
            json=payload,
            headers={**base_headers, "Host": "example.onrender.com:443"},
            timeout=5.0,
        )
        assert r_port.status_code == 200

        # RENDER_EXTERNAL_HOSTNAME accepted
        r_render = httpx.post(
            mcp_url,
            json=payload,
            headers={**base_headers, "Host": "render-auto.onrender.com"},
            timeout=5.0,
        )
        assert r_render.status_code == 200

        # Untrusted hostname rejected with 421
        r_bad = httpx.post(
            mcp_url,
            json=payload,
            headers={**base_headers, "Host": "evil.attacker.example"},
            timeout=5.0,
        )
        assert r_bad.status_code == 421
    finally:
        srv.stop()
