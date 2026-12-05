# 01 — Brand, principles, personality and voice

**Status:** Proposal built on approved brand decisions  
**Sources:** `docs/branding/CUBI_BRAND.md`, `docs/branding/CUBI_GLOBAL_DESIGN_IDENTITY_EXPERIENCE_SYSTEM.md`

## 1. What is fixed and must not change

| Item | Authority | Rule |
|---|---|---|
| Canonical logo | `apps/web/public/cubi-platform-logo-primary.svg` | Preserved byte-for-byte in the prototype as an asset copy. No redraw, recolour or alternate lockup. |
| Brand philosophy | “Beyond Borders. Built on Talent.” / «فراتر از مرزها؛ بر پایه استعداد.» | Official, understated. Used once in the Workbench brand line; not repeated in operational dialogs. |
| Product promise | “PLAN. CONTROL. BUILD SMARTER.” | Remains the product tagline. Never merged with the philosophy line. |
| Brand colours | Deep Navy `#0F2747`, Engineering Blue `#1976D2`, Copper Orange `#F28C28`, Brushed Titanium `#B8BDC5` | Registered anchors already present in `apps/web/styles.css`. |
| Logo cyan | `#00BFEA` | Logo only. It is deliberately **not** exposed as a UI token. |
| Product semantics | Existing Engineering / Enterprise separation, permissions, scheduling | Represented, never redefined. |

The existing assistant artwork (`apps/web/public/cubi-assistant-avatar.svg`) is a cartoon
mascot with a hard hat. The mission explicitly prohibits mascots for CUBI AI, so the
prototype does not use it. Its future is an open brand decision (D-02).

## 2. Design principles

1. **Evidence before decoration.** Every visual emphasis should point to a fact, a risk,
   a decision or an action. Chart labels, units and data date are not optional.
2. **Calm density.** Professional information is organised, not hidden. Density changes
   spacing, not legibility; the floor is 12.5px for data.
3. **One system, distinct environments.** Engineering is precise and blue; Enterprise is
   composed and copper; Scenario is analytical and violet; AI is clinical and teal.
   Components, spacing, type and interaction remain shared.
4. **Direction is a first-class layout.** RTL is designed, not mirrored from a screenshot.
   Charts and timelines keep chronological LTR; tables, navigation and icons mirror.
5. **Uncertainty is visible.** Forecasts, assumptions and AI inference are labelled.
6. **No false state.** The UI never claims a write, a save or a schedule change that the
   system has not confirmed. The prototype says “simulation only” explicitly.
7. **Quiet brand.** The logo, navy structure and one philosophy line carry the brand.
   Operational screens do not repeat slogans.
8. **Accessible by construction.** Contrast, focus, keyboard order and non-colour status
   are token decisions, not a late audit.

## 3. Personality balance

| We are | We are not |
|---|---|
| Confident | Arrogant |
| Intelligent and explicit | Cryptic or omniscient |
| Premium and restrained | Ostentatious |
| Technical and precise | Cold or inaccessible |
| Friendly and respectful | Childish or over-familiar |
| Minimal but informative | Empty or under-specified |
| Powerful and calm | Visually noisy |

No mascots, cartoon characters, glassmorphism, decorative gradients behind data, gamified
controls or generic “AI magic” sparkle clusters. The assistant identity is a geometric
C mark with a copper signal dot; its authority comes from citations, not personality.

## 4. Voice

Qualities: clear, concise, calm, competent, respectful. Prefer concrete verbs and explain
consequences. Distinguish fact, estimate, assumption and recommendation. Never blame the
user. Never claim success without confirmation.

### 4.1 Before / after

| Situation | Weak | CUBI voice |
|---|---|---|
| Empty filter result | “No data.” | “No activities match this filter. Adjust the search or clear the status filter to see the schedule again.” |
| Destructive action | “Are you sure?” | “Apply this scenario? The active baseline would be replaced after review. Requires Planner permission.” |
| Save in a demo | “Saved!” | “Read-only prototype — editing is not connected to any system.” |
| AI uncertainty | “The project will finish late.” | “Estimate — if piling finishes five working days late, A240 moves by the same amount unless float is recovered elsewhere.” |
| Permission denial | “You can’t do that.” | “Schedule lock — your role can view this activity but not change its baseline.” |
| Error | “Invalid input.” | “Finish date 30 Feb 2027 is not a working day in the project calendar. Choose a valid date.” |

Persian examples follow the same structure and are implemented in the prototype
(`assets/js/i18n.js`), e.g. «برآورد — ارقام سناریو تا بازبینی زمان‌بندی، نمایشی هستند.»

### 4.2 Terminology rules

- **Baseline** (مبنا), **data date** (تاریخ داده), **total float** (شناوری کل),
  **WBS**, **predecessor/successor** (پیش‌نیاز/پس‌نیاز), **critical path** (مسیر بحرانی).
- Activity IDs and system codes stay Latin in every language (`A220`, `PRJ-2401`).
- Units follow locale conventions; in Persian, durations use «روز» rather than “d”.
- “Forecast” is never presented as “actual”. “Scenario” is never presented as “applied”.
- Enterprise reports **summary**; Engineering owns **project detail**. Do not call the
  portfolio a project workspace.

### 4.3 Voice by message category

| Category | Rule | Example |
|---|---|---|
| Onboarding / Workbench | Welcome without marketing noise. | “Good morning, Sara. Continue where you left off.” |
| Empty state | Explain why and the next step. | “No activities match this filter…” |
| Warning | Name the object, the consequence and the owner. | “Piling production is forecast five working days beyond baseline.” |
| Confirmation | State what changes, what does not, and the permission. | Scenario dialog in the prototype. |
| Error | Identify the field, the rule and the recovery. | “Invalid date for the project calendar.” |
| Report | Formal, evidence-led, units and period explicit. | Report header and footnotes. |
| AI | Verified finding → evidence → inference → recommendation. | Assistant answer in `10-assistant-en-dark.png`. |

## 5. Environment identities

| Environment | Personality | Accent | Signature surfaces |
|---|---|---|---|
| Workbench | Personal, calm, efficient | Engineering blue | Navy hero, pinned projects, agenda, next actions |
| Engineering | Precise, technical, data-first | Engineering blue | Dense table, split Gantt, details drawer, inspectors |
| Enterprise | Organisational, composed, executive | Copper | Portfolio KPI strip, read-only summary, risk heatmap |
| Scenario | Analytical, comparative, reversible | Violet | Assumptions, baseline vs scenario, waterfall, confirmation |
| Reports | Formal, legible, presentation-ready | Navy + blue/copper rule | Paper layout, metadata, figures, footnotes, print |
| CUBI AI | Professional, evidence-led, permission-aware | Teal | Context chips, evidence table, uncertainty, proposal card |

## 6. Usage boundaries

- Copper is for Enterprise hierarchy and executive emphasis — not for general warnings or
  primary actions. Warning uses the warning token; primary actions use Engineering Blue.
- The logo sits on a white plate in both themes until an authorised transparent/on-dark
  variant exists (D-03). Do not recolour or redraw the mark.
- The philosophy line is allowed on Workbench, About/community material and selected brand
  moments. It must not enter dialogs, tables, reports or warnings.
- The prototype’s synthetic data is always labelled “Design prototype · synthetic demo
  data — not production” in the status bar and in evidence text.

## 7. Acceptance for this document

- [x] Approved philosophy, tagline and logo rules preserved.
- [x] Personality and voice explicit with before/after examples.
- [x] Six environments distinguishable within one system.
- [x] Voice implemented bilingually in the prototype strings.
- [ ] Brand-owner sign-off of derived tokens and context accents (open).
