# Twiggy Genie Evaluation Harness

Runs end-to-end evaluations over `intents.json` (up to all 40 intents) using:
- Fresh isolated user per intent (`POST /api/eval/token`)
- Real FastAPI Commerce API
- Real Streamable HTTP MCP Server (`/mcp`)
- Real `GenieAgent` tool-calling & safety guards

## Modes

- **Live Gemini (`live_gemini`)**: Automatically used when `GEMINI_API_KEY` is set.
- **Scripted Deterministic (`scripted`)**: Automatically used when `GEMINI_API_KEY` is unset (or with `--scripted`). Clearly labeled in both JSON and Markdown reports and never reported as live Gemini results. Token/cost metrics are reported as `null` / `Unavailable` when not measured.

## Run Commands

Run all 40 intents:
```powershell
backend\.venv\Scripts\python.exe -m evals.run_evals
```

Run a subset (e.g. 25 intents) in explicit scripted mode:
```powershell
backend\.venv\Scripts\python.exe -m evals.run_evals --limit 25 --scripted
```

Outputs are written to:
- `evals/results/latest_results.json`
- `evals/results/latest_report.md`
