# CUBI Global Design Identity & Experience System — Delivery Package

**Status:** Design-system proposal and working demonstrator. Not merged, not deployed.
**Date:** 4 December 2026
**Branch:** `docs/cubi-global-design-identity-experience-system`
**Source of truth:** [CUBI_GLOBAL_DESIGN_IDENTITY_EXPERIENCE_SYSTEM.md](../CUBI_GLOBAL_DESIGN_IDENTITY_EXPERIENCE_SYSTEM.md) (PR #2254) and [CUBI_BRAND.md](../CUBI_BRAND.md)

This package turns the approved mission into a coherent, inspectable design language:
semantic tokens in two themes, typography and RTL rules, a component catalogue, six
environment specifications, an AI assistant contract, and a **clickable prototype built
from those tokens** with English LTR and Persian RTL, light and dark, desktop, tablet and
mobile.

## Start here

| # | Deliverable | File |
|---|---|---|
| 1 | Brand, principles, personality and voice | [01-brand-experience-principles.md](01-brand-experience-principles.md) |
| 2 | Design tokens (rationale, contrast, machine-readable file) | [02-design-tokens.md](02-design-tokens.md) |
| 3 | Typography, localization and RTL/LTR | [03-typography-localization.md](03-typography-localization.md) |
| 4 | Component catalogue | [04-component-catalogue.md](04-component-catalogue.md) |
| 5 | Environment experience specifications | [05-environment-experiences.md](05-environment-experiences.md) |
| 6 | CUBI AI Assistant specification | [06-ai-assistant-specification.md](06-ai-assistant-specification.md) |
| 7 | Accessibility and responsive system | [07-accessibility-responsive.md](07-accessibility-responsive.md) |
| 8 | Prototype guide: run, routes, interactions, validation | [08-prototype-guide.md](08-prototype-guide.md) |
| 9 | Visual reference board | [09-visual-reference-board.md](09-visual-reference-board.md) |
| 10 | Implementation handoff and staged adoption | [10-implementation-handoff.md](10-implementation-handoff.md) |
| 11 | Decision log and open questions | [11-decision-log.md](11-decision-log.md) |
| 12 | Review summary and official-preview comparison | [12-review-and-preview-comparison.md](12-review-and-preview-comparison.md) |
| 13 | v26 Help → Prototype parity matrix (909 Engineering topics) | [13-help-parity-matrix.md](13-help-parity-matrix.md) |
| 15 | Decision register for the 816 decision-bound Help rows | [15-decision-register.md](15-decision-register.md) |

## Prototype

```bash
cd design/cubi-prototype
node serve.mjs 4173
# open http://127.0.0.1:4173/
```

- Tokens: [`../../../design/cubi-prototype/assets/css/tokens.css`](../../../design/cubi-prototype/assets/css/tokens.css)
- Machine-readable tokens: [`../../../design/cubi-prototype/tokens/cubi.design-tokens.json`](../../../design/cubi-prototype/tokens/cubi.design-tokens.json)
- Full run and query-parameter guide: [08-prototype-guide.md](08-prototype-guide.md)

## Evidence

- 28 rendered screens: [`evidence/screens/`](evidence/screens/)
- Contrast measurements (light + dark, 17 pairs): [`evidence/contrast-results.json`](evidence/contrast-results.json)
- A4 print output: [`evidence/reports-monthly-nwx2-en.pdf`](evidence/reports-monthly-nwx2-en.pdf)
- Official preview reference (public login page, no authentication attempted): [`evidence/reference/official-preview-login-2026-12-04.png`](evidence/reference/official-preview-login-2026-12-04.png)
- Engineering acceptance run, 108 in-page functional checks with stable ids A01–A108 (110 recorded results including the two prep probes): [`evidence/engineering-acceptance-2026-12-04.json`](evidence/engineering-acceptance-2026-12-04.json)
- Engineering screens from that run (`eng-01`…`eng-13`): [`evidence/screens/`](evidence/screens/)
- Help → Prototype matrix, one row per Engineering Help topic: [`evidence/engineering-help-parity.tsv`](evidence/engineering-help-parity.tsv)

## What this package does not do

- It does not change production UI, styles, shared components or navigation.
- It does not touch the database, migrations, auth, permissions, roles, project data,
  scheduling logic, calendars, imports/exports or the Enterprise model.
- It does not alter the canonical logo, brand philosophy or product tagline.
- It does not publish a site, deploy, merge or claim production parity.
- It does not use real customer or private project data. Every project, person, cost and
  date in the demo is synthetic.

## Approval status

Registered brand anchors and wording are preserved and treated as approved. All derived
semantic values, the context accents, and the compact type floor are **proposals pending
brand-owner review**; they are labelled as such in the tokens and in decision log D-01–D-14.
