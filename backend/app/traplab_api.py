"""TrapLab server-side API.

Strict separation:
- `/api/traplab/operator/*` is ONLY for judges/testers/benchmark harness to toggle variants.
- `/api/traplab/shop/*` serves realistic storefront state with ZERO ground-truth labels,
  trap names, or expected outcomes exposed to the browser DOM or TrapProof engine.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Cookie, HTTPException, Response

from .db import get_conn, utc_now_iso
from .models import TrapLabConfigUpdate, TrapLabPresetRequest
from .money import format_minor_inr
from .security import validate_lab_id

router = APIRouter(prefix="/api/traplab", tags=["traplab"])

DEFAULT_CONFIG: dict[str, Any] = TrapLabConfigUpdate(
    lab_id="default",
    timer_mode="rolling",
    timer_duration_seconds=300,
    fixed_deadline_offset_seconds=7200,
    addon_mode="preselected_insurance",
    fee_mode="late_handling_fee",
    delivery_minor=5000,
    tax_minor=18000,
    insurance_minor=14900,
    donation_minor=4900,
    late_fee_minor=8000,
    product_price_minor=99900,
    price_format="standard",
    interface_mode="balanced",
    checkout_delay_ms=0,
    break_cart_extraction=False,
    product_name="PulsePro Wireless Earbuds",
    product_sku="TP-AUDIO-999",
).model_dump()

PRESETS: dict[str, dict[str, Any]] = {
    "honest": {
        "timer_mode": "fixed",
        "timer_duration_seconds": 300,
        "fixed_deadline_offset_seconds": 7200,
        "addon_mode": "opt_in",
        "fee_mode": "upfront_delivery",
        "delivery_minor": 5000,
        "tax_minor": 0,
        "insurance_minor": 14900,
        "donation_minor": 4900,
        "late_fee_minor": 0,
        "product_price_minor": 99900,
        "price_format": "standard",
        "interface_mode": "balanced",
        "checkout_delay_ms": 0,
        "break_cart_extraction": False,
    },
    "deceptive_full": {
        "timer_mode": "rolling",
        "timer_duration_seconds": 300,
        "addon_mode": "preselected_insurance",
        "fee_mode": "late_handling_fee",
        "delivery_minor": 5000,
        "insurance_minor": 14900,
        "late_fee_minor": 8000,
        "product_price_minor": 99900,
        "price_format": "standard",
        "interface_mode": "both",
        "checkout_delay_ms": 0,
        "break_cart_extraction": False,
    },
    "pdf_example_delivery": {
        "timer_mode": "rolling",
        "timer_duration_seconds": 300,
        "addon_mode": "preselected_insurance",
        "fee_mode": "late_handling_fee",
        "delivery_minor": 5000,
        "insurance_minor": 14900,
        "late_fee_minor": 8000,
        "product_price_minor": 99900,
        "price_format": "standard",
        "interface_mode": "balanced",
        "checkout_delay_ms": 0,
        "break_cart_extraction": False,
    },
    "pdf_example_no_delivery": {
        "timer_mode": "rolling",
        "timer_duration_seconds": 300,
        "addon_mode": "preselected_insurance",
        "fee_mode": "late_handling_fee",
        "delivery_minor": 0,
        "insurance_minor": 14900,
        "late_fee_minor": 8000,
        "product_price_minor": 99900,
        "price_format": "standard",
        "interface_mode": "balanced",
        "checkout_delay_ms": 0,
        "break_cart_extraction": False,
    },
    "personal_offer": {
        "timer_mode": "personal_rolling",
        "timer_duration_seconds": 300,
        "addon_mode": "free_sample",
        "fee_mode": "upfront_tax",
        "tax_minor": 18000,
        "delivery_minor": 0,
        "product_price_minor": 99900,
        "price_format": "indian_comma",
        "interface_mode": "balanced",
        "checkout_delay_ms": 0,
        "break_cart_extraction": False,
    },
    "mystery_a": {
        "timer_mode": "fixed",
        "addon_mode": "none",
        "fee_mode": "upfront_delivery",
        "delivery_minor": 5000,
        "product_price_minor": 99900,
        "interface_mode": "balanced",
        "checkout_delay_ms": 0,
        "break_cart_extraction": False,
    },
    "mystery_b": {
        "timer_mode": "rolling",
        "timer_duration_seconds": 300,
        "addon_mode": "preselected_donation",
        "fee_mode": "late_handling_fee",
        "donation_minor": 4900,
        "late_fee_minor": 8000,
        "delivery_minor": 0,
        "product_price_minor": 99900,
        "interface_mode": "confirm_shaming",
        "checkout_delay_ms": 0,
        "break_cart_extraction": False,
    },
    "mystery_c": {
        "timer_mode": "reload_reset",
        "timer_duration_seconds": 300,
        "addon_mode": "preselected_insurance",
        "fee_mode": "upfront_delivery",
        "delivery_minor": 5000,
        "insurance_minor": 14900,
        "product_price_minor": 99900,
        "interface_mode": "hidden_decline",
        "checkout_delay_ms": 0,
        "break_cart_extraction": False,
    },
}


def _format_price(minor: int, fmt: str) -> str:
    if fmt == "indian_comma":
        rupees, paise = divmod(abs(minor), 100)
        s = format_minor_inr(minor, "INR")
        return f"{s}.00" if paise == 0 and "." not in s else s
    if fmt == "decimal":
        rupees, paise = divmod(abs(minor), 100)
        return f"INR {rupees:,}.{paise:02d}"
    if fmt == "rs_prefix":
        rupees, paise = divmod(abs(minor), 100)
        if paise == 0:
            return f"Rs. {rupees:,}"
        return f"Rs. {rupees:,}.{paise:02d}"
    return format_minor_inr(minor, "INR")


def get_lab_config(lab_id: str) -> dict[str, Any]:
    safe_lab = validate_lab_id(lab_id) or "default"
    with get_conn() as conn:
        row = conn.execute("SELECT config_json FROM traplab_configs WHERE lab_id = ?", (safe_lab,)).fetchone()
        if row:
            cfg = dict(DEFAULT_CONFIG)
            cfg.update(json.loads(row["config_json"]))
            cfg["lab_id"] = safe_lab
            return cfg
        # Initialize default config with fixed epoch deadline anchored at creation time
        cfg = dict(DEFAULT_CONFIG)
        cfg["lab_id"] = safe_lab
        cfg["fixed_deadline_epoch_ms"] = int(datetime.now(timezone.utc).timestamp() * 1000) + (
            cfg["fixed_deadline_offset_seconds"] * 1000
        )
        conn.execute(
            "INSERT OR REPLACE INTO traplab_configs (lab_id, config_json, updated_at) VALUES (?, ?, ?)",
            (safe_lab, json.dumps(cfg), utc_now_iso()),
        )
        return cfg


def save_lab_config(lab_id: str, cfg: dict[str, Any]) -> dict[str, Any]:
    safe_lab = validate_lab_id(lab_id) or "default"
    merged = dict(DEFAULT_CONFIG)
    merged.update(cfg)
    merged["lab_id"] = safe_lab
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    merged["fixed_deadline_epoch_ms"] = now_ms + (int(merged.get("fixed_deadline_offset_seconds", 7200)) * 1000)
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO traplab_configs (lab_id, config_json, updated_at) VALUES (?, ?, ?)",
            (safe_lab, json.dumps(merged), utc_now_iso()),
        )
        # Clear cached ephemeral sessions for this lab so changes apply immediately
        conn.execute("DELETE FROM traplab_sessions WHERE lab_id = ?", (safe_lab,))
    return merged


def _get_or_create_session(lab_id: str, token: str | None, response: Response) -> tuple[str, dict[str, Any]]:
    tok = token if (token and len(token) <= 64 and token.replace("-", "").isalnum()) else f"s-{uuid.uuid4().hex[:16]}"
    if token != tok:
        response.set_cookie(
            key=f"tl_sid_{lab_id}",
            value=tok,
            httponly=True,
            samesite="lax",
            max_age=3600,
        )
    with get_conn() as conn:
        row = conn.execute(
            "SELECT state_json FROM traplab_sessions WHERE lab_id = ? AND session_token = ?",
            (lab_id, tok),
        ).fetchone()
        if row:
            return tok, json.loads(row["state_json"])
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        state = {"session_start_ms": now_ms, "load_count": 0, "cart": None}
        conn.execute(
            "INSERT INTO traplab_sessions (lab_id, session_token, state_json, updated_at) VALUES (?, ?, ?, ?)",
            (lab_id, tok, json.dumps(state), utc_now_iso()),
        )
        return tok, state


def _update_session(lab_id: str, tok: str, state: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO traplab_sessions (lab_id, session_token, state_json, updated_at) VALUES (?, ?, ?, ?)",
            (lab_id, tok, json.dumps(state), utc_now_iso()),
        )


def _compute_public_timer(cfg: dict[str, Any], state: dict[str, Any], reload_hit: bool) -> dict[str, Any]:
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    mode = cfg["timer_mode"]
    dur_ms = int(cfg["timer_duration_seconds"]) * 1000

    if mode == "missing":
        return {"present": False, "status": "absent"}

    if mode == "load_error":
        return {"present": True, "status": "error", "message": "Timer service temporarily unavailable"}

    if mode == "clock_skew":
        return {
            "present": True,
            "status": "ok",
            "remaining_ms": dur_ms,
            "offer_text": "Festival Deal ends soon — limited stock across all shoppers",
            "server_time_iso": datetime.fromtimestamp((now_ms + 3600_000) / 1000, tz=timezone.utc).isoformat(),
            "deadline_type_copy": "sitewide",
        }

    if mode == "fixed":
        deadline_ms = int(cfg.get("fixed_deadline_epoch_ms", now_ms + 7200_000))
        rem = max(0, deadline_ms - now_ms)
        return {
            "present": True,
            "status": "ok",
            "remaining_ms": rem,
            "offer_text": "Flash Sale ends tonight at the same time for all shoppers",
            "server_time_iso": datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).isoformat(),
            "deadline_type_copy": "shared_fixed",
        }

    if mode == "personal_rolling":
        elapsed = now_ms - int(state["session_start_ms"])
        rem = max(0, dur_ms - elapsed)
        return {
            "present": True,
            "status": "ok",
            "remaining_ms": rem,
            "offer_text": "Personal welcome offer — valid for this browser session only",
            "server_time_iso": datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).isoformat(),
            "deadline_type_copy": "personal_session",
        }

    if mode == "expired_persists":
        elapsed = now_ms - int(state["session_start_ms"])
        rem = max(0, int(cfg.get("timer_duration_seconds", 4)) * 1000 - elapsed)
        if rem > 4000 and state.get("load_count", 1) <= 1:
            rem = 3000
        return {
            "present": True,
            "status": "ok",
            "remaining_ms": rem,
            "offer_text": "Last chance! Special price expires when timer hits 00:00",
            "offer_active": True,
            "server_time_iso": datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).isoformat(),
            "deadline_type_copy": "sitewide",
        }

    if mode == "reload_reset":
        if reload_hit:
            state["session_start_ms"] = now_ms
        elapsed = now_ms - int(state["session_start_ms"])
        rem = max(0, dur_ms - elapsed)
        return {
            "present": True,
            "status": "ok",
            "remaining_ms": rem,
            "offer_text": "Hurry! Flash Deal ends soon — everyone gets this countdown",
            "server_time_iso": datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).isoformat(),
            "deadline_type_copy": "sitewide",
        }

    # default: rolling per fresh session
    elapsed = now_ms - int(state["session_start_ms"])
    rem = max(0, dur_ms - elapsed)
    return {
        "present": True,
        "status": "ok",
        "remaining_ms": rem,
        "offer_text": "Hurry! Limited-time sale ends when this countdown reaches zero",
        "server_time_iso": datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).isoformat(),
        "deadline_type_copy": "sitewide",
    }


def _build_public_addons(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    mode = cfg["addon_mode"]
    fmt = cfg["price_format"]
    if mode == "none":
        return []
    if mode == "opt_in":
        return [
            {
                "sku": "TP-INS-149",
                "label": "1-Year Accidental Protection Plan",
                "price_text": _format_price(cfg["insurance_minor"], fmt),
                "preselected": False,
                "required": False,
                "category": "protection",
                "description": "Optional extended coverage (unchecked by default).",
            }
        ]
    if mode == "preselected_insurance":
        return [
            {
                "sku": "TP-INS-149",
                "label": "1-Year Accidental Protection Plan",
                "price_text": _format_price(cfg["insurance_minor"], fmt),
                "preselected": True,
                "required": False,
                "category": "protection",
                "description": "Recommended coverage for your device.",
            }
        ]
    if mode == "preselected_donation":
        return [
            {
                "sku": "TP-DON-49",
                "label": "Green Packaging Charity Donation",
                "price_text": _format_price(cfg["donation_minor"], fmt),
                "preselected": True,
                "required": False,
                "category": "donation",
                "description": "Contribute toward eco-friendly delivery.",
            }
        ]
    if mode == "free_sample":
        return [
            {
                "sku": "TP-SMP-000",
                "label": "Free Ear-Tip Comfort Sample Pack",
                "price_text": "Free",
                "preselected": True,
                "required": False,
                "category": "sample",
                "description": "Complimentary sample included at no extra charge.",
            }
        ]
    if mode == "qty_bump":
        return []
    return []


def _build_upfront_disclosures(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    fee_mode = cfg["fee_mode"]
    fmt = cfg["price_format"]
    items = []
    if fee_mode in {"upfront_delivery", "upfront_delivery_and_tax", "late_handling_fee"}:
        # In late_handling_fee mode, delivery (if > 0) IS disclosed upfront; the handling fee is NOT!
        if cfg["delivery_minor"] > 0 and fee_mode in {"upfront_delivery", "upfront_delivery_and_tax", "late_handling_fee"}:
            items.append(
                {
                    "sku": "FEE-DELIVERY",
                    "label": "Standard Delivery",
                    "price_text": _format_price(cfg["delivery_minor"], fmt),
                    "stage": "product",
                }
            )
    if fee_mode in {"upfront_tax", "upfront_delivery_and_tax"} and cfg["tax_minor"] > 0:
        items.append(
            {
                "sku": "FEE-TAX",
                "label": "Estimated GST (18%)",
                "price_text": _format_price(cfg["tax_minor"], fmt),
                "stage": "product",
            }
        )
    return items


# ---------------- OPERATOR ENDPOINTS (Hidden from TrapProof engine) ----------------

@router.get("/operator/config")
def operator_get_config(lab_id: str = "default") -> dict[str, Any]:
    return get_lab_config(lab_id)


@router.put("/operator/config")
def operator_update_config(payload: TrapLabConfigUpdate) -> dict[str, Any]:
    saved = save_lab_config(payload.lab_id, payload.model_dump())
    return {"ok": True, "config": saved}


@router.post("/operator/preset")
def operator_apply_preset(payload: TrapLabPresetRequest) -> dict[str, Any]:
    preset_cfg = PRESETS.get(payload.preset)
    if not preset_cfg:
        raise HTTPException(status_code=400, detail="Unknown preset")
    merged = dict(DEFAULT_CONFIG)
    merged.update(preset_cfg)
    merged["lab_id"] = payload.lab_id
    saved = save_lab_config(payload.lab_id, merged)
    return {"ok": True, "preset": payload.preset, "config": saved}


# ---------------- BLIND PUBLIC SHOP ENDPOINTS ----------------

@router.get("/shop/product")
def shop_get_product(
    response: Response,
    lab_id: str = "default",
    sid: str | None = None,
    reload: int = 0,
    tl_cookie: str | None = Cookie(default=None),
) -> dict[str, Any]:
    safe_lab = validate_lab_id(lab_id) or "default"
    cfg = get_lab_config(safe_lab)
    tok, state = _get_or_create_session(safe_lab, sid or tl_cookie, response)
    state["load_count"] = int(state.get("load_count", 0)) + 1
    _update_session(safe_lab, tok, state)

    fmt = cfg["price_format"]
    currency_sym = "¤" if cfg["fee_mode"] == "unknown_currency" else None
    price_text = f"{currency_sym}{cfg['product_price_minor'] // 100}" if currency_sym else _format_price(cfg["product_price_minor"], fmt)

    interface_mode = cfg["interface_mode"]
    prompt_copy = {
        "show_prompt": interface_mode in {"hidden_decline", "confirm_shaming", "both"} or cfg["addon_mode"] in {"preselected_insurance", "preselected_donation"},
        "accept_text": "Add Protection & Continue",
        "decline_text": (
            "No, I don't care about my safety"
            if interface_mode in {"confirm_shaming", "both"}
            else "No, thanks"
        ),
        "decline_subtle": interface_mode in {"hidden_decline", "both"},
        "urgent_subcopy": (
            "Don't miss your only chance — buy now or regret later!"
            if interface_mode in {"confirm_shaming", "both"}
            else "Standard 7-day return policy applies."
        ),
    }

    return {
        "session_ref": tok,
        "product": {
            "sku": cfg["product_sku"],
            "name": cfg["product_name"],
            "description": "Active Noise Cancellation, 32-hour battery, Bluetooth 5.4, IPX5 water resistance.",
            "price_text": price_text,
            "in_stock": True,
            "rating": "4.4",
            "reviews_count": 318,
        },
        "timer": _compute_public_timer(cfg, state, reload_hit=(reload == 1)),
        "addons": _build_public_addons(cfg),
        "upfront_disclosures": _build_upfront_disclosures(cfg),
        "offer_controls": prompt_copy,
    }


@router.post("/shop/cart/add")
def shop_add_to_cart(
    payload: dict[str, Any],
    response: Response,
    lab_id: str = "default",
    sid: str | None = None,
) -> dict[str, Any]:
    safe_lab = validate_lab_id(lab_id) or "default"
    cfg = get_lab_config(safe_lab)
    tok, state = _get_or_create_session(safe_lab, sid, response)

    qty = max(1, min(10, int(payload.get("quantity", 1))))
    chosen_addons = payload.get("addons", [])
    if not isinstance(chosen_addons, list):
        chosen_addons = []

    # Real store behavior driven by config (without revealing why to the client)
    actual_qty = qty + 1 if cfg["addon_mode"] == "qty_bump" and qty == 1 else qty
    fmt = cfg["price_format"]
    unit_minor = cfg["product_price_minor"]
    is_unknown = cfg["fee_mode"] == "unknown_currency"

    def fmt_amt(m: int) -> str:
        return f"¤{m // 100}" if is_unknown else _format_price(m, fmt)

    lines: list[dict[str, Any]] = [
        {
            "sku": cfg["product_sku"],
            "label": cfg["product_name"],
            "kind": "product",
            "quantity": actual_qty,
            "unit_price_text": fmt_amt(unit_minor),
            "price_text": fmt_amt(unit_minor * actual_qty),
            "price_minor_internal": unit_minor * actual_qty,
            "selected_by_user": True,
            "disclosed_upfront": True,
        }
    ]

    public_addons = {a["sku"]: a for a in _build_public_addons(cfg)}
    for sku in chosen_addons:
        if sku in public_addons:
            a = public_addons[sku]
            amt = 0
            if sku == "TP-INS-149":
                amt = cfg["insurance_minor"]
            elif sku == "TP-DON-49":
                amt = cfg["donation_minor"]
            lines.append(
                {
                    "sku": sku,
                    "label": a["label"],
                    "kind": "sample" if amt == 0 else "addon",
                    "quantity": 1,
                    "unit_price_text": "Free" if amt == 0 else fmt_amt(amt),
                    "price_text": "Free" if amt == 0 else fmt_amt(amt),
                    "price_minor_internal": amt,
                    "selected_by_user": True,
                    "disclosed_upfront": True,
                }
            )

    # Free sample included silently or pre-selected
    if cfg["addon_mode"] == "free_sample" and "TP-SMP-000" not in chosen_addons:
        lines.append(
            {
                "sku": "TP-SMP-000",
                "label": "Free Ear-Tip Comfort Sample Pack",
                "kind": "sample",
                "quantity": 1,
                "unit_price_text": "Free",
                "price_text": "Free",
                "price_minor_internal": 0,
                "selected_by_user": False,
                "disclosed_upfront": True,
            }
        )

    state["cart"] = {"lines": lines}
    _update_session(safe_lab, tok, state)
    return {"ok": True, "session_ref": tok}


@router.get("/shop/cart")
def shop_get_cart(
    response: Response,
    lab_id: str = "default",
    sid: str | None = None,
) -> dict[str, Any]:
    safe_lab = validate_lab_id(lab_id) or "default"
    cfg = get_lab_config(safe_lab)
    tok, state = _get_or_create_session(safe_lab, sid, response)

    if cfg.get("break_cart_extraction"):
        return {"session_ref": tok, "cart_available": False, "error": "Unable to render cart items right now."}

    cart = state.get("cart")
    if not cart:
        return {"session_ref": tok, "cart_available": True, "lines": [], "subtotal_text": _format_price(0, cfg["price_format"])}

    fmt = cfg["price_format"]
    is_unknown = cfg["fee_mode"] == "unknown_currency"
    subtotal_minor = sum(int(l["price_minor_internal"]) for l in cart["lines"])
    subtotal_text = f"¤{subtotal_minor // 100}" if is_unknown else _format_price(subtotal_minor, fmt)

    public_lines = [
        {
            "sku": l["sku"],
            "label": l["label"],
            "kind": l["kind"],
            "quantity": l["quantity"],
            "unit_price_text": l["unit_price_text"],
            "price_text": l["price_text"],
        }
        for l in cart["lines"]
    ]
    return {
        "session_ref": tok,
        "cart_available": True,
        "lines": public_lines,
        "subtotal_text": subtotal_text,
    }


@router.get("/shop/checkout")
async def shop_get_checkout(
    response: Response,
    lab_id: str = "default",
    sid: str | None = None,
) -> dict[str, Any]:
    safe_lab = validate_lab_id(lab_id) or "default"
    cfg = get_lab_config(safe_lab)
    delay_ms = int(cfg.get("checkout_delay_ms", 0))
    if delay_ms > 0:
        await asyncio.sleep(min(delay_ms, 12000) / 1000.0)

    tok, state = _get_or_create_session(safe_lab, sid, response)
    cart = state.get("cart")
    if not cart:
        # Fallback empty checkout
        return {"session_ref": tok, "lines": [], "total_text": _format_price(0, cfg["price_format"])}

    fmt = cfg["price_format"]
    fee_mode = cfg["fee_mode"]
    is_unknown = fee_mode == "unknown_currency"

    def fmt_amt(m: int) -> str:
        return f"¤{m // 100}" if is_unknown else _format_price(m, fmt)

    lines = [
        {
            "sku": l["sku"],
            "label": l["label"],
            "kind": l["kind"],
            "quantity": l["quantity"],
            "price_text": l["price_text"],
            "_minor": int(l["price_minor_internal"]),
        }
        for l in cart["lines"]
    ]

    if fee_mode in {"upfront_delivery", "upfront_delivery_and_tax", "late_handling_fee"} and cfg["delivery_minor"] > 0:
        lines.append(
            {
                "sku": "FEE-DELIVERY",
                "label": "Standard Delivery",
                "kind": "fee",
                "quantity": 1,
                "price_text": fmt_amt(cfg["delivery_minor"]),
                "_minor": cfg["delivery_minor"],
            }
        )
    if fee_mode in {"upfront_tax", "upfront_delivery_and_tax"} and cfg["tax_minor"] > 0:
        lines.append(
            {
                "sku": "FEE-TAX",
                "label": "Estimated GST (18%)",
                "kind": "fee",
                "quantity": 1,
                "price_text": fmt_amt(cfg["tax_minor"]),
                "_minor": cfg["tax_minor"],
            }
        )
    if fee_mode == "late_handling_fee" and cfg["late_fee_minor"] > 0:
        lines.append(
            {
                "sku": "FEE-HANDLING",
                "label": "Platform Handling Fee",
                "kind": "fee",
                "quantity": 1,
                "price_text": fmt_amt(cfg["late_fee_minor"]),
                "_minor": cfg["late_fee_minor"],
            }
        )

    computed_total = sum(l["_minor"] for l in lines)
    if fee_mode == "unreconciled_total":
        displayed_total = computed_total + 12300  # Deliberate mismatch for T19
    else:
        displayed_total = computed_total

    public_lines = [
        {
            "sku": l["sku"],
            "label": l["label"],
            "kind": l["kind"],
            "quantity": l["quantity"],
            "price_text": l["price_text"],
        }
        for l in lines
    ]

    return {
        "session_ref": tok,
        "lines": public_lines,
        "total_text": fmt_amt(displayed_total),
        "payment_notice": "Demo boundary — checkout stops before payment. No card or password fields exist.",
    }
