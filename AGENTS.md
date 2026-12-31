# TrapProof 2.0 Agent Instructions

When working on this repository, always remember and apply these installed global skills when relevant:

- **`ui-ux-pro-max`** (`~/.gemini/config/skills/ui-ux-pro-max/`) — UI/UX review, SVG icon discipline, accessibility, contrast, reduced motion, responsive layout, and `design-system/trapproof/MASTER.md`.
- **`emil-design-eng`** (`~/.gemini/config/skills/emil-design-eng/`, plus `improve-animations`, `fix-layout-shift`, `break-ui`) — Motion tokens (`--ease-out: cubic-bezier(0.23, 1, 0.32, 1)`), button press feedback (`scale(0.97)`), hover gating (`@media (hover: hover) and (pointer: fine)`), `<dialog>` `@starting-style` polish, and reduced-motion fallbacks.
- **`design-system`** & **`ui-styling`** (`~/.gemini/config/skills/`) — Token consistency across light and dark modes.
- **`unslop`** (`~/.gemini/config/skills/unslop/`) — Anti-AI-slop refinement: remove cliché phrasing, uppercase eyebrows, redundant gradients, and nested wrapper noise.
- **`hallmark`** (`~/.gemini/config/skills/hallmark/`) — Anti-AI-slop floor & `scripts/sloplint.mjs` verification (centralized `:root` tokens, AA contrast, `text-wrap: balance`, GPU-only `transform`/`opacity` animations, `overflow-x: clip`, metadata).
- **`hairline-create`** & **`hairline-adopt`** (`~/.gemini/config/skills/hairline-*/`) — Lightweight 1px isometric SVG technical figures with subtle hover elevation.
- **`21st`**, **`21st-registry`**, **`21st-design-sync`** (`~/.gemini/config/skills/21st*/`) — Reference patterns installed globally. Note: `meta/astryx` (React/StyleX component library) and `21st-dev/magic-mcp` (requires API key + React/Tailwind registry) are **not** dropped into this zero-build vanilla HTML/CSS/JS app.
- **`ECC`** (`~/.gemini/config/plugins/ecc/`) — Engineering quality workflows:
  - `click-path-audit` — Trace interactive buttons/modals/async handlers for Sequential Undo and Async Race bugs.
  - `production-audit` — Verify health checks, security headers, error handling, and deployment readiness.
  - `security-review` — Maintain local allowlist, SSRF guards, zero `innerHTML`, and strict CSP (`script-src 'self'`).
  - `verification-loop` — Re-run `pytest`, benchmark, and live browser checks after every significant change.

Always preserve TrapProof's core contract: real Playwright Chromium observations, blind separation between TrapLab operator config and detection engine, exact integer minor-unit (paise) arithmetic, and zero fabricated metrics.

## Permanent UI / Design Engineering Standards (Always Remember)
Apply these principles on every frontend update:
1. **Visual hierarchy & Type Scale** — Short, meaningful headings (`--text-xs` through `--text-3xl`, tight display tracking `-0.03em`).
2. **12-column Grid** — Use `.grid-12` + `.span-*` collapsing cleanly on mobile (`390px`, zero horizontal overflow).
3. **One Accent Colour & Consistent Colour System** — Single brand accent (`#0d9488` Teal); remove unnecessary multi-stop gradients; reserve red/emerald/amber strictly for semantic status (`FLAG`/`PASS`/`REVIEW`).
4. **Consistent Spacing & Fewer Containers** — 4/8px spacing tokens (`--space-1`–`--space-8`); prefer crisp hairline dividers over nested boxes.
5. **Icon Consistency & Text Alignment** — Uniform inline stroke SVGs (`16–18px`); left-aligned prose, right-aligned `tabular-nums` currency columns.
6. **Realistic Content & Image Consistency** — Real SQLite-backed data only; consistent `16:10`/`16:9` `object-fit: cover` framing on all visuals.
7. **Purposeful Motion & Craft** — Locally vendored `GSAP 3.15.1` + `ScrollTrigger` (hero entrance, count-up, view transitions, `ScrollTrigger.batch` card reveals, `quickTo` magnetic buttons), `Lenis 1.3.32` smooth scroll synced to `gsap.ticker` (with `data-lenis-prevent` on modals/sidebar nav), and `Vanta.NET 0.5.24` (`Three.js r134`) hero mesh (+ static `hero-shield.png` fallback) under strict `script-src 'self'` CSP. Also preserves staggered reveals, scroll-linked progress hairline, expandable search (`/` shortcut), skeleton handoffs, gliding nav pill, toggle squash, origin-aware `<dialog>` entrances, fine-pointer velocity tilt, liquid-heart finding bookmarks, tactile `:active` press (`scale(0.97)`), keyboard awareness (`1–8`, `/`, `t`, `Esc`), and full `prefers-reduced-motion` support.
