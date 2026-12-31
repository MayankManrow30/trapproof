# TrapProof 2.0 — Three-Minute Live Demo Script

## Preparation

```bash
cd trapproof
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/dashboard/` in Chrome.

## 0:00 — Hook (Show the Trap)
1. Click **TrapLab Controls** → select **PDF Fix & Verify: ₹1,228** (or let a judge click **Mystery Variant A/B/C** for the live blind test).
2. Click **Open Demo Shop ↗** to show a realistic ₹999 product with a countdown timer and pre-selected protection plan.

## 0:30 — Run Controlled Experiments
1. Return to **Run Audit** on the dashboard.
2. Keep all rules checked (Exp A/B/C + P1 Interface/Confirm-Shaming).
3. Click **Run Controlled Experiment**.
4. Watch **Live Run** display isolated Chromium contexts A & B, live observation rows, and redacted highlighted screenshots.

## 1:15 — Reveal Evidence & Impact
1. On **Findings**, show:
   - Exact **INR Waterfall Chart** (Baseline ₹999 → Pre-selected ₹149 → Undisclosed ₹80 → Total ₹1,228).
   - **Potential Flagged Amount: ₹229 (22.9%)**, deduplicated across rules.
   - Click a highlighted screenshot to open the zoom lightbox (SHA-256 hash shown).
   - Click **AI Explain (EN/HI)** and toggle **हिन्दी** to show grounded bilingual explanation.

## 1:45 — Fix & Verify (Proof Replay 2.0)
1. Click **TrapLab Controls** → select **Honest Control Shop** (fixed shared deadline, opt-in add-on, upfront ₹50 delivery, balanced buttons).
2. Return to **Findings** or **Proof Replay** and click **Replay Full Run** (or **Re-test** on a specific finding).
3. Watch the brand-new run execute in fresh Chromium contexts and verify `FLAG → PASS` (`RESOLVED`) with linked immutable original + re-test evidence.

## 2:30 — Close with Measured Proof
1. Click **Benchmark** to show the actual measured T01–T22 blind Playwright results stored in SQLite (no hardcoded accuracy).
2. Click **Export PDF** or **Export JSON** to show portable redacted evidence.
3. Briefly note privacy boundaries, no legal verdicts, and local-only allowlist.
