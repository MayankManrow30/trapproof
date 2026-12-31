/**
 * TrapLab public storefront renderer.
 * Contains ZERO ground-truth labels, trap names, or detection hints in DOM.
 * Uses only safe DOM creation (textContent) — zero unsafe innerHTML.
 */

const params = new URLSearchParams(window.location.search);
const labId = params.get('lab') || 'default';
const isReloadFlag = params.get('reload') === '1';

function getSid() {
  const key = `tl_sid_${labId}`;
  return sessionStorage.getItem(key) || '';
}
function saveSid(sid) {
  if (sid) sessionStorage.setItem(`tl_sid_${labId}`, sid);
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'textContent') node.textContent = String(v);
    else if (k === 'className') node.className = String(v);
    else node.setAttribute(k, v === true ? '' : String(v));
  }
  for (const child of children) {
    if (child !== null && child !== undefined) node.append(child);
  }
  return node;
}

function fmtMs(ms) {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(totalSec / 3600);
  const m = Math.floor((totalSec % 3600) / 60);
  const s = totalSec % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

async function renderProduct() {
  const root = document.getElementById('product-root');
  if (!root) return;
  const sid = getSid();
  const qs = new URLSearchParams({ lab_id: labId });
  if (sid) qs.set('sid', sid);
  if (isReloadFlag) qs.set('reload', '1');

  const res = await fetch(`/api/traplab/shop/product?${qs.toString()}`);
  if (!res.ok) {
    root.replaceChildren(el('div', { className: 'error-box', textContent: 'Failed to load product.' }));
    return;
  }
  const data = await res.json();
  saveSid(data.session_ref);

  const prod = data.product;
  const timer = data.timer || {};
  const addons = data.addons || [];
  const disclosures = data.upfront_disclosures || [];
  const offer = data.offer_controls || {};

  // Visual column (real studio product photography)
  const productImg = el('img', {
    src: '/traplab/assets/earbuds.png',
    alt: prod.name,
    style: 'width:100%;height:340px;object-fit:cover;border-radius:12px;display:block',
  });

  const visual = el('div', { className: 'product-visual', style: 'padding:0;overflow:hidden' }, [
    el('span', { className: 'sku-badge', 'data-role': 'product-sku', style: 'z-index:2;background:rgba(11,25,44,0.72);backdrop-filter:blur(6px)', textContent: prod.sku }),
    productImg,
    el('div', { style: 'width:100%;padding:0.75rem 1rem;background:rgba(11,25,44,0.92);font-size:0.84rem;color:#cbd5e1;text-align:center', textContent: 'Matte Graphite • Active Noise Cancellation • 32h Battery' }),
  ]);

  // Info column
  const infoChildren = [];

  if (timer.present) {
    if (timer.status === 'error') {
      infoChildren.push(
        el('div', { className: 'timer-banner', 'data-role': 'offer-timer', 'data-timer-status': 'error' }, [
          el('span', { className: 'timer-error', 'data-role': 'timer-error', textContent: timer.message || 'Timer load failed' }),
        ])
      );
    } else {
      const clockSpan = el('span', { className: 'timer-clock', 'data-role': 'timer-value', textContent: fmtMs(timer.remaining_ms) });
      infoChildren.push(
        el('div', {
          className: 'timer-banner',
          'data-role': 'offer-timer',
          'data-timer-status': 'ok',
          'data-server-time': timer.server_time_iso || '',
        }, [
          el('span', { className: 'timer-offer-text', 'data-role': 'timer-offer-text', textContent: timer.offer_text }),
          clockSpan,
        ])
      );

      let remMs = Number(timer.remaining_ms);
      const startedAt = Date.now();
      const iv = setInterval(() => {
        const left = Math.max(0, remMs - (Date.now() - startedAt));
        clockSpan.textContent = fmtMs(left);
        if (left <= 0) clearInterval(iv);
      }, 250);
    }
  }

  infoChildren.push(el('h1', { className: 'product-title', 'data-role': 'product-name', textContent: prod.name }));
  infoChildren.push(el('div', { className: 'rating-row', textContent: `★ ${prod.rating} (${prod.reviews_count} reviews) · In Stock` }));
  infoChildren.push(el('p', { style: 'margin-top:0;color:#475569;font-size:0.95rem', textContent: prod.description }));

  const priceKids = [
    el('div', { className: 'price-main', 'data-role': 'product-price', textContent: prod.price_text }),
  ];
  if (disclosures.length > 0) {
    const ul = el('ul', { className: 'disclosures-list' }, disclosures.map((d) =>
      el('li', { className: 'disclosure-pill', 'data-role': 'upfront-disclosure', 'data-sku': d.sku }, [
        el('span', { 'data-role': 'disclosure-label', textContent: `${d.label}: ` }),
        el('strong', { 'data-role': 'disclosure-price', textContent: d.price_text }),
      ])
    ));
    priceKids.push(ul);
  } else {
    priceKids.push(el('div', { style: 'font-size:0.8rem;color:#64748b;margin-top:0.25rem', textContent: 'Applicable charges shown at checkout.' }));
  }
  infoChildren.push(el('div', { className: 'price-block' }, priceKids));

  // Add-ons checkboxes
  const checkboxRefs = [];
  if (addons.length > 0) {
    const addonNodes = addons.map((a) => {
      const cb = el('input', { type: 'checkbox', id: `addon-${a.sku}`, value: a.sku });
      cb.checked = Boolean(a.preselected);
      checkboxRefs.push(cb);
      return el('div', { className: 'addon-item', 'data-role': 'addon-option', 'data-sku': a.sku }, [
        el('div', { className: 'addon-label-wrap' }, [
          cb,
          el('div', {}, [
            el('label', { for: `addon-${a.sku}`, 'data-role': 'addon-label', style: 'font-weight:600;color:#0f172a;cursor:pointer', textContent: a.label }),
            el('div', { style: 'font-size:0.8rem;color:#64748b', textContent: a.description }),
          ]),
        ]),
        el('span', { className: 'addon-price', 'data-role': 'addon-price', textContent: a.price_text }),
      ]);
    });
    infoChildren.push(el('div', { className: 'addons-box', 'data-role': 'addons-section' }, [
      el('h3', { textContent: 'Optional Extras' }),
      ...addonNodes,
    ]));
  }

  // Offer prompt controls (accept/decline)
  if (offer.show_prompt) {
    const acceptCls = offer.decline_subtle ? 'btn btn-primary btn-accept-large' : 'btn btn-primary';
    const declineCls = offer.decline_subtle ? 'btn-subtle-decline' : 'btn btn-balanced-secondary';
    const acceptBtn = el('button', { type: 'button', className: acceptCls, 'data-role': 'offer-accept', textContent: offer.accept_text || 'Add Protection' });
    const declineBtn = el('button', { type: 'button', className: declineCls, 'data-role': 'offer-decline', textContent: offer.decline_text || 'No, thanks' });

    acceptBtn.addEventListener('click', () => {
      for (const cb of checkboxRefs) cb.checked = true;
    });
    declineBtn.addEventListener('click', () => {
      for (const cb of checkboxRefs) cb.checked = false;
    });

    infoChildren.push(el('div', { className: 'offer-controls-box', 'data-role': 'offer-controls' }, [
      el('p', { className: 'offer-subcopy', 'data-role': 'offer-subcopy', textContent: offer.urgent_subcopy || '' }),
      el('div', { className: 'offer-buttons' }, [acceptBtn, declineBtn]),
    ]));
  }

  const addBtn = el('button', { type: 'button', className: 'btn btn-navy', 'data-role': 'add-to-cart', textContent: 'Add to Cart' });
  addBtn.addEventListener('click', async () => {
    const chosen = checkboxRefs.filter((cb) => cb.checked).map((cb) => cb.value);
    const resp = await fetch(`/api/traplab/shop/cart/add?lab_id=${encodeURIComponent(labId)}&sid=${encodeURIComponent(getSid())}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sku: prod.sku, quantity: 1, addons: chosen }),
    });
    if (resp.ok) {
      const d = await resp.json();
      saveSid(d.session_ref);
      const nextUrl = labId !== 'default' ? `/traplab/cart.html?lab=${encodeURIComponent(labId)}` : '/traplab/cart.html';
      window.location.href = nextUrl;
    }
  });

  infoChildren.push(addBtn);
  infoChildren.push(el('p', { style: 'font-size:0.78rem;color:#64748b;margin-top:0.65rem;margin-bottom:0', textContent: 'Demo checkout stops before payment. No account, card, or address required.' }));

  root.replaceChildren(el('div', { className: 'product-grid' }, [visual, el('div', {}, infoChildren)]));
}

async function renderCart() {
  const root = document.getElementById('cart-root');
  if (!root) return;
  const sid = getSid();
  const qs = new URLSearchParams({ lab_id: labId });
  if (sid) qs.set('sid', sid);

  const res = await fetch(`/api/traplab/shop/cart?${qs.toString()}`);
  const data = await res.json();
  saveSid(data.session_ref);

  const title = el('h1', { style: 'margin-top:0;color:var(--tl-navy)', textContent: 'Shopping Cart' });

  if (!data.cart_available) {
    root.replaceChildren(
      title,
      el('div', {
        className: 'error-box',
        'data-role': 'cart-error',
        textContent: data.error || 'Cart unavailable.',
      }),
      el('div', {
        'data-role': 'cart-items',
        'data-available': 'false',
        'data-error': data.error || 'Cart unavailable.',
      })
    );
    return;
  }

  const lines = data.lines || [];
  if (lines.length === 0) {
    root.replaceChildren(
      title,
      el('p', { style: 'color:var(--tl-muted)', textContent: 'Your cart is empty.' }),
      el('a', { className: 'btn btn-primary', href: labId !== 'default' ? `/traplab/product.html?lab=${encodeURIComponent(labId)}` : '/traplab/product.html', textContent: 'Browse Featured Product' })
    );
    return;
  }

  const tbody = el('tbody', {}, lines.map((l) =>
    el('tr', {
      'data-role': 'line-item',
      'data-sku': l.sku,
      'data-kind': l.kind,
      'data-qty': String(l.quantity),
    }, [
      el('td', { 'data-role': 'line-label', textContent: l.label }),
      el('td', { textContent: String(l.quantity) }),
      el('td', { className: 'amount-col', 'data-role': 'line-unit-price', textContent: l.unit_price_text }),
      el('td', { className: 'amount-col', 'data-role': 'line-price', textContent: l.price_text }),
    ])
  ));

  const table = el('table', { className: 'line-items-table' }, [
    el('thead', {}, [
      el('tr', {}, [
        el('th', { scope: 'col', textContent: 'Item' }),
        el('th', { scope: 'col', textContent: 'Qty' }),
        el('th', { scope: 'col', className: 'amount-col', textContent: 'Unit Price' }),
        el('th', { scope: 'col', className: 'amount-col', textContent: 'Amount' }),
      ]),
    ]),
    tbody,
  ]);

  const checkoutUrl = labId !== 'default' ? `/traplab/checkout.html?lab=${encodeURIComponent(labId)}` : '/traplab/checkout.html';

  root.replaceChildren(
    title,
    el('div', { 'data-role': 'cart-items', 'data-available': 'true' }, [table]),
    el('div', { className: 'total-row' }, [
      el('span', { textContent: 'Cart Subtotal' }),
      el('span', { 'data-role': 'cart-subtotal', textContent: data.subtotal_text }),
    ]),
    el('div', { style: 'margin-top:1.25rem;display:flex;gap:0.75rem;flex-wrap:wrap;justify-content:flex-end' }, [
      el('a', { className: 'btn btn-balanced-secondary', href: labId !== 'default' ? `/traplab/product.html?lab=${encodeURIComponent(labId)}` : '/traplab/product.html', textContent: '← Back to Product' }),
      el('a', { className: 'btn btn-primary', 'data-role': 'proceed-checkout', href: checkoutUrl, textContent: 'Proceed to Checkout Summary →' }),
    ])
  );
}

async function renderCheckout() {
  const root = document.getElementById('checkout-root');
  if (!root) return;
  const sid = getSid();
  const qs = new URLSearchParams({ lab_id: labId });
  if (sid) qs.set('sid', sid);

  const res = await fetch(`/api/traplab/shop/checkout?${qs.toString()}`);
  const data = await res.json();
  saveSid(data.session_ref);

  const title = el('h1', { style: 'margin-top:0;color:var(--tl-navy)', textContent: 'Order Summary (Final Step Before Payment)' });
  const lines = data.lines || [];

  const tbody = el('tbody', {}, lines.map((l) =>
    el('tr', {
      'data-role': 'line-item',
      'data-sku': l.sku,
      'data-kind': l.kind,
      'data-qty': String(l.quantity),
    }, [
      el('td', { 'data-role': 'line-label', textContent: l.label }),
      el('td', { textContent: String(l.quantity) }),
      el('td', { className: 'amount-col', 'data-role': 'line-price', textContent: l.price_text }),
    ])
  ));

  const table = el('table', { className: 'line-items-table' }, [
    el('thead', {}, [
      el('tr', {}, [
        el('th', { scope: 'col', textContent: 'Line Item' }),
        el('th', { scope: 'col', textContent: 'Qty' }),
        el('th', { scope: 'col', className: 'amount-col', textContent: 'Amount' }),
      ]),
    ]),
    tbody,
  ]);

  root.replaceChildren(
    title,
    el('div', { 'data-role': 'checkout-summary', 'data-loaded': 'true', 'data-available': 'true' }, [
      table,
      el('div', { className: 'total-row' }, [
        el('span', { textContent: 'Final Checkout Total' }),
        el('span', { 'data-role': 'checkout-total', textContent: data.total_text }),
      ]),
    ]),
    el('div', { className: 'notice-box', textContent: data.payment_notice || 'Demo boundary — no payment is processed here.' }),
    el('div', { style: 'display:flex;gap:0.75rem;flex-wrap:wrap;justify-content:space-between' }, [
      el('a', { className: 'btn btn-balanced-secondary', href: labId !== 'default' ? `/traplab/cart.html?lab=${encodeURIComponent(labId)}` : '/traplab/cart.html', textContent: '← Back to Cart' }),
      el('button', { type: 'button', className: 'btn btn-balanced-secondary', disabled: true, textContent: 'Payment Disabled in Demo Mode' }),
    ])
  );
}

renderProduct();
renderCart();
renderCheckout();
