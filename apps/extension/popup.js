/* © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited. */
let lastSnapshot = null;

function el(tag, text = '', cls = '') {
  const n = document.createElement(tag);
  if (text) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}

function computeLiveGrade(flags) {
  let score = 100;
  for (const f of flags || []) {
    if (f.type === 'Basket sneaking' || f.type === 'Confirm shaming') score -= 22;
    else score -= 9;
  }
  score = Math.max(0, Math.min(100, score));
  const grade = score >= 90 ? 'A' : (score >= 75 ? 'B' : (score >= 55 ? 'C' : (score >= 35 ? 'D' : 'F')));
  return { score, grade };
}

function renderSnapshot(snap) {
  const area = document.getElementById('result-area');
  const verdict = snap.verdict || 'CLEAR';
  const flags = snap.flags || [];
  const trust = computeLiveGrade(flags);

  const titleMap = {
    FLAGGED: `Grade ${trust.grade} (${trust.score}/100) · Flagged`,
    REVIEW: `Grade ${trust.grade} (${trust.score}/100) · Review`,
    CLEAR: `Grade ${trust.grade} (${trust.score}/100) · Clear`,
  };
  const subMap = {
    FLAGGED: `${flags.length} issue${flags.length === 1 ? '' : 's'} highlighted. Toggle De-Trap Mode or open dashboard for full report & CCPA draft.`,
    REVIEW: `${flags.length} clue${flags.length === 1 ? '' : 's'} spotted. Re-test in the dashboard to verify.`,
    CLEAR: 'Static page check passed. Open the dashboard for price history & session verification.',
  };

  const vBox = el('div', '', `verdict-box verdict-${verdict}`);
  vBox.append(el('div', titleMap[verdict] || titleMap.CLEAR, 'verdict-title'));
  vBox.append(el('div', subMap[verdict] || subMap.CLEAR, 'verdict-sub'));

  const nodes = [vBox];

  if (flags.length > 0) {
    const fCard = el('div', '', 'card');
    for (const f of flags.slice(0, 5)) {
      const item = el('div', '', 'flag-item');
      item.append(el('div', f.type, 'flag-type'));
      item.append(el('div', f.detail, 'flag-detail'));
      fCard.append(item);
    }
    if (flags.length > 5) {
      fCard.append(el('div', `+${flags.length - 5} more in full report`, 'flag-detail'));
    }
    nodes.push(fCard);
  }

  const metaCard = el('div', '', 'card');
  const rows = [
    ['Trust grade', `${trust.grade} (${trust.score}/100)`],
    ['Detected price', snap.observed_price_text || 'Not found'],
    ['Strikethrough MRP', snap.mrp_text || 'None'],
    ['Timer clue', snap.timer_text || 'None'],
    ['Pre-selected extras', String((snap.preselected_addons || []).length)],
  ];
  for (const [k, v] of rows) {
    const r = el('div', '', 'row');
    r.append(el('span', k), el('strong', v));
    metaCard.append(r);
  }
  nodes.push(metaCard);

  area.replaceChildren(...nodes);
  document.getElementById('share-box').hidden = false;
}

function updateHistoryCount() {
  chrome.runtime.sendMessage({ type: 'GET_LOCAL_HISTORY' }, (res) => {
    const count = (res?.snapshots || []).length;
    document.getElementById('history-count').textContent = `Local scans: ${count}`;
  });
}

document.getElementById('check-btn').addEventListener('click', async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) return;
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ['content.js'],
    });
    const snap = results?.[0]?.result;
    if (snap) {
      lastSnapshot = snap;
      renderSnapshot(snap);
      chrome.runtime.sendMessage({ type: 'SAVE_LOCAL_SNAPSHOT', payload: snap }, updateHistoryCount);
    }
  } catch (err) {
    document.getElementById('result-area').replaceChildren(
      el('div', `Cannot inspect this tab: ${err.message}`, 'card status-err')
    );
  }
});

document.getElementById('send-btn').addEventListener('click', () => {
  const statusEl = document.getElementById('api-status');
  const consented = document.getElementById('consent-cb').checked;
  if (!consented) {
    statusEl.className = 'status-err';
    statusEl.textContent = 'Check the consent box first.';
    return;
  }
  if (!lastSnapshot) return;
  chrome.runtime.sendMessage(
    { type: 'SEND_TO_LOCAL_API', payload: { ...lastSnapshot, user_consented_upload: true } },
    (res) => {
      if (res?.ok) {
        statusEl.className = 'status-ok';
        statusEl.textContent = res.data?.run_id
          ? `Saved (${res.data.run_id}). Click Open full dashboard.`
          : `Checked · Confirm shaming: ${res.data?.confirm_shaming?.status || 'n/a'}`;
      } else {
        statusEl.className = 'status-err';
        statusEl.textContent = `Local API unreachable: ${res?.error || 'start server first'}`;
      }
    }
  );
});

document.getElementById('detrap-btn')?.addEventListener('click', async (e) => {
  const btn = e.currentTarget;
  const next = btn.getAttribute('aria-pressed') !== 'true';
  btn.setAttribute('aria-pressed', String(next));
  btn.textContent = next ? '🛡 De-Trap Mode: ON' : '🛡 De-Trap Mode: OFF';
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) return;
  try {
    await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: (enabled) => { window.__trapproofDeTrap = enabled; },
      args: [next],
    });
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ['content.js'],
    });
    const snap = results?.[0]?.result;
    if (snap) {
      lastSnapshot = snap;
      renderSnapshot(snap);
    }
  } catch { /* unsupported chrome:// tab */ }
});

document.getElementById('open-dash-btn').addEventListener('click', () => {
  chrome.tabs.create({ url: 'http://127.0.0.1:8000/dashboard/' });
});

document.getElementById('guide-open-dash')?.addEventListener('click', () => {
  chrome.tabs.create({ url: 'http://127.0.0.1:8000/dashboard/' });
});

for (const tabBtn of document.querySelectorAll('.ext-tab')) {
  tabBtn.addEventListener('click', () => {
    const target = tabBtn.dataset.tab;
    for (const b of document.querySelectorAll('.ext-tab')) {
      b.classList.toggle('is-active', b === tabBtn);
    }
    document.getElementById('tab-scan').hidden = target !== 'scan';
    document.getElementById('tab-guide').hidden = target !== 'guide';
  });
}

document.getElementById('clear-btn').addEventListener('click', () => {
  chrome.runtime.sendMessage({ type: 'CLEAR_LOCAL_HISTORY' }, () => {
    document.getElementById('result-area').replaceChildren();
    document.getElementById('share-box').hidden = true;
    document.getElementById('api-status').textContent = '';
    updateHistoryCount();
  });
});

updateHistoryCount();
