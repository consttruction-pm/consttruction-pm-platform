# CUBI Platform Visual System

Status: Registered baseline
Audit date: 2026-10-05
Scope: Web, Desktop, Mobile client presentation layers, exported visual/report surfaces, and future brand assets.

## Purpose

CUBI uses a professional engineering-oriented visual language. The brand palette defines CUBI identity, not a mandatory limit on workspace presentation. Workspace themes, window backgrounds, panel surfaces, WBS level treatments, Gantt backgrounds and user-selected colors may use broader coordinated palettes when they improve readability, hierarchy, accessibility or user preference.

## Registered brand palette

| Token | Hex | Role |
|---|---|---|
| Deep Navy | #0F2747 | Primary brand, navigation, authoritative UI chrome |
| Navy Dark | #081A2F | Dark hero/footer, high-contrast brand surfaces |
| Engineering Blue | #1976D2 | Primary interactive/data accent, links, focus, selected states |
| Copper Orange | #F28C28 | Primary commercial CTA, key highlight, limited emphasis |
| Brushed Titanium | #B8BDC5 | Metallic brand accent and restrained chrome |
| Titanium Light | #E8EBEF | Light metallic support surface and subtle separators |
| Titanium Dark | #707883 | Metallic detail/texture contrast |
| Titanium Mid | #E1E5E9 | Mid-tone metallic blend support |
| Neutral Border | #D9E0E7 | Standard UI border |
| Neutral Divider | #E6E9EE | Table/divider lines |
| Neutral Subtle | #F7FAFD | Low-contrast hover/support surface |

### Semantic status colors

Status/KPI semantics are separate from brand identity:
- Success: #2E8B57
- Warning: #D99A00
- Error: #D64545
- Informational: Engineering Blue

These colors may appear in schedules, alerts, KPI cards, validation states and audit outcomes because their meaning is semantic.

## Usage rules

### Homepage

The registered homepage direction is:
- Dark Navy hero.
- Copper Orange primary CTA.
- Engineering Blue for controlled highlights and technical accents.
- Light sections after the hero.
- Product/dashboard visuals stay primarily neutral/light so project data remains readable.
- Footer may use Navy Dark.

### Product workspace

The main application workspace remains calm and data-first:
- provide complete, usable light and dark workspace themes;
- allow configurable workspace, window, panel, grid and Gantt background colors;
- allow coordinated theme palettes and distinct but consistent window-level color treatments;
- retain sufficient text contrast, visible selection/focus states and distinguishable semantic status colors;
- preserve activity/status/criticality/selection meaning independently of WBS grouping colors;
- permit user-selected colors and custom theme palettes without requiring every color to be a tint of a brand token;
- keep branded logo colors and commercial brand surfaces governed by the registered brand palette, while treating workspace presentation as a separately configurable product capability.

### Brushed-metal texture

The metallic treatment is intentionally subtle and restricted to brand chrome:
- logo frames/marks;
- selected header/navigation accents;
- limited premium brand details;
- future app/report title bars where appropriate.

Use the registered --cubi-brushed-metal CSS token rather than creating new metallic gradients.

Do not use brushed-metal texture as a background for dense tables, Gantt charts, forms, dashboards or control-room panels.

## Typography

- Latin: Inter.
- Persian/RTL: Vazirmatn.
- The font stack is shared by the Web CSS and should remain multilingual-safe.
- Typography changes must not introduce a separate visual system for Persian.

## Logo

The **uploaded CUBI Platform logo sheet supplied on 2026-10-06 is the final brand reference**. It is the single source of truth for the CUBI mark and lockups across Web, Desktop and Mobile.

Approved variants shown in that reference:
- Full logo / CUBI Platform lockup.
- Icon-only mark for favicon, app, dashboard and compact navigation.
- Light app icon.
- Dark app icon.
- Light/dark presentation variants.
- Brand lockup with the tagline: "Plan. Control. Build Smarter."

Implementation rules:
- Preserve the approved geometry, proportions, spacing and lockup.
- Do not redraw, simplify, recolor or create a competing CUBI mark.
- The logo's own approved blue/cyan/teal facets are **logo-specific identity colors** and may remain inside the logo asset. They are not a license to introduce cyan/teal as general UI accent colors.
- Outside the logo asset, application UI continues to use the registered CUBI palette and semantic status colors.
- Application clients (Desktop, Mobile and the Web workspace) resolve to the single canonical logo asset and must consume the exact same canonical logo file path, `apps/web/public/cubi-platform-logo-primary.svg`. No separate light/dark logo file may be introduced for them, and none was: `src/workspace-view.ts`, `src/ai-action-panel.ts`, `src/ai-assistant-chat.ts` and `src/global-assistant-launcher.ts` still import only `cubiPlatformLogoUrl` / `cubiAssistantAvatarUrl`.
- The Web public marketing layer is the one range where the owner approved (placement plan of 2026-12-25) showing the **two official outputs of the same brand sheet** through one shared component: the light full lockup and the dark pictorial mark. Neither is redrawn, recoloured nor cropped, and which one paints is resolved by surface first and theme second — never by the reader's operating-system theme alone. That is one identity with two approved outputs, not a second mark.
- All contexts other than the Web public marketing layer above continue to resolve to the canonical SVG for the mark, the favicon and the app icon.

## Forbidden drift

The following restrictions apply only to brand identity assets and must not be used to block workspace customization:
- do not recolor or redraw the approved logo;
- do not present workspace theme colors as a replacement for the registered CUBI brand identity;
- do not use decorative imagery as a substitute for product identity.

Workspace color restrictions that previously prohibited per-screen/window color treatments, a second workspace theme palette, broader background choices or custom user palettes are withdrawn. New workspace colors may be selected for usability, accessibility, semantic meaning or user preference. Dense data views must remain legible, but they are not required to use only neutral/brand-tinted backgrounds.

## Implementation anchors

Web source of truth:
- apps/web/styles.css
- apps/web/public/cubi-platform-logo-primary.svg (the sole canonical logo asset)

The CSS variables beginning with --cubi- are the canonical palette and neutral tokens. Client applications should consume equivalent semantic tokens rather than inventing client-local brand colors.

## Audit result — 2026-10-05

The repository already had the correct broad direction (Deep Navy, Engineering Blue, Copper, calm neutral workspace), but the audit found three sources of visual drift:
1. Homepage hero and CTA did not match the registered dark-hero / copper-CTA direction.
2. Logo assets contained independent cyan/teal colors outside the registered palette.
3. Brushed Titanium and the brushed-metal treatment were not explicitly registered as reusable design tokens.

The current audit branch corrects these three points without changing Shared Core, scheduling, P6 or calculation behavior.

## Identity layer installation — 2026-12-26 (measured on the served preview)

Recorded so the placement and its numbers live with the design system instead of only in a pull
request. Everything below was read from a real Chromium driving this tree's own `apps/web/preview-server.mjs`;
nothing here is estimated.

### The installed files, as the server answers them

| File | Served bytes | Content type | Chromium decode frame | Placement |
| --- | --- | --- | --- | --- |
| `cubi-logo-lockup-light.png` | 51,620 | `image/png` | 486×210 | brand on light surfaces |
| `cubi-logo-mark-dark.png` | 43,944 | `image/png` | 192×192 | brand on dark surfaces, plus live "CUBI Platform" text |
| `cubi-banner-hero.webp` | 114,218 | `image/webp` | 1400×800 | behind the landing hero only, under a scrim |
| `cubi-banner-ai-tech.webp` | 75,372 | `image/webp` | 960×768 | technology band figure |
| `cubi-banner-enterprise.webp` | 97,872 | `image/webp` | 960×768 | environment chooser, Enterprise block |
| `cubi-texture-marble.webp` | 65,656 | `image/webp` | 896×512 | one source for both texture configurations |
| `cubi-identity-visual.css` | 9,077 | `text/css` | — | the only added stylesheet, linked by 250/250 public pages |

### Resolution order (surface → site theme → opt-in system theme → light default)

- 0 served documents declare `data-theme` today, so `prefers-color-scheme` alone changes nothing:
  the measured dark-OS pass still paints the light lockup and the light texture configuration.
  The mismatch the first pass risked (a dark mark on a light header) cannot occur.
- `data-theme="light"` under an emulated dark OS keeps the lockup — the site's own choice outranks the reader's system.
- `data-theme="dark"` switches the header to mark + live word and raises the technology band's texture from `0.05` to `0.12`.
- `data-theme="auto"` follows the system in both directions (mark under dark, lockup under light).
- `.is-on-dark` hosts — the landing call-to-action band, every generated `cubi-public-hero`, the environment chooser —
  keep `0.18` under every theme, because those surfaces are navy by construction.
- The environment chooser shows the mark with no duplicate wordmark: its brand name is already live text beside it.

### Placement and legibility bounds

- `0.05` is the value the opacity sweep left for the technology band: every higher value cost its
  12px caption more contrast than the identity is worth. `0.18` is the highest value that still clears the measured
  thresholds on the navy bands (worst text over it: 13px amber eyebrow at 5.95:1, white heading at 9.77:1).
- Banner figures are painted from their own intrinsic ratio, capped by their column: 340×272 in the technology band,
  268×215 in the environment card. Nothing is cropped or stretched.
- The hand-written long-form pages keep their own heroes; no texture host or banner was claimed where none is installed.

### Boundaries held

`apps/web/app.html`, `apps/web/styles.css`, `apps/web/public/styles.css` and `apps/web/src/main.ts` are
blob-identical to `main` (`50c59fa8bc…`, `958428ec16…`, `958428ec16…`, `bf946be59b…`). No platform theme token,
no new font and no route, service or storage was added; `--cubi-brand-h`, `--cubi-texture-opacity` and
`--cubi-texture-filter` are private to the identity component and declared on its own hosts.

### Pages artifact shape

The identity stylesheet is linked statically by the landing document, and the Pages assembler copies
that document one level deeper as `app/index.html`. An unrewritten relative link there points at
`app/cubi-identity-visual.css`, which is not a shipped file, so the artifact fails its own validator:

```
PAGES_ARTIFACT_VALIDATION_FAILED: broken link in app/index.html:
./cubi-identity-visual.css does not resolve to a shipped file
```

The CI leg does not see it because `CUBI_WORKSPACE_URL` replaces `app/index.html` with a redirect
stub, while the shape GitHub Pages serves when that variable is unset is the real copy. The assembler
now rewrites both sheets on the same path it already rewrote `./styles.css`, and
`tests/test_workspace_shell_routing.py` pins the chain plus the static link it depends on. Measured in
the stub-free output: `app/index.html` links `../styles.css` and `../cubi-identity-visual.css`, and
both exist at the artifact root at 588,861 B and 9,077 B.

### Gates on head `b3f8ef076`

Recorded again after the Pages-assembly fix below; that commit adds one rewrite to the assembler and
one test, and the restamp commit that carries this document changes no code.

- `apps/web` `npm test`: exit 0 — 10 suite blocks, 3423 pass / 0 fail, and the chain's leading
  `tsc -p tsconfig.test.json` is clean because the script exits 0.
- Served identity witness: 61/61 checks — 223 requests of which 93 carry identity artwork or the
  identity stylesheet, every identity request a same-origin `Image`/`Stylesheet` GET, the only
  cross-origin traffic the pre-existing Vazirmatn loader, the only platform read the chooser's own
  `GET /api/session`, zero non-GET requests, zero exceptions, zero console errors.
- `npm run audit:responsive`: 84/84 (28 pages × 390/768/1440), served from the stub-free artifact.
- `py -3 -m pytest tests/test_comparisons_production_composition.py tests/test_identity_environment_routing.py tests/test_preview_runtime.py tests/test_workspace_shell_routing.py`: 95 passed in 667.57 s.
- Pages artifact: `node scripts/assemble-pages-site.mjs` exits 0 in both shapes (254 HTML files), with
  and without `CUBI_WORKSPACE_URL`.
