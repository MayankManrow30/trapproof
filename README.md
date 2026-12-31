# TrapProof 2.0 — Consumer Protection Engine

> **Don’t just detect deception. Put it to the test.**

TrapProof 2.0 is a reproducible consumer-protection testing engine that runs controlled shopping experiments inside isolated Playwright Chromium browser contexts, captures redacted evidence, quantifies potential consumer financial harm using exact integer minor-unit arithmetic (paise), suggests fixes, and verifies corrections with **Proof Replay 2.0**.

> **Audit Aid Notice:** TrapProof reports reproducible, test-specific observations for human review. It issues **no legal verdicts**, **no public trust scores**, and **no compliance certificates**.

---

## 1. Problem

Online shoppers encounter resetting countdown timers, pre-selected paid extras, and late-disclosed checkout fees. Static text inspection alone can miss cross-step behavior, and complaints are hard to reproduce. Stores also need repeatable self-audit tests with concrete fix verification rather than vague accusations.

---

## 2. Live Demo Script

See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) for the step-by-step 3-minute hackathon demonstration walkthrough (Trap → Controlled Experiment → Evidence & INR Waterfall → Fix & Verify Proof Replay → Measured Benchmark).

---

## 3. Experiments & Pattern Coverage

Implements **3 P0 core experiments** plus **2 P1 checks** (5 of India's 13 dark-pattern guideline categories — does not claim full 13-category coverage):

| ID | Category | Priority | Method |
|---|---|---|---|
| Exp A | **False Urgency** | P0 | Paired isolated BrowserContexts (A & B) with controlled delay, reload reset check, short post-expiry check, personal-offer disclosure detection, clock-skew guard |
| Exp B | **Basket Sneaking** | P0 | Explicit user choice recorded before Add-to-Cart, diffed against observed cart & checkout line items/quantities (flags unselected paid extras & quantity bumps; free samples marked `REVIEW`) |
| Exp C | **Drip Pricing** | P0 | Stage-by-stage exact integer minor-unit (paise) price timeline; flags only previously undisclosed mandatory fees (upfront disclosed delivery/GST pass; unreconciled total or unknown currency → `INCONCLUSIVE`) |
| P1 | **Interface Interference** | P1 | Pre-ticked paid checkboxes + rendered bounding-box area ratio, font sizes, and computed luminance contrast ratio of accept vs decline controls |
| P1 | **Confirm Shaming** | P1 | Deterministic guilt-framing / FOMO copy checks with neutral alternatives (optional grounded LLM API explanation, offline template fallback) |

Every rule outputs strictly one of: **`PASS`**, **`FLAG`**, **`REVIEW`**, or **`INCONCLUSIVE`**. Load failures never silently pass.

### Included P1 Optional Features
- **Chrome Extension (Manifest V3)** in `apps/extension/` — minimal permissions (`activeTab`, `scripting`, `storage`), manual *Check This Page*, inline element highlighting, local-first storage, explicit opt-in consent before sharing snapshots with local API.
- **Record Once, Test Again (Flow Recorder)** — declarative safe JSON flow recipes (`flows/*.json` + dashboard editor) allowing only safe actions (`navigate`, `click`, `wait_for`, `inspect`, `screenshot`, `reload`).
- **AI Ethical Design Assistant** — optional LLM API (`openai_compat` via `.env`) or offline deterministic template fallback; strictly read-only on structured findings; never alters rule status, arithmetic, or evidence.
- **Hindi / English (`EN` / `हिन्दी`)** — full dashboard toggle and bilingual explanations.
- **Downloadable PDF Report (ReportLab)** — alongside default date-stamped JSON evidence export.
- **Local Run History & Safe Deletion** — SQLite + SHA-256 hashed redacted PNG/JSON artifacts.

---

## 4. Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```text
apps/dashboard/      Responsive dark-navy/white web dashboard (EN/HI, SVG waterfall, Proof Replay, native <dialog>)
apps/traplab/        Realistic demo shop (product/cart/checkout) + isolated operator panel (no labels in shop DOM)
apps/extension/      Manifest V3 Chrome extension (opt-in manual page check, local storage)
backend/app/         FastAPI orchestrator, Playwright runner, pure rules, exact money/impact, security, PDF, AI assistant
flows/               Safe declarative JSON journey recipes
tests/               Unit, security, API integration, and T01–T22 blind benchmark harness
docs/                Architecture, demo script, limitations & privacy
data/                Runtime SQLite database & redacted evidence artifacts (gitignored)
```

---

## 5. Setup & Installation

**Prerequisites:** Python 3.11+ (tested on Python 3.14.6, macOS arm64). No API keys or external paid services required.

```bash
# 1. Create virtual environment & install pinned-minimum dependencies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Install local Playwright Chromium browser
.venv/bin/playwright install chromium

# 3. Optional: copy environment configuration
cp .env.example .env

# 4. Start TrapProof 2.0 (serves Dashboard + TrapLab + FastAPI)
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open:
- **Dashboard:** `http://127.0.0.1:8000/dashboard/`
- **TrapLab Demo Shop:** `http://127.0.0.1:8000/traplab/product.html`
- **TrapLab Judge / Operator Controls:** `http://127.0.0.1:8000/traplab/operator.html`
- **API Docs:** `http://127.0.0.1:8000/api/docs`

### Loading the Chrome Extension (Unpacked)
1. Open `chrome://extensions` in Chrome.
2. Enable **Developer mode**.
3. Click **Load unpacked** and select `apps/extension/`.
4. Open `http://127.0.0.1:8000/traplab/product.html`, click the TrapProof extension icon, then click **Check This Page**.

---

## 6. Test & Benchmark Results (Measured)

### Unit, Security & API Tests
```bash
.venv/bin/pytest -v
```
Measured result: **26 passed, 0 failed** (0.90s).

### Independent Blind Playwright Benchmark (T01–T22)
```bash
.venv/bin/python -m tests.benchmark_cases
```
Each case configures an isolated `lab_id` via the operator endpoint and passes **only** the public TrapLab shop URL to the real Playwright Chromium runner (detector never reads expected labels).

- **Cases passed specification:** **22 / 22**
- **Runtime:** **65.34s** (real headless Chromium across isolated contexts)
- **Binary detection metrics (synthetic-only TrapLab fixtures):**
  - True Positives (TP): **7**
  - False Positives (FP): **0**
  - False Negatives (FN): **0**
  - True Negatives (TN, incl. matched expected `INCONCLUSIVE`/`REVIEW`): **12**
  - Review outcomes (`T03`, `T11`): **2**
  - Unexpected Inconclusive: **0**
  - Precision: **100.0%** (`7 / (7 + 0)`)
  - Recall: **100.0%** (`7 / (7 + 0)`)
- **Disclosure:** Synthetic-only validation on TrapLab fixtures. Results are stored in SQLite (`benchmark_reports`) and displayed dynamically in the Dashboard **Benchmark** tab.

---

## 7. Limitations

See [docs/LIMITATIONS_AND_PRIVACY.md](docs/LIMITATIONS_AND_PRIVACY.md).
- Local TrapLab allowlist only in this version; external site verification belongs to P2.
- 5 of 13 dark-pattern categories implemented (P0: 3, P1: 2).
- Real third-party sites with changing layouts require owner-configured selectors; extraction failures become `INCONCLUSIVE`.
- Synthetic benchmark only — does not establish real-world precision/recall across arbitrary e-commerce sites.

---

## 8. Privacy & Security

- Zero password, card, or private account data collection.
- Redacts card/email/phone patterns from captured text and blurs sensitive form inputs if present on screenshots.
- Strict allowlist + SSRF/private-IP/metadata/scheme blocking (`backend/app/security.py`).
- Opaque UUID artifact IDs (`/api/artifacts/{id}`) prevent path traversal.
- Strict CSP (`script-src 'self'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`.
- Full run & artifact deletion from **History**.

---

## 9. Deployment (GitHub + Public Cloud Hosting)

TrapProof 2.0 includes a ready-to-build [Dockerfile](./Dockerfile) (with Python 3.12 + Playwright Chromium pre-installed) and a **Proprietary, All Rights Reserved** [LICENSE](./LICENSE) (**Copyright © 2026 Mayank Manrow**).

### Push to GitHub
```bash
git init
git add .
git commit -m "feat: TrapProof 2.0 consumer protection engine"
git branch -M main
git remote add origin https://github.com/<your-username>/trapproof.git
git push -u origin main
```

### Run / Deploy via Docker (Render, Railway, Fly.io, etc.)
```bash
docker build -t trapproof:2.0 .
docker run -p 8000:8000 trapproof:2.0
```
- When hosting publicly, set `TRAPPROOF_PORT` to the platform's `$PORT`, mount a persistent volume at `/app/data` if you want run history to survive restarts, and set `TRAPPROOF_EXTRA_ALLOWED_ORIGINS` to your public HTTPS origin if serving the dashboard separately.
- **Safety note:** The local TrapLab allowlist remains enforced in default mode so public users cannot use your hosted runner to probe arbitrary external sites or internal IPs.

## 10. Roadmap (P2 / Future)
- Domain ownership verification & accounts/teams for authorized external sites
- Remaining 8 guideline categories (subscription traps, nagging, bait-and-switch, disguised ads, etc.)
- CI/CD release checks, scheduled monitoring, and longitudinal audit history
- Store-owner validation interviews before any paid plans
