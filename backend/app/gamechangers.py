# © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited.
"""TrapProof 2.0 Gamechanger Modules:
- Checkout Trust Grade (A-F / 0-100) derived strictly from measured findings
- CCPA 2023 / NCH Consumer Complaint Draft generator
- PR-Ready GitHub Issue & Patch Markdown exporter
- Price History / Fake Discount analyzer (honest comparison only)
- Opt-in Domain-Only Transparency Leaderboard aggregator
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from .assistant import CODE_FIX_SNIPPETS
from .money import format_minor_inr

_GRADE_BANDS = (
    (90, "A", "Clean checkout"),
    (75, "B", "Minor clues"),
    (55, "C", "Needs review"),
    (35, "D", "Manipulative signals"),
    (0, "F", "High dark-pattern risk"),
)


def parse_price_minor(raw: str | None) -> int | None:
    """Parse an INR display string like '₹1,499.50' into integer paise."""
    if not raw:
        return None
    cleaned = re.sub(r"[^\d.]", "", str(raw).replace(",", ""))
    if not cleaned:
        return None
    try:
        # Handle multiple dots safely by taking only leading decimal
        parts = cleaned.split(".")
        rupees = int(parts[0]) if parts[0] else 0
        paise = 0
        if len(parts) > 1:
            p = (parts[1] + "00")[:2]
            paise = int(p)
        val = rupees * 100 + paise
        return val if val > 0 else None
    except ValueError:
        return None


def canonical_url(url: str) -> str:
    """Strip query/fragment so price history tracks the same product page cleanly."""
    parts = urlsplit(str(url or "").strip())
    if not parts.netloc:
        return str(url or "").strip()[:240]
    path = parts.path.rstrip("/") or "/"
    return f"{parts.scheme or 'https'}://{parts.netloc.lower()}{path}"[:240]


def extract_domain(target: str) -> str:
    """Return ONLY the bare hostname — never full paths, query strings, or user info."""
    raw = str(target or "").strip()
    if not raw:
        return "unknown"
    if "://" in raw:
        host = urlsplit(raw).hostname or ""
    else:
        host = raw.split("/")[0].split("?")[0].split(":")[0]
    host = host.lower().strip()
    if host.startswith("www."):
        host = host[4:]
    return host or "unknown"


def compute_trust_grade(run: dict[str, Any]) -> dict[str, Any]:
    """Compute a deterministic 0-100 Checkout Trust Grade strictly from real data."""
    counts = run.get("finding_counts")
    findings = run.get("findings") or []
    if counts is None:
        counts = {}
        for f in findings:
            st = str(f.get("status") or "").upper()
            counts[st] = counts.get(st, 0) + 1

    flag_n = int(counts.get("FLAG") or 0)
    review_n = int(counts.get("REVIEW") or 0)
    inconc_n = int(counts.get("INCONCLUSIVE") or 0)

    impact = run.get("impact") or {}
    flagged_minor = int(impact.get("potential_flagged_minor") or 0)
    baseline_minor = int(impact.get("baseline_product_minor") or 0)

    flag_penalty = min(65, flag_n * 22)
    review_penalty = min(24, review_n * 9)
    inconc_penalty = min(10, inconc_n * 4)

    fee_penalty = 0
    if flagged_minor > 0 and baseline_minor > 0:
        pct = (flagged_minor * 100.0) / baseline_minor
        fee_penalty = min(20, int(round(pct * 0.8)))
    elif flagged_minor > 0:
        fee_penalty = min(15, max(5, flagged_minor // 5000))

    score = max(0, min(100, 100 - flag_penalty - review_penalty - inconc_penalty - fee_penalty))

    grade, label = "F", "High dark-pattern risk"
    for threshold, g, lbl in _GRADE_BANDS:
        if score >= threshold:
            grade, label = g, lbl
            break

    return {
        "score": score,
        "grade": grade,
        "label": label,
        "breakdown": {
            "base": 100,
            "flag_penalty": flag_penalty,
            "review_penalty": review_penalty,
            "inconclusive_penalty": inconc_penalty,
            "fee_penalty": fee_penalty,
        },
    }


def generate_complaint_draft(run: dict[str, Any]) -> dict[str, Any]:
    """Generate a formal CCPA Dark Patterns Guidelines 2023 / NCH complaint draft."""
    findings = [f for f in (run.get("findings") or []) if f.get("status") in {"FLAG", "REVIEW"}]
    impact = run.get("impact") or {}
    curr = impact.get("currency") or "INR"
    flagged_minor = int(impact.get("potential_flagged_minor") or 0)
    trust = compute_trust_grade(run)
    target = str(run.get("target") or "the inspected shopping page")
    domain = extract_domain(target)
    hashes = [
        f"- {a.get('label', a.get('artifact_id'))}: SHA-256 {a.get('sha256', 'n/a')}"
        for a in (run.get("artifacts") or [])
        if a.get("sha256")
    ]

    lines = [
        "FORMAL CONSUMER GRIEVANCE DRAFT — DARK PATTERNS REPORT",
        "Legal Reference: CCPA Guidelines for Prevention and Regulation of Dark Patterns, 2023 (India)",
        "════════════════════════════════════════════════════════════",
        "",
        "1. INCIDENT DETAILS",
        f"   • Platform / Domain : {domain}",
        f"   • Inspected URL     : {target}",
        f"   • Date / Time (UTC) : {run.get('created_at', 'n/a')}",
        f"   • TrapProof Run ID  : {run.get('id')}",
        f"   • Trust Grade       : {trust['grade']} ({trust['score']}/100) — {trust['label']}",
        "",
        "2. OBSERVED DARK PATTERN(S)",
    ]

    if not findings:
        lines.append("   No FLAG or REVIEW findings were recorded in this run.")
    else:
        for i, f in enumerate(findings, 1):
            amt = int(f.get("potential_impact_minor") or 0)
            amt_txt = f" | Estimated extra impact: {format_minor_inr(amt, f.get('currency') or curr)}" if amt > 0 else ""
            lines.append(
                f"   {i}. [{f.get('status')}] {f.get('category')}{amt_txt}\n"
                f"      - What happened  : {f.get('actual', 'n/a')}\n"
                f"      - Honest standard: {f.get('expected', 'n/a')}\n"
                f"      - Recommended fix: {f.get('suggested_fix', 'n/a')}"
            )

    lines += [
        "",
        "3. FINANCIAL IMPACT",
        f"   • Potential unwanted / undisclosed amount: {format_minor_inr(flagged_minor, curr)}" if flagged_minor > 0 else "   • No quantified extra checkout charge detected in this single snapshot.",
    ]

    if hashes:
        lines += ["", "4. EVIDENCE INTEGRITY (LOCAL REDACTED SCREENSHOTS)", *[f"   {h}" for h in hashes]]
    else:
        lines += ["", "4. EVIDENCE INTEGRITY", "   • Single-page snapshot captured locally. Attach your checkout screenshot when filing."]

    lines += [
        "",
        "5. REQUESTED ACTION",
        "   Please review the checkout interface described above for compliance with the CCPA Dark Patterns",
        "   Guidelines, 2023, and direct corrective action for transparent pricing, explicit opt-in consent,",
        "   and neutral decline wording.",
        "",
        "6. WHERE TO FILE / PUBLISH THIS DRAFT",
        "   • National Consumer Helpline (NCH): https://consumerhelpline.gov.in/",
        "   • NCH Toll-Free / WhatsApp / UMANG: Call 1915 (India) or submit via UMANG app",
        "   • e-Daakhil (Consumer Commission) : https://edaakhil.nic.in/",
        "   • Platform Grievance Officer      : Email the store's Grievance Officer listed in its footer",
        "",
        "Disclaimer: Automated draft generated locally by TrapProof from captured browser observations.",
        "Review and attach your own contact/order details before filing. This is NOT legal advice.",
    ]

    filing_channels = [
        {
            "name": "National Consumer Helpline (NCH)",
            "url": "https://consumerhelpline.gov.in/",
            "desc": "Primary portal to file dark-pattern complaints online in India.",
        },
        {
            "name": "e-Daakhil Consumer Commission",
            "url": "https://edaakhil.nic.in/",
            "desc": "Escalate unresolved grievances or financial loss formally.",
        },
        {
            "name": "Call 1915 / UMANG App",
            "url": "https://web.umang.gov.in/",
            "desc": "Register a quick complaint via India's NCH helpline or UMANG app.",
        },
    ]

    return {
        "run_id": run.get("id"),
        "domain": domain,
        "portal_url": "https://consumerhelpline.gov.in/",
        "citation": "CCPA Guidelines for Prevention and Regulation of Dark Patterns, 2023",
        "draft_text": "\n".join(lines),
        "finding_count": len(findings),
        "filing_channels": filing_channels,
    }


def generate_github_issue(run: dict[str, Any]) -> dict[str, Any]:
    """Generate a PR-ready GitHub Issue Markdown report with HTML fix patches."""
    findings = [f for f in (run.get("findings") or []) if f.get("status") in {"FLAG", "REVIEW"}]
    trust = compute_trust_grade(run)
    domain = extract_domain(str(run.get("target") or ""))
    impact = run.get("impact") or {}
    curr = impact.get("currency") or "INR"
    flagged_minor = int(impact.get("potential_flagged_minor") or 0)

    title = f"[TrapProof] {len(findings)} UX dark-pattern finding(s) on {domain} (Grade {trust['grade']})"
    md = [
        f"## {title}",
        "",
        f"- **Run ID:** `{run.get('id')}`",
        f"- **Target:** `{run.get('target', 'n/a')}`",
        f"- **Trust Grade:** **{trust['grade']}** (`{trust['score']}/100` — {trust['label']})",
        f"- **Flagged Financial Impact:** `{format_minor_inr(flagged_minor, curr)}`",
        f"- **Rules Version:** `v{run.get('rule_version', '2.0.0')}`",
        "",
        "### Observed Findings",
        "",
        "| Status | Pattern | Observed | Suggested Fix |",
        "|---|---|---|---|",
    ]
    for f in findings:
        obs = str(f.get("actual", "")).replace("|", "\\|").replace("\n", " ")
        fix = str(f.get("suggested_fix", "")).replace("|", "\\|").replace("\n", " ")
        md.append(f"| `{f.get('status')}` | **{f.get('category')}** | {obs} | {fix} |")

    if not findings:
        md.append("| `PASS` | None | No flagged dark patterns | Maintain current transparent UX |")

    snippets_added = set()
    patch_lines = []
    for f in findings:
        rid = str(f.get("rule_id") or "")
        snip = CODE_FIX_SNIPPETS.get(rid)
        if snip and rid not in snippets_added:
            snippets_added.add(rid)
            patch_lines += [f"#### {f.get('category')}", "```html", snip, "```", ""]

    if patch_lines:
        md += ["", "### Suggested HTML / UI Patches", "", *patch_lines]

    md += [
        "### Verification Checklist",
        "- [ ] Remove pre-selected paid add-ons / hidden late fees",
        "- [ ] Use neutral decline button wording (e.g., `No, thanks`)",
        "- [ ] Re-run TrapProof **Fix & Verify** to confirm grade improves to **A**",
        "",
        "_Generated by TrapProof 2.0 (All rights reserved — Mayank Manrow). Review before filing._",
    ]

    return {
        "run_id": run.get("id"),
        "title": title,
        "markdown": "\n".join(md),
        "finding_count": len(findings),
    }


def analyze_price_history(
    url: str,
    price_minor: int,
    mrp_minor: int | None,
    previous_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare current observed price & MRP against prior real SQLite observations."""
    if not previous_rows:
        return {
            "url": url,
            "status": "BASELINE",
            "verdict": "First observation saved — revisit this product later to detect fake discounts.",
            "history_count": 1,
            "price_minor": price_minor,
            "mrp_minor": mrp_minor,
        }

    prev_prices = [int(r["price_minor"]) for r in previous_rows if r.get("price_minor")]
    prev_mrps = [int(r["mrp_minor"]) for r in previous_rows if r.get("mrp_minor")]
    min_prev_price = min(prev_prices) if prev_prices else price_minor
    min_prev_mrp = min(prev_mrps) if prev_mrps else None

    if mrp_minor and min_prev_mrp and mrp_minor > min_prev_mrp and price_minor >= min_prev_price:
        return {
            "url": url,
            "status": "FLAG",
            "verdict": f"Inflated strikethrough MRP detected: MRP rose from {format_minor_inr(min_prev_mrp)} to {format_minor_inr(mrp_minor)} while price stayed {format_minor_inr(price_minor)}.",
            "history_count": len(previous_rows) + 1,
            "previous_low_minor": min_prev_price,
            "price_minor": price_minor,
            "mrp_minor": mrp_minor,
        }

    if mrp_minor and mrp_minor > price_minor and price_minor > min_prev_price:
        return {
            "url": url,
            "status": "REVIEW",
            "verdict": f"Claimed discount price ({format_minor_inr(price_minor)}) is higher than a prior recorded selling price ({format_minor_inr(min_prev_price)}).",
            "history_count": len(previous_rows) + 1,
            "previous_low_minor": min_prev_price,
            "price_minor": price_minor,
            "mrp_minor": mrp_minor,
        }

    if price_minor < min_prev_price:
        return {
            "url": url,
            "status": "PASS",
            "verdict": f"Genuine price drop: down from {format_minor_inr(min_prev_price)} to {format_minor_inr(price_minor)}.",
            "history_count": len(previous_rows) + 1,
            "previous_low_minor": min_prev_price,
            "price_minor": price_minor,
            "mrp_minor": mrp_minor,
        }

    return {
        "url": url,
        "status": "PASS",
        "verdict": f"Consistent price observed ({format_minor_inr(price_minor)} vs prior low {format_minor_inr(min_prev_price)}).",
        "history_count": len(previous_rows) + 1,
        "previous_low_minor": min_prev_price,
        "price_minor": price_minor,
        "mrp_minor": mrp_minor,
    }


def build_domain_leaderboard(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate real saved runs strictly by bare hostname (zero full URLs or user info)."""
    buckets: dict[str, dict[str, Any]] = {}
    for r in runs:
        dom = extract_domain(str(r.get("target") or ""))
        trust = compute_trust_grade(r)
        counts = r.get("finding_counts") or {}
        b = buckets.setdefault(
            dom,
            {
                "domain": dom,
                "scans_count": 0,
                "flagged_count": 0,
                "review_count": 0,
                "score_sum": 0,
            },
        )
        b["scans_count"] += 1
        b["flagged_count"] += int(counts.get("FLAG") or 0)
        b["review_count"] += int(counts.get("REVIEW") or 0)
        b["score_sum"] += trust["score"]

    rows = []
    for b in buckets.values():
        avg_score = round(b["score_sum"] / max(1, b["scans_count"]))
        grade = "F"
        for threshold, g, _ in _GRADE_BANDS:
            if avg_score >= threshold:
                grade = g
                break
        rows.append(
            {
                "domain": b["domain"],
                "scans_count": b["scans_count"],
                "flagged_count": b["flagged_count"],
                "review_count": b["review_count"],
                "avg_trust_score": avg_score,
                "avg_grade": grade,
            }
        )

    rows.sort(key=lambda x: (-x["flagged_count"], x["avg_trust_score"], -x["scans_count"]))
    return rows
