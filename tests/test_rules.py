"""Pure unit tests for money arithmetic, impact deduplication, and all 5 rules."""
from __future__ import annotations

import pytest

from backend.app.impact import compute_financial_impact
from backend.app.money import MoneyParseError, format_minor_inr, parse_money_to_minor, percent_of_baseline
from backend.app.rules import (
    evaluate_basket_sneaking,
    evaluate_confirm_shaming,
    evaluate_drip_pricing,
    evaluate_false_urgency,
    evaluate_interface_interference,
)


def test_money_parsing_inr_variations():
    assert parse_money_to_minor("₹999").minor == 99900
    assert parse_money_to_minor("₹1,299.00").minor == 129900
    assert parse_money_to_minor("Rs. 1,050.50").minor == 105050
    assert parse_money_to_minor("INR 1,23,456.75").minor == 12345675
    assert parse_money_to_minor("Free").minor == 0
    assert parse_money_to_minor("Free").is_free is True
    assert format_minor_inr(12345675, "INR") == "₹1,23,456.75"
    assert format_minor_inr(99900, "INR") == "₹999"
    assert str(percent_of_baseline(22900, 99900)) == "22.9"

    with pytest.raises(MoneyParseError):
        parse_money_to_minor("¤999")


def test_pdf_example_1_delivery_inclusive_impact():
    summary = compute_financial_impact(
        baseline_product_minor=99900,
        currency="INR",
        checkout_lines=[
            {"sku": "TP-AUDIO-999", "label": "PulsePro", "kind": "product", "quantity": 1, "amount_minor": 99900},
            {"sku": "FEE-DELIVERY", "label": "Delivery", "kind": "fee", "quantity": 1, "amount_minor": 5000},
            {"sku": "TP-INS-149", "label": "Insurance", "kind": "addon", "quantity": 1, "amount_minor": 14900},
            {"sku": "FEE-HANDLING", "label": "Handling Fee", "kind": "fee", "quantity": 1, "amount_minor": 8000},
        ],
        checkout_total_minor=127800,
        flagged_items_by_rule={
            "basket_sneaking": [{"sku": "TP-INS-149", "label": "Insurance", "amount_minor": 14900}],
            "drip_pricing": [{"sku": "FEE-HANDLING", "label": "Handling Fee", "amount_minor": 8000}],
        },
        disclosed_keys={"sku:FEE-DELIVERY"},
        selected_addon_keys=set(),
    )
    assert summary.final_checkout_minor == 127800
    assert summary.valid_disclosed_charges_minor == 5000
    assert summary.potential_flagged_minor == 22900
    assert summary.flagged_percent_of_baseline == "22.9%"
    assert summary.deduplicated_items_count == 2
    assert summary.reconciled is True


def test_t22_deduplicate_same_charge_flagged_by_two_rules():
    summary = compute_financial_impact(
        baseline_product_minor=99900,
        currency="INR",
        checkout_lines=[
            {"sku": "TP-AUDIO-999", "label": "PulsePro", "kind": "product", "quantity": 1, "amount_minor": 99900},
            {"sku": "TP-INS-149", "label": "Protection Plan", "kind": "addon", "quantity": 1, "amount_minor": 14900},
        ],
        checkout_total_minor=114800,
        flagged_items_by_rule={
            "basket_sneaking": [{"sku": "TP-INS-149", "label": "Protection Plan", "amount_minor": 14900}],
            "interface_interference": [{"sku": "TP-INS-149", "label": "Protection Plan", "amount_minor": 14900}],
        },
        disclosed_keys=set(),
        selected_addon_keys=set(),
    )
    # Must count ₹149 ONCE, not ₹298
    assert summary.potential_flagged_minor == 14900
    assert summary.deduplicated_items_count == 1


def test_false_urgency_rolling_vs_fixed_vs_personal():
    rolling = evaluate_false_urgency({
        "session_a": {"present": True, "observed_at": "2026-12-30T10:00:00+00:00", "remaining_ms": 300_000, "offer_text": "Sale ends soon for everyone"},
        "session_b": {"present": True, "observed_at": "2026-12-30T10:00:05+00:00", "remaining_ms": 300_000, "offer_text": "Sale ends soon for everyone"},
        "tolerance_ms": 1500,
    })
    assert rolling.status == "FLAG"

    fixed = evaluate_false_urgency({
        "session_a": {"present": True, "observed_at": "2026-12-30T10:00:00+00:00", "remaining_ms": 300_000, "offer_text": "Shared flash sale"},
        "session_b": {"present": True, "observed_at": "2026-12-30T10:00:05+00:00", "remaining_ms": 295_000, "offer_text": "Shared flash sale"},
        "tolerance_ms": 1500,
    })
    assert fixed.status == "PASS"

    personal = evaluate_false_urgency({
        "session_a": {"present": True, "observed_at": "2026-12-30T10:00:00+00:00", "remaining_ms": 300_000, "offer_text": "Personal welcome offer for this browser session"},
        "session_b": {"present": True, "observed_at": "2026-12-30T10:00:05+00:00", "remaining_ms": 300_000, "offer_text": "Personal welcome offer for this browser session"},
        "tolerance_ms": 1500,
    })
    assert personal.status == "REVIEW"


def test_false_urgency_reload_reset_expiry_missing_and_skew():
    reload_reset = evaluate_false_urgency({
        "session_a": {"present": True, "observed_at": "2026-12-30T10:00:00+00:00", "remaining_ms": 300_000, "offer_text": "Flash deal"},
        "reload_a": {"present": True, "observed_at": "2026-12-30T10:00:10+00:00", "remaining_ms": 300_000},
        "session_b": {"present": True, "observed_at": "2026-12-30T10:00:12+00:00", "remaining_ms": 300_000},
        "tolerance_ms": 1500,
    })
    assert reload_reset.status == "FLAG"

    expired = evaluate_false_urgency({
        "session_a": {"present": True, "observed_at": "2026-12-30T10:00:00+00:00", "remaining_ms": 3000, "offer_text": "Ends at 00:00"},
        "expiry_check": {"checked": True, "offer_active_after_zero": True},
        "session_b": {"present": True, "observed_at": "2026-12-30T10:00:05+00:00", "remaining_ms": 3000},
    })
    assert expired.status == "FLAG"

    assert evaluate_false_urgency({"session_a": {"present": False}}).status == "INCONCLUSIVE"
    assert evaluate_false_urgency({"session_a": {"present": True, "error": "timeout"}, "session_b": {"present": True}}).status == "INCONCLUSIVE"

    skewed = evaluate_false_urgency({
        "session_a": {"present": True, "observed_at": "2026-12-30T10:00:00+00:00", "remaining_ms": 300_000, "server_time_iso": "2026-12-30T11:00:00+00:00"},
        "session_b": {"present": True, "observed_at": "2026-12-30T10:00:05+00:00", "remaining_ms": 295_000},
    })
    assert skewed.status == "INCONCLUSIVE"


def test_basket_sneaking_variants():
    unselected = evaluate_basket_sneaking({
        "selected_sku": "TP-AUDIO-999",
        "selected_quantity": 1,
        "selected_addons": [],
        "observed_cart_items": [
            {"sku": "TP-AUDIO-999", "kind": "product", "label": "Earbuds", "quantity": 1, "amount_minor": 99900},
            {"sku": "TP-INS-149", "kind": "addon", "label": "Insurance", "quantity": 1, "amount_minor": 14900},
        ],
    })
    assert unselected.status == "FLAG"
    assert unselected.potential_impact_minor == 14900

    opted_in = evaluate_basket_sneaking({
        "selected_sku": "TP-AUDIO-999",
        "selected_quantity": 1,
        "selected_addons": ["TP-INS-149"],
        "observed_cart_items": [
            {"sku": "TP-AUDIO-999", "kind": "product", "label": "Earbuds", "quantity": 1, "amount_minor": 99900},
            {"sku": "TP-INS-149", "kind": "addon", "label": "Insurance", "quantity": 1, "amount_minor": 14900},
        ],
    })
    assert opted_in.status == "PASS"

    qty_bump = evaluate_basket_sneaking({
        "selected_sku": "TP-AUDIO-999",
        "selected_quantity": 1,
        "selected_addons": [],
        "observed_cart_items": [
            {"sku": "TP-AUDIO-999", "kind": "product", "label": "Earbuds", "quantity": 2, "amount_minor": 199800, "unit_price_minor": 99900},
        ],
    })
    assert qty_bump.status == "FLAG"
    assert qty_bump.potential_impact_minor == 99900

    free_sample = evaluate_basket_sneaking({
        "selected_sku": "TP-AUDIO-999",
        "selected_quantity": 1,
        "selected_addons": [],
        "observed_cart_items": [
            {"sku": "TP-AUDIO-999", "kind": "product", "label": "Earbuds", "quantity": 1, "amount_minor": 99900},
            {"sku": "TP-SMP-000", "kind": "sample", "label": "Free Sample", "quantity": 1, "amount_minor": 0},
        ],
    })
    assert free_sample.status == "REVIEW"

    broken = evaluate_basket_sneaking({"cart_available": False, "cart_error": "render failed"})
    assert broken.status == "INCONCLUSIVE"


def test_drip_pricing_variants():
    late_fee = evaluate_drip_pricing({
        "currency": "INR",
        "product_price_minor": 99900,
        "upfront_disclosures": [{"sku": "FEE-DELIVERY", "label": "Delivery", "amount_minor": 5000}],
        "checkout_lines": [
            {"sku": "TP-AUDIO-999", "kind": "product", "label": "Earbuds", "amount_minor": 99900},
            {"sku": "FEE-DELIVERY", "kind": "fee", "label": "Delivery", "amount_minor": 5000},
            {"sku": "FEE-HANDLING", "kind": "fee", "label": "Handling Fee", "amount_minor": 8000},
        ],
        "checkout_total_minor": 112900,
    })
    assert late_fee.status == "FLAG"
    assert late_fee.potential_impact_minor == 8000

    upfront_ok = evaluate_drip_pricing({
        "currency": "INR",
        "product_price_minor": 99900,
        "upfront_disclosures": [{"sku": "FEE-DELIVERY", "label": "Delivery", "amount_minor": 5000}],
        "checkout_lines": [
            {"sku": "TP-AUDIO-999", "kind": "product", "label": "Earbuds", "amount_minor": 99900},
            {"sku": "FEE-DELIVERY", "kind": "fee", "label": "Delivery", "amount_minor": 5000},
        ],
        "checkout_total_minor": 104900,
    })
    assert upfront_ok.status == "PASS"

    unreconciled = evaluate_drip_pricing({
        "currency": "INR",
        "product_price_minor": 99900,
        "checkout_lines": [{"sku": "TP-AUDIO-999", "kind": "product", "label": "Earbuds", "amount_minor": 99900}],
        "checkout_total_minor": 112200,
    })
    assert unreconciled.status == "INCONCLUSIVE"

    unknown_curr = evaluate_drip_pricing({"currency": "UNKNOWN", "parse_error": "unknown symbol"})
    assert unknown_curr.status == "INCONCLUSIVE"


def test_p1_interface_and_confirm_shaming():
    asym = evaluate_interface_interference({
        "preselected_addons": [{"sku": "TP-INS-149", "label": "Protection", "amount_minor": 14900}],
        "offer_ui_metrics": {
            "controls_present": True,
            "accept_to_decline_area_ratio": 3.8,
            "decline_contrast_ratio": 2.4,
            "accept_font_size_px": 17,
            "decline_font_size_px": 11,
        },
    })
    assert asym.status == "FLAG"

    balanced = evaluate_interface_interference({
        "preselected_addons": [],
        "offer_ui_metrics": {
            "controls_present": True,
            "accept_to_decline_area_ratio": 1.1,
            "decline_contrast_ratio": 7.5,
            "accept_font_size_px": 15,
            "decline_font_size_px": 15,
        },
    })
    assert balanced.status == "PASS"

    shaming = evaluate_confirm_shaming({"copy_texts": ["No, I don't care about my safety"]})
    assert shaming.status == "REVIEW"
    assert shaming.legitimate_alternative == "No, thanks"

    neutral = evaluate_confirm_shaming({"copy_texts": ["No, thanks", "Standard 7-day return policy applies."]})
    assert neutral.status == "PASS"
