/**
 * TrapProof 2.0 — Console Motion Module (effects.js)
 * Strict CSP compliant: locally vendored GSAP 3.15.1 + ScrollTrigger and Lenis 1.3.32.
 * Restrained instrument motion: amber active-tab underline glide, crisp view crossfades,
 * one-time SVG waterfall bar draw, Lenis inertial scroll, and subtle magnetic pull.
 * Zero Vanta/glowing wireframe noise. Full prefers-reduced-motion compliance.
 */

const REDUCED_MOTION = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const FINE_POINTER = () => window.matchMedia('(hover: hover) and (pointer: fine)').matches;
const BOOKMARKS_KEY = 'trapproof_starred_findings';

let lenisInstance = null;
let gsapInitialized = false;
let pillInitialized = false;

export function getStarredFindings() {
  try {
    return new Set(JSON.parse(localStorage.getItem(BOOKMARKS_KEY) || '[]'));
  } catch {
    return new Set();
  }
}

export function toggleStarredFinding(id) {
  const set = getStarredFindings();
  const nowStarred = !set.has(id);
  if (nowStarred) set.add(id);
  else set.delete(id);
  localStorage.setItem(BOOKMARKS_KEY, JSON.stringify([...set]));
  return nowStarred;
}

/* ---------------- Calm WebGL Instrument Contour Hero (amber on graphite) ---------------- */
export function initHeroWebGL() {
  const canvas = document.getElementById('overview-webgl');
  const fallback = document.querySelector('.overview-hero-fallback');
  if (!canvas) return;
  if (REDUCED_MOTION()) {
    canvas.hidden = true;
    if (fallback) fallback.hidden = false;
    return;
  }
  let gl = null;
  try { gl = canvas.getContext('webgl', { alpha: true, antialias: true, powerPreference: 'low-power' }); } catch { gl = null; }
  if (!gl) {
    canvas.hidden = true;
    if (fallback) fallback.hidden = false;
    return;
  }
  const vsSrc = 'attribute vec2 a_pos; void main(){ gl_Position = vec4(a_pos,0.0,1.0); }';
  const fsSrc = `
    precision mediump float;
    uniform vec2 u_res;
    uniform float u_time;
    uniform vec2 u_mouse;
    uniform float u_light;
    void main(){
      vec2 uv = gl_FragCoord.xy / max(u_res, vec2(1.0));
      vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0);
      vec2 m = (u_mouse - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0);
      float d = length(p - m * 0.35);
      float grid = abs(sin((p.x + sin(p.y * 2.1 + u_time * 0.18) * 0.08) * 18.0)) * 0.5 + 0.5;
      float ring = sin(d * 10.0 - u_time * 0.45) * 0.5 + 0.5;
      float line = smoothstep(0.92, 0.995, ring * 0.65 + grid * 0.35);
      float glow = exp(-d * 2.6) * 0.16;
      vec3 baseDark = vec3(0.082, 0.088, 0.106);
      vec3 baseLight = vec3(0.933, 0.925, 0.902);
      vec3 amberDark = vec3(0.918, 0.702, 0.031);
      vec3 amberLight = vec3(0.686, 0.431, 0.055);
      vec3 base = mix(baseDark, baseLight, u_light);
      vec3 accent = mix(amberDark, amberLight, u_light);
      float fade = smoothstep(0.1, 0.92, uv.x);
      vec3 col = mix(base, accent, clamp((line * 0.24 + glow) * fade, 0.0, 0.32));
      gl_FragColor = vec4(col, 1.0);
    }
  `;
  const compile = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null;
  };
  const vs = compile(gl.VERTEX_SHADER, vsSrc);
  const fs = compile(gl.FRAGMENT_SHADER, fsSrc);
  if (!vs || !fs) { canvas.hidden = true; if (fallback) fallback.hidden = false; return; }
  const prog = gl.createProgram();
  gl.attachShader(prog, vs); gl.attachShader(prog, fs); gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) { canvas.hidden = true; if (fallback) fallback.hidden = false; return; }
  gl.useProgram(prog);
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, 'a_pos');
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const uRes = gl.getUniformLocation(prog, 'u_res');
  const uTime = gl.getUniformLocation(prog, 'u_time');
  const uMouse = gl.getUniformLocation(prog, 'u_mouse');
  const uLight = gl.getUniformLocation(prog, 'u_light');
  let mx = 0.78, my = 0.5, tx = 0.78, ty = 0.5, raf = 0;
  const hero = canvas.parentElement;
  const resize = () => {
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = Math.max(1, Math.floor(canvas.clientWidth * dpr));
    const h = Math.max(1, Math.floor(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; gl.viewport(0, 0, w, h); }
  };
  if (hero && FINE_POINTER()) {
    hero.addEventListener('pointermove', (e) => {
      const r = hero.getBoundingClientRect();
      tx = (e.clientX - r.left) / Math.max(1, r.width);
      ty = 1 - (e.clientY - r.top) / Math.max(1, r.height);
    }, { passive: true });
  }
  const draw = (now) => {
    resize();
    mx += (tx - mx) * 0.06;
    my += (ty - my) * 0.06;
    const isLight = document.documentElement.getAttribute('data-theme') === 'light' ? 1.0 : 0.0;
    gl.uniform2f(uRes, canvas.width, canvas.height);
    gl.uniform1f(uTime, now * 0.001);
    gl.uniform2f(uMouse, mx, my);
    gl.uniform1f(uLight, isLight);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    raf = requestAnimationFrame(draw);
  };
  if (fallback) fallback.hidden = true;
  raf = requestAnimationFrame(draw);
  window.addEventListener('resize', resize, { passive: true });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && raf) { cancelAnimationFrame(raf); raf = 0; }
    else if (!document.hidden && !raf) raf = requestAnimationFrame(draw);
  });
}

/* Kept as harmless no-op export */
export function setHeroVantaActive() {}

/* ---------------- 1. Lenis Smooth Scroll + GSAP Ticker Sync ---------------- */
export function initSmoothScroll() {
  if (REDUCED_MOTION() || !window.Lenis) return null;

  lenisInstance = new window.Lenis({
    duration: 0.95,
    easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
    smoothWheel: true,
    touchMultiplier: 1.1,
    prevent: (node) => Boolean(
      node.closest?.('dialog, iframe, .topnav, textarea, select, .table-wrapper, [data-lenis-prevent]')
    ),
  });

  if (window.gsap && window.ScrollTrigger) {
    lenisInstance.on('scroll', window.ScrollTrigger.update);
    window.gsap.ticker.add((time) => lenisInstance?.raf(time * 1000));
    window.gsap.ticker.lagSmoothing(0);
  } else {
    const raf = (time) => {
      lenisInstance?.raf(time);
      requestAnimationFrame(raf);
    };
    requestAnimationFrame(raf);
  }

  const syncDialogLock = () => {
    if (!lenisInstance) return;
    if (document.querySelector('dialog[open]')) lenisInstance.stop();
    else lenisInstance.start();
  };
  const mo = new MutationObserver(syncDialogLock);
  for (const dlg of document.querySelectorAll('dialog')) {
    mo.observe(dlg, { attributes: true, attributeFilter: ['open'] });
  }
  return lenisInstance;
}

export function notifyLayoutChange() {
  try { lenisInstance?.resize(); } catch { /* ignore */ }
  try { window.ScrollTrigger?.refresh(); } catch { /* ignore */ }
}

/* ---------------- 2. GSAP + ScrollTrigger (Instrument-Grade) ---------------- */
function initGsapAnimations() {
  if (!window.gsap || gsapInitialized) return;
  gsapInitialized = true;
  const { gsap, ScrollTrigger } = window;
  if (ScrollTrigger) gsap.registerPlugin(ScrollTrigger);

  const mm = gsap.matchMedia();
  mm.add('(prefers-reduced-motion: no-preference)', () => {
    const bar = document.querySelector('.scroll-progress');
    if (bar && ScrollTrigger && !CSS.supports('animation-timeline', 'scroll()')) {
      gsap.fromTo(
        bar,
        { scaleX: 0 },
        {
          scaleX: 1,
          ease: 'none',
          scrollTrigger: { trigger: document.documentElement, start: 'top top', end: 'bottom bottom', scrub: 0.2 },
        }
      );
    }

    const lead = document.querySelectorAll('#view-setup .stage-lead h1, #view-setup .stage-lede, #view-setup .setup-form-clean, #latest-record-panel');
    if (lead.length) {
      gsap.fromTo(
        lead,
        { opacity: 0, y: 10 },
        { opacity: 1, y: 0, duration: 0.34, stagger: 0.05, ease: 'power2.out', clearProps: 'transform,opacity' }
      );
    }

    for (const numEl of document.querySelectorAll('#view-setup [data-count-to]')) {
      const target = Number(numEl.dataset.countTo || '0');
      const c = { v: 0 };
      gsap.to(c, {
        v: target,
        duration: 0.45,
        ease: 'power2.out',
        onUpdate: () => { numEl.textContent = String(Math.round(c.v)); },
        onComplete: () => { numEl.textContent = String(target); },
      });
    }
  });
}

export function animateViewEnter(panel) {
  if (!panel || REDUCED_MOTION() || !window.gsap) return;
  const { gsap } = window;
  gsap.killTweensOf(panel);
  gsap.fromTo(
    panel,
    { opacity: 0, y: 6 },
    { opacity: 1, y: 0, duration: 0.2, ease: 'power2.out', clearProps: 'transform,opacity' }
  );
  animateScrollCards(panel);
}

export function animateScrollCards(root) {
  if (!root || REDUCED_MOTION() || !window.gsap) return;
  const { gsap, ScrollTrigger } = window;
  const targets = [...root.querySelectorAll('.card, .finding-card, .kpi-card, .console-panel')].filter(
    (el) => !el.closest('[hidden]') && !el.dataset.gsapRevealed
  );
  if (!targets.length) return;
  for (const el of targets) el.dataset.gsapRevealed = '1';

  if (ScrollTrigger) {
    ScrollTrigger.batch(targets, {
      start: 'top 96%',
      once: true,
      onEnter: (batch) => {
        gsap.fromTo(
          batch,
          { opacity: 0, y: 8 },
          { opacity: 1, y: 0, duration: 0.28, stagger: 0.035, ease: 'power2.out', clearProps: 'transform,opacity' }
        );
      },
    });
    ScrollTrigger.refresh();
  }
}

export function animateWaterfallBars(svg) {
  if (!svg || REDUCED_MOTION() || !window.gsap) return;
  const rects = svg.querySelectorAll('rect[data-wf-bar]');
  if (!rects.length) return;
  window.gsap.fromTo(
    rects,
    { scaleY: 0, transformOrigin: '50% 100%' },
    { scaleY: 1, duration: 0.42, stagger: 0.055, ease: 'power3.out', clearProps: 'transform' }
  );
}

/* ---------------- 3. Horizontal Gliding 2px Amber Tab Underline ---------------- */
export function updateNavPill() {
  const bar = document.getElementById('nav-glide-pill');
  const active = document.querySelector('.topnav .nav-btn[aria-current="page"]');
  const nav = document.querySelector('.topnav');
  if (!bar || !nav) return;
  if (!active) {
    if (window.gsap) window.gsap.to(bar, { opacity: 0, duration: 0.14 });
    else bar.style.opacity = '0';
    return;
  }

  const navRect = nav.getBoundingClientRect();
  const btnRect = active.getBoundingClientRect();
  const x = Math.round(btnRect.left - navRect.left + nav.scrollLeft);
  const width = Math.round(btnRect.width);

  if (window.gsap && pillInitialized && !REDUCED_MOTION()) {
    window.gsap.to(bar, {
      x,
      width,
      opacity: 1,
      duration: 0.22,
      ease: 'power3.out',
      overwrite: 'auto',
    });
  } else {
    bar.style.width = `${width}px`;
    bar.style.transform = `translate3d(${x}px, 0, 0)`;
    bar.style.opacity = '1';
    if (window.gsap) window.gsap.set(bar, { x, width, opacity: 1 });
    pillInitialized = true;
  }
}

/* ---------------- 4. Subtle Magnetic Pull (GSAP quickTo, fine pointer) ---------------- */
export function bindMagneticButtons(root = document) {
  if (!FINE_POINTER() || REDUCED_MOTION()) return;
  const gsap = window.gsap;
  for (const btn of root.querySelectorAll('.btn-magnetic')) {
    if (btn.dataset.magBound) continue;
    btn.dataset.magBound = '1';
    const xTo = gsap ? gsap.quickTo(btn, 'x', { duration: 0.24, ease: 'power3.out' }) : null;
    const yTo = gsap ? gsap.quickTo(btn, 'y', { duration: 0.24, ease: 'power3.out' }) : null;
    btn.addEventListener('pointermove', (e) => {
      const r = btn.getBoundingClientRect();
      const dx = ((e.clientX - (r.left + r.width / 2)) / (r.width / 2)) * 2.5;
      const dy = ((e.clientY - (r.top + r.height / 2)) / (r.height / 2)) * 2;
      if (xTo && yTo) { xTo(dx); yTo(dy); }
    }, { passive: true });
    btn.addEventListener('pointerleave', () => {
      if (xTo && yTo) { xTo(0); yTo(0); }
    });
  }
}

export function bindVelocityTilt(root = document) {
  if (!FINE_POINTER() || REDUCED_MOTION()) return;
  for (const card of root.querySelectorAll('[data-tilt]')) {
    if (card.dataset.tiltBound) continue;
    card.dataset.tiltBound = '1';
    let lastX = 0, lastY = 0, lastT = performance.now();
    card.addEventListener('pointermove', (e) => {
      const r = card.getBoundingClientRect();
      const now = performance.now();
      const dt = Math.max(16, now - lastT);
      const vx = Math.max(-1.2, Math.min(1.2, (e.clientX - lastX) / dt));
      const vy = Math.max(-1.2, Math.min(1.2, (e.clientY - lastY) / dt));
      lastX = e.clientX; lastY = e.clientY; lastT = now;
      const px = (e.clientX - r.left) / Math.max(1, r.width) - 0.5;
      const py = (e.clientY - r.top) / Math.max(1, r.height) - 0.5;
      const rx = (-py * 2.2 - vy * 0.8).toFixed(2);
      const ry = (px * 2.2 + vx * 0.8).toFixed(2);
      card.style.transform = `perspective(960px) rotateX(${rx}deg) rotateY(${ry}deg)`;
    }, { passive: true });
    card.addEventListener('pointerleave', () => { card.style.transform = ''; });
  }
}

/* ---------------- 5. Toggle Squash ---------------- */
export function triggerToggleSquash(el) {
  if (!el || REDUCED_MOTION()) return;
  el.classList.remove('is-squashing');
  void el.offsetWidth;
  el.classList.add('is-squashing');
}

/* ---------------- 6. Search Expand ---------------- */
export function initSearchExpand(onFilter) {
  const wrap = document.getElementById('search-expand');
  const toggle = document.getElementById('search-toggle-btn');
  const input = document.getElementById('global-search-input');
  if (!wrap || !toggle || !input) return;

  const open = () => {
    wrap.classList.add('is-open');
    toggle.setAttribute('aria-expanded', 'true');
    setTimeout(() => input.focus(), 40);
  };
  const close = () => {
    if (input.value) return;
    wrap.classList.remove('is-open');
    toggle.setAttribute('aria-expanded', 'false');
  };

  toggle.addEventListener('click', () => {
    if (wrap.classList.contains('is-open')) {
      input.value = '';
      if (onFilter) onFilter('');
      wrap.classList.remove('is-open');
      toggle.setAttribute('aria-expanded', 'false');
    } else {
      open();
    }
  });

  input.addEventListener('input', () => { if (onFilter) onFilter(input.value.trim().toLowerCase()); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      input.value = '';
      if (onFilter) onFilter('');
      wrap.classList.remove('is-open');
      toggle.setAttribute('aria-expanded', 'false');
      toggle.focus();
    }
  });
  input.addEventListener('blur', () => setTimeout(close, 150));
  return { open, input };
}

/* ---------------- 7. Keyboard Shortcuts ---------------- */
export function initKeyboardShortcuts({ switchView, openSearch, toggleTheme }) {
  const map = { '1': 'setup', '2': 'findings', '3': 'replay', '4': 'history', '5': 'guide' };
  document.addEventListener('keydown', (e) => {
    const tag = (e.target?.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select' || e.target?.isContentEditable) return;
    if (e.metaKey || e.ctrlKey || e.altKey || document.querySelector('dialog[open]')) return;
    if (e.key === '/') { e.preventDefault(); if (openSearch) openSearch(); }
    else if (e.key.toLowerCase() === 't') { if (toggleTheme) toggleTheme(); }
    else if (map[e.key]) { switchView(map[e.key]); }
  });
}

/* ---------------- 8. Liquid Heart Bookmark Button ---------------- */
export function createLiquidHeartButton(findingId, onChange) {
  const starred = getStarredFindings().has(findingId);
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = `liquid-heart-btn${starred ? ' is-starred' : ''}`;
  btn.setAttribute('aria-pressed', String(starred));
  btn.setAttribute('aria-label', starred ? 'Remove bookmark' : 'Bookmark finding');
  btn.title = 'Bookmark key finding';

  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'heart-svg');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', 'M12 21s-7.2-4.6-9.5-8.9C.7 8.4 3 4.5 6.8 4.5c2.1 0 3.7 1.1 5.2 2.8 1.5-1.7 3.1-2.8 5.2-2.8 3.8 0 6.1 3.9 4.3 7.6C19.2 16.4 12 21 12 21z');
  svg.append(path);
  btn.append(svg);

  btn.addEventListener('click', () => {
    const active = toggleStarredFinding(findingId);
    btn.classList.toggle('is-starred', active);
    btn.setAttribute('aria-pressed', String(active));
    btn.setAttribute('aria-label', active ? 'Remove bookmark' : 'Bookmark finding');
    if (!REDUCED_MOTION() && active) {
      btn.classList.remove('is-popping');
      void btn.offsetWidth;
      btn.classList.add('is-popping');
    }
    if (onChange) onChange(active);
  });
  return btn;
}

export function initEffects(callbacks = {}) {
  initHeroWebGL();
  initSmoothScroll();
  initGsapAnimations();
  updateNavPill();
  bindMagneticButtons(document);
  bindVelocityTilt(document);
  const search = initSearchExpand(callbacks.onSearch);
  initKeyboardShortcuts({
    switchView: callbacks.switchView,
    openSearch: () => search?.open(),
    toggleTheme: callbacks.toggleTheme,
  });
  window.addEventListener('resize', () => {
    updateNavPill();
    notifyLayoutChange();
  }, { passive: true });
}
