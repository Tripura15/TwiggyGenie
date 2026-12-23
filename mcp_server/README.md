# Twiggy Genie MCP Server

Official Python MCP SDK (`mcp`) server using **Streamable HTTP** transport at `/mcp`.

## Endpoint

- **MCP URL**: `http://localhost:8001/mcp`
- **Transport**: Streamable HTTP (`stateless_http=True`, `json_response=True`)
- **Authentication**: Required on every request via `Authorization: Bearer <token>` (validated against FastAPI `GET /api/auth/me`)

## Exact 8 Tools

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

## Run Locally

1. Start the FastAPI backend (Terminal 1):
   ```powershell
   backend\.venv\Scripts\uvicorn.exe backend.app.main:app --host 0.0.0.0 --port 8000
   ```
2. Start the MCP server (Terminal 2):
   ```powershell
   backend\.venv\Scripts\python.exe -m mcp_server.server
   ```
3. Obtain a Bearer token from `POST http://localhost:8000/api/eval/token` (or `/api/auth/login`):
   ```powershell
   Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/eval/token `
     -ContentType "application/json" `
     -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
   ```
4. Connect MCP Inspector or any Streamable HTTP MCP client to `http://localhost:8001/mcp` with header:
   `Authorization: Bearer <token>`
