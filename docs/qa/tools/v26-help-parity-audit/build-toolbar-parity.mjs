#!/usr/bin/env node
/**
 * Chapter 2 (Menus and Toolbars) parity join.
 *
 * Inputs:
 *   help-toolbar-register.tsv   - every button row the P6 Professional v26 Help prints for the 17
 *                                 documented toolbars, extracted from the PDF text layer by
 *                                 extract-help-toolbars.mjs (139 rows). One row per documented menu
 *                                 path, with printed page, wrapped-cell recovery and any chord.
 *   toolbar-verdicts.tsv        - the audit's determination per Help row (status, CUBI target, reason).
 *                                 This is where the human/agent judgement lives, so it is a diffable
 *                                 table instead of code.
 *   apps/web/src/workspace-toolbar-registry.ts - the single canonical command catalogue (TOOLBAR_COMMANDS).
 *   apps/web/src/workspace-desktop-shell.ts    - menu bar and desktop command ids, used to prove a
 *                                 command exists outside the rail.
 *   apps/web/src/workspace-model.ts            - the WorkspaceMenuKey window list, used to prove a
 *                                 rail target is a window the product actually has.
 *
 * Output: help-toolbar-parity.tsv - one row per Help button: what Help documents, what CUBI has, and
 * the verdict with its evidence.
 *
 * A row's `note` is that row's `reason` in toolbar-verdicts.tsv, copied verbatim (see the `rows.push`
 * below). Prose that documents landed behaviour therefore belongs in the verdict table, never in this
 * generated file: an edit on this side is invisible to the verdict diff and is the first thing a
 * regeneration destroys. PR #2643 enriched row 104 here, and main carried a red `--check` until the
 * sentence moved back - which is also why the verdict's own wording has to stay measured, not remembered.
 *
 * The join only *proposes* a mapping; the verdict always comes from toolbar-verdicts.tsv. `--check`
 * fails when a Help row has no verdict, when a verdict names a command id that neither the registry nor
 * the shell defines (a typo would claim a target that does not exist), and when the committed TSV
 * drifts from what the inputs produce - so the deliverable cannot ship an unclassified Help button, and
 * §6's "no capability skipped because it is hidden, disabled or hard to test" stays mechanically enforced.
 *
 * Usage:
 *   node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs            # write the TSV
 *   node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check     # fail if untriaged/drifted
 *   node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --skeleton  # emit the verdict table header
 *
 * Any other argument exits 2 before an input is read. Silently ignoring a flag would let a mistyped
 * `--check` take the write path and still report success, which is the failure this tool exists to catch.
 */
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = resolve(HERE, "../../../..");
const REGISTER = join(HERE, "help-toolbar-register.tsv");
const VERDICTS = join(HERE, "toolbar-verdicts.tsv");
const REGISTRY = join(REPO, "apps/web/src/workspace-toolbar-registry.ts");
const SHELL = join(REPO, "apps/web/src/workspace-desktop-shell.ts");
const MODEL = join(REPO, "apps/web/src/workspace-model.ts");
const OUT = join(HERE, "help-toolbar-parity.tsv");
const CHECK = process.argv.includes("--check");
const SKELETON = process.argv.includes("--skeleton");
const KNOWN_FLAGS = new Set(["--check", "--skeleton"]);
const unknownFlags = process.argv.slice(2).filter((flag) => !KNOWN_FLAGS.has(flag));
if (unknownFlags.length) {
  console.error(
    `unknown arguments: ${unknownFlags.join(" ")} - expected --check, --skeleton, or no argument at all`,
  );
  process.exit(2);
}

/** Normalize a printed name so "Save Layout…" and "Save Layout" join, and RTL marks disappear. */
function normalize(value) {
  return String(value ?? "")
    .replace([/\u200b|\u200c|\u200e|\u200f/g, /[‘’]/g].map((pattern) => pattern)[0], "")
    .replace(/\u200b|\u200c|\u200e|\u200f/g, "")
    .replace(/[…\.]+$/, "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

/*
 * Help names and CUBI registry names differ for the same command ("Add" vs "Add Activity",
 * "Filter By" vs "Filters"). The aliases below are the documented-name variants the Chapter 2 tables
 * use; they are listed explicitly because a fuzzy stem match would silently join different commands
 * ("Open Layout" vs "Open Project"), which is worse than a pending row.
 */
const LEAF_ALIASES = {
  add: "add activity",
  "link activities": "link",
  "unlink activities": "unlink",
  "filter by": "filters",
  "group and sort by": "group & sort",
  columns: "columns",
  bars: "bars",
  timescale: "timescale",
  "save layout": "save layout",
  "user defined fields": "user-defined fields",
  "new assignment analysis": "new assignment analysis",
  "resource assignments": "assignment window",
  "show on top": "top layout",
  "show on bottom": "bottom layout",
  details: "show details",
  "no bottom layout": "hide details",
  "activity usage profile": "show usage profile",
  "resource usage profile": "show usage profile",
  "activity usage spreadsheet": "show usage spreadsheet",
  "resource usage spreadsheet": "show usage spreadsheet",
  "trace logic": "show trace logic",
  "refresh data": "refresh",
  "open layout": "open layout",
  "save layout as": "save layout as",
  "commit changes": "commit changes",
  "print preview": "print preview",
  "new horizontal tab group": "new tab group",
  "new vertical tab group": "new tab group",
  "merge all tab groups": "close tab group",
  "table font": "table font",
  "line numbers": "line numbers",
  "select all": "select all",
  "fill down": "fill down",
  dissolve: "dissolve",
  undo: "undo",
  redo: "redo",
  cut: "cut",
  copy: "copy",
  paste: "paste",
  delete: "delete",
  zoom: "fit",
  "zoom in": "zoom in",
  "zoom out": "zoom out",
  "expand all": "expand all",
  "collapse all": "collapse all",
  "collapse to": "collapse to",
  "user preferences": "user preferences",
  activities: "activities",
  wbs: "wbs",
  resources: "resources",
  roles: "roles",
  calendars: "calendars",
  expenses: "expenses",
  thresholds: "thresholds",
  issues: "issues",
  risks: "risks",
  reports: "reports",
  tracking: "tracking",
  projects: "projects",
  find: "find",
  "find next": "find next",
  replace: "replace",
  schedule: "schedule",
  "print": "print",
  "page setup": "page setup",
};

function readTsv(path) {
  const [head, ...rest] = readFileSync(path, "utf8").replace(/\r/g, "").split("\n").filter(Boolean);
  const columns = head.split("\t");
  return rest.map((line) => {
    const cells = line.split("\t");
    return Object.fromEntries(columns.map((column, index) => [column, cells[index] ?? ""]));
  });
}

/**
 * Parse TOOLBAR_COMMANDS without executing TypeScript: every entry is one `cmd(...)` call that starts a
 * line, so the fields are read positionally. The parser fails loudly if the shape changes - a silently
 * shrunken catalogue would make Help rows look like gaps.
 */
function readRegistryCommands() {
  const source = readFileSync(REGISTRY, "utf8");
  const start = source.indexOf("export const TOOLBAR_COMMANDS");
  const end = source.indexOf("export const TOOLBAR_COMMAND_IDS");
  if (start < 0 || end < 0) throw new Error("TOOLBAR_COMMANDS block not found; the registry shape changed");
  const commands = [];
  for (const line of source.slice(start, end).split("\n")) {
    const trimmed = line.trim();
    if (!trimmed.startsWith("cmd(")) continue;
    const id = trimmed.match(/^cmd\(\s*"([^"]+)"/)?.[1];
    const en = trimmed.match(/\{\s*en:\s*"((?:[^"\\]|\\.)*)"/)?.[1];
    const fa = trimmed.match(/en:\s*"(?:[^"\\]|\\.)*",\s*fa:\s*"((?:[^"\\]|\\.)*)"/)?.[1];
    const icon = trimmed.match(/,\s*"([a-z-]+)",\s*\[/)?.[1];
    const families = (trimmed.match(/,\s*\[([^\]]*)\]/)?.[1] ?? "")
      .split(",")
      .map((entry) => entry.trim().replace(/^"|"$/g, ""))
      .filter(Boolean);
    const target = trimmed.match(/\]\s*,\s*(win|run|rail)\(\s*"([^"]+)"/);
    if (!id || !en) throw new Error(`unparsed registry entry: ${trimmed.slice(0, 90)}`);
    commands.push({
      id,
      en,
      fa: fa ?? "",
      icon: icon ?? "",
      families,
      targetKind: target ? target[1] : "dialog",
      targetValue: target ? target[2] : (trimmed.match(/dialog:\s*"([^"]+)"/)?.[1] ?? ""),
      gated: /disabledReason:/.test(trimmed),
      windowScoped: /whenWindow\(/.test(trimmed),
    });
  }
  if (commands.length < 100) throw new Error(`registry parser found only ${commands.length} commands`);
  return commands;
}

/** Menu bar and desktop command ids, used to prove a Help command exists outside the rail. */
function readShellIds() {
  const source = readFileSync(SHELL, "utf8");
  const labels = new Map();
  const ids = new Set();
  const pattern = /\{\s*id:\s*"([a-z0-9.:-]+)"(?:,\s*label:)?\s*\{\s*en:\s*"((?:[^"\\]|\\.)*)"/g;
  for (const match of source.matchAll(pattern)) {
    labels.set(normalize(match[2]), match[1]);
    ids.add(match[1]);
  }
  // Command ids are dotted and may carry underscores (dialog.summarize.all_projects,
  // ...open_projects). The class must allow `_` or a real, shell-wired command reads as
  // "undefined" and a correct verdict row throws on --check (CB-17 Tools > Summarize).
  for (const match of source.matchAll(/"([a-z][a-z0-9_]*(?:\.[a-z0-9_-]+)+)"/g)) ids.add(match[1]);
  return { labels, ids };
}

/** The windows the product defines, so a rail target can be checked against them. */
function readWindowKeys() {
  const source = readFileSync(MODEL, "utf8");
  const block = source.slice(source.indexOf("export type WorkspaceMenuKey"), source.indexOf("export type WorkspaceColumnDataType"));
  return new Set([...block.matchAll(/\|\s*"([a-z-]+)"/g)].map((match) => match[1]));
}

/*
 * Verdict status vocabulary (the same one docs/qa/CUBI_V26_TOOLBAR_PARITY_2026-12-02.md explains):
 *   MATCH                 - a CUBI command implements the Help button and is reachable.
 *   PARTIAL               - implemented, with a named behaviour still missing.
 *   MENU_ONLY             - CUBI ships the command on the menu bar instead of the rail; functional
 *                           parity holds, rail placement is out of scope per §5.
 *   ENTERPRISE_SCOPE      - drives P6 EPPM Enterprise data; AGENTS.md puts Enterprise under the P6 EPPM
 *                           v26 Help, outside the Engineering catalogue.
 *   P6_DESKTOP_ONLY       - a desktop/OS capability with no web equivalent in the product contract.
 *   DOCUMENTED_DIVERGENCE - CUBI answers the Help intent through a different, shipped mechanism that
 *                           the product documents deliberately; the row names both sides.
 *   GAP                   - CUBI lacks it; §3 requires a real implementation, so a GAP row carries the
 *                           file that must change or the reason it cannot be built yet.
 */
const VERDICT_COLUMNS = ["toolbar", "leaf", "status", "cubi_command", "reason"];

const register = readTsv(REGISTER);
const commands = readRegistryCommands();
const shell = readShellIds();
const windows = readWindowKeys();
const byLabel = new Map(commands.map((command) => [normalize(command.en), command]));
const byAlias = new Map();
for (const [helpLeaf, registryLabel] of Object.entries(LEAF_ALIASES)) {
  const command = byLabel.get(normalize(registryLabel));
  if (command && !byAlias.has(normalize(helpLeaf))) byAlias.set(normalize(helpLeaf), command);
}

/*
 * Several registry commands print the same Help leaf: "Collapse All" sits on the Display and the Layout
 * Options toolbars, and WS-003's Top Layout toolbar repeats the Display toolbar's "Gantt Chart". A label
 * Map keeps only one entry per label and the exact-label hit outranks the alias table, so the moment two
 * families printed the same name a Help row silently proposed the other family's command - the Bottom
 * Layout "Activity Usage Spreadsheet" row began proposing top.usage-spreadsheet. Help's own toolbar column
 * says which family the row belongs to, so that decides between same-label candidates.
 */
const byLabelAll = new Map();
for (const command of commands) {
  const label = normalize(command.en);
  const list = byLabelAll.get(label);
  if (list) list.push(command);
  else byLabelAll.set(label, [command]);
}

/** "Bottom Layout Toolbar" -> "bottom-layout": the family Help assigned this row to. */
function toolbarFamilies(toolbar) {
  const slug = normalize(toolbar).replace(/\s+toolbar$/, "").replace(/[^a-z0-9]+/g, "-");
  return [slug, `${slug}-layout`, `${slug}-tools`];
}

function resolveRail(leaf, toolbar) {
  const direct = byLabelAll.get(normalize(leaf)) ?? [];
  const aliased = byAlias.get(normalize(leaf));
  // An exact label hit used to outrank the alias table outright. That was only safe while no two families
  // printed the same name; now the alias target is a candidate too, and Help's toolbar column picks.
  const pool = aliased && !direct.includes(aliased) ? [...direct, aliased] : [...direct];
  if (!pool.length) return null;
  const families = toolbarFamilies(toolbar);
  const claimed = pool.find((command) => (command.families ?? []).some((family) => families.includes(family)));
  if (claimed) return claimed;
  if (pool.length === 1) return pool[0];
  // No family claim means Help's toolbar name is not a registry family; keep the previous resolution
  // (the last registry entry, which is what the single-value Map produced) so unrelated rows do not drift.
  return pool[pool.length - 1];
}

const curated = new Map();
if (existsSync(VERDICTS)) {
  for (const row of readTsv(VERDICTS)) {
    if (!VERDICT_COLUMNS.every((column) => column in row)) {
      throw new Error(`toolbar-verdicts.tsv is missing the ${VERDICT_COLUMNS.join(", ")} columns`);
    }
    curated.set(`${row.toolbar}|${row.leaf}`, { status: row.status, command: row.cubi_command, reason: row.reason });
  }
}

const rows = [];
const usedVerdictKeys = new Set();
for (const entry of register) {
  const leaf = (entry.menu_path || "").split(">").pop().trim() || entry.menu_path;
  const key = `${entry.toolbar}|${leaf}`;
  const rail = resolveRail(leaf, entry.toolbar);
  const menu = rail ? null : shell.labels.get(normalize(leaf));
  const verdict = curated.get(key);
  if (verdict) usedVerdictKeys.add(key);
  const status = verdict?.status ?? "TRIAGE_PENDING";
  const named = verdict?.command ?? "";
  if (named && !commands.some((command) => command.id === named) && !shell.ids.has(named) && !windows.has(named)) {
    throw new Error(`verdict ${key} names ${named}, which no registry command, shell command or window defines`);
  }
  if (status !== "TRIAGE_PENDING" && !/^(MATCH|PARTIAL|MENU_ONLY|ENTERPRISE_SCOPE|P6_DESKTOP_ONLY|DOCUMENTED_DIVERGENCE|GAP)$/.test(status)) {
    throw new Error(`verdict ${key} has the unknown status ${status}`);
  }
  rows.push({
    help_toolbar: entry.toolbar,
    printed_page: entry.printed_page,
    help_menu_path: entry.menu_path,
    help_label: leaf,
    help_shortcut: entry.shortcut_keys,
    help_line: entry.first_line,
    proposed_cubi_command: rail?.id ?? "",
    proposed_cubi_label: rail?.en ?? "",
    cubi_families: rail ? rail.families.join(",") : "",
    cubi_target: rail ? `${rail.targetKind}:${rail.targetValue}` : "",
    rail_gate: rail ? (rail.gated ? "gated" : "always") : "",
    menu_command: menu ?? "",
    parity: status,
    cubi_command: named,
    decision_basis: verdict ? "curated (Chapter 2 audit)" : "untriaged",
    note: verdict?.reason ?? "",
  });
}

if (SKELETON) {
  const seen = new Set();
  const lines = [VERDICT_COLUMNS.join("\t")];
  for (const row of rows) {
    const key = `${row.help_toolbar}|${row.help_label}`;
    if (seen.has(key)) continue;
    seen.add(key);
    lines.push([row.help_toolbar, row.help_label, "TRIAGE_PENDING", row.proposed_cubi_command || row.menu_command, ""].join("\t"));
  }
  writeFileSync(VERDICTS, lines.join("\n") + "\n", "utf8");
  console.log(`wrote ${VERDICTS}: ${lines.length - 1} verdict rows to classify`);
  process.exit(0);
}

const counts = rows.reduce((acc, row) => {
  acc[row.parity] = (acc[row.parity] ?? 0) + 1;
  return acc;
}, {});
const header = Object.keys(rows[0]);
const body = [header.join("\t"), ...rows.map((row) => header.map((key) => row[key]).join("\t"))].join("\n") + "\n";
const unused = [...curated.keys()].filter((key) => !usedVerdictKeys.has(key));
const pending = rows.filter((row) => row.parity === "TRIAGE_PENDING");

if (CHECK) {
  const current = existsSync(OUT) ? readFileSync(OUT, "utf8").replace(/\r\n/g, "\n") : "";
  const problems = [];
  if (current !== body) problems.push(`${OUT} is not what the register and the verdict table produce - re-run without --check`);
  if (pending.length) problems.push(`${pending.length} Help toolbar rows are still TRIAGE_PENDING`);
  if (unused.length) problems.push(`${unused.length} verdict rows name a Help button the register no longer prints: ${unused.slice(0, 5).join(", ")}`);
  if (problems.length) {
    console.error(`CHECK FAILED:\n- ${problems.join("\n- ")}`);
    process.exit(1);
  }
  console.log(`toolbar parity matches the register: ${rows.length} Help rows, ${curated.size} verdicts.`);
} else {
  writeFileSync(OUT, body);
  console.log(`wrote ${OUT}: ${rows.length} Help toolbar rows`);
  for (const [status, count] of Object.entries(counts).sort((a, b) => b[1] - a[1])) {
    console.log(`  ${status}: ${count}`);
  }
  if (pending.length) console.log(`  pending curation: ${pending.length} rows`);
  if (unused.length) console.log(`  unused verdicts: ${unused.length}`);
}
