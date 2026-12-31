/* © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited. */
/**
 * TrapProof 2.0 Manifest V3 Service Worker.
 * Bridges the left-side shopping overlay & popup to the local TrapProof API
 * (http://127.0.0.1:8000) without exposing page data to third-party servers.
 */
const LOCAL_API = 'http://127.0.0.1:8000';

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === 'SAVE_LOCAL_SNAPSHOT') {
    chrome.storage.local.get({ snapshots: [] }, (res) => {
      const updated = [message.payload, ...(res.snapshots || [])].slice(0, 40);
      chrome.storage.local.set({ snapshots: updated }, () => {
        sendResponse({ ok: true, count: updated.length });
      });
    });
    return true;
  }

  if (message?.type === 'SEND_TO_LOCAL_API') {
    if (!message.payload?.user_consented_upload) {
      sendResponse({ ok: false, error: 'Explicit user consent required.' });
      return false;
    }
    fetch(`${LOCAL_API}/api/extension/check`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(message.payload),
    })
      .then((r) => r.json().then((data) => ({ ok: r.ok, data })))
      .then(({ ok, data }) => sendResponse({ ok, data }))
      .catch((err) => sendResponse({ ok: false, error: String(err.message || err) }));
    return true;
  }

  if (message?.type === 'OPEN_DASHBOARD') {
    chrome.tabs.create({ url: `${LOCAL_API}/dashboard/` });
    sendResponse({ ok: true });
    return false;
  }

  if (message?.type === 'GET_LOCAL_HISTORY') {
    chrome.storage.local.get({ snapshots: [] }, (res) => {
      sendResponse({ ok: true, snapshots: res.snapshots || [] });
    });
    return true;
  }

  if (message?.type === 'CLEAR_LOCAL_HISTORY') {
    chrome.storage.local.set({ snapshots: [] }, () => sendResponse({ ok: true }));
    return true;
  }

  return false;
});
