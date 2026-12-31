/* © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited. */
/**
 * TrapProof 2.0 Web Dashboard SPA.
 * Zero inline scripts, zero unsafe innerHTML (strictly createElement/textContent).
 * Built with native <dialog>, responsive @container tables, and semantic landmarks.
 */
import { I18N } from '/dashboard/i18n.js?v=9.0';
import {
  animateScrollCards,
  animateViewEnter,
  animateWaterfallBars,
  bindMagneticButtons,
  createLiquidHeartButton,
  initEffects,
  notifyLayoutChange,
  setHeroVantaActive,
  triggerToggleSquash,
  updateNavPill,
} from '/dashboard/effects.js?v=9.0';
import { initShowcase } from '/dashboard/showcase.js?v=14.1';
import { initCursorGlow, initLivePlayground, loadImpactStatsStrip } from '/dashboard/playground.js?v=14.2';

const state = {
  lang: 'en',
  activeView: 'setup',
  currentRunId: null,
  currentRun: null,
  pollTimer: null,
  flows: [],
  pendingDeleteRunId: null,
  aiContext: { runId: null, findingId: null, lang: 'en' },
  replayRenderToken: 0,
  aiRequestToken: 0,
  searchQuery: '',
  historyRunsCache: [],
  historyFilter: 'all',
  vaultToastTitle: 'Local DB connected',
  vaultToastSub: 'Select a scan to inspect',
};

function renderSkeleton(container, cards = 3) {
  const kids = [];
  for (let i = 0; i < cards; i++) {
    kids.push(el('div', { className: 'skeleton skeleton-card', 'aria-hidden': 'true' }));
  }
  container.replaceChildren(...kids);
}

function setBtnLoading(btn, loading, loadingText = 'Starting…') {
  if (!btn) return;
  if (loading) {
    if (!btn.dataset.origLabel) btn.dataset.origLabel = btn.textContent.trim();
    btn.disabled = true;
    btn.replaceChildren(
      el('span', { className: 'btn-spinner', 'aria-hidden': 'true' }),
      el('span', { textContent: loadingText })
    );
  } else {
    btn.disabled = false;
    if (btn.dataset.origLabel) {
      btn.textContent = btn.dataset.origLabel;
    }
  }
}

function makeStatusSvg(status) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'status-icon-svg');
  svg.setAttribute('aria-hidden', 'true');
  const add = (tag, attrs) => {
    const n = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    svg.append(n);
  };
  if (status === 'PASS' || status === 'resolved' || status === 'confirmed') {
    add('polyline', { points: '20 6 9 17 4 12' });
  } else if (status === 'FLAG' || status === 'persists' || status === 'regression') {
    add('path', { d: 'M12 3L2 20h20L12 3z' });
    add('line', { x1: '12', y1: '9', x2: '12', y2: '14' });
    add('line', { x1: '12', y1: '17', x2: '12.01', y2: '17' });
  } else if (status === 'REVIEW') {
    add('circle', { cx: '12', cy: '12', r: '9' });
    add('line', { x1: '12', y1: '8', x2: '12', y2: '12' });
    add('line', { x1: '12', y1: '16', x2: '12.01', y2: '16' });
  } else {
    add('circle', { cx: '12', cy: '12', r: '9' });
    add('line', { x1: '9', y1: '12', x2: '15', y2: '12' });
  }
  return svg;
}

const STATUS_ICON = {
  FLAG: '▲',
  PASS: '✔',
  REVIEW: '◆',
  INCONCLUSIVE: '?',
  resolved: '✔',
  confirmed: '✔',
  persists: '▲',
  regression: '▲',
  inconclusive: '?',
};

function t(key) {
  return I18N[state.lang]?.[key] ?? I18N.en[key] ?? key;
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'textContent') node.textContent = String(v);
    else if (k === 'className') node.className = String(v);
    else if (k === 'style') node.setAttribute('style', String(v));
    else node.setAttribute(k, v === true ? '' : String(v));
  }
  for (const c of children) {
    if (c !== null && c !== undefined) node.append(c);
  }
  return node;
}

function fmtMoney(minor, currency = 'INR') {
  if (minor === null || minor === undefined) return '—';
  if (currency === 'UNKNOWN') return 'Unknown currency';
  const sign = minor < 0 ? '-' : '';
  const abs = Math.abs(Math.round(minor));
  const rupees = Math.floor(abs / 100);
  const paise = abs % 100;
  if (currency === 'INR') {
    const s = String(rupees);
    let formatted = s;
    if (s.length > 3) {
      const last3 = s.slice(-3);
      let rest = s.slice(0, -3);
      const groups = [];
      while (rest.length > 2) {
        groups.unshift(rest.slice(-2));
        rest = rest.slice(0, -2);
      }
      if (rest) groups.unshift(rest);
      formatted = groups.join(',') + ',' + last3;
    }
    return paise === 0 ? `${sign}₹${formatted}` : `${sign}₹${formatted}.${String(paise).padStart(2, '0')}`;
  }
  return `${sign}${currency} ${rupees.toLocaleString()}.${String(paise).padStart(2, '0')}`;
}

function statusPill(status) {
  return el('span', { className: `status-pill status-${status}` }, [
    makeStatusSvg(status),
    el('span', { textContent: String(status).toUpperCase() }),
  ]);
}

function fmtShortTime(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

async function apiJson(url, opts = {}) {
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || data.error || `HTTP ${res.status}`);
  }
  return data;
}

function applyLanguage() {
  state.lang = 'en';
  document.documentElement.lang = 'en';
  const safetyList = document.getElementById('safety-list');
  if (safetyList) {
    safetyList.replaceChildren(...(t('safetyItems') || []).map((s) => el('li', { textContent: s })));
  }
  updateNavPill();
}

// ---------------- Navigation ----------------
function setLiveNavVisible(visible) {
  const li = document.getElementById('nav-live-li');
  if (li) li.hidden = !visible;
}

function switchView(viewName) {
  state.activeView = viewName;
  if (viewName === 'live') setLiveNavVisible(true);
  let activePanel = null;
  for (const panel of document.querySelectorAll('.view-panel')) {
    const isTarget = panel.id === `view-${viewName}`;
    panel.hidden = !isTarget;
    if (isTarget) activePanel = panel;
  }
  for (const btn of document.querySelectorAll('.nav-btn, .nav-btn-aux')) {
    if (btn.dataset.view === viewName) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  }
  setHeroVantaActive(viewName === 'setup');
  if (activePanel) animateViewEnter(activePanel);
  requestAnimationFrame(() => {
    updateNavPill();
    notifyLayoutChange();
  });
  if (viewName === 'history') loadHistory();
  if (viewName === 'benchmark') loadBenchmark();
  if (viewName === 'recorder') loadFlows();
  if (viewName === 'findings') {
    if (state.currentRun) renderFindings(state.currentRun);
    else ensureLatestRunLoaded('findings');
  }
  if (viewName === 'replay') {
    if (state.currentRun) renderReplay(state.currentRun);
    else ensureLatestRunLoaded('replay');
  }
}

// ---------------- Dialog Light-Dismiss Fallback (Modern Web Guidance) ----------------
function initDialogFallbacks() {
  if (!('closedBy' in HTMLDialogElement.prototype)) {
    const outside = (e, dialog) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
      let pressedOutside = false;
      dialog.addEventListener('pointerdown', (e) => { pressedOutside = outside(e, dialog); });
      dialog.addEventListener('pointerup', (e) => { if (pressedOutside && outside(e, dialog)) dialog.close(); });
    }
  }
}

function setDialogOrigin(dlg, triggerEl = document.activeElement) {
  if (!dlg || !triggerEl || typeof triggerEl.getBoundingClientRect !== 'function') {
    dlg?.style.setProperty('--dialog-origin', 'center center');
    return;
  }
  const r = triggerEl.getBoundingClientRect();
  const cx = Math.round(r.left + r.width / 2);
  const cy = Math.round(r.top + r.height / 2);
  if (r.width === 0 && r.height === 0) {
    dlg.style.setProperty('--dialog-origin', 'center center');
  } else {
    dlg.style.setProperty('--dialog-origin', `${Math.max(10, Math.min(90, Math.round((cx / window.innerWidth) * 100)))}% ${Math.max(10, Math.min(90, Math.round((cy / window.innerHeight) * 100)))}%`);
  }
}

function openLightbox(artifactId, title, meta = '') {
  const dlg = document.getElementById('lightbox-dialog');
  setDialogOrigin(dlg);
  document.getElementById('lightbox-title').textContent = title || 'Evidence Screenshot';
  document.getElementById('lightbox-img').src = `/api/artifacts/${encodeURIComponent(artifactId)}`;
  document.getElementById('lightbox-meta').textContent = meta;
  dlg.showModal();
}

async function openAiModal(runId, findingId = null) {
  const reqToken = ++state.aiRequestToken;
  state.aiContext = { runId, findingId, lang: 'en' };
  const dlg = document.getElementById('ai-dialog');
  const body = document.getElementById('ai-body');
  body.replaceChildren(el('p', { style: 'color:var(--color-muted)', textContent: 'Generating explanation from captured evidence…' }));
  if (!dlg.open) {
    setDialogOrigin(dlg);
    dlg.showModal();
  }

  try {
    const data = await apiJson(`/api/runs/${encodeURIComponent(runId)}/explain`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ language: 'en', finding_id: findingId }),
    });
    if (reqToken !== state.aiRequestToken) return; // ECC click-path-audit async race guard
    const cleanText = (s) => String(s || '').replace(/`([^`]+)`/g, '$1');
    const modeLabel = data.mode === 'llm_grounded'
      ? `Live AI summary · ${data.model || 'LLM'}`
      : (data.mode === 'deterministic_template_fallback' ? 'Offline fallback summary (LLM unavailable)' : 'Grounded offline AI summary');
    const nodes = [
      el('div', { className: 'alert-box alert-info', textContent: modeLabel }),
      el('p', { style: 'font-weight:500;color:var(--color-ink);margin-top:0', textContent: cleanText(data.summary) }),
    ];
    for (const item of data.items || []) {
      const fixSnippet = item.code_fix_snippet
        ? el('div', { style: 'margin-top:0.45rem' }, [
            el('div', { style: 'display:flex;justify-content:space-between;align-items:center' }, [
              el('span', { className: 'mono tone-muted', style: 'font-size:10.5px', textContent: 'Copy-ready fix snippet:' }),
              el('button', { type: 'button', className: 'guide-copy-btn', textContent: 'Copy' }),
            ]),
            el('pre', { className: 'ai-snippet-box', textContent: item.code_fix_snippet }),
          ])
        : null;
      if (fixSnippet) {
        const copyBtn = fixSnippet.querySelector('.guide-copy-btn');
        copyBtn?.addEventListener('click', async () => {
          try {
            await navigator.clipboard.writeText(item.code_fix_snippet);
            copyBtn.textContent = 'Copied';
            setTimeout(() => { copyBtn.textContent = 'Copy'; }, 1200);
          } catch {
            copyBtn.textContent = 'Select';
          }
        });
      }
      nodes.push(
        el('div', { className: 'diff-box', style: 'margin-bottom:0.6rem' }, [
          el('strong', { textContent: item.title }),
          el('div', { textContent: `Observed: ${cleanText(item.what_happened)}` }),
          el('div', { style: 'color:var(--color-muted);margin-top:0.2rem', textContent: cleanText(item.why_it_matters) }),
          el('div', { style: 'color:var(--color-cool);font-weight:500;margin-top:0.2rem', textContent: `Fix: ${cleanText(item.fix_suggestion)}` }),
          fixSnippet,
        ])
      );
    }
    if ((data.confirm_shaming_rewrites || []).length > 0) {
      nodes.push(el('h3', { style: 'margin:0.8rem 0 0.35rem;font-size:0.95rem', textContent: 'Suggested Neutral Copy Alternatives' }));
      for (const rw of data.confirm_shaming_rewrites) {
        nodes.push(
          el('div', { className: 'diff-box', style: 'margin-bottom:0.4rem' }, [
            el('div', { textContent: `Manipulative: "${rw.original}"` }),
            el('div', { style: 'color:var(--pass);font-weight:700', textContent: `Neutral alternative: "${rw.neutral_alternative}"` }),
          ])
        );
      }
    }
    nodes.push(el('p', { style: 'font-size:0.78rem;color:var(--muted);margin-bottom:0', textContent: data.disclaimer }));
    body.replaceChildren(...nodes);
  } catch (err) {
    body.replaceChildren(el('div', { className: 'alert-box alert-error', textContent: err.message }));
  }
}

// ---------------- Health, Targets, Flows ----------------
async function loadHealthAndSetup() {
  const healthEl = document.getElementById('health-status');
  try {
    const h = await apiJson('/api/health');
    if (healthEl) healthEl.textContent = h.db_ok ? 'Ready · Local DB' : 'DB offline';
  } catch {
    if (healthEl) healthEl.textContent = 'Backend unreachable';
  }

  try {
    const tData = await apiJson('/api/targets');
    const sel = document.getElementById('target-select');
    if (sel) {
      sel.replaceChildren(...tData.targets.map((tgt) =>
        el('option', {
          value: tgt.target_id,
          textContent: tgt.target_id === 'traplab_default'
            ? 'Simulator Store (PulseStore)'
            : String(tgt.label || tgt.target_id).replace(/TrapLab/gi, 'Simulator'),
        })
      ));
    }
  } catch { /* handled on run */ }

  await loadFlows();
}

async function loadFlows() {
  try {
    const data = await apiJson('/api/flows');
    state.flows = data.flows || [];
    const sel = document.getElementById('flow-select');
    if (sel) {
      const prev = sel.value;
      sel.replaceChildren(...state.flows.map((f) =>
        el('option', { value: f.flow_id, textContent: `${f.name} (v${f.version})` })
      ));
      if (prev && state.flows.some((f) => f.flow_id === prev)) sel.value = prev;
      else if (state.flows.some((f) => f.flow_id === 'full_audit')) sel.value = 'full_audit';
      updateFlowDesc();
    }
    renderSavedFlowsList();
  } catch { /* ignore */ }
}

function updateFlowDesc() {
  const sel = document.getElementById('flow-select');
  const desc = document.getElementById('flow-desc');
  if (!sel || !desc) return;
  const f = state.flows.find((x) => x.flow_id === sel.value);
  desc.textContent = f ? f.description : '';
}

function renderSavedFlowsList() {
  const container = document.getElementById('flows-list');
  if (!container) return;
  container.replaceChildren(...state.flows.map((f) =>
    el('div', { className: 'diff-box', style: 'margin-bottom:0.6rem;display:flex;justify-content:space-between;align-items:flex-start;gap:0.5rem' }, [
      el('div', {}, [
        el('strong', { textContent: `${f.name} ${f.builtin ? '(built-in)' : '(custom)'}` }),
        el('div', { className: 'mono', style: 'color:var(--muted)', textContent: `${f.flow_id} · ${f.steps?.length || 0} safe steps` }),
      ]),
      el('div', { className: 'btn-row' }, [
        el('button', {
          type: 'button',
          className: 'btn btn-teal',
          style: 'padding:0.3rem 0.6rem;min-block-size:30px;font-size:0.78rem',
          textContent: 'Run',
        }),
        el('button', {
          type: 'button',
          className: 'btn btn-outline',
          style: 'padding:0.3rem 0.6rem;min-block-size:30px;font-size:0.78rem',
          textContent: 'Inspect',
        }),
        !f.builtin ? el('button', {
          type: 'button',
          className: 'btn btn-danger',
          style: 'padding:0.3rem 0.6rem;min-block-size:30px;font-size:0.78rem',
          textContent: 'Delete',
        }) : null,
      ]),
    ])
  ));
  // Bind listeners cleanly
  const cards = container.querySelectorAll('.diff-box');
  state.flows.forEach((f, idx) => {
    const btns = cards[idx]?.querySelectorAll('button');
    if (btns?.[0]) {
      btns[0].addEventListener('click', () => {
        document.getElementById('flow-select').value = f.flow_id;
        updateFlowDesc();
        switchView('setup');
      });
    }
    if (btns?.[1]) {
      btns[1].addEventListener('click', () => {
        document.getElementById('flow-json-input').value = JSON.stringify(f, null, 2);
      });
    }
    if (btns?.[2] && !f.builtin) {
      btns[2].addEventListener('click', async () => {
        await apiJson(`/api/flows/${encodeURIComponent(f.flow_id)}`, { method: 'DELETE' });
        await loadFlows();
      });
    }
  });
}

// ---------------- Run Execution & Polling ----------------
async function startRun(e) {
  e.preventDefault();
  const alertEl = document.getElementById('setup-alert');
  alertEl.hidden = true;

  const rules = Array.from(document.querySelectorAll("input[name='rules']:checked")).map((c) => c.value);
  if (rules.length === 0) {
    alertEl.textContent = 'Select at least one rule to run.';
    alertEl.hidden = false;
    return;
  }

  const payload = {
    target_id: document.getElementById('target-select').value || 'traplab_default',
    flow_id: document.getElementById('flow-select').value || 'full_audit',
    rules,
    select_addon: document.getElementById('select-addon-cb').checked,
    timer_delay_seconds: Number(document.getElementById('delay-input').value) || 3.0,
    timer_tolerance_ms: Number(document.getElementById('tol-input').value) || 1500,
  };

  const submitBtn = document.getElementById('start-run-btn');
  setBtnLoading(submitBtn, true, 'Launching…');
  try {
    const data = await apiJson('/api/runs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    watchRun(data.id);
    switchView('live');
  } catch (err) {
    alertEl.textContent = err.message;
    alertEl.hidden = false;
  } finally {
    setBtnLoading(submitBtn, false);
  }
}

function watchRun(runId) {
  state.currentRunId = runId;
  if (state.pollTimer) clearInterval(state.pollTimer);
  fetchAndRenderRun(runId, true);
  state.pollTimer = setInterval(() => fetchAndRenderRun(runId, false), 900);
}

async function fetchAndRenderRun(runId, autoSwitchWhenDone) {
  try {
    const run = await apiJson(`/api/runs/${encodeURIComponent(runId)}`);
    state.currentRun = run;
    renderLive(run);
    if (run.status === 'completed' || run.status === 'failed' || run.status === 'cancelled') {
      if (state.pollTimer) {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
      }
      renderFindings(run);
      renderReplay(run);
      if (state.activeView === 'live' && run.status === 'completed' && !autoSwitchWhenDone) {
        switchView('findings');
      }
    }
  } catch (err) {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
    document.getElementById('live-content').replaceChildren(
      el('div', { className: 'alert-box alert-error', textContent: err.message })
    );
  }
}

function renderLive(run) {
  const cancelBtn = document.getElementById('cancel-run-btn');
  const active = run.status === 'queued' || run.status === 'running';
  cancelBtn.hidden = !active;
  document.getElementById('live-subtitle').textContent = `Run ${run.id} · ${run.status.toUpperCase()} · Target: ${run.target}`;

  const progressFill = el('div', { className: 'progress-bar-fill', style: `--pct:${(run.progress_pct || 0) / 100}` });
  const topCard = el('div', { className: 'card' }, [
    el('div', { style: 'display:flex;justify-content:space-between;align-items:center;gap:0.75rem;flex-wrap:wrap' }, [
      el('div', {}, [
        el('strong', { style: 'color:var(--color-ink);font-size:1.05rem', textContent: run.current_step || run.status }),
        el('div', { className: 'mono', style: 'color:var(--muted)', textContent: `Flow: ${run.flow_id} · Elapsed: ${((run.duration_ms || 0) / 1000).toFixed(2)}s` }),
      ]),
      el('span', { className: 'status-pill status-INCONCLUSIVE', textContent: `${run.progress_pct || 0}%` }),
    ]),
    el('div', { className: 'progress-bar-wrap' }, [progressFill]),
    run.error ? el('div', { className: 'alert-box alert-error', style: 'margin-top:0.75rem', textContent: run.error }) : null,
  ]);

  const obs = run.observations || [];
  const obsRows = obs.map((o) =>
    el('tr', {}, [
      el('td', { className: 'mono', textContent: String(o.step_order) }),
      el('td', { className: 'mono', textContent: o.session }),
      el('td', { textContent: o.step }),
      el('td', { textContent: o.raw_text || o.extraction_error || '—' }),
      el('td', { className: 'mono', textContent: o.timer_end ? o.timer_end.slice(11, 19) + 'Z' : '—' }),
    ])
  );

  const obsCard = el('div', { className: 'card' }, [
    el('h2', { textContent: `Captured Browser Observations (${obs.length})` }),
    obs.length === 0
      ? el('p', { style: 'color:var(--muted)', textContent: 'Waiting for first Playwright DOM observation…' })
      : el('div', { className: 'table-wrapper', tabindex: '0', role: 'region', 'aria-label': 'Live observations' }, [
          el('table', { className: 'data-table' }, [
            el('thead', {}, [el('tr', {}, [
              el('th', { scope: 'col', textContent: '#' }),
              el('th', { scope: 'col', textContent: 'Session' }),
              el('th', { scope: 'col', textContent: 'Step' }),
              el('th', { scope: 'col', textContent: 'Observed Value' }),
              el('th', { scope: 'col', textContent: 'Computed Expiry' }),
            ])]),
            el('tbody', {}, obsRows),
          ]),
        ]),
  ]);

  const shots = (run.artifacts || []).filter((a) => a.mime_type === 'image/png');
  const shotCard = shots.length > 0
    ? el('div', { className: 'card' }, [
        el('h2', { textContent: 'Live Redacted Screenshots' }),
        el('div', { className: 'evidence-thumbs' }, shots.map((a) => {
          const btn = el('button', { type: 'button', className: 'thumb-btn' }, [
            el('img', { src: `/api/artifacts/${encodeURIComponent(a.artifact_id)}`, alt: a.label }),
            el('div', { className: 'thumb-cap', textContent: a.label }),
          ]);
          btn.addEventListener('click', () => openLightbox(a.artifact_id, a.label, `SHA-256: ${a.sha256}`));
          return btn;
        })),
      ])
    : null;

  const actionsCard = !active
    ? el('div', { className: 'btn-row' }, [
        el('button', { type: 'button', className: 'btn btn-primary', textContent: 'View findings' }),
        el('button', { type: 'button', className: 'btn btn-outline', textContent: 'Proof replay' }),
      ])
    : null;
  if (actionsCard) {
    const [b1, b2] = actionsCard.querySelectorAll('button');
    b1.addEventListener('click', () => switchView('findings'));
    b2.addEventListener('click', () => switchView('replay'));
  }

  document.getElementById('live-content').replaceChildren(...[topCard, shotCard, obsCard, actionsCard].filter(Boolean));
}

// ---------------- SVG Price Waterfall ----------------
function buildWaterfallSvg(impact) {
  const ns = 'http://www.w3.org/2000/svg';
  const lines = impact.lines || [];
  if (lines.length === 0 || impact.currency === 'UNKNOWN') return null;

  const bars = [];
  let running = 0;
  for (const l of lines) {
    const amt = Math.max(0, Number(l.amount_minor || 0));
    bars.push({
      label: l.label.length > 18 ? l.label.slice(0, 17) + '…' : l.label,
      start: running,
      end: running + amt,
      amt,
      cls: l.classification,
    });
    running += amt;
  }
  const finalTotal = Math.max(running, Number(impact.final_checkout_minor || 0));
  bars.push({ label: 'Final Total', start: 0, end: finalTotal, amt: finalTotal, cls: 'total' });

  const width = 760;
  const height = 240;
  const padL = 56;
  const padR = 16;
  const padT = 26;
  const padB = 56;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const maxVal = Math.max(finalTotal, 10000);
  const yOf = (v) => padT + plotH - (v / maxVal) * plotH;
  const slotW = plotW / bars.length;
  const barW = Math.min(72, slotW * 0.62);

  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  svg.setAttribute('class', 'waterfall-svg');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', 'Price breakdown waterfall chart');

  // Console instrument tokens (graphite default / paper light)
  const cs = getComputedStyle(document.documentElement);
  const ruleColor = cs.getPropertyValue('--color-rule').trim() || '#3d4149';
  const ruleStrong = cs.getPropertyValue('--color-rule-2').trim() || '#585e68';
  const textColor = cs.getPropertyValue('--color-ink-2').trim() || '#c7cbd4';
  const mutedColor = cs.getPropertyValue('--color-muted').trim() || '#9aa0ac';
  const coolColor = cs.getPropertyValue('--color-cool').trim() || '#6bb2ff';
  const okColor = cs.getPropertyValue('--color-ok').trim() || '#55c78a';
  const badColor = cs.getPropertyValue('--color-bad').trim() || '#e56f68';

  for (let i = 0; i <= 4; i++) {
    const val = (maxVal * i) / 4;
    const y = yOf(val);
    const gl = document.createElementNS(ns, 'line');
    gl.setAttribute('x1', padL); gl.setAttribute('x2', width - padR);
    gl.setAttribute('y1', y); gl.setAttribute('y2', y);
    gl.setAttribute('stroke', ruleColor); gl.setAttribute('stroke-width', '1');
    svg.append(gl);
    const lbl = document.createElementNS(ns, 'text');
    lbl.setAttribute('x', padL - 8); lbl.setAttribute('y', y + 4);
    lbl.setAttribute('text-anchor', 'end'); lbl.setAttribute('font-size', '10.5'); lbl.setAttribute('fill', mutedColor);
    lbl.textContent = `₹${Math.round(val / 100)}`;
    svg.append(lbl);
  }

  const fillMap = {
    baseline: coolColor,
    legitimate: okColor,
    flagged: badColor,
    neutral: mutedColor,
    total: coolColor,
  };

  bars.forEach((b, i) => {
    const x = padL + i * slotW + (slotW - barW) / 2;
    const yTop = yOf(b.end);
    const yBot = yOf(b.start);
    const h = Math.max(4, yBot - yTop);

    // Dashed step connector line to the next floating bar
    if (i < bars.length - 1 && b.cls !== 'total') {
      const nextX = padL + (i + 1) * slotW + (slotW - barW) / 2;
      const conn = document.createElementNS(ns, 'line');
      conn.setAttribute('x1', x + barW); conn.setAttribute('x2', nextX);
      conn.setAttribute('y1', yTop); conn.setAttribute('y2', yTop);
      conn.setAttribute('stroke', ruleStrong); conn.setAttribute('stroke-width', '1');
      conn.setAttribute('stroke-dasharray', '3 3');
      svg.append(conn);
    }

    const rect = document.createElementNS(ns, 'rect');
    rect.setAttribute('x', x); rect.setAttribute('y', yTop);
    rect.setAttribute('width', barW); rect.setAttribute('height', h);
    rect.setAttribute('rx', '2');
    rect.setAttribute('fill', fillMap[b.cls] || mutedColor);
    rect.setAttribute('data-wf-bar', '1');
    const tip = document.createElementNS(ns, 'title');
    tip.textContent = `${b.label}: ${fmtMoney(b.amt, impact.currency)} (${b.cls})`;
    rect.append(tip);
    svg.append(rect);

    const valTxt = document.createElementNS(ns, 'text');
    valTxt.setAttribute('x', x + barW / 2); valTxt.setAttribute('y', yTop - 7);
    valTxt.setAttribute('text-anchor', 'middle'); valTxt.setAttribute('font-size', '11');
    valTxt.setAttribute('font-weight', '500');
    valTxt.setAttribute('fill', b.cls === 'flagged' ? badColor : (b.cls === 'legitimate' ? okColor : textColor));
    valTxt.textContent = b.cls === 'total' || b.cls === 'baseline' ? fmtMoney(b.amt, impact.currency) : `+${fmtMoney(b.amt, impact.currency)}`;
    svg.append(valTxt);

    const xTxt = document.createElementNS(ns, 'text');
    xTxt.setAttribute('x', x + barW / 2); xTxt.setAttribute('y', height - 30);
    xTxt.setAttribute('text-anchor', 'middle'); xTxt.setAttribute('font-size', '10.5'); xTxt.setAttribute('fill', textColor);
    xTxt.textContent = b.label;
    svg.append(xTxt);

    const roleTxt = document.createElementNS(ns, 'text');
    roleTxt.setAttribute('x', x + barW / 2); roleTxt.setAttribute('y', height - 14);
    roleTxt.setAttribute('text-anchor', 'middle'); roleTxt.setAttribute('font-size', '9.5');
    roleTxt.setAttribute('fill', b.cls === 'flagged' ? badColor : (b.cls === 'legitimate' ? okColor : mutedColor));
    roleTxt.textContent = b.cls;
    svg.append(roleTxt);
  });

  return svg;
}

// ---------------- Atlas Audit Loop SVG ----------------
function buildAtlasLoopSvg() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 560 320');
  svg.setAttribute('class', 'atlas-loop-svg');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', 'Audit lifecycle: capture, compare, impact, verify');

  const node = (tag, attrs) => {
    const n = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
    return n;
  };

  // Concentric hairline rings around each stage
  const pts = [
    [280, 74, 'CAPTURE', 'dom + screenshot', 280, 32, 'middle'],
    [400, 160, 'COMPARE', 'expected vs actual', 424, 156, 'start'],
    [280, 246, 'IMPACT', 'exact integer paise', 280, 286, 'middle'],
    [160, 160, 'VERIFY', 'replay & pdf proof', 136, 156, 'end'],
  ];

  pts.forEach(([cx, cy]) => {
    svg.append(node('circle', { cx, cy, r: 64, fill: 'none', stroke: 'currentColor', 'stroke-opacity': '0.1', 'stroke-width': '1.2' }));
  });

  svg.append(node('polygon', {
    points: '280,74 400,160 280,246 160,160',
    fill: 'rgba(255,255,255,0.03)',
    stroke: 'currentColor',
    'stroke-opacity': '0.82',
    'stroke-width': '1.6',
    'stroke-linejoin': 'round',
  }));
  svg.append(node('path', {
    d: 'M216 160H344M280 116V204',
    stroke: 'currentColor',
    'stroke-opacity': '0.18',
    'stroke-width': '1.2',
    'stroke-dasharray': '2 4',
  }));
  svg.append(node('path', {
    d: 'M272 152l16 16M288 152l-16 16',
    stroke: 'currentColor',
    'stroke-opacity': '0.7',
    'stroke-width': '1.6',
  }));

  pts.forEach(([cx, cy, label, sub, lx, ly, anchor]) => {
    svg.append(node('circle', { cx, cy, r: 7.5, fill: '#101215', stroke: '#f59e0b', 'stroke-width': '2' }));
    const t1 = node('text', { class: 'lb', x: lx, y: ly, 'text-anchor': anchor });
    t1.textContent = label;
    svg.append(t1);
    const t2 = node('text', { class: 'cm', x: lx, y: ly + 17, 'text-anchor': anchor });
    const dlr = node('tspan', { class: 'dl' });
    dlr.textContent = '$ ';
    t2.append(dlr, document.createTextNode(sub));
    svg.append(t2);
  });

  return svg;
}

function trustGradeBadge(tg) {
  if (!tg || !tg.grade) return null;
  return el('span', {
    className: `grade-pill grade-${tg.grade}`,
    title: `${tg.label || ''} (${tg.score ?? ''}/100)`,
    textContent: `${tg.grade} · ${tg.score}`,
  });
}

let currentExportPayload = { text: '', filename: 'trapproof-export.txt' };
function openExportModal({ title, subtitle, text, filename, channels = [] }) {
  currentExportPayload = { text: String(text || ''), filename: filename || 'trapproof-export.txt' };
  const dlg = document.getElementById('export-dialog');
  if (!dlg) return;
  document.getElementById('export-title').textContent = title || 'Export Draft';
  document.getElementById('export-subtitle').textContent = subtitle || '';
  document.getElementById('export-body').textContent = currentExportPayload.text;

  const chBox = document.getElementById('export-channels');
  if (chBox) {
    if (Array.isArray(channels) && channels.length > 0) {
      chBox.hidden = false;
      chBox.replaceChildren(
        el('div', { className: 'filing-channels-title', textContent: 'Where to file / publish this draft' }),
        el('div', { className: 'filing-channels-grid' }, channels.map((c) =>
          el('a', {
            className: 'filing-channel-btn',
            href: c.url,
            target: '_blank',
            rel: 'noopener noreferrer',
          }, [
            el('strong', { textContent: c.name }),
            el('span', { textContent: c.desc }),
          ])
        ))
      );
    } else {
      chBox.hidden = true;
      chBox.replaceChildren();
    }
  }

  setDialogOrigin(dlg);
  dlg.showModal();
}

// ---------------- Findings View (Atlas / Lab Obsidian Bento) ----------------
function renderFindings(run) {
  const actions = document.getElementById('findings-actions');
  const root = document.getElementById('findings-content');
  if (!run) {
    actions.replaceChildren();
    root.replaceChildren(el('div', { className: 'empty-state', textContent: t('noRunYet') }));
    return;
  }

  const complaintBtn = el('button', { type: 'button', className: 'fn-dyn-btn fn-dyn-btn--complaint', textContent: 'Complaint Draft' });
  complaintBtn.addEventListener('click', async () => {
    const d = await apiJson(`/api/runs/${encodeURIComponent(run.id)}/complaint-draft`);
    openExportModal({
      title: 'CCPA / NCH Consumer Complaint Draft',
      subtitle: `${d.citation} · ${d.finding_count} flagged/review item(s)`,
      text: d.draft_text,
      filename: `trapproof-complaint-${run.id}.txt`,
      channels: d.filing_channels || [],
    });
  });
  const issueBtn = el('button', { type: 'button', className: 'fn-dyn-btn fn-dyn-btn--github', textContent: 'GitHub Issue' });
  issueBtn.addEventListener('click', async () => {
    const d = await apiJson(`/api/runs/${encodeURIComponent(run.id)}/issue-export`);
    openExportModal({
      title: 'PR-Ready GitHub Issue & Patch',
      subtitle: `${d.title} · Paste directly into GitHub Issues`,
      text: d.markdown,
      filename: `trapproof-issue-${run.id}.md`,
    });
  });
  const pdfLink = el('a', { className: 'fn-dyn-btn fn-dyn-btn--pdf', href: `/api/runs/${encodeURIComponent(run.id)}/report?format=pdf`, textContent: t('exportPdf') });
  actions.replaceChildren(complaintBtn, issueBtn, pdfLink);

  document.getElementById('findings-subtitle').textContent =
    `Run ${run.id} · Completed in ${((run.duration_ms || 0) / 1000).toFixed(2)}s · Rules v${run.rule_version}` +
    (run.parent_run_id ? ` · Replay of ${run.parent_run_id}` : '');

  const nodes = [];
  const impact = run.impact || {};
  const curr = impact.currency || 'INR';
  const flaggedAmt = Number(impact.potential_flagged_minor || 0);
  const allFindings = run.findings || [];

  // Replay verdict callout if this run is a re-test
  if (run.replay_comparison) {
    const rc = run.replay_comparison;
    nodes.push(
      el('div', { className: `replay-banner verdict-${rc.overall_verdict}` }, [
        el('div', {}, [
          el('strong', { style: 'font-size:1rem', textContent: `Fix & Verify Result: ${rc.overall_verdict.toUpperCase()}` }),
          el('div', { style: 'font-size:0.84rem', textContent: `Linked to original run ${rc.parent_run_id} · Flagged impact: ${fmtMoney(rc.old_flagged_minor, curr)} → ${fmtMoney(rc.new_flagged_minor, curr)}` }),
        ]),
        statusPill(rc.overall_verdict),
      ])
    );
  }

  // Atlas Bento Card 1: Wide Audit Loop + Live KPI Strip
  const loopKpis = el('div', { className: 'atlas-kpi-row' }, [
    el('div', { className: 'atlas-mini-kpi' }, [
      el('span', { textContent: t('baselinePrice') }),
      el('strong', { textContent: fmtMoney(impact.baseline_product_minor, curr) }),
    ]),
    el('div', { className: 'atlas-mini-kpi' }, [
      el('span', { textContent: t('disclosedCharges') }),
      el('strong', { textContent: fmtMoney(impact.valid_disclosed_charges_minor || 0, curr) }),
    ]),
    el('div', { className: `atlas-mini-kpi ${flaggedAmt > 0 ? 'is-flag' : 'is-ok'}` }, [
      el('span', { textContent: t('flaggedImpact') }),
      el('strong', { textContent: fmtMoney(flaggedAmt, curr) }),
    ]),
    el('div', { className: 'atlas-mini-kpi' }, [
      el('span', { textContent: t('finalTotal') }),
      el('strong', { textContent: fmtMoney(impact.final_checkout_minor, curr) }),
    ]),
  ]);

  const jumpBtn = el('button', { type: 'button', className: 'btn btn-outline', textContent: 'Jump to findings ↓' });
  jumpBtn.addEventListener('click', () => {
    document.getElementById('findings-detail-list')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });

  const loopCard = el('article', { className: 'atlas-card atlas-card--wide atlas-card--loop' }, [
    el('div', { className: 'atlas-card__fx', 'aria-hidden': 'true' }),
    el('div', { className: 'atlas-panel' }, [buildAtlasLoopSvg()]),
    el('div', { className: 'atlas-card__copy' }, [
      el('div', { style: 'display:flex;gap:8px;align-items:center;flex-wrap:wrap' }, [
        el('span', { className: 'meta-chip mono', textContent: `RUN ${run.id}` }),
        trustGradeBadge(run.trust_grade),
      ]),
      el('h2', { className: 'atlas-card__title' }, [el('em', { textContent: 'Audit' }), ' Pipeline']),
      el('p', { className: 'atlas-card__body', textContent: 'Every observation moves from live DOM capture through rule comparison, exact integer paise impact calculation, and verifiable evidence storage.' }),
      loopKpis,
      jumpBtn,
    ]),
  ]);

  // Atlas Bento Card 2: Stacked depth-faded findings preview list
  const topPreview = allFindings.slice(0, 3);
  const stackNodes = topPreview.length
    ? topPreview.map((f, i) => {
        const explainTopBtn = null;
        return el('div', { className: 'atlas-stack-item' }, [
          el('div', { className: 'atlas-stack-top' }, [
            el('strong', { textContent: f.category }),
            statusPill(f.status),
          ]),
          el('div', { className: 'atlas-stack-meta' }, [
            el('span', { textContent: `v${f.rule_version || '2.0.0'} · ${f.confidence_label || 'observed'}` }),
            el('span', { textContent: f.potential_impact_minor > 0 ? fmtMoney(f.potential_impact_minor, f.currency || curr) : 'signal' }),
          ]),
          explainTopBtn,
        ]);
      })
    : [el('div', { className: 'atlas-stack-item', textContent: 'No dark pattern flags recorded in this scan.' })];

  const evalCard = el('article', { className: 'atlas-card atlas-card--eval' }, [
    el('div', { className: 'atlas-card__fx', 'aria-hidden': 'true' }),
    el('div', { className: 'atlas-panel' }, [el('div', { className: 'atlas-stack' }, stackNodes)]),
    el('div', { className: 'atlas-card__copy' }, [
      el('h2', { className: 'atlas-card__title', textContent: 'Observations' }),
      el('p', { className: 'atlas-card__body', textContent: `${allFindings.length} rule check${allFindings.length === 1 ? '' : 's'} logged locally with plain-English explanations and suggested fixes.` }),
    ]),
  ]);

  // Atlas Bento Card 3: Waterfall SVG + dotted key/value summary rows (exact Lab train-card style)
  const svg = buildWaterfallSvg(impact);
  const kvRows = [
    ['baseline_minor', String(Number(impact.baseline_product_minor || 0))],
    ['disclosed_charges_minor', String(Number(impact.valid_disclosed_charges_minor || 0))],
    ['flagged_impact_minor', String(flaggedAmt)],
    ['final_checkout_minor', String(Number(impact.final_checkout_minor || 0))],
  ].map(([k, v]) => el('div', { className: 'atlas-kv-row' }, [
    el('span', { textContent: k }),
    el('i', { 'aria-hidden': 'true' }),
    el('strong', { textContent: v }),
  ]));

  const trainCard = el('article', { className: 'atlas-card atlas-card--train' }, [
    el('div', { className: 'atlas-card__fx', 'aria-hidden': 'true' }),
    el('div', { className: 'atlas-panel' }, [
      svg || el('div', { className: 'empty-state', style: 'border:0;padding:1.5rem 0', textContent: 'Extension scan — no checkout price waterfall captured.' }),
      el('div', { className: 'atlas-kv-list' }, kvRows),
    ]),
    el('div', { className: 'atlas-card__copy' }, [
      el('h2', { className: 'atlas-card__title' }, [el('em', { textContent: 'Paise' }), ' Impact']),
      el('p', { className: 'atlas-card__body', textContent: impact.reconciled === false ? 'Totals flagged as unreconciled; review raw line items below.' : 'Reconciled with exact integer arithmetic so rounding never masks hidden charges.' }),
    ]),
  ]);

  nodes.push(el('div', { className: 'atlas-grid' }, [loopCard, evalCard, trainCard]));

  // Detailed Findings Cards (with Staggered Reveal, Liquid Heart Bookmark & Search Filter)
  const artifactsById = Object.fromEntries((run.artifacts || []).map((a) => [a.artifact_id, a]));
  const q = state.searchQuery;
  const visibleFindings = allFindings.filter((f) => {
    if (!q) return true;
    return `${f.category} ${f.status} ${f.actual} ${f.explanation}`.toLowerCase().includes(q);
  });

  nodes.push(
    el('div', { id: 'findings-detail-list', className: 'atlas-findings-head' }, [
      el('h2', { textContent: `All findings (${visibleFindings.length})` }),
      el('span', { className: 'mono tone-muted', textContent: `${(run.artifacts || []).length} SHA-256 artifacts` }),
    ])
  );

  visibleFindings.forEach((f, idx) => {
    const thumbs = (f.evidence_refs || [])
      .map((id) => artifactsById[id])
      .filter((a) => a && a.mime_type === 'image/png')
      .map((a) => {
        const btn = el('button', { type: 'button', className: 'thumb-btn' }, [
          el('img', { src: `/api/artifacts/${encodeURIComponent(a.artifact_id)}`, alt: a.label }),
          el('div', { className: 'thumb-cap', textContent: a.label }),
        ]);
        btn.addEventListener('click', () => openLightbox(a.artifact_id, a.label, `SHA-256: ${a.sha256} · Redacted`));
        return btn;
      });

    const heartBtn = createLiquidHeartButton(f.id);
    const retestBtn = el('button', { type: 'button', className: 'btn btn-teal btn-magnetic', textContent: `↻ ${t('retestBtn')}` });
    retestBtn.addEventListener('click', () => triggerRetestFinding(f.id));

    nodes.push(
      el('article', { className: `finding-card card-${f.status} stagger-item`, style: `--stagger-i:${Math.min(idx, 8)}` }, [
        el('div', { className: 'finding-head' }, [
          el('div', { className: 'finding-title' }, [
            statusPill(f.status),
            el('h3', { textContent: f.category }),
            el('span', { className: 'meta-chip', textContent: `Confidence: ${f.confidence_label}` }),
            el('span', { className: 'meta-chip mono', textContent: `v${f.rule_version}` }),
            f.potential_impact_minor > 0 ? el('span', { className: 'meta-chip', style: 'background:var(--flag-bg);color:var(--flag)', textContent: fmtMoney(f.potential_impact_minor, f.currency || 'INR') }) : null,
          ]),
          el('div', { className: 'btn-row' }, [heartBtn, retestBtn]),
        ]),
        el('p', { style: 'margin:0 0 0.5rem;font-size:var(--text-sm)', textContent: f.explanation }),
        el('div', { className: 'diff-grid' }, [
          el('div', { className: 'diff-box' }, [
            el('strong', { textContent: 'Expected Behavior' }),
            el('span', { textContent: f.expected }),
          ]),
          el('div', { className: 'diff-box' }, [
            el('strong', { textContent: 'Observed Actual Behavior' }),
            el('span', { textContent: f.actual }),
          ]),
          el('div', { className: 'diff-box' }, [
            el('strong', { textContent: 'Confidence Reason' }),
            el('span', { textContent: f.confidence_reason }),
          ]),
          el('div', { className: 'diff-box' }, [
            el('strong', { textContent: 'Suggested Fix' }),
            el('span', { textContent: f.suggested_fix }),
          ]),
        ]),
        el('div', { className: 'mono', style: 'color:var(--muted);font-size:var(--text-xs);margin-top:0.35rem', textContent: `Locator: ${f.locator || '—'} · Alternative: ${f.legitimate_alternative}` }),
        thumbs.length > 0 ? el('div', { className: 'evidence-thumbs' }, thumbs) : null,
      ])
    );
  });

  if (visibleFindings.length === 0) {
    nodes.push(el('div', { className: 'empty-state', textContent: 'No findings match your current search.' }));
  }

  root.replaceChildren(...nodes);
  bindMagneticButtons(root);
  animateScrollCards(root);
  animateWaterfallBars(root.querySelector('.waterfall-svg'));
  notifyLayoutChange();
}

// ---------------- Proof Replay 2.0 ----------------
async function triggerReplayFull(runId) {
  const res = await apiJson(`/api/runs/${encodeURIComponent(runId)}/replay`, { method: 'POST' });
  watchRun(res.id);
  switchView('live');
}

async function triggerRetestFinding(findingId) {
  const res = await apiJson(`/api/findings/${encodeURIComponent(findingId)}/retest`, { method: 'POST' });
  watchRun(res.id);
  switchView('live');
}

async function renderReplay(run) {
  const renderToken = ++state.replayRenderToken;
  const actions = document.getElementById('replay-actions');
  const root = document.getElementById('replay-content');
  if (!run) {
    actions.replaceChildren();
    root.replaceChildren(el('div', { className: 'empty-state', textContent: t('noRunYet') }));
    return;
  }

  const replayBtn = el('button', { type: 'button', className: 'btn btn-primary', textContent: t('replayBtn') });
  replayBtn.addEventListener('click', () => triggerReplayFull(run.id));
  const backBtn = el('button', { type: 'button', className: 'btn btn-outline', textContent: 'Back to overview' });
  backBtn.addEventListener('click', () => switchView('setup'));
  actions.replaceChildren(backBtn, replayBtn);

  const nodes = [];

  if (!run.replay_comparison) {
    nodes.push(
      el('div', { className: 'alert-box alert-info', style: 'display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap' }, [
        el('span', { textContent: 'Re-scan a page from the Chrome extension after fixes to compare Before vs After here.' }),
        el('span', { className: 'mono', textContent: `Viewing ${run.id}` }),
      ])
    );
  }

  // Show Original vs Re-test table & interactive slider if linked to parent
  if (run.replay_comparison) {
    const rc = run.replay_comparison;
    nodes.push(
      el('div', { className: `replay-banner verdict-${rc.overall_verdict}` }, [
        el('div', {}, [
          el('strong', { style: 'font-size:1.05rem', textContent: `Original (${rc.parent_run_id}) → Re-test (${run.id})` }),
          el('div', { style: 'font-size:0.86rem', textContent: `Verdict: ${rc.overall_verdict.toUpperCase()} · Flagged impact: ${fmtMoney(rc.old_flagged_minor)} → ${fmtMoney(rc.new_flagged_minor)}` }),
        ]),
        statusPill(rc.overall_verdict),
      ])
    );

    // Interactive Before vs After screenshot slider
    try {
      const parentRun = await apiJson(`/api/runs/${encodeURIComponent(rc.parent_run_id)}`);
      if (renderToken !== state.replayRenderToken) return; // ECC click-path-audit async race guard
      const pickArt = (r, step) => {
        const o = (r.observations || []).find((x) => x.step === step && x.artifact_id);
        return o ? o.artifact_id : null;
      };
      const beforeArt = pickArt(parentRun, 'product_a');
      const afterArt = pickArt(run, 'product_a');
      if (beforeArt && afterArt) {
        const sliderBox = el('div', { className: 'compare-slider' }, [
          el('img', { src: `/api/artifacts/${encodeURIComponent(afterArt)}`, alt: 'Re-test run product screenshot' }),
          el('img', { className: 'compare-after', src: `/api/artifacts/${encodeURIComponent(beforeArt)}`, alt: 'Original run product screenshot' }),
          el('div', { className: 'compare-divider' }),
          el('div', { className: 'compare-handle', textContent: '‹›' }),
          el('span', { className: 'compare-badge left', textContent: 'Before' }),
          el('span', { className: 'compare-badge right', textContent: 'After' }),
        ]);
        const range = el('input', {
          type: 'range',
          className: 'compare-range',
          min: '0',
          max: '100',
          value: '50',
          'aria-label': 'Compare original and re-test screenshots',
        });
        range.addEventListener('input', () => {
          sliderBox.style.setProperty('--split', `${range.value}%`);
        });
        nodes.push(
          el('div', { className: 'card compare-slider-wrap' }, [
            el('h2', { textContent: 'Interactive Before vs After Visual Diff' }),
            el('p', { style: 'margin:0 0 0.65rem;font-size:0.84rem;color:var(--muted)', textContent: 'Drag the slider (or use Left/Right arrow keys) to compare the original deceptive storefront against the re-tested storefront.' }),
            sliderBox,
            range,
          ])
        );
      }
    } catch { /* parent may have been deleted */ }

    const rows = (rc.comparisons || []).map((c) =>
      el('tr', {}, [
        el('td', { style: 'font-weight:600', textContent: c.category }),
        el('td', {}, [statusPill(c.old_status)]),
        el('td', {}, [statusPill(c.new_status)]),
        el('td', { className: 'num-col', textContent: `${fmtMoney(c.old_impact_minor)} → ${fmtMoney(c.new_impact_minor)}` }),
        el('td', {}, [statusPill(c.verdict)]),
      ])
    );
    nodes.push(
      el('div', { className: 'card' }, [
        el('h2', { textContent: 'Rule-by-Rule Fix & Verify Diff' }),
        el('div', { className: 'table-wrapper', tabindex: '0', role: 'region', 'aria-label': 'Replay comparison' }, [
          el('table', { className: 'data-table' }, [
            el('thead', {}, [el('tr', {}, [
              el('th', { scope: 'col', textContent: 'Rule' }),
              el('th', { scope: 'col', textContent: 'Original' }),
              el('th', { scope: 'col', textContent: 'Re-test' }),
              el('th', { scope: 'col', textContent: 'Impact Delta' }),
              el('th', { scope: 'col', textContent: 'Verdict' }),
            ])]),
            el('tbody', {}, rows),
          ]),
        ]),
      ])
    );
  }

  // Side-by-side Session A vs Session B evidence
  const obsA = (run.observations || []).find((o) => o.step === 'product_a');
  const obsB = (run.observations || []).find((o) => o.step === 'product_b');
  const artifactsById = Object.fromEntries((run.artifacts || []).map((a) => [a.artifact_id, a]));

  const buildSessionCard = (title, obs) => {
    const art = obs?.artifact_id ? artifactsById[obs.artifact_id] : null;
    const kids = [
      el('h3', { textContent: title }),
      obs
        ? el('div', { className: 'diff-box', style: 'margin-bottom:0.65rem' }, [
            el('div', { className: 'mono', textContent: `Context ID: ${obs.session}` }),
            el('div', { className: 'mono', textContent: `Observed: ${fmtShortTime(obs.observed_at)}` }),
            el('div', { className: 'mono', textContent: `Remaining: ${obs.timer_remaining_ms !== null && obs.timer_remaining_ms !== undefined ? (obs.timer_remaining_ms / 1000).toFixed(1) + 's' : 'n/a'}` }),
            el('div', { className: 'mono', style: 'font-weight:500;color:var(--color-ink)', textContent: `Expiry: ${obs.timer_end ? fmtShortTime(obs.timer_end) : 'n/a'}` }),
          ])
        : el('p', { style: 'color:var(--muted)', textContent: 'Session not captured in this run.' }),
    ];
    if (art) {
      const btn = el('button', { type: 'button', className: 'thumb-btn', style: 'width:100%' }, [
        el('img', { src: `/api/artifacts/${encodeURIComponent(art.artifact_id)}`, alt: art.label, style: 'height:240px' }),
        el('div', { className: 'thumb-cap', textContent: `${art.label} · SHA-256: ${art.sha256.slice(0, 12)}…` }),
      ]);
      btn.addEventListener('click', () => openLightbox(art.artifact_id, art.label, `SHA-256: ${art.sha256}`));
      kids.push(btn);
    }
    return el('div', { className: 'card' }, kids);
  };

  nodes.push(
    el('div', { className: 'replay-grid' }, [
      buildSessionCard('Session A (Initial Isolated Context)', obsA),
      buildSessionCard('Session B (Fresh Isolated Context After Delay)', obsB),
    ])
  );

  // If this run has child re-tests, link them
  if ((run.child_retests || []).length > 0) {
    nodes.push(
      el('div', { className: 'card' }, [
        el('h2', { textContent: 'Linked Re-test Runs' }),
        el('div', { className: 'btn-row' }, run.child_retests.map((cr) => {
          const btn = el('button', { type: 'button', className: 'btn btn-outline', textContent: `${cr.id} (${cr.replay_comparison?.overall_verdict || cr.status})` });
          btn.addEventListener('click', () => {
            watchRun(cr.id);
            switchView('findings');
          });
          return btn;
        })),
      ])
    );
  }

  if (renderToken !== state.replayRenderToken) return; // ECC click-path-audit async race guard
  root.replaceChildren(...nodes);
  animateScrollCards(root);
  notifyLayoutChange();
}

// ---------------- History (Vault Console matching recording) ----------------
function classifyRunState(r) {
  const c = r.finding_counts || {};
  if (c.FLAG > 0) return { key: 'flag', label: 'FLAGGED', cls: 'is-flag' };
  if (c.REVIEW > 0) return { key: 'review', label: 'REVIEW', cls: 'is-review' };
  return { key: 'clear', label: 'CLEAR', cls: 'is-clean' };
}

function renderHistoryTable(allRuns) {
  const root = document.getElementById('history-content');
  const q = state.searchQuery;
  const fKey = state.historyFilter || 'all';

  const matchesFilter = (r) => {
    const st = classifyRunState(r).key;
    if (fKey === 'flagged') return st === 'flag';
    if (fKey === 'review') return st === 'review';
    if (fKey === 'clear') return st === 'clear';
    if (fKey === 'extension') return r.flow_id === 'extension_scan';
    if (fKey === 'audit') return r.flow_id !== 'extension_scan';
    return true;
  };

  const runs = allRuns.filter((r) => {
    if (!matchesFilter(r)) return false;
    if (!q) return true;
    return `${r.id} ${r.flow_id} ${r.target || ''} ${r.status} ${JSON.stringify(r.finding_counts || {})}`.toLowerCase().includes(q);
  });

  const filters = [
    ['all', 'All scans', allRuns.length],
    ['flagged', 'Flagged', allRuns.filter((r) => classifyRunState(r).key === 'flag').length],
    ['review', 'Review', allRuns.filter((r) => classifyRunState(r).key === 'review').length],
    ['clear', 'Clear', allRuns.filter((r) => classifyRunState(r).key === 'clear').length],
    ['extension', 'Extension', allRuns.filter((r) => r.flow_id === 'extension_scan').length],
    ['audit', 'Full audits', allRuns.filter((r) => r.flow_id !== 'extension_scan').length],
    ['leaderboard', 'Leaderboard', '★'],
    ['pricewatch', 'Price Watch', '₹'],
  ];

  const railButtons = filters.map(([key, label, count]) => {
    const btn = el('button', {
      type: 'button',
      className: `vault-filter-btn${fKey === key ? ' is-active' : ''}`,
      'aria-pressed': String(fKey === key),
    }, [
      el('span', { textContent: label }),
      el('small', { textContent: String(count) }),
    ]);
    btn.addEventListener('click', () => {
      state.historyFilter = key;
      state.vaultToastTitle = label;
      state.vaultToastSub = key === 'leaderboard'
        ? 'Anonymized hostnames only'
        : (key === 'pricewatch' ? 'Fake-discount MRP tracker' : `${count} matching record${count === 1 ? '' : 's'}`);
      renderHistoryTable(allRuns);
    });
    return btn;
  });

  if (fKey === 'leaderboard') {
    const wrap = el('div', { className: 'empty-state', textContent: 'Loading domain leaderboard…' });
    const shell = el('div', { className: 'vault-shell' }, [
      el('div', { className: 'vault-chrome' }, [
        el('span', { className: 'vault-dots', 'aria-hidden': 'true' }, [el('i'), el('i'), el('i')]),
        el('span', { className: 'vault-path', textContent: 'trapproof://leaderboard · anonymized hostnames only' }),
      ]),
      el('div', { className: 'vault-body' }, [
        el('aside', { className: 'vault-rail', 'aria-label': 'History filters' }, [
          el('div', { className: 'vault-rail-title', textContent: 'Local Vault' }),
          ...railButtons,
        ]),
        el('div', { className: 'vault-main' }, [
          el('div', { className: 'vault-main-head' }, [el('h1', { textContent: 'Transparency Leaderboard' })]),
          wrap,
          el('div', { className: 'vault-toast', role: 'status', 'aria-live': 'polite' }, [
            el('strong', { textContent: state.vaultToastTitle }),
            el('span', { textContent: state.vaultToastSub }),
          ]),
        ]),
      ]),
    ]);
    root.replaceChildren(shell);
    apiJson('/api/leaderboard').then((d) => {
      const doms = d.domains || [];
      if (!doms.length) {
        wrap.textContent = 'No scans recorded yet.';
        return;
      }
      const tbl = el('div', { className: 'vault-table-wrap' }, [
        el('table', { className: 'vault-table' }, [
          el('thead', {}, [el('tr', {}, [
            el('th', { textContent: 'Domain' }),
            el('th', { textContent: 'Scans' }),
            el('th', { textContent: 'Flags' }),
            el('th', { textContent: 'Reviews' }),
            el('th', { textContent: 'Avg Grade' }),
          ])]),
          el('tbody', {}, doms.map((x) => el('tr', {}, [
            el('td', { className: 'mono', textContent: x.domain }),
            el('td', { className: 'mono', textContent: String(x.scans_count) }),
            el('td', { className: 'mono', textContent: String(x.flagged_count) }),
            el('td', { className: 'mono', textContent: String(x.review_count) }),
            el('td', {}, [trustGradeBadge({ grade: x.avg_grade, score: x.avg_trust_score, label: 'Domain average' })]),
          ]))),
        ]),
      ]);
      wrap.replaceWith(tbl);
    }).catch(() => { wrap.textContent = 'Could not load leaderboard.'; });
    return;
  }

  if (fKey === 'pricewatch') {
    const urlIn = el('input', { type: 'url', placeholder: 'Product URL (e.g. https://shop.in/item-1)', 'aria-label': 'Product URL' });
    const priceIn = el('input', { type: 'text', placeholder: 'Price (e.g. ₹1499)', 'aria-label': 'Current selling price' });
    const mrpIn = el('input', { type: 'text', placeholder: 'MRP (optional, e.g. ₹2999)', 'aria-label': 'Strikethrough MRP' });
    const checkBtn = el('button', { type: 'button', className: 'btn btn-primary', textContent: 'Check & Save' });
    const resultBox = el('div', { style: 'margin-bottom:12px' });
    const listWrap = el('div', { className: 'empty-state', textContent: 'Loading price history…' });

    const reloadPrices = () => {
      apiJson('/api/prices/history?limit=25').then((d) => {
        const obs = d.observations || [];
        if (!obs.length) {
          listWrap.textContent = 'No prices recorded yet. Enter a product URL & price above or scan from Chrome extension.';
          return;
        }
        const tbl = el('div', { className: 'vault-table-wrap' }, [
          el('table', { className: 'vault-table' }, [
            el('thead', {}, [el('tr', {}, [
              el('th', { textContent: 'Product URL' }),
              el('th', { textContent: 'Price' }),
              el('th', { textContent: 'MRP' }),
              el('th', { textContent: 'Recorded' }),
            ])]),
            el('tbody', {}, obs.map((o) => el('tr', {}, [
              el('td', { className: 'mono', textContent: o.canonical_url }),
              el('td', { className: 'mono', textContent: fmtMoney(o.price_minor, 'INR') }),
              el('td', { className: 'mono', textContent: o.mrp_minor ? fmtMoney(o.mrp_minor, 'INR') : '—' }),
              el('td', { textContent: fmtShortTime(o.observed_at) }),
            ]))),
          ]),
        ]);
        listWrap.replaceChildren(tbl);
      }).catch(() => { listWrap.textContent = 'Could not load price history.'; });
    };

    checkBtn.addEventListener('click', async () => {
      if (!urlIn.value.trim() || !priceIn.value.trim()) return;
      try {
        const res = await apiJson('/api/prices/check', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: urlIn.value.trim(), price_text: priceIn.value.trim(), mrp_text: mrpIn.value.trim() || null }),
        });
        resultBox.replaceChildren(el('div', { className: `alert-box ${res.status === 'FLAG' ? 'alert-error' : 'alert-info'}`, textContent: `${res.status}: ${res.verdict}` }));
        reloadPrices();
      } catch (err) {
        resultBox.replaceChildren(el('div', { className: 'alert-box alert-error', textContent: err.message }));
      }
    });

    const shell = el('div', { className: 'vault-shell' }, [
      el('div', { className: 'vault-chrome' }, [
        el('span', { className: 'vault-dots', 'aria-hidden': 'true' }, [el('i'), el('i'), el('i')]),
        el('span', { className: 'vault-path', textContent: 'trapproof://price-watch · fake discount detector' }),
      ]),
      el('div', { className: 'vault-body' }, [
        el('aside', { className: 'vault-rail', 'aria-label': 'History filters' }, [
          el('div', { className: 'vault-rail-title', textContent: 'Local Vault' }),
          ...railButtons,
        ]),
        el('div', { className: 'vault-main' }, [
          el('div', { className: 'vault-main-head' }, [el('h1', { textContent: 'Price Watch' })]),
          el('div', { className: 'price-form-row' }, [urlIn, priceIn, mrpIn, checkBtn]),
          resultBox,
          listWrap,
        ]),
      ]),
    ]);
    root.replaceChildren(shell);
    reloadPrices();
    return;
  }

  const rows = runs.map((r) => {
    const st = classifyRunState(r);
    const counts = r.finding_counts || {};
    const totalFlags = (counts.FLAG || 0) + (counts.REVIEW || 0);
    const flaggedAmt = r.impact?.potential_flagged_minor;

    const viewBtn = el('button', {
      type: 'button',
      className: 'btn btn-outline',
      style: 'padding:0.28rem 0.6rem;min-block-size:30px;font-size:0.76rem',
      textContent: 'View',
    });
    viewBtn.addEventListener('click', async () => {
      state.vaultToastTitle = 'Report loaded';
      state.vaultToastSub = `${r.id} ready`;
      const detail = await apiJson(`/api/runs/${encodeURIComponent(r.id)}`);
      state.currentRunId = r.id;
      state.currentRun = detail;
      renderFindings(detail);
      renderReplay(detail);
      switchView('findings');
    });

    const delBtn = el('button', {
      type: 'button',
      className: 'btn btn-danger',
      style: 'padding:0.28rem 0.6rem;min-block-size:30px;font-size:0.76rem',
      textContent: 'Delete',
    });
    delBtn.addEventListener('click', () => {
      state.pendingDeleteRunId = r.id;
      const delDlg = document.getElementById('delete-dialog');
      setDialogOrigin(delDlg, delBtn);
      delDlg.showModal();
    });

    return el('tr', {}, [
      el('td', { className: 'mono', textContent: r.id }),
      el('td', { textContent: r.flow_id === 'extension_scan' ? 'Extension' : 'Audit' }),
      el('td', { textContent: r.target || r.flow_id }),
      el('td', { className: 'mono', textContent: totalFlags > 0 ? `${totalFlags} clue${totalFlags === 1 ? '' : 's'}` : '0 clues' }),
      el('td', { className: 'mono', textContent: flaggedAmt !== undefined && flaggedAmt !== null ? fmtMoney(flaggedAmt, r.impact?.currency || 'INR') : '—' }),
      el('td', {}, [trustGradeBadge(r.trust_grade) || el('span', { className: 'mono tone-muted', textContent: '—' })]),
      el('td', {}, [el('span', { className: `vault-state ${st.cls}`, textContent: st.label })]),
      el('td', {}, [el('div', { className: 'btn-row' }, [viewBtn, delBtn])]),
    ]);
  });

  const refreshBtn = el('button', {
    type: 'button',
    className: 'btn btn-outline',
    style: 'padding:0.36rem 0.8rem;min-block-size:32px;font-size:0.78rem',
    textContent: 'REFRESH',
  });
  refreshBtn.addEventListener('click', () => {
    state.vaultToastTitle = 'Synced';
    state.vaultToastSub = 'Local SQLite refreshed';
    loadHistory();
  });

  const mainContent = runs.length === 0
    ? el('div', { className: 'empty-state', textContent: q ? 'No scans match your search query.' : 'No scans stored under this filter yet.' })
    : el('div', { className: 'vault-table-wrap', tabindex: '0', role: 'region', 'aria-label': 'Saved audit history' }, [
        el('table', { className: 'vault-table' }, [
          el('thead', {}, [el('tr', {}, [
            el('th', { scope: 'col', textContent: 'Run' }),
            el('th', { scope: 'col', textContent: 'Source' }),
            el('th', { scope: 'col', textContent: 'Site / Target' }),
            el('th', { scope: 'col', textContent: 'Findings' }),
            el('th', { scope: 'col', textContent: 'Flagged' }),
            el('th', { scope: 'col', textContent: 'Grade' }),
            el('th', { scope: 'col', textContent: 'State' }),
            el('th', { scope: 'col', textContent: 'Actions' }),
          ])]),
          el('tbody', {}, rows),
        ]),
      ]);

  const shell = el('div', { className: 'vault-shell stagger-item', style: '--stagger-i:0' }, [
    el('div', { className: 'vault-chrome' }, [
      el('span', { className: 'vault-dots', 'aria-hidden': 'true' }, [el('i'), el('i'), el('i')]),
      el('span', { className: 'vault-path', textContent: 'sqlite://trapproof/local.db · read/write' }),
    ]),
    el('div', { className: 'vault-body' }, [
      el('aside', { className: 'vault-rail', 'aria-label': 'History filters' }, [
        el('div', { className: 'vault-rail-title', textContent: 'Local Vault' }),
        ...railButtons,
      ]),
      el('div', { className: 'vault-main' }, [
        el('div', { className: 'vault-main-head' }, [
          el('h1', { textContent: 'Audit History' }),
          refreshBtn,
        ]),
        mainContent,
        el('div', { className: 'vault-toast', role: 'status', 'aria-live': 'polite' }, [
          el('strong', { textContent: state.vaultToastTitle }),
          el('span', { textContent: state.vaultToastSub }),
        ]),
      ]),
    ]),
  ]);

  root.replaceChildren(shell);
  animateScrollCards(root);
  notifyLayoutChange();
}

async function loadHistory() {
  const root = document.getElementById('history-content');
  renderSkeleton(root, 3);
  try {
    const data = await apiJson('/api/runs?limit=50');
    state.historyRunsCache = data.runs || [];
    renderHistoryTable(state.historyRunsCache);
  } catch (err) {
    root.replaceChildren(el('div', { className: 'alert-box alert-error', textContent: err.message }));
  }
}

// ---------------- Benchmark ----------------
async function loadBenchmark() {
  const root = document.getElementById('benchmark-content');
  renderSkeleton(root, 3);
  try {
    const data = await apiJson('/api/benchmark/latest');
    if (!data.available) {
      root.replaceChildren(
        el('div', { className: 'empty-state' }, [
          el('p', { style: 'margin-top:0;font-weight:500;color:var(--color-ink)', textContent: data.message }),
          el('code', { className: 'mono', textContent: '.venv/bin/python -m tests.benchmark_cases' }),
        ])
      );
      return;
    }

    const rep = data.report;
    const m = rep.metrics || {};
    const kpis = el('div', { className: 'kpi-grid' }, [
      el('div', { className: 'kpi-card kpi-pass' }, [
        el('div', { className: 'kpi-label', textContent: 'Precision' }),
        el('div', { className: 'kpi-value', textContent: m.precision !== null ? `${(m.precision * 100).toFixed(1)}%` : 'n/a' }),
        el('div', { className: 'kpi-sub', textContent: `TP=${m.tp} / (TP+FP=${m.tp + m.fp})` }),
      ]),
      el('div', { className: 'kpi-card kpi-pass' }, [
        el('div', { className: 'kpi-label', textContent: 'Recall' }),
        el('div', { className: 'kpi-value', textContent: m.recall !== null ? `${(m.recall * 100).toFixed(1)}%` : 'n/a' }),
        el('div', { className: 'kpi-sub', textContent: `TP=${m.tp} / (TP+FN=${m.tp + m.fn})` }),
      ]),
      el('div', { className: 'kpi-card' }, [
        el('div', { className: 'kpi-label', textContent: 'Cases Passed Spec' }),
        el('div', { className: 'kpi-value', textContent: `${rep.cases_passed}/${rep.total_cases}` }),
        el('div', { className: 'kpi-sub', textContent: `FP=${m.fp} · FN=${m.fn} · TN=${m.tn}` }),
      ]),
      el('div', { className: 'kpi-card' }, [
        el('div', { className: 'kpi-label', textContent: 'Runtime' }),
        el('div', { className: 'kpi-value', textContent: `${(rep.total_duration_ms / 1000).toFixed(1)}s` }),
        el('div', { className: 'kpi-sub', textContent: `Synthetic-only · ${rep.executed_at?.slice(0, 19)}Z` }),
      ]),
    ]);

    const rows = (rep.results || []).map((c) =>
      el('tr', {}, [
        el('td', { className: 'mono', style: 'font-weight:700', textContent: c.case_id }),
        el('td', { textContent: c.scenario }),
        el('td', { className: 'mono', textContent: c.expected }),
        el('td', { className: 'mono', textContent: c.actual }),
        el('td', {}, [statusPill(c.passed ? 'PASS' : 'FLAG')]),
        el('td', { className: 'num-col', textContent: `${(c.duration_ms / 1000).toFixed(2)}s` }),
      ])
    );

    root.replaceChildren(
      el('div', { className: 'alert-box alert-info', textContent: (rep.disclosure || 'Measured blind runs against synthetic Simulator test cases. Detector never saw expected labels.').replace(/TrapLab/gi, 'Simulator') }),
      kpis,
      el('div', { className: 'card' }, [
        el('h2', { textContent: 'Case-by-Case Results (T01–T22)' }),
        el('div', { className: 'table-wrapper', tabindex: '0', role: 'region', 'aria-label': 'Benchmark cases' }, [
          el('table', { className: 'data-table' }, [
            el('thead', {}, [el('tr', {}, [
              el('th', { scope: 'col', textContent: 'ID' }),
              el('th', { scope: 'col', textContent: 'Scenario' }),
              el('th', { scope: 'col', textContent: 'Expected' }),
              el('th', { scope: 'col', textContent: 'Measured Actual' }),
              el('th', { scope: 'col', textContent: 'Match' }),
              el('th', { scope: 'col', textContent: 'Time' }),
            ])]),
            el('tbody', {}, rows),
          ]),
        ]),
      ])
    );
    animateScrollCards(root);
    notifyLayoutChange();
  } catch (err) {
    root.replaceChildren(el('div', { className: 'alert-box alert-error', textContent: err.message }));
  }
}

// ---------------- Flow Recorder (P1) ----------------
const SAMPLE_CUSTOM_FLOW = {
  flow_id: 'custom_quick_audit',
  version: '1.0.0',
  name: 'Custom Quick Check (A + B + C)',
  description: 'Owner-configured declarative JSON flow — safe allowlisted actions only.',
  target_path: '/traplab/product.html',
  product_sku: 'TP-AUDIO-999',
  rules: ['false_urgency', 'basket_sneaking', 'drip_pricing'],
  safety: { stop_before_purchase: true, allow_form_typing: false, max_steps: 8, timeout_ms: 12000 },
  steps: [
    { id: 'open_product', action: 'navigate', locator: 'body', expected_page: 'product.html', timeout_ms: 10000 },
    { id: 'check_timer', action: 'inspect', locator: "[data-role='offer-timer']", expected_page: 'product.html', timeout_ms: 8000 },
    { id: 'add_item', action: 'click', locator: "[data-role='add-to-cart']", expected_page: 'cart.html', timeout_ms: 10000 },
    { id: 'inspect_checkout', action: 'inspect', locator: "[data-role='checkout-summary']", expected_page: 'checkout.html', timeout_ms: 12000 },
  ],
};

// ---------------- Live Latest Record Panel (Console Stage Right Column) ----------------
let latestRunPromise = null;

async function ensureLatestRunLoaded(renderView) {
  if (state.currentRun) {
    if (renderView === 'findings') renderFindings(state.currentRun);
    if (renderView === 'replay') renderReplay(state.currentRun);
    return state.currentRun;
  }
  if (!latestRunPromise) {
    latestRunPromise = (async () => {
      try {
        const list = await apiJson('/api/runs?limit=1');
        const latest = (list.runs || [])[0];
        if (!latest) return null;
        const detail = await apiJson(`/api/runs/${encodeURIComponent(latest.id)}`);
        if (!state.currentRun) {
          state.currentRunId = detail.id;
          state.currentRun = detail;
        }
        return state.currentRun;
      } catch {
        return null;
      } finally {
        latestRunPromise = null;
      }
    })();
  }
  const run = await latestRunPromise;
  if (renderView === 'findings' && state.activeView === 'findings') renderFindings(run);
  if (renderView === 'replay' && state.activeView === 'replay') renderReplay(run);
  return run;
}

async function loadLatestRecordPanel() {
  const body = document.getElementById('latest-record-body');
  const titleEl = document.getElementById('latest-record-title');
  const verEl = document.getElementById('latest-record-version');
  if (!body) {
    await ensureLatestRunLoaded(state.activeView);
    return;
  }

  try {
    const list = await apiJson('/api/runs?limit=1');
    const latest = (list.runs || [])[0];
    if (!latest) {
      body.replaceChildren(
        el('div', { className: 'empty-state', style: 'border:none;border-radius:0' }, [
          el('p', { style: 'margin:0;color:var(--color-ink-2)', textContent: 'No audit records yet.' }),
          el('p', { style: 'margin:6px 0 0;font-size:var(--text-xs)', textContent: 'Run an experiment on the left to capture live browser evidence.' }),
        ])
      );
      return;
    }

    const detail = await apiJson(`/api/runs/${encodeURIComponent(latest.id)}`);
    if (!state.currentRun) {
      state.currentRunId = detail.id;
      state.currentRun = detail;
    }
    const impact = detail.impact || {};
    const curr = impact.currency || 'INR';
    const baseAmt = Number(impact.baseline_product_minor || 0);
    const finalAmt = Number(impact.final_checkout_minor || 0);
    const flaggedAmt = Number(impact.potential_flagged_minor || 0);

    if (titleEl) {
      titleEl.textContent = detail.flow_id === 'extension_scan'
        ? `Extension scan · ${detail.target}`
        : (detail.flow_id === 'full_audit' ? 'Full shopping audit' : detail.flow_id);
    }
    if (verEl) verEl.textContent = `Rules v${detail.rule_version || '2.0.0'}`;

    const isExt = detail.flow_id === 'extension_scan';
    const flaggedCount = (detail.findings || []).filter((f) => f.status === 'FLAG').length;
    const reviewCount = (detail.findings || []).filter((f) => f.status === 'REVIEW').length;

    const readingStrip = isExt
      ? el('div', { className: 'reading-strip' }, [
          el('div', {}, [
            el('span', { className: 'record-meta-label', textContent: detail.target || 'Live shopping tab' }),
            el('div', { className: 'reading-big', textContent: flaggedCount > 0 ? `${flaggedCount} Flag${flaggedCount === 1 ? '' : 's'}` : (reviewCount > 0 ? `${reviewCount} Review` : 'Clear') }),
          ]),
          el('div', { className: `reading-delta${flaggedCount === 0 ? ' is-clean' : ''}` }, [
            el('span', { textContent: flaggedCount > 0 ? 'Clues spotted' : 'No obvious traps' }),
            el('small', { textContent: 'Saved from Chrome extension' }),
          ]),
        ])
      : el('div', { className: 'reading-strip' }, [
          el('div', {}, [
            baseAmt > 0 && finalAmt !== baseAmt
              ? el('span', { className: 'reading-struck', textContent: `Product page ${fmtMoney(baseAmt, curr)}` })
              : el('span', { className: 'record-meta-label', textContent: 'Observed checkout total' }),
            el('div', { className: 'reading-big', textContent: fmtMoney(finalAmt, curr) }),
          ]),
          el('div', { className: `reading-delta${flaggedAmt === 0 ? ' is-clean' : ''}` }, [
            el('span', { textContent: flaggedAmt > 0 ? `+${fmtMoney(flaggedAmt, curr)} flagged` : 'Zero flagged charges' }),
            el('small', { textContent: flaggedAmt > 0 ? `${impact.flagged_percent_of_baseline || ''} above baseline` : 'All totals reconciled' }),
          ]),
        ]);

    const lines = impact.lines || [];
    const tableRows = isExt
      ? (detail.findings || []).map((f) => {
          const cls = f.status === 'FLAG' ? 'row--bad' : (f.status === 'PASS' ? 'row--ok' : '');
          const sign = f.status === 'FLAG' ? '!' : (f.status === 'PASS' ? '·' : '?');
          return el('tr', { className: cls }, [
            el('td', { className: 'gutter', textContent: sign }),
            el('td', { textContent: f.category }),
            el('td', { className: 'mono', textContent: f.status }),
            el('td', { className: 'num', textContent: (f.actual || f.summary || '').slice(0, 42) }),
          ]);
        })
      : lines.map((l) => {
          const cls = l.classification === 'flagged' ? 'row--bad' : (l.classification === 'legitimate' ? 'row--ok' : '');
          const sign = l.classification === 'flagged' ? '+' : (l.classification === 'legitimate' ? '·' : ' ');
          return el('tr', { className: cls }, [
            el('td', { className: 'gutter', textContent: sign }),
            el('td', { textContent: l.label }),
            el('td', { className: 'mono', textContent: l.classification }),
            el('td', { className: 'num measured', textContent: fmtMoney(l.amount_minor, curr) }),
          ]);
        });

    const table = el('table', { className: 'diff-table' }, [
      el('thead', {}, [el('tr', {}, [
        el('th', { scope: 'col', textContent: '' }),
        el('th', { scope: 'col', textContent: isExt ? 'Finding' : 'Line item' }),
        el('th', { scope: 'col', textContent: 'Status' }),
        el('th', { scope: 'col', className: 'num', textContent: isExt ? 'Detail' : 'Amount' }),
      ])]),
      el('tbody', {}, tableRows),
    ]);

    const metaGrid = el('div', { className: 'record-meta-grid' }, [
      el('div', {}, [
        el('span', { className: 'record-meta-label', textContent: 'Verdict' }),
        el('span', { className: 'record-meta-val amber', textContent: `${flaggedCount} flag${flaggedCount === 1 ? '' : 's'} detected` }),
      ]),
      el('div', {}, [
        el('span', { className: 'record-meta-label', textContent: 'Observed' }),
        el('span', { className: 'record-meta-val cool', textContent: String(detail.created_at || '').replace('T', ' ').slice(0, 19) }),
      ]),
      el('div', {}, [
        el('span', { className: 'record-meta-label', textContent: 'Run ID' }),
        el('span', { className: 'record-meta-val cool', textContent: detail.id }),
      ]),
    ]);

    const inspectBtn = el('button', { type: 'button', className: 'btn btn-outline', textContent: 'Inspect findings' });
    inspectBtn.addEventListener('click', () => {
      state.currentRunId = detail.id;
      state.currentRun = detail;
      renderFindings(detail);
      switchView('findings');
    });
    const replayBtn = el('button', { type: 'button', className: 'btn btn-outline', textContent: 'Proof replay' });
    replayBtn.addEventListener('click', () => {
      state.currentRunId = detail.id;
      state.currentRun = detail;
      renderReplay(detail);
      switchView('replay');
    });

    const foot = el('div', { className: 'panel-foot' }, [
      el('span', { className: 'mono tone-muted', textContent: `${(detail.artifacts || []).length} artifacts · SHA-256` }),
      el('div', { className: 'btn-row' }, [inspectBtn, replayBtn]),
    ]);

    body.replaceChildren(readingStrip, table, metaGrid, foot);
  } catch {
    body.replaceChildren(
      el('div', { className: 'empty-state', style: 'border:none;border-radius:0', textContent: 'Could not load latest local run.' })
    );
  }
}

// ---------------- Init (Dark Console UI Only) ----------------
function applyTheme() {
  document.documentElement.removeAttribute('data-theme');
  localStorage.setItem('trapproof_console_theme', 'dark');
}

function toggleTheme() {
  applyTheme();
}

function init() {
  initDialogFallbacks();
  document.documentElement.removeAttribute('data-theme');
  localStorage.setItem('trapproof_console_theme', 'dark');
  applyLanguage('en');
  const flowInput = document.getElementById('flow-json-input');
  if (flowInput) flowInput.value = JSON.stringify(SAMPLE_CUSTOM_FLOW, null, 2);

  for (const btn of document.querySelectorAll('.nav-btn, .nav-btn-aux')) {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  }
  const guideDrawer = document.getElementById('guide-drawer');
  const openGuideDrawer = (browser = null) => {
    if (browser) {
      guideState.browser = browser;
      document.getElementById('export-copy-btn')?.addEventListener('click', async (e) => {
    try {
      await navigator.clipboard.writeText(currentExportPayload.text);
      e.currentTarget.textContent = 'Copied';
      setTimeout(() => { e.currentTarget.textContent = 'Copy'; }, 1200);
    } catch {
      e.currentTarget.textContent = 'Select';
    }
  });
  document.getElementById('export-dl-btn')?.addEventListener('click', () => {
    const blob = new Blob([currentExportPayload.text], { type: 'text/plain;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = currentExportPayload.filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  syncGuideUI();
    }
    if (guideDrawer?.showModal) guideDrawer.showModal();
    else switchView('guide');
  };

  document.getElementById('hero-open-guide-drawer')?.addEventListener('click', () => openGuideDrawer());
  document.getElementById('hero-open-guide')?.addEventListener('click', () => openGuideDrawer());
  document.getElementById('overview-goto-findings')?.addEventListener('click', () => switchView('findings'));
  document.getElementById('overview-goto-history')?.addEventListener('click', () => switchView('history'));
  document.getElementById('overview-goto-guide')?.addEventListener('click', () => openGuideDrawer());
  document.getElementById('download-open-guide')?.addEventListener('click', () => openGuideDrawer());
  document.getElementById('drawer-open-full-guide')?.addEventListener('click', () => {
    guideDrawer?.close();
    switchView('guide');
  });
  for (const dBtn of document.querySelectorAll('[data-open-guide-drawer]')) {
    dBtn.addEventListener('click', () => openGuideDrawer());
  }
  for (const bBtn of document.querySelectorAll('[data-open-guide-browser]')) {
    bBtn.addEventListener('click', () => openGuideDrawer(bBtn.dataset.openGuideBrowser));
  }
  for (const jBtn of document.querySelectorAll('[data-jump-view]')) {
    jBtn.addEventListener('click', () => switchView(jBtn.dataset.jumpView));
  }

  // Interactive OS + Browser installer command helper synced across drawer & full guide tab
  const guideState = { os: 'macos', browser: 'chrome' };
  const extUrls = { chrome: 'chrome://extensions', edge: 'edge://extensions', brave: 'brave://extensions' };
  const syncGuideUI = () => {
    const unzipCmd = guideState.os === 'windows'
      ? `Expand-Archive trapproof-extension-v2.0.0.zip -DestinationPath "$env:USERPROFILE\\trapproof-extension"; & "$env:USERPROFILE\\trapproof-extension\\run-trapproof.ps1" -Browser ${guideState.browser}`
      : `unzip trapproof-extension-v2.0.0.zip -d ~/trapproof-extension && bash ~/trapproof-extension/run-trapproof.sh ${guideState.browser}`;
    const url = extUrls[guideState.browser] || extUrls.chrome;
    const browserLabel = guideState.browser.charAt(0).toUpperCase() + guideState.browser.slice(1);
    const noteA = `Run this single command after downloading the ZIP to extract and launch ${browserLabel} with TrapProof loaded.`;
    const noteB = `Manual fallback: paste ${url} into ${browserLabel}, turn on Developer mode, click Load unpacked, and select the extracted folder.`;

    for (const [aId, bId, naId, nbId] of [
      ['guide-cmd-a', 'guide-cmd-b', 'guide-cmd-note-a', 'guide-cmd-note-b'],
      ['drawer-cmd-a', 'drawer-cmd-b', 'drawer-cmd-note-a', 'drawer-cmd-note-b'],
    ]) {
      const ca = document.getElementById(aId);
      const cb = document.getElementById(bId);
      const na = document.getElementById(naId);
      const nb = document.getElementById(nbId);
      if (ca) ca.textContent = unzipCmd;
      if (cb) cb.textContent = url;
      if (na) na.textContent = noteA;
      if (nb) nb.textContent = noteB;
    }

    for (const p of document.querySelectorAll('[data-os]')) {
      const on = p.dataset.os === guideState.os;
      p.classList.toggle('is-active', on);
      p.setAttribute('aria-pressed', String(on));
    }
    for (const p of document.querySelectorAll('[data-browser]')) {
      const on = p.dataset.browser === guideState.browser;
      p.classList.toggle('is-active', on);
      p.setAttribute('aria-pressed', String(on));
    }
  };
  for (const p of document.querySelectorAll('#guide-os-group .guide-pill, [data-guide-os-sync] .guide-pill')) {
    p.addEventListener('click', () => {
      guideState.os = p.dataset.os;
      document.getElementById('export-copy-btn')?.addEventListener('click', async (e) => {
    try {
      await navigator.clipboard.writeText(currentExportPayload.text);
      e.currentTarget.textContent = 'Copied';
      setTimeout(() => { e.currentTarget.textContent = 'Copy'; }, 1200);
    } catch {
      e.currentTarget.textContent = 'Select';
    }
  });
  document.getElementById('export-dl-btn')?.addEventListener('click', () => {
    const blob = new Blob([currentExportPayload.text], { type: 'text/plain;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = currentExportPayload.filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  syncGuideUI();
    });
  }
  for (const p of document.querySelectorAll('#guide-browser-group .guide-pill, [data-guide-browser-sync] .guide-pill')) {
    p.addEventListener('click', () => {
      guideState.browser = p.dataset.browser;
      document.getElementById('export-copy-btn')?.addEventListener('click', async (e) => {
    try {
      await navigator.clipboard.writeText(currentExportPayload.text);
      e.currentTarget.textContent = 'Copied';
      setTimeout(() => { e.currentTarget.textContent = 'Copy'; }, 1200);
    } catch {
      e.currentTarget.textContent = 'Select';
    }
  });
  document.getElementById('export-dl-btn')?.addEventListener('click', () => {
    const blob = new Blob([currentExportPayload.text], { type: 'text/plain;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = currentExportPayload.filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  syncGuideUI();
    });
  }
  for (const cb of document.querySelectorAll('.guide-copy-btn')) {
    cb.addEventListener('click', async () => {
      const target = document.getElementById(cb.dataset.copyTarget);
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.textContent);
        const old = cb.textContent;
        cb.textContent = 'Copied';
        setTimeout(() => { cb.textContent = old; }, 1200);
      } catch {
        cb.textContent = 'Select & copy';
      }
    });
  }
  // Live AI Explanation Engine Status + Interactive Overview Preview Card
  const AI_DEMOS = {
    sneaking: {
      input: '☑ 1-Year Protection Plan (+₹149) pre-selected at checkout',
      output: "An optional paid warranty was turned on before you agreed. Uncheck it if you don't want to pay ₹149 extra.",
      code: '<label><input type="checkbox" name="warranty"> Add 1-Year Protection (+₹149, optional)</label>',
    },
    drip: {
      input: 'Product ₹999 → Checkout adds mandatory ₹80 "Platform Handling Fee"',
      output: 'A mandatory ₹80 charge appeared only at checkout instead of the product page. Compare the final total carefully before paying.',
      code: '<div>Product ₹999 + Delivery ₹50 + Handling ₹80 = <strong>Total ₹1,129 (shown upfront)</strong></div>',
    },
    shaming: {
      input: 'Decline button says: "No, I don\'t care about my safety"',
      output: 'This wording uses guilt to pressure you into accepting an extra charge. Honest shops offer a calm, neutral "No, thanks".',
      code: '<button type="button" class="btn-secondary">No, thanks</button>',
    },
  };
  for (const tab of document.querySelectorAll('.ai-demo-tab')) {
    tab.addEventListener('click', () => {
      const demo = AI_DEMOS[tab.dataset.aiDemo];
      if (!demo) return;
      for (const tBtn of document.querySelectorAll('.ai-demo-tab')) {
        const active = tBtn === tab;
        tBtn.classList.toggle('is-active', active);
        tBtn.setAttribute('aria-selected', String(active));
      }
      const inEl = document.getElementById('ai-demo-input');
      const outEl = document.getElementById('ai-demo-output');
      const cdEl = document.getElementById('ai-demo-code');
      if (inEl) inEl.textContent = demo.input;
      if (outEl) outEl.textContent = demo.output;
      if (cdEl) cdEl.textContent = demo.code;
    });
  }
  document.getElementById('ai-demo-copy-btn')?.addEventListener('click', async (e) => {
    const cd = document.getElementById('ai-demo-code');
    if (!cd) return;
    try {
      await navigator.clipboard.writeText(cd.textContent);
      e.currentTarget.textContent = 'Copied';
      setTimeout(() => { e.currentTarget.textContent = 'Copy fix'; }, 1200);
    } catch {
      e.currentTarget.textContent = 'Select';
    }
  });
  document.getElementById('overview-open-ai-btn')?.addEventListener('click', async () => {
    if (state.currentRunId) {
      openAiModal(state.currentRunId, null);
      return;
    }
    try {
      const list = await apiJson('/api/runs?limit=1');
      const latest = (list.runs || [])[0];
      if (latest?.id) openAiModal(latest.id, null);
      else switchView('findings');
    } catch {
      switchView('findings');
    }
  });
  (async () => {
    const badge = document.getElementById('ai-engine-badge');
    if (!badge) return;
    try {
      const st = await apiJson('/api/ai/status');
      badge.textContent = st.mode_label || 'Offline grounded engine · Ready';
    } catch {
      badge.textContent = 'Offline grounded engine · Ready';
    }
  })();

  document.getElementById('export-copy-btn')?.addEventListener('click', async (e) => {
    try {
      await navigator.clipboard.writeText(currentExportPayload.text);
      e.currentTarget.textContent = 'Copied';
      setTimeout(() => { e.currentTarget.textContent = 'Copy'; }, 1200);
    } catch {
      e.currentTarget.textContent = 'Select';
    }
  });
  document.getElementById('export-dl-btn')?.addEventListener('click', () => {
    const blob = new Blob([currentExportPayload.text], { type: 'text/plain;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = currentExportPayload.filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  syncGuideUI();
  initShowcase();

  initEffects({
    switchView,
    toggleTheme,
    onSearch: (q) => {
      state.searchQuery = q;
      if (state.activeView === 'history' && state.historyRunsCache.length) {
        renderHistoryTable(state.historyRunsCache);
      } else if (state.activeView === 'findings' && state.currentRun) {
        renderFindings(state.currentRun);
      } else if (q && state.activeView !== 'history' && state.activeView !== 'findings') {
        switchView('history');
      }
    },
  });
  document.getElementById('flow-select')?.addEventListener('change', updateFlowDesc);
  document.getElementById('run-form')?.addEventListener('submit', startRun);
  document.getElementById('refresh-latest-btn')?.addEventListener('click', () => {
    loadLatestRecordPanel();
    loadHealthAndSetup();
  });
  document.getElementById('goto-history-btn')?.addEventListener('click', () => switchView('history'));
  document.getElementById('refresh-history-btn')?.addEventListener('click', loadHistory);
  document.getElementById('refresh-bench-btn')?.addEventListener('click', loadBenchmark);
  document.getElementById('load-sample-flow-btn')?.addEventListener('click', () => {
    const fi = document.getElementById('flow-json-input');
    if (fi) fi.value = JSON.stringify(SAMPLE_CUSTOM_FLOW, null, 2);
  });

  document.getElementById('cancel-run-btn')?.addEventListener('click', async () => {
    if (state.currentRunId) {
      await apiJson(`/api/runs/${encodeURIComponent(state.currentRunId)}/cancel`, { method: 'POST' });
    }
  });

  const delDlg = document.getElementById('delete-dialog');
  delDlg.addEventListener('close', async () => {
    const choice = delDlg.returnValue;
    delDlg.returnValue = '';
    const rid = state.pendingDeleteRunId;
    state.pendingDeleteRunId = null;
    if (choice === 'delete' && rid) {
      await apiJson(`/api/runs/${encodeURIComponent(rid)}`, { method: 'DELETE' });
      if (state.currentRunId === rid) {
        state.currentRunId = null;
        state.currentRun = null;
      }
      await loadHistory();
    }
  });

  document.getElementById('flow-editor-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const alertBox = document.getElementById('recorder-alert');
    try {
      const parsed = JSON.parse(document.getElementById('flow-json-input').value);
      await apiJson('/api/flows', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(parsed),
      });
      alertBox.className = 'alert-box alert-ok';
      alertBox.textContent = `Saved declarative flow "${parsed.flow_id}". Available now in Run Audit.`;
      alertBox.hidden = false;
      await loadFlows();
    } catch (err) {
      alertBox.className = 'alert-box alert-error';
      alertBox.textContent = `Validation failed: ${err.message}`;
      alertBox.hidden = false;
    }
  });

  loadHealthAndSetup();
  loadLatestRecordPanel();
  loadImpactStatsStrip(apiJson);
  initLivePlayground();
  initCursorGlow();

  const authorBtn = document.getElementById('author-link-btn');
  const authorDlg = document.getElementById('author-dialog');
  authorBtn?.addEventListener('click', () => {
    if (!authorDlg) return;
    setDialogOrigin(authorDlg);
    authorDlg.showModal();
  });
}

init();
