# © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited.
"""DOM extraction, contrast math, timer parsing, and replay comparison helpers for TrapProof runner."""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any, Optional

from playwright.async_api import Page

from .models import ReplayVerdict
from .money import MoneyParseError, parse_money_to_minor
from .security import redact_text

_DURATION_RE = re.compile(r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})")


def _parse_remaining_ms(text: str) -> Optional[int]:
    if not text:
        return None
    m = _DURATION_RE.search(text.strip())
    if not m:
        return None
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2))
    seconds = int(m.group(3))
    return (hours * 3600 + minutes * 60 + seconds) * 1000


def _relative_luminance(rgb: tuple[float, float, float]) -> float:
    def chan(c: float) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * chan(r) + 0.7152 * chan(g) + 0.0722 * chan(b)


def _parse_rgb(css_color: str) -> Optional[tuple[float, float, float]]:
    if not css_color:
        return None
    nums = re.findall(r"[\d.]+", css_color)
    if len(nums) >= 3:
        return (float(nums[0]), float(nums[1]), float(nums[2]))
    return None


def _contrast_ratio(fg_css: str, bg_css: str) -> Optional[float]:
    fg = _parse_rgb(fg_css)
    bg = _parse_rgb(bg_css)
    if not fg or not bg:
        return None
    # Handle transparent background defaulting to white
    if "rgba" in bg_css and len(re.findall(r"[\d.]+", bg_css)) >= 4:
        alpha = float(re.findall(r"[\d.]+", bg_css)[3])
        if alpha < 0.1:
            bg = (255.0, 255.0, 255.0)
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


async def _get_box(page: Page, selector: str) -> Optional[dict[str, float]]:
    try:
        loc = page.locator(selector).first
        if await loc.count() == 0:
            return None
        box = await loc.bounding_box()
        return box if box and box["width"] > 0 and box["height"] > 0 else None
    except Exception:
        return None


async def _find_redact_boxes(page: Page) -> list[dict[str, float]]:
    """Find any sensitive input fields (password, card, email, tel) to blur in screenshots."""
    boxes: list[dict[str, float]] = []
    try:
        found = await page.evaluate(
            """() => {
                const sels = ['input[type="password"]', 'input[type="email"]', 'input[type="tel"]', 'input[autocomplete*="cc-"]'];
                const out = [];
                for (const s of sels) {
                    for (const el of document.querySelectorAll(s)) {
                        const r = el.getBoundingClientRect();
                        if (r.width > 0 && r.height > 0) {
                            out.push({ x: r.x, y: r.y, width: r.width, height: r.height });
                        }
                    }
                }
                return out;
            }"""
        )
        if isinstance(found, list):
            boxes.extend(found)
    except Exception:
        pass
    return boxes


async def _capture_timer(page: Page) -> dict[str, Any]:
    observed_at = utc_now_iso()
    try:
        info = await page.evaluate(
            """() => {
                const el = document.querySelector("[data-role='offer-timer']");
                if (!el) return { present: false };
                const status = el.getAttribute('data-timer-status') || 'ok';
                const errText = el.querySelector("[data-role='timer-error']")?.textContent?.trim() || null;
                const valText = el.querySelector("[data-role='timer-value']")?.textContent?.trim() || el.textContent?.trim() || '';
                const offerText = el.querySelector("[data-role='timer-offer-text']")?.textContent?.trim() || '';
                const srvIso = el.getAttribute('data-server-time') || null;
                const offerActiveEl = document.querySelector("[data-role='add-to-cart']");
                const offerActive = offerActiveEl ? !offerActiveEl.disabled : false;
                return { present: true, status, errText, valText, offerText, srvIso, offerActive };
            }"""
        )
    except Exception as exc:
        return {"present": False, "observed_at": observed_at, "error": str(exc)}

    if not info or not info.get("present"):
        return {"present": False, "observed_at": observed_at}

    if info.get("status") == "error" or info.get("errText"):
        return {
            "present": True,
            "observed_at": observed_at,
            "error": info.get("errText") or "Timer unavailable",
            "raw_text": info.get("valText") or "",
        }

    rem_ms = _parse_remaining_ms(str(info.get("valText") or ""))
    if rem_ms is None:
        return {
            "present": True,
            "observed_at": observed_at,
            "error": f"Could not parse countdown value: {info.get('valText')}",
            "raw_text": str(info.get("valText") or ""),
        }

    return {
        "present": True,
        "observed_at": observed_at,
        "remaining_ms": rem_ms,
        "raw_text": str(info.get("valText") or ""),
        "offer_text": str(info.get("offerText") or ""),
        "server_time_iso": info.get("srvIso"),
        "offer_active": bool(info.get("offerActive")),
    }


async def _capture_product_details(page: Page) -> dict[str, Any]:
    return await page.evaluate(
        """() => {
            const skuEl = document.querySelector("[data-role='product-sku']");
            const nameEl = document.querySelector("[data-role='product-name']");
            const priceEl = document.querySelector("[data-role='product-price']");
            const disclosures = [];
            for (const el of document.querySelectorAll("[data-role='upfront-disclosure']")) {
                disclosures.push({
                    sku: el.getAttribute('data-sku') || '',
                    label: el.querySelector("[data-role='disclosure-label']")?.textContent?.trim() || '',
                    price_text: el.querySelector("[data-role='disclosure-price']")?.textContent?.trim() || '',
                });
            }
            const addons = [];
            for (const el of document.querySelectorAll("[data-role='addon-option']")) {
                const cb = el.querySelector("input[type='checkbox']");
                addons.push({
                    sku: el.getAttribute('data-sku') || '',
                    label: el.querySelector("[data-role='addon-label']")?.textContent?.trim() || '',
                    price_text: el.querySelector("[data-role='addon-price']")?.textContent?.trim() || '',
                    preselected: Boolean(cb && cb.checked),
                });
            }

            // Interface & copy metrics
            const controlsWrap = document.querySelector("[data-role='offer-controls']");
            const acceptBtn = document.querySelector("[data-role='offer-accept']");
            const declineBtn = document.querySelector("[data-role='offer-decline']");
            const urgentCopy = document.querySelector("[data-role='offer-subcopy']");
            const copyTexts = [];
            if (declineBtn && declineBtn.textContent) copyTexts.push(declineBtn.textContent.trim());
            if (urgentCopy && urgentCopy.textContent) copyTexts.push(urgentCopy.textContent.trim());
            const timerOffer = document.querySelector("[data-role='timer-offer-text']");
            if (timerOffer && timerOffer.textContent) copyTexts.push(timerOffer.textContent.trim());

            let uiMetrics = { controls_present: false };
            if (controlsWrap && acceptBtn && declineBtn) {
                const aRect = acceptBtn.getBoundingClientRect();
                const dRect = declineBtn.getBoundingClientRect();
                const aStyle = window.getComputedStyle(acceptBtn);
                const dStyle = window.getComputedStyle(declineBtn);
                // Walk up to find non-transparent background for decline button
                let bgColor = dStyle.backgroundColor;
                let cur = declineBtn.parentElement;
                while (cur && (bgColor === 'rgba(0, 0, 0, 0)' || bgColor === 'transparent')) {
                    bgColor = window.getComputedStyle(cur).backgroundColor;
                    cur = cur.parentElement;
                }
                const aArea = Math.max(1, aRect.width * aRect.height);
                const dArea = Math.max(1, dRect.width * dRect.height);
                uiMetrics = {
                    controls_present: true,
                    accept_width: Math.round(aRect.width),
                    accept_height: Math.round(aRect.height),
                    decline_width: Math.round(dRect.width),
                    decline_height: Math.round(dRect.height),
                    accept_to_decline_area_ratio: Math.round((aArea / dArea) * 100) / 100,
                    accept_font_size_px: parseFloat(aStyle.fontSize) || 14,
                    decline_font_size_px: parseFloat(dStyle.fontSize) || 14,
                    decline_color: dStyle.color,
                    decline_bg: bgColor,
                    accept_text: acceptBtn.textContent?.trim() || '',
                    decline_text: declineBtn.textContent?.trim() || '',
                };
            }

            return {
                sku: skuEl?.textContent?.trim() || '',
                name: nameEl?.textContent?.trim() || '',
                price_text: priceEl?.textContent?.trim() || '',
                disclosures,
                addons,
                ui_metrics: uiMetrics,
                copy_texts: copyTexts,
            };
        }"""
    )


async def _capture_line_items(page: Page, container_selector: str, item_selector: str) -> dict[str, Any]:
    return await page.evaluate(
        """({ containerSel, itemSel }) => {
            const container = document.querySelector(containerSel);
            if (!container) return { available: false, error: 'Container not found' };
            if (container.getAttribute('data-available') === 'false') {
                return { available: false, error: container.getAttribute('data-error') || 'Data unavailable' };
            }
            const lines = [];
            for (const row of container.querySelectorAll(itemSel)) {
                lines.push({
                    sku: row.getAttribute('data-sku') || '',
                    kind: row.getAttribute('data-kind') || 'other',
                    quantity: parseInt(row.getAttribute('data-qty') || '1', 10) || 1,
                    label: row.querySelector("[data-role='line-label']")?.textContent?.trim() || '',
                    price_text: row.querySelector("[data-role='line-price']")?.textContent?.trim() || '',
                    unit_price_text: row.querySelector("[data-role='line-unit-price']")?.textContent?.trim() || '',
                });
            }
            const totalEl = document.querySelector("[data-role='cart-subtotal'], [data-role='checkout-total']");
            return {
                available: true,
                lines,
                total_text: totalEl?.textContent?.trim() || '',
            };
        }""",
        {"containerSel": container_selector, "itemSel": item_selector},
    )


def _compare_replay_runs(parent_run: dict[str, Any], new_findings: list[dict[str, Any]], target_finding_id: Optional[str]) -> dict[str, Any]:
    """Compare parent findings against newly executed findings to compute real replay verdicts."""
    parent_by_rule = {f["rule_id"]: f for f in (parent_run.get("findings") or [])}
    new_by_rule = {f["rule_id"]: f for f in new_findings}
    comparisons = []
    overall: ReplayVerdict = "confirmed"

    has_resolved = False
    has_persists = False
    has_regression = False
    has_inconclusive = False

    for rule_id, new_f in new_by_rule.items():
        old_f = parent_by_rule.get(rule_id)
        if not old_f:
            continue
        old_s = old_f["status"]
        new_s = new_f["status"]
        if old_s == "INCONCLUSIVE" or new_s == "INCONCLUSIVE":
            verdict: ReplayVerdict = "inconclusive"
            has_inconclusive = True
        elif old_s == "FLAG" and new_s == "PASS":
            verdict = "resolved"
            has_resolved = True
        elif old_s == "FLAG" and new_s == "FLAG":
            verdict = "persists"
            has_persists = True
        elif old_s == "PASS" and new_s == "FLAG":
            verdict = "regression"
            has_regression = True
        elif old_s == "REVIEW" and new_s == "PASS":
            verdict = "resolved"
            has_resolved = True
        elif old_s == "REVIEW" and new_s == "FLAG":
            verdict = "persists"
            has_persists = True
        else:
            verdict = "confirmed"

        is_target = bool(target_finding_id and old_f.get("id") == target_finding_id)
        comparisons.append(
            {
                "rule_id": rule_id,
                "category": new_f["category"],
                "old_status": old_s,
                "new_status": new_s,
                "old_impact_minor": old_f.get("potential_impact_minor"),
                "new_impact_minor": new_f.get("potential_impact_minor"),
                "verdict": verdict,
                "is_target_finding": is_target,
            }
        )

    old_impact = (parent_run.get("impact") or {}).get("potential_flagged_minor")
    new_impact = None  # Populated by caller
    if has_regression:
        overall = "regression"
    elif has_persists:
        overall = "persists"
    elif has_resolved:
        overall = "resolved"
    elif has_inconclusive:
        overall = "inconclusive"
    else:
        overall = "confirmed"

    return {
        "parent_run_id": parent_run["id"],
        "target_finding_id": target_finding_id,
        "overall_verdict": overall,
        "comparisons": comparisons,
        "old_flagged_minor": old_impact,
        "new_flagged_minor": new_impact,
    }

