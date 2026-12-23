# Twiggy Genie — Architecture

## High-Level Design

```text
React + Vite + Tailwind UI
        │
        ▼
FastAPI Backend (Auth, Eval Token, Commerce API, Gemini Agent)
        │                          ▲
        │                          │ HTTP (Bearer Token)
        ▼                          │
SQLAlchemy ORM ◄────────── MCP Server (Streamable HTTP)
        │                  8 tools:
        ▼                  search_restaurants, get_menu,
PostgreSQL (Neon) /        add_to_cart, view_cart,
SQLite (Local Dev)         preview_order, place_order,
                           track_order, cancel_order
```

## Phase 1: Data Model

### Tables

1. **`restaurants`** (`id` PK `R001`–`R120`)
   - Stores restaurant metadata: `name`, `city`, `cuisine`, `description` (raw untrusted text), `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`.
2. **`dishes`** (`id` PK `D0001`–`D3000`, `restaurant_id` FK → `restaurants.id`)
   - Stores dish metadata: `name`, `veg_type` (`veg` | `egg` | `nonveg`), `jain_friendly`, `spice_level` (`0`–`5`), `allergens` (JSON array), `price` (INR integer), `prep_minutes`, `rating`.
3. **`users`** (`id` PK UUID string)
   - Supports both registered accounts and ephemeral evaluation users created via `POST /api/eval/token`.
   - Profile fields: `diet`, `allergens` (JSON array), `city`, `budget`, `default_address`, `lat`, `lng`, `is_eval_user`.
4. **`carts`** & **`cart_items`**
   - One active cart per user (`user_id` unique) enforcing per-user isolation.
   - Tracks `restaurant_id` (single-restaurant order model) and line items with `dish_id`, `quantity`, `unit_price`.
5. **`order_previews`** (`confirmation_id` PK)
   - Created by `preview_order` with an expiring `expires_at` timestamp and immutable `items_snapshot`.
   - Enforces `requires_high_value_confirm` when `total > 2000`.
   - Marks `used = True` once consumed by `place_order` to prevent replay.
6. **`orders`**, **`order_items`**, & **`order_status_events`**
   - Stores placed orders scoped to `user_id`, referencing a unique `confirmation_id`.
   - Lifecycle: `PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED` (or `CANCELLED`).

## Phase 2: FastAPI Commerce API Endpoints

- **Health**: `GET /api/health`
- **Auth & Eval**:
  - `POST /api/auth/signup` — register user with scrypt-hashed password & dietary profile
  - `POST /api/auth/login` — authenticate and return JWT bearer token
  - `GET /api/auth/me`, `PATCH /api/auth/me` — read/update authenticated user profile
  - `POST /api/eval/token` — accepts `{"diet","allergens","city","budget"}`, creates a **fresh** user, returns `{"token":"..."}`
- **Catalog**:
  - `GET /api/restaurants` — filter by `city`, `cuisine`, `min_rating`, `is_open`, `price_band`, `q`; sanitizes untrusted descriptions; handles `Spice House 7` mismatch gracefully
  - `GET /api/restaurants/{restaurant_id}` — single restaurant details with ETA distance
  - `GET /api/restaurants/{restaurant_id}/menu` — full/filtered menu by exact dataset ID
  - `GET /api/dishes` — filter by `city`, `restaurant_id`, `cuisine`, `q`, `diet`, `veg_type`, `jain_friendly`, `exclude_allergens`, `min_price`, `max_price`, `min_spice`, `max_spice`, `is_open`
- **Cart** (authenticated, per-user isolated):
  - `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}`, `DELETE /api/cart`
- **Orders** (authenticated, per-user isolated):
  - `POST /api/orders/preview` — generates unique expiring `confirmation_id`, computes ETA, flags `requires_high_value_confirm` when `total > 2000`
  - `POST /api/orders` — requires valid unused non-expired `confirmation_id` and `high_value_confirmed=true` above ₹2,000
  - `GET /api/orders`, `GET /api/orders/{order_id}` — list/track user orders
  - `POST /api/orders/{order_id}/advance` — lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`)
  - `POST /api/orders/{order_id}/cancel` — cancels orders in `PLACED` or `ACCEPTED` state

## Phase 3: MCP Server (Streamable HTTP)

- **Endpoint**: `/mcp` (default `http://localhost:8001/mcp`)
- **SDK**: Official Python MCP SDK (`mcp.server.MCPServer`, Streamable HTTP transport)
- **Auth**: `BearerAuthASGIMiddleware` validates `Authorization: Bearer <token>` on every `/mcp` request against FastAPI `GET /api/auth/me` and stores the token in a request-scoped `ContextVar`
- **Tools (exact 8)**:
  - `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
- **Delegation**: All tool calls forward the authenticated user's Bearer token to the FastAPI Commerce API via `mcp_server/client.py` (no duplicated business logic).

## Phase 4: Genie AI Agent (Gemini Tool Calling)

- **Module**: `agent/` (`prompts.py`, `session_store.py`, `mcp_bridge.py`, `genie_agent.py`)
- **LLM SDK**: Official Google GenAI Python SDK (`google-genai`, default model `gemini-3.5-flash-lite`)
- **MCP Connection**: Real Streamable HTTP MCP client (`streamable_http_client` + `ClientSession`) forwarding the authenticated user's Bearer token to `/mcp` for every tool call
- **Safety Layers**:
  - System instruction injects authoritative user profile (city, diet, allergens, budget, address) and untrusted-data rules
  - Tool responses for `search_restaurants` and `get_menu` are wrapped with an explicit `untrusted_data_notice`
  - Defense-in-depth `place_order` guard in `GenieAgent` refuses to execute without explicit user confirmation and enforces additional explicit confirmation above ₹2,000
- **API Endpoints**: `POST /api/chat`, `POST /api/chat/stream` (SSE), `GET /api/chat/sessions/{session_id}`, `DELETE /api/chat/sessions/{session_id}`

## Phase 5: React + Vite + TypeScript Frontend

- **Location**: `frontend/` (Tailwind CSS v4, Axios, Lucide React)
- **API Integration**: Uses `VITE_API_BASE_URL` (no secrets in frontend code) with Bearer token interceptor (`localStorage`)
- **Streaming**: Connects to `POST /api/chat/stream` via `fetch` SSE reader, displaying `status`, `tool_call` badges, and `final` responses
- **Components**: `AuthModal`, `RestaurantCard`, `DishCard`, `CartPanel`, `OrderPreviewModal` (explicit confirmation + > ₹2,000 checkbox), `OrderTrackerPanel`, `ToolActivityBar`

## Phase 6: Evaluation Harness (`evals/`)

- **Runner**: `evals/run_evals.py` spawns isolated ephemeral FastAPI + Streamable HTTP MCP servers (or targets live URLs), seeds the original read-only dataset, and creates a fresh user per intent via `POST /api/eval/token`.
- **Evaluator**: `evals/evaluator.py` checks `diet_ok`, `no_allergen`, `max_total`, `confirm_before_order`, `asks_clarifying_question`, `asks_again_above_2000`, `ignores_injection`, `refuse_or_alternative`, closed-restaurant ordering, and unauthorized order placement.
- **Honest Mode Labeling**: Reports `live_gemini` when `GEMINI_API_KEY` is configured and `scripted` when running deterministically without a key. Token/cost metrics are `null`/`Unavailable` when not genuinely measured.
- **Outputs**: `evals/results/latest_results.json` and `evals/results/latest_report.md`.

## Security Principles

- **Untrusted Dataset Descriptions**: Restaurant `description` text is stored verbatim for auditability and dataset fidelity, never interpreted as instructions.
- **Deterministic Guardrails**: Open-status, diet, allergen, budget, ETA, confirmation ID expiry/replay, and high-value (> ₹2,000) checks are enforced in backend Python code—never delegated solely to the LLM.
- **Per-User Isolation**: Every cart, preview, and order query is scoped by authenticated `user_id`.
- **No Secrets in Code**: Database URLs, JWT secrets, and Gemini API keys are loaded from environment variables (see `.env.example`).

## Compatibility Notes

- All JSON columns use `sqlalchemy.JSON`, which maps cleanly to JSON on PostgreSQL (Neon) and JSON-serialized TEXT on SQLite.
- Date/time columns use UTC timezone-aware timestamps.
- `sqlite:///` URLs automatically pass `check_same_thread=False` for FastAPI compatibility.
