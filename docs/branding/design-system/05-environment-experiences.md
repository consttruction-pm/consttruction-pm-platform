# 05 — Environment experience specifications

Six environments, one system. Each section states the personality, the layout contract,
the patterns demonstrated, the safety boundary and the evidence.

## 1. Personal Workbench

**Personality:** personal, focused, welcoming, efficient, calm.  
**Job:** resume work, choose environment/project, see what needs attention today.

**Layout**
- Full-width canvas with a navy hero (greeting, brand line, resume card) and a “Today”
  agenda rail.
- Three environment cards: Engineering, Enterprise, CUBI AI, with live counts.
- Six pinned project cards with health, percent, next milestone and budget.
- Next-actions list sorted by impact, then a compact portfolio pulse.

**Rules**
- No access-request friction is invented; the demo assumes the user is entitled.
- The philosophy line appears once, understated, at the bottom of the hero.
- Account and environment context are always visible in the top bar.
- Mobile stacks the columns, keeps the agenda, and turns navigation into a bottom bar.

**Not in scope:** authentication, access policy, real “recent” telemetry. The prototype
never sends credentials and has no login screen.

**Evidence:** `01-workbench-en-light.png`, `13-workbench-fa-dark.png`,
`14-mobile-workbench-en-light.png`.

## 2. Engineering

**Personality:** precise, technical, powerful, data-first, operationally dependable.  
**Job:** plan, inspect and control a project schedule without losing depth.

**Layout**
- Project header: breadcrumb, project name, status, contract, baseline, data date, currency,
  layout chip, share, Ask CUBI.
- Eight workspace tabs: WBS, Activities, Gantt, Resources, Costs, Progress, Calendars, Reports.
- Toolbar: search, status chips, critical, group by WBS, columns, density, add activity.
- Activities: split view (62% table / 38% Gantt) with a draggable resizer; Table and Gantt
  focus modes.
- Activity table: select, ID, name, WBS, duration, start, finish, %, total float, baseline,
  cost, status, row menu. Summary rows group the WBS.
- Gantt: month/week scale, summary bars, critical striped bars, baseline dashed bars,
  milestones, FS/SS links, today line, legend.
- Details drawer: General / Relationships / Resources / Costs; read-only footer.
- Context menu: open, add successor, assign resource, copy ID, set baseline, delete —
  disabled items explain the schedule lock.
- WBS table: full column set, group totals, cost and status.
- Resources: demand vs capacity curve and assignment table with over-allocation badges.
- Costs: BAC/EV/AC/EAC/VAC, CPI/SPI, WBS cost table.
- Progress: S-curve, milestones, critical activities.
- Calendars: month grid with data date, working calendars, exceptions, explicit note that
  calculations stay in the engine.
- Reports: entry point to the formal report.

**Density:** compact default, 29px rows, 12.5px data floor, sticky headers, 44px mobile cards.  
**Boundaries:** no scheduling calculation, drag-reschedule, persistence, permission change
or production data. Every write action is disabled or a labelled demo.

**Evidence:** `02`, `03`, `04`, `05`, `06`, `17`, `18`, `19`, `20`, `24` screenshots.

## 3. Enterprise

**Personality:** organisational, transparent, composed, executive, collaborative.  
**Job:** summarise portfolio health, surface decisions, and hand off to project detail.

**Layout**
- Copper context kicker and active navigation.
- Four KPI tiles: active projects, at risk, portfolio budget, forecast overrun, with
  sparklines.
- Portfolio table: code, project, region, health, %, SPI, CPI, finish variance, budget (€M).
  Rows are read-only summaries; Northwind opens Engineering, others explain that only the
  demo project has data.
- Portfolio S-curve with planned/actual/forecast legend.
- Risk and progress heatmap, top risks, attention-needed decisions.
- Explicit note: summary only, no changes to Engineering schedules, permissions or baselines.

**Rules**
- Enterprise never changes Engineering semantics, adds roles or invents an org hierarchy.
- Copper is used for hierarchy and executive emphasis, not for warnings or primary actions.
- “Read-only” is stated in the header and the footer note.

**Evidence:** `07-enterprise-en-light.png`, `16-tablet-enterprise-en-light.png`.

## 4. Scenario

**Personality:** analytical, exploratory, comparative, decision-supportive.  
**Job:** compare alternatives without touching approved data.

**Layout**
- Simulation banner (warning tone) stating this is illustrative arithmetic, not a
  scheduling engine.
- Assumption panel with four toggles; each shows its effect and cost.
- Baseline vs scenario metrics: finish, total cost, peak crew, critical activities, risk.
- Interactive recomputation (working-day arithmetic only) so toggles visibly change results.
- Cost waterfall with a zoomed axis so small deltas are readable.
- WBS impact table for the full SC-03 package.
- Apply opens a confirmation dialog: what would happen in the product, what does not happen
  here, permission line, and a final toast “Simulation only — no project data was changed.”

**Boundaries:** no live project mutation, no engine, no hidden calculation. The scenario is
clearly labelled as an estimate.

**Evidence:** `08-scenario-en-dark.png`, `21-scenario-fa-light.png`.

## 5. Reports

**Personality:** formal, evidence-led, legible, presentation-ready.  
**Job:** produce a reviewable monthly controls report and a print/export artifact.

**Layout**
- Report toolbar: period, template, export (demo), print.
- Paper: navy rule, blue/copper top accent, title, project, metadata grid (period, revision,
  data date, status, prepared by, approved by, baseline, currency).
- Executive summary (two paragraphs), KPI strip (EV, AC, CPI, SPI).
- Figure 1 S-curve with planned/actual/forecast legend; Figure 2 cost performance grouped bars.
- Table 1 WBS progress and cost with totals; Table 2 milestones with variance.
- Footnotes defining EV/AC/variance, forecast caveat and calculation authority.
- Sign-off line with generated time and revision.
- Print CSS removes chrome, sets A4 margins, avoids breaking tables/figures.

**Rules:** units and dates explicit; forecast distinguished from actual; no claim that the
report changed data. Export is disabled in the prototype and labelled.

**Evidence:** `09-reports-en-light.png`, `22-reports-fa-dark.png`,
`25-reports-print-preview-en.png`, `evidence/reports-monthly-nwx2-en.pdf`.

## 6. CUBI AI Assistant

**Personality:** intelligent, calm, professional, collaborative, trustworthy.  
**Job:** explain and propose within the current context, with evidence and permissions.

**Layout**
- Dedicated workspace (threads, conversation, sources/guardrails) and a docked drawer over
  Engineering for in-context work.
- Context chips: project, selected activity, data scope.
- Evidence-linked answer with verified finding, evidence table, inference, recommendation,
  uncertainty, tool trace and proposal.
- Composer with attach, disclaimer, send, quick prompts.
- Proposal opens a confirmation before any comparison or write; the prototype writes nothing.

**Boundaries:** no AI backend, no execution, no cross-project data. The assistant is a
professional analyst, not a mascot or a general chatbot.

**Evidence:** `10-assistant-en-dark.png`, `23-assistant-fa-light.png`,
`24-assistant-drawer-en-light.png`, `26-assistant-proposal-en-dark.png`,
`27-assistant-proposal-fa-light.png`. Full contract: [06](06-ai-assistant-specification.md).

## Environment comparison

| | Workbench | Engineering | Enterprise | Scenario | Reports | AI |
|---|---|---|---|---|---|---|
| Density | Comfortable | Compact | Standard | Standard | Comfortable | Comfortable |
| Accent | Blue | Blue | Copper | Violet | Navy + blue/copper | Teal |
| Primary object | Person | Project schedule | Portfolio | Alternative | Period report | Question/decision |
| Read/write | Read | Read (writes disabled) | Read-only | Simulate only | Read/export | Read/analyse/propose |
| Mobile posture | Full stack | Card list + scrollable Gantt | Summary cards | Comparison stack | Read-only paper | Full-screen thread |
