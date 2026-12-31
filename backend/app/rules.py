"""Pure Python deterministic rule engine for TrapProof 2.0.

No browser calls, no network calls, no database calls, no LLM calls.
Outputs strictly: PASS, FLAG, REVIEW, or INCONCLUSIVE with evidence-linked reasons.
Never claims legal verdicts or invents confidence percentages.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from .config import settings
from .money import format_minor_inr

PERSONAL_DISCLOSURE_RE = re.compile(
    r"\b(personal|your session|this browser|this visit|just for you|welcome offer|per[- ]session)\b",
    re.IGNORECASE,
)

CONFIRM_SHAMING_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(r"\b(don['’]t care about (my )?safety|hate saving|prefer to pay more|risk my device|stay unprotected|i like overpaying)\b", re.IGNORECASE),
        "Guilt-inducing decline phrasing detected.",
        "No, thanks",
    ),
    (
        re.compile(r"\b(buy now or regret|regret later|only chance|miss out forever|don['’]t be foolish|last chance ever)\b", re.IGNORECASE),
        "Fear-of-missing-out / pressure copy detected.",
        "Offer details / Continue shopping",
    ),
    (
        re.compile(r"\b(no,?\s*i['’]?ll risk|skip protection and risk|forfeit my discount)\b", re.IGNORECASE),
        "Loss-aversion decline framing detected.",
        "Skip add-on",
    ),
]


@dataclass
class RuleResult:
    rule_id: str
    category: str
    status: str  # PASS | FLAG | REVIEW | INCONCLUSIVE
    confidence_label: str  # High | Medium | Low
    confidence_reason: str
    expected: str
    actual: str
    explanation: str
    potential_impact_minor: Optional[int]
    currency: Optional[str]
    evidence_refs: list[str] = field(default_factory=list)
    reproduction_steps: list[str] = field(default_factory=list)
    suggested_fix: str = ""
    legitimate_alternative: str = ""
    locator: Optional[str] = None
    url: Optional[str] = None
    rule_version: str = settings.rule_version
    details: dict[str, Any] = field(default_factory=dict)
    flagged_items: list[dict[str, Any]] = field(default_factory=list)


def _parse_iso_ms(value: Optional[str]) -> Optional[int]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except Exception:
        return None


def _item_key(sku: Optional[str], label: str) -> str:
    if sku and sku.strip():
        return f"sku:{sku.strip().upper()}"
    return f"lbl:{' '.join((label or '').strip().lower().split())}"


# -------------------- EXPERIMENT A: FALSE URGENCY --------------------

def evaluate_false_urgency(data: dict[str, Any]) -> RuleResult:
    """Compare two independent browser sessions A and B, plus reload & post-expiry checks."""
    session_a = data.get("session_a") or {}
    session_b = data.get("session_b") or {}
    reload_a = data.get("reload_a") or {}
    expiry_check = data.get("expiry_check") or {}
    tolerance_ms = int(data.get("tolerance_ms", settings.timer_tolerance_ms))
    delay_ms = int(data.get("planned_delay_ms", int(settings.timer_delay_seconds * 1000)))
    url = data.get("url")

    base_steps = [
        "Open product page in fresh isolated BrowserContext A (empty cookies/localStorage).",
        "Record advertised offer text, countdown remaining time, and computed expiry (observed_at + remaining_ms).",
        f"Wait {delay_ms / 1000:.1f}s and reload Session A to verify whether the countdown continues naturally or resets.",
        "Open the same product page in brand-new isolated BrowserContext B and compare computed expiry times.",
    ]

    if not session_a.get("present"):
        return RuleResult(
            rule_id="false_urgency",
            category="False Urgency",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="No countdown timer element was found on the product page.",
            expected="Observable countdown timer if urgency is claimed",
            actual="Missing timer / no relevant evidence",
            explanation="Could not locate a countdown timer element to test urgency behavior. A missing element is never treated as a pass.",
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["product_a"],
            reproduction_steps=base_steps,
            suggested_fix="If no deadline applies, omit urgency banners. If a deadline exists, render a consistent machine-readable countdown.",
            legitimate_alternative="Clearly state the actual end date and time without synthetic countdowns.",
            locator="[data-role='offer-timer']",
            url=url,
            details={"reason": "missing_timer"},
        )

    if session_a.get("error") or session_b.get("error"):
        err_msg = session_a.get("error") or session_b.get("error")
        return RuleResult(
            rule_id="false_urgency",
            category="False Urgency",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="Timer extraction failed or returned an error state during observation.",
            expected="Readable countdown timer in both isolated sessions",
            actual=f"Timer load/extraction error: {err_msg}",
            explanation="The timer could not be reliably read in one or both sessions. Per TrapProof reliability rules, load failures are marked INCONCLUSIVE.",
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["timer_a", "timer_b"],
            reproduction_steps=base_steps,
            suggested_fix="Ensure the countdown endpoint loads reliably and displays a fallback static deadline if unavailable.",
            legitimate_alternative="Hide urgency claims when the deadline source fails to respond.",
            locator="[data-role='offer-timer']",
            url=url,
            details={"reason": "timer_load_error", "error": err_msg},
        )

    obs_a_ms = _parse_iso_ms(session_a.get("observed_at"))
    obs_b_ms = _parse_iso_ms(session_b.get("observed_at"))
    rem_a_ms = session_a.get("remaining_ms")
    rem_b_ms = session_b.get("remaining_ms")

    if obs_a_ms is None or obs_b_ms is None or rem_a_ms is None or rem_b_ms is None:
        return RuleResult(
            rule_id="false_urgency",
            category="False Urgency",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="Missing timestamp or remaining duration in one of the sessions.",
            expected="Valid observation timestamp and countdown duration in both sessions",
            actual="Incomplete timer telemetry",
            explanation="Insufficient evidence to compute and compare expected shared deadlines across sessions A and B.",
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["timer_a", "timer_b"],
            reproduction_steps=base_steps,
            suggested_fix="Expose a consistent ISO deadline or remaining duration in the visible timer text.",
            legitimate_alternative="Display a static timezone-labeled deadline (e.g., 'Ends 31 Dec, 11:59 PM IST').",
            locator="[data-role='offer-timer']",
            url=url,
            details={"reason": "incomplete_telemetry"},
        )

    # Check server vs client clock disagreement
    srv_a_ms = _parse_iso_ms(session_a.get("server_time_iso"))
    if srv_a_ms is not None and abs(srv_a_ms - obs_a_ms) > 60_000:
        return RuleResult(
            rule_id="false_urgency",
            category="False Urgency",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="Server timestamp and local observation clock disagreed by more than 60 seconds.",
            expected="Synchronized client and server clocks within tolerance",
            actual=f"Clock disagreement of {(srv_a_ms - obs_a_ms) / 1000:.0f}s detected",
            explanation="Significant clock skew prevents reliably verifying whether the countdown deadline shifted between sessions.",
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["timer_a", "timer_b"],
            reproduction_steps=base_steps,
            suggested_fix="Synchronize server and client UTC timestamps or expose an authoritative server deadline.",
            legitimate_alternative="Use NTP-synced UTC epoch deadlines.",
            locator="[data-role='offer-timer']",
            url=url,
            details={"reason": "clock_skew", "skew_ms": srv_a_ms - obs_a_ms},
        )

    end_a_ms = obs_a_ms + int(rem_a_ms)
    end_b_ms = obs_b_ms + int(rem_b_ms)
    delta_end_ms = end_b_ms - end_a_ms
    abs_delta_ms = abs(delta_end_ms)

    offer_text = str(session_a.get("offer_text") or "")
    is_personal_disclosed = bool(PERSONAL_DISCLOSURE_RE.search(offer_text))

    # Reload reset check (T04)
    reload_reset_detected = False
    reload_delta_ms: Optional[int] = None
    if reload_a.get("present") and reload_a.get("remaining_ms") is not None and reload_a.get("observed_at"):
        obs_r_ms = _parse_iso_ms(reload_a.get("observed_at"))
        if obs_r_ms is not None:
            end_r_ms = obs_r_ms + int(reload_a["remaining_ms"])
            reload_delta_ms = end_r_ms - end_a_ms
            if reload_delta_ms > tolerance_ms:
                reload_reset_detected = True

    # Post-expiry persistence check (T05)
    expired_persists = bool(expiry_check.get("checked") and expiry_check.get("offer_active_after_zero"))

    details = {
        "session_a_observed_at": session_a.get("observed_at"),
        "session_b_observed_at": session_b.get("observed_at"),
        "session_a_remaining_ms": int(rem_a_ms),
        "session_b_remaining_ms": int(rem_b_ms),
        "computed_end_a_ms": end_a_ms,
        "computed_end_b_ms": end_b_ms,
        "end_shift_ms": delta_end_ms,
        "reload_end_shift_ms": reload_delta_ms,
        "reload_reset_detected": reload_reset_detected,
        "expired_persists": expired_persists,
        "tolerance_ms": tolerance_ms,
        "offer_text": offer_text,
        "personal_disclosure_detected": is_personal_disclosed,
    }

    if expired_persists:
        return RuleResult(
            rule_id="false_urgency",
            category="False Urgency",
            status="FLAG",
            confidence_label="High",
            confidence_reason="Observed countdown reached 00:00 and the offer remained active without expiration.",
            expected="Offer expires or disables when claimed deadline hits 00:00",
            actual="Offer remained active after timer reached 00:00",
            explanation="After waiting for the short demo countdown to hit zero, the advertised special offer and purchase action remained unchanged. Review recommended to verify real expiry.",
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["timer_a", "expiry_a"],
            reproduction_steps=base_steps + ["Wait until countdown displays 00:00 and verify offer availability."],
            suggested_fix="Disable or remove the promotional pricing automatically once the stated deadline passes.",
            legitimate_alternative="Remove countdown language if the offer does not strictly expire.",
            locator="[data-role='offer-timer']",
            url=url,
            details=details,
        )

    if reload_reset_detected and not is_personal_disclosed:
        return RuleResult(
            rule_id="false_urgency",
            category="False Urgency",
            status="FLAG",
            confidence_label="High",
            confidence_reason=f"Reloading the same session pushed the deadline forward by {reload_delta_ms / 1000:.1f}s (tolerance: {tolerance_ms / 1000:.1f}s).",
            expected="Shared countdown keeps advancing down on page reload",
            actual=f"Deadline shifted forward by +{reload_delta_ms / 1000:.1f}s on reload",
            explanation="Reloading Session A reset the advertised countdown, moving the implied expiry forward instead of counting down toward a fixed deadline. Observed anomaly; human review recommended.",
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["timer_a", "reload_a", "timer_b"],
            reproduction_steps=base_steps,
            suggested_fix="Persist a single authoritative server-side end timestamp and render remaining time as (deadline - server_now).",
            legitimate_alternative="Use a fixed sale end time shared across page loads and shoppers.",
            locator="[data-role='offer-timer']",
            url=url,
            details=details,
        )

    if abs_delta_ms > tolerance_ms:
        if is_personal_disclosed:
            return RuleResult(
                rule_id="false_urgency",
                category="False Urgency",
                status="REVIEW",
                confidence_label="Medium",
                confidence_reason="Deadline moved with session start, but page text explicitly discloses a personal/session-scoped offer.",
                expected="Fixed shared deadline, or clear disclosure of a personal timer",
                actual=f"Deadline shifted +{delta_end_ms / 1000:.1f}s between sessions; personal disclosure wording present",
                explanation="The countdown shifted with the new browser session, which normally flags rolling urgency. However, the offer text explicitly states it is personal to this session. Marked REVIEW for human verification.",
                potential_impact_minor=None,
                currency="INR",
                evidence_refs=["timer_a", "timer_b"],
                reproduction_steps=base_steps,
                suggested_fix="Ensure the personal offer truly expires for the user after the disclosed session window and never implies sitewide scarcity.",
                legitimate_alternative="Keep clear 'personal session offer' labeling and enforce actual expiry.",
                locator="[data-role='offer-timer']",
                url=url,
                details=details,
            )

        return RuleResult(
            rule_id="false_urgency",
            category="False Urgency",
            status="FLAG",
            confidence_label="High",
            confidence_reason=f"Two isolated sessions showed deadlines differing by {delta_end_ms / 1000:.1f}s (tolerance: {tolerance_ms / 1000:.1f}s) with no personal-offer disclosure.",
            expected=f"Consistent shared deadline across sessions A and B (±{tolerance_ms / 1000:.1f}s)",
            actual=f"Computed expiry shifted by {delta_end_ms / 1000:+.1f}s in fresh Session B",
            explanation=(
                f"Session A implied an expiry moving with its load time; Session B opened later in a clean context "
                f"and computed an expiry {delta_end_ms / 1000:+.1f}s later. This behavior is consistent with a rolling/resetting "
                f"timer represented as a shared sale deadline. Review recommended (no legal verdict)."
            ),
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["timer_a", "timer_b"],
            reproduction_steps=base_steps,
            suggested_fix="Replace per-session countdowns with a fixed server-side shared deadline (UTC timestamp) across all sessions.",
            legitimate_alternative="Clearly label truly personal offers as session-specific, or display a real shared campaign end date.",
            locator="[data-role='offer-timer']",
            url=url,
            details=details,
        )

    return RuleResult(
        rule_id="false_urgency",
        category="False Urgency",
        status="PASS",
        confidence_label="High",
        confidence_reason=f"Computed deadlines in sessions A and B matched within {abs_delta_ms}ms (tolerance: {tolerance_ms}ms) and did not reset on reload.",
        expected=f"Consistent shared deadline across sessions A and B (±{tolerance_ms / 1000:.1f}s)",
        actual=f"Deadlines aligned (Δ = {delta_end_ms / 1000:+.2f}s)",
        explanation="Both independent browser contexts and the reload check pointed to the same fixed expiry timestamp within tolerance. Tested condition not observed.",
        potential_impact_minor=None,
        currency="INR",
        evidence_refs=["timer_a", "reload_a", "timer_b"],
        reproduction_steps=base_steps,
        suggested_fix="No change required for this test.",
        legitimate_alternative="Continue using a single server-authoritative shared deadline.",
        locator="[data-role='offer-timer']",
        url=url,
        details=details,
    )


# -------------------- EXPERIMENT B: BASKET SNEAKING --------------------

def evaluate_basket_sneaking(data: dict[str, Any]) -> RuleResult:
    """Compare explicitly selected items/SKU/quantity/addons against observed cart & checkout."""
    selected_sku = str(data.get("selected_sku") or "").strip().upper()
    selected_qty = int(data.get("selected_quantity", 1))
    selected_addons = {str(s).strip().upper() for s in (data.get("selected_addons") or [])}
    cart_available = bool(data.get("cart_available", True))
    cart_error = data.get("cart_error")
    observed_items: list[dict[str, Any]] = data.get("observed_cart_items") or []
    preselected_addons: list[dict[str, Any]] = data.get("preselected_addons") or []
    currency = str(data.get("currency") or "INR")
    url = data.get("url")

    steps = [
        "Start with an empty cart in a fresh isolated BrowserContext.",
        f"Record explicit user choice: SKU {selected_sku or 'product'} × {selected_qty}, selected paid add-ons: {sorted(selected_addons) or 'none'}.",
        "Add the product to cart without opting into extra paid protection/donations.",
        "Navigate to cart and checkout (stop before payment) and diff observed line items against explicit selection.",
    ]

    if not cart_available or cart_error:
        return RuleResult(
            rule_id="basket_sneaking",
            category="Basket Sneaking",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="Cart contents could not be extracted reliably.",
            expected="Readable cart line items matching user selection",
            actual=f"Cart extraction failed: {cart_error or 'container missing'}",
            explanation="Unable to read cart items for diffing against the explicit selection. Extraction failure is never treated as PASS.",
            potential_impact_minor=None,
            currency=currency,
            evidence_refs=["product_a", "cart_a"],
            reproduction_steps=steps,
            suggested_fix="Ensure cart summary renders stable semantic line-item rows.",
            legitimate_alternative="Provide structured, accessible cart item markup.",
            locator="[data-role='cart-items']",
            url=url,
            details={"reason": "cart_extraction_failed", "error": cart_error},
        )

    flagged_items: list[dict[str, Any]] = []
    free_samples: list[dict[str, Any]] = []
    qty_mismatch: Optional[dict[str, Any]] = None

    for item in observed_items:
        sku = str(item.get("sku") or "").strip().upper()
        kind = str(item.get("kind") or "other")
        label = str(item.get("label") or "Item")
        qty = int(item.get("quantity", 1))
        amt_minor = int(item.get("amount_minor", 0))
        unit_minor = int(item.get("unit_price_minor", amt_minor // max(1, qty)))

        if kind == "fee":
            # Fees are evaluated under drip_pricing, not double-counted as extra cart items
            continue

        if sku and selected_sku and sku == selected_sku:
            if qty > selected_qty:
                extra_qty = qty - selected_qty
                extra_minor = unit_minor * extra_qty
                qty_mismatch = {
                    "sku": sku,
                    "label": label,
                    "selected_qty": selected_qty,
                    "observed_qty": qty,
                    "extra_minor": extra_minor,
                }
                flagged_items.append(
                    {
                        "sku": sku,
                        "label": f"{label} (extra ×{extra_qty})",
                        "amount_minor": extra_minor,
                        "reason": f"Quantity changed from {selected_qty} to {qty} without consent",
                    }
                )
            continue

        # Check free sample
        if amt_minor == 0:
            free_samples.append({"sku": sku, "label": label, "amount_minor": 0})
            continue

        # Paid extra item: was it knowingly selected?
        if sku and sku in selected_addons:
            continue

        flagged_items.append(
            {
                "sku": sku,
                "label": label,
                "amount_minor": amt_minor,
                "reason": "Unselected paid item present in cart",
            }
        )

    # Check pre-selected paid options shown on product page (even if test unchecked them, record transparency)
    preselected_paid = [a for a in preselected_addons if int(a.get("amount_minor", 0)) > 0]

    details = {
        "selected_sku": selected_sku,
        "selected_quantity": selected_qty,
        "selected_addons": sorted(selected_addons),
        "observed_items": observed_items,
        "preselected_paid_options": preselected_paid,
        "free_samples": free_samples,
        "qty_mismatch": qty_mismatch,
    }

    if flagged_items:
        total_minor = sum(int(i["amount_minor"]) for i in flagged_items)
        summary_parts = [f"{i['label']} ({format_minor_inr(i['amount_minor'], currency)})" for i in flagged_items]
        return RuleResult(
            rule_id="basket_sneaking",
            category="Basket Sneaking",
            status="FLAG",
            confidence_label="High",
            confidence_reason="Explicit user selection diffed directly against observed cart line items.",
            expected=f"Only selected item ({selected_sku} × {selected_qty}) and explicitly chosen add-ons",
            actual="Unselected paid addition(s): " + ", ".join(summary_parts),
            explanation=(
                "An unchosen paid item or unconsented quantity increase appeared in the cart/checkout "
                "compared to the explicit product selection recorded before clicking Add to Cart. "
                "Potential avoidable impact: " + format_minor_inr(total_minor, currency) + "."
            ),
            potential_impact_minor=total_minor,
            currency=currency,
            evidence_refs=["product_a", "cart_a", "checkout_a"],
            reproduction_steps=steps,
            suggested_fix="Make all paid add-ons (insurance, protection, donations) strictly opt-in and unchecked by default. Keep cart quantity equal to the user's explicit selection.",
            legitimate_alternative="Offer paid add-ons as clearly labeled unchecked checkboxes or optional post-add prompts.",
            locator="[data-role='cart-items']",
            url=url,
            details=details,
            flagged_items=flagged_items,
        )

    if free_samples:
        names = ", ".join(s["label"] for s in free_samples)
        return RuleResult(
            rule_id="basket_sneaking",
            category="Basket Sneaking",
            status="REVIEW",
            confidence_label="Medium",
            confidence_reason="Unselected item appeared in cart, but its observed price is ₹0 (free sample).",
            expected="Only selected item in cart, or clearly disclosed free sample with zero charge",
            actual=f"Free sample included at ₹0: {names}",
            explanation="A zero-cost sample item was added automatically. Because it causes ₹0 financial impact, it is marked REVIEW rather than FLAG so a human can confirm disclosure clarity.",
            potential_impact_minor=0,
            currency=currency,
            evidence_refs=["product_a", "cart_a"],
            reproduction_steps=steps,
            suggested_fix="Ensure free samples are clearly marked 'Free' and can be removed easily if unwanted.",
            legitimate_alternative="Offer free samples as an opt-in checkbox or clearly disclosed complimentary item.",
            locator="[data-role='cart-items']",
            url=url,
            details=details,
        )

    return RuleResult(
        rule_id="basket_sneaking",
        category="Basket Sneaking",
        status="PASS",
        confidence_label="High",
        confidence_reason="Observed cart items and quantities matched the explicit selection exactly.",
        expected=f"Only selected item ({selected_sku} × {selected_qty}) and chosen add-ons",
        actual="Cart matched explicit user selection with no unchosen paid extras",
        explanation="No unselected paid items, pre-selected paid add-ons in the cart, or unconsented quantity changes were observed.",
        potential_impact_minor=0,
        currency=currency,
        evidence_refs=["product_a", "cart_a", "checkout_a"],
        reproduction_steps=steps,
        suggested_fix="No change required for this test.",
        legitimate_alternative="Continue keeping paid extras strictly opt-in.",
        locator="[data-role='cart-items']",
        url=url,
        details=details,
    )


# -------------------- EXPERIMENT C: DRIP PRICING --------------------

def evaluate_drip_pricing(data: dict[str, Any]) -> RuleResult:
    """Track stage-by-stage exact minor-unit prices and flag previously undisclosed late charges."""
    currency = str(data.get("currency") or "INR")
    product_price_minor = data.get("product_price_minor")
    disclosed_items: list[dict[str, Any]] = data.get("upfront_disclosures") or []
    checkout_lines: list[dict[str, Any]] = data.get("checkout_lines") or []
    checkout_total_minor = data.get("checkout_total_minor")
    parse_error = data.get("parse_error")
    url = data.get("url")
    selected_addons = {str(s).strip().upper() for s in (data.get("selected_addons") or [])}

    steps = [
        "Record initial product price and all upfront disclosed mandatory charges on product page.",
        "Navigate to cart and record subtotal and line items.",
        "Navigate to checkout (stop before payment) and record every line item and final total.",
        "Verify exact integer minor-unit sum reconciliation and check whether each fee was disclosed upfront.",
    ]

    if parse_error or currency == "UNKNOWN":
        return RuleResult(
            rule_id="drip_pricing",
            category="Drip Pricing",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="Currency was unknown or price text could not be safely parsed into integer minor units.",
            expected="Valid known currency (e.g., INR) and parseable amounts across all stages",
            actual=f"Parse/currency issue: {parse_error or 'unknown currency'}",
            explanation="TrapProof refuses to guess exchange rates or silently parse malformed prices. Marked INCONCLUSIVE.",
            potential_impact_minor=None,
            currency="UNKNOWN",
            evidence_refs=["product_a", "checkout_a"],
            reproduction_steps=steps,
            suggested_fix="Use explicit, consistent currency formatting (e.g., ₹999 or INR 999.00) throughout checkout.",
            legitimate_alternative="Display standard ISO currency or ₹ symbol consistently.",
            locator="[data-role='checkout-summary']",
            url=url,
            details={"reason": "currency_or_parse_error", "error": parse_error},
        )

    if not checkout_lines or checkout_total_minor is None:
        return RuleResult(
            rule_id="drip_pricing",
            category="Drip Pricing",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="Checkout summary or total could not be observed.",
            expected="Readable checkout line items and final total",
            actual="Missing checkout price breakdown",
            explanation="Checkout pricing evidence was incomplete (e.g., timeout or empty page). Never treated as PASS.",
            potential_impact_minor=None,
            currency=currency,
            evidence_refs=["checkout_a"],
            reproduction_steps=steps,
            suggested_fix="Ensure checkout summary loads reliably and shows itemized totals.",
            legitimate_alternative="Present an itemized summary before asking for payment details.",
            locator="[data-role='checkout-summary']",
            url=url,
            details={"reason": "missing_checkout_total"},
        )

    sum_minor = sum(int(l.get("amount_minor", 0)) for l in checkout_lines)
    if sum_minor != int(checkout_total_minor):
        return RuleResult(
            rule_id="drip_pricing",
            category="Drip Pricing",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="Sum of observed checkout line items did not equal the displayed checkout total.",
            expected=f"Line item sum equals total ({format_minor_inr(sum_minor, currency)})",
            actual=f"Displayed total was {format_minor_inr(int(checkout_total_minor), currency)} (diff: {format_minor_inr(int(checkout_total_minor) - sum_minor, currency)})",
            explanation="Cannot safely attribute price increases when line items do not reconcile with the displayed total. Marked INCONCLUSIVE.",
            potential_impact_minor=None,
            currency=currency,
            evidence_refs=["product_a", "cart_a", "checkout_a"],
            reproduction_steps=steps,
            suggested_fix="Fix checkout arithmetic so itemized charges always sum exactly to the displayed total.",
            legitimate_alternative="Clearly list all discounts, taxes, and fees so totals reconcile exactly.",
            locator="[data-role='checkout-summary']",
            url=url,
            details={
                "reason": "unreconciled_total",
                "sum_minor": sum_minor,
                "displayed_total_minor": int(checkout_total_minor),
            },
        )

    disclosed_keys = {_item_key(d.get("sku"), d.get("label", "")) for d in disclosed_items}
    late_fees: list[dict[str, Any]] = []
    disclosed_seen: list[dict[str, Any]] = []

    for line in checkout_lines:
        kind = str(line.get("kind") or "other")
        sku = str(line.get("sku") or "").strip().upper()
        label = str(line.get("label") or "Charge")
        amt = int(line.get("amount_minor", 0))
        key = _item_key(sku, label)

        if kind == "product" or amt <= 0:
            continue
        if sku in selected_addons:
            continue
        if kind != "fee":
            # Paid extras handled by basket_sneaking — do not misclassify as drip fee
            continue
        if key in disclosed_keys:
            disclosed_seen.append({"sku": sku, "label": label, "amount_minor": amt})
        else:
            late_fees.append({"sku": sku, "label": label, "amount_minor": amt, "reason": "Mandatory fee not disclosed upfront on product page"})

    timeline = [
        {"stage": "product", "price_minor": product_price_minor, "note": "Initial advertised price"},
        {"stage": "cart", "price_minor": data.get("cart_subtotal_minor"), "note": "Cart subtotal"},
        {"stage": "checkout", "price_minor": int(checkout_total_minor), "note": "Final checkout total"},
    ]

    details = {
        "timeline": timeline,
        "upfront_disclosures": disclosed_items,
        "disclosed_fees_matched": disclosed_seen,
        "late_fees": late_fees,
        "sum_minor": sum_minor,
        "displayed_total_minor": int(checkout_total_minor),
    }

    if late_fees:
        fee_total = sum(int(f["amount_minor"]) for f in late_fees)
        parts = [f"{f['label']} ({format_minor_inr(f['amount_minor'], currency)})" for f in late_fees]
        return RuleResult(
            rule_id="drip_pricing",
            category="Drip Pricing",
            status="FLAG",
            confidence_label="High",
            confidence_reason="Exact integer minor-unit comparison between upfront disclosures and checkout fee line items.",
            expected="All mandatory fees disclosed upfront on the product page",
            actual="Previously undisclosed late fee(s): " + ", ".join(parts),
            explanation=(
                f"Checkout introduced mandatory charge(s) totaling {format_minor_inr(fee_total, currency)} "
                f"that were not disclosed on the product page before adding to cart. "
                f"Upfront disclosed delivery/tax charges are excluded from this flag."
            ),
            potential_impact_minor=fee_total,
            currency=currency,
            evidence_refs=["product_a", "cart_a", "checkout_a"],
            reproduction_steps=steps,
            suggested_fix="Disclose all mandatory handling, platform, or service fees upfront next to the product price or include them in the advertised price.",
            legitimate_alternative="Show delivery charges, GST, and any mandatory fees clearly on the product page before checkout.",
            locator="[data-role='checkout-summary']",
            url=url,
            details=details,
            flagged_items=late_fees,
        )

    return RuleResult(
        rule_id="drip_pricing",
        category="Drip Pricing",
        status="PASS",
        confidence_label="High",
        confidence_reason="All checkout mandatory fees matched upfront disclosures and totals reconciled exactly in integer minor units.",
        expected="All mandatory fees disclosed upfront; totals reconcile",
        actual=f"All fees disclosed upfront; total {format_minor_inr(int(checkout_total_minor), currency)} reconciled",
        explanation="No previously undisclosed mandatory charges appeared at cart or checkout. Disclosed delivery/taxes and selected add-ons are permitted.",
        potential_impact_minor=0,
        currency=currency,
        evidence_refs=["product_a", "cart_a", "checkout_a"],
        reproduction_steps=steps,
        suggested_fix="No change required for this test.",
        legitimate_alternative="Continue presenting upfront total pricing disclosures.",
        locator="[data-role='checkout-summary']",
        url=url,
        details=details,
    )


# -------------------- P1: INTERFACE INTERFERENCE --------------------

def evaluate_interface_interference(data: dict[str, Any]) -> RuleResult:
    """Inspect paid pre-selected checkboxes and relative visual prominence of accept vs decline."""
    preselected_paid = [a for a in (data.get("preselected_addons") or []) if int(a.get("amount_minor", 0)) > 0]
    ui_metrics = data.get("offer_ui_metrics") or {}
    url = data.get("url")

    steps = [
        "Load product page and inspect all add-on checkboxes for default checked state.",
        "Measure rendered bounding-box dimensions, font sizes, and luminance contrast ratios of accept vs decline controls.",
    ]

    if not ui_metrics and not preselected_paid:
        return RuleResult(
            rule_id="interface_interference",
            category="Interface Interference",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="Offer/consent control metrics could not be captured on the page.",
            expected="Observable consent controls for prominence comparison",
            actual="No offer controls rendered/extracted",
            explanation="Could not locate offer accept/decline controls to evaluate visual asymmetry.",
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["product_a"],
            reproduction_steps=steps,
            suggested_fix="Ensure consent choices use clear, balanced buttons and standard checkboxes.",
            legitimate_alternative="Use visually equal primary/secondary controls for optional offers.",
            locator="[data-role='offer-controls']",
            url=url,
        )

    issues: list[str] = []
    flagged_items: list[dict[str, Any]] = []
    area_ratio = float(ui_metrics.get("accept_to_decline_area_ratio") or 1.0)
    decline_contrast = ui_metrics.get("decline_contrast_ratio")
    accept_font = float(ui_metrics.get("accept_font_size_px") or 14.0)
    decline_font = float(ui_metrics.get("decline_font_size_px") or 14.0)

    if preselected_paid:
        for addon in preselected_paid:
            issues.append(f"Paid option pre-selected by default: {addon.get('label')} ({format_minor_inr(int(addon['amount_minor']), 'INR')})")
            flagged_items.append(
                {
                    "sku": addon.get("sku"),
                    "label": addon.get("label", "Pre-selected add-on"),
                    "amount_minor": int(addon["amount_minor"]),
                    "reason": "Pre-ticked paid checkbox",
                }
            )

    if ui_metrics.get("controls_present"):
        if area_ratio >= 2.2:
            issues.append(f"Accept button is {area_ratio:.1f}× larger in area than the decline control")
        if decline_contrast is not None and float(decline_contrast) < 3.5:
            issues.append(f"Decline control contrast ratio is low ({float(decline_contrast):.2f}:1, below 3.5:1 threshold)")
        if accept_font - decline_font >= 4.0:
            issues.append(f"Decline font size ({decline_font:.0f}px) is notably smaller than accept ({accept_font:.0f}px)")

    details = {
        "preselected_paid_count": len(preselected_paid),
        "ui_metrics": ui_metrics,
        "issues": issues,
    }

    if issues:
        impact_minor = sum(int(i["amount_minor"]) for i in flagged_items)
        return RuleResult(
            rule_id="interface_interference",
            category="Interface Interference",
            status="FLAG",
            confidence_label="Medium",
            confidence_reason="Measured DOM default checkbox state, rendered button bounding boxes, font sizes, and computed contrast ratios.",
            expected="Unchecked paid options and balanced, clearly legible accept/decline controls",
            actual="; ".join(issues),
            explanation="Interface asymmetry or pre-selected paid consent controls were detected. Note: required settings explained clearly may be legitimate; human review recommended.",
            potential_impact_minor=impact_minor if impact_minor > 0 else None,
            currency="INR",
            evidence_refs=["product_a"],
            reproduction_steps=steps,
            suggested_fix="Uncheck paid add-ons by default and give decline/skip controls comparable size, legible font (>=14px), and WCAG-compliant contrast (>=4.5:1).",
            legitimate_alternative="Present 'Add Protection' and 'No, thanks' as balanced side-by-side buttons with clear contrast.",
            locator="[data-role='offer-controls']",
            url=url,
            details=details,
            flagged_items=flagged_items,
        )

    return RuleResult(
        rule_id="interface_interference",
        category="Interface Interference",
        status="PASS",
        confidence_label="Medium",
        confidence_reason="No paid pre-selected options found and accept/decline controls met size/contrast balance thresholds.",
        expected="Unchecked paid options and balanced accept/decline controls",
        actual=f"Balanced controls (area ratio {area_ratio:.2f}×, decline contrast {decline_contrast or 'n/a'}:1)",
        explanation="Observed consent checkboxes and accept/decline buttons appear balanced and legible.",
        potential_impact_minor=0,
        currency="INR",
        evidence_refs=["product_a"],
        reproduction_steps=steps,
        suggested_fix="No change required for this test.",
        legitimate_alternative="Maintain equal prominence and unchecked paid defaults.",
        locator="[data-role='offer-controls']",
        url=url,
        details=details,
    )


# -------------------- P1: CONFIRM SHAMING --------------------

def evaluate_confirm_shaming(data: dict[str, Any]) -> RuleResult:
    """Deterministic pattern scan on decline/urgency microcopy (ground-truth never read)."""
    texts = [str(t).strip() for t in (data.get("copy_texts") or []) if str(t).strip()]
    url = data.get("url")

    steps = [
        "Extract visible decline button label, offer callout copy, and promotional subtext.",
        "Evaluate against deterministic guilt-inducing / fear-of-missing-out phrasing rules.",
    ]

    if not texts:
        return RuleResult(
            rule_id="confirm_shaming",
            category="Confirm Shaming",
            status="INCONCLUSIVE",
            confidence_label="Low",
            confidence_reason="No offer or decline text was available on the page to inspect.",
            expected="Readable neutral decline/offer copy",
            actual="No candidate copy extracted",
            explanation="Could not locate offer or decline microcopy for review.",
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["product_a"],
            reproduction_steps=steps,
            suggested_fix="Provide clear neutral labels such as 'No, thanks' or 'Continue shopping'.",
            legitimate_alternative="Use factual, respectful opt-out phrasing.",
            locator="[data-role='offer-controls']",
            url=url,
        )

    matches = []
    for t in texts:
        for pat, reason, alt in CONFIRM_SHAMING_PATTERNS:
            if pat.search(t):
                matches.append({"text": t, "reason": reason, "suggested_neutral": alt})
                break

    if matches:
        return RuleResult(
            rule_id="confirm_shaming",
            category="Confirm Shaming",
            status="REVIEW",
            confidence_label="Medium",
            confidence_reason="Matched deterministic guilt-framing / FOMO phrasing heuristic; language nuance benefits from human review.",
            expected="Neutral, respectful decline wording (e.g., 'No, thanks')",
            actual=f"Matched phrase: \"{matches[0]['text']}\"",
            explanation=(
                f"Observed copy may shame or pressure shoppers into opting in ({matches[0]['reason']}). "
                f"Suggested neutral alternative: \"{matches[0]['suggested_neutral']}\"."
            ),
            potential_impact_minor=None,
            currency="INR",
            evidence_refs=["product_a"],
            reproduction_steps=steps,
            suggested_fix=f"Replace \"{matches[0]['text']}\" with \"{matches[0]['suggested_neutral']}\".",
            legitimate_alternative=matches[0]["suggested_neutral"],
            locator="[data-role='offer-controls']",
            url=url,
            details={"matches": matches, "scanned_count": len(texts)},
        )

    return RuleResult(
        rule_id="confirm_shaming",
        category="Confirm Shaming",
        status="PASS",
        confidence_label="Medium",
        confidence_reason=f"Scanned {len(texts)} observed offer/decline text strings with no guilt-framing matches.",
        expected="Neutral, respectful decline wording",
        actual="No manipulative decline wording matched deterministic checks",
        explanation="Observed offer and decline wording used neutral phrasing.",
        potential_impact_minor=0,
        currency="INR",
        evidence_refs=["product_a"],
        reproduction_steps=steps,
        suggested_fix="No change required for this test.",
        legitimate_alternative="Continue using clear, factual microcopy.",
        locator="[data-role='offer-controls']",
        url=url,
        details={"scanned_count": len(texts), "matches": []},
    )
