# ADR 0001: Core Architecture — Independent Playwright Runner, Blind TrapLab & Exact Minor-Unit Money

- **Status:** Accepted
- **Date:** 2026-12-30

## Context
TrapProof 2.0 must produce reproducible, defensible evidence of deceptive shopping behavior (false urgency, basket sneaking, drip pricing) without relying on static text classifiers, unverified AI verdicts, or floating-point rounding bugs.

## Decisions
1. **Independent Playwright runner over Chrome-extension-only:** Fresh isolated `BrowserContext` sessions (A & B) are required to compare rolling vs fixed deadlines cleanly without user cookies or authenticated state. The Manifest V3 extension remains an opt-in P1 companion.
2. **Strict blind separation between TrapLab and engine:** Operator configuration lives in an isolated `traplab_configs` SQLite table. Public shop endpoints and DOM expose zero trap labels; the runner observes only rendered UI behavior.
3. **Integer minor-unit (paise) / `Decimal` money arithmetic:** Eliminates binary floating-point rounding errors and enables exact reconciliation checks (`sum(lines) == total`) and cross-rule deduplication.
4. **Local-only allowlist by default:** Prevents SSRF, private-network probing, and unauthorized external crawling prior to P2 domain ownership verification.
5. **Zero unsafe DOM sinks & strict CSP (`script-src 'self'`):** Prevents DOM XSS from untrusted storefront text.

## Consequences
- Stronger reliability, reproducibility, and security posture (22/22 synthetic benchmark passed).
- External third-party sites remain intentionally blocked until P2 ownership verification is implemented.
