/* © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited. */
/**
 * TrapProof 2.0 — Showcase Module (showcase.js) v10.0
 * 1. Short <= 2.0s intro animation (radial cards -> 3D ring -> circle reveal)
 * 2. Offline Three.js r134 moving colorful 3D iridescent circle (orb)
 * 3. Dual opposite-direction smooth feature card belts (upper -> RIGHT, lower -> LEFT)
 *    — pure crisp feature cards ONLY, ZERO code/JSON conversion.
 * 4. Dynamic cursor-tracking glow on feature card curves.
 * Strict CSP: zero external CDNs, fonts, videos, or images. Safe DOM APIs only.
 */

const REDUCED_MOTION = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const FINE_POINTER = () => window.matchMedia('(hover: hover) and (pointer: fine)').matches;

const TRAPPROOF_FEATURES = [
  {
    id: 'sneaking',
    name: 'Basket Sneaking',
    desc: 'Catches pre-checked warranties, insurance, and donations slipped into cart totals.',
    tag: 'DETECTOR · 01',
    severity: 'HIGH',
    color: '#f59e0b',
    accentSoft: 'rgba(245, 158, 11, 0.24)',
    stats: ['Pre-checked', 'Auto-added'],
  },
  {
    id: 'drip',
    name: 'Drip Pricing',
    desc: 'Surfaces late handling, platform, and convenience fees revealed only at checkout.',
    tag: 'DETECTOR · 02',
    severity: 'HIGH',
    color: '#3b82f6',
    accentSoft: 'rgba(59, 130, 246, 0.24)',
    stats: ['Late fees', 'Price jump'],
  },
  {
    id: 'urgency',
    name: 'False Urgency',
    desc: 'Flags countdown timers and scarcity banners that pressure shoppers to rush decisions.',
    tag: 'DETECTOR · 03',
    severity: 'REVIEW',
    color: '#10b981',
    accentSoft: 'rgba(16, 185, 129, 0.24)',
    stats: ['Countdown', 'Scarcity'],
  },
  {
    id: 'shaming',
    name: 'Confirm Shaming',
    desc: 'Identifies guilt-framing decline buttons engineered to discourage opting out.',
    tag: 'DETECTOR · 04',
    severity: 'MEDIUM',
    color: '#f43f5e',
    accentSoft: 'rgba(244, 63, 94, 0.24)',
    stats: ['Guilt copy', 'Opt-out UX'],
  },
  {
    id: 'impact',
    name: 'Exact Paise Impact',
    desc: 'Computes financial harm with exact integer arithmetic so rounding never hides fees.',
    tag: 'ENGINE · 05',
    severity: 'LOCAL',
    color: '#8b5cf6',
    accentSoft: 'rgba(139, 92, 246, 0.24)',
    stats: ['Zero drift', 'Deduplicated'],
  },
  {
    id: 'replay',
    name: 'Evidence & Replay',
    desc: 'Pairs redacted screenshots, SHA-256 hashes, and before/after comparisons into PDF proof.',
    tag: 'PROOF · 06',
    severity: 'READY',
    color: '#06b6d4',
    accentSoft: 'rgba(6, 182, 212, 0.24)',
    stats: ['SHA-256', 'PDF export'],
  },
  {
    id: 'ai_explain',
    name: 'AI Explanation',
    desc: 'Turns complex warnings into plain English with copy-ready ethical fix snippets.',
    tag: 'NEW · 07',
    severity: 'AI',
    color: '#14b8a6',
    accentSoft: 'rgba(20, 184, 166, 0.26)',
    stats: ['Offline / LLM', 'Fix code'],
  },
  {
    id: 'ccpa_draft',
    name: 'CCPA Complaint Draft',
    desc: 'Generates an NCH-ready grievance citing India’s 2023 Dark Patterns Guidelines & hashes.',
    tag: 'NEW · 08',
    severity: 'LEGAL',
    color: '#f97316',
    accentSoft: 'rgba(249, 115, 22, 0.26)',
    stats: ['CCPA 2023', 'One-click'],
  },
  {
    id: 'trust_grade',
    name: 'Trust Grade A–F',
    desc: 'Scores every checkout 0–100 from real measured flags and hidden rupee impact.',
    tag: 'NEW · 09',
    severity: 'SCORE',
    color: '#22c55e',
    accentSoft: 'rgba(34, 197, 94, 0.26)',
    stats: ['0–100 scale', 'Live badge'],
  },
  {
    id: 'detrap',
    name: 'Live De-Trap Mode',
    desc: 'Neutralizes pressure timers, highlights pre-checked extras, and clarifies decline links.',
    tag: 'NEW · 10',
    severity: 'SHIELD',
    color: '#38bdf8',
    accentSoft: 'rgba(56, 189, 248, 0.26)',
    stats: ['Extension', 'Real-time'],
  },
  {
    id: 'price_watch',
    name: 'Fake Discount Watch',
    desc: 'Tracks product prices locally to catch inflated strikethrough MRPs across visits.',
    tag: 'NEW · 11',
    severity: 'WATCH',
    color: '#a855f7',
    accentSoft: 'rgba(168, 85, 247, 0.26)',
    stats: ['Price log', 'MRP check'],
  },
  {
    id: 'github_patch',
    name: 'GitHub Issue & Leaderboard',
    desc: 'Exports PR-ready patch diffs and ranks domains anonymously by verified flags.',
    tag: 'NEW · 12',
    severity: 'DEV',
    color: '#ec4899',
    accentSoft: 'rgba(236, 72, 153, 0.26)',
    stats: ['MD patch', 'Hostname only'],
  },
];

function mkEl(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined) continue;
    if (k === 'className') node.className = v;
    else if (k === 'textContent') node.textContent = v;
    else if (k === 'style') node.setAttribute('style', v);
    else node.setAttribute(k, String(v));
  }
  for (const c of children) {
    if (c === null || c === undefined) continue;
    node.append(typeof c === 'string' ? document.createTextNode(c) : c);
  }
  return node;
}

/* ---------------- 1. Short <= 2.0s Intro Overlay ---------------- */
export function runIntroSequence(force = false) {
  const overlay = document.getElementById('tp-intro');
  if (!overlay) return;

  if (REDUCED_MOTION() && !force) {
    overlay.hidden = true;
    overlay.classList.remove('is-active', 'is-ring', 'is-reveal');
    return;
  }

  const stage = overlay.querySelector('.tp-intro-ring');
  if (stage && !stage.hasChildNodes()) {
    const introItems = TRAPPROOF_FEATURES.slice(0, 8);
    // Include 4 key detectors + 4 newest gamechangers on the radial fan/ring so every card stays crisp & readable
    const curated = [
      TRAPPROOF_FEATURES[0],
      TRAPPROOF_FEATURES[1],
      TRAPPROOF_FEATURES[2],
      TRAPPROOF_FEATURES[6],
      TRAPPROOF_FEATURES[7],
      TRAPPROOF_FEATURES[8],
      TRAPPROOF_FEATURES[9],
      TRAPPROOF_FEATURES[10],
    ];
    curated.forEach((feat, i) => {
      const angle = (i / curated.length) * Math.PI * 2;
      const fanX = Math.round(Math.cos(angle) * 320);
      const fanY = Math.round(Math.sin(angle) * 185);
      const rotZ = (i % 2 === 0 ? 1 : -1) * (4 + (i % 3) * 3);
      const degY = Math.round((i / curated.length) * 360);

      const card = mkEl('div', {
        className: 'tp-intro-card',
        style: `--fc:${feat.color};--fx:${fanX}px;--fy:${fanY}px;--fr:${rotZ}deg;--ry:${degY}deg;`,
      }, [
        mkEl('span', { className: 'tp-intro-card-tag', textContent: feat.tag }),
        mkEl('strong', { textContent: feat.name }),
        mkEl('small', { textContent: feat.desc }),
      ]);
      stage.append(card);
    });
    void introItems;
  }

  if (overlay.__t1) clearTimeout(overlay.__t1);
  if (overlay.__t2) clearTimeout(overlay.__t2);
  if (overlay.__t3) clearTimeout(overlay.__t3);

  overlay.hidden = false;
  overlay.classList.remove('is-ring', 'is-reveal');
  void overlay.offsetWidth;
  overlay.classList.add('is-active');

  const finish = () => {
    clearTimeout(overlay.__t1);
    clearTimeout(overlay.__t2);
    clearTimeout(overlay.__t3);
    overlay.hidden = true;
    overlay.classList.remove('is-active', 'is-ring', 'is-reveal');
    document.removeEventListener('keydown', onEsc);
  };
  const onEsc = (e) => {
    if (e.key === 'Escape') finish();
  };

  overlay.onclick = finish;
  document.addEventListener('keydown', onEsc);

  overlay.__t1 = setTimeout(() => overlay.classList.add('is-ring'), 880);
  overlay.__t2 = setTimeout(() => overlay.classList.add('is-reveal'), 1820);
  overlay.__t3 = setTimeout(finish, 2600);
}

/* ---------------- 2. Offline Moving Colorful 3D Circle (Three.js r134) ---------------- */
export function initHero3DOrb() {
  const container = document.getElementById('overview-orb');
  if (!container) return;

  const fallbackOrb = container.querySelector('.orb-fallback');
  if (REDUCED_MOTION() || !window.THREE) {
    if (fallbackOrb) fallbackOrb.hidden = false;
    return;
  }

  const THREE = window.THREE;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'low-power' });
  } catch {
    if (fallbackOrb) fallbackOrb.hidden = false;
    return;
  }

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  renderer.setPixelRatio(dpr);
  const w = Math.max(240, container.clientWidth || 380);
  const h = Math.max(240, container.clientHeight || 380);
  renderer.setSize(w, h);
  renderer.domElement.className = 'orb-canvas';
  renderer.domElement.setAttribute('aria-hidden', 'true');
  container.append(renderer.domElement);
  if (fallbackOrb) fallbackOrb.hidden = true;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 100);
  camera.position.z = 3.25;

  const vertexShader = `
    uniform float uTime;
    varying vec3 vNormal;
    varying vec3 vPos;
    varying float vWave;
    void main() {
      vec3 p = position;
      float w1 = sin(p.x * 3.1 + uTime * 1.15) * cos(p.y * 2.8 - uTime * 0.9);
      float w2 = sin(p.z * 3.6 + uTime * 0.85) * 0.5;
      float disp = (w1 + w2) * 0.028;
      p += normal * disp;
      vWave = w1 + w2;
      vNormal = normalize(normalMatrix * normal);
      vPos = (modelViewMatrix * vec4(p, 1.0)).xyz;
      gl_Position = projectionMatrix * vec4(vPos, 1.0);
    }
  `;

  const fragmentShader = `
    uniform float uTime;
    uniform float uLight;
    varying vec3 vNormal;
    varying vec3 vPos;
    varying float vWave;

    vec3 palette(float t) {
      vec3 a = vec3(0.52, 0.52, 0.56);
      vec3 b = vec3(0.48, 0.44, 0.44);
      vec3 c = vec3(1.0, 1.0, 1.0);
      vec3 d = vec3(0.08, 0.34, 0.68);
      return a + b * cos(6.28318 * (c * t + d));
    }

    void main() {
      vec3 N = normalize(vNormal);
      vec3 V = normalize(-vPos);
      float fresnel = pow(1.0 - max(dot(N, V), 0.0), 2.35);
      float band = N.x * 0.45 + N.y * 0.55 + vWave * 0.25 + uTime * 0.14;
      vec3 col = palette(band);
      vec3 cAmber = vec3(0.98, 0.67, 0.18);
      vec3 cBlue = vec3(0.24, 0.56, 0.98);
      vec3 cGreen = vec3(0.14, 0.82, 0.56);
      vec3 accent = mix(cBlue, cAmber, smoothstep(-0.3, 0.6, sin(band * 3.1 + 0.6)));
      accent = mix(accent, cGreen, smoothstep(0.1, 0.85, cos(N.y * 2.5 - uTime * 0.7)));
      vec3 finalCol = mix(col * 0.45, accent, 0.62) + fresnel * mix(vec3(0.95, 0.88, 1.0), cAmber, 0.45) * 0.95;
      float coreDark = smoothstep(0.0, 0.92, dot(N, V));
      vec3 core = mix(vec3(0.04, 0.05, 0.07), vec3(0.14, 0.15, 0.20), uLight);
      finalCol = mix(finalCol, mix(core, finalCol, 0.58), coreDark * 0.42);
      float alpha = clamp(0.76 + fresnel * 0.24, 0.0, 1.0);
      gl_FragColor = vec4(finalCol, alpha);
    }
  `;

  const uniforms = {
    uTime: { value: 0 },
    uLight: { value: document.documentElement.getAttribute('data-theme') === 'light' ? 1.0 : 0.0 },
  };

  const sphere = new THREE.Mesh(
    new THREE.SphereGeometry(1.08, 72, 72),
    new THREE.ShaderMaterial({ vertexShader, fragmentShader, uniforms, transparent: true })
  );
  scene.add(sphere);

  const ring1 = new THREE.Mesh(
    new THREE.TorusGeometry(1.34, 0.018, 16, 120),
    new THREE.MeshBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.52 })
  );
  ring1.rotation.x = Math.PI * 0.36;
  ring1.rotation.y = Math.PI * 0.12;
  scene.add(ring1);

  const ring2 = new THREE.Mesh(
    new THREE.TorusGeometry(1.44, 0.012, 12, 120),
    new THREE.MeshBasicMaterial({ color: 0x3b82f6, transparent: true, opacity: 0.42 })
  );
  ring2.rotation.x = -Math.PI * 0.28;
  ring2.rotation.z = Math.PI * 0.22;
  scene.add(ring2);

  let mx = 0, my = 0, tx = 0, ty = 0;
  if (FINE_POINTER()) {
    container.addEventListener('pointermove', (e) => {
      const r = container.getBoundingClientRect();
      tx = ((e.clientX - r.left) / Math.max(1, r.width) - 0.5) * 0.6;
      ty = ((e.clientY - r.top) / Math.max(1, r.height) - 0.5) * 0.6;
    }, { passive: true });
    container.addEventListener('pointerleave', () => { tx = 0; ty = 0; });
  }

  let raf = 0;
  const start = performance.now();
  const resize = () => {
    const nw = Math.max(240, container.clientWidth || 380);
    const nh = Math.max(240, container.clientHeight || 380);
    camera.aspect = nw / nh;
    camera.updateProjectionMatrix();
    renderer.setSize(nw, nh);
  };
  window.addEventListener('resize', resize, { passive: true });

  const render = (now) => {
    const t = (now - start) * 0.001;
    uniforms.uTime.value = t;
    uniforms.uLight.value = document.documentElement.getAttribute('data-theme') === 'light' ? 1.0 : 0.0;
    mx += (tx - mx) * 0.06;
    my += (ty - my) * 0.06;
    sphere.rotation.y = t * 0.22 + mx;
    sphere.rotation.x = t * 0.09 + my;
    ring1.rotation.z = t * 0.18;
    ring2.rotation.y = -t * 0.14;
    renderer.render(scene, camera);
    raf = requestAnimationFrame(render);
  };
  raf = requestAnimationFrame(render);

  document.addEventListener('visibilitychange', () => {
    if (document.hidden && raf) { cancelAnimationFrame(raf); raf = 0; }
    else if (!document.hidden && !raf) raf = requestAnimationFrame(render);
  });
}

/* ---------------- 3. Dual Opposite-Direction Feature Card Belts (NO code conversion!) ---------------- */
function createFeatureBelt(beltId, direction = -1) {
  const belt = document.getElementById(beltId);
  if (!belt) return;

  const cardsEl = belt.querySelector('.distill-cards');
  if (!cardsEl) return;
  cardsEl.replaceChildren();
  const reduce = REDUCED_MOTION();

  const data = direction > 0 ? [...TRAPPROOF_FEATURES].reverse() : [...TRAPPROOF_FEATURES];

  const items = data.map((feat) => {
    const card = mkEl('div', {
      className: 'distill-card',
      style: `--fc:${feat.color};--fc-soft:${feat.accentSoft};--mx:50%;--my:80%;`,
    }, [
      mkEl('div', { className: 'dc-glow-border', 'aria-hidden': 'true' }),
      mkEl('div', { className: 'dc-top' }, [
        mkEl('span', { className: 'dc-tag', textContent: feat.tag }),
        mkEl('span', { className: 'dc-sev', textContent: feat.severity }),
      ]),
      mkEl('div', { className: 'dc-title', textContent: feat.name }),
      mkEl('p', { className: 'dc-desc', textContent: feat.desc }),
      mkEl('div', { className: 'dc-foot' }, feat.stats.map((s) => mkEl('span', { textContent: s }))),
    ]);
    if (FINE_POINTER()) {
      card.addEventListener('pointermove', (e) => {
        const r = card.getBoundingClientRect();
        card.style.setProperty('--mx', `${(((e.clientX - r.left) / Math.max(1, r.width)) * 100).toFixed(1)}%`);
        card.style.setProperty('--my', `${(((e.clientY - r.top) / Math.max(1, r.height)) * 100).toFixed(1)}%`);
      }, { passive: true });
    }
    cardsEl.append(card);
    return { feat, card };
  });

  let W = 1, H = 1, cw = 320, ch = 148, gap = 22;
  const measure = () => {
    const r = belt.getBoundingClientRect();
    W = Math.max(300, r.width);
    H = Math.max(150, r.height);
    const cr = items[0].card.getBoundingClientRect();
    cw = cr.width || 300;
    ch = cr.height || 148;
    gap = Math.max(16, Math.min(26, W * 0.02));
  };
  measure();
  window.addEventListener('resize', measure, { passive: true });

  let off = direction > 0 ? 40 : 120;
  let vel = 0, hover = 0, hoverT = 0, dragging = false, lastX = 0, lastT = 0;
  const AUTO = () => (reduce ? 0 : direction * Math.max(44, W * 0.048));
  let last = performance.now();

  belt.addEventListener('pointerenter', () => { hoverT = 1; });
  belt.addEventListener('pointerleave', () => { hoverT = 0; });
  belt.addEventListener('pointerdown', (e) => {
    dragging = true;
    belt.classList.add('is-drag');
    belt.setPointerCapture(e.pointerId);
    lastX = e.clientX;
    lastT = performance.now();
    vel = 0;
  });
  belt.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const now = performance.now();
    const dx = e.clientX - lastX;
    off += dx;
    vel = (dx / Math.max(8, now - lastT)) * 1000 * 0.75 + vel * 0.25;
    lastX = e.clientX;
    lastT = now;
  });
  const endDrag = () => {
    if (!dragging) return;
    dragging = false;
    belt.classList.remove('is-drag');
  };
  belt.addEventListener('pointerup', endDrag);
  belt.addEventListener('pointercancel', endDrag);

  const frame = (now) => {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    hover += (hoverT - hover) * (1 - Math.exp(-dt * 4));
    if (!dragging) {
      const target = AUTO() * (1 - 0.65 * hover);
      vel += (target - vel) * (1 - Math.exp(-dt * 2.2));
      off += vel * dt;
    }

    const span = cw + gap;
    const period = span * items.length;
    const cardTop = Math.max(12, (H - ch) / 2);

    items.forEach((it, idx) => {
      let x = off + idx * span;
      x = (((x + span) % period) + period) % period - span;
      it.card.style.transform = `translate3d(${x}px, ${cardTop}px, 0)`;
    });

    requestAnimationFrame(frame);
  };

  requestAnimationFrame(frame);
}

export function initDualDistillBelts() {
  createFeatureBelt('distill-belt-top', 1);     // upper belt moves RIGHT
  createFeatureBelt('distill-belt-bottom', -1); // lower belt moves LEFT (opposite!)
}

/* ---------------- 4. Dynamic Cursor Glow on Feature Card Curves ---------------- */
export function bindGlowCards(root = document) {
  if (!FINE_POINTER()) return;
  for (const card of root.querySelectorAll('.glow-card')) {
    if (card.dataset.glowBound) continue;
    card.dataset.glowBound = '1';
    card.addEventListener('pointermove', (e) => {
      const r = card.getBoundingClientRect();
      const x = ((e.clientX - r.left) / Math.max(1, r.width)) * 100;
      const y = ((e.clientY - r.top) / Math.max(1, r.height)) * 100;
      card.style.setProperty('--mx', `${x.toFixed(1)}%`);
      card.style.setProperty('--my', `${y.toFixed(1)}%`);
    }, { passive: true });
  }
}

/* ---------------- 4. Smooth Scroll-Reveal & Micro-Animations ---------------- */
export function initRevealAnimations() {
  if (REDUCED_MOTION() || !('IntersectionObserver' in window)) return;
  const targets = document.querySelectorAll('.intro-statement, .intro-pillar, .ov-table-card, .ov-shield-card');
  if (!targets.length) return;
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (e.isIntersecting) {
        e.target.classList.add('is-inview');
        io.unobserve(e.target);
      }
    }
  }, { threshold: 0.12 });
  for (const el of targets) {
    el.classList.add('will-reveal');
    io.observe(el);
  }
}

export function initShowcase() {
  runIntroSequence(false);
  initDualDistillBelts();
  bindGlowCards();
  initRevealAnimations();
  document.getElementById('replay-intro-btn')?.addEventListener('click', () => runIntroSequence(true));
}
