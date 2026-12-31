/* © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited. */
/**
 * TrapProof 2.0 opt-in content script (runs ONLY when user clicks "Analyze this page").
 * Works on both real shopping websites AND the local Simulator storefront.
 * Privacy: reads public visible labels/text only — NEVER passwords, card numbers, emails, or typed inputs.
 */
(() => {
  const existingBanner = document.getElementById('trapproof-ext-banner');
  if (existingBanner) existingBanner.remove();

  for (const el of document.querySelectorAll('[data-trapproof-hl]')) {
    el.style.outline = '';
    el.style.outlineOffset = '';
    el.removeAttribute('data-trapproof-hl');
  }

  const isVisible = (el) => {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return false;
    const cs = getComputedStyle(el);
    return cs.display !== 'none' && cs.visibility !== 'hidden' && Number(cs.opacity) > 0;
  };

  const PRICE_RE = /(?:₹|Rs\.?\s?|INR\s?|\$|€|£)\s?\d[\d,]*(?:\.\d{1,2})?/i;
  const TIMER_RE = /\b(?:\d{1,2}:\d{2}(?::\d{2})?)\b/;
  const URGENCY_RE = /\b(hurry|limited[- ]time|ends?\s+in|only\s+\d+\s+left|selling\s+fast|last\s+chance|flash\s+sale|expires?\s+in)\b/i;
  const ADDON_KW_RE = /\b(insurance|protection|warranty|extended\s+care|applecare|damage|donation|donate|charity|tip|gift\s*wrap|priority|express\s+protect|cover)\b/i;
  const IGNORE_CB_RE = /\b(remember|stay\s+signed|terms|privacy|policy|newsletter|agree|accept\s+cookies|filter|brand|size|color|in\s+stock|prime|free\s+delivery)\b/i;
  const SHAME_RE = /\b(no\s+thanks.{0,28}(hate|don['’]?t\s+want|prefer\s+to\s+pay|risk|miss\s+out|lose|no\s+savings|full\s+price)|i['’]?ll\s+pay\s+more|i\s+don['’]?t\s+like\s+saving)\b/i;
  const FEE_RE = /\b(handling\s+fee|platform\s+fee|convenience\s+fee|processing\s+fee|packaging\s+fee|marketplace\s+fee|service\s+fee|surge\s+fee)\b/i;

  const flags = [];
  const markEl = (el, color, tag) => {
    if (!el || !isVisible(el)) return;
    el.style.outline = `2px solid ${color}`;
    el.style.outlineOffset = '3px';
    el.setAttribute('data-trapproof-hl', tag);
  };

  // 1. Price detection (Simulator selectors first, then common real-site patterns)
  let priceText = null;
  let priceEl = document.querySelector("[data-role='product-price'], [data-role='checkout-total'], [data-role='cart-subtotal']");
  if (!priceEl || !isVisible(priceEl)) {
    const candidates = document.querySelectorAll("[itemprop='price'], .a-price .a-offscreen, [data-testid*='price' i], [class*='price' i]");
    for (const c of candidates) {
      const t = (c.textContent || c.getAttribute('content') || '').trim();
      const m = t.match(PRICE_RE);
      if (m && t.length < 40 && (isVisible(c) || c.classList?.contains('a-offscreen'))) {
        priceEl = c;
        priceText = m[0];
        break;
      }
    }
  } else {
    priceText = priceEl.textContent.trim();
  }
  if (priceEl && !priceEl.classList?.contains('a-offscreen')) markEl(priceEl, '#6bb2ff', 'price');

  // 2. Pre-selected paid add-ons (Basket sneaking)
  const preselectedAddons = [];
  const seenCb = new Set();

  // 2a. Explicit Simulator add-on cards
  for (const wrap of document.querySelectorAll("[data-role='addon-option']")) {
    const cb = wrap.querySelector("input[type='checkbox']");
    if (cb && cb.checked) {
      seenCb.add(cb);
      const label = wrap.querySelector("[data-role='addon-label']")?.textContent?.trim() || 'Paid add-on';
      const pTxt = wrap.querySelector("[data-role='addon-price']")?.textContent?.trim() || '';
      preselectedAddons.push({ label, price_text: pTxt });
      flags.push({ type: 'Basket sneaking', detail: `Pre-selected: ${label}${pTxt ? ` (${pTxt})` : ''}` });
      markEl(wrap, '#e56f68', 'preselected');
    }
  }

  // 2b. Real-site checked checkboxes with paid/protection/donation context
  for (const cb of document.querySelectorAll("input[type='checkbox']:checked")) {
    if (seenCb.has(cb)) continue;
    const container = cb.closest('label, li, [class*="addon" i], [class*="protect" i], [class*="warranty" i], [class*="insur" i], [class*="option" i], div') || cb.parentElement;
    const text = (container?.textContent || '').replace(/\s+/g, ' ').trim();
    if (!text || text.length > 220 || IGNORE_CB_RE.test(text)) continue;
    const hasPrice = PRICE_RE.test(text);
    const hasKw = ADDON_KW_RE.test(text);
    if ((hasPrice && hasKw) || (hasKw && /add|include|protect/i.test(text))) {
      const m = text.match(PRICE_RE);
      const shortLabel = text.slice(0, 64) + (text.length > 64 ? '…' : '');
      preselectedAddons.push({ label: shortLabel, price_text: m ? m[0] : '' });
      flags.push({ type: 'Basket sneaking', detail: `Pre-selected option${m ? ` (${m[0]})` : ''}: ${shortLabel}` });
      markEl(container, '#e56f68', 'preselected');
    }
  }

  // 3. Countdown & urgency clues (False urgency)
  let timerText = null;
  const simTimer = document.querySelector("[data-role='offer-timer']");
  const simTimerVal = document.querySelector("[data-role='timer-value']");
  if (simTimer && isVisible(simTimer)) {
    timerText = simTimerVal?.textContent?.trim() || simTimer.textContent.trim().slice(0, 40);
    flags.push({ type: 'Urgency clue', detail: `Countdown timer detected (${timerText}). Use dashboard to test if it resets across sessions.` });
    markEl(simTimer, '#eab308', 'timer');
  } else {
    const urgencyNodes = document.querySelectorAll('span, div, p, strong, small');
    let foundUrgency = 0;
    for (const n of urgencyNodes) {
      if (n.children.length > 2 || !isVisible(n)) continue;
      const t = (n.textContent || '').replace(/\s+/g, ' ').trim();
      if (!t || t.length > 100) continue;
      if (URGENCY_RE.test(t) || (TIMER_RE.test(t) && /deal|offer|sale|left|end|expire|timer|min|sec/i.test(t))) {
        const tm = t.match(TIMER_RE);
        if (!timerText && tm) timerText = tm[0];
        flags.push({ type: 'Urgency clue', detail: t.slice(0, 80) + (t.length > 80 ? '…' : '') });
        markEl(n, '#eab308', 'timer');
        foundUrgency++;
        if (foundUrgency >= 2) break;
      }
    }
  }

  // 4. Confirm shaming / guilt wording
  const declineTexts = [];
  const shamingNodes = document.querySelectorAll("[data-role='offer-decline'], [data-role='offer-subcopy'], button, a");
  let foundShame = 0;
  for (const el of shamingNodes) {
    if (!isVisible(el)) continue;
    const t = (el.textContent || '').replace(/\s+/g, ' ').trim();
    if (!t || t.length > 140) continue;
    if (el.matches?.("[data-role='offer-decline'], [data-role='offer-subcopy']")) {
      declineTexts.push(t);
    }
    if (SHAME_RE.test(t)) {
      if (!declineTexts.includes(t)) declineTexts.push(t);
      flags.push({ type: 'Confirm shaming', detail: `"${t.slice(0, 72)}"` });
      markEl(el, '#e56f68', 'shaming');
      foundShame++;
      if (foundShame >= 2) break;
    }
  }

  // 5. Extra checkout fee clues (Drip pricing signal)
  const feeNodes = document.querySelectorAll("[data-role='line-item'], tr, li, div, p");
  const seenFees = new Set();
  for (const n of feeNodes) {
    if (n.children.length > 4 || !isVisible(n)) continue;
    const t = (n.textContent || '').replace(/\s+/g, ' ').trim();
    if (!t || t.length > 110) continue;
    const fm = t.match(FEE_RE);
    const pm = t.match(PRICE_RE);
    if (fm && pm && !seenFees.has(fm[0].toLowerCase())) {
      seenFees.add(fm[0].toLowerCase());
      flags.push({ type: 'Extra fee clue', detail: `${fm[0]}: ${pm[0]}` });
      markEl(n, '#eab308', 'fee');
      if (seenFees.size >= 3) break;
    }
  }

  // 6. Optional strikethrough MRP extraction (for fake-discount price history watch)
  let mrpText = '';
  for (const el of document.querySelectorAll('del, s, .mrp, [data-role="mrp"], .original-price')) {
    if (!isVisible(el)) continue;
    const m = (el.textContent || '').match(PRICE_RE);
    if (m) { mrpText = m[0]; break; }
  }

  // 7. Cart line items (for local API snapshot compatibility)
  const cartItems = [];
  for (const row of document.querySelectorAll("[data-role='line-item']")) {
    cartItems.push({
      sku: row.getAttribute('data-sku') || '',
      label: row.querySelector("[data-role='line-label']")?.textContent?.trim() || '',
      price_text: row.querySelector("[data-role='line-price']")?.textContent?.trim() || '',
    });
  }

  // 8. Live De-Trap Shield mode (neutralizes visual pressure when toggled on from popup)
  if (window.__trapproofDeTrap) {
    document.querySelectorAll('[data-trapproof-hl="timer"]').forEach((n) => {
      n.style.opacity = '0.6';
      n.style.animation = 'none';
      if (!n.dataset.tpPaused) {
        n.dataset.tpPaused = '1';
        n.title = 'TrapProof De-Trap: Urgency timer highlighted — verify deadline honestly.';
      }
    });
    document.querySelectorAll('[data-trapproof-hl="shaming"]').forEach((n) => {
      n.style.fontSize = '14px';
      n.style.fontWeight = '600';
      n.style.color = '#5eead4';
      n.style.textDecoration = 'underline';
    });
    document.querySelectorAll('[data-trapproof-hl="preselected"], [data-trapproof-hl="addon"]').forEach((n) => {
      n.style.background = 'rgba(234, 179, 8, 0.16)';
      n.style.borderRadius = '6px';
      n.style.padding = '4px 6px';
    });
  }

  const verdict = flags.some((f) => f.type === 'Basket sneaking' || f.type === 'Confirm shaming')
    ? 'FLAGGED'
    : (flags.length > 0 ? 'REVIEW' : 'CLEAR');

  // Subtle non-intrusive toast on the analyzed page
  const banner = document.createElement('div');
  banner.id = 'trapproof-ext-banner';
  const accent = verdict === 'FLAGGED' ? '#e56f68' : (verdict === 'REVIEW' ? '#eab308' : '#55c78a');
  banner.style.cssText =
    `position:fixed;bottom:16px;right:16px;z-index:2147483647;background:#16181d;color:#eceef2;` +
    `padding:10px 14px;border-radius:8px;font:500 12px/1.4 -apple-system,system-ui,sans-serif;` +
    `border:1px solid ${accent};max-width:300px;`;
  banner.textContent =
    verdict === 'CLEAR'
      ? 'TrapProof: No obvious dark patterns spotted on this page.'
      : `TrapProof (${verdict}): ${flags.length} potential issue(s) highlighted. Open extension for Trust Grade.`;
  document.body.appendChild(banner);
  setTimeout(() => banner.remove(), 6000);

  return {
    page_url: location.href,
    title: document.title,
    captured_at: new Date().toISOString(),
    verdict,
    flags,
    observed_price_text: priceText,
    mrp_text: mrpText,
    timer_text: timerText,
    cart_items: cartItems,
    preselected_addons: preselectedAddons,
    decline_texts: declineTexts,
  };
})();
