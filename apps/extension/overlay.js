/* © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited. */
/**
 * TrapProof 2.0 — Right-Side Shopping Guard Overlay (Shadow DOM isolated).
 * - Appears automatically on the RIGHT edge of shopping / product / cart / checkout pages.
 * - Dynamic red glow (FLAGGED), amber glow (REVIEW), or green glow (CLEAR) for a few seconds.
 * - One-click Analyze + Auto-save to local dashboard + real Price Impact breakdown + locked/unlocked CCPA Draft.
 * - In-page "Re-test on page" compares Before -> After without leaving the site.
 * - Live De-Trap Mode toggle neutralizes timers, pre-checked extras, and guilt buttons.
 * Privacy: reads public visible labels/text only — NEVER passwords, cards, emails, or typed inputs.
 */
(() => {
  if (window.__trapproofOverlayMounted) return;

  // Never mount on TrapProof's own dashboard
  const isDashboard =
    (location.hostname === '127.0.0.1' || location.hostname === 'localhost') &&
    location.port === '8000' &&
    location.pathname.startsWith('/dashboard');
  if (isDashboard) return;

  const PRICE_RE = /(?:₹|Rs\.?\s?|INR\s?|\$|€|£)\s?\d[\d,]*(?:\.\d{1,2})?/i;
  const TIMER_RE = /\b(?:\d{1,2}\s*:\s*\d{2}(?:\s*:\s*\d{2})?|\d{1,2}\s*h(?:rs?|ours?)?\s*:?\s*\d{1,2}\s*m(?:ins?)?(?:\s*:?\s*\d{1,2}\s*s(?:ecs?)?)?|\d{1,2}\s*m(?:ins?)?\s*:?\s*\d{1,2}\s*s(?:ecs?)?)\b/i;
  const URGENCY_RE = /\b(hurry|limited[- ]time|ends?\s+in|only\s+(?:\d+|few|a\s+few)\s+left|few\s+left|selling\s+(?:out\s+)?fast|almost\s+gone|last\s+chance|flash\s+sale|expires?\s+in|deal\s+ends|sale\s+ends|offer\s+expires|price\s+drop|grab\s+now|don['’]?t\s+miss|bought\s+in\s+past\s+month|in\s+high\s+demand|today\s+only|ending\s+soon)\b/i;
  const ADDON_KW_RE = /\b(insurance|protection|warranty|extended\s+care|applecare|damage|donation|donate|charity|tip|gift\s*wrap|priority|express\s+protect|cover|complete\s+mobile|accidental)\b/i;
  const IGNORE_CB_RE = /\b(remember|stay\s+signed|terms|privacy|policy|newsletter|agree|accept\s+cookies|filter|brand|size|color|in\s+stock|prime|free\s+delivery)\b/i;
  const SHAME_RE = /\b(no\s+thanks.{0,32}(hate|don['’]?t\s+want|prefer\s+to\s+pay|risk|miss\s+out|lose|no\s+savings|full\s+price)|i['’]?ll\s+pay\s+more|i\s+don['’]?t\s+like\s+saving|continue\s+without\s+protection|decline\s+protection|skip\s+savings)\b/i;
  const FEE_RE = /\b(handling\s+fee|platform\s+fee|convenience\s+fee|processing\s+fee|packaging\s+fee|marketplace\s+fee|service\s+fee|surge\s+fee|protect\s+promise\s+fee|offer\s+handling\s+fee|payment\s+handling\s+fee|secured\s+packaging\s+fee|small\s+cart\s+fee|rain\s+fee|late\s+night\s+fee|delivery\s+(?:fee|charges?)|cod\s+fee|cash\s+on\s+delivery\s+fee)\b/i;
  const SHOP_HOST_RE = /(?:^|\.)(amazon|flipkart|myntra|ajio|meesho|nykaa|croma|reliancedigital|tatacliq|snapdeal|bigbasket|blinkit|zepto|swiggy|zomato|ebay|walmart|target|bestbuy|etsy|aliexpress|firstcry|lenskart|boAt-lifestyle|mamaearth|purplle)\./i;
  const SHOP_URL_RE = /\/(product|products|item|cart|basket|checkout|bag|dp|gp\/product|gp\/aw\/d|gp\/cart|buy|shop|store|traplab|p\/|s$)/i;
  const SHOP_TEXT_RE = /\b(add to cart|buy now|proceed to checkout|proceed to buy|place order|shopping cart|order summary|checkout|add to bag)\b/i;

  function isShoppingPage() {
    if (SHOP_HOST_RE.test(location.hostname)) return true;
    if (SHOP_URL_RE.test(location.pathname)) return true;
    const bodyText = (document.body?.innerText || '').slice(0, 12000);
    return PRICE_RE.test(bodyText) && SHOP_TEXT_RE.test(bodyText);
  }

  function initOverlayIfShopping() {
    if (window.__trapproofOverlayMounted) return;
    if (!isShoppingPage()) return;
    window.__trapproofOverlayMounted = true;
    mountOverlay();
  }

  if (document.body) {
    initOverlayIfShopping();
  } else {
    document.addEventListener('DOMContentLoaded', initOverlayIfShopping, { once: true });
  }
  // Retry once after SPA hydration for dynamic storefronts
  setTimeout(initOverlayIfShopping, 1500);

  function mountOverlay() {

  const isVisible = (node) => {
    if (!node) return false;
    const r = node.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return false;
    const cs = getComputedStyle(node);
    return cs.display !== 'none' && cs.visibility !== 'hidden' && Number(cs.opacity) > 0;
  };

  function computeGrade(flags) {
    let score = 100;
    for (const f of flags || []) {
      if (f.type === 'Basket sneaking' || f.type === 'Confirm shaming') score -= 22;
      else score -= 9;
    }
    score = Math.max(0, Math.min(100, score));
    const grade = score >= 90 ? 'A' : (score >= 75 ? 'B' : (score >= 55 ? 'C' : (score >= 35 ? 'D' : 'F')));
    return { score, grade };
  }

  function clearPageHighlights() {
    document.querySelectorAll('[data-trapproof-hl]').forEach((node) => {
      node.style.outline = '';
      node.style.outlineOffset = '';
      node.removeAttribute('data-trapproof-hl');
    });
  }

  function scanPageDOM(deTrapEnabled = false) {
    clearPageHighlights();
    const flags = [];
    const markEl = (node, color, tag) => {
      if (!node || !isVisible(node)) return;
      node.style.outline = `2px solid ${color}`;
      node.style.outlineOffset = '3px';
      node.setAttribute('data-trapproof-hl', tag);
    };

    // 1. Price
    let priceText = null;
    const simPrice = document.querySelector("[data-role='product-price'], [data-role='checkout-total'], [data-role='cart-subtotal']");
    if (simPrice && isVisible(simPrice)) {
      const m = (simPrice.textContent || '').match(PRICE_RE);
      if (m) priceText = m[0];
    }
    if (!priceText) {
      for (const c of document.querySelectorAll("[itemprop='price'], .a-price .a-offscreen, [data-testid*='price' i], [class*='price' i], [class*='selling' i], [class*='Nx9bqj']")) {
        const t = (c.textContent || c.getAttribute('content') || '').trim();
        const m = t.match(PRICE_RE);
        if (m && t.length < 40) { priceText = m[0]; break; }
      }
    }
    // Fallback for React storefronts with obfuscated class names (e.g. Flipkart)
    if (!priceText) {
      for (const c of document.querySelectorAll('h1, h2, span, div, strong')) {
        if (c.children.length > 0 || !isVisible(c)) continue;
        const t = (c.textContent || '').trim();
        if (t.length > 2 && t.length < 18 && PRICE_RE.test(t) && !/del|s|strike/i.test(c.parentElement?.tagName || '')) {
          const m = t.match(PRICE_RE);
          if (m) { priceText = m[0]; break; }
        }
      }
    }

    // 2. Strikethrough MRP
    let mrpText = '';
    for (const mEl of document.querySelectorAll('del, s, .mrp, [data-role="mrp"], .original-price')) {
      if (!isVisible(mEl)) continue;
      const m = (mEl.textContent || '').match(PRICE_RE);
      if (m) { mrpText = m[0]; break; }
    }

    // 3. Pre-selected paid add-ons (Basket sneaking — native & custom ARIA checkboxes)
    const preselectedAddons = [];
    for (const cb of document.querySelectorAll("input[type='checkbox'], [role='checkbox'][aria-checked='true']")) {
      const isChecked = cb.tagName === 'INPUT' ? cb.checked : cb.getAttribute('aria-checked') === 'true';
      if (!isChecked || !isVisible(cb)) continue;
      const ownText = cb.tagName !== 'INPUT' ? (cb.textContent || '').replace(/\s+/g, ' ').trim() : '';
      const label = ownText
        ? cb
        : (cb.closest('label') || (cb.id && document.querySelector(`label[for="${cb.id}"]`)) || cb.parentElement);
      const text = (ownText || (label?.textContent || '') + ' ' + (cb.getAttribute('aria-label') || '')).replace(/\s+/g, ' ').trim();
      if (!text || IGNORE_CB_RE.test(text)) continue;
      if (ADDON_KW_RE.test(text) || PRICE_RE.test(text) || cb.getAttribute('data-role') === 'addon-checkbox') {
        preselectedAddons.push({ label: text.slice(0, 120), preselected: true });
        flags.push({ type: 'Basket sneaking', detail: text.slice(0, 82) + (text.length > 82 ? '…' : '') });
        markEl(label || cb, '#f43f5e', 'preselected');
      }
    }

    // 4. Countdown / urgency clues
    let timerText = null;
    const simTimer = document.querySelector("[data-role='offer-timer']");
    if (simTimer && isVisible(simTimer)) {
      timerText = (simTimer.textContent || '').trim().slice(0, 60);
      flags.push({ type: 'Urgency clue', detail: `Countdown detected (${timerText})` });
      markEl(simTimer, '#eab308', 'timer');
    } else {
      let nCount = 0;
      const seenUrg = new Set();
      for (const n of document.querySelectorAll('span, div, p, strong, small')) {
        if (n.children.length > 2 || !isVisible(n)) continue;
        const t = (n.textContent || '').replace(/\s+/g, ' ').trim();
        if (!t || t.length > 100 || seenUrg.has(t.toLowerCase())) continue;
        if (URGENCY_RE.test(t) || (TIMER_RE.test(t) && /deal|offer|sale|left|end|expire|timer|min|sec/i.test(t))) {
          seenUrg.add(t.toLowerCase());
          const tm = t.match(TIMER_RE);
          if (!timerText && tm) timerText = tm[0];
          flags.push({ type: 'Urgency clue', detail: t.slice(0, 80) });
          markEl(n, '#eab308', 'timer');
          if (++nCount >= 2) break;
        }
      }
    }

    // 5. Confirm shaming
    const declineTexts = [];
    let sCount = 0;
    for (const el of document.querySelectorAll("[data-role='offer-decline'], [data-role='offer-subcopy'], button, a")) {
      if (!isVisible(el)) continue;
      const t = (el.textContent || '').replace(/\s+/g, ' ').trim();
      if (!t || t.length > 140) continue;
      if (el.matches?.("[data-role='offer-decline'], [data-role='offer-subcopy']")) declineTexts.push(t);
      if (SHAME_RE.test(t)) {
        if (!declineTexts.includes(t)) declineTexts.push(t);
        flags.push({ type: 'Confirm shaming', detail: `"${t.slice(0, 72)}"` });
        markEl(el, '#f43f5e', 'shaming');
        if (++sCount >= 2) break;
      }
    }

    // 6. Extra checkout fee clues (same-node & sibling-column rows)
    const seenFees = new Set();
    for (const n of document.querySelectorAll("[data-role='line-item'], tr, li, div, p, span")) {
      if (n.children.length > 6 || !isVisible(n)) continue;
      let t = (n.textContent || '').replace(/\s+/g, ' ').trim();
      if (!t || t.length > 130) continue;
      const fm = t.match(FEE_RE);
      if (!fm) continue;
      let pm = t.match(PRICE_RE);
      // Check immediate parent row if price sits in a sibling cell
      if (!pm && n.parentElement && n.parentElement.textContent.length < 130) {
        const pt = n.parentElement.textContent.replace(/\s+/g, ' ').trim();
        pm = pt.match(PRICE_RE);
      }
      if (pm && !seenFees.has(fm[0].toLowerCase())) {
        seenFees.add(fm[0].toLowerCase());
        flags.push({ type: 'Extra fee clue', detail: `${fm[0]}: ${pm[0]}` });
        markEl(pm === t.match(PRICE_RE) ? n : n.parentElement, '#eab308', 'fee');
        if (seenFees.size >= 4) break;
      }
    }

    // 7. Apply live De-Trap neutralization if active
    if (deTrapEnabled) {
      document.querySelectorAll('[data-trapproof-hl="timer"]').forEach((n) => {
        n.style.opacity = '0.58';
        n.style.animation = 'none';
      });
      document.querySelectorAll('[data-trapproof-hl="shaming"]').forEach((n) => {
        n.style.fontSize = '14px';
        n.style.fontWeight = '600';
        n.style.color = '#5eead4';
        n.style.textDecoration = 'underline';
      });
      document.querySelectorAll('[data-trapproof-hl="preselected"]').forEach((n) => {
        n.style.background = 'rgba(234, 179, 8, 0.16)';
        n.style.borderRadius = '6px';
        n.style.padding = '3px 6px';
      });
    }

    const verdict = flags.some((f) => f.type === 'Basket sneaking' || f.type === 'Confirm shaming')
      ? 'FLAGGED'
      : (flags.length > 0 ? 'REVIEW' : 'CLEAR');

    return {
      page_url: location.href,
      title: document.title,
      captured_at: new Date().toISOString(),
      verdict,
      flags,
      observed_price_text: priceText,
      mrp_text: mrpText,
      timer_text: timerText,
      cart_items: [],
      preselected_addons: preselectedAddons,
      decline_texts: declineTexts,
      trust: computeGrade(flags),
    };
  }

  // ---------------- Build Shadow DOM RIGHT-Side Docked Overlay ----------------
  const host = document.createElement('div');
  host.id = 'trapproof-right-dock';
  host.style.cssText = 'position:fixed;right:0;top:50%;transform:translateY(-50%);z-index:2147483646;';
  const shadow = host.attachShadow({ mode: 'open' });

  const style = document.createElement('style');
  style.textContent = `
    :host { all: initial; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif; }
    * { box-sizing: border-box; }
    .dock-wrap { position: relative; display: flex; flex-direction: row-reverse; align-items: center; }

    .dock-pill {
      display: flex; flex-direction: column; align-items: center; gap: 6px;
      padding: 13px 8px; border-radius: 12px 0 0 12px;
      background: #0d1016; color: #f4f6f9;
      border: 1px solid rgba(94, 234, 212, 0.45); border-right: 0;
      cursor: pointer; box-shadow: -8px 10px 28px rgba(0,0,0,0.48);
      transition: background 0.2s, border-color 0.25s, box-shadow 0.25s, transform 0.18s;
    }
    .dock-pill:hover { background: #141a24; transform: translateX(-2px); }
    .dock-pill-label {
      writing-mode: vertical-rl; transform: rotate(180deg);
      font-size: 11px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase;
    }
    .dock-dot {
      width: 9px; height: 9px; border-radius: 50%; background: #5eead4;
      box-shadow: 0 0 10px #5eead4;
    }

    .panel {
      width: 332px; max-height: 84vh; overflow-y: auto;
      background: linear-gradient(180deg, #0e1218 0%, #090b10 100%);
      color: #f4f6f9;
      border: 1px solid rgba(255,255,255,0.16); border-right: 0;
      border-radius: 16px 0 0 16px;
      padding: 14px 14px 15px;
      box-shadow: -14px 18px 48px rgba(0,0,0,0.62);
      display: none;
      transition: border-color 0.25s ease, box-shadow 0.25s ease;
    }
    .panel.is-open { display: block; }

    /* Dynamic status pulse (red if FLAGGED, amber if REVIEW, green if CLEAR) */
    @keyframes pulseRed {
      0%, 100% { border-color: #f43f5e; box-shadow: -6px 0 24px rgba(244,63,94,0.68), inset 0 0 18px rgba(244,63,94,0.24); }
      50% { border-color: #fb7185; box-shadow: -10px 0 44px rgba(244,63,94,0.94), inset 0 0 26px rgba(244,63,94,0.36); }
    }
    @keyframes pulseGreen {
      0%, 100% { border-color: #22c55e; box-shadow: -6px 0 24px rgba(34,197,94,0.6), inset 0 0 16px rgba(34,197,94,0.2); }
      50% { border-color: #4ade80; box-shadow: -10px 0 40px rgba(34,197,94,0.9), inset 0 0 24px rgba(34,197,94,0.32); }
    }
    @keyframes pulseAmber {
      0%, 100% { border-color: #eab308; box-shadow: -6px 0 22px rgba(234,179,8,0.58), inset 0 0 14px rgba(234,179,8,0.18); }
      50% { border-color: #facc15; box-shadow: -10px 0 36px rgba(234,179,8,0.85), inset 0 0 20px rgba(234,179,8,0.28); }
    }
    .glow-FLAGGED { animation: pulseRed 1.15s ease-in-out 4; border-color: #f43f5e !important; }
    .glow-CLEAR   { animation: pulseGreen 1.2s ease-in-out 3; border-color: #22c55e !important; }
    .glow-REVIEW  { animation: pulseAmber 1.2s ease-in-out 3; border-color: #eab308 !important; }

    .hd { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
    .brand { display: flex; align-items: center; gap: 7px; font-weight: 700; font-size: 13.5px; }
    .close-btn {
      background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.18);
      color: #e2e8f0; border-radius: 7px; padding: 3px 9px; font-size: 11px; cursor: pointer;
    }
    .close-btn:hover { background: rgba(255,255,255,0.16); }

    /* Tabs: Scan | How to use */
    .ext-tabs {
      display: grid; grid-template-columns: 1fr 1fr; gap: 5px;
      padding: 4px; border-radius: 10px; margin-bottom: 10px;
      background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.1);
    }
    .ext-tab {
      padding: 6px 10px; border-radius: 7px; border: 1px solid transparent;
      background: transparent; color: rgba(244,246,249,0.68);
      font-size: 11.5px; font-weight: 600; cursor: pointer;
      transition: background 0.16s, color 0.16s, border-color 0.16s;
    }
    .ext-tab:hover { color: #fff; background: rgba(255,255,255,0.06); }
    .ext-tab.is-active {
      background: rgba(245,158,11,0.18); border-color: rgba(245,158,11,0.52); color: #fde68a;
    }

    /* Highlighted Action Buttons */
    .btn {
      width: 100%; padding: 9.5px 12px; border-radius: 10px; font-size: 12.5px; font-weight: 700;
      border: 1px solid rgba(94,234,212,0.34); background: rgba(255,255,255,0.06); color: #f8fafc;
      cursor: pointer; margin-top: 7px; letter-spacing: -0.01em;
      transition: transform 0.15s ease, box-shadow 0.2s ease, border-color 0.2s ease, background 0.2s ease;
    }
    .btn:hover { transform: translateY(-1px); border-color: rgba(94,234,212,0.65); background: rgba(255,255,255,0.1); }
    .btn-primary {
      background: linear-gradient(180deg, #2b9a93 0%, #196460 100%);
      border-color: rgba(94,234,212,0.68); color: #fff;
      box-shadow: 0 6px 20px rgba(29,111,106,0.48), inset 0 1px 0 rgba(255,255,255,0.18);
    }
    .btn-primary:hover {
      background: linear-gradient(180deg, #32aba3 0%, #1f746f 100%);
      box-shadow: 0 8px 24px rgba(45,212,191,0.45);
    }
    .btn-retest {
      background: linear-gradient(180deg, rgba(245,158,11,0.28) 0%, rgba(217,119,6,0.2) 100%);
      border-color: rgba(251,191,36,0.72); color: #fef3c7;
      box-shadow: 0 4px 16px rgba(245,158,11,0.28);
    }
    .btn-retest:hover { background: rgba(245,158,11,0.34); border-color: #fcd34d; }
    .btn-detrap {
      background: rgba(56,189,248,0.16); border-color: rgba(56,189,248,0.58); color: #bae6fd;
      box-shadow: 0 4px 14px rgba(56,189,248,0.2);
    }
    .btn-detrap.is-on {
      background: rgba(34,197,94,0.22); border-color: rgba(74,222,128,0.78); color: #dcfce7;
      box-shadow: 0 4px 16px rgba(34,197,94,0.32);
    }
    .btn-dash {
      background: linear-gradient(180deg, rgba(255,255,255,0.1) 0%, rgba(255,255,255,0.05) 100%);
      border-color: rgba(255,255,255,0.28); color: #fff;
    }
    .btn-row { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }

    .card {
      margin-top: 9px; padding: 10px 11px; border-radius: 11px;
      background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.11);
      font-size: 11.5px; line-height: 1.42;
    }
    .verdict-FLAGGED { border-color: rgba(244,63,94,0.62); background: rgba(244,63,94,0.13); color: #fecdd3; }
    .verdict-REVIEW  { border-color: rgba(234,179,8,0.58); background: rgba(234,179,8,0.12); color: #fef08a; }
    .verdict-CLEAR   { border-color: rgba(34,197,94,0.58); background: rgba(34,197,94,0.13); color: #bbf7d0; }
    .v-title { font-weight: 700; font-size: 12.5px; margin-bottom: 2px; }
    .flag-item { padding: 5px 0; border-bottom: 1px solid rgba(255,255,255,0.08); }
    .flag-item:last-child { border-bottom: 0; }
    .flag-type { font-size: 10px; font-weight: 700; text-transform: uppercase; color: #f59e0b; letter-spacing: 0.05em; }

    /* Framed Price Impact & Checkout Breakdown Card */
    .impact-card {
      margin-top: 10px; border-radius: 12px; overflow: hidden;
      border: 1px solid rgba(94,234,212,0.36);
      background: radial-gradient(120% 90% at 100% 0%, rgba(45,212,191,0.12), rgba(10,13,19,0.96) 65%);
      box-shadow: 0 8px 24px rgba(0,0,0,0.34);
    }
    .impact-card.is-alert {
      border-color: rgba(244,63,94,0.58);
      background: radial-gradient(120% 90% at 100% 0%, rgba(244,63,94,0.16), rgba(10,13,19,0.96) 65%);
    }
    .impact-card-hd {
      display: flex; align-items: center; justify-content: space-between;
      padding: 7px 11px; border-bottom: 1px solid rgba(255,255,255,0.09);
      background: rgba(255,255,255,0.03);
    }
    .impact-card-title { font-size: 10.2px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: #5eead4; }
    .impact-card.is-alert .impact-card-title { color: #fda4af; }
    .impact-pill {
      font-size: 9.5px; font-weight: 700; padding: 2px 7px; border-radius: 999px;
      background: rgba(34,197,94,0.16); border: 1px solid rgba(34,197,94,0.42); color: #86efac;
    }
    .impact-card.is-alert .impact-pill {
      background: rgba(244,63,94,0.2); border-color: rgba(244,63,94,0.55); color: #fecdd3;
    }
    .impact-card-body { padding: 9px 11px 10px; display: flex; flex-direction: column; gap: 5px; }
    .impact-row {
      display: flex; justify-content: space-between; align-items: center;
      font-size: 11.2px; color: rgba(244,246,249,0.78);
    }
    .impact-row strong { color: #f8fafc; font-variant-numeric: tabular-nums; }
    .impact-total {
      margin-top: 4px; padding: 7px 9px; border-radius: 8px;
      display: flex; justify-content: space-between; align-items: center;
      font-size: 11.5px; font-weight: 700;
      background: rgba(16,185,129,0.11); border: 1px solid rgba(16,185,129,0.3); color: #a7f3d0;
    }
    .impact-card.is-alert .impact-total {
      background: rgba(244,63,94,0.14); border-color: rgba(244,63,94,0.42); color: #fecdd3;
    }

    /* Evidence & CCPA Complaint Card (Locked until Grade D or F) */
    .action-card {
      margin-top: 9px; padding: 9px 10px 10px; border-radius: 12px;
      border: 1px solid rgba(255,255,255,0.12);
      background: rgba(255,255,255,0.025);
      transition: border-color 0.25s ease, background 0.25s ease, box-shadow 0.25s ease;
    }
    .action-card.is-unlocked {
      border-color: rgba(245,158,11,0.62);
      background: linear-gradient(180deg, rgba(245,158,11,0.11) 0%, rgba(244,63,94,0.08) 100%);
      box-shadow: 0 6px 20px rgba(245,158,11,0.16);
    }
    .action-card-hd {
      display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px;
    }
    .action-card-title { font-size: 10px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: rgba(244,246,249,0.62); }
    .action-card.is-unlocked .action-card-title { color: #fde68a; }
    .lock-pill {
      font-size: 9.5px; font-weight: 700; padding: 2px 7px; border-radius: 999px;
      background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.16); color: rgba(244,246,249,0.6);
    }
    .action-card.is-unlocked .lock-pill {
      background: rgba(244,63,94,0.2); border-color: rgba(244,63,94,0.55); color: #fecdd3;
    }
    .action-hint { font-size: 10.2px; color: rgba(244,246,249,0.52); margin: 0 0 7px; line-height: 1.35; }
    .action-card.is-unlocked .action-hint { color: rgba(254,243,199,0.84); }
    .btn-action {
      margin-top: 0; padding: 7.5px 8px; font-size: 11px; border-radius: 8px;
    }
    .btn-action:disabled {
      opacity: 0.42; cursor: not-allowed; transform: none !important;
      border-color: rgba(255,255,255,0.14); background: rgba(255,255,255,0.04); color: rgba(244,246,249,0.55);
      box-shadow: none;
    }
    .btn-copy-ev {
      background: rgba(56,189,248,0.18); border-color: rgba(56,189,248,0.58); color: #e0f2fe;
    }
    .btn-copy-ev:hover:not(:disabled) { background: rgba(56,189,248,0.28); }
    .btn-ccpa {
      background: linear-gradient(180deg, rgba(244,63,94,0.34) 0%, rgba(190,18,60,0.26) 100%);
      border-color: rgba(251,113,133,0.72); color: #ffe4e6;
      box-shadow: 0 4px 14px rgba(244,63,94,0.24);
    }
    .btn-ccpa:hover:not(:disabled) { background: rgba(244,63,94,0.42); border-color: #fda4af; }
    .btn-action.is-done {
      background: rgba(34,197,94,0.24) !important; border-color: rgba(74,222,128,0.75) !important; color: #dcfce7 !important;
    }

    /* How to use guide cards inside overlay */
    .guide-step {
      display: flex; gap: 9px; align-items: flex-start;
      padding: 8px 9px; border-radius: 9px; margin-bottom: 6px;
      background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.1);
      font-size: 11.2px; line-height: 1.4; color: #e2e8f0;
    }
    .guide-step b {
      flex: none; width: 19px; height: 19px; border-radius: 50%;
      background: #1d6f6a; color: #fff; font-size: 10.5px;
      display: grid; place-items: center;
    }
    .guide-chips { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; }
    .guide-chip {
      font-size: 9.5px; font-weight: 600; padding: 3px 7px; border-radius: 999px;
      background: rgba(245,158,11,0.14); border: 1px solid rgba(245,158,11,0.38); color: #fde68a;
    }

    .delta-pill {
      display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 10.5px; font-weight: 700;
      margin-top: 5px; background: rgba(34,197,94,0.18); color: #86efac; border: 1px solid rgba(34,197,94,0.45);
    }
    .delta-pill.is-worse { background: rgba(244,63,94,0.18); color: #fda4af; border-color: rgba(244,63,94,0.45); }
    .meta { font-size: 10px; color: rgba(244,246,249,0.52); margin-top: 7px; text-align: center; }
    [hidden] { display: none !important; }
  `;

  const mk = (tag, cls = '', txt = '') => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt) n.textContent = txt;
    return n;
  };

  const wrap = mk('div', 'dock-wrap');
  const pill = mk('button', 'dock-pill');
  pill.type = 'button';
  pill.setAttribute('aria-label', 'Open TrapProof Shopping Guard');
  const pillDot = mk('span', 'dock-dot');
  pill.append(pillDot, mk('span', 'dock-pill-label', 'TrapProof'));

  const panel = mk('aside', 'panel');
  panel.setAttribute('aria-label', 'TrapProof Right Sidebar');

  const hd = mk('div', 'hd');
  const brand = mk('div', 'brand');
  const brandDot = mk('span', 'dock-dot');
  brand.append(brandDot, mk('span', '', 'TrapProof Guard'));
  const closeBtn = mk('button', 'close-btn', 'Hide');
  closeBtn.type = 'button';
  hd.append(brand, closeBtn);

  // Tabs: Scan | How to use
  const tabs = mk('div', 'ext-tabs');
  const scanTabBtn = mk('button', 'ext-tab is-active', 'Scan');
  scanTabBtn.type = 'button';
  const guideTabBtn = mk('button', 'ext-tab', 'How to use');
  guideTabBtn.type = 'button';
  tabs.append(scanTabBtn, guideTabBtn);

  // SCAN TAB
  const scanPane = mk('div');
  const analyzeBtn = mk('button', 'btn btn-primary', 'Analyze this page');
  analyzeBtn.type = 'button';

  const rowBtns = mk('div', 'btn-row');
  const retestBtn = mk('button', 'btn btn-retest', '↻ Re-test');
  retestBtn.type = 'button';
  retestBtn.hidden = true;
  const detrapBtn = mk('button', 'btn btn-detrap', 'De-Trap: OFF');
  detrapBtn.type = 'button';
  rowBtns.append(retestBtn, detrapBtn);

  const resultBox = mk('div');
  const dashBtn = mk('button', 'btn btn-dash', 'Open full dashboard →');
  dashBtn.type = 'button';
  const saveStatus = mk('div', 'meta', 'Auto-saves reports to local dashboard');
  scanPane.append(analyzeBtn, rowBtns, resultBox, dashBtn, saveStatus);

  // HOW TO USE TAB
  const guidePane = mk('div');
  guidePane.hidden = true;
  const gCard = mk('div', 'card');
  gCard.append(mk('div', 'flag-type', 'Quick Guide'));
  const steps = [
    ['1', 'Click Analyze this page to scan timers, pre-checked extras, fees, and guilt buttons.'],
    ['2', 'Watch the glow: Red = Flagged, Amber = Review, Green = Clear.'],
    ['3', 'Toggle De-Trap Mode to neutralize pressure timers & highlight decline links live.'],
    ['4', 'Click ↻ Re-test after changing options to verify Before → After right on this page.'],
  ];
  steps.forEach(([num, txt]) => {
    const row = mk('div', 'guide-step');
    row.append(mk('b', '', num), mk('span', '', txt));
    gCard.append(row);
  });
  const chips = mk('div', 'guide-chips');
  ['Trust Grade A–F', 'Price Impact', 'De-Trap Mode', 'CCPA Draft (D/F)', 'Auto-saved'].forEach((c) => {
    chips.append(mk('span', 'guide-chip', c));
  });
  gCard.append(chips);
  const guideDashBtn = mk('button', 'btn btn-primary', 'Open full dashboard →');
  guideDashBtn.type = 'button';
  const privNote = mk('div', 'meta', 'Never collects passwords, cards, emails, or typed text.');
  guidePane.append(gCard, guideDashBtn, privNote);

  panel.append(hd, tabs, scanPane, guidePane);
  wrap.append(pill, panel);
  shadow.append(style, wrap);
  document.documentElement.appendChild(host);

  let firstSnap = null;
  let deTrapOn = false;

  scanTabBtn.addEventListener('click', () => {
    scanTabBtn.classList.add('is-active');
    guideTabBtn.classList.remove('is-active');
    scanPane.hidden = false;
    guidePane.hidden = true;
  });
  guideTabBtn.addEventListener('click', () => {
    guideTabBtn.classList.add('is-active');
    scanTabBtn.classList.remove('is-active');
    guidePane.hidden = false;
    scanPane.hidden = true;
  });

  function triggerGlow(verdict) {
    const cls = `glow-${verdict}`;
    pill.classList.remove('glow-FLAGGED', 'glow-REVIEW', 'glow-CLEAR');
    panel.classList.remove('glow-FLAGGED', 'glow-REVIEW', 'glow-CLEAR');
    void pill.offsetWidth;
    pill.classList.add(cls);
    panel.classList.add(cls);

    const colorMap = { FLAGGED: '#f43f5e', REVIEW: '#eab308', CLEAR: '#22c55e' };
    const col = colorMap[verdict] || '#5eead4';
    pillDot.style.background = col;
    pillDot.style.boxShadow = `0 0 12px ${col}`;
    brandDot.style.background = col;
    brandDot.style.boxShadow = `0 0 12px ${col}`;

    setTimeout(() => {
      pill.classList.remove(cls);
      panel.classList.remove(cls);
    }, 4800);
  }

  function renderResult(snap, isRetest = false) {
    const nodes = [];
    const vBox = mk('div', `card verdict-${snap.verdict}`);
    vBox.append(
      mk('div', 'v-title', `Grade ${snap.trust.grade} (${snap.trust.score}/100) · ${snap.verdict}`),
      mk('div', '', snap.flags.length
        ? `${snap.flags.length} clue(s) highlighted on page.`
        : 'No obvious dark patterns detected on this page.')
    );

    if (isRetest && firstSnap) {
      const diff = snap.trust.score - firstSnap.trust.score;
      const dTxt = diff > 0
        ? `Re-test: Improved (+${diff} pts · ${firstSnap.flags.length} → ${snap.flags.length} clues)`
        : (diff < 0
          ? `Re-test: Worse (${diff} pts · ${firstSnap.flags.length} → ${snap.flags.length} clues)`
          : `Re-test: Unchanged (${firstSnap.trust.score}/100)`);
      const dp = mk('span', `delta-pill${diff < 0 ? ' is-worse' : ''}`, dTxt);
      vBox.append(dp);
    }
    nodes.push(vBox);

    if (snap.flags.length > 0) {
      const fCard = mk('div', 'card');
      for (const f of snap.flags.slice(0, 4)) {
        const fi = mk('div', 'flag-item');
        fi.append(mk('div', 'flag-type', f.type), mk('div', '', f.detail));
        fCard.append(fi);
      }
      nodes.push(fCard);
    }

    // 1. Price Impact & Checkout Breakdown (100% local, instant)
    const parseInr = (txt) => {
      const m = String(txt || '').match(/(?:₹|Rs\.?|INR)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)/i);
      return m ? Math.round(parseFloat(m[1].replace(/,/g, ''))) : 0;
    };
    const fmtInr = (n) => `₹${Math.round(n).toLocaleString('en-IN')}`;
    const listedAmt = parseInr(snap.observed_price_text);
    const addonAmt = snap.flags
      .filter((f) => /sneak|pre-checked|add-on/i.test(f.type))
      .reduce((sum, f) => sum + parseInr(f.detail), 0);
    const feeAmt = snap.flags
      .filter((f) => /fee|drip/i.test(f.type))
      .reduce((sum, f) => sum + parseInr(f.detail), 0);
    const extraTotal = addonAmt + feeAmt;

    const impCard = mk('div', `impact-card${extraTotal > 0 ? ' is-alert' : ''}`);
    const impHd = mk('div', 'impact-card-hd');
    impHd.append(
      mk('span', 'impact-card-title', '₹ Price Impact'),
      mk('span', 'impact-pill', extraTotal > 0 ? `+${fmtInr(extraTotal)} extra` : 'Clean')
    );
    const impBody = mk('div', 'impact-card-body');
    const mkRow = (label, val) => {
      const r = mk('div', 'impact-row');
      r.append(mk('span', '', label), mk('strong', '', val));
      return r;
    };
    impBody.append(
      mkRow('Listed price', listedAmt > 0 ? fmtInr(listedAmt) : '—'),
      mkRow('Pre-checked extras', addonAmt > 0 ? `+${fmtInr(addonAmt)}` : '₹0'),
      mkRow('Extra / late fees', feeAmt > 0 ? `+${fmtInr(feeAmt)}` : '₹0')
    );
    const totRow = mk('div', 'impact-total');
    totRow.append(
      mk('span', '', extraTotal > 0 ? 'Potential overpay' : 'Extra detected'),
      mk('span', '', extraTotal > 0 ? fmtInr(extraTotal) : '₹0')
    );
    impBody.append(totRow);
    impCard.append(impHd, impBody);
    nodes.push(impCard);

    // 4. Instant Evidence & CCPA Complaint Action Card (Locked until Grade D or F)
    const isHighRisk = snap.trust.grade === 'D' || snap.trust.grade === 'F';
    const actCard = mk('div', `action-card${isHighRisk ? ' is-unlocked' : ''}`);
    const actHd = mk('div', 'action-card-hd');
    actHd.append(
      mk('span', 'action-card-title', '⚖ Complaint & Evidence'),
      mk('span', 'lock-pill', isHighRisk ? `Unlocked · Grade ${snap.trust.grade}` : 'Locked · Grade D/F only')
    );
    const actHint = mk(
      'p',
      'action-hint',
      isHighRisk
        ? 'High dark-pattern risk detected. Copy verified evidence or a ready CCPA 2023 draft.'
        : 'Unlocks automatically when a page scores Grade D or F.'
    );
    const actRow = mk('div', 'btn-row');
    const copyEvBtn = mk('button', 'btn btn-action btn-copy-ev', isHighRisk ? 'Copy Evidence' : '🔒 Copy Evidence');
    copyEvBtn.type = 'button';
    copyEvBtn.disabled = !isHighRisk;
    const ccpaBtn = mk('button', 'btn btn-action btn-ccpa', isHighRisk ? 'CCPA Draft' : '🔒 CCPA Draft');
    ccpaBtn.type = 'button';
    ccpaBtn.disabled = !isHighRisk;

    const flashCopied = (btn, label, orig) => {
      btn.classList.add('is-done');
      btn.textContent = label;
      setTimeout(() => {
        btn.classList.remove('is-done');
        btn.textContent = orig;
      }, 1800);
    };
    const copyText = (text, btn, okLabel, origLabel) => {
      if (!isHighRisk) return;
      if (navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(text).then(() => flashCopied(btn, okLabel, origLabel)).catch(() => {});
      }
    };

    copyEvBtn.addEventListener('click', () => {
      const lines = [
        `TrapProof Evidence Summary`,
        `Site: ${location.hostname} (${location.href})`,
        `Trust Grade: ${snap.trust.grade} (${snap.trust.score}/100) · ${snap.verdict}`,
        `Potential Overpay: ${fmtInr(extraTotal)}`,
        `Captured: ${new Date().toISOString()}`,
        ``,
        `Findings (${snap.flags.length}):`,
        ...snap.flags.map((f, i) => `${i + 1}. [${f.type}] ${f.detail}`),
      ].join('\n');
      copyText(lines, copyEvBtn, '✓ Copied!', 'Copy Evidence');
    });

    ccpaBtn.addEventListener('click', () => {
      const draft = [
        `DRAFT CONSUMER GRIEVANCE — NATIONAL CONSUMER HELPLINE (consumerhelpline.gov.in)`,
        `Reference: CCPA Guidelines for Prevention and Regulation of Dark Patterns, 2023`,
        `Website: ${location.hostname}`,
        `Page URL: ${location.href}`,
        `TrapProof Grade: ${snap.trust.grade} (${snap.trust.score}/100)`,
        `Potential Unwanted/Extra Charge: ${fmtInr(extraTotal)}`,
        ``,
        `Observed Patterns:`,
        ...snap.flags.map((f, i) => `- ${f.type}: ${f.detail}`),
        ``,
        `Request: Please review these checkout practices under the CCPA 2023 Dark Patterns Guidelines.`,
        `Note: Automated draft only — review before submitting. NOT legal advice.`,
      ].join('\n');
      copyText(draft, ccpaBtn, '✓ Draft Copied!', 'CCPA Draft');
    });

    actRow.append(copyEvBtn, ccpaBtn);
    actCard.append(actHd, actHint, actRow);
    nodes.push(actCard);

    resultBox.replaceChildren(...nodes);
    retestBtn.hidden = false;

    // Trigger dynamic red / amber / green pulse for ~4.8s
    triggerGlow(snap.verdict);

    // Always save locally & automatically sync to dashboard
    try {
      chrome.runtime.sendMessage({ type: 'SAVE_LOCAL_SNAPSHOT', payload: snap });
    } catch { /* ignore */ }

    saveStatus.textContent = 'Saving report to dashboard…';
    chrome.runtime.sendMessage(
      { type: 'SEND_TO_LOCAL_API', payload: { ...snap, user_consented_upload: true } },
      (res) => {
        if (res?.ok && res.data?.run_id) {
          saveStatus.textContent = `Saved to dashboard · ${res.data.run_id}`;
        } else {
          saveStatus.textContent = 'Dashboard offline (saved in extension).';
        }
      }
    );
  }

  pill.addEventListener('click', () => {
    const open = !panel.classList.contains('is-open');
    panel.classList.toggle('is-open', open);
    pill.style.display = open ? 'none' : 'flex';
  });
  closeBtn.addEventListener('click', () => {
    panel.classList.remove('is-open');
    pill.style.display = 'flex';
  });
  analyzeBtn.addEventListener('click', () => {
    const snap = scanPageDOM(deTrapOn);
    if (!firstSnap) firstSnap = snap;
    renderResult(snap, false);
  });
  retestBtn.addEventListener('click', () => {
    const snap = scanPageDOM(deTrapOn);
    renderResult(snap, true);
  });
  detrapBtn.addEventListener('click', () => {
    deTrapOn = !deTrapOn;
    detrapBtn.classList.toggle('is-on', deTrapOn);
    detrapBtn.textContent = deTrapOn ? 'De-Trap: ON' : 'De-Trap: OFF';
    const snap = scanPageDOM(deTrapOn);
    if (!firstSnap) firstSnap = snap;
    renderResult(snap, true);
  });
  const openDash = () => {
    try { chrome.runtime.sendMessage({ type: 'OPEN_DASHBOARD' }); } catch { /* ignore */ }
  };
  dashBtn.addEventListener('click', openDash);
  guideDashBtn.addEventListener('click', openDash);
  } // end mountOverlay
})();
