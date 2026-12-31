"""TrapProof 2.0 FastAPI Orchestrator."""
from __future__ import annotations

import io
import json
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from .assistant import generate_explanation, get_ai_status
from .config import settings
from urllib.parse import urlparse
from .db import (
    add_finding,
    create_run_record,
    delete_custom_flow,
    delete_run_record,
    get_finding,
    get_latest_benchmark_report,
    get_run_detail,
    init_db,
    list_custom_flows,
    list_price_observations,
    list_runs,
    record_price_observation,
    save_custom_flow,
    utc_now_iso,
)
from .evidence import delete_run_files, resolve_artifact_file
from .gamechangers import (
    analyze_price_history,
    build_domain_leaderboard,
    canonical_url,
    compute_trust_grade,
    generate_complaint_draft,
    generate_github_issue,
    parse_price_minor,
)
from .jobs import job_manager
from .models import (
    ALL_RULES,
    CreateRunRequest,
    ExplainRequest,
    ExtensionCaptureRequest,
    FlowRecipe,
    PriceCheckRequest,
)
from .report import build_pdf_report
from .rules import evaluate_confirm_shaming
from .security import SecurityError, build_traplab_target, validate_lab_id, validate_safe_id, validate_target_url
from .traplab_api import router as traplab_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    yield


app = FastAPI(
    title="TrapProof 2.0 — Consumer Protection Engine",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
)

# Restrict CORS to local dashboard origins (plus configured extras/extension)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_local_origins),
    allow_origin_regex=r"^chrome-extension://[a-z]{32}$",
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.url.path.startswith(("/dashboard", "/traplab")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    if not request.url.path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; "
            "connect-src 'self'; "
            "frame-src 'self'; "
            "object-src 'none'; "
            "base-uri 'self';"
        )
    return response


@app.exception_handler(SecurityError)
async def security_error_handler(_: Request, exc: SecurityError):
    return JSONResponse(status_code=403, content={"error": "Security policy violation", "code": "FORBIDDEN_TARGET", "detail": str(exc)})


@app.exception_handler(HTTPException)
async def http_error_handler(_: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": "Request error", "code": f"HTTP_{exc.status_code}", "detail": exc.detail})


app.include_router(traplab_router)


def _load_builtin_flows() -> list[dict[str, Any]]:
    flows: list[dict[str, Any]] = []
    if settings.flows_dir.exists():
        for p in sorted(settings.flows_dir.glob("*.json")):
            try:
                flows.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception:
                continue
    return flows


def _find_flow(flow_id: str) -> Optional[dict[str, Any]]:
    for f in _load_builtin_flows():
        if f.get("flow_id") == flow_id:
            return f
    for f in list_custom_flows():
        if f.get("flow_id") == flow_id:
            return f
    return None


@app.get("/", include_in_schema=False)
def root_redirect():
    return RedirectResponse(url="/dashboard/")


@app.get("/api/health")
def health() -> dict[str, Any]:
    # ECC production-audit: confirm SQLite dependency is actually reachable
    from .db import get_conn

    db_ok = False
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
            db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "db_ok": db_ok,
        "version": "2.0.0",
        "active_runs": job_manager.active_count(),
        "max_concurrent_runs": settings.max_concurrent_runs,
        "allowlist_mode": "local_traplab_only",
        "ai_mode": "llm_configured" if get_ai_status()["configured"] else "offline_deterministic_templates",
        "rule_version": settings.rule_version,
    }


@app.get("/api/targets")
def list_authorized_targets() -> dict[str, Any]:
    """Pre-authorized local allowlist targets (no arbitrary URLs in P0)."""
    return {
        "targets": [
            {
                "target_id": "traplab_default",
                "label": "TrapLab Demo Shop (Active Operator Variant)",
                "path": "/traplab/product.html",
                "lab_id": "default",
                "authorized": True,
                "mode": "local_demo_allowlist",
            }
        ],
        "notice": "Production domain ownership verification is P2. Only the pre-authorized local TrapLab demo shop is permitted in local mode.",
    }


@app.get("/api/flows")
def get_flows() -> dict[str, Any]:
    builtin = [{**f, "builtin": True} for f in _load_builtin_flows()]
    custom = [{**f, "builtin": False} for f in list_custom_flows()]
    return {"flows": builtin + custom}


@app.post("/api/flows")
def create_or_update_flow(recipe: FlowRecipe) -> dict[str, Any]:
    # Strictly validate declarative JSON recipe (no script execution)
    save_custom_flow(recipe.flow_id, recipe.model_dump())
    return {"ok": True, "flow": recipe.model_dump()}


@app.delete("/api/flows/{flow_id}")
def remove_flow(flow_id: str) -> dict[str, Any]:
    safe_id = validate_safe_id(flow_id, "flow_id")
    deleted = delete_custom_flow(safe_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Custom flow not found")
    return {"ok": True, "deleted": safe_id}


# ---------------- RUNS & PROOF REPLAY ----------------

@app.post("/runs")
@app.post("/api/runs")
async def start_run(payload: CreateRunRequest) -> dict[str, Any]:
    flow = _find_flow(payload.flow_id)
    if not flow:
        raise HTTPException(status_code=404, detail=f"Flow '{payload.flow_id}' not found")

    if payload.target_url:
        target_url = validate_target_url(payload.target_url)
        lab_id = validate_lab_id(payload.lab_id) or "default"
    else:
        lab_id = validate_lab_id(payload.lab_id) or "default"
        target_url = build_traplab_target(flow.get("target_path", "/traplab/product.html"), lab_id=lab_id)

    rules = payload.rules or flow.get("rules") or ALL_RULES
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    config_snapshot = {
        "target_id": payload.target_id,
        "target_url": target_url,
        "lab_id": lab_id,
        "flow_id": flow["flow_id"],
        "flow_version": flow.get("version", "2.0.0"),
        "rules": rules,
        "select_addon": payload.select_addon,
        "timer_delay_seconds": payload.timer_delay_seconds or settings.timer_delay_seconds,
        "timer_tolerance_ms": payload.timer_tolerance_ms or settings.timer_tolerance_ms,
    }

    create_run_record(
        {
            "id": run_id,
            "target": target_url,
            "lab_id": lab_id,
            "flow_id": flow["flow_id"],
            "flow_version": flow.get("version", "2.0.0"),
            "rule_version": settings.rule_version,
            "status": "queued",
            "progress_pct": 0,
            "current_step": "Queued for isolated Playwright runner",
            "created_at": utc_now_iso(),
            "config_snapshot": config_snapshot,
            "conditions": {},
            "source": "playwright",
        }
    )

    job_manager.submit_run(
        run_id=run_id,
        target_url=target_url,
        rules=rules,
        select_addon=payload.select_addon,
        timer_delay_seconds=payload.timer_delay_seconds,
        timer_tolerance_ms=payload.timer_tolerance_ms,
    )

    return {"id": run_id, "status": "queued", "target": target_url, "flow_id": flow["flow_id"]}


@app.get("/runs")
@app.get("/api/runs")
def get_runs_history(limit: int = Query(default=40, ge=1, le=200)) -> dict[str, Any]:
    rows = list_runs(limit=limit)
    for r in rows:
        r["trust_grade"] = compute_trust_grade(r)
    return {"runs": rows}


@app.get("/runs/{run_id}")
@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    safe_id = validate_safe_id(run_id, "run_id")
    detail = get_run_detail(safe_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Run not found")
    detail["trust_grade"] = compute_trust_grade(detail)
    return detail


@app.post("/api/runs/{run_id}/cancel")
def cancel_run(run_id: str) -> dict[str, Any]:
    safe_id = validate_safe_id(run_id, "run_id")
    cancelled = job_manager.cancel_run(safe_id)
    return {"ok": True, "cancelled": cancelled, "id": safe_id}


@app.post("/api/runs/{run_id}/replay")
async def replay_full_run(run_id: str) -> dict[str, Any]:
    safe_id = validate_safe_id(run_id, "run_id")
    parent = get_run_detail(safe_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Parent run not found")

    cfg = parent["config_snapshot"]
    target_url = validate_target_url(cfg.get("target_url") or parent["target"])
    new_run_id = f"run_{uuid.uuid4().hex[:12]}"

    create_run_record(
        {
            "id": new_run_id,
            "target": target_url,
            "lab_id": cfg.get("lab_id", "default"),
            "flow_id": parent["flow_id"],
            "flow_version": parent["flow_version"],
            "rule_version": settings.rule_version,
            "status": "queued",
            "progress_pct": 0,
            "current_step": f"Queued Proof Replay of {safe_id}",
            "created_at": utc_now_iso(),
            "parent_run_id": safe_id,
            "config_snapshot": cfg,
            "conditions": {},
            "source": "playwright_replay",
        }
    )

    job_manager.submit_run(
        run_id=new_run_id,
        target_url=target_url,
        rules=cfg.get("rules") or ALL_RULES,
        select_addon=bool(cfg.get("select_addon", False)),
        timer_delay_seconds=cfg.get("timer_delay_seconds"),
        timer_tolerance_ms=cfg.get("timer_tolerance_ms"),
        parent_run_id=safe_id,
    )
    return {"id": new_run_id, "parent_run_id": safe_id, "status": "queued"}


@app.post("/findings/{finding_id}/retest")
@app.post("/api/findings/{finding_id}/retest")
async def retest_finding(finding_id: str) -> dict[str, Any]:
    safe_fid = validate_safe_id(finding_id, "finding_id")
    finding = get_finding(safe_fid)
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")

    parent = get_run_detail(finding["run_id"])
    if not parent:
        raise HTTPException(status_code=404, detail="Parent run not found")

    cfg = parent["config_snapshot"]
    target_url = validate_target_url(cfg.get("target_url") or parent["target"])
    new_run_id = f"run_{uuid.uuid4().hex[:12]}"

    create_run_record(
        {
            "id": new_run_id,
            "target": target_url,
            "lab_id": cfg.get("lab_id", "default"),
            "flow_id": parent["flow_id"],
            "flow_version": parent["flow_version"],
            "rule_version": settings.rule_version,
            "status": "queued",
            "progress_pct": 0,
            "current_step": f"Queued Fix & Verify re-test for {finding['category']}",
            "created_at": utc_now_iso(),
            "parent_run_id": parent["id"],
            "retested_finding_id": safe_fid,
            "config_snapshot": cfg,
            "conditions": {},
            "source": "playwright_retest",
        }
    )

    job_manager.submit_run(
        run_id=new_run_id,
        target_url=target_url,
        rules=cfg.get("rules") or ALL_RULES,
        select_addon=bool(cfg.get("select_addon", False)),
        timer_delay_seconds=cfg.get("timer_delay_seconds"),
        timer_tolerance_ms=cfg.get("timer_tolerance_ms"),
        parent_run_id=parent["id"],
        retested_finding_id=safe_fid,
    )
    return {"id": new_run_id, "parent_run_id": parent["id"], "retested_finding_id": safe_fid, "status": "queued"}


@app.delete("/runs/{run_id}")
@app.delete("/api/runs/{run_id}")
def delete_run(run_id: str) -> dict[str, Any]:
    safe_id = validate_safe_id(run_id, "run_id")
    existing = get_run_detail(safe_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Run not found")
    job_manager.cancel_run(safe_id)
    rel_paths = delete_run_record(safe_id)
    delete_run_files(safe_id, rel_paths)
    return {"ok": True, "deleted_run_id": safe_id, "deleted_artifacts": len(rel_paths)}


# ---------------- ARTIFACTS & EXPORTS ----------------

@app.get("/api/artifacts/{artifact_id}")
def serve_artifact(artifact_id: str):
    """Serve stored redacted evidence artifact strictly by opaque ID (no arbitrary paths)."""
    resolved = resolve_artifact_file(artifact_id)
    if not resolved:
        raise HTTPException(status_code=404, detail="Artifact not found")
    path, mime, _label = resolved
    return FileResponse(path=str(path), media_type=mime, headers={"Cache-Control": "private, max-age=300"})


@app.get("/runs/{run_id}/report")
@app.get("/api/runs/{run_id}/report")
def export_run_report(run_id: str, format: str = Query(default="json", pattern=r"^(json|pdf)$")):
    safe_id = validate_safe_id(run_id, "run_id")
    detail = get_run_detail(safe_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Run not found")

    if format == "pdf":
        pdf_bytes = build_pdf_report(detail)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="trapproof-{safe_id}.pdf"'},
        )

    payload = {
        "schema_version": "2.0.0",
        "exported_at": utc_now_iso(),
        "disclaimer": "Test-specific observations for human review. Not a legal verdict or compliance certificate.",
        "run": detail,
    }
    raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    return Response(
        content=raw,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="trapproof-{safe_id}.json"'},
    )


# ---------------- GAMECHANGER FEATURES (Trust Grade, CCPA Draft, GitHub Issue, Price Watch, Leaderboard) ----------------

@app.get("/api/runs/{run_id}/trust-score")
def get_run_trust_score(run_id: str) -> dict[str, Any]:
    safe_id = validate_safe_id(run_id, "run_id")
    detail = get_run_detail(safe_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Run not found")
    return {"run_id": safe_id, **compute_trust_grade(detail)}


@app.get("/api/runs/{run_id}/complaint-draft")
def get_run_complaint_draft(run_id: str) -> dict[str, Any]:
    safe_id = validate_safe_id(run_id, "run_id")
    detail = get_run_detail(safe_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Run not found")
    return generate_complaint_draft(detail)


@app.get("/api/runs/{run_id}/issue-export")
def get_run_issue_export(run_id: str) -> dict[str, Any]:
    safe_id = validate_safe_id(run_id, "run_id")
    detail = get_run_detail(safe_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Run not found")
    return generate_github_issue(detail)


@app.post("/api/prices/check")
def check_price_history(payload: PriceCheckRequest) -> dict[str, Any]:
    parsed_url = urlparse(payload.url or "")
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise HTTPException(status_code=400, detail="Only valid http:// or https:// product URLs are accepted.")
    canon = canonical_url(payload.url)
    price_minor = parse_price_minor(payload.price_text)
    if not price_minor:
        raise HTTPException(status_code=400, detail="Could not parse a valid positive price.")
    mrp_minor = parse_price_minor(payload.mrp_text) if payload.mrp_text else None
    previous = list_price_observations(url=canon, limit=50)
    analysis = analyze_price_history(canon, price_minor, mrp_minor, previous)
    saved = record_price_observation(canon, payload.title, price_minor, mrp_minor)
    return {**analysis, "saved_observation": saved}


@app.get("/api/prices/history")
def get_price_history(url: Optional[str] = Query(default=None), limit: int = Query(default=40, ge=1, le=100)) -> dict[str, Any]:
    canon = canonical_url(url) if url else None
    return {"observations": list_price_observations(url=canon, limit=limit)}


@app.get("/api/leaderboard")
def get_domain_leaderboard(limit: int = Query(default=100, ge=1, le=200)) -> dict[str, Any]:
    runs = list_runs(limit=limit)
    return {
        "domains": build_domain_leaderboard(runs),
        "total_runs_counted": len(runs),
        "privacy_note": "Local anonymized hostname aggregation only. Zero full URLs, query strings, or user info.",
    }


# ---------------- P1 AI ASSISTANT ----------------

@app.get("/api/ai/status")
def ai_status() -> dict[str, Any]:
    """Return non-secret status of the AI Explanation engine."""
    return get_ai_status()


@app.post("/api/runs/{run_id}/explain")
async def explain_run(run_id: str, payload: ExplainRequest) -> dict[str, Any]:
    safe_id = validate_safe_id(run_id, "run_id")
    detail = get_run_detail(safe_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Run not found")
    return await generate_explanation(detail, finding_id=payload.finding_id, language=payload.language)


# ---------------- P1 CHROME EXTENSION OPT-IN INGEST ----------------

@app.post("/api/extension/check")
def extension_manual_check(payload: ExtensionCaptureRequest) -> dict[str, Any]:
    """Optional opt-in analysis endpoint for the Manifest V3 Chrome extension."""
    if not payload.user_consented_upload:
        raise HTTPException(status_code=400, detail="Explicit user consent required before sharing page observation with local API.")

    # Never crawl or fetch the URL; only evaluate and store the caller-supplied DOM snapshot!
    parsed = urlparse(payload.page_url or "")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=400, detail="Only valid http:// or https:// page URLs are accepted.")
    shaming = evaluate_confirm_shaming({"copy_texts": payload.decline_texts, "url": payload.page_url})
    preselected_paid = [a for a in payload.preselected_addons if a.get("price_text")]

    host = parsed.netloc or "extension-tab"
    run_id = f"ext_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()

    create_run_record({
        "id": run_id,
        "status": "completed",
        "target": host,
        "flow_id": "extension_scan",
        "rule_version": settings.rule_version,
        "rules": ["extension_dom_check"],
        "config": {"source": "chrome_extension", "title": payload.title},
        "progress_pct": 100,
        "current_step": "Saved from Chrome extension",
        "created_at": now,
        "started_at": now,
        "completed_at": now,
        "duration_ms": 0,
        "impact": {
            "currency": "INR",
            "baseline_product_minor": None,
            "potential_flagged_minor": 0,
            "deduplicated_items_count": len(preselected_paid),
            "reconciled": True,
            "lines": [],
        },
    })

    saved_count = 0
    for f in payload.flags[:20]:
        f_type = str(f.get("type") or "Pattern clue").strip()
        f_detail = str(f.get("detail") or "").strip()
        cat_status = "FLAG" if f_type in ("Basket sneaking", "Confirm shaming") else "REVIEW"
        rule_id = (
            "basket_sneaking" if f_type == "Basket sneaking" else
            "confirm_shaming" if f_type == "Confirm shaming" else
            "false_urgency" if "urgency" in f_type.lower() else
            "drip_pricing"
        )
        add_finding({
            "id": f"f_{uuid.uuid4().hex[:10]}",
            "run_id": run_id,
            "rule_id": rule_id,
            "category": f_type,
            "status": cat_status,
            "confidence_label": "Medium",
            "confidence_reason": "Observed directly by the opt-in Chrome extension on the live tab (single-page DOM snapshot).",
            "url": payload.page_url,
            "locator": host,
            "expected": "Neutral, opt-in checkout controls and transparent upfront pricing.",
            "actual": f_detail or f_type,
            "explanation": f_detail or f"{f_type} spotted on {host}.",
            "legitimate_alternative": "May be a legitimate optional promotion or time-bound offer; confirm manually.",
            "suggested_fix": "Make paid extras opt-in, disclose fees upfront, and use neutral decline labels.",
            "rule_version": settings.rule_version,
            "created_at": now,
        })
        saved_count += 1

    if saved_count == 0 and shaming.status in ("FLAG", "REVIEW"):
        add_finding({
            "id": f"f_{uuid.uuid4().hex[:10]}",
            "run_id": run_id,
            "rule_id": "confirm_shaming",
            "category": "Confirm shaming",
            "status": shaming.status,
            "confidence_label": "Medium",
            "confidence_reason": "Evaluated from caller-supplied decline copy.",
            "url": payload.page_url,
            "locator": host,
            "expected": "Neutral decline copy.",
            "actual": shaming.actual,
            "explanation": shaming.actual,
            "legitimate_alternative": "Confirm full context on the live page.",
            "suggested_fix": shaming.suggested_fix,
            "rule_version": settings.rule_version,
            "created_at": now,
        })
        saved_count += 1

    if saved_count == 0:
        add_finding({
            "id": f"f_{uuid.uuid4().hex[:10]}",
            "run_id": run_id,
            "rule_id": "extension_scan",
            "category": "Live page scan",
            "status": "PASS",
            "confidence_label": "Medium",
            "confidence_reason": "No obvious dark-pattern clues detected in the single-page snapshot.",
            "url": payload.page_url,
            "locator": host,
            "expected": "Clear, opt-in shopping controls.",
            "actual": f"Price: {payload.observed_price_text or 'n/a'} · Timer: {payload.timer_text or 'none'}",
            "explanation": f"No obvious dark patterns spotted on {host}.",
            "legitimate_alternative": "Multi-session timer behavior requires a fresh-session comparison.",
            "suggested_fix": "No immediate fix flagged from this snapshot.",
            "rule_version": settings.rule_version,
            "created_at": now,
        })
        saved_count += 1

    price_check_result = None
    parsed_price = parse_price_minor(payload.observed_price_text)
    if parsed_price:
        canon = canonical_url(payload.page_url)
        parsed_mrp = parse_price_minor(payload.mrp_text) if payload.mrp_text else None
        prev_obs = list_price_observations(url=canon, limit=50)
        price_check_result = analyze_price_history(canon, parsed_price, parsed_mrp, prev_obs)
        record_price_observation(canon, payload.title, parsed_price, parsed_mrp)

    return {
        "ok": True,
        "run_id": run_id,
        "source": "extension_snapshot",
        "saved_findings": saved_count,
        "note": "Saved supplied page snapshot to your local dashboard.",
        "preselected_paid_count": len(preselected_paid),
        "confirm_shaming": {
            "status": shaming.status,
            "actual": shaming.actual,
            "suggested_fix": shaming.suggested_fix,
        },
        "observed_price_text": payload.observed_price_text,
        "timer_text": payload.timer_text,
        "price_history_check": price_check_result,
    }


_PROPRIETARY_NOTICE = (
    "TrapProof 2.0 — Proprietary License (All Rights Reserved)\n"
    "Copyright (c) 2026 Mayank Manrow. All rights reserved.\n\n"
    "Unauthorized copying, modification, redistribution, reverse-engineering,\n"
    "or creation of derivative works is strictly prohibited without prior\n"
    "written permission from Mayank Manrow.\n"
)

_RUN_SH = """#!/usr/bin/env bash
# TrapProof 2.0 Extension Launcher (macOS / Linux)
# Copyright (c) 2026 Mayank Manrow. All rights reserved.
set -euo pipefail

BROWSER="${1:-chrome}"
EXT_DIR="$(cd "$(dirname "$0")" && pwd)"
DASH_URL="http://127.0.0.1:8000/dashboard/"

echo "TrapProof 2.0 — Built by Mayank Manrow (All rights reserved)"
echo "Loading extension from: $EXT_DIR"

launch_mac() {
  local app="$1"
  if [ -d "/Applications/$app" ]; then
    open -na "$app" --args --load-extension="$EXT_DIR" "$DASH_URL"
    exit 0
  fi
}

launch_linux() {
  local bin="$1"
  if command -v "$bin" >/dev/null 2>&1; then
    nohup "$bin" --load-extension="$EXT_DIR" "$DASH_URL" >/dev/null 2>&1 &
    exit 0
  fi
}

if [[ "$OSTYPE" == darwin* ]]; then
  case "$BROWSER" in
    edge)  launch_mac "Microsoft Edge.app" ;;
    brave) launch_mac "Brave Browser.app" ;;
    *)     launch_mac "Google Chrome.app" ;;
  esac
else
  case "$BROWSER" in
    edge)  launch_linux "microsoft-edge" ;;
    brave) launch_linux "brave-browser" ;;
    *)     launch_linux "google-chrome" || launch_linux "chromium" ;;
  esac
fi

echo "Could not auto-launch $BROWSER."
echo "Open ${BROWSER}://extensions -> enable Developer mode -> Load unpacked -> select:"
echo "  $EXT_DIR"
"""

_RUN_PS1 = """# TrapProof 2.0 Extension Launcher (Windows PowerShell)
# Copyright (c) 2026 Mayank Manrow. All rights reserved.
param([string]$Browser = "chrome")

$ExtDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$DashUrl = "http://127.0.0.1:8000/dashboard/"

Write-Host "TrapProof 2.0 - Built by Mayank Manrow (All rights reserved)"
Write-Host "Loading extension from: $ExtDir"

$Candidates = switch ($Browser.ToLower()) {
  "edge"  { @("$env:ProgramFiles\\Microsoft\\Edge\\Application\\msedge.exe", "${env:ProgramFiles(x86)}\\Microsoft\\Edge\\Application\\msedge.exe") }
  "brave" { @("$env:ProgramFiles\\BraveSoftware\\Brave-Browser\\Application\\brave.exe", "$env:LOCALAPPDATA\\BraveSoftware\\Brave-Browser\\Application\\brave.exe") }
  default { @("$env:ProgramFiles\\Google\\Chrome\\Application\\chrome.exe", "${env:ProgramFiles(x86)}\\Google\\Chrome\\Application\\chrome.exe", "$env:LOCALAPPDATA\\Google\\Chrome\\Application\\chrome.exe") }
}

foreach ($Exe in $Candidates) {
  if (Test-Path $Exe) {
    Start-Process -FilePath $Exe -ArgumentList "--load-extension=`"$ExtDir`"", $DashUrl
    exit 0
  }
}

Write-Host "Could not auto-launch $Browser."
Write-Host "Open ${Browser}://extensions -> Developer mode -> Load unpacked -> select: $ExtDir"
"""

_JS_BANNER = "/* © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying or modification prohibited. */\n"


@app.get("/api/extension/download")
def download_extension_zip() -> Response:
    """Package apps/extension/ with proprietary notice and terminal launchers."""
    ext_dir = settings.dashboard_dir.parent / "extension"
    if not ext_dir.exists():
        raise HTTPException(status_code=404, detail="Extension directory not found")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(ext_dir.rglob("*")):
            if (
                not file_path.is_file()
                or file_path.name.startswith(".")
                or file_path.suffix.lower() in {".map", ".env", ".db"}
            ):
                continue
            rel = file_path.relative_to(ext_dir)
            arcname = str(Path("trapproof-extension") / rel)
            if file_path.suffix.lower() in {".js", ".css"}:
                raw = file_path.read_text(encoding="utf-8")
                data = (_JS_BANNER + raw) if "Mayank Manrow" not in raw[:180] else raw
                zf.writestr(arcname, data.encode("utf-8"))
            else:
                zf.write(file_path, arcname=arcname)

        # Proprietary license & terminal launcher scripts
        zf.writestr("trapproof-extension/LICENSE.txt", _PROPRIETARY_NOTICE.encode("utf-8"))

        sh_info = zipfile.ZipInfo("trapproof-extension/run-trapproof.sh")
        sh_info.external_attr = 0o755 << 16
        zf.writestr(sh_info, _RUN_SH.encode("utf-8"))

        zf.writestr("trapproof-extension/run-trapproof.ps1", _RUN_PS1.encode("utf-8"))

    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="trapproof-extension-v2.0.0.zip"'},
    )


# ---------------- BENCHMARK RESULTS ----------------

@app.get("/api/benchmark/latest")
def get_benchmark_latest() -> dict[str, Any]:
    report = get_latest_benchmark_report()
    if not report:
        return {"available": False, "message": "No measured benchmark report yet. Run tests/benchmark_cases.py to generate real measured results."}
    return {"available": True, "report": report}


# ---------------- STATIC APPS ----------------

if settings.dashboard_dir.exists():
    app.mount("/dashboard", StaticFiles(directory=str(settings.dashboard_dir), html=True), name="dashboard")

if settings.traplab_dir.exists():
    app.mount("/traplab", StaticFiles(directory=str(settings.traplab_dir), html=True), name="traplab")
