"""SQLite storage layer for TrapProof 2.0.

Note: `traplab_configs` is strictly isolated from the Playwright runner and rule engine.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from .config import settings

_LOCK = threading.RLock()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db(db_path: Optional[Path] = None) -> None:
    path = db_path or settings.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        conn = sqlite3.connect(str(path), timeout=15)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    target TEXT NOT NULL,
                    lab_id TEXT,
                    flow_id TEXT NOT NULL,
                    flow_version TEXT NOT NULL,
                    rule_version TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress_pct INTEGER NOT NULL DEFAULT 0,
                    current_step TEXT,
                    started_at TEXT,
                    finished_at TEXT,
                    created_at TEXT NOT NULL,
                    parent_run_id TEXT,
                    retested_finding_id TEXT,
                    config_snapshot_json TEXT NOT NULL,
                    conditions_json TEXT NOT NULL,
                    impact_json TEXT,
                    replay_comparison_json TEXT,
                    error TEXT,
                    duration_ms INTEGER,
                    source TEXT NOT NULL DEFAULT 'playwright'
                );

                CREATE TABLE IF NOT EXISTS observations (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    step_order INTEGER NOT NULL,
                    step TEXT NOT NULL,
                    session TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    url TEXT NOT NULL,
                    locator TEXT,
                    action TEXT NOT NULL,
                    price_minor INTEGER,
                    currency TEXT,
                    raw_text TEXT,
                    cart_items_json TEXT,
                    timer_remaining_ms INTEGER,
                    timer_end TEXT,
                    artifact_id TEXT,
                    disclosure_json TEXT,
                    extraction_error TEXT,
                    duration_ms INTEGER,
                    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS findings (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    rule_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    status TEXT NOT NULL,
                    confidence_label TEXT NOT NULL,
                    confidence_reason TEXT NOT NULL,
                    url TEXT,
                    locator TEXT,
                    expected TEXT NOT NULL,
                    actual TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    potential_impact_minor INTEGER,
                    currency TEXT,
                    evidence_refs_json TEXT NOT NULL,
                    reproduction_steps_json TEXT NOT NULL,
                    suggested_fix TEXT NOT NULL,
                    legitimate_alternative TEXT NOT NULL,
                    rule_version TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    state TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS price_observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    canonical_url TEXT NOT NULL,
                    title TEXT,
                    price_minor INTEGER NOT NULL,
                    mrp_minor INTEGER,
                    observed_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_price_obs_url ON price_observations(canonical_url, observed_at DESC);

                CREATE TABLE IF NOT EXISTS artifacts (
                    artifact_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    label TEXT NOT NULL,
                    session TEXT,
                    relative_path TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    redacted INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS custom_flows (
                    flow_id TEXT PRIMARY KEY,
                    recipe_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                -- STRICTLY ISOLATED TrapLab operator configuration table.
                -- The detection runner and rule engine NEVER query this table.
                CREATE TABLE IF NOT EXISTS traplab_configs (
                    lab_id TEXT PRIMARY KEY,
                    config_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                -- Ephemeral per-browser-session TrapLab runtime state (cart/timer seed).
                CREATE TABLE IF NOT EXISTS traplab_sessions (
                    lab_id TEXT NOT NULL,
                    session_token TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (lab_id, session_token)
                );

                CREATE TABLE IF NOT EXISTS benchmark_reports (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    report_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_obs_run ON observations(run_id, step_order);
                CREATE INDEX IF NOT EXISTS idx_findings_run ON findings(run_id);
                CREATE INDEX IF NOT EXISTS idx_artifacts_run ON artifacts(run_id);
                CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at DESC);
                """
            )
            conn.commit()
        finally:
            conn.close()


@contextmanager
def get_conn(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    path = db_path or settings.db_path
    with _LOCK:
        conn = sqlite3.connect(str(path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def _row_to_run(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "target": row["target"],
        "lab_id": row["lab_id"],
        "flow_id": row["flow_id"],
        "flow_version": row["flow_version"],
        "rule_version": row["rule_version"],
        "status": row["status"],
        "progress_pct": row["progress_pct"],
        "current_step": row["current_step"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
        "created_at": row["created_at"],
        "parent_run_id": row["parent_run_id"],
        "retested_finding_id": row["retested_finding_id"],
        "config_snapshot": json.loads(row["config_snapshot_json"]),
        "conditions": json.loads(row["conditions_json"]),
        "impact": json.loads(row["impact_json"]) if row["impact_json"] else None,
        "replay_comparison": json.loads(row["replay_comparison_json"]) if row["replay_comparison_json"] else None,
        "error": row["error"],
        "duration_ms": row["duration_ms"],
        "source": row["source"],
    }


def _row_to_obs(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "run_id": row["run_id"],
        "step_order": row["step_order"],
        "step": row["step"],
        "session": row["session"],
        "observed_at": row["observed_at"],
        "url": row["url"],
        "locator": row["locator"],
        "action": row["action"],
        "price_minor": row["price_minor"],
        "currency": row["currency"],
        "raw_text": row["raw_text"],
        "cart_items": json.loads(row["cart_items_json"]) if row["cart_items_json"] else None,
        "timer_remaining_ms": row["timer_remaining_ms"],
        "timer_end": row["timer_end"],
        "artifact_id": row["artifact_id"],
        "disclosure": json.loads(row["disclosure_json"]) if row["disclosure_json"] else None,
        "extraction_error": row["extraction_error"],
        "duration_ms": row["duration_ms"],
    }


def _row_to_finding(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "run_id": row["run_id"],
        "rule_id": row["rule_id"],
        "type": row["rule_id"],
        "category": row["category"],
        "status": row["status"],
        "confidence_label": row["confidence_label"],
        "confidence_reason": row["confidence_reason"],
        "url": row["url"],
        "locator": row["locator"],
        "expected": row["expected"],
        "actual": row["actual"],
        "explanation": row["explanation"],
        "potential_impact_minor": row["potential_impact_minor"],
        "currency": row["currency"],
        "evidence_refs": json.loads(row["evidence_refs_json"]),
        "reproduction_steps": json.loads(row["reproduction_steps_json"]),
        "suggested_fix": row["suggested_fix"],
        "legitimate_alternative": row["legitimate_alternative"],
        "rule_version": row["rule_version"],
        "details": json.loads(row["details_json"]),
        "state": row["state"],
        "created_at": row["created_at"],
    }


def create_run_record(run: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO runs (
                id, target, lab_id, flow_id, flow_version, rule_version,
                status, progress_pct, current_step, started_at, finished_at,
                created_at, parent_run_id, retested_finding_id,
                config_snapshot_json, conditions_json, impact_json,
                replay_comparison_json, error, duration_ms, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run["id"],
                run["target"],
                run.get("lab_id"),
                run["flow_id"],
                run.get("flow_version", "2.0.0"),
                run.get("rule_version", settings.rule_version),
                run.get("status", "queued"),
                run.get("progress_pct", 0),
                run.get("current_step"),
                run.get("started_at"),
                run.get("finished_at"),
                run.get("created_at", utc_now_iso()),
                run.get("parent_run_id"),
                run.get("retested_finding_id"),
                json.dumps(run.get("config_snapshot", {})),
                json.dumps(run.get("conditions", {})),
                json.dumps(run["impact"]) if run.get("impact") is not None else None,
                json.dumps(run["replay_comparison"]) if run.get("replay_comparison") is not None else None,
                run.get("error"),
                run.get("duration_ms"),
                run.get("source", "playwright"),
            ),
        )


def update_run(run_id: str, **fields: Any) -> None:
    if not fields:
        return
    mapping = {
        "status": "status",
        "progress_pct": "progress_pct",
        "current_step": "current_step",
        "started_at": "started_at",
        "finished_at": "finished_at",
        "error": "error",
        "duration_ms": "duration_ms",
        "impact": ("impact_json", True),
        "replay_comparison": ("replay_comparison_json", True),
        "conditions": ("conditions_json", True),
    }
    sets = []
    vals = []
    for k, v in fields.items():
        spec = mapping.get(k)
        if spec is None:
            continue
        if isinstance(spec, tuple):
            col, is_json = spec
            sets.append(f"{col} = ?")
            vals.append(json.dumps(v) if (is_json and v is not None) else None)
        else:
            sets.append(f"{spec} = ?")
            vals.append(v)
    if not sets:
        return
    vals.append(run_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE runs SET {', '.join(sets)} WHERE id = ?", vals)


def add_observation(obs: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO observations (
                id, run_id, step_order, step, session, observed_at, url, locator,
                action, price_minor, currency, raw_text, cart_items_json,
                timer_remaining_ms, timer_end, artifact_id, disclosure_json,
                extraction_error, duration_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                obs["id"],
                obs["run_id"],
                obs["step_order"],
                obs["step"],
                obs["session"],
                obs["observed_at"],
                obs["url"],
                obs.get("locator"),
                obs["action"],
                obs.get("price_minor"),
                obs.get("currency"),
                obs.get("raw_text"),
                json.dumps(obs["cart_items"]) if obs.get("cart_items") is not None else None,
                obs.get("timer_remaining_ms"),
                obs.get("timer_end"),
                obs.get("artifact_id"),
                json.dumps(obs["disclosure"]) if obs.get("disclosure") is not None else None,
                obs.get("extraction_error"),
                obs.get("duration_ms"),
            ),
        )


def add_finding(finding: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO findings (
                id, run_id, rule_id, category, status, confidence_label,
                confidence_reason, url, locator, expected, actual, explanation,
                potential_impact_minor, currency, evidence_refs_json,
                reproduction_steps_json, suggested_fix, legitimate_alternative,
                rule_version, details_json, state, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                finding["id"],
                finding["run_id"],
                finding["rule_id"],
                finding["category"],
                finding["status"],
                finding["confidence_label"],
                finding["confidence_reason"],
                finding.get("url"),
                finding.get("locator"),
                finding["expected"],
                finding["actual"],
                finding["explanation"],
                finding.get("potential_impact_minor"),
                finding.get("currency"),
                json.dumps(finding.get("evidence_refs", [])),
                json.dumps(finding.get("reproduction_steps", [])),
                finding["suggested_fix"],
                finding["legitimate_alternative"],
                finding.get("rule_version", settings.rule_version),
                json.dumps(finding.get("details", {})),
                finding.get("state", "open"),
                finding.get("created_at", utc_now_iso()),
            ),
        )


def add_artifact(artifact: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO artifacts (
                artifact_id, run_id, type, label, session,
                relative_path, mime_type, sha256, redacted, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                artifact["artifact_id"],
                artifact["run_id"],
                artifact["type"],
                artifact["label"],
                artifact.get("session"),
                artifact["relative_path"],
                artifact["mime_type"],
                artifact["sha256"],
                1 if artifact.get("redacted", True) else 0,
                artifact.get("created_at", utc_now_iso()),
            ),
        )


def get_run_detail(run_id: str) -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            return None
        run = _row_to_run(row)
        obs_rows = conn.execute(
            "SELECT * FROM observations WHERE run_id = ? ORDER BY step_order ASC", (run_id,)
        ).fetchall()
        f_rows = conn.execute(
            "SELECT * FROM findings WHERE run_id = ? ORDER BY created_at ASC", (run_id,)
        ).fetchall()
        a_rows = conn.execute(
            "SELECT artifact_id, run_id, type, label, session, mime_type, sha256, redacted, created_at "
            "FROM artifacts WHERE run_id = ? ORDER BY created_at ASC",
            (run_id,),
        ).fetchall()
        child_rows = conn.execute(
            "SELECT id, status, created_at, replay_comparison_json FROM runs WHERE parent_run_id = ? ORDER BY created_at DESC",
            (run_id,),
        ).fetchall()
    run["observations"] = [_row_to_obs(r) for r in obs_rows]
    run["findings"] = [_row_to_finding(r) for r in f_rows]
    run["artifacts"] = [dict(r) for r in a_rows]
    run["child_retests"] = [
        {
            "id": r["id"],
            "status": r["status"],
            "created_at": r["created_at"],
            "replay_comparison": json.loads(r["replay_comparison_json"]) if r["replay_comparison_json"] else None,
        }
        for r in child_rows
    ]
    return run


def list_runs(limit: int = 50) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (max(1, min(200, limit)),)
        ).fetchall()
        runs = []
        for row in rows:
            run = _row_to_run(row)
            counts = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM findings WHERE run_id = ? GROUP BY status",
                (run["id"],),
            ).fetchall()
            run["finding_counts"] = {r["status"]: r["cnt"] for r in counts}
            runs.append(run)
        return runs


def get_finding(finding_id: str) -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM findings WHERE id = ?", (finding_id,)).fetchone()
        return _row_to_finding(row) if row else None


def get_artifact_record(artifact_id: str) -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM artifacts WHERE artifact_id = ?", (artifact_id,)).fetchone()
        return dict(row) if row else None


def delete_run_record(run_id: str) -> list[str]:
    """Delete a run and cascade observations/findings/artifacts; return relative file paths for cleanup."""
    with get_conn() as conn:
        rows = conn.execute("SELECT relative_path FROM artifacts WHERE run_id = ?", (run_id,)).fetchall()
        paths = [r["relative_path"] for r in rows]
        conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
        return paths


def save_custom_flow(flow_id: str, recipe: dict[str, Any]) -> None:
    now = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO custom_flows (flow_id, recipe_json, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(flow_id) DO UPDATE SET recipe_json = excluded.recipe_json, updated_at = excluded.updated_at
            """,
            (flow_id, json.dumps(recipe), now, now),
        )


def list_custom_flows() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT recipe_json FROM custom_flows ORDER BY updated_at DESC").fetchall()
        return [json.loads(r["recipe_json"]) for r in rows]


def delete_custom_flow(flow_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM custom_flows WHERE flow_id = ?", (flow_id,))
        return cur.rowcount > 0


def save_benchmark_report(report_id: str, report: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO benchmark_reports (id, created_at, report_json) VALUES (?, ?, ?)",
            (report_id, utc_now_iso(), json.dumps(report)),
        )


def get_latest_benchmark_report() -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT report_json FROM benchmark_reports ORDER BY created_at DESC LIMIT 1").fetchone()
        return json.loads(row["report_json"]) if row else None


def record_price_observation(url: str, title: str, price_minor: int, mrp_minor: Optional[int] = None) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO price_observations (canonical_url, title, price_minor, mrp_minor, observed_at) VALUES (?, ?, ?, ?, ?)",
            (url, title[:200], int(price_minor), int(mrp_minor) if mrp_minor else None, now),
        )
        return {
            "id": cur.lastrowid,
            "canonical_url": url,
            "title": title[:200],
            "price_minor": int(price_minor),
            "mrp_minor": int(mrp_minor) if mrp_minor else None,
            "observed_at": now,
        }


def list_price_observations(url: Optional[str] = None, limit: int = 40) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if url:
            rows = conn.execute(
                "SELECT id, canonical_url, title, price_minor, mrp_minor, observed_at FROM price_observations WHERE canonical_url = ? ORDER BY id DESC LIMIT ?",
                (url, max(1, min(100, limit))),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, canonical_url, title, price_minor, mrp_minor, observed_at FROM price_observations ORDER BY id DESC LIMIT ?",
                (max(1, min(100, limit)),),
            ).fetchall()
        return [dict(r) for r in rows]
