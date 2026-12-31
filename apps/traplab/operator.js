const form = document.getElementById('config-form');
const banner = document.getElementById('status-banner');
const summaryEl = document.getElementById('active-summary');
const standaloneBar = document.getElementById('standalone-bar');

// Hide duplicate top header when embedded inside main dashboard iframe
if (window.self !== window.top && standaloneBar) {
  standaloneBar.hidden = true;
}

// Match parent dashboard Graphite / Paper theme automatically
function syncTheme() {
  try {
    const t = localStorage.getItem('trapproof_console_theme') || 'dark';
    if (t === 'light') document.documentElement.setAttribute('data-theme', 'light');
    else document.documentElement.removeAttribute('data-theme');
  } catch { /* ignore storage errors */ }
}
syncTheme();
window.addEventListener('storage', syncTheme);
window.addEventListener('message', (e) => {
  if (e.origin === window.location.origin && e.data?.type === 'trapproof-theme') {
    if (e.data.theme === 'light') document.documentElement.setAttribute('data-theme', 'light');
    else document.documentElement.removeAttribute('data-theme');
  }
});

function showBanner(text) {
  banner.textContent = text;
  banner.hidden = false;
}

function updateSummary(cfg) {
  if (!summaryEl || !cfg) return;
  summaryEl.textContent = `timer: ${cfg.timer_mode} · addon: ${cfg.addon_mode} · fee: ${cfg.fee_mode}`;
}

function markActivePreset(preset) {
  for (const btn of document.querySelectorAll('#preset-grid .preset-card')) {
    btn.classList.toggle('is-active', btn.dataset.preset === preset);
  }
}

function fillForm(cfg) {
  for (const field of ['timer_mode', 'addon_mode', 'fee_mode', 'interface_mode', 'price_format', 'checkout_delay_ms', 'delivery_minor', 'late_fee_minor']) {
    const el = document.getElementById(field);
    if (el && cfg[field] !== undefined) el.value = cfg[field];
  }
  document.getElementById('break_cart_extraction').checked = Boolean(cfg.break_cart_extraction);
  updateSummary(cfg);
}

async function loadCurrent() {
  try {
    const res = await fetch('/api/traplab/operator/config?lab_id=default');
    if (!res.ok) return;
    const cfg = await res.json();
    fillForm(cfg);
  } catch {
    if (summaryEl) summaryEl.textContent = 'Could not load current state';
  }
}

document.getElementById('preset-grid').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-preset]');
  if (!btn) return;
  const preset = btn.dataset.preset;
  const res = await fetch('/api/traplab/operator/preset', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ lab_id: 'default', preset }),
  });
  const data = await res.json();
  if (res.ok) {
    fillForm(data.config);
    markActivePreset(preset);
    const label = preset.startsWith('mystery_')
      ? `${preset.replace('_', ' ').toUpperCase()} enabled. Details stay hidden until you run an audit.`
      : `Scenario "${btn.querySelector('strong')?.textContent || preset}" is live. Go to Audit to run an experiment.`;
    showBanner(label);
    if (window.parent !== window) {
      window.parent.postMessage({ type: 'simulator-updated', preset }, window.location.origin);
    }
  }
});

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const payload = {
    lab_id: 'default',
    timer_mode: document.getElementById('timer_mode').value,
    addon_mode: document.getElementById('addon_mode').value,
    fee_mode: document.getElementById('fee_mode').value,
    interface_mode: document.getElementById('interface_mode').value,
    price_format: document.getElementById('price_format').value,
    checkout_delay_ms: Number(document.getElementById('checkout_delay_ms').value) || 0,
    delivery_minor: Number(document.getElementById('delivery_minor').value) || 0,
    late_fee_minor: Number(document.getElementById('late_fee_minor').value) || 0,
    break_cart_extraction: document.getElementById('break_cart_extraction').checked,
  };
  const res = await fetch('/api/traplab/operator/config', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    markActivePreset('');
    updateSummary(payload);
    showBanner('Custom settings saved. Previous sessions cleared — ready for a fresh audit or Replay.');
    if (window.parent !== window) {
      window.parent.postMessage({ type: 'simulator-updated', preset: 'custom' }, window.location.origin);
    }
  }
});

loadCurrent();
