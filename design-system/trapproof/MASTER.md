# TrapProof 2.0 — Design System (MASTER)

Generated & curated using **ui-ux-pro-max** rules, honoring the authoritative TrapProof 2.0 specification (dark-navy/white with restrained teal and explicit severity colors).

## Brand & Tokens

| Token | Light Mode | Dark Mode | Usage |
|---|---|---|---|
| `--navy` | `#0b192c` | `#0b192c` | Topbar, sidebar, table headers, primary brand anchor |
| `--teal` | `#0d9488` | `#0d9488` | Primary interactive accent, active nav, CTAs |
| `--bg` | `#f4f7fb` | `#07101d` | Page canvas |
| `--surface` | `#ffffff` | `#0f1f36` | Cards, panels, modals |
| `--border` | `#dde4ee` | `#1e3554` | Subtle dividers and card outlines |
| `--text` | `#0f172a` | `#e2e8f0` | Primary body text (≥ 4.5:1 contrast) |
| `--muted` | `#475569` | `#94a3b8` | Secondary captions & labels |
| `--flag` | `#dc2626` | `#fca5a5` (text) | `FLAG` / `persists` / `regression` (always paired with icon + label) |
| `--pass` | `#059669` | `#6ee7b7` (text) | `PASS` / `resolved` / `confirmed` (always paired with icon + label) |
| `--review` | `#b45309` | `#fcd34d` (text) | `REVIEW` (contextual human check) |
| `--inc` | `#475569` | `#cbd5e1` (text) | `INCONCLUSIVE` (missing evidence / extraction failure) |

## Typography
- System sans stack (`-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`) for instant zero-network local rendering, plus `ui-monospace` with `font-variant-numeric: tabular-nums` for INR currency, IDs, and timestamps.
- Minimum readable body size `14px–16px`, line-height `1.5`.

## UI/UX Pro Max & Emil Design Engineering Standards
1. **One Accent Colour** — Teal `#0d9488` exclusively for interactive chrome; remove unnecessary decorative gradients.
2. **12-Column Grid & Type Scale** — `.grid-12` / `.span-*`, modular scale `--text-xs` → `--text-3xl`, 4/8px spacing tokens `--space-1` → `--space-8`, minimal nested containers.
3. **Crisp SVG Icons** — Uniform `16–18px` stroke inline SVG icons in navigation, actions, and status badges (no emoji icons).
4. **Micro-Interactions & Atmosphere** — WebGL contour hero (static fallback), staggered reveal (`--stagger-i`), scroll-linked progress bar, expandable search (`/`), skeleton handoff, gliding tab pill, toggle squash, origin-aware dialogs, fine-pointer magnetic buttons & velocity tilt, liquid-heart bookmarks, press feedback (`scale(0.97)`), loading spinners, keyboard shortcuts (`1–8`, `/`, `t`, `Esc`).
5. **Accessibility & Motion Safety** — Semantic landmarks, `:focus-visible` teal outline, `44px` coarse-pointer targets, `prefers-reduced-motion` respected everywhere, verified at `1440px` and `390px`.
