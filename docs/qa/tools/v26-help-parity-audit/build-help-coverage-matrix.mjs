#!/usr/bin/env node
/**
 * Whole-Help coverage ledger (mission §1: "هیچ بخش یا قابلیت مرتبطی … از ممیزی حذف نشود").
 *
 * Inputs:
 *   docs/reference/help/engineering-v26/outline.json - the PDF bookmark tree: 988 topics, 14 depth-0
 *       chapters, each with the printed page it starts on. This is the audit's denominator: it is what
 *       the document contains, not what an earlier matrix happened to look at.
 *   docs/qa/tools/v26-help-parity-audit/help-toolbar-parity.tsv - the 139 Chapter 2 toolbar rows with
 *       their verdicts (chapter-relative pages included).
 *   docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md - 136 Help-documented keys.
 *   docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.md - 193 right-click rows across 18 surfaces.
 *   docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv - the 73 behaviour specs, used to credit a Help
 *       area that was measured by a scenario rather than by a named command row.
 *
 * Outputs:
 *   help-coverage-matrix.tsv - one row per Help topic: chapter, path, page, product scope, coverage
 *       class, the audit rows that cover it, and the next action.
 *   docs/qa/CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md - per-chapter rollup plus the list of topics no
 *       committed artifact covers, which is the queue the rest of the audit works through.
 *
 * The join is deliberately conservative. A topic is only credited when a committed matrix row states the
 * same command name, or when the topic belongs to an area a spec measures (AREA_REVIEWED). Keyword
 * near-matches are NOT credited, because a false "audited" mark is the one error this ledger cannot afford:
 * it would make an unexamined section look finished. Anything unmatched stays NOT_AUDITED and appears in
 * the queue.
 *
 * Usage:
 *   node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs          # write both files
 *   node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check  # fail on drift
 *
 * COV-03: an argument this file does not know is refused with exit 2 before an input is read. Before that
 * guard, `--checkk` fell through to the write path and reported success - the same trap CB-65a booked for
 * build-key-matrix.mjs and tests/test_toolbar_parity_check.py booked for the sibling parity tool, and it made
 * a mistyped check indistinguishable from a passing one while it rewrote the ledger it was meant to audit.
 */
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = resolve(HERE, "../../../..");
const OUTLINE = join(REPO, "docs/reference/help/engineering-v26/outline.json");
const TOOLBAR = join(HERE, "help-toolbar-parity.tsv");
const KEYS = join(REPO, "docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md");
const CTX = join(REPO, "docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.md");
const SUITE = join(REPO, "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv");
const TOPICS = join(HERE, "help-topic-verdicts.tsv");
const OUT_TSV = join(HERE, "help-coverage-matrix.tsv");
const OUT_MD = join(REPO, "docs/qa/CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md");
const CHECK = process.argv.includes("--check");
const KNOWN_FLAGS = new Set(["--check"]);
const unknownFlags = process.argv.slice(2).filter((flag) => !KNOWN_FLAGS.has(flag));
if (unknownFlags.length) {
  console.error(
    `unknown arguments: ${unknownFlags.join(" ")} - expected --check or no argument at all`,
  );
  process.exit(2);
}
const NL = String.fromCharCode(10);
const TAB = String.fromCharCode(9);

function normalize(value) {
  return String(value ?? "")
    .replace(/[‘’]/g, "'")
    .replace(/\(.*?\)/g, " ")
    .replace(/\b(a|an|the)\b/g, " ")
    .replace(/[^a-z0-9' ]/gi, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

/** "Add activities" and "Add an activity" and "Adding Activities" have to join one audit row. */
function stem(value) {
  return normalize(value)
    .split(" ")
    .filter((word) => !["for", "to", "in", "of", "and", "or", "with", "your", "a", "an", "the", "from", "by", "on"].includes(word))
    .map((word) => (word.endsWith("ing") && word.length > 5 ? word.slice(0, -3) : word.endsWith("s") && word.length > 3 ? word.slice(0, -1) : word))
    .join(" ");
}

function readTsv(path) {
  const [head, ...rest] = readFileSync(path, "utf8").replace(/\r/g, "").split(NL).filter(Boolean);
  const columns = head.split(TAB);
  return rest.map((line) => {
    const cells = line.split(TAB);
    return Object.fromEntries(columns.map((column, index) => [column, cells[index] ?? ""]));
  });
}

/** Markdown tables are read positionally from their header row, so a column reorder is caught. */
function readMdTable(path, required, stopAt) {
  const lines = readFileSync(path, "utf8").replace(/\r/g, "").split(NL);
  const rows = [];
  let columns = null;
  for (const line of lines) {
    if (!line.startsWith("|")) continue;
    const cells = line.slice(1).split("|").map((cell) => cell.trim());
    if (!columns) {
      if (required.every((name) => cells.includes(name))) columns = cells;
      continue;
    }
    if (cells.every((cell) => /^-{2,}$/.test(cell) || cell === "")) continue;
    if (stopAt && cells[0] && !new RegExp(stopAt).test(cells[0])) break;
    rows.push(Object.fromEntries(columns.map((column, index) => [column, cells[index] ?? ""])));
  }
  if (!columns) throw new Error(`${path} no longer has a table with the ${required.join(", ")} columns`);
  return rows;
}

/* ---- the audited rows, indexed by the Help wording they carry ---- */

const byStem = new Map();
let sourceRows = 0;
const addHit = (title, hit) => {
  sourceRows++;
  const key = stem(title);
  if (!key) return;
  if (!byStem.has(key)) byStem.set(key, []);
  byStem.get(key).push(hit);
};

for (const row of readTsv(TOOLBAR)) {
  const leaf = (row.help_menu_path || "").split(">").pop().trim() || row.help_label;
  addHit(leaf, {
    source: "toolbar",
    id: `${row.help_toolbar}:${leaf}`,
    status: row.parity,
    page: row.printed_page,
    detail: row.cubi_command || row.decision_basis,
  });
}
for (const row of readMdTable(KEYS, ["row_id", "Help command", "Status"], "^\\|? *ENG-KEY")) {
  addHit(row["Help command"], { source: "keyboard", id: row.row_id.replace(/[`*]/g, ""), status: row.Status, page: row["Help ref"], detail: row["Help key"] });
}
for (const row of readMdTable(CTX, ["id", "label", "disposition"], "^\\|? *ENG-CTX")) {
  addHit(row.label, { source: "context", id: row.id.replace(/[`*]/g, ""), status: row.disposition, page: row.surface, detail: row.command });
}

/*
 * Explicit topic verdicts for Help procedures that no command matrix can name (the Help tree is organised
 * by procedure while the toolbar/keyboard/context matrices record command wording). Each row must match
 * exactly one bookmark by normalised title and printed page; an orphan or duplicate row fails the build,
 * so a verdict can never credit a topic that is not in the document. This is the mechanism the remaining
 * audit queue is worked through - the class is AUDITED_ROW because a committed row carries the verdict.
 */
const TOPIC_STATUSES = new Set(["MATCH", "PARTIAL", "GAP", "DOCUMENTED_DIVERGENCE"]);
const topicRows = existsSync(TOPICS) ? readTsv(TOPICS) : [];
const topicByKey = new Map();
for (const row of topicRows) {
  const status = String(row.verdict ?? "").trim();
  if (!TOPIC_STATUSES.has(status)) throw new Error(`topic verdict "${row.help_title}" has unknown status ${status}`);
  if (!String(row.evidence ?? "").trim()) throw new Error(`topic verdict "${row.help_title}" carries no evidence`);
  const key = `${stem(row.help_title)}|${String(row.printed_page ?? "").trim()}`;
  if (topicByKey.has(key)) throw new Error(`topic verdict "${row.help_title}" p.${row.printed_page} is listed twice`);
  topicByKey.set(key, { ...row, verdict: status });
}
const matchedTopics = new Set();

/* ---- areas a spec measures, so a topic can be credited without pretending a command row covers it ---- */

/*
 * Areas that committed specs measure. `topics` is the Help wording that places a topic in the area;
 * `specs` must match at least one spec name in the suite table, because AREA_REVIEWED has to point at a
 * real behaviour test - an area with no matching spec credits nothing (the build fails instead, so the
 * map cannot rot when a spec is renamed). This class is weaker than AUDITED_ROW by design: it says the
 * area was exercised, not that this Help line was executed.
 */
const AREAS = [
  /* Patterns match the lower-cased topic title. They stay narrow on purpose: "Select a view
     currency" is the Chapter 2 preference, while "Add a view currency (P6 Professional Only)"
     belongs to Chapter 12 Administration and must not inherit this area's evidence. */
  { area: "user display formats", topics: [/display time information/, /format for dates/, /select a view currency/, /format for currency/, /\bdisplay codes\b/, /^setting user preferences$/, /define user preferences/], specs: /^(table-layout-line-numbers-prefs|assignments|resources)-v26$/ },
  { area: "toolbars and menus", topics: [/toolbar/, /menu bar/, /customiz/, /lock tool/, /add or remove/, /factory default/], specs: /^(toolbars|toolbar-rails)-v26$/ },
  { area: "shortcut menus", topics: [/shortcut menu/, /right-?click/, /context menu/], specs: /(context-menus)-v26$/ },
  { area: "shell, windows and layout state", topics: [/workspace/, /window/, /status bar/, /symbol/, /tile/, /hint/, /dock/, /layout options/, /full screen/], specs: /^workspace-(shell|window-tabs|canonical|responsive|visual-acceptance)-v26$|^project-tabs-v26$/ },
  { area: "selection", topics: [/select multiple/, /multi-?select/, /select all/, /keyboard/], specs: /^(activity-(multi-select|grid-keyboard))-v26$/ },
  { area: "layouts, columns, group/sort/filter", topics: [/layout/, /column/, /group/, /sort/, /filter/, /table font/, /detail/, /field chooser/], specs: /^(layout-(selector|undo-redo|trace)|activity-(columns|group-sort|filters|table-font|details|details-behavior)|field-chooser|table-layout-line-numbers-prefs)-v26$/ },
  { area: "Gantt display", topics: [/gantt/, /bar chart/, /bar style/, /time scale/, /timeline/, /zoom/], specs: /^gantt-|^activity-scale-v26$/ },
  { area: "WBS", topics: [/wbs/, /hierarchy/, /summariz/, /milestone/, /cut/, /copy/, /paste/], specs: /^wbs-|^activity-wbs-/ },
  { area: "relationships and network", topics: [/relationship/, /predecessor/, /successor/, /lag/, /network/], specs: /^(activity-)?relationships-v26$|^activity-network-v26$/ },
  { area: "calendars", topics: [/calendar/, /nonwork/, /work week/, /holiday/, /jalali/, /exception/], specs: /^calendars|^gantt-calendar/ },
  { area: "resources, assignments and roles", topics: [/resource/, /assignment/, /role/, /crew/, /usage/, /spreadsheet/, /profile/], specs: /^(resources|assignments|roles|activity-usage|activity-export-assign)-v26$/ },
  { area: "cost, budget and expenses", topics: [/cost/, /budget/, /expense/, /cash flow/, /price\/unit/, /earn/], specs: /^(cost-capture|budget|expenses)-v26$/ },
  { area: "risks, issues, thresholds and documents", topics: [/risk/, /issue/, /threshold/, /document/, /note/], specs: /^(risks|issues|thresholds|documents|documents-binary)-v26$/ },
  { area: "baselines", topics: [/baseline/], specs: /^activity-baseline-v26$/ },
  { area: "progress and tracking", topics: [/track/, /progress/, /status/, /actual/, /remaining/, /data date/, /update/, /spread/], specs: /^(tracking|progress-history|project-status)-v26$/ },
  { area: "projects, register, import/export and backup", topics: [/project/, /eps/, /obs/, /checkout/, /check out/, /check in/, /import/, /export/, /exchange/, /xer/, /backup/, /restore/], specs: /^(projects|project-register|project-details|exchange|backup|reports)-v26$/ },
  { area: "administration", topics: [/administration/, /security/, /user/, /license/, /preference/, /preference profile/], specs: /^administration-v26$/ },
  { area: "scheduling and logic", topics: [/schedul/, /logic/, /trace/, /level/, /float/, /critical/], specs: /^activity-(trace-logic|scope|network)-v26$/ },
  { area: "user-defined fields", topics: [/user-?defined/, /udf/], specs: /^activity-udf-values-v26$/ },
  { area: "keys and shortcuts", topics: [/hot key/, /shortcut key/, /keyboard/], specs: /^activity-shortcuts-v26$/ },
];
const SUITE_ROWS = readTsv(SUITE);
for (const area of AREAS) {
  area.matches = SUITE_ROWS.filter((row) => area.specs.test(row.spec)).map((row) => `${row.spec}:${row.status}`);
  if (!area.matches.length) throw new Error(`area "${area.area}" matches no spec in ${SUITE}; the map is stale`);
}

/*
 * Printed Help headings are title-cased ("Workspace Basics", "P6 Professional Cloud Connect"), while the
 * rules below are written lower-case for readability. A case-sensitive test would under-credit silently -
 * the wrong direction of error for a ledger that is supposed to show what is still open - so every rule is
 * recompiled with the "i" flag here rather than depending on each literal remembering to carry it.
 */
const ANYWHERE = (pattern) => new RegExp(pattern.source, pattern.flags.replace("i", "") + "i");

/* ---- the Help tree ---- */

const outline = JSON.parse(readFileSync(OUTLINE, "utf8")).entries.filter((entry) => entry && entry.title);
if (outline.length < 900) throw new Error(`outline.json exposes only ${outline.length} entries; the tree was truncated`);
const outlineStems = new Set(outline.map((entry) => stem(entry.title)).filter(Boolean));
const joinedKeys = [...byStem.keys()].filter((key) => outlineStems.has(key));
const joinedRows = joinedKeys.reduce((sum, key) => sum + byStem.get(key).length, 0);
const totalRows = [...byStem.values()].reduce((sum, hits) => sum + hits.length, 0);
const unjoinableRows = sourceRows - totalRows;

/**
 * Parts of the document that are not CUBI Engineering behaviour. Every rule names the scope it excludes to
 * and why, because the ledger has to be reviewable: a section is never dropped for being inconvenient
 * (§1 forbids it, and an unexplained exclusion is indistinguishable from one). Exclusion is deliberately
 * narrow - only the document's own boundaries (an "(P6 EPPM Only)" marker, a chapter about publishing to
 * EPPM, a separate installed product) remove a topic from the queue. Features that merely look unavailable
 * in CUBI, including the ones marked "(P6 Professional Only)", stay in the queue to be tested.
 */
const SCOPE_RULES = [
  {
    scope: "INFORMATIONAL",
    titles: [
      "Introducing P6 Professional",
      "About P6 Professional Standalone",
      "Using the P6 Professional Help",
      "About Consent Notices",
      "About Personal Information",
      "Personal Information (PI) Data in P6 Professional",
      "Managing Personal Information in P6 Professional",
      "Viewing Your PI Data in P6 Professional",
      "Your Responsibilities",
      "Sharing your feedback with us",
      "Cookies Policy P6 Professional",
      "Installing Local Copies of P6 Professional and Visualizer Help",
    ],
    reason: "product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements",
  },
  { scope: "OTHER_PRODUCT", pattern: /visualizer/, reason: "P6 Visualizer is a separate Oracle reporting application installed alongside P6; no Engineering surface drives it" },
  { scope: "ENTERPRISE", pattern: /cloud connect/, reason: "Cloud Connect synchronises the local client with P6 EPPM / Oracle Cloud; the server side is governed by the P6 EPPM v26 Help (AGENTS.md)" },
  { scope: "ENTERPRISE", pattern: /project web ?site|publishing|\bpublish\b/, reason: "publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target" },
  { scope: "ENTERPRISE", pattern: /portfolio/, reason: "portfolio analysis is an EPPM concept; Engineering has no portfolio store" },
  { scope: "ENTERPRISE", pattern: /team member/, reason: "Team Member is the P6 EPPM web role" },
  { scope: "ENTERPRISE", pattern: /\btimesheet\b/, reason: "timesheets are an EPPM Team Member approval workflow; CUBI Engineering has no timesheet surface" },
  { scope: "ENTERPRISE", pattern: /\(p6 eppm only\)|p6 eppm only|oracle primavera cloud|primavera gateway|unifier|primavera cache service|rapid placement/, reason: "the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md)" },
  { scope: "OTHER_PRODUCT", pattern: /primavera\.cacheservice\.exe|creating a local cache for cloud|synchronization log|working offline|best practice for working offline|not cached for cloud/, reason: "the Primavera Cache Service section is marked (P6 EPPM Only) and describes the P6 EPPM offline cache client; no Engineering surface implements it" },
  { scope: "ENTERPRISE", pattern: /timesheets overview|approving or rejecting timesheets|participating in discussions/, reason: "the Approvals section is marked (P6 EPPM Only); timesheets and discussions are EPPM Team Member workflows" },
  { scope: "OTHER_PRODUCT", pattern: /universal work|\buws\b/, reason: "Primavera Universal Work Schedules is a separate product" },
];
for (const rule of SCOPE_RULES) if (rule.pattern) rule.pattern = ANYWHERE(rule.pattern);
const INFORMATIONAL_TITLES = new Set(SCOPE_RULES.flatMap((rule) => (rule.titles ?? []).map((title) => title.toLowerCase())));

const rows = [];
let chapter = "";
let section = "";
for (const entry of outline) {
  const title = String(entry.title).trim();
  if (entry.depth === 0) {
    chapter = title;
    section = "";
    continue;
  }
  if (entry.depth === 1) section = title;
  if (chapter === "Contents") continue;

  /*
   * Scope is judged on the printed heading and its chapter. A parent section's "(P6 EPPM Only)" marker is
   * deliberately NOT inherited by its children: inheritance is how a real Engineering page gets quietly
   * dropped from an audit, and §1 forbids that. A child that turns out to be Enterprise-only is excluded
   * later, on its own wording, when it is examined.
   */
  const haystack = `${title} ${chapter}`.toLowerCase();
  const scope = (INFORMATIONAL_TITLES.has(title.toLowerCase()) && SCOPE_RULES[0])
    || SCOPE_RULES.find((rule) => rule.pattern && rule.pattern.test(haystack));
  const hits = byStem.get(stem(title)) ?? [];
  const topicKey = `${stem(title)}|${String(entry.page ?? "").trim()}`;
  const topic = topicByKey.get(topicKey);
  if (topic) matchedTopics.add(topicKey);
  const area = AREAS.find((candidate) => candidate.topics.some((pattern) => pattern.test(title.toLowerCase())));
  let coverage;
  let evidence = "";
  let rollup = "";
  if (topic) {
    coverage = "AUDITED_ROW";
    evidence = `topic:${title}=${topic.verdict} - ${topic.evidence}`
      + (scope ? ` | scope note: ${scope.scope} - ${scope.reason}` : "");
    rollup = topic.verdict === "GAP"
      ? "has blocked or gap rows"
      : topic.verdict === "PARTIAL"
        ? "has partial rows"
        : "all rows clean";
  } else if (hits.length) {
    /* A committed verdict outranks an exclusion: if a matrix row already carries this topic, the ledger says
       so and notes the scope rather than hiding the finding behind a product-boundary rule. */
    coverage = "AUDITED_ROW";
    evidence = hits.map((hit) => `${hit.source}:${hit.id}=${hit.status}`).join(" ")
      + (scope ? ` | scope note: ${scope.scope} - ${scope.reason}` : "");
    rollup = hits.some((hit) => /FAILED|BLOCKED|GAP/.test(hit.status))
      ? "has blocked or gap rows"
      : hits.some((hit) => /PARTIAL|TRIAGE/.test(hit.status))
        ? "has partial rows"
        : "all rows clean";
  } else if (scope) {
    coverage = "OUT_OF_SCOPE";
    evidence = `${scope.scope}: ${scope.reason}`;
  } else if (area) {
    coverage = "AREA_REVIEWED";
    evidence = `area "${area.area}" measured by ` + area.matches.join(" ");
  } else {
    coverage = "NOT_AUDITED";
    evidence = "no committed matrix row names this topic and no spec area matches it";
  }

  rows.push({
    help_chapter: chapter,
    help_section: section,
    help_title: title,
    depth: String(entry.depth),
    printed_page: String(entry.page ?? ""),
    product_scope: scope ? scope.scope : "ENGINEERING",
    coverage,
    audit_evidence: evidence,
    row_status: rollup,
    next_action: scope
      ? "none - excluded, and the reason is recorded in audit_evidence"
      : coverage === "AUDITED_ROW"
        ? rollup === "all rows clean"
          ? "none - the named rows carry the verdict"
          : "close the gap rows listed in audit_evidence (see the parity register)"
        : coverage === "AREA_REVIEWED"
          ? `add a Help-row-level assertion for this topic to the named ${area.area} specs, or list it in the command matrix`
          : "audit this topic: no committed artifact covers it",
  });
}

const counts = rows.reduce((acc, row) => ((acc[row.coverage] = (acc[row.coverage] ?? 0) + 1), acc), {});
for (const key of topicByKey.keys()) {
  if (!matchedTopics.has(key)) {
    const row = topicByKey.get(key);
    throw new Error(`topic verdict "${row.help_title}" p.${row.printed_page} matches no bookmark (title+page); fix the row or remove it`);
  }
}
const scopeCounts = rows.reduce((acc, row) => ((acc[row.product_scope] = (acc[row.product_scope] ?? 0) + 1), acc), {});
const chapters = [...new Set(rows.map((row) => row.help_chapter))];
const perChapter = chapters.map((name) => {
  const subset = rows.filter((row) => row.help_chapter === name);
  const c = subset.reduce((acc, row) => ((acc[row.coverage] = (acc[row.coverage] ?? 0) + 1), acc), {});
  return {
    chapter: name,
    topics: subset.length,
    page: subset[0]?.printed_page ?? "",
    rows: c.AUDITED_ROW ?? 0,
    area: c.AREA_REVIEWED ?? 0,
    out: c.OUT_OF_SCOPE ?? 0,
    open: c.NOT_AUDITED ?? 0,
  };
});

const header = ["help_chapter", "help_section", "help_title", "depth", "printed_page", "product_scope", "coverage", "audit_evidence", "row_status", "next_action"];
const body = [header.join(TAB), ...rows.map((row) => header.map((key) => String(row[key] ?? "").replace(/[\t\n\r]/g, " ")).join(TAB))].join(NL) + NL;

const clean = (value, n = 150) => String(value ?? "").replace(/[\t\n\r|]/g, " ").replace(/ {2,}/g, " ").trim().slice(0, n);
const queue = rows.filter((row) => row.coverage === "NOT_AUDITED" && Number(row.depth) <= 2);

/* One line per exclusion rule, with the pages it removed, so an exclusion can be argued with rather than trusted. */
const exclusions = SCOPE_RULES.map((rule) => {
  const subset = rows.filter((row) => row.coverage === "OUT_OF_SCOPE" && row.audit_evidence === `${rule.scope}: ${rule.reason}`);
  return {
    label: (rule.titles ? `${rule.titles.length} exact titles` : String(rule.pattern)).replace(/\|/g, "\\|"),
    scope: rule.scope,
    reason: rule.reason,
    count: subset.length,
    pages: (() => {
      const pages = [...new Set(subset.map((row) => row.printed_page))];
      return pages.slice(0, 14).join(", ") + (pages.length > 14 ? ` (+${pages.length - 14} more pages)` : "");
    })(),
  };
});
if (exclusions.reduce((sum, rule) => sum + rule.count, 0) !== (counts.OUT_OF_SCOPE ?? 0)) {
  throw new Error("an OUT_OF_SCOPE row is not claimed by exactly one rule; the exclusion report would be wrong");
}

const md = [
  "# CUBI V26 Help coverage ledger - 2026-12-02",
  "",
  `Generated by \`docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs\` from`,
  "`docs/reference/help/engineering-v26/outline.json` (the PDF bookmark tree) joined with the committed audit",
  "artifacts: `help-toolbar-parity.tsv` (139 Chapter 2 toolbar rows), `CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`",
  "(136 keys), `CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.md` (193 right-click rows) and",
  "`CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` (73 behaviour specs).",
  `Explicit procedure verdicts come from \`help-topic-verdicts.tsv\` (${topicRows.length} rows); a row must match one bookmark`,
  "by normalised title and printed page, and names the code/test evidence behind its verdict.",
  "",
  "This is the audit's denominator. Mission section 1 forbids skipping a section because it is hidden, disabled",
  "or hard to test, so every topic in the document is listed here with a coverage class, and the classes that",
  "need work stay visible instead of disappearing into a summary.",
  "",
  "## Coverage classes",
  "",
  "| class | meaning | topics |",
  "| --- | --- | --- |",
  `| AUDITED_ROW | a committed matrix row states this exact Help command and carries its verdict | ${counts.AUDITED_ROW ?? 0} |`,
  `| AREA_REVIEWED | a committed spec measures this area, but no row names this topic | ${counts.AREA_REVIEWED ?? 0} |`,
  `| OUT_OF_SCOPE | the topic belongs to another product surface or is prose; the rule is named per row in \`audit_evidence\` | ${counts.OUT_OF_SCOPE ?? 0} |`,
  `| NOT_AUDITED | nothing committed covers it - this is the remaining audit queue | ${counts.NOT_AUDITED ?? 0} |`,
  "",
  `Total topics: **${rows.length}** across ${chapters.length - 1} chapters (the Contents tree is excluded).`,
  `Topics that need work: **${counts.NOT_AUDITED ?? 0}** at full depth, of which **${queue.length}** are chapter-level or section-level entries listed below.`,
  `Excluded topics by product scope: ENTERPRISE ${scopeCounts.ENTERPRISE ?? 0}, OTHER_PRODUCT ${scopeCounts.OTHER_PRODUCT ?? 0}, INFORMATIONAL ${scopeCounts.INFORMATIONAL ?? 0}; every remaining topic is Engineering scope (${scopeCounts.ENGINEERING ?? 0}).`,
  "",
  "## Per chapter",
  "",
  "| chapter | starts p. | topics | AUDITED_ROW | AREA_REVIEWED | OUT_OF_SCOPE | NOT_AUDITED |",
  "| --- | --- | --- | --- | --- | --- | --- |",
  ...perChapter.map((c) => `| ${clean(c.chapter, 60)} | ${c.page} | ${c.topics} | ${c.rows} | ${c.area} | ${c.out} | ${c.open} |`),
  "",
  "## Exclusions, rule by rule",
  "",
  "An exclusion has to be arguable, so each rule is listed with the printed pages it removed. Nothing is",
  "excluded for being hard to test: a feature only leaves the queue when the Help text itself places it",
  "outside Engineering - an \"(P6 EPPM Only)\" marker, a chapter about publishing to EPPM, a separate installed",
  "product, or a page that is policy/orientation prose. Lines marked \"(P6 Professional Only)\" stay in the queue.",
  "",
  "| scope | rule | why | topics removed | printed pages |",
  "| --- | --- | --- | --- | --- |",
  ...exclusions.map((e) => `| ${e.scope} | \`${e.label.slice(0, 140)}\` | ${clean(e.reason, 190)} | ${e.count} | ${clean(e.pages, 150)} |`),
  "",
  "## Open queue: section-level topics no artifact covers",
  "",
  "Depth 1-2 entries only, so the list is a work plan and not the full TSV; every deeper topic is in",
  "`docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv`.",
  "",
  "| chapter | section | topic | p. | next action |",
  "| --- | --- | --- | --- | --- |",
  ...queue.map((row) => `| ${clean(row.help_chapter, 40)} | ${clean(row.help_section, 44)} | ${clean(row.help_title, 70)} | ${row.printed_page} | ${clean(row.next_action, 90)} |`),
  "",
  "## How a topic earns a class, and what this ledger cannot prove",
  "",
  "- A topic is credited only when a committed row carries the same command wording after normalisation",
  "  (plurals, gerunds, articles and parentheticals removed). Near-miss wording is **not** merged, because a",
  "  false `audited` mark would make an unexamined section look finished, which is the only failure mode this",
  "  document must not have.",
  "- `AREA_REVIEWED` means a spec measured the area; it does not mean every command in the topic was executed.",
  "  The next action says so, and the work is to add the Help-row-level assertion.",
  `- Only ${joinedRows} of the ${sourceRows} committed audit rows name wording that also has its own bookmark in`,
  `  the tree (${unjoinableRows} row carries no command wording after normalisation and cannot join). The three matrices record command`,
  "  wording (\"Dissolve\", \"Zoom In\", \"Resources...\") while the bookmark tree is organised by procedure",
  "  (\"Dissolve an activity\", \"Change the display\"). That is a wording mismatch, not wasted work: the command",
  "  was still executed at runtime, and the ledger credits its chapter through AREA_REVIEWED instead of",
  "  AUDITED_ROW. Raising the exact-row number is a matter of giving the matrices a `help_topic` column that",
  "  carries the bookmark title, which is the next structural step.",
  "- `OUT_OF_SCOPE` is a product-boundary statement, not a judgement that the behaviour is unimportant: it",
  "  follows AGENTS.md, where the P6 EPPM v26 Help governs Enterprise surfaces and the P6 Professional v26",
  "  Help governs Engineering. `product_scope` says which side (ENTERPRISE, OTHER_PRODUCT, INFORMATIONAL) and",
  "  `audit_evidence` names the rule; the rule-by-rule table above lists the printed pages each rule removed.",
  "- A topic is only ever excluded on the wording of its own heading or its chapter. A parent section's",
  "  \"(P6 EPPM Only)\" marker is not inherited by its children, because inheritance is how a real Engineering",
  "  page quietly leaves an audit. Difficulty, a missing CUBI surface, or a command that is currently disabled",
  "  does not remove a row from the queue either - those are findings, and they belong in a matrix with a",
  "  verdict. Where a committed row and an exclusion rule both apply, the row wins and the scope is recorded as",
  "  a note on the verdict.",
  "- Nothing in this file is a verification claim. Verification lives in the rows it points at, and those rows",
  "  carry runtime evidence, not code readings (mission section 7).",
  "",
  "## Reproduce",
  "",
  "```bash",
  "node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check",
  "node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check",
  "```",
  "",
].join(NL);

if (CHECK) {
  const problems = [];
  for (const [path, content] of [[OUT_TSV, body], [OUT_MD, md]]) {
    if (!existsSync(path)) problems.push(`${path} is missing`);
    /* Newline-insensitive: the generator writes LF, and a Windows checkout with core.autocrlf hands the same
       bytes back as CRLF. Comparing raw would report drift that is only an editor artefact. */
    else if (readFileSync(path, "utf8").replace(/\r\n/g, NL) !== content) problems.push(`${path} is not what the Help tree and the committed matrices produce - re-run without --check`);
  }
  if (problems.length) {
    console.error("CHECK FAILED:" + NL + "- " + problems.join(NL + "- "));
    process.exit(1);
  }
  console.log(`coverage ledger matches its inputs: ${rows.length} Help topics.`);
} else {
  writeFileSync(OUT_TSV, body);
  writeFileSync(OUT_MD, md);
  console.log(`wrote ${OUT_TSV} and ${OUT_MD}: ${rows.length} Help topics`);
  for (const [coverage, count] of Object.entries(counts).sort((a, b) => b[1] - a[1])) console.log(`  ${coverage}: ${count}`);
}
