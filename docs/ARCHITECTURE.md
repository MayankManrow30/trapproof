# TrapProof 2.0 — Architecture

## Core Flow

```
Web Dashboard (/dashboard) / Chrome Extension (Manifest V3)
        │
        ▼
FastAPI Orchestrator (backend/app/main.py)
  • Enforces local allowlist & SSRF guards
  • Caps concurrent jobs (backend/app/jobs.py)
        │
        ▼
Playwright Chromium Runner (backend/app/runner.py)
  • Isolated BrowserContext A & B (empty cookies/localStorage)
  • Reads ONLY rendered public DOM (never TrapLab operator config)
  • Captures element bounding boxes & privacy-redacted screenshots
  • Stops strictly before payment
        │
        ▼
Deterministic Pure Python Engines
  • Rule Engine (backend/app/rules.py) — A, B, C + P1 Interface & Confirm-Shaming
  • Money Parser (backend/app/money.py) — Exact integer paise / Decimal
  • Consumer Financial Impact Engine (backend/app/impact.py) — Deduplicated
        │
        ▼
SQLite + Redacted Artifact Store (data/trapproof.db + data/artifacts/)
  • Opaque artifact IDs (zero arbitrary file paths)
  • SHA-256 hashes per screenshot & JSON bundle
  • Immutable parent_run_id linkage for Proof Replay 2.0
        │
        ▼
Exports & Optional P1 Assistant
  • Default JSON evidence bundle
  • ReportLab PDF evidence report
  • Optional EN/HI explanation assistant (deterministic offline template fallback)
```

## Blind Separation Between TrapLab & TrapProof Engine

TrapLab (`apps/traplab/`) is a realistic storefront backed by an isolated `traplab_configs` SQLite table.

- Judges and the benchmark harness toggle variants via `/api/traplab/operator/*`.
- Shop pages fetch ONLY `/api/traplab/shop/*`, which returns realistic UI data (`price_text`, `remaining_ms`, `offer_text`, `addons`, `upfront_disclosures`, `offer_controls`) with **zero** `is_deceptive`, `trap_type`, or ground-truth label fields.
- TrapProof's runner and rule engine never query `/api/traplab/operator/*` or read `traplab_configs`.
