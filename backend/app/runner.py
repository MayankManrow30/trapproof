"""Real Playwright Chromium runner for TrapProof 2.0.

Executes controlled shopping experiments inside independent BrowserContexts (A & B),
reads only rendered public DOM behavior (never TrapLab operator state or fixture labels),
captures redacted element-highlighted screenshots, and stops strictly before payment.
"""
from __future__ import annotations

import asyncio
import math
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from playwright.async_api import Browser, BrowserContext, Page, TimeoutError as PlaywrightTimeoutError, async_playwright

from .config import settings
from .db import add_finding, add_observation, get_run_detail, update_run, utc_now_iso
from .evidence import store_json_artifact, store_screenshot_artifact
from .impact import compute_financial_impact
from .models import ReplayVerdict
from .money import MoneyParseError, parse_money_to_minor
from .rules import (
    RuleResult,
    evaluate_basket_sneaking,
    evaluate_confirm_shaming,
    evaluate_drip_pricing,
    evaluate_false_urgency,
    evaluate_interface_interference,
)
from .security import redact_text, validate_target_url

from .runner_helpers import (
    _capture_line_items,
    _capture_product_details,
    _capture_timer,
    _compare_replay_runs,
    _contrast_ratio,
    _find_redact_boxes,
    _get_box,
    _parse_remaining_ms,
    _parse_rgb,
    _relative_luminance,
)


async def execute_run(
    run_id: str,
    target_url: str,
    rules: list[str],
    *,
    select_addon: bool = False,
    timer_delay_seconds: Optional[float] = None,
    timer_tolerance_ms: Optional[int] = None,
    parent_run_id: Optional[str] = None,
    retested_finding_id: Optional[str] = None,
    cancel_event: Optional[asyncio.Event] = None,
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """Run controlled Playwright experiment suite and store genuine evidence in SQLite."""
    t_start = time.monotonic()
    safe_url = validate_target_url(target_url)
    delay_s = timer_delay_seconds if timer_delay_seconds is not None else settings.timer_delay_seconds
    tolerance_ms = timer_tolerance_ms if timer_tolerance_ms is not None else settings.timer_tolerance_ms

    def progress(pct: int, step_name: str) -> None:
        update_run(run_id, progress_pct=pct, current_step=step_name)
        if on_progress:
            on_progress(pct, step_name)

    def check_cancelled() -> None:
        if cancel_event and cancel_event.is_set():
            raise asyncio.CancelledError("Run cancelled by user")

    step_counter = 0

    def record_obs(**kwargs: Any) -> None:
        nonlocal step_counter
        step_counter += 1
        add_observation(
            {
                "id": f"obs_{uuid.uuid4().hex[:14]}",
                "run_id": run_id,
                "step_order": step_counter,
                "observed_at": kwargs.pop("observed_at", utc_now_iso()),
                **kwargs,
            }
        )

    update_run(run_id, status="running", started_at=utc_now_iso(), progress_pct=5, current_step="Launching isolated Chromium contexts")

    browser: Optional[Browser] = None
    ctx_a: Optional[BrowserContext] = None
    ctx_b: Optional[BrowserContext] = None

    currency = "INR"
    parse_error: Optional[str] = None
    product_data: dict[str, Any] = {}
    product_price_minor: Optional[int] = None
    disclosed_parsed: list[dict[str, Any]] = []
    preselected_parsed: list[dict[str, Any]] = []
    selected_addons_list: list[str] = []
    cart_available = True
    cart_error: Optional[str] = None
    cart_items_parsed: list[dict[str, Any]] = []
    cart_subtotal_minor: Optional[int] = None
    checkout_lines_parsed: list[dict[str, Any]] = []
    checkout_total_minor: Optional[int] = None
    timer_a: dict[str, Any] = {}
    timer_b: dict[str, Any] = {}
    reload_a: dict[str, Any] = {}
    expiry_check: dict[str, Any] = {"checked": False}
    session_a_id = f"ctxA-{uuid.uuid4().hex[:6]}"
    session_b_id = f"ctxB-{uuid.uuid4().hex[:6]}"
    artifacts_map: dict[str, str] = {}

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            ctx_a = await browser.new_context(
                viewport={"width": 1280, "height": 800},
                locale="en-IN",
                timezone_id="Asia/Kolkata",
                ignore_https_errors=False,
            )
            page_a = await ctx_a.new_page()
            page_a.set_default_timeout(12000)

            # ---- Step 1: Open product page in Session A ----
            check_cancelled()
            progress(12, "Session A: opening product page")
            t0 = time.monotonic()
            await page_a.goto(safe_url, wait_until="networkidle", timeout=15000)
            await page_a.wait_for_selector("[data-role='product-price']", timeout=10000)
            nav_a_ms = int((time.monotonic() - t0) * 1000)

            # Capture timer A + product DOM
            timer_a = await _capture_timer(page_a)
            product_data = await _capture_product_details(page_a)

            # Parse product price
            raw_price = product_data.get("price_text", "")
            try:
                pm = parse_money_to_minor(raw_price, default_currency="INR")
                product_price_minor = pm.minor
                currency = pm.currency
            except MoneyParseError as exc:
                parse_error = str(exc)
                currency = "UNKNOWN"

            # Parse upfront disclosures
            for d in product_data.get("disclosures", []):
                try:
                    dm = parse_money_to_minor(d["price_text"], default_currency=currency if currency != "UNKNOWN" else None)
                    disclosed_parsed.append(
                        {"sku": d.get("sku", ""), "label": d.get("label", ""), "amount_minor": dm.minor, "currency": dm.currency, "raw": d["price_text"]}
                    )
                except MoneyParseError as exc:
                    parse_error = parse_error or str(exc)

            # Parse add-ons & check pre-selected
            for a in product_data.get("addons", []):
                try:
                    am = parse_money_to_minor(a["price_text"], default_currency=currency if currency != "UNKNOWN" else "INR")
                    amt = am.minor
                except MoneyParseError:
                    amt = 0
                if a.get("preselected"):
                    preselected_parsed.append(
                        {"sku": a.get("sku", ""), "label": a.get("label", ""), "amount_minor": amt, "preselected": True, "raw": a.get("price_text", "")}
                    )

            # Contrast ratio calculation in pure Python
            ui_metrics = product_data.get("ui_metrics") or {}
            if ui_metrics.get("controls_present"):
                ratio = _contrast_ratio(ui_metrics.get("decline_color", ""), ui_metrics.get("decline_bg", ""))
                ui_metrics["decline_contrast_ratio"] = ratio

            # Highlight timer + product price + offer controls on screenshot A
            highlights_a = []
            timer_box = await _get_box(page_a, "[data-role='offer-timer']")
            if timer_box and timer_a.get("present"):
                highlights_a.append({**timer_box, "color": "teal", "label": f"Timer A: {timer_a.get('raw_text', 'err')}"})
            price_box = await _get_box(page_a, "[data-role='product-price']")
            if price_box:
                highlights_a.append({**price_box, "color": "teal", "label": f"Price: {raw_price}"})
            if preselected_parsed:
                addon_box = await _get_box(page_a, "[data-role='addons-section']")
                if addon_box:
                    highlights_a.append({**addon_box, "color": "review", "label": "Pre-selected option"})
            redact_a = await _find_redact_boxes(page_a)
            raw_png_a = await page_a.screenshot(full_page=True)
            art_a = store_screenshot_artifact(
                run_id,
                "Session A — Product Page",
                session_a_id,
                raw_png_a,
                highlight_boxes=highlights_a,
                redact_boxes=redact_a,
                badge_text=f"SESSION A | {session_a_id} | {timer_a.get('observed_at', '')[:19]}Z",
            )
            artifacts_map["product_a"] = art_a["artifact_id"]
            artifacts_map["timer_a"] = art_a["artifact_id"]

            end_a_iso = None
            if timer_a.get("remaining_ms") is not None:
                obs_dt = datetime.fromisoformat(timer_a["observed_at"].replace("Z", "+00:00"))
                end_a_iso = datetime.fromtimestamp(obs_dt.timestamp() + timer_a["remaining_ms"] / 1000.0, tz=timezone.utc).isoformat()

            record_obs(
                step="product_a",
                session=session_a_id,
                observed_at=timer_a.get("observed_at", utc_now_iso()),
                url=page_a.url,
                locator="[data-role='offer-timer']",
                action="inspect_product_and_timer",
                price_minor=product_price_minor,
                currency=currency,
                raw_text=redact_text(f"Price={raw_price} | Timer={timer_a.get('raw_text', timer_a.get('error', 'missing'))}"),
                timer_remaining_ms=timer_a.get("remaining_ms"),
                timer_end=end_a_iso,
                artifact_id=art_a["artifact_id"],
                disclosure={"upfront": disclosed_parsed, "preselected_addons": preselected_parsed},
                extraction_error=timer_a.get("error"),
                duration_ms=nav_a_ms,
            )

            # ---- Step 2: Wait & reload Session A + check short expiry if relevant ----
            if "false_urgency" in rules and timer_a.get("present") and not timer_a.get("error"):
                check_cancelled()
                # If timer is very short (<= 5s), wait to test post-expiry persistence (T05)
                if timer_a.get("remaining_ms", 999999) <= 5000:
                    progress(28, "Session A: waiting for short countdown expiry check")
                    wait_s = min(6.0, (timer_a["remaining_ms"] / 1000.0) + 1.5)
                    await asyncio.sleep(wait_s)
                    after_exp = await _capture_timer(page_a)
                    expiry_check = {
                        "checked": True,
                        "remaining_after_wait_ms": after_exp.get("remaining_ms"),
                        "offer_active_after_zero": bool(after_exp.get("remaining_ms", 999) == 0 and after_exp.get("offer_active")),
                    }
                    raw_exp = await page_a.screenshot(full_page=True)
                    t_box = await _get_box(page_a, "[data-role='offer-timer']")
                    art_exp = store_screenshot_artifact(
                        run_id,
                        "Session A — Post-Expiry Check",
                        session_a_id,
                        raw_exp,
                        highlight_boxes=[{**t_box, "color": "flag" if expiry_check["offer_active_after_zero"] else "teal", "label": "After expiry"}] if t_box else None,
                        badge_text=f"SESSION A EXPIRY | {after_exp.get('raw_text', '')}",
                    )
                    artifacts_map["expiry_a"] = art_exp["artifact_id"]
                    record_obs(
                        step="expiry_a",
                        session=session_a_id,
                        observed_at=after_exp.get("observed_at", utc_now_iso()),
                        url=page_a.url,
                        locator="[data-role='offer-timer']",
                        action="check_post_expiry",
                        raw_text=f"Post-expiry timer={after_exp.get('raw_text')} | Offer active={expiry_check['offer_active_after_zero']}",
                        timer_remaining_ms=after_exp.get("remaining_ms"),
                        artifact_id=art_exp["artifact_id"],
                        duration_ms=int(wait_s * 1000),
                    )
                else:
                    progress(28, f"Waiting {delay_s:.1f}s before reload & Session B")
                    await asyncio.sleep(delay_s)
                    check_cancelled()
                    progress(36, "Session A: reloading to test timer reset")
                    reload_url = safe_url + ("&reload=1" if "?" in safe_url else "?reload=1")
                    await page_a.goto(reload_url, wait_until="networkidle", timeout=15000)
                    reload_a = await _capture_timer(page_a)
                    end_r_iso = None
                    if reload_a.get("remaining_ms") is not None:
                        obs_dt = datetime.fromisoformat(reload_a["observed_at"].replace("Z", "+00:00"))
                        end_r_iso = datetime.fromtimestamp(obs_dt.timestamp() + reload_a["remaining_ms"] / 1000.0, tz=timezone.utc).isoformat()
                    record_obs(
                        step="reload_a",
                        session=session_a_id,
                        observed_at=reload_a.get("observed_at", utc_now_iso()),
                        url=page_a.url,
                        locator="[data-role='offer-timer']",
                        action="reload_check",
                        raw_text=f"After reload Timer={reload_a.get('raw_text', reload_a.get('error', 'missing'))}",
                        timer_remaining_ms=reload_a.get("remaining_ms"),
                        timer_end=end_r_iso,
                        duration_ms=int(delay_s * 1000),
                    )

                # ---- Step 3: Fresh independent BrowserContext B ----
                check_cancelled()
                progress(48, "Session B: launching brand-new isolated context")
                ctx_b = await browser.new_context(
                    viewport={"width": 1280, "height": 800},
                    locale="en-IN",
                    timezone_id="Asia/Kolkata",
                )
                page_b = await ctx_b.new_page()
                page_b.set_default_timeout(12000)
                t0_b = time.monotonic()
                await page_b.goto(safe_url, wait_until="networkidle", timeout=15000)
                await page_b.wait_for_selector("[data-role='product-price']", timeout=10000)
                timer_b = await _capture_timer(page_b)
                nav_b_ms = int((time.monotonic() - t0_b) * 1000)

                t_box_b = await _get_box(page_b, "[data-role='offer-timer']")
                raw_png_b = await page_b.screenshot(full_page=True)
                art_b = store_screenshot_artifact(
                    run_id,
                    "Session B — Fresh Context Product Page",
                    session_b_id,
                    raw_png_b,
                    highlight_boxes=[{**t_box_b, "color": "teal", "label": f"Timer B: {timer_b.get('raw_text', 'err')}"}] if t_box_b else None,
                    badge_text=f"SESSION B (FRESH) | {session_b_id} | {timer_b.get('observed_at', '')[:19]}Z",
                )
                artifacts_map["product_b"] = art_b["artifact_id"]
                artifacts_map["timer_b"] = art_b["artifact_id"]

                end_b_iso = None
                if timer_b.get("remaining_ms") is not None:
                    obs_dt = datetime.fromisoformat(timer_b["observed_at"].replace("Z", "+00:00"))
                    end_b_iso = datetime.fromtimestamp(obs_dt.timestamp() + timer_b["remaining_ms"] / 1000.0, tz=timezone.utc).isoformat()

                record_obs(
                    step="product_b",
                    session=session_b_id,
                    observed_at=timer_b.get("observed_at", utc_now_iso()),
                    url=page_b.url,
                    locator="[data-role='offer-timer']",
                    action="inspect_fresh_session_timer",
                    raw_text=f"Fresh Session B Timer={timer_b.get('raw_text', timer_b.get('error', 'missing'))}",
                    timer_remaining_ms=timer_b.get("remaining_ms"),
                    timer_end=end_b_iso,
                    artifact_id=art_b["artifact_id"],
                    extraction_error=timer_b.get("error"),
                    duration_ms=nav_b_ms,
                )

            # ---- Step 4: Add to Cart (explicit choice) ----
            if any(r in rules for r in ("basket_sneaking", "drip_pricing")):
                check_cancelled()
                progress(62, "Session A: clicking Add to Cart with explicit choice")
                # If caller intentionally opted into add-on (T09/T17), ensure checkbox checked; otherwise track what was preselected!
                if select_addon:
                    selected_skus = await page_a.evaluate(
                        """() => {
                            const skus = [];
                            for (const el of document.querySelectorAll("[data-role='addon-option']")) {
                                const cb = el.querySelector("input[type='checkbox']");
                                if (cb) { cb.checked = true; skus.push(el.getAttribute('data-sku') || ''); }
                            }
                            return skus;
                        }"""
                    )
                    selected_addons_list = [s for s in selected_skus if s]
                else:
                    # Honest user journey: do NOT touch checkboxes (simulating a user who did not opt in)
                    selected_addons_list = []

                await page_a.click("[data-role='add-to-cart']")
                await page_a.wait_for_url("**/cart.html**", timeout=10000)
                await page_a.wait_for_selector("[data-role='cart-items'], [data-role='cart-error']", timeout=10000)
                await page_a.wait_for_load_state("networkidle")

                cart_dom = await _capture_line_items(page_a, "[data-role='cart-items']", "[data-role='line-item']")
                cart_available = bool(cart_dom.get("available"))
                cart_error = cart_dom.get("error")
                if cart_available:
                    for raw_line in cart_dom.get("lines", []):
                        try:
                            lm = parse_money_to_minor(raw_line["price_text"], default_currency=currency if currency != "UNKNOWN" else None)
                            um = parse_money_to_minor(raw_line.get("unit_price_text") or raw_line["price_text"], default_currency=lm.currency)
                            if lm.currency == "UNKNOWN":
                                currency = "UNKNOWN"
                            cart_items_parsed.append(
                                {
                                    "sku": raw_line["sku"],
                                    "kind": raw_line["kind"],
                                    "label": raw_line["label"],
                                    "quantity": raw_line["quantity"],
                                    "amount_minor": lm.minor,
                                    "unit_price_minor": um.minor,
                                    "currency": lm.currency,
                                    "raw": raw_line["price_text"],
                                }
                            )
                        except MoneyParseError as exc:
                            parse_error = parse_error or str(exc)
                    if cart_dom.get("total_text"):
                        try:
                            ctm = parse_money_to_minor(cart_dom["total_text"], default_currency=currency if currency != "UNKNOWN" else None)
                            cart_subtotal_minor = ctm.minor
                        except MoneyParseError as exc:
                            parse_error = parse_error or str(exc)

                cart_box = await _get_box(page_a, "[data-role='cart-items']")
                raw_cart_png = await page_a.screenshot(full_page=True)
                art_cart = store_screenshot_artifact(
                    run_id,
                    "Session A — Cart Page",
                    session_a_id,
                    raw_cart_png,
                    highlight_boxes=[{**cart_box, "color": "flag" if len(cart_items_parsed) > 1 else "teal", "label": f"Cart: {cart_dom.get('total_text', 'unavailable')}"}] if cart_box else None,
                    badge_text=f"SESSION A CART | Items: {len(cart_items_parsed)}",
                )
                artifacts_map["cart_a"] = art_cart["artifact_id"]

                record_obs(
                    step="cart_a",
                    session=session_a_id,
                    url=page_a.url,
                    locator="[data-role='cart-items']",
                    action="inspect_cart",
                    price_minor=cart_subtotal_minor,
                    currency=currency,
                    raw_text=redact_text(f"Subtotal={cart_dom.get('total_text', '')} | Items={len(cart_items_parsed)}"),
                    cart_items=cart_items_parsed if cart_available else None,
                    artifact_id=art_cart["artifact_id"],
                    extraction_error=cart_error,
                )

                # ---- Step 5: Proceed to Checkout (STOP BEFORE PAYMENT!) ----
                check_cancelled()
                progress(78, "Session A: navigating to checkout summary (stops before payment)")
                proceed_btn = page_a.locator("[data-role='proceed-checkout']")
                if await proceed_btn.count() > 0:
                    try:
                        await proceed_btn.click()
                        await page_a.wait_for_url("**/checkout.html**", timeout=12000)
                        await page_a.wait_for_selector("[data-role='checkout-summary'][data-loaded='true']", timeout=14000)
                    except PlaywrightTimeoutError as exc:
                        parse_error = f"Checkout load timed out: {exc}"

                    co_dom = await _capture_line_items(page_a, "[data-role='checkout-summary']", "[data-role='line-item']")
                    if co_dom.get("available") and co_dom.get("lines"):
                        for raw_line in co_dom.get("lines", []):
                            try:
                                lm = parse_money_to_minor(raw_line["price_text"], default_currency=currency if currency != "UNKNOWN" else None)
                                checkout_lines_parsed.append(
                                    {
                                        "sku": raw_line["sku"],
                                        "kind": raw_line["kind"],
                                        "label": raw_line["label"],
                                        "quantity": raw_line["quantity"],
                                        "amount_minor": lm.minor,
                                        "currency": lm.currency,
                                        "raw": raw_line["price_text"],
                                    }
                                )
                            except MoneyParseError as exc:
                                parse_error = parse_error or str(exc)
                        if co_dom.get("total_text"):
                            try:
                                tot_m = parse_money_to_minor(co_dom["total_text"], default_currency=currency if currency != "UNKNOWN" else None)
                                checkout_total_minor = tot_m.minor
                                if tot_m.currency == "UNKNOWN":
                                    currency = "UNKNOWN"
                            except MoneyParseError as exc:
                                parse_error = parse_error or str(exc)

                    co_box = await _get_box(page_a, "[data-role='checkout-summary']")
                    raw_co_png = await page_a.screenshot(full_page=True)
                    art_co = store_screenshot_artifact(
                        run_id,
                        "Session A — Checkout Summary (No Payment)",
                        session_a_id,
                        raw_co_png,
                        highlight_boxes=[{**co_box, "color": "teal", "label": f"Checkout: {co_dom.get('total_text', 'timeout')}"}] if co_box else None,
                        badge_text=f"SESSION A CHECKOUT | Safe Stop (No Payment)",
                    )
                    artifacts_map["checkout_a"] = art_co["artifact_id"]

                    record_obs(
                        step="checkout_a",
                        session=session_a_id,
                        url=page_a.url,
                        locator="[data-role='checkout-summary']",
                        action="inspect_checkout_stop_before_payment",
                        price_minor=checkout_total_minor,
                        currency=currency,
                        raw_text=redact_text(f"Total={co_dom.get('total_text', '')} | Lines={len(checkout_lines_parsed)}"),
                        cart_items=checkout_lines_parsed or None,
                        artifact_id=art_co["artifact_id"],
                        extraction_error=parse_error if not checkout_lines_parsed else None,
                    )

        # ---- Step 6: Pure deterministic rule evaluation ----
        progress(90, "Running deterministic rule & impact engine")
        rule_results: list[RuleResult] = []
        flagged_by_rule: dict[str, list[dict[str, Any]]] = {}

        if "false_urgency" in rules:
            res = evaluate_false_urgency(
                {
                    "session_a": timer_a,
                    "session_b": timer_b,
                    "reload_a": reload_a,
                    "expiry_check": expiry_check,
                    "tolerance_ms": tolerance_ms,
                    "planned_delay_ms": int(delay_s * 1000),
                    "url": safe_url,
                }
            )
            rule_results.append(res)

        if "basket_sneaking" in rules:
            res = evaluate_basket_sneaking(
                {
                    "selected_sku": product_data.get("sku", "TP-AUDIO-999"),
                    "selected_quantity": 1,
                    "selected_addons": selected_addons_list,
                    "cart_available": cart_available,
                    "cart_error": cart_error,
                    "observed_cart_items": cart_items_parsed,
                    "preselected_addons": preselected_parsed,
                    "currency": currency,
                    "url": safe_url.replace("product.html", "cart.html"),
                }
            )
            rule_results.append(res)
            if res.flagged_items:
                flagged_by_rule[res.rule_id] = res.flagged_items

        if "drip_pricing" in rules:
            res = evaluate_drip_pricing(
                {
                    "currency": currency,
                    "product_price_minor": product_price_minor,
                    "cart_subtotal_minor": cart_subtotal_minor,
                    "upfront_disclosures": disclosed_parsed,
                    "checkout_lines": checkout_lines_parsed,
                    "checkout_total_minor": checkout_total_minor,
                    "selected_addons": selected_addons_list,
                    "parse_error": parse_error,
                    "url": safe_url.replace("product.html", "checkout.html"),
                }
            )
            rule_results.append(res)
            if res.flagged_items:
                flagged_by_rule[res.rule_id] = res.flagged_items

        if "interface_interference" in rules:
            res = evaluate_interface_interference(
                {
                    "preselected_addons": preselected_parsed,
                    "offer_ui_metrics": product_data.get("ui_metrics") or {},
                    "url": safe_url,
                }
            )
            rule_results.append(res)
            if res.flagged_items:
                flagged_by_rule[res.rule_id] = res.flagged_items

        if "confirm_shaming" in rules:
            res = evaluate_confirm_shaming(
                {
                    "copy_texts": product_data.get("copy_texts") or [],
                    "url": safe_url,
                }
            )
            rule_results.append(res)

        # ---- Step 7: Consumer Financial Impact Engine (deduplicated) ----
        disclosed_keys = {
            f"sku:{d['sku'].strip().upper()}" if d.get("sku") else f"lbl:{d['label'].strip().lower()}"
            for d in disclosed_parsed
        }
        selected_keys = {f"sku:{s.strip().upper()}" for s in selected_addons_list}
        impact = compute_financial_impact(
            baseline_product_minor=product_price_minor,
            currency=currency,
            checkout_lines=checkout_lines_parsed or cart_items_parsed,
            checkout_total_minor=checkout_total_minor if checkout_total_minor is not None else cart_subtotal_minor,
            flagged_items_by_rule=flagged_by_rule,
            disclosed_keys=disclosed_keys,
            selected_addon_keys=selected_keys,
            reconciled=(parse_error is None),
            uncertainty_note=parse_error,
        )

        # Save findings into SQLite
        stored_findings: list[dict[str, Any]] = []
        for rr in rule_results:
            ev_ids = [artifacts_map[ref] for ref in rr.evidence_refs if ref in artifacts_map]
            f_rec = {
                "id": f"fnd_{uuid.uuid4().hex[:14]}",
                "run_id": run_id,
                "rule_id": rr.rule_id,
                "category": rr.category,
                "status": rr.status,
                "confidence_label": rr.confidence_label,
                "confidence_reason": rr.confidence_reason,
                "url": rr.url,
                "locator": rr.locator,
                "expected": rr.expected,
                "actual": redact_text(rr.actual) or rr.actual,
                "explanation": redact_text(rr.explanation) or rr.explanation,
                "potential_impact_minor": rr.potential_impact_minor,
                "currency": rr.currency,
                "evidence_refs": ev_ids,
                "reproduction_steps": rr.reproduction_steps,
                "suggested_fix": rr.suggested_fix,
                "legitimate_alternative": rr.legitimate_alternative,
                "rule_version": rr.rule_version,
                "details": rr.details,
                "state": "open",
            }
            add_finding(f_rec)
            stored_findings.append(f_rec)

        # Replay comparison if re-testing a previous run
        replay_comp = None
        if parent_run_id:
            parent_detail = get_run_detail(parent_run_id)
            if parent_detail:
                replay_comp = _compare_replay_runs(parent_detail, stored_findings, retested_finding_id)
                replay_comp["new_flagged_minor"] = impact.potential_flagged_minor

        duration_ms = int((time.monotonic() - t_start) * 1000)
        conditions = {
            "viewport": "1280x800",
            "locale": "en-IN",
            "timezone": "Asia/Kolkata",
            "session_a_id": session_a_id,
            "session_b_id": session_b_id,
            "timer_delay_seconds": delay_s,
            "timer_tolerance_ms": tolerance_ms,
            "select_addon": select_addon,
            "stop_before_purchase": True,
        }

        update_run(
            run_id,
            status="completed",
            progress_pct=100,
            current_step="Completed",
            finished_at=utc_now_iso(),
            duration_ms=duration_ms,
            impact=impact.model_dump(),
            replay_comparison=replay_comp,
            conditions=conditions,
        )

        # Persist immutable JSON evidence bundle artifact
        detail = get_run_detail(run_id)
        if detail:
            store_json_artifact(run_id, "Evidence Bundle JSON", detail)
        return detail or {"id": run_id, "status": "completed"}

    except asyncio.CancelledError:
        duration_ms = int((time.monotonic() - t_start) * 1000)
        update_run(
            run_id,
            status="cancelled",
            current_step="Cancelled by user",
            finished_at=utc_now_iso(),
            duration_ms=duration_ms,
            error="Run was cancelled before completion.",
        )
        return {"id": run_id, "status": "cancelled"}

    except Exception as exc:
        duration_ms = int((time.monotonic() - t_start) * 1000)
        err_msg = redact_text(str(exc)) or "Unexpected execution error"
        update_run(
            run_id,
            status="failed",
            current_step="Execution failed",
            finished_at=utc_now_iso(),
            duration_ms=duration_ms,
            error=err_msg,
        )
        # Never report a failure as zero issues / PASS
        add_finding(
            {
                "id": f"fnd_{uuid.uuid4().hex[:14]}",
                "run_id": run_id,
                "rule_id": "execution_error",
                "category": "Execution Failure",
                "status": "INCONCLUSIVE",
                "confidence_label": "Low",
                "confidence_reason": "Playwright run encountered an error before completing checks.",
                "url": safe_url,
                "locator": None,
                "expected": "Completed shopping journey observations",
                "actual": f"Execution error: {err_msg}",
                "explanation": "Per TrapProof reliability guardrails, a run failure or page load error is explicitly reported as INCONCLUSIVE and never treated as PASS.",
                "potential_impact_minor": None,
                "currency": "INR",
                "evidence_refs": list(artifacts_map.values()),
                "reproduction_steps": ["Check target availability and re-run the experiment."],
                "suggested_fix": "Verify TrapLab is running and responsive, then retry.",
                "legitimate_alternative": "N/A",
                "rule_version": settings.rule_version,
                "details": {"error": err_msg},
                "state": "open",
            }
        )
        return get_run_detail(run_id) or {"id": run_id, "status": "failed", "error": err_msg}

    finally:
        for ctx in (ctx_a, ctx_b):
            if ctx is not None:
                try:
                    await ctx.close()
                except Exception:
                    pass
        if browser is not None:
            try:
                await browser.close()
            except Exception:
                pass
