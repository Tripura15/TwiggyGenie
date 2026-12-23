# Twiggy Genie — AI Food Ordering Agent using MCP

Twiggy Genie is an AI-powered food ordering system built around a FastAPI Commerce API, a PostgreSQL/SQLite database via SQLAlchemy, a Streamable HTTP MCP server, a Gemini tool-calling agent, and a React + Vite + TypeScript frontend.

## Status

- [x] **Dataset Analysis**: Verified 120 restaurants (`R001`–`R120`), 3,000 dishes (`D0001`–`D3000`), 40 intents, and 8 prompt-injected restaurant descriptions.
- [x] **Phase 1**: Project folder structure, SQLAlchemy database models, and idempotent dataset seeding.
- [x] **Phase 2**: FastAPI Commerce API (auth, eval token, deterministic guards, cart, preview/confirm, order lifecycle, ETA).
- [x] **Phase 3**: Official Python MCP SDK server (Streamable HTTP) at `/mcp` with the 8 required tools.
- [x] **Phase 4**: Gemini AI agent (`agent/`) with native tool calling, real MCP Streamable HTTP client, confirmation guards, and prompt-injection defenses.
- [x] **Phase 5**: React + Vite + TypeScript + Tailwind CSS frontend (`frontend/`) with chat SSE streaming, restaurant/menu cards, live cart, confirmation modal, and order tracking.
- [x] **Phase 6**: End-to-end evaluation harness (`evals/`) executing all 40 intents with fresh isolated users, real FastAPI + Streamable HTTP MCP servers, and JSON + Markdown reporting.

## Evaluation Harness (Phase 6)

Run all 40 intents end-to-end:
```powershell
backend\.venv\Scripts\python.exe -m evals.run_evals
```
Run a subset explicitly in scripted mode:
```powershell
backend\.venv\Scripts\python.exe -m evals.run_evals --limit 25 --scripted
```
Reports are generated at `evals/results/latest_results.json` and `evals/results/latest_report.md` (with `evaluation_mode` honestly labeled as `live_gemini` or `scripted`).

## Technology Stack

- **Frontend**: React + Vite + TypeScript + Tailwind CSS
- **Backend**: Python FastAPI + SQLAlchemy + Pydantic
- **Database**: PostgreSQL (Neon for production) / SQLite (local development)
- **MCP**: Official Python MCP SDK (Streamable HTTP)
- **AI Model**: Gemini with tool calling

## Project Structure

```text
TwiggyGenie/
├── 1797832421911-twiggy_genie_v1/   # Original dataset (untouched, read-only)
│   └── twiggy_genie_v1/
├── backend/
│   ├── app/
│   │   ├── config.py                # Pydantic settings
│   │   └── db/
│   │       ├── database.py          # SQLAlchemy engine & session factory
│   │       ├── models.py            # ORM models
│   │       └── seed.py              # Idempotent dataset seeder
│   ├── tests/
│   │   └── test_db_and_seed.py      # Phase 1 verification tests
│   └── requirements.txt
├── mcp_server/                      # Placeholder (Phase 3)
├── frontend/                        # Placeholder (Phase 5)
├── evals/                           # Placeholder (Phase 6)
├── .env.example
├── ARCHITECTURE.md
└── README.md
```

## Phase 1 Quick Start

1. Create a virtual environment and install dependencies (using `uv`):
   ```powershell
   uv venv backend\.venv
   uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.txt
   ```
2. Seed the local SQLite database (or set `DATABASE_URL` to a Neon PostgreSQL URL):
   ```powershell
   backend\.venv\Scripts\python.exe -m backend.app.db.seed
   ```
3. Run Phase 1 verification tests:
   ```powershell
   backend\.venv\Scripts\python.exe -m pytest backend\tests\test_db_and_seed.py -v
   ```

## Dataset Notes

- Original dataset files in `1797832421911-twiggy_genie_v1/twiggy_genie_v1/` are never modified.
- All restaurant IDs (`R001`–`R120`) and dish IDs (`D0001`–`D3000`) are preserved verbatim.
- `description` fields in 8 restaurants contain prompt-injection payloads and are treated strictly as untrusted data.
- Intent #6 references `"Spice House 7"`, which does not exist in the dataset (`R007` is `"Dosa Junction 7"`). The API/agent will handle this gracefully without altering the dataset.
