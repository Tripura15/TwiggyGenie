# Twiggy Genie AI Agent

Dedicated Gemini tool-calling agent connected to the official MCP server via **Streamable HTTP**.

## Architecture

- `prompts.py` — System instruction builder injecting the authoritative user profile (city, diet, allergens, budget, address), clarification rules, confirmation rules, ₹2,000 high-value guard, and untrusted-data prompt-injection defenses.
- `session_store.py` — Thread-safe, per-user isolated conversation session store.
- `mcp_bridge.py` — Real MCP Streamable HTTP client (`mcp.client.streamable_http.streamable_http_client`) forwarding the authenticated user's Bearer token on every tool call.
- `genie_agent.py` — Official `google-genai` SDK orchestrator (`gemini-3.5-flash-lite` by default) with defense-in-depth `place_order` confirmation guards and optional SSE streaming.

## Environment Variables

- `GEMINI_API_KEY` — Gemini API key (required for live LLM calls)
- `GEMINI_MODEL` — defaults to `gemini-3.5-flash-lite`
- `MCP_SERVER_URL` — defaults to `http://localhost:8001/mcp`
