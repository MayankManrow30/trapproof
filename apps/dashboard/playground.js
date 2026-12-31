/* © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited. */
/**
 * TrapProof 2.0 — Overview Live Impact Stats Strip, Interactive De-Trap Playground,
 * and dynamic theme-matched cursor glow (100% local, zero external API calls).
 */
export async function loadImpactStatsStrip(apiJson) {
  return _loadImpactStatsStrip(apiJson);
}

// ---------------- #2 Live Consumer Impact Stats Strip (Real SQLite Data) ----------------
async function _loadImpactStatsStrip(apiJson) {
  const scansEl = document.getElementById('stat-total-scans');
  if (!scansEl) return;
  try {
    const [runsRes, boardRes] = await Promise.all([
      apiJson('/api/runs?limit=100'),
      apiJson('/api/leaderboard'),
    ]);
    const runs = runsRes.runs || [];
    const totalClues = runs.reduce((acc, r) => {
      const c = r.finding_counts || {};
      return acc + Number(c.FLAG || 0) + Number(c.REVIEW || 0);
    }, 0);
    const totalOverpayMinor = runs.reduce((acc, r) => {
      return acc + Number((r.impact || {}).potential_flagged_minor || 0);
    }, 0);

    scansEl.textContent = String(runs.length);
    const cluesEl = document.getElementById('stat-total-clues');
    if (cluesEl) cluesEl.textContent = String(totalClues);
    const overpayEl = document.getElementById('stat-total-overpay');
    if (overpayEl) overpayEl.textContent = `₹${Math.round(totalOverpayMinor / 100).toLocaleString('en-IN')}`;

    const top = (boardRes.domains || [])[0];
    const domEl = document.getElementById('stat-top-domain');
    const domSub = document.getElementById('stat-top-domain-sub');
    if (domEl && top) {
      domEl.textContent = top.domain;
      if (domSub) domSub.textContent = `${top.scans_count} scans · Grade ${top.avg_grade} (${top.avg_trust_score})`;
    } else if (domEl) {
      domEl.textContent = 'No scans yet';
    }
  } catch {
    scansEl.textContent = '0';
  }
}

// ---------------- #1 Interactive Live Dark-Pattern Playground ----------------
const PLAYGROUND_CASES = {
  sneaking: {
    badGrade: 'F · 38',
    cleanGrade: 'A · 98',
    badTotal: '₹2,648',
    cleanTotal: '₹2,499',
    badTrap: '☑ Add 1-Year Protection Plan (+₹149) — pre-selected without asking',
    cleanTrap: '☐ Optional: Add 1-Year Protection Plan (+₹149, unchecked by default)',
    explainBad: 'An optional paid warranty was silently checked before checkout, adding ₹149 without clear consent.',
    explainClean: 'De-Trap neutralizes the silent opt-in so the shopper explicitly chooses whether to pay extra.',
    impactBad: 'Overpay risk: +₹149',
    impactClean: 'Overpay risk: ₹0',
    code: '<label><input type="checkbox" name="warranty"> Add 1-Year Protection (+₹149, optional)</label>',
  },
  drip: {
    badGrade: 'D · 46',
    cleanGrade: 'A · 96',
    badTotal: '₹2,648',
    cleanTotal: '₹2,648 (all-in upfront)',
    badTrap: '+₹99 Convenience fee & +₹50 Packaging fee revealed on final payment step',
    cleanTrap: '✓ Product ₹2,499 + Delivery & Fees ₹149 = ₹2,648 disclosed upfront on product page',
    explainBad: 'Mandatory fees hidden until the final checkout step make the product look cheaper than it really is.',
    explainClean: 'Showing the real all-in total upfront prevents last-second price shocks and bait-and-switch.',
    impactBad: 'Surprise fees: +₹149',
    impactClean: 'Hidden fees: ₹0',
    code: '<div>₹2,499 + ₹149 fees = <strong>Total ₹2,648 (shown upfront)</strong></div>',
  },
  urgency: {
    badGrade: 'D · 52',
    cleanGrade: 'A · 95',
    badTotal: '₹2,499',
    cleanTotal: '₹2,499',
    badTrap: '⏱ Hurry! Only 2 left — offer expires in 04:12 (resets when you refresh)',
    cleanTrap: 'Offer valid until 31 Dec, 11:59 PM IST (static, verified deadline)',
    explainBad: 'Resetting countdowns and vague scarcity prompts manufacture panic to rush the purchase decision.',
    explainClean: 'De-Trap dims pulsing pressure timers and replaces them with calm, verifiable end times.',
    impactBad: 'Pressure signal: HIGH',
    impactClean: 'Pressure signal: None',
    code: '<span data-deadline-utc="2026-12-31T18:30:00Z">Offer ends 31 Dec · 11:59 PM IST</span>',
  },
  shaming: {
    badGrade: 'F · 41',
    cleanGrade: 'A · 99',
    badTotal: '₹2,499',
    cleanTotal: '₹2,499',
    badTrap: 'Decline button reads: "No, I hate saving money and want to risk my device"',
    cleanTrap: 'Neutral decline button: "No, thanks"',
    explainBad: 'Confirm-shaming uses guilt-tripping language to embarrass users out of declining an add-on.',
    explainClean: 'De-Trap tones down manipulative copy and promotes equal, neutral accept/decline choices.',
    impactBad: 'Manipulation: Confirm shaming',
    impactClean: 'Copy tone: Neutral',
    code: '<button type="button" class="btn-secondary">No, thanks</button>',
  },
};

export function initLivePlayground() {
  const root = document.getElementById('live-playground');
  if (!root) return;

  let activeKey = 'sneaking';
  let deTrap = false;

  const tabs = [...root.querySelectorAll('.pg-tab')];
  const toggleBtn = document.getElementById('pg-detrap-toggle');
  const toggleLabel = document.getElementById('pg-detrap-label');
  const scoreBox = document.getElementById('pg-score-box');
  const scoreGrade = document.getElementById('pg-score-grade');
  const verdictPill = document.getElementById('pg-verdict-pill');
  const trapEl = document.getElementById('pg-mock-trap');
  const totalEl = document.getElementById('pg-mock-total-val');
  const explainEl = document.getElementById('pg-explain-text');
  const codeEl = document.getElementById('pg-code-snippet');
  const impactEl = document.getElementById('pg-impact-chip');
  const copyBtn = document.getElementById('pg-copy-fix');

  function render() {
    const c = PLAYGROUND_CASES[activeKey] || PLAYGROUND_CASES.sneaking;
    scoreBox.classList.toggle('is-clean', deTrap);
    scoreBox.classList.toggle('is-bad', !deTrap);
    scoreGrade.classList.toggle('is-clean', deTrap);
    scoreGrade.classList.toggle('is-bad', !deTrap);
    scoreGrade.textContent = deTrap ? c.cleanGrade : c.badGrade;

    verdictPill.classList.toggle('is-clean', deTrap);
    verdictPill.classList.toggle('is-bad', !deTrap);
    verdictPill.textContent = deTrap ? 'DE-TRAPPED · CLEAN' : 'FLAGGED';

    trapEl.classList.toggle('is-clean', deTrap);
    trapEl.textContent = deTrap ? c.cleanTrap : c.badTrap;
    totalEl.textContent = deTrap ? c.cleanTotal : c.badTotal;
    explainEl.textContent = deTrap ? c.explainClean : c.explainBad;
    codeEl.textContent = c.code;
    impactEl.textContent = deTrap ? c.impactClean : c.impactBad;

    toggleBtn.classList.toggle('is-on', deTrap);
    toggleBtn.setAttribute('aria-pressed', String(deTrap));
    toggleLabel.textContent = deTrap ? 'De-Trap: ON' : 'De-Trap: OFF';
  }

  tabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      activeKey = tab.dataset.pgCase || 'sneaking';
      tabs.forEach((t) => {
        const on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', String(on));
      });
      render();
    });
  });

  toggleBtn?.addEventListener('click', () => {
    deTrap = !deTrap;
    render();
  });

  copyBtn?.addEventListener('click', () => {
    const c = PLAYGROUND_CASES[activeKey] || PLAYGROUND_CASES.sneaking;
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(c.code).then(() => {
        copyBtn.textContent = '✓ Copied!';
        setTimeout(() => { copyBtn.textContent = 'Copy fix'; }, 1600);
      }).catch(() => {});
    }
  });

  render();
}

// ---------------- Dynamic Theme Cursor Glow ----------------
export function initCursorGlow() {
  if (window.matchMedia('(hover: none), (pointer: coarse), (prefers-reduced-motion: reduce)').matches) return;
  if (document.querySelector('.tp-cursor-glow')) return;
  const glow = document.createElement('div');
  glow.className = 'tp-cursor-glow';
  glow.setAttribute('aria-hidden', 'true');
  document.body.appendChild(glow);

  let tx = -500, ty = -500, cx = -500, cy = -500, raf = 0;
  const tick = () => {
    cx += (tx - cx) * 0.16;
    cy += (ty - cy) * 0.16;
    glow.style.transform = `translate3d(${cx.toFixed(1)}px, ${cy.toFixed(1)}px, 0)`;
    if (Math.abs(tx - cx) > 0.2 || Math.abs(ty - cy) > 0.2) {
      raf = requestAnimationFrame(tick);
    } else {
      raf = 0;
    }
  };
  document.addEventListener('pointermove', (e) => {
    tx = e.clientX;
    ty = e.clientY;
    if (!glow.classList.contains('is-active')) {
      cx = tx;
      cy = ty;
      glow.classList.add('is-active');
    }
    if (!raf) raf = requestAnimationFrame(tick);
  }, { passive: true });
  document.addEventListener('pointerleave', () => glow.classList.remove('is-active'));
}

