from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ALLOWED_MCP_TOOLS: frozenset[str] = frozenset(
    {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
)


def _clean_json_schema_for_gemini(schema: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize MCP tool JSON Schema for Gemini FunctionDeclaration parameters."""
    if not schema or not isinstance(schema, dict):
        return {"type": "object", "properties": {}}

    def _clean(node: Any) -> Any:
        if isinstance(node, list):
            return [_clean(item) for item in node]
        if not isinstance(node, dict):
            return node

        # Collapse simple Pydantic Optional anyOf: [{"type": T}, {"type": "null"}] -> {"type": T}
        if "anyOf" in node and isinstance(node["anyOf"], list):
            non_null = [
                opt for opt in node["anyOf"] if not (isinstance(opt, dict) and opt.get("type") == "null")
            ]
            if len(non_null) == 1 and isinstance(non_null[0], dict):
                merged = {k: v for k, v in node.items() if k != "anyOf"}
                merged.update(non_null[0])
                return _clean(merged)

        cleaned: dict[str, Any] = {}
        for key, value in node.items():
            if key in {"title", "default", "$defs", "additionalProperties"}:
                continue
            cleaned[key] = _clean(value)
        return cleaned

    result = _clean(schema)
    if "type" not in result:
        result["type"] = "object"
    if result.get("type") == "object" and "properties" not in result:
        result["properties"] = {}
    return result


def _parse_call_tool_result(result: Any) -> tuple[dict[str, Any], bool]:
    is_error = bool(getattr(result, "is_error", False) or getattr(result, "isError", False))
    structured = getattr(result, "structured_content", None) or getattr(
        result, "structuredContent", None
    )
    if isinstance(structured, dict) and not is_error:
        return structured, False

    texts: list[str] = []
    for block in getattr(result, "content", None) or []:
        text = getattr(block, "text", None)
        if text is not None:
            texts.append(text)
    raw = "\n".join(texts).strip()

    if is_error:
        return {"error": raw or "Tool execution failed."}, True

    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed, False
            return {"result": parsed}, False
        except json.JSONDecodeError:
            return {"result": raw}, False
    return {"result": None}, False


class MCPToolBridge:
    """Real Streamable HTTP MCP client forwarding the authenticated user's Bearer token."""

    def __init__(self, mcp_url: str, timeout: float = 30.0):
        self.mcp_url = mcp_url
        self.timeout = timeout

    @asynccontextmanager
    async def session(self, bearer_token: str) -> AsyncIterator[ClientSession]:
        headers = {"Authorization": f"Bearer {bearer_token}"}
        async with httpx2.AsyncClient(headers=headers, timeout=self.timeout) as http_client:
            async with streamable_http_client(self.mcp_url, http_client=http_client) as (read, write):
                async with ClientSession(read, write) as mcp_session:
                    await mcp_session.initialize()
                    yield mcp_session

    async def list_tool_declarations(self, mcp_session: ClientSession) -> list[dict[str, Any]]:
        listed = await mcp_session.list_tools()
        declarations: list[dict[str, Any]] = []
        for tool in listed.tools:
            if tool.name not in ALLOWED_MCP_TOOLS:
                continue
            raw_schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)
            declarations.append(
                {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": _clean_json_schema_for_gemini(raw_schema),
                }
            )
        return declarations

    async def call_tool(
        self,
        mcp_session: ClientSession,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> tuple[dict[str, Any], bool]:
        if tool_name not in ALLOWED_MCP_TOOLS:
            return {"error": f"Tool '{tool_name}' is not allowed."}, True
        result = await mcp_session.call_tool(tool_name, arguments or {})
        return _parse_call_tool_result(result)
