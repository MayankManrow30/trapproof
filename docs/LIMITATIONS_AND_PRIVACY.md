# Limitations, Privacy & Ethics

## What TrapProof 2.0 Does NOT Do
- Does **not** issue legal verdicts or determine statutory compliance.
- Does **not** publish public trust scores or shame merchants.
- Does **not** sell compliance certificates (it is an audit aid for human review).
- Does **not** automatically file consumer complaints or place real purchases.
- Does **not** support arbitrary external site crawling in local mode (restricted to the pre-authorized local TrapLab allowlist until P2 domain ownership verification is added).
- Does **not** claim coverage of all 13 categories in India's 2023 dark-pattern guidelines (implements 3 P0 experiments + 2 P1 checks).

## Privacy & Security Controls
- **Zero credential/payment collection**: TrapLab has no password or card inputs; runner redacts card/email/phone patterns in stored text and blurs any password/email/tel/card inputs if present on screenshots.
- **Target allowlist & SSRF guard**: Rejects arbitrary external URLs, unsafe schemes (`file:`, `javascript:`), credentialed URLs, `operator.html`, path traversal (`..`), and private/link-local/metadata IP ranges (`10.x`, `192.168.x`, `169.254.169.254`).
- **Opaque artifact IDs**: Evidence files are served strictly via `/api/artifacts/{artifact_id}` backed by SQLite lookup and directory containment checks.
- **Local-first deletion**: Users can permanently delete any run and all its artifacts from **History**.
- **Strict CSP & no inline JS**: Responses enforce `Content-Security-Policy: script-src 'self'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`.
- **Untrusted DOM & LLM isolation**: Page copy and optional LLM prompts are treated strictly as untrusted data; AI can never mutate rule status, arithmetic, or stored evidence.

## Known Technical Limitations
- Synthetic validation only: T01–T22 benchmark fixtures run on TrapLab, not live third-party e-commerce sites.
- Layout changes on real websites require owner-configured selectors (declarative JSON flows); missing/changed selectors are reported as `INCONCLUSIVE`, never `PASS`.
- Network jitter or clock skew exceeding documented tolerances produces `INCONCLUSIVE` rather than a false alarm.
- Optional Chrome extension performs single-page opt-in checks; fresh multi-session urgency tests require the Playwright runner.
