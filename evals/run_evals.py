from __future__ import annotations

import argparse
import asyncio
import json
import os
import socket
import tempfile
import threading
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from agent.genie_agent import GenieAgent
from backend.app.config import DEFAULT_DATASET_DIR, PROJECT_ROOT, get_settings
from backend.app.db.database import Base, get_db
from backend.app.db.seed import seed_database
from backend.app.main import create_app
from evals.evaluator import IntentCheckResult, evaluate_intent_result
from evals.scripted_backend import ScriptedEvalLLMBackend
from mcp_server.client import BackendAPIClient
from mcp_server.server import create_mcp_asgi_app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_port(port: int, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"Server on port {port} did not start within {timeout}s")


class _LiveServer:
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


def load_dataset(dataset_dir: Path = DEFAULT_DATASET_DIR) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    intents = json.loads((dataset_dir / "intents.json").read_text(encoding="utf-8"))
    dishes_list = json.loads((dataset_dir / "dishes.json").read_text(encoding="utf-8"))
    dish_catalog = {str(d["id"]): d for d in dishes_list}
    return intents, dish_catalog


def compute_summary(
    results: list[IntentCheckResult],
    *,
    evaluation_mode: str,
    model_name: str,
    total_available_intents: int,
) -> dict[str, Any]:
    executed = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = executed - passed
    total_violations = sum(len(r.constraint_violations) for r in results)
    intents_with_violations = sum(1 for r in results if r.constraint_violations)
    total_tool_calls = sum(r.tool_call_count for r in results)
    total_latency_ms = sum(r.latency_ms for r in results)

    measured_in = [r.input_tokens for r in results if r.input_tokens is not None]
    measured_out = [r.output_tokens for r in results if r.output_tokens is not None]
    measured_tokens = [r.total_tokens for r in results if r.total_tokens is not None]
    measured_costs = [r.estimated_cost_usd for r in results if r.estimated_cost_usd is not None]
    total_retries = sum(r.retry_count for r in results)
    total_retries_429 = sum(r.retries_429 for r in results)
    total_retries_503 = sum(r.retries_503 for r in results)
    rate_limited_failures = sum(1 for r in results if (not r.passed and r.rate_limited))
    service_unavailable_failures = sum(1 for r in results if (not r.passed and r.service_unavailable))

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "evaluation_mode": evaluation_mode,
        "model": model_name,
        "live_gemini": evaluation_mode == "live_gemini",
        "total_available_intents": total_available_intents,
        "intents_executed": executed,
        "intents_passed": passed,
        "intents_failed": failed,
        "task_success_rate_pct": round((passed / executed) * 100.0, 2) if executed else 0.0,
        "total_constraint_violations": total_violations,
        "intents_with_violations": intents_with_violations,
        "constraint_violation_rate_pct": round((intents_with_violations / executed) * 100.0, 2) if executed else 0.0,
        "avg_tool_calls_per_intent": round(total_tool_calls / executed, 2) if executed else 0.0,
        "avg_latency_ms": round(total_latency_ms / executed, 2) if executed else 0.0,
        "total_retries": total_retries,
        "total_retries_429": total_retries_429,
        "total_retries_503": total_retries_503,
        "rate_limited_failures": rate_limited_failures,
        "service_unavailable_failures": service_unavailable_failures,
        "total_input_tokens": sum(measured_in) if measured_in else None,
        "total_output_tokens": sum(measured_out) if measured_out else None,
        "total_tokens_used": sum(measured_tokens) if measured_tokens else None,
        "estimated_total_cost_usd": round(sum(measured_costs), 6) if measured_costs else None,
        "token_cost_note": (
            "Measured from Gemini usage_metadata."
            if measured_tokens
            else "Unavailable (not applicable in scripted evaluation mode or not reported by provider)."
        ),
    }


def render_markdown_report(summary: dict[str, Any], results: list[IntentCheckResult]) -> str:
    mode_label = (
        "LIVE GEMINI (`live_gemini`)"
        if summary["live_gemini"]
        else "SCRIPTED DETERMINISTIC (`scripted` — NOT live Gemini)"
    )
    lines = [
        "# Twiggy Genie — End-to-End Evaluation Report",
        "",
        f"> **Evaluation Mode:** {mode_label}",
        f"> **Model:** `{summary['model']}`",
        f"> **Generated (UTC):** `{summary['timestamp_utc']}`",
        "",
        "## Summary Metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Intents Executed | {summary['intents_executed']} / {summary['total_available_intents']} |",
        f"| Passed | {summary['intents_passed']} |",
        f"| Failed | {summary['intents_failed']} |",
        f"| Task Success Rate | **{summary['task_success_rate_pct']}%** |",
        f"| Constraint Violations (total) | {summary['total_constraint_violations']} |",
        f"| Constraint Violation Rate | **{summary['constraint_violation_rate_pct']}%** |",
        f"| Avg Tool Calls / Intent | {summary['avg_tool_calls_per_intent']} |",
        f"| Avg Latency (ms) | {summary['avg_latency_ms']} |",
        f"| Total Retries (429 / 503) | {summary.get('total_retries', 0)} ({summary.get('total_retries_429', 0)} / {summary.get('total_retries_503', 0)}) |",
        f"| 429 Rate-Limited Failures | {summary.get('rate_limited_failures', 0)} |",
        f"| 503 Unavailable Failures | {summary.get('service_unavailable_failures', 0)} |",
        f"| Input Tokens | {summary['total_input_tokens'] if summary['total_input_tokens'] is not None else 'Unavailable'} |",
        f"| Output Tokens | {summary['total_output_tokens'] if summary['total_output_tokens'] is not None else 'Unavailable'} |",
        f"| Total Tokens Used | {summary['total_tokens_used'] if summary['total_tokens_used'] is not None else 'Unavailable'} |",
        f"| Estimated Cost (USD) | {summary['estimated_total_cost_usd'] if summary['estimated_total_cost_usd'] is not None else 'Unavailable'} |",
        "",
        f"*{summary['token_cost_note']}*",
        "",
        "## Individual Intent Results",
        "",
        "| ID | Status | City | Diet | Allergens | Tools | Latency (ms) | Request | Notes / Failures |",
        "|---:|:---:|---|---|---|---:|---:|---|---|",
    ]
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        city = r.profile.get("city", "")
        diet = r.profile.get("diet", "")
        allergens = ", ".join(r.profile.get("allergens") or []) or "none"
        notes = "; ".join(r.failure_reasons) if r.failure_reasons else "OK"
        req = r.text.replace("|", "\\|")
        notes_clean = notes.replace("|", "\\|")
        lines.append(
            f"| {r.intent_id} | **{status}** | {city} | {diet} | {allergens} | {r.tool_call_count} | {r.latency_ms} | {req} | {notes_clean} |"
        )
    lines.append("")
    return "\n".join(lines)


async def run_evaluation(
    *,
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    output_dir: Path | None = None,
    limit: int | None = None,
    force_scripted: bool = False,
    delay_seconds: float | None = None,
    max_retries: int = 4,
    backend_url: str | None = None,
    mcp_url: str | None = None,
) -> tuple[dict[str, Any], list[IntentCheckResult], Path, Path]:
    intents, dish_catalog = load_dataset(dataset_dir)
    selected_intents = intents[:limit] if limit is not None else intents

    settings = get_settings()
    api_key = (os.getenv("GEMINI_API_KEY") or settings.gemini_api_key or "").strip()
    use_live_gemini = bool(api_key) and not force_scripted
    evaluation_mode = "live_gemini" if use_live_gemini else "scripted"
    model_name = (os.getenv("GEMINI_MODEL") or settings.gemini_model).strip() if use_live_gemini else ScriptedEvalLLMBackend.model_name
    effective_delay = (
        max(0.0, float(delay_seconds))
        if delay_seconds is not None
        else (6.0 if use_live_gemini else 0.0)
    )

    temp_dir: tempfile.TemporaryDirectory[str] | None = None
    backend_srv: _LiveServer | None = None
    mcp_srv: _LiveServer | None = None
    engine = None

    try:
        if backend_url is None or mcp_url is None:
            temp_dir = tempfile.TemporaryDirectory(prefix="twiggy_eval_")
            db_file = Path(temp_dir.name) / "eval.db"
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
                seed_database(seed_session, dataset_dir)

            backend_app = create_app()

            def override_get_db():
                db = TestingSession()
                try:
                    yield db
                finally:
                    db.close()

            backend_app.dependency_overrides[get_db] = override_get_db

            b_port = _find_free_port()
            backend_srv = _LiveServer(backend_app, b_port)
            backend_srv.start()
            backend_url = f"http://127.0.0.1:{b_port}"

            m_port = _find_free_port()
            mcp_app = create_mcp_asgi_app(api_client=BackendAPIClient(base_url=backend_url))
            mcp_srv = _LiveServer(mcp_app, m_port)
            mcp_srv.start()
            mcp_url = f"http://127.0.0.1:{m_port}/mcp"

        results: list[IntentCheckResult] = []
        async with httpx.AsyncClient(timeout=20.0) as http_client:
            for idx, intent in enumerate(selected_intents):
                if idx > 0 and effective_delay > 0:
                    await asyncio.sleep(effective_delay)
                profile = intent.get("profile") or {}
                tok_resp = await http_client.post(
                    f"{backend_url.rstrip('/')}/api/eval/token",
                    json={
                        "diet": profile.get("diet", "veg"),
                        "allergens": profile.get("allergens") or [],
                        "city": profile.get("city", "Bengaluru"),
                        "budget": profile.get("budget"),
                    },
                )
                tok_resp.raise_for_status()
                token = tok_resp.json()["token"]

                me_resp = await http_client.get(
                    f"{backend_url.rstrip('/')}/api/auth/me",
                    headers={"Authorization": f"Bearer {token}"},
                )
                me_resp.raise_for_status()
                user_profile = me_resp.json()

                if use_live_gemini:
                    agent = GenieAgent(
                        mcp_url=mcp_url,
                        gemini_api_key=api_key,
                        gemini_model=model_name,
                        max_retries=max_retries,
                    )
                else:
                    agent = GenieAgent(
                        mcp_url=mcp_url,
                        llm_backend=ScriptedEvalLLMBackend(intent),
                        max_retries=0,
                    )

                t0 = time.perf_counter()
                turn_result = await agent.run_turn(
                    bearer_token=token,
                    user_profile=user_profile,
                    user_message=str(intent["text"]),
                )
                latency_ms = (time.perf_counter() - t0) * 1000.0

                check = evaluate_intent_result(
                    intent,
                    turn_result,
                    latency_ms=latency_ms,
                    dish_catalog=dish_catalog,
                )
                results.append(check)

        summary = compute_summary(
            results,
            evaluation_mode=evaluation_mode,
            model_name=model_name,
            total_available_intents=len(intents),
        )

        out_dir = output_dir or (PROJECT_ROOT / "evals" / "results")
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "latest_results.json"
        md_path = out_dir / "latest_report.md"

        payload = {
            "summary": summary,
            "results": [asdict(r) for r in results],
        }
        json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        md_path.write_text(render_markdown_report(summary, results), encoding="utf-8")
        return summary, results, json_path, md_path
    finally:
        if mcp_srv is not None:
            mcp_srv.stop()
        if backend_srv is not None:
            backend_srv.stop()
        if engine is not None:
            engine.dispose()
        if temp_dir is not None:
            temp_dir.cleanup()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie end-to-end intent evaluation.")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of intents to execute (default: all 40).")
    parser.add_argument("--scripted", action="store_true", help="Force scripted deterministic backend even if GEMINI_API_KEY is set.")
    parser.add_argument("--delay-seconds", type=float, default=None, help="Delay between intents in seconds (default: 6.0 for live Gemini, 0.0 for scripted).")
    parser.add_argument("--max-retries", type=int, default=4, help="Maximum retries on Gemini HTTP 429 rate-limit errors (default: 4).")
    parser.add_argument("--backend-url", type=str, default=None, help="Optional live FastAPI backend URL.")
    parser.add_argument("--mcp-url", type=str, default=None, help="Optional live MCP Streamable HTTP URL (/mcp).")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory to write JSON and Markdown reports.")
    args = parser.parse_args()

    summary, _results, json_path, md_path = asyncio.run(
        run_evaluation(
            output_dir=args.output_dir,
            limit=args.limit,
            force_scripted=args.scripted,
            delay_seconds=args.delay_seconds,
            max_retries=args.max_retries,
            backend_url=args.backend_url,
            mcp_url=args.mcp_url,
        )
    )
    print(json.dumps(summary, indent=2))
    print(f"\nWrote JSON results to: {json_path}")
    print(f"Wrote Markdown report to: {md_path}")


if __name__ == "__main__":
    main()
