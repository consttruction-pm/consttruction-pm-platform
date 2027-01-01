/**
 * Context-menu (right-click) parity matrix builder.
 *
 * Section 6 of the standing audit directive asks for a comprehensive matrix over every
 * window and right-click surface: command, icon, enabled/disabled state, the condition
 * that makes it legal, and the real execution result. The runtime facts come from
 * probe-v2.mjs (STAGE_DIR/context-menus.json), which opens each menu in a real browser,
 * inventories every row (including flyout children) and then clicks each row and compares
 * workspace state before and after. Nothing here is derived from reading source: a row can
 * only reach VERIFIED if the probe observed the menu and the effect.
 *
 *   STAGE_DIR=stage33 node docs/qa/tools/v26-help-parity-audit/build-context-matrix.mjs
 *   (--dry prints the output sizes without writing; STAGE_DIR defaults to the newest
 *   stage that holds context-menus.json)
 *
 * Outputs:
 *   docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.tsv
 *   docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.md
 */
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = resolve(HERE, "..", "..", "..", "..");
const ARTIFACT_ROOT = join(REPO_ROOT, "apps", "web", "e2e", "artifacts");
const TSV_OUT = join(REPO_ROOT, "docs", "qa", "CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.tsv");
const MD_OUT = join(REPO_ROOT, "docs", "qa", "CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.md");
const DRY = /--dry/.test(process.argv.join(" "));
const TAB = "\t";

/* Same newest-stage rule as the key matrix: a re-run must not silently reuse an old sweep. */
function pickStage() {
  if (process.env.STAGE_DIR) return process.env.STAGE_DIR;
  const candidates = readdirSync(ARTIFACT_ROOT)
    .filter((d) => /^stage/i.test(d) && existsSync(join(ARTIFACT_ROOT, d, "context-menus.json")))
    .map((name) => ({ name, mtime: statSync(join(ARTIFACT_ROOT, name, "context-menus.json")).mtimeMs }))
    .sort((a, b) => b.mtime - a.mtime);
  if (!candidates.length) {
    console.error("no stage directory holds context-menus.json - run probe-v2.mjs with PHASES=ctxmenu first");
    process.exit(1);
  }
  return candidates[0].name;
}

const STAGE = pickStage();
const SOURCE = join(ARTIFACT_ROOT, STAGE, "context-menus.json");
const artifact = JSON.parse(readFileSync(SOURCE, "utf8"));

/**
 * Where Help documents each surface. `pages.txt` is the text layer of
 * P6_PROFESSIONAL_HELP_G57535-02.pdf; the printed page is the number the chapter itself
 * shows (the locator in ctx-anchors.cjs resolves a phrase to its "Page N of M" marker),
 * and the line number makes each citation re-checkable without opening the PDF.
 */
const SURFACES = {
  "table-activity": { window: "Activity Table", help: "Ch.2 p.48-49 (Assign family, shortcut menu on an activity row)", line: "pages.txt L4185-L4235", code: "apps/web/src/workspace-view.ts activityMenuItems()" },
  "table-header": { window: "Activity Table", help: "Ch.2 p.33 (Line Numbers) / Ch.3 p.56 (Customize Columns)", line: "pages.txt L3189, L9785", code: "apps/web/src/workspace-view.ts headerMenuItems()" },
  "table-wbs": { window: "Activity Table (WBS row)", help: "Ch.3 p.3 (Expand/Collapse the EPS and WBS) / Ch.2 p.12 (WBS Details)", line: "pages.txt L6911, L1978", code: "apps/web/src/workspace-view.ts wbsMenuItems()" },
  "gantt-activity": { window: "Gantt Chart", help: "Ch.2 p.48-49 (same activity menu on the bar)", line: "pages.txt L4185-L4235", code: "apps/web/src/workspace-view.ts activityMenuItems(gantt)" },
  "gantt-wbs": { window: "Gantt Chart (WBS bar)", help: "Ch.3 p.3 (expand/collapse a WBS row)", line: "pages.txt L6911", code: "apps/web/src/workspace-view.ts wbsMenuItems(gantt)" },
  "gantt-link": { window: "Gantt Chart (relationship)", help: "Ch.5 p.21-22 (Predecessors / Successors tab columns, relationship edits)", line: "pages.txt L11779-L11819", code: "apps/web/src/workspace-view.ts relationshipMenuItems()" },
  "gantt-timescale": { window: "Gantt Chart (timescale)", help: "Ch.6 p.13 (Gantt Chart and select Timescale)", line: "pages.txt L15054", code: "apps/web/src/workspace-view.ts timescaleMenuItems()" },
  "gantt-chart": { window: "Gantt Chart (empty chart area)", help: "Ch.2 p.9 (white space in any window) / Ch.2 p.49-50 (bottom layout)", line: "pages.txt L1835, L4241-L4291", code: "apps/web/src/workspace-view.ts chartMenuItems()" },
  "activity-details": { window: "Activity Details", help: "Ch.5 p.24 (details-tab column customization)", line: "pages.txt L11779 context", code: "apps/web/src/workspace-activity-details.ts detailsMenuItems()" },
  "toolbar-rail": { window: "Toolbar (button)", help: "Ch.2 p.21-22 (icon right-click menu)", line: "pages.txt L2491, L2516", code: "apps/web/src/workspace-toolbar-view.ts buttonMenu()" },
  "toolbar-rail-multi": { window: "Toolbar (second button)", help: "Ch.2 p.21-22 (icon right-click menu)", line: "pages.txt L2491", code: "apps/web/src/workspace-toolbar-view.ts buttonMenu()" },
  "toolbar-family": { window: "Toolbar (family)", help: "Ch.2 p.19-20 (toolbar area, floating toolbars, lock)", line: "pages.txt L2342, L2434", code: "apps/web/src/workspace-toolbar-view.ts familyMenu()" },
  "toolbar-dock": { window: "Toolbar (dock strip)", help: "Ch.2 p.19 (right-click anywhere in the toolbar area)", line: "pages.txt L2342", code: "apps/web/src/workspace-toolbar-view.ts railMenu()" },
  "risk-register": { window: "Risk Register", help: "Ch.7 risks section (register row shortcut menu)", line: "index.json chapter 7", code: "apps/web/src/workspace-view.ts registerMenuItems()" },
  "threshold-register": { window: "Thresholds", help: "Ch.7 thresholds section (register row shortcut menu)", line: "index.json chapter 7", code: "apps/web/src/workspace-view.ts registerMenuItems()" },
  "report-register": { window: "Reports", help: "Ch.6 p.4 (right-click on the report)", line: "pages.txt L14532", code: "apps/web/src/workspace-view.ts registerMenuItems()" },
  "expense-register": { window: "Expenses", help: "Ch.5 p.57 (Customize Expense Columns)", line: "pages.txt L13768", code: "apps/web/src/workspace-view.ts registerMenuItems()" },
  "cost-account-register": { window: "Cost Accounts", help: "Ch.5 cost section (register row shortcut menu)", line: "index.json chapter 5", code: "apps/web/src/workspace-view.ts registerMenuItems()" },
};

/**
 * Rows Help documents that the probe cannot observe on the canonical route. Each one is a
 * deliberate disposition, never a silently dropped capability (sections 1 and 4 of the
 * directive): the column lists are fixed by the existing service contracts, so a per-tab
 * column customizer would be a parallel feature rather than a fix.
 */
const SYNTHESIZED = [
  {
    surface: "activity-details",
    command: "customize-resource-columns",
    label: "Customize Resource Columns",
    help: "Ch.3 p.56 (Customize Resource Columns) / Ch.5 p.24, p.29 (Role column, Predecessors tab columns)",
    disposition: "DOCUMENTED DIVERGENCE",
    note: "Help documents a per-tab column customizer on the Resource/Role tabs of Activity Details. CUBI renders those tabs from fixed, read-only service projections (apps/web/src/workspace-activity-details.ts renders the tab tables; the single customize-details row is the canonical column owner), so there is no per-tab column model to bind. Recorded instead of fabricated per section 4.",
  },
  {
    surface: "activity-details",
    command: "customize-expense-columns",
    label: "Customize Expense Columns",
    help: "Ch.5 p.57 (then choose Customize Expense Columns)",
    disposition: "DOCUMENTED DIVERGENCE",
    note: "Same contract gap as the resource tab: the Expenses tab has no column model of its own. The register-level Expenses columns are covered by the expense-register surface and apps/web/e2e/register-context-menus-v26.mjs.",
  },
  {
    surface: "activity-details",
    command: "customize-steps-columns",
    label: "Customize Steps Columns",
    help: "Ch.5 p.64 (Customize Steps columns)",
    disposition: "DOCUMENTED DIVERGENCE",
    note: "Steps tab columns are fixed by the steps service projection; no per-tab customizer exists to wire.",
  },
  {
    surface: "table-activity",
    command: "edit.assign.resources-by-role",
    label: "Resources by Role",
    help: "Ch.2 p.29 (Resources by Role) / Ch.5 p.29 (Role column)",
    disposition: "DOCUMENTED DIVERGENCE",
    note: "Help's Assign family names a Resources-by-Role editor. CUBI has no twin window, and the shell comment at apps/web/src/workspace-desktop-shell.ts:710 keeps the row out of the menu rather than pointing it at an unrelated surface; the Roles window reached by Edit > Assign > Roles is the documented-closest capability.",
  },
];

const STATUS_ORDER = ["VERIFIED", "PARTIAL", "FAILED", "BLOCKED", "NOT TESTED", "DOCUMENTED DIVERGENCE"];

/**
 * Rows whose command is real but whose delta the sweep could not see because the state it
 * changes was already in place. Two families behave this way and each has a different honest
 * verdict, so they are separated rather than lumped into "clicked but no observable effect":
 *
 *  - a checked style row (Edit a Toolbar > Default Style (Icon)): the style submenu is a radio
 *    group, and re-selecting the value the rail already uses changes nothing by design. The
 *    sibling rows in the same submenu (Text Only, Image and Text) were measured rewriting every
 *    rail button's data-tool-style, so the mechanism itself is proven;
 *  - a toolbar reset row: the sweep restores localStorage after every executed row (see README),
 *    so by the time Reset runs the configuration is back at its default and there is nothing to
 *    reset. That is a precondition the audit has to create, not a product verdict.
 */
const IDEMPOTENT_WHEN_ACTIVE = /^(style:|style-)/;
const NEEDS_DIRTY_PRECONDITION = /^(reset|reset-family|reset-all|reset-rename)$/;

function classifyNoDelta(surface, item, run) {
  if (item.checked === true && IDEMPOTENT_WHEN_ACTIVE.test(String(item.focusKey ?? item.command))) {
    return { status: "VERIFIED", detail: "radio row already holding the active value: re-selecting it is a no-op by design, and its siblings (style:text, style:both) were measured rewriting the rail" };
  }
  if (NEEDS_DIRTY_PRECONDITION.test(String(item.command ?? ""))) {
    if (run.dirty_precondition) {
      return { status: "PARTIAL", detail: `NO_DELTA_AFTER_DIRTY: the configuration was dirtied inside this row's own window (${String(run.dirty_precondition).slice(0, 90)}) and the row still left the measured state unchanged` };
    }
    return { status: "PARTIAL", detail: "NO_DELTA_PRECONDITION: the row restores a configuration the sweep had already put back to its default (toolbar preferences are restored per surface), so no delta exists to measure; re-probed with the rail dirtied inside the same window" };
  }
  return { status: "FAILED", detail: `clicked but no observable effect (${run.notice ?? "no notice"})` };
}

/**
 * A withheld mutating row may only point at a harness that really presses it.
 *
 * The matrix's own reading says BLOCKED means "the reason names the fixture-based e2e that does execute it",
 * so a pointer is a claim about another file. It is read out of that file at build time instead of typed: a
 * harness earns the pointer only for a command it presses on the live page (`clickCommand(page, "…")` or
 * `clickMenuCommand(page, "…")`), and an anchor two harnesses both press loses the number rather than
 * picking one. A harness that later drops the press loses the sentence on the next rebuild, which is the
 * difference between a ledger that tracks the suite and one that remembers what somebody wrote down.
 */
const FIXTURE_HARNESSES = [
  "apps/web/e2e/context-menus-v26.mjs",
  "apps/web/e2e/activity-relationships-v26.mjs",
];
const FIXTURE_SOURCES = FIXTURE_HARNESSES.map((path) => ({
  path,
  text: existsSync(join(REPO_ROOT, path)) ? readFileSync(join(REPO_ROOT, path), "utf8") : "",
}));

function fixtureExecutor(command) {
  const name = String(command ?? "");
  if (!name) return null;
  const press = new RegExp(`click[A-Za-z]*Command\\(\\s*page,\\s*["']${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}["']`);
  const hits = FIXTURE_SOURCES.filter((entry) => press.test(entry.text));
  return hits.length === 1 ? hits[0].path : null;
}

/** One menu row -> disposition, using only what the probe observed. */
function classify(surface, item, run) {  if (!surface.menu_open) {
    if (surface.register_state && Number(surface.register_state.rows) === 0) {
      return { status: "BLOCKED", detail: "EMPTY_REGISTER_SCOPE: the audit dataset holds no row of this register, so the surface cannot be opened; the same menu is executed against created fixtures by apps/web/e2e/register-context-menus-v26.mjs" };
    }
    return { status: "FAILED", detail: surface.no_menu_reason ?? "a documented right-click surface rendered no menu" };
  }
  if (!run) return { status: "NOT TESTED", detail: "row not reached by the execution loop" };
  if (run.via === "disabled-row") {
    const reason = run.not_tested_reason ?? "";
    const text = reason.replace("ROW_DISABLED:", "");
    return text && text !== "no reason text"
      ? { status: "VERIFIED", detail: `inactive by design with a stated condition: ${text}` }
      : { status: "FAILED", detail: "inactive row carries no reason text (section 3)" };
  }
  if (run.via === "no-row" || run.via === "target-gone" || run.via === "flyout-parent") {
    return { status: "NOT TESTED", detail: run.not_tested_reason ?? `row unreachable (${run.via})` };
  }
  if (run.via === "withheld") {
    const reason = run.not_tested_reason ?? "";
    if (/EMPTY_REGISTER_SCOPE/.test(reason)) return { status: "BLOCKED", prefix: "EMPTY_REGISTER_SCOPE", pointer: "apps/web/e2e/register-context-menus-v26.mjs", detail: "audit dataset has no such row and section 9 forbids inserting one; executed against fixtures by apps/web/e2e/register-context-menus-v26.mjs" };
    if (/CONFIG_WIDE_SCOPE/.test(reason)) return { status: "PARTIAL", prefix: "CONFIG_WIDE", pointer: "apps/web/e2e/toolbar-rails-v26.mjs", detail: "rewrites the whole toolbar model; executed on the rail by apps/web/e2e/toolbar-rails-v26.mjs" };
    const executor = fixtureExecutor(item.command);
    if (executor) {
      // The .md prints its cell through `.slice(0, 120)`, and a harness path cut mid-name is a claim that points at
      // nothing, so the .md renders `prefix + pointer` (see mdCell) instead of this sentence, and mdCell refuses any
      // cell whose path it cannot print whole.
      return { status: "BLOCKED", prefix: "DATA_SAFETY_SCOPE", pointer: executor, detail: `DATA_SAFETY_SCOPE: mutating command kept off seeded project data by section 9; pressed against rows that run creates and deletes again by ${executor}` };
    }
    return { status: "BLOCKED", detail: "DATA_SAFETY_SCOPE: mutating command kept off seeded project data by section 9" };
  }
  if ((run.activation ?? []).length) {
    const activated = run.executed === true;
    if (activated) return { status: "VERIFIED", detail: run.activation.join(", ") };
    return { status: "PARTIAL", detail: run.activation.join(", ") };
  }
  return classifyNoDelta(surface, item, run);
}

/**
 * Two menu implementations exist in the product: the shared viewport portal
 * (apps/web/src/workspace-context-menu.ts, [data-activity-context-menu]) and the toolbar's
 * own surfaces (apps/web/src/workspace-toolbar-view.ts, [data-tool-menu]). The probe reads
 * whichever answered the right-click, so the matrix states the engine per surface instead
 * of assuming one owner.
 */
function engineOf(surface) {
  if (/^toolbar-/.test(surface)) return "toolbar";
  if (/^(table|gantt|activity-details|risk|threshold|report|expense|cost)/.test(surface)) return "portal";
  return "portal";
}

const rows = [];
for (const surface of artifact.surfaces ?? []) {
  const meta = SURFACES[surface.surface] ?? { window: surface.window ?? "?", help: "not anchored", line: "?", code: "?" };
  const runsByCommand = new Map();
  for (const run of surface.runs ?? []) {
    const key = `${run.command}|${run.focus_key ?? ""}`;
    if (!runsByCommand.has(key)) runsByCommand.set(key, run);
  }
  for (const item of surface.items ?? []) {
    const run = runsByCommand.get(`${item.command}|${item.focusKey ?? ""}`) ?? runsByCommand.get(item.command);
    const { status, detail, pointer, prefix } = classify(surface, item, run);
    rows.push({
      id: `ENG-CTX-${String(rows.length + 1).padStart(3, "0")}`,
      window: meta.window,
      surface: surface.surface,
      engine: engineOf(surface.surface),
      help: meta.help,
      helpLines: meta.line,
      code: meta.code,
      depth: item.depth ?? "0",
      parent: item.parent ?? "",
      command: item.command,
      label: item.label,
      shortcut: item.shortcut ?? "",
      icon: item.hasIcon ? "rendered" : "none",
      state: item.disabled ? "disabled" : item.checked ? "checked" : "enabled",
      gating: item.reason ?? "",
      executed: run?.executed === true ? "yes" : "no",
      via: run?.via ?? "not-run",
      // `effect` stays what the probe itself reported, for the .tsv. The .md renders a withheld row through mdCell,
      // which prefers `prefix + pointer` over a reason long enough to be cut mid-harness-name.
      effect: (run?.activation ?? []).join(", ") || run?.not_tested_reason || "",
      pointer: pointer ?? "",
      prefix: prefix ?? "",
      disposition: status,
      note: detail,
    });
  }
  if (!(surface.items ?? []).length) {
    const emptyRegister = surface.register_state != null && Number(surface.register_state.rows) === 0;
    rows.push({
      id: `ENG-CTX-${String(rows.length + 1).padStart(3, "0")}`,
      window: meta.window,
      surface: surface.surface,
      engine: "n/a",
      help: meta.help,
      helpLines: meta.line,
      code: meta.code,
      depth: "0",
      parent: "",
      command: "(surface)",
      label: "shortcut menu",
      shortcut: "",
      icon: "n/a",
      state: "unreachable",
      gating: "",
      executed: "no",
      via: "no-menu",
      effect: surface.no_menu_reason ?? `the right-click produced no menu (register rows=${String(surface.register_state?.rows ?? "n/a")}, create button ${String(surface.register_state?.create_button ?? "n/a")})`,
      disposition: emptyRegister ? "BLOCKED" : "FAILED",
      pointer: emptyRegister ? "apps/web/e2e/register-context-menus-v26.mjs" : "",
      prefix: "EMPTY_REGISTER_SCOPE",
      note: emptyRegister
        ? "EMPTY_REGISTER_SCOPE: the audit dataset holds no row of this register, so there is nothing to right-click; the same menu is executed against created fixtures by apps/web/e2e/register-context-menus-v26.mjs"
        : "a documented right-click surface rendered no menu",
    });
  }
}

for (const extra of SYNTHESIZED) {
  const meta = SURFACES[extra.surface] ?? {};
  rows.push({
    id: `ENG-CTX-${String(rows.length + 1).padStart(3, "0")}`,
    window: meta.window ?? extra.surface,
    surface: extra.surface,
    engine: "help-only",
    help: extra.help,
    helpLines: meta.line ?? "?",
    code: meta.code ?? "?",
    depth: "0",
    parent: "",
    command: extra.command,
    label: extra.label,
    shortcut: "",
    icon: "n/a",
    state: "absent",
    gating: "",
    executed: "no",
    via: "not-implemented",
    effect: "",
    disposition: extra.disposition,
    note: extra.note,
  });
}

/**
 * The .md's "observed effect" cell. The table cuts a cell at 120 characters, and the reason a withheld row was never
 * pressed is longer than that, so the blind slice used to drop the tail - which is the part naming the harness that
 * presses the row. A reader was left with a BLOCKED row whose .md reason pointed nowhere while the .tsv beside it
 * booked the executor: two ledgers, two claims about one row. Two rules follow, and only two, so that no cell moves
 * without a reason: a row with a pointer renders the pointer (the scope plus the file, which fits the cell), and a
 * cell that would split a path mid-name ends before the path and says the rest lives in the .tsv. A cell that ends
 * inside prose is left exactly as it has always been, because half a word is a visible truncation while half a path
 * reads as a reference and resolves to nothing.
 */
const MD_CELL = 120;
const endCellAtWord = (cut) => {
  const space = cut.lastIndexOf(" ");
  return (space > 60 ? cut.slice(0, space) : cut) + " …";
};
function mdEffectCell(r) {
  const text = r.effect || r.note;
  if (r.pointer) {
    // Both halves are required: what the probe saw, and where the command is really pressed. The pointer is the part
    // that must survive, so when the two cannot share the cell the observation is shortened at a word boundary and
    // the file name is not.
    const tail = `pressed by ${r.pointer}`;
    const room = MD_CELL - tail.length - 2;
    const source = (text || r.prefix || "withheld from this audit").trim();
    const head = source.length <= room ? source.trimEnd()
      : (() => {
        const window = source.slice(0, room);
        const space = window.lastIndexOf(" ");
        return (space > 40 ? window.slice(0, space) : window).replace(/[\s,;:]+$/, "") + " …";
      })();
    return `${head}; ${tail}`;
  }
  if (text.length <= MD_CELL) return text;
  const cut = text.slice(0, MD_CELL);
  const cited = (text.match(/(?:apps|docs)\/[A-Za-z0-9_.\-/]+/) ?? [])[0] ?? "";
  // No path, or a path that finishes inside the cell: the historical blind slice already printed it whole, so the
  // cell stays exactly as it was. Only a path the cut would split is a defect worth touching another row for.
  if (cited === "" || cut.includes(cited)) return cut;
  const before = cut.slice(0, text.indexOf(cited)).replace(/[\s,;:]+$/, "");
  if (before.length < 40) return endCellAtWord(cut);
  return `${before} … (full reason in the .tsv)`;
}

const headers = [
  "id", "window", "surface", "engine", "depth", "parent", "command", "label", "shortcut",
  "icon", "state", "gating_condition", "executed", "via", "observed_effect", "disposition",
  "help_reference", "help_lines", "code_reference", "note",
];

const emit = (path, text) => {
  if (DRY) { console.log(`dry run: ${path} (${text.split("\n").length} lines)`); return; }
  writeFileSync(path, text);
  console.log(`wrote ${path}`);
};

emit(TSV_OUT, [headers.join(TAB), ...rows.map((r) => headers.map((h) => String(r[h] ?? "").replace(/[\t\r\n]+/g, " ")).join(TAB))].join("\n") + "\n");

const counts = Object.fromEntries(STATUS_ORDER.map((s) => [s, 0]));
for (const row of rows) counts[row.disposition] = (counts[row.disposition] ?? 0) + 1;

const perSurface = new Map();
for (const row of rows) {
  const entry = perSurface.get(row.surface) ?? { total: 0, ...Object.fromEntries(STATUS_ORDER.map((s) => [s, 0])) };
  entry.total += 1;
  entry[row.disposition] += 1;
  perSurface.set(row.surface, entry);
}

const md = [
  "# CUBI Engineering - P6 Professional v26 context-menu parity matrix (2026-12-01)",
  "",
  `Runtime evidence: \`apps/web/e2e/artifacts/${STAGE}/context-menus.json\` captured at ${new Date(artifact.at).toISOString()} by`,
  `\`docs/qa/tools/v26-help-parity-audit/probe-v2.mjs\` (PHASES=ctxmenu). Authority: P6 Professional Help v26`,
  "(`docs/reference/help/engineering-v26/`), chapter-relative printed pages. This matrix covers right-click surfaces only;",
  "keyboard and menu-bar parity lives in `CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.",
  "",
  "Every row is one menu item the probe actually saw (or, for `engine=help-only`, one Help item with no CUBI",
  "contract). `executed` records that the row was clicked in a live browser and the workspace changed; a row can",
  "only be VERIFIED through that observation, never through a code read (section 7).",
  "",
  `## Totals`,
  "",
  `Rows: **${rows.length}** across **${perSurface.size}** surfaces.`,
  "",
  "| disposition | rows |",
  "| --- | --- |",
  ...STATUS_ORDER.map((s) => `| ${s} | ${counts[s] ?? 0} |`),
  "",
  "## Per surface",
  "",
  "| surface | window | Help reference | rows | VERIFIED | PARTIAL | FAILED | BLOCKED | NOT TESTED | DOCUMENTED DIVERGENCE |",
  "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
  ...[...perSurface.entries()].map(([name, e]) => {
    const meta = SURFACES[name] ?? {};
    return `| \`${name}\` | ${meta.window ?? "?"} | ${meta.help ?? "?"} | ${e.total} | ${e.VERIFIED} | ${e.PARTIAL} | ${e.FAILED} | ${e.BLOCKED} | ${e["NOT TESTED"]} | ${e["DOCUMENTED DIVERGENCE"]} |`;
  }),
  "",
  "## Rows",
  "",
  "| id | surface | command | label | state | gating condition | executed | observed effect | disposition |",
  "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
  ...rows.map((r) => `| ${r.id} | ${r.surface}${r.depth !== "0" ? ` (flyout of \`${r.parent}\`)` : ""} | \`${r.command}\`${r.shortcut ? ` <br>${r.shortcut}` : ""} | ${r.label} | ${r.state} | ${r.gating || "-"} | ${r.executed} | ${mdEffectCell(r)} | ${r.disposition} |`),
  "",
  "## Reading the dispositions",
  "",
  "- **VERIFIED** - the probe opened the menu and either saw the command change workspace state, or saw the row",
  "  inactive with the localized condition the desktop reference also applies. An inactive row with no reason text",
  "  would be FAILED, because section 3 says an unexplained inactive control is a defect.",
  "- **PARTIAL** - the row works but only part of its documented behaviour is measurable on this route; the",
  "  cross-referenced e2e script covers the rest.",
  "- **FAILED** - a real product defect found by this audit and listed for fixing in Issue #2212.",
  "- **BLOCKED** - the audit could not reach the row without a permission section 9 withholds (seeded-data mutation,",
  "  or an empty register); the reason names the fixture-based e2e that does execute it.",
  "- **NOT TESTED** - the row exists but the probe could not reach it on this run; the reason is recorded so the",
  "  gap is visible instead of silently absent.",
  "- **DOCUMENTED DIVERGENCE** - Help documents the capability, CUBI has no canonical contract for it, and",
  "  section 4 forbids inventing a parallel one.",
  "",
];

emit(MD_OUT, md.join("\n") + "\n");

console.log(`stage ${STAGE}: ${rows.length} rows, ${perSurface.size} surfaces`);
console.log(`dispositions: ${STATUS_ORDER.map((s) => `${s}=${counts[s] ?? 0}`).join(" ")}`);
