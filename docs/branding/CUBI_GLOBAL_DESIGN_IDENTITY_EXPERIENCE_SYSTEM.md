# CUBI Global Design Identity & Experience System
## Agent Build Specification and Single-Command Execution Brief

**Status:** Approved brief for design-system research, specification, and isolated prototype work  
**Repository:** `consttruction-pm/consttruction-pm-platform`  
**Canonical brand reference:** `docs/branding/CUBI_BRAND.md`  
**Canonical logo asset:** `apps/web/public/cubi-platform-logo-primary.svg`  
**Target outcome:** A complete, coherent, implementation-ready CUBI identity and experience system, with a documented design language and demonstrable cross-product prototype.

---

## 1. Mission

Create the **CUBI Global Design Identity & Experience System**: the authoritative design and behavior framework that defines how CUBI looks, feels, communicates, and behaves across its product environments and device classes.

This is not a logo redesign and not a cosmetic reskin. It is a product-wide design language that connects brand meaning, visual identity, interaction patterns, information architecture, accessibility, localization, and the personality of the CUBI AI Assistant.

The result must be specific enough that another engineering/design agent can implement it without guessing. Every major design decision must be explained, tokenized, demonstrated, and validated.

The design system must serve the real CUBI product: a serious professional platform for engineering, project controls, enterprise collaboration, and AI-assisted work. It must not turn CUBI into a generic SaaS dashboard, a playful consumer app, or a decorative marketing concept.

## 2. Source of truth and precedence

Read and reconcile the following before designing:

1. `docs/branding/CUBI_BRAND.md` — canonical approved brand philosophy, logo, product tagline, and logo restrictions.
2. `apps/web/public/cubi-platform-logo-primary.svg` — canonical runtime logo asset.
3. Existing repository design tokens, shared components, application shell, and current product screenshots/routes, where accessible.
4. Existing product requirements and established Engineering / Enterprise separation.

Precedence rules:

- Preserve all user-approved brand decisions in `CUBI_BRAND.md`.
- Do not invent a replacement logo, alternate canonical logo, or new brand slogan.
- The approved brand philosophy is **“Beyond Borders. Built on Talent.”** / **«فراتر از مرزها؛ بر پایه استعداد.»**
- The existing product promise remains **“PLAN. CONTROL. BUILD SMARTER.”** These two lines have different jobs; do not merge or replace one with the other.
- The canonical logo is `apps/web/public/cubi-platform-logo-primary.svg`. Do not revive legacy assets such as `logo.svg`, `logo-dark.svg`, or `cubi-platform-logo-primary-dark.svg`.
- The canonical logo's own colors are not permission to apply the same saturated colors indiscriminately throughout the product.
- Where the current product behavior or an existing approved requirement conflicts with a visual proposal, document the conflict; do not silently change product semantics.
- Do not invent unapproved role models, organization hierarchy, permissions, workflow rules, or Engineering scheduling behavior as part of a design exercise.

## 3. CUBI brand essence and personality

### 3.1 Core positioning

CUBI is a global, intelligent, human-centered professional platform for planning, controlling, engineering, and delivering complex work.

The brand should communicate:

- **Intelligence:** thoughtful, analytical, context-aware, and evidence-led.
- **Precision:** structured, consistent, accurate, and detail-conscious.
- **Trust:** dependable, transparent, secure-feeling, and honest about uncertainty.
- **Professional strength:** capable of handling serious projects and complex decisions without visual aggression.
- **Forward vision:** modern and technologically confident without chasing short-lived trends.
- **Human ambition:** respectful of people's skill, contribution, growth, and collaboration.
- **Clarity:** complexity is organized, not hidden; advanced capability remains discoverable.
- **International openness:** no nationality, geography, or language is treated as a measure of professional ability.

### 3.2 Personality balance

The desired personality is:

- Confident, never arrogant.
- Intelligent, never cryptic.
- Premium, never ostentatious.
- Technical, never cold or inaccessible.
- Friendly, never childish or overly familiar.
- Minimal, never empty or under-informative.
- Powerful, never visually noisy.
- Human, never sentimental or manipulative.

Avoid mascots, cartoon-like assistant characters, excessive gradients, gratuitous glassmorphism, oversized decorative illustrations, gamified enterprise controls, and generic AI visual clichés.

### 3.3 Brand voice

Define a practical voice and writing standard for product UI, onboarding, empty states, warnings, confirmations, errors, reports, AI responses, and public brand content.

Voice qualities:

- Clear, concise, calm, respectful, and competent.
- Use concrete verbs and explain consequences.
- Prefer useful guidance over marketing language.
- Do not blame users for errors.
- Distinguish facts, estimates, assumptions, and recommendations.
- Do not claim that an operation succeeded unless the system confirms it.
- Do not anthropomorphize the product excessively.
- Keep the brand philosophy understated in operational screens.

Provide before/after examples for each major message category and rules for terminology consistency.

## 4. Visual identity and theme architecture

Create a disciplined visual system around these approved color families:

- **Deep Navy** — primary structural depth, navigation, high-confidence surfaces, and selected dark contexts.
- **Titanium Light** — neutral, readable work surfaces and the principal light-theme foundation.
- **Engineering Blue** — functional emphasis, selected states, links, focus, and engineering-oriented interaction.
- **Copper Executive** — restrained executive/enterprise accent for hierarchy and emphasis, not a general-purpose warning or action color.

The existing canonical logo cyan (`#00BFEA`) must remain faithful within the logo. Define how it relates to, but does not overwhelm, the broader product palette.

Do not guess arbitrary final hex values and present them as already approved. Derive a coherent palette, document rationale, test contrast, and label proposed values as design-system proposals pending review.

### 4.1 Required semantic tokens

Define named tokens and usage guidance for:

- Brand and accent colors.
- Primary, secondary, tertiary, and inverse text.
- Canvas, surface, elevated surface, overlay, and borders.
- Success, warning, danger, info, disabled, and selected states.
- Focus ring, hover, pressed, active, selected, and drag states.
- Chart series and data visualization.
- Gantt bars, critical path, baseline, actual progress, float, constraints, and relationship lines.
- Light and dark themes.
- Density levels and spacing.
- Elevation, shadows, radii, strokes, and motion.

For every token provide: semantic name, proposed value, intended use, contrast result where applicable, and prohibited misuse.

### 4.2 Theme variants

Deliver at least:

1. **Titanium Light** — default professional light experience.
2. **Deep Navy Dark** — complete dark counterpart, not a simple color inversion.
3. **Engineering context** — precise, data-first functional emphasis using Engineering Blue.
4. **Executive / Enterprise context** — restrained Copper Executive emphasis without changing Enterprise product semantics.

All variants must share the same component logic, spacing, typography, interaction, and accessibility rules. Context themes must not fragment the product into unrelated visual systems.

## 5. Typography, language, and internationalization

Specify a typographic system using:

- **Inter** for Latin-script UI and data-heavy professional interfaces.
- **Vazirmatn** for Persian and appropriate Arabic-script contexts.

Define a complete type scale, weights, line heights, letter spacing, number styles, tabular-number usage, code/identifier styles, heading hierarchy, table typography, and dense-data typography.

Support the product's international language scope: Persian, English, German, Chinese, Arabic, French, Japanese, Korean, Russian, and Turkish.

Requirements:

- Correct RTL and LTR layout behavior, including mixed-direction content.
- Mirroring rules for directional icons and navigation; do not mirror non-directional symbols or charts blindly.
- Locale-aware dates, times, numbers, decimal/group separators, percentages, currencies, and units.
- Robust handling of long translations, truncation, wrapping, and variable text expansion.
- Consistent terminology and translation keys; no hardcoded UI strings in the prototype where avoidable.
- Persian/Arabic numerals must follow locale policy; do not force one numeral system globally.
- Tables, Gantt timelines, forms, menus, dialogs, tooltips, and charts must remain usable in RTL.
- Demonstrate at least English LTR and Persian RTL end-to-end, with representative examples for the remaining scripts.

## 6. Product experience architecture

Create one coherent design language, while giving each environment a distinct and appropriate character.

### 6.1 Personal Workbench

Personality: personal, focused, welcoming, efficient, and clear.

Design for:

- A calm landing and work-resumption experience.
- Clear project and environment selection.
- Recent work, pinned work, useful status, and next actions.
- Obvious account and environment context.
- No unnecessary access-request friction where the user is already entitled.
- Responsive behavior across desktop, tablet, and mobile.

Do not invent access policy or change authentication behavior; represent existing product rules faithfully.

### 6.2 Engineering

Personality: precise, technical, powerful, data-first, and operationally dependable.

The design must support a serious project-scheduling and project-controls workflow. It must make dense information manageable rather than hiding advanced controls.

Demonstrate design patterns for:

- Project navigation and project context.
- WBS and activity table.
- Gantt chart with readable bars, milestones, baselines, progress, critical path, and relationship lines.
- Split views and details panels.
- Configurable columns, filters, grouping, sorting, and saved layouts.
- Calendars and date-related controls.
- Resources, assignments, units, rates, and workload visualizations.
- Cost, progress, and performance indicators.
- Context menus, toolbars, dialogs, keyboard shortcuts, and selection states.
- Empty, loading, error, read-only, disabled, and permission-denied states.

Do not simplify Engineering into a generic task board. The visual system must accommodate professional scheduling depth, high information density, precision selection, and long working sessions. Do not alter scheduling calculations, data semantics, or project permissions.

### 6.3 Enterprise

Personality: organizational, transparent, composed, executive, and collaborative.

Design patterns for:

- Portfolio and project overview.
- Organization-level context where existing product rules support it.
- Team and collaboration surfaces.
- Status, risk, performance, and reporting.
- Management dashboards and drill-downs.
- Clear separation between summary information and operational project detail.

Enterprise is a separate product environment and must not distort or control the independent Engineering experience. Do not invent or implement a new organizational hierarchy or role/permission architecture. If existing rules are ambiguous, record the ambiguity and use neutral design placeholders.

### 6.4 Scenario

Personality: analytical, exploratory, comparative, and decision-supportive.

Design patterns for:

- Scenario setup and comparison.
- Assumption visibility.
- What-if changes.
- Before/after comparison.
- Clear distinction between source data, assumptions, and calculated outcomes.
- Reversible exploration and safe confirmation before applying changes.

Do not imply that a scenario has changed live project data unless the product confirms it.

### 6.5 Reports

Personality: formal, evidence-led, legible, and presentation-ready.

Design patterns for:

- Report headers and metadata.
- Tables, charts, footnotes, and legends.
- Filters and date ranges.
- Print/export layouts.
- Executive summaries and detailed technical reports.
- Consistent use of units, dates, and numerical precision.

### 6.6 CUBI AI Assistant

Personality: intelligent, calm, professional, collaborative, and trustworthy.

The assistant must feel like a capable professional partner—not a cartoon mascot, generic chatbot, or omniscient authority.

Define:

- Name/identity presentation consistent with CUBI.
- Avatar or non-human identity treatment, if used; avoid childish character design.
- Conversation layout, prompt entry, attachments, citations/source references, and action previews.
- Context awareness indicators: current environment, project, selected objects, and relevant data scope.
- Clear distinction between read, analyze, propose, and execute actions.
- Confirmation UI for consequential operations.
- Progress, tool activity, partial results, failures, and retry states.
- Evidence-linked answers and transparent uncertainty.
- Permission-aware behavior and clear explanations when an action is unavailable.
- Undo/reversal guidance where the underlying operation supports it.
- Compact and expanded assistant modes that do not obstruct professional work.

AI behavior principles:

1. Be useful before being impressive.
2. Never fabricate project data, completed actions, sources, or system state.
3. Separate verified facts from inference and recommendations.
4. Ask for confirmation before consequential writes or destructive actions.
5. Respect the current user's actual permissions.
6. Keep the user in control and make actions inspectable.
7. Do not leak data across projects, users, or environments.
8. Keep responses concise by default, with expandable detail for complex analysis.

The design brief defines the experience and interaction contract; it does not authorize implementation of AI backend capabilities or permission changes.

## 7. Shared component and interaction system

Produce a component inventory and design specification covering at minimum:

- Application shell, global navigation, side rails, top bar, breadcrumbs, workspace switcher.
- Buttons, icon buttons, links, segmented controls, tabs, menus, context menus.
- Text inputs, numeric/date inputs, search, selects, multiselects, autocomplete, toggles, checkboxes, radio controls.
- Tables, data grids, tree/WBS views, pagination, column controls, filters, grouping, sorting.
- Cards, panels, split panes, drawers, dialogs, popovers, tooltips.
- Badges, chips, status indicators, progress bars, skeletons, alerts, toasts.
- Charts, timelines, Gantt elements, legends, relationship connectors.
- File upload, attachment previews, import/export status.
- AI conversation elements and action confirmation surfaces.

For each component specify:

- Purpose and appropriate usage.
- Anatomy and layout.
- Variants and sizes.
- Interaction states.
- Keyboard behavior and focus order.
- Responsive behavior.
- RTL behavior.
- Accessibility requirements.
- Content and validation rules.
- Anti-patterns.

Define global interaction standards for hover, focus, active, pressed, selected, drag/drop, resize, disabled, loading, error, success, and destructive confirmation. Motion must be purposeful, brief, and respect reduced-motion preferences.

## 8. Information density and professional usability

CUBI must support both overview and intensive daily work.

Define at least three intentional density modes where appropriate:

- Comfortable — onboarding and less dense surfaces.
- Standard — normal professional use.
- Compact — high-volume tables and engineering workflows.

Do not use compact density as an excuse for tiny text, inaccessible targets, or hidden functionality. Specify minimum target sizes, row heights, readable font sizes, resizing behavior, sticky regions, overflow behavior, and responsive fallbacks.

Advanced functionality should remain discoverable. Disabled controls must communicate why they are unavailable; do not make important functions disappear merely because a state is unavailable.

## 9. Accessibility and quality

Target WCAG 2.2 AA as the baseline.

Cover:

- Text and non-text contrast.
- Keyboard-only operation.
- Visible focus.
- Screen-reader labels and semantic structure.
- Non-color-only status communication.
- Accessible tables, dialogs, menus, charts, and data visualizations.
- Zoom/reflow and responsive layouts.
- Reduced motion.
- RTL and multilingual accessibility.
- Error identification and recovery.

Include an accessibility checklist and evidence for the prototype's critical flows.

## 10. Device and responsive system

The system must work across:

- Web desktop — primary professional work surface.
- Tablet — adapted professional workflows.
- Mobile — focused access, review, navigation, and appropriate operational tasks.

Define breakpoints based on content behavior, not arbitrary device labels. Specify navigation transformation, table/Gantt adaptation, touch targets, dialog/drawer behavior, overflow, and which complex operations should remain desktop-first rather than becoming unusable on a small screen.

Do not claim full mobile parity for workflows that have not been implemented or demonstrated.

## 11. Required deliverables

Create a complete, reviewable package in the repository. At minimum:

1. **Brand and experience guideline** — principles, personality, voice, visual identity, product environment identities, and usage rules.
2. **Design token specification** — machine-readable tokens plus human-readable rationale and mapping.
3. **Typography and localization guide** — including RTL/LTR examples.
4. **Component catalogue** — variants, states, behavior, accessibility, and responsive rules.
5. **Environment experience specifications** — Workbench, Engineering, Enterprise, Scenario, Reports, and AI Assistant.
6. **AI Assistant personality and interaction specification** — including trust, confirmation, context, and action states.
7. **Responsive and accessibility specification**.
8. **Isolated clickable prototype or equivalent demonstrator** — representative screens and critical interaction states, not just static mood boards.
9. **Visual reference board** — coherent examples for light/dark and product environments.
10. **Implementation handoff** — component mapping, token naming, acceptance checklist, known gaps, and staged adoption plan.
11. **Decision log** — each proposed design decision, rationale, evidence, and approval status.
12. **Review summary** — what was created, what was tested, what remains unverified, and how to inspect the result.

Prefer a clear structure under `docs/branding/` and an isolated design/prototype area that does not alter production behavior. Link all deliverables from this master specification.

## 12. Prototype requirements

The prototype must demonstrate coherent end-to-end visual and interaction behavior, not merely a landing page.

Include representative screens for:

- Workbench home and environment/project selection.
- Engineering activity table + WBS + Gantt split view.
- Engineering details panel and context menu.
- Enterprise portfolio overview.
- Scenario comparison.
- Reports view.
- AI Assistant embedded in a real work context.
- At least one representative form/dialog and confirmation flow.
- Light and dark themes.
- English LTR and Persian RTL.

Use realistic but clearly labeled demo content. Do not use actual customer/private project data. Do not connect prototype controls to production APIs or perform writes to live data.

## 13. Explicit boundaries and safety rails

This mission is a **design-system and prototype deliverable**, not authorization to modify production product functionality.

Unless a separate, explicit implementation approval is provided:

- Do not change production application pages, runtime UI, navigation, styles, or shared components.
- Do not modify database schemas, migrations, seeds, or production data.
- Do not change authentication, authorization, roles, project ownership, or organization hierarchy.
- Do not change Engineering scheduling logic, calculations, calendars, imports/exports, or project data.
- Do not alter the canonical logo or replace approved brand wording.
- Do not delete existing assets or perform broad cleanup.
- Do not merge the design proposal into the live application.
- Do not claim that a prototype is production-ready or that visual parity is achieved without evidence.

You may inspect existing implementation and reuse non-production assets in an isolated prototype. If a design decision requires a product behavior decision, document it as an open question rather than inventing the answer.

## 14. Execution method: one mission, one coherent result

Treat this as one integrated mission with coordinated workstreams, not disconnected agent tasks. Research, brand strategy, tokens, component rules, environment design, AI interaction, prototype, accessibility, and handoff must share one design language and one decision log.

Recommended sequence:

1. Inspect repository and current product surfaces.
2. Read canonical brand rules and inventory existing tokens/components.
3. Produce a concise evidence-based audit and identify conflicts.
4. Establish brand personality, design principles, and experience architecture.
5. Define proposed palette, semantic tokens, typography, density, and themes.
6. Define shared components and interaction/accessibility rules.
7. Define distinct environment identities and AI Assistant experience.
8. Build the isolated demonstrator using the defined tokens/components.
9. Validate responsive behavior, light/dark, RTL/LTR, contrast, keyboard use, and critical flows.
10. Produce implementation handoff, decision log, and review summary.
11. Request review; do not silently promote the proposal to production.

If multiple agents are used, they must work from this same specification and shared decision log. One coordinating agent owns consistency, resolves overlaps, and integrates outputs. No parallel agent may independently redefine brand principles, token names, or component behavior.

## 15. Acceptance criteria

The mission is complete only when all of the following are true:

- The approved brand philosophy, product tagline, and canonical logo rules are preserved.
- Brand personality and voice are explicit, consistent, and illustrated with examples.
- All six product environments have defined and distinguishable experience personalities within one shared system.
- Light and dark themes are complete and semantically consistent.
- Token definitions are documented and used by the demonstrator; unexplained hardcoded styling is not accepted.
- Typography supports Inter, Vazirmatn, and the required writing directions.
- English LTR and Persian RTL are demonstrated in representative complex screens, including tables and Gantt.
- Component catalogue includes variants, states, behavior, keyboard, accessibility, and responsive rules.
- Engineering prototype reflects professional scheduling information density and recognizable WBS/activity/Gantt patterns.
- AI Assistant design communicates context, evidence, uncertainty, permissions, and confirmation before consequential actions.
- Enterprise styling does not imply or impose unapproved authority over Engineering.
- Accessibility and contrast checks are recorded, not merely claimed.
- Prototype is isolated and does not change live product behavior or data.
- All required deliverables are linked from this master document.
- A reviewer can run or inspect the prototype using documented steps.
- Open questions, limitations, and unverified claims are clearly listed.
- The final report identifies exact files, validation commands/results, and any remaining gaps.

A visually attractive set of screens alone is not acceptance. The system must be coherent, reusable, accessible, internationalized, and implementable.

---

# Single-command instruction for the CUBI build agent

Copy the complete instruction below into the active CUBI repository agent as one mission:

> **Execute the CUBI Global Design Identity & Experience System mission defined in `docs/branding/CUBI_GLOBAL_DESIGN_IDENTITY_EXPERIENCE_SYSTEM.md`. First read this entire specification and `docs/branding/CUBI_BRAND.md`, inspect the canonical logo and existing repository design system, then carry the mission through to a complete, integrated, reviewable result. Produce every deliverable in Section 11, including the detailed design guidelines, semantic design tokens, typography/localization and RTL/LTR rules, shared component catalogue, six environment experience specifications, CUBI AI Assistant personality and interaction specification, accessibility/responsive rules, isolated clickable demonstrator, implementation handoff, decision log, and validation report. Work as one coordinated mission with one source of truth; do not split ownership into disconnected outputs. Preserve all approved brand decisions and the canonical logo. Treat proposed token values as proposals until reviewed. Do not modify production UI, runtime components, backend, database, migrations, live data, authentication, permissions, role/organization models, or Engineering scheduling behavior. Do not merge or deploy the prototype into production. Use realistic synthetic demo data only. Validate light/dark, English LTR, Persian RTL, desktop/tablet/mobile behavior, keyboard access, contrast, and critical interactions; record actual evidence and distinguish completed checks from unverified items. Commit the complete work on a dedicated branch and open a reviewable pull request against `main`, with a clear summary, exact file list, inspection/run instructions, test evidence, screenshots or preview evidence where available, open questions, and limitations. Do not claim completion until every acceptance criterion in Section 15 is evidenced. If a requirement is ambiguous or conflicts with an approved product rule, document the conflict and request a decision rather than inventing product behavior.**

## 16. Final agent report format

The coordinating agent must finish with:

- Mission status: complete / partially complete / blocked.
- Pull request number and branch.
- Deliverables created, each with repository path.
- Prototype inspection/run instructions and preview reference.
- Validation matrix: check, method, result, evidence.
- Accessibility and localization findings.
- Decisions made and rationale.
- Open questions requiring owner approval.
- Explicit statement of any production files or systems changed (expected: none).
- Remaining work, with blockers separated from optional improvements.

**End of specification.**

---

## Delivery package — 2026-12-04

The design-system deliverables for this specification are in
[`docs/branding/design-system/`](design-system/README.md), with the runnable prototype in
[`design/cubi-prototype/`](../../design/cubi-prototype/README.md).

| Deliverable | Link |
|---|---|
| Package index | [design-system/README.md](design-system/README.md) |
| Brand, principles, voice | [01-brand-experience-principles.md](design-system/01-brand-experience-principles.md) |
| Design tokens + JSON + contrast | [02-design-tokens.md](design-system/02-design-tokens.md) |
| Typography, localization, RTL/LTR | [03-typography-localization.md](design-system/03-typography-localization.md) |
| Component catalogue | [04-component-catalogue.md](design-system/04-component-catalogue.md) |
| Environment specifications | [05-environment-experiences.md](design-system/05-environment-experiences.md) |
| CUBI AI Assistant specification | [06-ai-assistant-specification.md](design-system/06-ai-assistant-specification.md) |
| Accessibility and responsive | [07-accessibility-responsive.md](design-system/07-accessibility-responsive.md) |
| Prototype guide and routes | [08-prototype-guide.md](design-system/08-prototype-guide.md) |
| Visual reference board | [09-visual-reference-board.md](design-system/09-visual-reference-board.md) |
| Implementation handoff | [10-implementation-handoff.md](design-system/10-implementation-handoff.md) |
| Decision log and open questions | [11-decision-log.md](design-system/11-decision-log.md) |
| Review and preview comparison | [12-review-and-preview-comparison.md](design-system/12-review-and-preview-comparison.md) |

All derived token values remain proposals pending brand-owner review. Production code,
data, permissions and scheduling behaviour are unchanged; the prototype is synthetic,
isolated, and not merged or deployed.

