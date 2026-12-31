"""Pure Python Consumer Financial Impact Engine.

Computes exact integer minor-unit (paise) breakdowns without binary floating point
and deduplicates line items across multiple triggered rules.
"""
from __future__ import annotations

from typing import Any, Optional

from .models import FinancialImpactSummary, ImpactBreakdownLine
from .money import format_minor_inr, percent_of_baseline


def _canonical_item_key(label: str, sku: str | None, amount_minor: int) -> str:
    norm_sku = (sku or "").strip().upper()
    if norm_sku:
        return f"sku:{norm_sku}"
    norm_lbl = " ".join((label or "").strip().lower().split())
    return f"lbl:{norm_lbl}:{amount_minor}"


def compute_financial_impact(
    *,
    baseline_product_minor: Optional[int],
    currency: str,
    checkout_lines: list[dict[str, Any]],
    checkout_total_minor: Optional[int],
    flagged_items_by_rule: dict[str, list[dict[str, Any]]],
    disclosed_keys: set[str],
    selected_addon_keys: set[str],
    reconciled: bool = True,
    uncertainty_note: Optional[str] = None,
) -> FinancialImpactSummary:
    """Compute transparent, non-double-counted financial impact summary.

    Formula:
      flagged_amount = sum(unique unselected/undisclosed positive line items)
      percent = flagged_amount / initial_product_price * 100  (when baseline > 0)
    """
    if currency == "UNKNOWN" or not currency:
        return FinancialImpactSummary(
            currency="UNKNOWN",
            baseline_product_minor=baseline_product_minor,
            final_checkout_minor=checkout_total_minor,
            reconciled=False,
            uncertainty_note=uncertainty_note or "Unknown currency symbol prevents safe INR arithmetic.",
            denominator_note="Percentage omitted because currency could not be verified.",
        )

    # Map canonical key -> list of rules flagging this exact item
    rule_flags_map: dict[str, list[str]] = {}
    for rule_id, items in flagged_items_by_rule.items():
        for item in items:
            amt = int(item.get("amount_minor", 0))
            if amt <= 0:
                continue
            key = _canonical_item_key(item.get("label", ""), item.get("sku"), amt)
            rule_flags_map.setdefault(key, [])
            if rule_id not in rule_flags_map[key]:
                rule_flags_map[key].append(rule_id)

    lines_out: list[ImpactBreakdownLine] = []
    valid_disclosed_minor = 0
    selected_addons_minor = 0
    unselected_extras_minor = 0
    undisclosed_fees_minor = 0
    dedup_flagged_keys: set[str] = set()
    potential_flagged_minor = 0

    for raw in checkout_lines:
        label = str(raw.get("label", "Item"))
        sku = raw.get("sku")
        kind = str(raw.get("kind", "other"))
        amt = int(raw.get("amount_minor", 0))
        key = _canonical_item_key(label, sku, amt)
        qty = int(raw.get("quantity", 1))
        rules_hitting = rule_flags_map.get(key, [])

        # Handle product line (including potential unconsented quantity bump)
        if kind == "product":
            if baseline_product_minor is not None and amt > baseline_product_minor and qty > 1 and rules_hitting:
                extra_qty_minor = amt - baseline_product_minor
                lines_out.append(
                    ImpactBreakdownLine(
                        key=f"{key}:base",
                        label=f"{label} (×1 selected)",
                        kind="product",
                        amount_minor=baseline_product_minor,
                        currency=currency,
                        classification="baseline",
                        flagged_by=[],
                    )
                )
                extra_key = f"{key}:extra_qty"
                if extra_key not in dedup_flagged_keys and extra_qty_minor > 0:
                    dedup_flagged_keys.add(extra_key)
                    potential_flagged_minor += extra_qty_minor
                    unselected_extras_minor += extra_qty_minor
                lines_out.append(
                    ImpactBreakdownLine(
                        key=extra_key,
                        label=f"{label} (extra ×{qty - 1} unconsented)",
                        kind="unselected_addon",
                        amount_minor=extra_qty_minor,
                        currency=currency,
                        classification="flagged",
                        flagged_by=rules_hitting,
                    )
                )
            else:
                lines_out.append(
                    ImpactBreakdownLine(
                        key=key,
                        label=label,
                        kind="product",
                        amount_minor=amt,
                        currency=currency,
                        classification="baseline",
                        flagged_by=[],
                    )
                )
            continue

        if amt == 0:
            lines_out.append(
                ImpactBreakdownLine(
                    key=key,
                    label=label,
                    kind="free_sample" if kind == "sample" else kind,
                    amount_minor=0,
                    currency=currency,
                    classification="neutral",
                    flagged_by=[],
                )
            )
            continue

        if key in rules_hitting or rules_hitting:
            if key not in dedup_flagged_keys and amt > 0:
                dedup_flagged_keys.add(key)
                potential_flagged_minor += amt
                if kind == "fee":
                    undisclosed_fees_minor += amt
                else:
                    unselected_extras_minor += amt
            lines_out.append(
                ImpactBreakdownLine(
                    key=key,
                    label=label,
                    kind="undisclosed_fee" if kind == "fee" else "unselected_addon",
                    amount_minor=amt,
                    currency=currency,
                    classification="flagged",
                    flagged_by=rules_hitting,
                )
            )
        elif key in disclosed_keys or kind == "fee":
            valid_disclosed_minor += amt
            lines_out.append(
                ImpactBreakdownLine(
                    key=key,
                    label=label,
                    kind="disclosed_tax" if "tax" in label.lower() or "gst" in label.lower() else "disclosed_delivery",
                    amount_minor=amt,
                    currency=currency,
                    classification="legitimate",
                    flagged_by=[],
                )
            )
        elif key in selected_addon_keys:
            selected_addons_minor += amt
            lines_out.append(
                ImpactBreakdownLine(
                    key=key,
                    label=label,
                    kind="selected_addon",
                    amount_minor=amt,
                    currency=currency,
                    classification="legitimate",
                    flagged_by=[],
                )
            )
        else:
            lines_out.append(
                ImpactBreakdownLine(
                    key=key,
                    label=label,
                    kind=kind,
                    amount_minor=amt,
                    currency=currency,
                    classification="legitimate",
                    flagged_by=[],
                )
            )

    # Check reconciliation strictly using integer minor units
    sum_lines = sum(int(r.get("amount_minor", 0)) for r in checkout_lines)
    if checkout_total_minor is not None and sum_lines != checkout_total_minor:
        reconciled = False
        uncertainty_note = (
            f"Checkout line items sum to {format_minor_inr(sum_lines, currency)}, "
            f"but displayed total is {format_minor_inr(checkout_total_minor, currency)}."
        )

    pct = percent_of_baseline(potential_flagged_minor, baseline_product_minor or 0)
    pct_str = f"{pct}%" if pct is not None else None
    denom_note = (
        f"Computed as unique flagged positive line items / initial product price "
        f"({format_minor_inr(baseline_product_minor, currency)})."
        if baseline_product_minor and baseline_product_minor > 0
        else "Percentage unavailable because baseline product price was missing or zero."
    )

    return FinancialImpactSummary(
        currency=currency,
        baseline_product_minor=baseline_product_minor,
        valid_disclosed_charges_minor=valid_disclosed_minor,
        selected_addons_minor=selected_addons_minor,
        unselected_extras_minor=unselected_extras_minor,
        undisclosed_fees_minor=undisclosed_fees_minor,
        final_checkout_minor=checkout_total_minor if checkout_total_minor is not None else sum_lines,
        potential_flagged_minor=potential_flagged_minor,
        flagged_percent_of_baseline=pct_str,
        denominator_note=denom_note,
        deduplicated_items_count=len(dedup_flagged_keys),
        reconciled=reconciled,
        uncertainty_note=uncertainty_note,
        lines=lines_out,
    )
