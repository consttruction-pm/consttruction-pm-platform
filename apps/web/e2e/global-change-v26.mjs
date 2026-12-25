#!/usr/bin/env node
/**
 * CB-40 — functional witness for Tools > Global Change, run in a real browser against the real
 * preview server.
 *
 * Help v26 gives this command two dialog boxes and four procedures. The authority this file reads
 * is the corpus, at these coordinates:
 *   pages.txt:32196-32213 + :32242  "Global Change dialog box" (printed pp.80-81 of 187; the block
 *     is split by a printed page break, which is why Export's line sits two pages' text below the
 *     rest) — the box's own controls: Name, Available To, User, Apply Change, New, Delete, Modify,
 *     Copy, Import, Export.
 *   pages.txt:33181-33214 + :33224-33231  "Modify Global Change dialog box" (printed pp.99-100) —
 *     Global Change Name, Select Subject Area, the If section's +/- sign and its Parameter chooser,
 *     the Then rows, and the statement editing controls Cut, Copy, Paste, Add, Arrow keys.
 *   pages.txt:23890-23909  "Rearrange Global change statements" and "Cut, copy, or paste a
 *     statement" — statements run in the order they are presented (:23891) and a pasted statement
 *     is "placed at the bottom of the list" (:23903).
 *   pages.txt:23988-24016  the export/import procedure — Import is "select the file, click Open to
 *     add the specification to the project" (:24013-24016); Export writes a file (:32213).
 *   pages.txt:23922-23941  "Preview Global Change in a report" (printed p.19 of 31; the ToC line at
 *     :997 is what puts it on 19) — the report half: "Click Change. A Global Change Report displays"
 *     (:23936), "Select the rows to apply to your data." (:23937), "click Save to File … The report
 *     saves as an ASCII document." (:23938-23939), and "To accept the changes, click Commit Changes;
 *     to cancel the Global Change …, click Cancel Changes." (:23940-23941).
 *
 * What is witnessed, in order, and why each one is worth a browser:
 *   1-2  the served bundle binds the command, the window reads its own register, and Help's box
 *        captions are painted as captions rather than paraphrases; Export is refused before a
 *        specification is opened;
 *   3    New composes a specification whose field lists come from the served catalogue, and Save
 *        is exactly one POST on the register namespace;
 *   4    Export hands a file to the browser that the CDP download stream really lands on disk, and
 *        that file carries the register's own contract, name, statements and source id;
 *   5    the same file imports back through the file input — the round trip is the assertion: a
 *        second definition, the file's name, the file's statements, a different id, one POST;
 *   6    a foreign file is refused in the browser and costs no request at all;
 *   7    Cut, a tab switch, Paste: the clipboard is the window's state and not its markup, and the
 *        pasted statement lands at the bottom of the order the server stores;
 *   8    the If +/- hides a statement's rows without renumbering the statements, and survives the
 *        same repaint;
 *   9    Available To → another user paints Help's `User:` cell from the directory, reads it once,
 *        and stores the id it names;
 *   10   Apply Change plans and previews the saved specification and does not apply it; the per-step
 *        Apply then commits exactly the previewed statement (Help's step 7 accept half,
 *        pages.txt:23762-23763). The cancel half is a recorded divergence, not a claim: an applied
 *        statement posts an immutable run and the window offers no revert (:23763 promises it).
 *   11   the list is the server's, not the client's memory: rename, close, reopen;
 *   12   Delete goes through the window and the row leaves the register;
 *   13   the same flow under Persian;
 *   14   a reader's window paints Help's box with no write path, and agrees with the HTTP status
 *        its own read measured;
 *   15   Help's Then row for Replace carries two operands, and both survive the register;
 *   16   the report is a row selection: untick a row, and Commit Changes writes only the ticked one
 *        while the unticked row keeps its value and its revision (:23937);
 *   17   Save to File lands a real ASCII document that carries the tick state of every row
 *        (:23938-23939), witnessed from the bytes on disk;
 *   18   Cancel Changes drops the report and costs no run at all (:23940-23941).
 *
 * Two things this file deliberately does not pretend to prove, both stated in the window itself and
 * asserted here rather than commented: the engine has no evaluator in v1, there is no Else branch and
 * there are no functions. Scenario 3 reads them off the DOM - two from the paragraph
 * `renderNotSupported()` paints and the subject ceiling from the subject-gap paragraph, whose two Help
 * names come from the served catalogue - because a register that claims parity without them is a drift
 * the owner has to be able to see.
 *
 * The third ceiling this file used to assert, "apply is all-or-nothing", is closed: CB-68 implemented
 * :23937, so apply now takes the rows the report ticks. The claim is deliberately *not* dropped
 * silently in favour of a passing matrix - the paragraph that used to state it is asserted free of the
 * sentence in both locales (scenario 3), scenario 16 witnesses the selection against the stored row,
 * `src/construction_pm/global_change_definition_api.py` cannot re-add the catalogue key without a red
 * test, and the engine's transactional guarantee (a commit is all-or-nothing *inside its own
 * transaction*, whether it writes one row or twenty) stays where it belongs, in
 * `tests/test_global_change_api.py` and `tests/integration/test_postgres_global_change_live.py`.
 *
 * The export save branch is witnessed on the anchor path. Chrome's File System Access picker has no
 * CDP interception, so if `showSaveFilePicker` exists it is neutralised before the click and the
 * fact is recorded in the report as `exportPickerNeutralised`. The picker branch is covered by
 * `src/workspace-global-changes.test.ts` ("CB-40 Export is offered to a viewer and issues no request"),
 * and both branches write the same `specificationFile()` bytes. Scenario 17 neutralises the realm itself,
 * before its own press, and records the drop as `pickerDrop`/`pickerRealm`: run 51738696916 showed that
 * the neutrality does not carry across the reader's login redirect in scenario 14, which returns Chrome's
 * prototype method to the document, so an un-neutralised press there took the product's correct declined-
 * picker sentence instead of a download. With the realm dropped the ASCII bytes are read off the download
 * directory rather than from an in-page capture, and the picker branch of the same handler is covered by
 * `src/workspace-global-changes.test.ts` ("CB-68 Save to File hands the report over and stamps which
 * branch wrote it").
 *
 * The two report-toolbar presses (scenario 17's Save to File, scenario 18's Cancel Changes) go through
 * `clickVisible`, not `press`, because `press` cannot tell a clickable button from a clipped one:
 * `realClick` dispatches at the element's own rect without scrolling, and the dialog is held to
 * `max-height:80vh` (public/styles.css:3775), so the toolbar that paints under a plan table plus a preview
 * table can sit below that box. Run 51740376448 found scenario 18's press enabled, unclicked and silent. The
 * geometry proof is recorded as `saveProof`/`cancelProof`, and scenario 18's guard is now the measured
 * absence of the control its report owns - `guard: "cancel_control_drops_with_the_report"` - because the
 * refusal sentence behind that button has no pointer path in a served window.
 *
 * Prerequisites, both measured before this file can be trusted: `npm run build` in apps/web
 * (startManagedRuntime serves apps/dist; a stale bundle shows as scenario 1 failing with an explicit
 * message, never as a silent pass) and a free-RAM window, since this harness runs a server plus a
 * browser. It is deliberately not run while CB-37's single RAM gate is armed, and never together with
 * another suite.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<sha> CUBI_EVIDENCE_DATE=cb40 node e2e/global-change-v26.mjs
 *   (set CUBI_PREVIEW_URL to attach to an already-running preview instead)
 */
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  pinWorkspaceLanguage,
  startManagedRuntime,
  waitForHttp,
} from "./preview-e2e.mjs";

const PROJECT = "preview-rps-01";
const COMMAND = "tools.global-change";
const CONTRACT = "p6-global-change-definitions.v1";
const repoRoot = join(import.meta.dirname, "..", "..", "..");
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "cb40";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "global-change-v26");
const evidenceDir = join(repoRoot, "docs", "workspace", "evidence", `global-change-v26-${evidenceDate}`);
const downloadDir = join(outDir, "downloads");
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });
mkdirSync(downloadDir, { recursive: true });

const REGISTER = `/api/projects/${encodeURIComponent(PROJECT)}/p6/global-change-definitions`;
const ENGINE = `/api/projects/${encodeURIComponent(PROJECT)}/p6/global-changes`;
const P6 = `/api/projects/${encodeURIComponent(PROJECT)}/p6`;

// Help's box captions, verbatim from the corpus lines cited in the header. cb40-parity-inventory.mjs
// enforces the same strings against the module's say() calls; this file enforces them against what the
// browser actually painted. The Modify dialog's own words are asserted where the editor is open.
const BOX_CAPTIONS = ["New", "Apply Change", "Import", "Export", "Refresh"];
// The v1 ceilings sit on two nodes. renderNotSupported() paints the paragraph from the served
// catalogue's gap keys (workspace-global-changes.ts:1246-1258; the two markers below are the sentences
// at :1248 and :1250). The subject-area ceiling is the paragraph at :1200, which names the Help-only
// subject areas and states that the v1 engine evaluates activities only. The phrase
// "no evaluator in v1" is a label an OPTION would carry if the register ever offered a subject
// the engine cannot evaluate; the served catalogue offers activities only (global_change_definition_api.py:
// SUPPORTED_SUBJECTS), so that branch cannot paint today - CI run 50188082455 proved it, and
// asserting it as the ceiling would have been a claim about dead markup rather than the window.
const CEILING_NOTE_MARKERS = ["no Else branch", "no functions"];
const CEILING_OPTION_MARKER = "no evaluator in v1";
const CEILING_SUBJECT_MARKER = "evaluates activities only";
const CEILING_MARKERS = [CEILING_SUBJECT_MARKER, ...CEILING_NOTE_MARKERS];
// The Persian half of each ceiling sentence, verbatim from workspace-global-changes.ts:1248/:1250.
const FA_CEILING_MARKERS = ["بدون شاخهٔ Else", "بدون تابع"];
// CB-68 closed the third ceiling this file used to pin - apply now takes the rows Help p.19 step 5
// selects (pages.txt:23937) - so the retired sentence is asserted *absent* in both locales rather than
// simply forgotten: a register that reclaims the ceiling goes red here instead of quietly narrowing the
// claim. The word survives in the python suite because it names a different guarantee there: a commit
// is transactional, whether it writes one row or twenty (tests/test_global_change_api.py:642).
const RETIRED_CEILING_MARKER = "all-or-nothing";
const RETIRED_CEILING_MARKER_FA = "همه‌یاهیچ";
// The statement the fixture composes: activity_id is Help's own filter example, and duration_value /
// percent_complete are the two assignment fields the line 3 register witness drove over HTTP.
const TARGET_FIELD = "activity_id";
const FIRST_ASSIGN = "duration_value";
const SECOND_ASSIGN = "percent_complete";

const stamp = new Date().toISOString().replace(/[-:TZ.]/g, "").slice(0, 12).toUpperCase();
const NAME = `E2E GC ${stamp}`;
// CB-66c's fixture: the pair row is composed on a text field, because KIND_TEXT is the only kind whose
// assignment operators include replace_text (src/construction_pm/global_change_api.py:78-80, :109). The two
// operands are deliberately unlike each other, so a run cannot pass by reading one cell twice.
const PAIR_FIELD = "short_name";
const PAIR_NAME = `E2E GC pair ${stamp}`;
const PAIR_FIND = "Pump";
const PAIR_PUT = "Pmp";
// CB-68's fixture: one statement that matches two activities, so the report paints a table where a row
// can be unticked. "any" plus two activity_id equals conditions is the cheapest composition that does
// it - both rows are real, and the unticked one is the whole proof (pages.txt:23937).
const SEL_NAME = `E2E GC sel ${stamp}`;
const GLOBAL_CHANGE_REPORT_SUFFIX = ".txt";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiWrites = [];
// The browser's own account of every download attempt, independent of the file-system listing. The local
// control shows these events reach the page-target socket under headless=new, which is what makes a silent
// Export distinguishable from a download that rewrote the previous run's name.
const downloadEvents = [];
const apiReads = [];
const scenarios = [];
const screenshots = [];
const screenshotDigests = {};
let appsWebStatusAtCapture = [];

const log = (message) => process.stdout.write(`${message}\n`);
function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}
function record(id, name, status, details = {}) {
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}
/** Fail fast: a red scenario stops the run so its cause is not buried under cascades. */
async function scenario(id, name, body) {
  log(`[${id}] ${name}`);
  try {
    const details = await body();
    record(id, name, "pass", details ?? {});
  } catch (error) {
    record(id, name, "fail", { error: error instanceof Error ? error.message : String(error) });
    throw error;
  }
}
function appsWebWorktreeStatus() {
  return execFileSync("git", ["status", "--porcelain", "--", "apps/web"], { cwd: repoRoot })
    .toString()
    .split(/\r?\n/)
    .filter(Boolean);
}

const DIALOG = "dialog[data-gchange-dialog]";
const selector = () => DIALOG;

/** Runs in the page so the request carries the preview session, like every sibling harness. */
async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json" },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    const text = await response.text();
    let parsed = null;
    try { parsed = JSON.parse(text); } catch { parsed = text.slice(0, 200); }
    return { status: response.status, body: parsed };
  })()`, { awaitPromise: true });
}

/** The register as the server holds it — the second opinion, never the source of an assertion. */
async function serverList(page) {
  const result = await api(page, "GET", REGISTER);
  assert(result.status === 200, `register read -> ${JSON.stringify(result).slice(0, 200)}`);
  assert(Array.isArray(result.body?.definitions), `register list shape -> ${JSON.stringify(result.body).slice(0, 200)}`);
  return result.body.definitions;
}
async function serverDefinition(page, id) {
  const result = await api(page, "GET", `${REGISTER}/${encodeURIComponent(id)}`);
  assert(result.status === 200, `definition read ${id} -> ${JSON.stringify(result).slice(0, 200)}`);
  return result.body;
}
/** The catalogue the editor's field lists are built from. */
async function serverCatalogue(page) {
  const result = await api(page, "GET", `${REGISTER}/catalogue`);
  assert(result.status === 200, `catalogue read -> ${JSON.stringify(result).slice(0, 200)}`);
  return result.body;
}

/** Statements flattened to the triples the wire document and the register both agree on. */
function statementTriples(definition) {
  return (definition?.statements ?? [])
    .slice()
    .sort((left, right) => (left.position ?? 0) - (right.position ?? 0))
    .map((statement) => ({
      // A GET /{id} document and an exported specification both carry the wire shape - filter.match,
      // filter.conditions and action.assignments - which is what scenario 4 reads at :789-790; the flat
      // keys belong to the editor draft. Run 50199247395 flattened the wire document with the draft keys
      // and so reported the register as storing nothing, while the digest it printed was the digest of the
      // statement the window had posted. Both shapes are read here so the helper works on either source.
      match: statement.filter?.match ?? statement.match,
      conditions: (statement.filter?.conditions ?? statement.conditions ?? []).map((row) => `${row.field} ${row.operator} ${row.value ?? ""}`),
      // CB-66c: `replace_text` carries a pair where every other operator carries a scalar
      // (apps/web/src/global-change-contract.ts:307-318, src/construction_pm/global_change_api.py:351-364), so
      // the row's text names both operands. A run that stored the pair as a stringified object or dropped the
      // second half reads differently here rather than passing on a loose match.
      assignments: (statement.action?.assignments ?? statement.assignments ?? []).map((row) => {
        const operand = row.value;
        const text = operand && typeof operand === "object" && !Array.isArray(operand)
          ? `${operand.find ?? ""}=>${operand.replace ?? ""}`
          : String(operand ?? "");
        return `${row.field} ${row.operator} ${text}`;
      }),
      digest: statement.digest ?? null,
    }));
}
const triplesKey = (rows) => JSON.stringify(rows.map(({ digest, ...rest }) => rest));

/**
 * Everything asserted below is read off the painted window; the HTTP layer is only ever the second
 * opinion. Field names come from the shipped markup's own data-* hooks.
 */
async function probe(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return { present: false, open: false };
    if (!dialog.open) return { present: true, open: false };
    const body = dialog.querySelector("[data-gchange-body]");
    const text = (el) => (el ? (el.textContent || "").replace(/\\s+/g, " ").trim() : null);
    const pick = (sel) => dialog.querySelector(sel);
    const list = (sel) => [...dialog.querySelectorAll(sel)];
    const buttons = {};
    for (const el of list("[data-gchange-action]")) {
      const key = el.dataset.gchangeAction + (el.dataset.index === undefined ? "" : ":" + el.dataset.index);
      buttons[key] = { label: text(el), disabled: Boolean(el.disabled) };
    }
    const toolbar = pick("[data-gchange-export-mode]");
    const notice = pick("[data-gchange-notice]");
    const field = (name) => dialog.querySelector('[data-gchange-field="' + name + '"]');
    return {
      present: true,
      open: true,
      dir: dialog.getAttribute("dir") ?? "",
      tab: body?.dataset.gchangeActiveTab ?? null,
      canWrite: body?.dataset.canWrite ?? null,
      definitionId: body?.dataset.definitionId ?? "",
      revision: body?.dataset.revision ?? "",
      exportMode: toolbar ? (toolbar.dataset.gchangeExportMode ?? null) : null,
      toolbarLabels: toolbar ? [...toolbar.querySelectorAll("button")].map((b) => text(b)) : [],
      captions: list("button").map((b) => text(b)).filter(Boolean),
      labels: list("label").map((l) => ((l.firstChild?.textContent ?? l.textContent) || "").replace(/\\s+/g, " ").trim()),
      ceilings: text(pick("[data-gchange-not-supported]")),
      subjectOptions: list('[data-gchange-field=\"subject\"] option').map((option) => text(option)),
      subjectGap: text(pick("[data-gchange-subject-gap]")),
      emptyNote: text(pick("[data-gchange-no-statements]")),
      notice: { text: text(notice), state: notice?.dataset.state ?? null },
      pageSize: text(pick("[data-gchange-page-size]")),
      headers: list("[data-gchange-list] thead th").map((th) => text(th)),
      list: list("tr[data-gchange-definition-row]").map((row) => ({
        id: row.dataset.definitionId,
        name: text(row.querySelector("td:nth-child(2) strong")),
        statements: text(row.querySelector("td:nth-child(4)")),
        revision: row.dataset.revision,
      })),
      listEmpty: text(pick("[data-gchange-list-empty]")),
      tabs: list("[data-gchange-tab]").map((tab) => tab.dataset.gchangeTab),
      activeTab: pick("[data-gchange-active-tab]")?.dataset.gchangeActiveTab ?? body?.dataset.gchangeActiveTab ?? null,
      editorHead: {
        nameLabel: text(field("name")?.closest("label")?.firstChild),
        nameValue: field("name")?.value ?? null,
        subjectValue: field("subject")?.value ?? null,
        availableValue: field("available_to")?.value ?? null,
        userLabel: text(dialog.querySelector('[data-gchange-field="shared_with"]')?.closest("label")?.firstChild),
        userType: dialog.querySelector('[data-gchange-field="shared_with"]')?.tagName ?? null,
        userCount: dialog.querySelector("[data-gchange-user-count]")?.dataset.gchangeUserCount ?? null,
        userReason: text(pick("[data-gchange-user-reason]")),
      },
      clipboard: pick("[data-gchange-editor-actions]")?.dataset.gchangeClipboard ?? null,
      statements: list("[data-gchange-statement]").map((el) => ({
        index: el.dataset.gchangeStatement,
        collapsed: el.dataset.gchangeCollapsed ?? null,
        expanded: el.querySelector("[data-gchange-action='collapse-statement']")?.getAttribute("aria-expanded") ?? null,
        rowsHidden: text(el.querySelector("[data-gchange-rows-hidden]")),
        parameter: el.querySelector('[data-gchange-action="match"]')?.value ?? null,
        conditions: [...el.querySelectorAll("[data-gchange-condition-row]")].map((row) => ({
          position: row.dataset.position,
          field: row.querySelector('[data-gchange-cell="condition-field"]')?.value ?? null,
          operator: row.querySelector('[data-gchange-cell="condition-operator"]')?.value ?? null,
          value: row.querySelector('[data-gchange-cell="condition-value"]')?.value ?? null,
        })),
        assignments: [...el.querySelectorAll("[data-gchange-assignment-row]")].map((row) => ({
          position: row.dataset.position,
          field: row.querySelector('[data-gchange-cell="assignment-field"]')?.value ?? null,
          operator: row.querySelector('[data-gchange-cell="assignment-operator"]')?.value ?? null,
          value: row.querySelector('[data-gchange-cell="assignment-value"]')?.value ?? null,
          // CB-66c: the second operand Help states for Replace (pages.txt:33196-33197, named at
          // :34505-34507). "cells" is the row's own cell order, so "two operands" is read off the painted
          // row rather than inferred from a value that happens to be non-empty. No backtick may appear
          // between these lines: this object literal is the body of a page.evaluate template.
          replace: row.querySelector('[data-gchange-cell="assignment-replace"]')?.value ?? null,
          cells: [...row.querySelectorAll("[data-gchange-cell]")].map((cell) => ({
            cell: cell.dataset.gchangeCell,
            tag: cell.tagName.toLowerCase(),
            label: cell.getAttribute("aria-label") ?? ((cell.closest("label")?.textContent ?? "").replace(/\\s+/g, " ").trim() || null),
          })),
        })),
      })),
      planSteps: list("[data-gchange-step]").map((row) => ({
        position: row.dataset.gchangeStep,
        state: row.dataset.state,
        cells: [...row.children].map((cell) => text(cell)),
      })),
      planHead: text(pick("[data-gchange-plan-head]")),
      driveWarning: text(pick("[data-gchange-drive-warning]")),
      previewRows: list("[data-gchange-preview-row]").map((row) => row.dataset.activityId),
      previewCaption: text(pick("[data-gchange-preview-table] caption")),
      previewEmpty: text(pick("[data-gchange-preview-empty]")),
      // CB-68: Help's step 5 is a tick state, so the report is read as ticks rather than as ids. The
      // checkbox is the control the operator actually presses, so its painted checked state is witnessed
      // beside the row's data-gchange-row-selected stamp - a Set that disagreed with the box shows here.
      // (No backtick may appear between these lines: this object literal is a page.evaluate template.)
      previewTick: list("[data-gchange-preview-row]").map((row) => {
        const box = row.querySelector('[data-gchange-action="select-row"]');
        return {
          id: row.dataset.activityId ?? null,
          revision: row.dataset.recordRevision ?? null,
          selected: row.dataset.gchangeRowSelected === "yes",
          box: box ? { checked: Boolean(box.checked), disabled: Boolean(box.disabled), label: (box.getAttribute("aria-label") || "").replace(/\\s+/g, " ").trim() } : null,
        };
      }),
      previewShown: pick("[data-gchange-preview-shown]")?.dataset.gchangePreviewShown ?? null,
      previewTotal: pick("[data-gchange-preview-shown]")?.dataset.gchangePreviewRows ?? null,
      selectAll: (() => {
        const box = pick('[data-gchange-action="select-all"]');
        return box ? { checked: Boolean(box.checked), label: (box.getAttribute("aria-label") || "").replace(/\\s+/g, " ").trim() } : null;
      })(),
      reportBar: (() => {
        const bar = pick("[data-gchange-report-toolbar]");
        if (!bar) return null;
        return {
          mode: bar.dataset.gchangeReportMode ?? null,
          count: text(bar.querySelector("[data-gchange-report-count]")),
          buttons: [...bar.querySelectorAll("button")].map((b) => ({
            action: b.dataset.gchangeAction ?? null,
            caption: text(b),
            disabled: Boolean(b.disabled),
            title: (b.getAttribute("title") || "").replace(/\\s+/g, " ").trim(),
          })),
        };
      })(),
      applySteps: list("[data-gchange-step]").map((row) => {
        const button = row.querySelector('[data-gchange-action="apply-step"]');
        return { position: row.dataset.gchangeStep, state: row.dataset.state, caption: button ? (button.textContent || "").trim() : null, disabled: button ? Boolean(button.disabled) : null };
      }),
      runRows: list("[data-gchange-run-row]").map((row) => ({ id: row.dataset.runId ?? null, status: row.dataset.status ?? null, cells: [...row.children].map((cell) => text(cell)) })),
      runEntries: list("[data-gchange-run-entry]").map((row) => row.dataset.activityId ?? null),
      runs: list("[data-gchange-run-row]").map((row) => text(row)),
      fileInput: Boolean(pick("input[data-gchange-import-file]")),
    };
  })()`);
}

async function settle(page, check = () => true, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await probe(page);
    if (last.open && check(last)) return last;
    await sleep(120);
  }
  throw new Error(`SETTLE_TIMEOUT: ${JSON.stringify(last).slice(0, 700)}`);
}

/** Non-throwing counterpart to settle(): returns the first probe that satisfies check, or the last probe when
 *  the budget expires. Used where the scenario can say more about a miss than SETTLE_TIMEOUT could - a
 *  preview the engine refused and a preview still on the wire are the same timeout, but not the same
 *  sentence once the placeholder's own text and the drive's step states are quoted. */
async function pollUntil(page, check, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await probe(page);
    if (last.open && check(last)) return last;
    await sleep(120);
  }
  return last;
}

/** Opens the register the way a click on its Tools entry does. */
async function openWindow(page) {
  const route = await page.evaluate(`(() => {
    const visible = (el) => el && el.getClientRects().length > 0;
    const bound = [...document.querySelectorAll("[data-desktop-command]")].filter((el) => el.dataset.desktopCommand === ${JSON.stringify(COMMAND)});
    const rail = bound.find((el) => el.matches("[data-tool-rail-button]") && visible(el));
    const shown = bound.find((el) => visible(el));
    const target = rail ?? shown ?? bound[0];
    if (!target) return "no element bound to the command";
    if (target.hasAttribute("disabled") || target.getAttribute("aria-disabled") === "true") return "bound element is disabled";
    target.click();
    return rail ? "rail" : shown ? "visible menu item" : "menu item";
  })()`);
  assert(!route.startsWith("no ") && !route.startsWith("bound"),
    `${COMMAND}: ${route} — a stale apps/dist bundle shows exactly this face; run npm run build in apps/web`);
  await page.waitForSelector(`${DIALOG}[open]`, "global change window open", 15000);
  return route;
}

async function closeWindow(page) {
  await page.evaluate(`(() => { document.querySelector(${JSON.stringify(DIALOG)})?.close(); return true; })()`);
  await sleep(200);
}

/** Presses one of the window's own action buttons; refuses to press a disabled one silently. */
async function press(page, action, index = null) {
  const target = `[data-gchange-action="${action}"]${index === null ? "" : `[data-index="${index}"]`}`;
  const live = await page.evaluate(`(() => {
    const b = document.querySelector(${JSON.stringify(`${DIALOG} ${target}`)});
    if (!b) return "missing";
    if (b.disabled) return "disabled";
    return "live";
  })()`);
  assert(live === "live", `the ${action} control is ${live}`);
  await page.realClick(`${DIALOG} ${target}`);
  await sleep(260);
}

/**
 * Scrolls a control into the view of the dialog that owns it, proves the browser would hit that control at
 * the point it clicks, and only then sends the native pointer events. realClick alone is not enough on the
 * Run Plan tab: witness run 50222351904 found the Apply button live in the DOM but painted outside the
 * dialog's visible box (the plan table scrolls both ways), so the click landed on whatever was drawn there,
 * the register never saw a request, and the scenario died as a bare SETTLE_TIMEOUT with no write to explain
 * it. Returning the measurement puts that evidence in the artifact instead of in a guess.
 */
async function clickVisible(page, selector) {
  const proof = await page.evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return { hit: "missing", rect: null, viewport: [window.innerWidth, window.innerHeight] };
    el.scrollIntoView({ block: "center", inline: "center" });
    const rect = el.getBoundingClientRect();
    const x = rect.left + rect.width / 2;
    const y = rect.top + rect.height / 2;
    const top = document.elementFromPoint(x, y);
    const named = top && top.getAttribute
      ? (top.getAttribute("data-gchange-action") || top.getAttribute("class") || top.tagName)
      : (top ? top.tagName : "none");
    return {
      hit: top === el || el.contains(top) ? "self" : String(named).slice(0, 60),
      rect: [Math.round(rect.left), Math.round(rect.top), Math.round(rect.width), Math.round(rect.height)],
      viewport: [window.innerWidth, window.innerHeight],
      disabled: Boolean(el.disabled),
    };
  })()`);
  assert(proof.hit === "self",
    `the click point over ${JSON.stringify(selector)} resolves to ${JSON.stringify(proof.hit)} at ${JSON.stringify(proof.rect)} of viewport ${JSON.stringify(proof.viewport)}`);
  await page.realClick(selector);
  await sleep(260);
  return proof;
}

async function switchTab(page, tab) {
  await page.evaluate(`(() => { document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-tab="${tab}"]`)}).click(); return true; })()`);
  await sleep(260);
  const state = await probe(page);
  assert(state.tab === tab, `the ${tab} tab did not become the active tab (painted ${state.tab})`);
}

async function typeField(page, name, value) {
  const typed = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-field="${name}"]`)});
    if (!input) return "missing";
    if (input.disabled) return "disabled";
    input.focus();
    input.value = ${JSON.stringify(String(value))};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return input.value === ${JSON.stringify(String(value))} ? "ok" : "rejected";
  })()`);
  assert(typed === "ok", `typing into ${name} produced ${typed}`);
  await sleep(180);
}

/**
 * Sets one editor cell. The selects are repaint-scoped, so the element is re-queried and the value
 * read back from the painted DOM rather than trusted from the call.
 */
async function setCell(page, kind, index, position, column, value) {
  const setter = kind === "assignment" ? "assignment" : "condition";
  const applied = await page.evaluate(`(() => {
    const row = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-${setter}-row][data-index="${index}"][data-position="${position}"]`)});
    if (!row) return "no row";
    const cell = row.querySelector('[data-gchange-cell="${setter}-${column}"]');
    if (!cell) return "no cell";
    if (cell.disabled) return "disabled";
    cell.value = ${JSON.stringify(String(value))};
    if (cell.value !== ${JSON.stringify(String(value))}) return "rejected:" + cell.value;
    cell.dispatchEvent(new Event("input", { bubbles: true }));
    cell.dispatchEvent(new Event("change", { bubbles: true }));
    return "ok";
  })()`);
  assert(applied === "ok", `setting ${setter} ${index}/${position} ${column} to ${value} -> ${applied}`);
  await sleep(200);
}

/** The option values one cell's select really offers, so a catalogue claim can be checked. */
async function cellOptions(page, kind, index, position, column) {
  const setter = kind === "assignment" ? "assignment" : "condition";
  return page.evaluate(`(() => {
    const row = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-${setter}-row][data-index="${index}"][data-position="${position}"]`)});
    const cell = row?.querySelector('[data-gchange-cell="${setter}-${column}"]');
    if (!cell) return null;
    return [...cell.options].map((option) => option.value).filter(Boolean);
  })()`);
}

/**
 * Help's Parameter chooser (pages.txt:33191) is the statement's own select, and the Any half of it is
 * what CB-68's fixture needs: one statement that matches two activities. It is set the same way a cell
 * is - value, then the event the window's delegated change handler listens for - and the read-back is
 * the probe's `statements[].parameter`, not this argument.
 */
async function setMatch(page, index, value) {
  const applied = await page.evaluate(`(() => {
    const select = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-action="match"][data-index="${index}"]`)});
    if (!select) return "no select";
    if (![...select.options].some((option) => option.value === ${JSON.stringify(String(value))})) return "no option";
    select.value = ${JSON.stringify(String(value))};
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return "ok";
  })()`);
  assert(applied === "ok", `setting statement ${index}'s Parameter to ${value} -> ${applied}`);
  await sleep(200);
}

/** The tick control of one report row, addressed by the activity it names rather than by its position. */
const rowTickSelector = (activityId) =>
  `${DIALOG} [data-gchange-preview-row][data-activity-id="${activityId}"] input[data-gchange-action="select-row"]`;

function downloadFiles(extension = ".cubi-gchange.json") {
  if (!existsSync(downloadDir)) return [];
  return readdirSync(downloadDir).filter((name) => name.endsWith(extension));
}

/** The CB-68 counterpart: the report's own landings, which are named .txt by reportFileName(). */
function reportFiles() {
  return downloadFiles(GLOBAL_CHANGE_REPORT_SUFFIX);
}

/**
 * A download is a file-system event, and the register names its file after the specification
 * ("<name>.cubi-gchange.json"), so exporting the same specification twice rewrites the same path. Counting
 * files cannot see that; witness run 50237548087 timed out on a download that had landed, with the file
 * named in its own error line. Count and newest mtime together see a new file and an overwrite.
 */
function downloadState(list = downloadFiles) {
  const files = list();
  let newest = 0;
  let bytes = 0;
  let newestName = "";
  for (const name of files) {
    try {
      const st = statSync(join(downloadDir, name));
      if (st.mtimeMs > newest) { newest = st.mtimeMs; bytes = st.size; newestName = name; }
    } catch {
      // A file that vanished between readdir and stat is a download in flight, not a landed one.
    }
  }
  // `newestName` is the file whose mtime and size are returned: readdir order is not freshness order, and a
  // wait that named one file while measuring another could hand a caller a mismatched pair.
  // events/lastGuid join the listing so a wait can tell "nothing happened" from "the same path was
  // rewritten": the guid is the browser's identity for the transfer, not the file's.
  return { count: files.length, newest, bytes, newestName, files, events: downloadEvents.length, lastGuid: downloadEvents.length ? String(downloadEvents[downloadEvents.length - 1].guid ?? "") : "none" };
}

/**
 * Waits for the export the caller is about to press. `previous` must be downloadState() taken
 * BEFORE the press: a baseline captured after the click already contains the file it is waiting for, and
 * witness run 50240819506 spent 20000ms proving that from a default argument.
 */
// `label` names the scenario whose wait timed out and changes no acceptance rule. It exists because run
// 50248029723 could not be attributed from its own error line, and the local control shows a file listing
// alone is not enough to say why nothing moved.
async function awaitDownload(page, previous, timeoutMs = 20000, label = "?", list = downloadFiles) {
  if (!previous || typeof previous.count !== "number" || typeof previous.newest !== "number") {
    throw new Error("BAD_CALL: awaitDownload needs downloadState() captured before the export is pressed");
  }
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const now = downloadState(list);
    if (now.count > previous.count) return { name: now.newestName || now.files[now.files.length - 1], overwrote: false, bytes: now.bytes, mtime: now.newest };
    if (now.count === previous.count && now.newest > previous.newest) {
      return { name: now.newestName || now.files[now.files.length - 1], overwrote: true, bytes: now.bytes, mtime: now.newest };
    }
    if (Date.now() >= deadline) {
      // The original prefix is kept verbatim, then three observations are added that separate a dead press
      // from a save-picker that swallowed it: the CDP download events, the painted state after the press,
      // and whether a picker exists in this page at all. Each probe is wrapped so a broken observer reports
      // its own failure instead of masking the timeout it exists to explain.
      const safe = async (fn) => {
        try { return await fn(); }
        catch (err) { return "OBSERVER_ERROR:" + String(err && err.message || err).replace(/\s+/g, " ").slice(0, 70); }
      };
      const painted = await safe(async () => probe(page));
      const link = await safe(() => page.evaluate(`(() => {
        const a = document.querySelector("[data-gchange-export-link]");
        if (!a) return "absent";
        const r = a.getBoundingClientRect();
        return JSON.stringify({ live: Boolean(a.isConnected && r.width > 0), href: String(a.getAttribute("href") ?? "").slice(0, 20) });
      })()`));
      // An arrow function evaluates to a function object, which the CDP layer cannot return by value; the
      // IIFE form is what the rest of this harness uses for exactly that reason.
      const picker = await safe(() => page.evaluate("(() => typeof globalThis.showSaveFilePicker)()"));
      const ptrace = await safe(() => readPickerTrace(page));
      const recent = downloadEvents.slice(-6).map((e) => `${e.method}:${e.suggestedFilename || e.state || ""}`).join(",") || "none";
      const writes = apiWrites.slice(-3).map((e) => `${e.method} ${e.url.split("/").slice(3).join("/")}`).join(" | ") || "none";
      throw new Error(`SETTLE_TIMEOUT: no downloaded file landed after ${timeoutMs}ms (found ${now.files.join(", ") || "none"}`
        + ` count ${now.count}, newest mtime ${now.newest ? new Date(now.newest).toISOString() : "none"})`
        + ` [${label} events=${now.events} new_events=${now.events - (typeof previous.events === "number" ? previous.events : 0)} recent=${recent} last_guid=${now.lastGuid}`
        + ` painted=${typeof painted === "string" ? painted : JSON.stringify({ tab: painted?.tab ?? "?", canWrite: painted?.canWrite ?? "?", exportMode: painted?.exportMode ?? "?", notice: String(painted?.notice?.text ?? "").replace(/\s+/g, " ").slice(0, 60) })}`
        + ` export_link=${link} picker_type=${picker} picker_trace=${JSON.stringify(ptrace).slice(0, 260)} recent_writes=${writes}]`);
    }
    await sleep(200);
  }
}

/**
 * A page-side observer for showSaveFilePicker. The product prefers the File System Access picker and only
 * falls through to an anchor download when the rejection is NOT an AbortError
 * (workspace-global-changes.ts:1863-1882), so which branch a session takes is a property of the browser at
 * that instant: run 50261220183 showed the planner's Export landing through the anchor and the reader's
 * Export taking the cancel branch ("Export cancelled; nothing was written.", exportMode still empty).
 * The wrapper re-throws unchanged, so it records the rejection name instead of choosing the branch.
 */
async function tracePicker(page) {
  return page.evaluate(`(() => {
    if (typeof globalThis.showSaveFilePicker !== "function") return "absent";
    if (globalThis.__pickerTraceWrapped === "v14") return "already";
    globalThis.__pickerTrace = globalThis.__pickerTrace ?? [];
    globalThis.__pickerTraceWrapped = "v14";
    const original = globalThis.showSaveFilePicker;
    globalThis.showSaveFilePicker = function (options) {
      const suggestedName = (options && options.suggestedName) || "";
      return original.apply(this, arguments).then(
        (handle) => { globalThis.__pickerTrace.push({ at: Date.now(), outcome: "resolved", suggestedName }); return handle; },
        (error) => {
          globalThis.__pickerTrace.push({ at: Date.now(), outcome: "rejected", suggestedName,
            name: String((error && error.name) || "?"), message: String((error && error.message) || "").replace(/\\s+/g, " ").slice(0, 70) });
          throw error;
        });
    };
    return "wrapped";
  })()`);
}

/** The last picker outcomes this document recorded, or an unparsed marker rather than a silence. */
async function readPickerTrace(page) {
  const raw = await page.evaluate("(() => JSON.stringify((globalThis.__pickerTrace ?? []).slice(-4)))()");
  try { return JSON.parse(raw); }
  catch { return [{ unparsed: String(raw).replace(/\s+/g, " ").slice(0, 120) }]; }
}

/**
 * What this document's realm actually offers for saving a file. Run 50265979718 proved the two sessions
 * differ inside one Chrome: scenario 4's planner page reported typeof showSaveFilePicker as "undefined" and
 * landed through the anchor, while scenario 14's reader page after the login redirect reported "function"
 * and took the product's AbortError cancel branch (workspace-global-changes.ts:1862-1882). The branch a
 * session may take is a property of the realm, so the realm is recorded rather than assumed.
 */
async function pickerEnv(page) {
  const raw = await page.evaluate(`(() => JSON.stringify({
    url: String(location.href).slice(-46),
    secure: Boolean(window.isSecureContext),
    type: typeof globalThis.showSaveFilePicker,
  }))()`);
  try { return JSON.parse(raw); }
  catch { return { unparsed: String(raw).replace(/\s+/g, " ").slice(0, 120) }; }
}

/**
 * Supplies the browser side of the File System Access branch: a handle whose createWritable() records every
 * character the product writes. Headless Chrome cannot render a Save dialog and rejects the real picker with
 * AbortError, which the product correctly reports as a declined save; without a stand-in handle the picker
 * branch of doExport is unwitnessable at all. Only the dialog is substituted, so the captured bytes measure
 * CUBI's export path (write + close + the stamped mode), not Chrome's UI.
 */
async function scriptPicker(page) {
  return page.evaluate(`(() => {
    globalThis.__pickerTrace = globalThis.__pickerTrace ?? [];
    globalThis.__pickerCapture = null;
    globalThis.showSaveFilePicker = function (options) {
      const suggestedName = (options && options.suggestedName) || "";
      const chunks = [];
      globalThis.__pickerCapture = { name: suggestedName, bytes: 0, writes: 0, chunks };
      globalThis.__pickerTrace.push({ at: Date.now(), outcome: "scripted", suggestedName });
      return Promise.resolve({
        createWritable: async () => ({
          write: async (data) => {
            const text = typeof data === "string" ? data
              : (data && typeof data.text === "function") ? await data.text() : String(data);
            chunks.push(text);
            globalThis.__pickerCapture.bytes += text.length;
            globalThis.__pickerCapture.writes += 1;
          },
          close: async () => { globalThis.__pickerCapture.closed = true; },
        }),
      });
    };
    return "armed";
  })()`);
}

/** The document the scripted handle received, or an explicit marker instead of a silence. */
async function readPickerCapture(page) {
  const raw = await page.evaluate("(() => { const c = globalThis.__pickerCapture; return c ? JSON.stringify({ name: c.name, bytes: c.bytes, writes: c.writes, closed: Boolean(c.closed), text: c.chunks.join(\"\") }) : \"none\"; })()");
  if (raw === "none" || raw === null) return null;
  try { return JSON.parse(raw); }
  catch { return { unparsed: String(raw).replace(/\s+/g, " ").slice(0, 120) }; }
}

/**
 * Takes the picker away from this realm, which is the state the product documents the anchor branch for.
 * Assignment to undefined is used rather than delete because showSaveFilePicker is a prototype method, so
 * delete leaves typeof unchanged and the product would keep taking the picker branch.
 */
async function dropPicker(page) {
  return page.evaluate(`(() => {
    const had = typeof globalThis.showSaveFilePicker;
    globalThis.showSaveFilePicker = undefined;
    return "was_" + had + "_now_" + (typeof globalThis.showSaveFilePicker);
  })()`);
}

/** Hands a file to the window's own Import input, which is the control Help's step 3 names. */
async function setImportFile(page, file) {
  const { root } = await page.cdp.send("DOM.getDocument", { depth: 1 });
  const { nodeIds } = await page.cdp.send("DOM.querySelectorAll", {
    nodeId: root.nodeId,
    selector: `${DIALOG} input[data-gchange-import-file]`,
  });
  assert(nodeIds.length === 1, `expected one import file input, found ${nodeIds.length}`);
  await page.cdp.send("DOM.setFileInputFiles", { files: [file], nodeId: nodeIds[0] });
  await sleep(400);
}

async function capture(page, name) {
  // Two different states must not yield one byte-identical frame: wait for committed animation
  // frames, then record a digest so a duplicated frame is visible in the artefact.
  await Promise.race([
    page.evaluate("new Promise((resolve) => { let left = 3; const tick = () => { if (--left <= 0) return resolve(\"frames\"); requestAnimationFrame(tick); }; requestAnimationFrame(tick); })", { awaitPromise: true }),
    sleep(1500),
  ]);
  const file = `global-change-v26/${name}.png`;
  await page.screenshot(file);
  const written = join(artifactsDir, file);
  const digest = createHash("sha256").update(readFileSync(written)).digest("hex").slice(0, 16);
  copyFileSync(written, join(evidenceDir, `${name}.png`));
  screenshots.push({ name, file: written, digest });
  screenshotDigests[name] = digest;
}

const definitionWrites = () => apiWrites.filter((entry) => entry.url.startsWith(REGISTER));
const enginePosts = () => apiWrites.filter((entry) => entry.url.startsWith(ENGINE));
const userReads = () => apiReads.filter((entry) => /\/administration\/users(\?|$)/.test(entry.url));

/** The body CDP recorded for a request, or null when the transport hid it from the inspector. */
function postedBody(entry) {
  if (!entry?.postData) return null;
  try {
    return JSON.parse(entry.postData);
  } catch {
    return null;
  }
}

async function main() {
  let runtime = null;
  if (!baseUrl) {
    runtime = await startManagedRuntime();
    baseUrl = runtime.baseUrl;
  }
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health)}`);
  appsWebStatusAtCapture = appsWebWorktreeStatus();

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url: url.replace(baseUrl, "") });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "";
    const url = (params.request.url ?? "").replace(baseUrl, "");
    if (method === "GET" && (url.startsWith(REGISTER) || /\/users(\?|$)/.test(url))) apiReads.push({ method, url });
    if (!["POST", "PUT", "PATCH", "DELETE"].includes(method)) return;
    apiWrites.push({ method, url, postData: params.request.postData ?? null });
  });

  const report = {
    // v2 adds scenario 15 and, with it, the pair-row reads the probe carries for it (CB-66c).
    // v3 adds scenarios 16 to 18 and the tick/report/run reads they press (CB-68).
    contract: "cubi-global-change-v26.v3",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    help: {
      box: "docs/reference/help/engineering-v26/pages.txt:32196-32213 + :32242 (printed pp.80-81 of 187)",
      modify: "docs/reference/help/engineering-v26/pages.txt:33181-33214 + :33224-33231 (printed pp.99-100 of 187)",
      procedure: "docs/reference/help/engineering-v26/pages.txt:23890-23909 and :23988-24016",
      report: "docs/reference/help/engineering-v26/pages.txt:23922-23941 (printed p.19 of 31) - steps 4 to 7 drive scenarios 16 to 18",
    },
    project: PROJECT,
    command: COMMAND,
    fixtureName: NAME,
    ceilings: CEILING_MARKERS,
    divergences: [
      { id: "json-not-pcf", reason: "pages.txt:32213 names a *.PCF file; CUBI's specification contract is JSON, so the export carries the register's own wire document (src/workspace-global-changes.ts header, DOCUMENTED DIVERGENCE)" },
      { id: "copy-is-one-action", reason: "pages.txt:32210-32211 reach a copied specification in two clicks; CUBI's Copy posts the duplicate and the list re-reads, delivering the same behaviour in one (same header block)" },
      { id: "no-if-to-else-paste", reason: "pages.txt:23906-23909 forbids pasting an If statement into Then/Else; this build has no Else branch, so the ban has no shape to guard" },
      { id: "import-name-unique", reason: "pages.txt:24013-24016 adds the specification without a naming rule; CUBI's register keys specifications by name, so Import of a taken name is refused with GLOBAL_CHANGE_DEFINITION_NAME_TAKEN and the round-trip is witnessed against a free name" },
    ],
  };
  function writeReport() {
    report.scenarios = scenarios;
    report.screenshots = screenshots;
    report.screenshotDigests = screenshotDigests;
    report.duplicateFrames = screenshots.length - new Set(Object.values(screenshotDigests)).size;
    report.exceptions = exceptions;
    report.consoleErrors = consoleErrors;
    report.apiFailures = apiFailures;
    report.definitionWrites = definitionWrites().map((entry) => `${entry.method} ${entry.url}`);
    report.enginePosts = enginePosts().map((entry) => `${entry.method} ${entry.url}`);
    report.userReads = userReads().map((entry) => entry.url);
    report.appsWebStatusAtCapture = appsWebStatusAtCapture;
    report.downloadEvents = downloadEvents.slice(-60);
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "global-change-v26.json"), json);
    writeFileSync(join(evidenceDir, "global-change-v26.json"), json);
  }

  let painted = null;
  let composedId = null;
  let importedId = null;
  let replaceId = null;
  let selectionId = null;
  let exportFile = null;
  let catalogueFields = null;

  try {
    // A re-run must not count the previous run's export as this run's download.
    for (const name of existsSync(downloadDir) ? readdirSync(downloadDir) : []) {
      rmSync(join(downloadDir, name), { force: true });
    }
    await page.cdp.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: downloadDir, eventsEnabled: true });
    page.cdp.on("Browser.downloadWillBegin", (params) => downloadEvents.push({
      at: new Date().toISOString(), method: "willBegin", guid: params?.guid ?? "",
      suggestedFilename: params?.suggestedFilename ?? "", url: String(params?.url ?? "").slice(0, 80) }));
    page.cdp.on("Browser.downloadProgress", (params) => downloadEvents.push({
      at: new Date().toISOString(), method: "progress", guid: params?.guid ?? "", state: params?.state ?? "" }));

    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const plannerClicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(plannerClicked, "Planner login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await pinWorkspaceLanguage(page, "en");

    // The anchor branch has to be the one the browser takes for the download to be observable.
    report.exportPickerNeutralised = await page.evaluate(`(() => {
      if (typeof window.showSaveFilePicker !== "function") return false;
      try { Object.defineProperty(window, "showSaveFilePicker", { value: undefined, configurable: true }); } catch { return false; }
      return typeof window.showSaveFilePicker !== "function";
    })()`);

    await scenario("1", "the Tools entry opens the register onto a read of its own, painted with Help's box captions", async () => {
      const route = await openWindow(page);
      painted = await settle(page, (state) => state.list.length > 0 || state.listEmpty !== null);
      assert(painted.canWrite === "true", `the Planner session is painted as read-only: data-can-write=${painted.canWrite}`);
      assert(painted.tab === "definitions", `the window opened on the ${painted.tab} tab`);
      assert(painted.pageSize !== null, "no server page size is stated, so the list is not a register read");
      for (const caption of BOX_CAPTIONS) {
        assert(painted.toolbarLabels.includes(caption), `the box does not paint Help's caption ${JSON.stringify(caption)}: ${JSON.stringify(painted.toolbarLabels)}`);
      }
      // Help's row action (:32209) is a caption on every row, not a bare id link.
      if (painted.list.length) {
        assert(painted.captions.includes("Modify"), "no row carries Help's Modify action");
        assert(painted.headers.slice(0, 5).includes("Name"), `the register table lost Help's Name column: ${JSON.stringify(painted.headers)}`);
      }
      // The ceilings are not asserted here: renderNotSupported() is part of renderEditor()'s body
      // (workspace-global-changes.ts:1011), so the definitions list this scenario reads has no such node, and
      // CI run 50178433258 failed on the product behaving exactly as written. Scenario 3 asserts all four
      // ceilings on the Modify tab, where the product paints them; this scenario keeps the register-read claims.
      assert(painted.fileInput, "Import has no file input behind it, so Help's step 3 is unreachable");
      await capture(page, "01-box-captions");
      return { route, captions: painted.toolbarLabels, rows: painted.list.length, ceilings: painted.ceilings, headers: painted.headers };
    });

    await scenario("2", "Export is disabled before a specification is opened, and the handler refuses it too", async () => {
      const writesBefore = apiWrites.length;
      const state = await probe(page);
      assert(state.exportMode === "", `the toolbar claims a save branch before any export: ${JSON.stringify(state.exportMode)}`);
      // pages.txt:32213 exports "a specification", singular: with nothing opened there is nothing to
      // write, so the box's Export is inert. That is the attribute half of the guard.
      const inert = await page.evaluate(`(() => {
        const b = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-action="export"]`)});
        return b ? { disabled: Boolean(b.disabled), title: b.getAttribute("title") ?? "" } : null;
      })()`);
      assert(inert && inert.disabled, `Export is clickable with no specification open: ${JSON.stringify(inert)}`);
      assert(/Export writes the specification this window has open/.test(inert.title),
        `the disabled Export does not say why: ${JSON.stringify(inert.title)}`);
      // The handler half, which is the one that matters when the attribute is bypassed: a
      // script-dispatched click reaches the delegated listener even on a disabled control, so the
      // refusal has to come from doExport() itself and not from the markup.
      const dispatched = await page.evaluate(`(() => {
        const b = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-action="export"]`)});
        b.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
        return true;
      })()`);
      await sleep(300);
      const refused = await probe(page);
      assert(dispatched && /Export writes the specification this window has open/.test(refused.notice.text ?? ""),
        `bypassing the attribute left no refusal on screen: ${JSON.stringify(refused.notice.text)}`);
      assert(refused.exportMode === "", "the bypassed Export claimed a save branch it did not take");
      assert(apiWrites.length === writesBefore, "Export with nothing open still wrote to the register");
      await capture(page, "02-export-without-a-spec");
      return { disabled: inert.disabled, notice: refused.notice.text, writes: apiWrites.length - writesBefore };
    });

    await scenario("3", "New composes a specification from the served catalogue and Save is one POST", async () => {
      const catalogue = await serverCatalogue(page);
      catalogueFields = {
        // The shipped catalogue names filterable fields through the fields[] objects, not a filter_fields
        // list, and names assignable ones through assignment_fields as bare strings
        // (global_change_definition_api.py:166-180). The view agrees: filterableFields() in
        // workspace-global-changes.ts:286-287 and list('assignment_fields') in global-change-api.ts:531.
        filter: (catalogue.fields ?? []).filter((field) => field && field.filterable === true).map((field) => field.name).filter(Boolean),
        assign: (catalogue.assignment_fields ?? []).filter((entry) => typeof entry === 'string'),
      };
      assert(catalogueFields.filter.includes(TARGET_FIELD), `the catalogue does not filter on ${TARGET_FIELD}: ${JSON.stringify(catalogueFields.filter).slice(0, 200)}`);
      assert(catalogueFields.assign.includes(FIRST_ASSIGN) && catalogueFields.assign.includes(SECOND_ASSIGN),
        `the catalogue does not assign ${FIRST_ASSIGN}/${SECOND_ASSIGN}: ${JSON.stringify(catalogueFields.assign).slice(0, 200)}`);

      await press(page, "new");
      painted = await settle(page, (state) => state.tab === "change" && state.definitionId === "");
      // Help's Modify dialog names these three cells exactly (pages.txt:33183, :33189, :32204).
      for (const caption of ["Global Change Name", "Select Subject Area", "Available To"]) {
        assert(painted.labels.some((label) => label === caption), `the editor labels no cell ${JSON.stringify(caption)}: ${JSON.stringify(painted.labels)}`);
      }
      for (const caption of ["Add statement", "Save specification", "Move up", "Move down", "Paste", "Delete", "Copy"]) {
        assert(painted.captions.includes(caption), `the Modify dialog does not paint ${JSON.stringify(caption)}`);
      }
      // The window must state what v1 cannot do before it is asked to write anything. Two ceilings come from
      // the paragraph renderNotSupported() paints, the third from the Select Subject Area option.
      assert(painted.ceilings !== null, "the Modify tab states no v1 ceilings, so the window reads as full parity");
      for (const marker of CEILING_NOTE_MARKERS) {
        assert((painted.ceilings ?? "").includes(marker),
          `the ceiling ${JSON.stringify(marker)} is not stated on the Modify tab: ${JSON.stringify(painted.ceilings)}`);
      }
      // CB-68's half of the honesty: a ceiling the build has passed must leave the paragraph, not stay
      // there as a hedge. Scenario 16 is the witness that the selection is real; this assertion is what
      // stops the window from keeping the old sentence while the code moved on.
      assert(!(painted.ceilings ?? "").includes(RETIRED_CEILING_MARKER),
        `the Modify tab still claims ${JSON.stringify(RETIRED_CEILING_MARKER)}: ${JSON.stringify(painted.ceilings)}`);
      // The subject ceiling is its own paragraph, and the two names in it come from the catalogue rather
      // than from a literal the driver could get wrong: subjects_named_in_help minus subjects
      // (workspace-global-changes.ts:958-960).
      const accepted = (catalogue.subjects ?? []).slice();
      const helpOnly = (catalogue.subjects_named_in_help ?? []).filter((subject) => !accepted.includes(subject));
      assert(painted.subjectGap !== null, "the editor states no subject-area ceiling, so the window reads as full parity");
      assert(helpOnly.length > 0 && /v1 engine|evaluates/.test(painted.subjectGap ?? ""),
        `the subject-gap note does not read as a ceiling: ${JSON.stringify(painted.subjectGap)}`);
      for (const subject of helpOnly) {
        assert((painted.subjectGap ?? "").includes(subject),
          `the subject-area ceiling does not name ${JSON.stringify(subject)}: ${JSON.stringify(painted.subjectGap)}`);
      }
      assert((painted.subjectGap ?? "").includes(CEILING_SUBJECT_MARKER),
        `the subject-area ceiling does not state ${JSON.stringify(CEILING_SUBJECT_MARKER)}: ${JSON.stringify(painted.subjectGap)}`);
      // And the option list stays honest in the direction that can fail: every offered subject is either
      // one the engine evaluates, or says so in its own label (:970).
      assert((painted.subjectOptions ?? []).length > 0, "the Select Subject Area cell offers nothing at all");
      for (const option of painted.subjectOptions ?? []) {
        assert(accepted.includes(option) || (option ?? "").includes(CEILING_OPTION_MARKER),
          `a subject option is neither accepted by the register nor labelled with its ceiling: ${JSON.stringify(option)}`);
      }
      // New starts clean, and "clean" is about content. The handler seeds one editable block so the user
      // can type straight away (state.editing.statements = [emptyStatement()],
      // workspace-global-changes.ts:2083 - shipped since 36cb5372b, the commit that landed this register),
      // so the honest claim is that the block is blank and nothing was carried into it. run
      // 50189574338 proved the row count was the driver's guess, not the window's behaviour.
      assert(painted.clipboard === "empty", `New kept a statement clipboard: ${JSON.stringify(painted.clipboard)}`);
      assert(painted.statements.length === 1, `New does not open on exactly one editable statement: ${JSON.stringify(painted.statements.length)}`);
      assert(painted.emptyNote === null, "New paints the empty-list note instead of the statement block the handler seeds");
      assert(painted.editorHead.nameValue === "", `New prefills a name: ${JSON.stringify(painted.editorHead.nameValue)}`);
      const seed = painted.statements[0];
      assert(seed.conditions.length === 1 && seed.conditions[0].field === "" && (seed.conditions[0].value ?? "") === "",
        `the seeded statement carries a condition that is not blank: ${JSON.stringify(seed.conditions)}`);
      assert(seed.assignments.length === 1 && seed.assignments[0].field === "" && (seed.assignments[0].value ?? "") === "",
        `the seeded statement carries an assignment that is not blank: ${JSON.stringify(seed.assignments)}`);
      // Help's "Add statement" button (:997) is worth a click, and the count has to be read after it: a
      // predicate of length 1 here would be satisfied by the frame before the click and certify nothing.
      // Remove statement (:1072) then takes the list back to the single specification the rest of the
      // scenario composes, exports and reopens - a control no earlier scenario pressed.
      await press(page, "add-statement");
      let draft = await settle(page, (state) => state.statements.length === 2);
      assert(draft.statements[1].conditions.length === 1 && draft.statements[1].conditions[0].field === ""
        && draft.statements[1].assignments[0].field === "",
        `Add statement did not append a blank block: ${JSON.stringify(draft.statements[1])}`);
      await press(page, "remove-statement", 1);
      draft = await settle(page, (state) => state.statements.length === 1
        && state.statements[0].conditions[0].field === "" && state.statements[0].assignments[0].field === "");
      // The field lists below are the first evidence that the editor reads the catalogue rather than a
      // hardcoded pair.
      assert(draft.statements[0].parameter === "all", `Help's Parameter chooser defaults to ${JSON.stringify(draft.statements[0].parameter)}`);
      for (const caption of ["Cut", "Copy", "Add condition", "Add assignment"]) {
        assert(draft.captions.includes(caption), `the statement block does not paint ${JSON.stringify(caption)}`);
      }
      // Help's "Parameter: Chooses whether the criteria in a statement must all be met or just one of
      // them" (pages.txt:33191) is a labelled chooser in CUBI, not a button.
      assert(draft.labels.includes("Parameter"), `the Any/All chooser is not labelled ${JSON.stringify("Parameter")}`);
      const offered = await cellOptions(page, "condition", 0, 0, "field");
      assert(offered && offered.length > 0, "the condition field select is empty, so nothing is catalogue-driven");
      assert(offered.every((value) => catalogueFields.filter.includes(value)),
        `the condition select offers fields the catalogue does not: ${JSON.stringify(offered.filter((v) => !catalogueFields.filter.includes(v)))}`);

      await typeField(page, "name", NAME);
      await setCell(page, "condition", 0, 0, "field", TARGET_FIELD);
      await setCell(page, "condition", 0, 0, "operator", "equals");
      // The engine refuses a field that is not editable for an activity's status, so the target comes
      // from the same read the register writes against: a Not Started activity, chosen deterministically.
      const activities = await api(page, "GET", `${P6}/activities`);
      assert(activities.status === 200 && Array.isArray(activities.body?.activities),
        `activity read -> ${JSON.stringify(activities).slice(0, 200)}`);
      const rows = activities.body.activities.map((entry) => entry.activity ?? entry).filter(Boolean);
      assert(rows.length > 0, "the preview project has no activities to change");
      const notStarted = rows.filter((row) => /not started/i.test(String(row.status ?? row.status_code ?? "")));
      const pool = notStarted.length ? notStarted : rows;
      const targetId = [...pool].sort((left, right) => String(left.activity_id).localeCompare(String(right.activity_id)))[0].activity_id;
      assert(targetId, "no activity id could be chosen as the statement's target");
      report.fixtureStatus = String((notStarted.length ? notStarted : rows)[0].status ?? "unknown");
      await setCell(page, "condition", 0, 0, "value", targetId);
      await setCell(page, "assignment", 0, 0, "field", FIRST_ASSIGN);
      const operators = await cellOptions(page, "assignment", 0, 0, "operator");
      assert(operators?.includes("add"), `the ${FIRST_ASSIGN} assignment does not offer Help's add operator: ${JSON.stringify(operators)}`);
      await setCell(page, "assignment", 0, 0, "operator", "add");
      await setCell(page, "assignment", 0, 0, "value", "2");

      const writesBefore = definitionWrites().length;
      await press(page, "save");
      painted = await settle(page, (state) => state.definitionId !== "" && state.notice.state === "ok", 25000);
      const posts = definitionWrites().slice(writesBefore);
      assert(posts.length === 1 && posts[0].method === "POST", `Save issued ${JSON.stringify(posts.map((entry) => `${entry.method} ${entry.url}`))}`);
      const body = postedBody(posts[0]);
      report.saveBodyCaptured = body !== null;
      if (body) {
        assert(body.kind === "global_change_definition_document", `Save posted a ${JSON.stringify(body.kind)} envelope`);
        assert(body.contract_version === CONTRACT, `Save posted contract ${JSON.stringify(body.contract_version)}`);
      }
      composedId = painted.definitionId;
      const server = await serverDefinition(page, composedId);
      assert(server.name === NAME, `the stored name is ${JSON.stringify(server.name)}`);
      assert(triplesKey(statementTriples(server)) === triplesKey([{ match: "all", conditions: [`${TARGET_FIELD} equals ${targetId}`], assignments: [`${FIRST_ASSIGN} add 2`] }]),
        `the stored statement is not what was composed: ${JSON.stringify(statementTriples(server))}`);
      report.fixtureTarget = targetId;
      report.fixtureOwner = server.created_by ?? null;
      await capture(page, "03-composed");
      return { id: composedId, posts: posts.map((entry) => `${entry.method} ${entry.url}`), stored: statementTriples(server), fields: catalogueFields, bodyCaptured: report.saveBodyCaptured };
    });

    await scenario("4", "Export lands a real file carrying the register's own specification document", async () => {
      // The baseline is taken before the press for the reason run 50240819506 just paid for: the export
      // lands while the press is still awaiting, so a later baseline cannot see the event it waits on.
      const env4 = await pickerEnv(page);
      const pickerWrap4 = await tracePicker(page);
      const beforeExport = downloadState();
      await press(page, "export");
      const landed = await awaitDownload(page, beforeExport, 20000, "s4-export");
      const pickerTrace4 = await readPickerTrace(page);
      // The first export of a run has nothing to overwrite, so this is the count-only case it used to be.
      assert(landed.overwrote === false, `the first download of the run replaced an existing file: ${JSON.stringify(landed)}`);
      assert(landed.bytes > 0, `the exported specification is an empty file: ${JSON.stringify(landed)}`);
      const name = landed.name;
      exportFile = join(downloadDir, name);
      const state = await probe(page);
      assert(state.exportMode === "anchor", `the toolbar stamps the save branch as ${JSON.stringify(state.exportMode)}`);
      assert(/Exported/.test(state.notice.text ?? ""), `the notice after a download reads ${JSON.stringify(state.notice.text)}`);
      assert(name === `E2E GC ${stamp}.cubi-gchange.json`, `the downloaded name is ${JSON.stringify(name)}`);
      const file = JSON.parse(readFileSync(exportFile, "utf8"));
      assert(file.kind === "cubi_global_change_specification", `the file's kind is ${JSON.stringify(file.kind)}`);
      assert(file.contract_version === CONTRACT, `the file's contract is ${JSON.stringify(file.contract_version)}`);
      assert(!Number.isNaN(Date.parse(file.exported_at)), `exported_at is ${JSON.stringify(file.exported_at)}`);
      assert(file.source?.definition_id === composedId, `source.definition_id is ${JSON.stringify(file.source)} for ${composedId}`);
      assert(file.specification?.kind === "global_change_definition_document", "the file carries no specification document");
      assert(file.specification.contract_version === CONTRACT, `the specification block is on ${JSON.stringify(file.specification.contract_version)}`);
      const statements = file.specification.statements ?? [];
      assert(statements.length === 1, `the file carries ${statements.length} statements`);
      assert(statements[0].filter.conditions[0].field === TARGET_FIELD, `the filter block is ${JSON.stringify(statements[0].filter)}`);
      assert(statements[0].action.assignments[0].field === FIRST_ASSIGN, `the action block is ${JSON.stringify(statements[0].action)}`);
      // The picker branch of doExport had never been witnessed at all: this realm exposed no picker during
      // the planner's press (picker_env below), so only the anchor path ran. A stand-in handle supplies the
      // dialog the browser cannot render, which puts the product's own write/close path under test, and the
      // realm is then returned to the picker-less state that scenarios 5 to 13 press through.
      const scriptWrites = apiWrites.length;
      const scripted4 = await scriptPicker(page);
      await press(page, "export");
      const picked4 = await settle(page, (state) => state.exportMode === "picker", 12000);
      const capture4 = await readPickerCapture(page);
      assert(scripted4 === "armed", `the planner's realm refused the stand-in handle: ${scripted4}`);
      assert(capture4 && !capture4.unparsed && capture4.bytes > 0 && capture4.closed,
        `the picker branch received nothing: ${JSON.stringify(capture4).slice(0, 140)}`);
      const pickerDoc = JSON.parse(capture4.text);
      assert(pickerDoc.source?.definition_id === composedId,
        `the picker branch exported ${JSON.stringify(pickerDoc.source)} instead of ${composedId}`);
      assert((pickerDoc.specification?.statements ?? []).length === statements.length,
        `the picker branch carried ${(pickerDoc.specification?.statements ?? []).length} statements of ${statements.length}`);
      assert(apiWrites.length === scriptWrites,
        `the picker branch wrote to the register: ${JSON.stringify(apiWrites.slice(scriptWrites).map((entry) => entry.url))}`);
      const restored4 = await dropPicker(page);
      copyFileSync(exportFile, join(evidenceDir, "exported.cubi-gchange.json"));
      await capture(page, "04-exported-file");
      return {
        file: name, source: file.source, bytes: readFileSync(exportFile).length, statements,
        pickerWrap: pickerWrap4, pickerTrace: pickerTrace4, pickerEnv: env4,
        picker_scripted: scripted4, picker_restored: restored4,
        picker_capture: { name: capture4.name, bytes: capture4.bytes, writes: capture4.writes, closed: capture4.closed },
      };
    });

    await scenario("5", "the exported file imports back as a second specification, and a taken name is refused", async () => {
      // Ch.11 step 3 is "Click Open to add the specification to the project" (pages.txt:24013-24016), and
      // it names no collision case. The register does: it keys specifications by name, so the create behind
      // Import is refused while another row holds that name (src/construction_pm/global_change_definition_api.py:239
      // raises GLOBAL_CHANGE_DEFINITION_NAME_TAKEN, apps/web/src/global-change-contract.ts:192 words it). Run
      // 50201722800 showed exactly that: the import POST answered 409, the window kept the source open, and
      // the wait for a second definition could not end. The register is right and the walk was asking it for
      // a same-named twin, which the shipped contract also forbids in the list check at :820.
      // So the file's name is freed first through Help's own Modify step - a name change only - and the
      // round-trip is witnessed against a register where it is available. The collision is then asserted
      // rather than assumed away: re-importing the same document adds nothing and says why.
      await switchTab(page, "change");
      const sourceName = `${NAME} source`;
      await typeField(page, "name", sourceName);
      const renameWrites = definitionWrites().length;
      await press(page, "save");
      // Wait on the register rather than on a notice that can still be the export's: the import below only
      // has a chance of landing while the file's name is genuinely free in the store.
      let storedName = null;
      const nameDeadline = Date.now() + 25000;
      while (Date.now() < nameDeadline) {
        storedName = (await serverList(page)).find((row) => row.definition_id === composedId)?.name ?? null;
        if (storedName === sourceName) break;
        await sleep(250);
      }
      assert(storedName === sourceName, `the register still names the source ${JSON.stringify(storedName)} after the rename`);
      assert(definitionWrites().slice(renameWrites).length === 1, "freeing the name issued more than one request");
      const before = await serverList(page);
      const writesBefore = definitionWrites().length;
      await setImportFile(page, exportFile);
      painted = await settle(page, (state) => state.definitionId !== "" && state.definitionId !== composedId, 25000);
      const posts = definitionWrites().slice(writesBefore);
      assert(posts.length === 1 && posts[0].method === "POST", `Import issued ${JSON.stringify(posts.map((entry) => `${entry.method} ${entry.url}`))}`);
      importedId = painted.definitionId;
      assert(importedId !== composedId, "the import overwrote the definition it came from instead of adding one");
      assert(/Imported specification/.test(painted.notice.text ?? "") && painted.notice.text.includes(NAME),
        `the notice after Open reads ${JSON.stringify(painted.notice.text)}`);
      const original = statementTriples(await serverDefinition(page, composedId));
      const rebuilt = statementTriples(await serverDefinition(page, importedId));
      assert(triplesKey(rebuilt) === triplesKey(original), `the imported statements differ from the source: ${JSON.stringify({ original, rebuilt })}`);
      const after = await serverList(page);
      assert(after.length === before.length + 1, `the register grew by ${after.length - before.length} rows`);
      await closeWindow(page);
      await openWindow(page);
      const listed = await settle(page, (state) => state.list.some((row) => row.id === importedId));
      const importedRow = listed.list.find((row) => row.id === importedId);
      assert(importedRow?.name === NAME, `the imported row is listed as ${JSON.stringify(importedRow?.name)} instead of the file's own name`);
      const sourceRow = listed.list.find((row) => row.id === composedId);
      assert(sourceRow?.name === sourceName, `the renamed source is listed as ${JSON.stringify(sourceRow?.name)}`);
      // A second import of the same document lands on the taken name. The window has to reach the register
      // to learn that, so the write is expected; what must not happen is a row appearing.
      const again = join(outDir, "reimport-same-name.json");
      copyFileSync(exportFile, again);
      const takenWrites = definitionWrites().length;
      await setImportFile(page, again);
      painted = await settle(page, (state) => /Import failed/.test(state.notice.text ?? ""), 15000);
      assert(/already has that name/.test(painted.notice.text ?? ""), `re-importing a taken name reads ${JSON.stringify(painted.notice.text)}`);
      assert(definitionWrites().slice(takenWrites).filter((entry) => entry.method === "POST").length === 1,
        "the refused re-import never reached the register, so the refusal was not the register's answer");
      const still = await serverList(page);
      assert(still.length === after.length, `the refused re-import added ${still.length - after.length} rows anyway`);
      await capture(page, "05-imported-round-trip");
      return {
        importedId, sourceName, rows: listed.list.length,
        posts: posts.map((entry) => `${entry.method} ${entry.url}`),
        rebuilt, takenNotice: painted.notice.text,
      };
    });

    await scenario("6", "a foreign file is refused in the browser and costs no request", async () => {
      const foreign = join(outDir, "foreign.json");
      writeFileSync(foreign, JSON.stringify({ kind: "something_else", specification: { statements: [] } }));
      const writesBefore = apiWrites.length;
      const readsBefore = apiReads.length;
      await setImportFile(page, foreign);
      painted = await settle(page, (state) => /Import refused/.test(state.notice.text ?? ""), 15000);
      assert(/not a Global Change specification file/.test(painted.notice.text ?? ""), `the refusal reads ${JSON.stringify(painted.notice.text)}`);
      assert(apiWrites.length === writesBefore, `a foreign file still wrote: ${JSON.stringify(apiWrites.slice(writesBefore))}`);
      assert(apiReads.length === readsBefore, "a foreign file re-read the register as if it had landed");
      await capture(page, "06-foreign-refused");
      return { notice: painted.notice.text, writes: apiWrites.length - writesBefore };
    });

    await scenario("7", "Cut, a tab switch, then Paste lands the statement at the bottom of the stored order", async () => {
      await openDefinition(page, composedId);
      // A second statement, so cutting the first leaves one behind: the register needs at least one.
      await press(page, "add-statement");
      let draft = await settle(page, (state) => state.statements.length === 2);
      assert(draft.statements[0].assignments[0].field === FIRST_ASSIGN,
        `the stored statement is not the one scenario 3 saved: ${JSON.stringify(draft.statements.map((row) => row.assignments[0]?.field))}`);
      await setCell(page, "condition", 1, 0, "field", TARGET_FIELD);
      await setCell(page, "condition", 1, 0, "operator", "equals");
      await setCell(page, "condition", 1, 0, "value", report.fixtureTarget);
      await setCell(page, "assignment", 1, 0, "field", SECOND_ASSIGN);
      await setCell(page, "assignment", 1, 0, "operator", "set");
      await setCell(page, "assignment", 1, 0, "value", "50");
      draft = await probe(page);
      assert(draft.statements[1].assignments[0].field === SECOND_ASSIGN, "the second statement did not take");

      await press(page, "cut-statement", 0);
      painted = await settle(page, (state) => state.clipboard === "set");
      assert(painted.statements.length === 1, `cut left ${painted.statements.length} statements on screen`);
      assert(/Paste adds it at the bottom of the list/.test(painted.notice.text ?? ""),
        `the cut notice reads ${JSON.stringify(painted.notice.text)}`);
      // Cutting the survivor would leave a specification the register cannot store. Help's bound is
      // "at least one statement", and a refusal must not destroy what is already on the clipboard.
      await press(page, "cut-statement", 0);
      const refused = await settle(page, (state) => /needs at least one statement/.test(state.notice.text ?? ""));
      assert(refused.statements.length === 1 && refused.clipboard === "set",
        `the refused cut changed the list or the clipboard: ${JSON.stringify({ rows: refused.statements.length, clipboard: refused.clipboard })}`);
      // The defect class CB-35 and CB-37 were about: state kept in the markup dies on repaint. The
      // notice is deliberately dropped by a tab switch, so what is carried across is the clipboard.
      await switchTab(page, "runs");
      await switchTab(page, "change");
      const survivor = await probe(page);
      assert(survivor.clipboard === "set", "the statement clipboard was repaint-scoped");
      assert(survivor.statements.length === 1, `the repaint restored a statement the cut removed: ${survivor.statements.length}`);
      await press(page, "paste-statement");
      const pasted = await settle(page, (state) => state.statements.length === 2 && /bottom of the list/i.test(state.notice.text ?? ""));
      assert(pasted.statements[1].assignments[0].field === FIRST_ASSIGN,
        `the pasted statement is not last: ${JSON.stringify(pasted.statements.map((row) => row.assignments[0]?.field))}`);
      // Help's clipboard is not consumed by Paste (pages.txt:23898-23903 names no clear step), so the
      // held statement is still offered afterwards.
      assert(pasted.clipboard === "set", "the paste consumed the statement Help's procedure keeps on the clipboard");
      const writesBefore = definitionWrites().length;
      await press(page, "save");
      await settle(page, (state) => state.notice.state === "ok", 25000);
      const puts = definitionWrites().slice(writesBefore);
      assert(puts.length === 1 && puts[0].method === "PUT", `the paste save issued ${JSON.stringify(puts.map((entry) => `${entry.method} ${entry.url}`))}`);
      const stored = statementTriples(await serverDefinition(page, composedId));
      assert(stored.length === 2, `the server stores ${stored.length} statements`);
      assert(stored[0].assignments[0].startsWith(SECOND_ASSIGN) && stored[1].assignments[0].startsWith(FIRST_ASSIGN),
        `the stored order is not the pasted one: ${JSON.stringify(stored.map((row) => row.assignments))}`);
      await capture(page, "07-paste-at-the-bottom");
      return { stored, clipboardAfterPaste: pasted.clipboard, notice: pasted.notice.text };
    });

    await scenario("8", "the If +/- hides a statement's rows without renumbering, and the choice survives a repaint", async () => {
      await openDefinition(page, composedId);
      const before = await probe(page);
      assert(before.statements.length === 2, `the editor reopened with ${before.statements.length} statements`);
      assert(before.statements.every((row) => row.collapsed === "false"), "a statement reopened collapsed");
      await press(page, "collapse-statement", 1);
      painted = await settle(page, (state) => state.statements[1]?.collapsed === "true");
      assert(painted.statements[1].rowsHidden !== null, "collapsing painted no explanation of the missing rows");
      assert(painted.statements[1].conditions.length === 0 && painted.statements[1].assignments.length === 0,
        "the hidden rows are still in the DOM");
      assert(painted.statements.map((row) => row.index).join(",") === "0,1", "the statements were renumbered");
      assert(painted.statements[0].collapsed === "false", "collapsing one statement collapsed another");
      assert(painted.statements[0].conditions.length === 1, "the visible statement lost its rows");
      // Capture while the rows are actually hidden. Run 50227432177 took this frame after the re-expand, so
      // 08-collapsed-rows.png was byte-identical to 07-paste-at-the-bottom.png: the duplicate the artifact
      // reported was real, and the screenshot did not show the thing its scenario is named for.
      await capture(page, "08-collapsed-rows");
      await switchTab(page, "drive");
      await switchTab(page, "change");
      const after = await probe(page);
      assert(after.statements[1].collapsed === "true", "collapse was repaint-scoped");
      assert(after.statements[1].expanded === "false", `the +/- sign reopened as aria-expanded=${after.statements[1].expanded}`);
      await press(page, "collapse-statement", 1);
      const restored = await settle(page, (state) => state.statements[1]?.collapsed === "false");
      assert(restored.statements[1].conditions.length === 1, "expanding again did not bring the rows back");
      return { indices: painted.statements.map((row) => row.index), hidden: painted.statements[1].rowsHidden };
    });

    await scenario("9", "Available To paints Help's User cell from the directory, and refuses an empty one", async () => {
      await openDefinition(page, composedId);
      const readsBefore = userReads().length;
      await typeField(page, "available_to", "another-user");
      painted = await settle(page, (state) => state.editorHead.userType !== null);
      assert(painted.editorHead.userLabel === "User", `the audience cell reads ${JSON.stringify(painted.editorHead.userLabel)}`);
      assert(userReads().length === readsBefore + 1, `the directory was read ${userReads().length - readsBefore} times for one switch`);
      await switchTab(page, "runs");
      await switchTab(page, "change");
      const repainted = await probe(page);
      assert(userReads().length === readsBefore + 1, "a repaint re-read the directory");
      const picker = repainted.editorHead.userType === "SELECT";
      assert(picker || /may not read|directory/.test(repainted.editorHead.userReason ?? ""),
        `the User cell neither lists names nor says why it cannot: ${JSON.stringify(repainted.editorHead)}`);

      // Help's `User:` cell is not optional once the audience is another user, so the save guard is
      // witnessed before the directory value is filled in: the refusal must cost no request.
      const emptyGuard = await page.evaluate(`(() => {
        const input = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-field="shared_with"]`)});
        if (input.tagName === "SELECT") return "picker";
        input.value = "";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));
        return "cleared";
      })()`);
      const writesBeforeEmpty = definitionWrites().length;
      if (emptyGuard === "cleared") {
        await sleep(200);
        await press(page, "save");
        await sleep(400);
        const guarded = await probe(page);
        assert(definitionWrites().length === writesBeforeEmpty, "a specification shared with nobody was still sent to the register");
        assert(guarded.notice.state !== "ok", `the empty User cell saved anyway: ${JSON.stringify(guarded.notice)}`);
      }

      // The id comes from the register's own created_by, so it names a real account whichever way the
      // administration route answered this session.
      let chosen = null;
      if (picker) {
        chosen = await page.evaluate(`(() => {
          const select = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-field="shared_with"]`)});
          const option = [...select.options].find((entry) => entry.value);
          if (!option) return null;
          select.value = option.value;
          select.dispatchEvent(new Event("change", { bubbles: true }));
          return option.value;
        })()`);
      } else {
        chosen = report.fixtureOwner ?? "preview-planner";
        await typeField(page, "shared_with", chosen);
      }
      assert(chosen, "no user could be named for the Other User audience");
      report.fixtureSharedWith = chosen;
      const writesBefore = definitionWrites().length;
      await press(page, "save");
      await settle(page, (state) => state.notice.state === "ok", 25000);
      const puts = definitionWrites().slice(writesBefore);
      assert(puts.length === 1 && puts[0].method === "PUT", `the audience save issued ${JSON.stringify(puts.map((entry) => `${entry.method} ${entry.url}`))}`);
      const body = postedBody(puts[0]);
      const stored = await serverDefinition(page, composedId);
      assert(stored.available_to === "another-user", `the register stored ${JSON.stringify(stored.available_to)}`);
      assert(stored.shared_with === chosen, `the register stored shared_with ${JSON.stringify(stored.shared_with)} for ${chosen}`);
      if (body) {
        assert(body.available_to === "another-user", `the PUT carried ${JSON.stringify(body.available_to)}`);
        assert(body.shared_with === chosen, `the PUT carried shared_with ${JSON.stringify(body.shared_with)}`);
      }
      await capture(page, "09-user-cell");
      // Back to Current User, so the reader scenario sees its own register rather than a shared row.
      await typeField(page, "available_to", "current-user");
      await sleep(200);
      const restoreBefore = definitionWrites().length;
      await press(page, "save");
      await settle(page, (state) => state.notice.state === "ok", 25000);
      assert(definitionWrites().slice(restoreBefore).length === 1, "restoring the audience issued more than one request");
      const restored = await serverDefinition(page, composedId);
      assert(restored.available_to === "current-user", `the audience stayed at ${JSON.stringify(restored.available_to)}`);
      return { picker, count: repainted.editorHead.userCount, reason: repainted.editorHead.userReason, shared_with: chosen, guard: emptyGuard, reads: userReads().length - readsBefore };
    });

    await scenario("10", "Apply Change plans and previews without applying, and the per-step accept commits the previewed statement", async () => {
      await switchTab(page, "definitions");
      await openDefinition(page, composedId);
      const before = await api(page, "GET", `${P6}/activities/${encodeURIComponent(report.fixtureTarget)}`);
      assert(before.status === 200, `activity read -> ${JSON.stringify(before).slice(0, 200)}`);
      const beforeFields = {
        duration_value: before.body?.activity?.duration_value ?? null,
        percent_complete: before.body?.activity?.percent_complete ?? null,
      };
      const writesBefore = apiWrites.length;
      await press(page, "apply-change");
      await settle(page, (state) => state.tab === "drive" && state.planSteps.length > 0, 25000);
      // The drive needs two answers. run-plan paints the steps; the sequence then posts
      // POST <engine>/preview, and only its reply swaps [data-gchange-preview-empty] for the preview table
      // (workspace-global-changes.ts:1265-1267 renders the placeholder, :1699-1700 sets preview +
      // previewPosition, and :1221 arms Apply from the same state). Run 2 settled on the plan alone and read
      // `0 rows / null caption` off an in-flight request, which would equally have read as `Apply is live for
      // 0 steps` further down. Wait for the table, then keep the scenario's own refusal below so a preview the
      // engine actually rejected still reports what it said.
      painted = await pollUntil(page, (state) => state.previewRows.length >= 1, 25000);
      const calls = apiWrites.slice(writesBefore).map((entry) => `${entry.method} ${entry.url.replace(REGISTER, "<register>").replace(ENGINE, "<engine>")}`);
      assert(calls.some((entry) => /POST <register>\/[^/]+\/run-plan$/.test(entry)), `no run-plan was posted: ${JSON.stringify(calls)}`);
      assert(calls.some((entry) => entry === "POST <engine>/preview"), `no preview was posted: ${JSON.stringify(calls)}`);
      assert(!calls.some((entry) => /^POST <engine>$/.test(entry)), "Apply Change applied without being asked to");
      assert(painted.planSteps.length === 2, `the plan lists ${painted.planSteps.length} steps for 2 statements`);
      assert(painted.previewRows.length >= 1, `the preview painted ${painted.previewRows.length} rows: caption ${JSON.stringify(painted.previewCaption)}, placeholder ${JSON.stringify(painted.previewEmpty)}, steps ${JSON.stringify(painted.planSteps.map((step) => [step.position, step.state]))}`);
      assert(painted.previewRows.includes(report.fixtureTarget), `the preview does not name the filtered activity: ${JSON.stringify(painted.previewRows)}`);
      assert(/matched/.test(painted.previewCaption ?? ""), `the preview caption is ${JSON.stringify(painted.previewCaption)}`);
      // The readings the asserts above ran against. `painted` is reassigned below by the accept's settle, and
      // doApplyStep clears state.preview once the token is spent (workspace-global-changes.ts:1747-1748), so
      // reading previewRows off that later probe records 0 / null on a passing run - which is what run 3's
      // artifact did. Keep both answers, and name them apart.
      const previewSeen = { rows: painted.previewRows.length, caption: painted.previewCaption };
      assert(painted.driveWarning !== null, "the drive tab stopped stating that v1 runs one statement at a time");
      assert(painted.planSteps.every((step) => step.state !== "applied"), "a step is marked applied after Apply Change alone");
      const after = await api(page, "GET", `${P6}/activities/${encodeURIComponent(report.fixtureTarget)}`);
      const afterFields = {
        duration_value: after.body?.activity?.duration_value ?? null,
        percent_complete: after.body?.activity?.percent_complete ?? null,
      };
      // The strongest form of "it did not apply": the stored row is the same, not merely unposted.
      assert(JSON.stringify(afterFields) === JSON.stringify(beforeFields),
        `Apply Change moved the activity: ${JSON.stringify({ beforeFields, afterFields })}`);
      await capture(page, "10-apply-change-previews");

      // Help's step 7 is two halves: "To accept the changes, click Commit Changes; to cancel the global
      // change and return the data to its original state, click Cancel Changes" (pages.txt:23762-23763,
      // repeated at :23940-23941). The shipped accept is the per-step Apply on the drive tab, which the
      // renderer only unarms for the statement this plan previewed (workspace-global-changes.ts:1146), so
      // the accept path is witnessed here instead of being claimed in the register row. The cancel half is
      // recorded as a divergence: v1 posts an immutable run per applied statement and offers no revert,
      // which is what the drive tab's own ceiling text says (workspace-global-changes.ts:1036).
      const stepButtons = await page.evaluate(`(() => [...document.querySelectorAll(${JSON.stringify(`${DIALOG} [data-gchange-step]`)})]
        .map((row) => {
          const button = row.querySelector('[data-gchange-action="apply-step"]');
          return { position: row.dataset.gchangeStep, state: row.dataset.state, caption: button ? (button.textContent || "").trim() : null, disabled: button ? Boolean(button.disabled) : null };
        }))()`);
      const live = stepButtons.filter((row) => row.disabled === false);
      const inert = stepButtons.filter((row) => row.disabled === true);
      assert(live.length === 1, `Apply is live for ${live.length} steps after one preview, expected the previewed one: ${JSON.stringify(stepButtons)}`);
      assert(inert.length >= 1, "every step offers Apply, so preview-before-apply is not enforced");
      // Help names the accept "Commit Changes" (pages.txt:23940), and CB-68 made the window say so: the
      // caption this control carried before was the generic "Apply", which is the word the register's own
      // Apply Change box button uses for a different action.
      assert(live[0].caption === "Commit Changes", `the accept caption is not Help's commit affordance: ${JSON.stringify(live[0])}`);
      const writesBeforeApply = apiWrites.length;
      // Position-targeted, not "the first Apply": the live one is the previewed statement, and clicking a
      // disabled sibling would read as a settle timeout and cost the window.
      const acceptSelector = `${DIALOG} [data-gchange-step="${live[0].position}"] [data-gchange-action="apply-step"]`;
      const stillLive = await page.evaluate(`(() => { const b = document.querySelector(${JSON.stringify(acceptSelector)}); return b ? (b.disabled ? "disabled" : "live") : "missing"; })()`);
      assert(stillLive === "live", `the accept control went ${stillLive} between the read and the click`);
      // The plan table scrolls both ways inside the dialog, so the accept control is clicked through the
      // helper that proves the pointer lands on it. Run 50222351904 pressed it while it was live in the DOM
      // but painted outside the dialog's box: no request went out, and the wait reported only a timeout.
      const acceptProof = await clickVisible(page, acceptSelector);
      painted = await settle(page, (state) => state.planSteps.some((step) => step.state === "applied"), 30000);
      const applied = painted.planSteps.filter((step) => step.state === "applied");
      assert(applied.length === 1, `${applied.length} steps report applied after one click: ${JSON.stringify(painted.planSteps.map((step) => [step.position, step.state]))}`);
      const applyCalls = apiWrites.slice(writesBeforeApply).map((entry) => `${entry.method} ${entry.url.replace(REGISTER, "<register>").replace(ENGINE, "<engine>")}`);
      assert(applyCalls.some((entry) => entry === "POST <engine>"), `Apply posted no engine run: ${JSON.stringify(applyCalls)}`);
      const committed = await api(page, "GET", `${P6}/activities/${encodeURIComponent(report.fixtureTarget)}`);
      const committedFields = {
        duration_value: committed.body?.activity?.duration_value ?? null,
        percent_complete: committed.body?.activity?.percent_complete ?? null,
      };
      assert(JSON.stringify(committedFields) !== JSON.stringify(beforeFields),
        `Apply posted a run but the stored row did not move: ${JSON.stringify({ beforeFields, committedFields })}`);
      assert(applied[0].cells.join(" ").includes("applied"), `the applied row does not paint its state: ${JSON.stringify(applied[0].cells)}`);
      // The preview is one-shot: the same page that painted the table paints the drive tab's own sentence in
      // its place once the token is spent (workspace-global-changes.ts:1267 is that sentence, :1747-1748 drops
      // the state). Presence is asserted, the text is recorded rather than matched, because this walk runs in
      // the browser's default locale and scenario 13 is the one that pins Persian.
      assert(painted.previewRows.length === 0, `the preview table survived the accept: ${JSON.stringify(painted.previewRows)}`);
      assert(painted.previewEmpty !== null, "the drive tab painted neither a preview table nor the one-shot notice");
      await capture(page, "10b-accept-commits-the-previewed-statement");
      return {
        calls, steps: painted.planSteps.length, previewRows: previewSeen.rows, caption: previewSeen.caption,
        previewAfterApply: { rows: painted.previewRows.length, caption: painted.previewCaption, placeholder: painted.previewEmpty },
        fields: beforeFields, applyCalls, committed: committedFields, accept: acceptProof,
      };
    });

    await scenario("11", "the list is the server's: rename, close, reopen brings the new name and revision", async () => {
      await switchTab(page, "change");
      const renamed = `${NAME} R`;
      await typeField(page, "name", renamed);
      const writesBefore = definitionWrites().length;
      await press(page, "save");
      await settle(page, (state) => state.notice.state === "ok", 25000);
      assert(definitionWrites().slice(writesBefore).length === 1, "the rename issued more than one request");
      await closeWindow(page);
      await openWindow(page);
      painted = await settle(page, (state) => state.list.some((row) => row.name === renamed));
      const row = painted.list.find((entry) => entry.id === composedId);
      assert(row.name === renamed, `the reopened list shows ${JSON.stringify(row.name)}`);
      assert(Number(row.revision) >= 3, `the reopened list shows revision ${row.revision} after three saves`);
      await openDefinition(page, composedId);
      const reopened = await settle(page, (state) => state.definitionId === composedId);
      assert(reopened.editorHead.nameValue === renamed, `the editor reopened as ${JSON.stringify(reopened.editorHead.nameValue)}`);
      assert(reopened.statements.length === 2, `the reopened editor shows ${reopened.statements.length} statements`);
      await capture(page, "11-server-truth-after-reopen");
      return { name: row.name, revision: row.revision, statements: reopened.statements.length };
    });

    await scenario("12", "Delete goes through the window and the row leaves the register", async () => {
      // Delete works on the opened specification, so the imported duplicate is Modify'd first — this
      // is Help's Delete button (pages.txt:32208), not a REST call wearing its clothes.
      await switchTab(page, "definitions");
      await openDefinition(page, importedId);
      const opened = await settle(page, (state) => state.definitionId === importedId);
      assert(opened.captions.includes("Delete"), "the opened specification does not offer Help's Delete");
      const writesBefore = definitionWrites().length;
      await press(page, "delete");
      await settle(page, (state) => /Deleted specification/.test(state.notice.text ?? ""), 25000);
      const deletes = definitionWrites().slice(writesBefore);
      assert(deletes.length === 1 && deletes[0].method === "DELETE", `Delete issued ${JSON.stringify(deletes.map((entry) => `${entry.method} ${entry.url}`))}`);
      const body = postedBody(deletes[0]);
      if (body) assert(typeof body.revision === "number", `the delete carried no revision: ${JSON.stringify(body)}`);
      const gone = await api(page, "GET", `${REGISTER}/${encodeURIComponent(importedId)}`);
      assert(gone.status === 404 || gone.body?.code, `the deleted specification is still readable: ${JSON.stringify(gone).slice(0, 160)}`);
      const listed = await settle(page, (state) => state.definitionId === "" && !state.list.some((row) => row.id === importedId));
      assert(!listed.list.some((row) => row.id === importedId), "the deleted row came back in the list");
      assert(listed.definitionId === "", "the window kept showing a specification it had just deleted");
      await capture(page, "12-deleted-from-list");
      importedId = null;
      return { delete: deletes[0].url, goneStatus: gone.status, rows: listed.list.length };
    });

    await scenario("13", "the same register under Persian", async () => {
      await closeWindow(page);
      await pinWorkspaceLanguage(page, "fa");
      await openWindow(page);
      const fa = await settle(page, (state) => state.list.length > 0 || state.listEmpty !== null);
      assert(fa.dir === "rtl", `the window opened with dir=${JSON.stringify(fa.dir)}`);
      assert(fa.captions.some((caption) => /[؀-ۿ]/.test(caption ?? "")), "no Persian caption is painted");
      const persianShare = fa.captions.filter((caption) => /[؀-ۿ]/.test(caption ?? "")).length;
      assert(persianShare >= fa.captions.length - 2, `only ${persianShare} of ${fa.captions.length} captions are Persian: ${JSON.stringify(fa.captions)}`);
      assert((fa.headers ?? []).some((header) => /[؀-ۿ]/.test(header ?? "")), `the table headers stayed English: ${JSON.stringify(fa.headers)}`);
      await openDefinition(page, composedId, fa);
      const editor = await settle(page, (state) => state.definitionId === composedId);
      // The ceilings note is a Modify-tab node, so its Persian form is read from the editor, not the list.
      assert(editor.ceilings !== null && /[؀-ۿ]/.test(editor.ceilings), `the ceilings note is not localised: ${JSON.stringify(editor.ceilings)}`);
      for (const marker of FA_CEILING_MARKERS) {
        assert((editor.ceilings ?? "").includes(marker), `the Persian ceilings note drops ${JSON.stringify(marker)}: ${JSON.stringify(editor.ceilings)}`);
      }
      assert(!(editor.ceilings ?? "").includes(RETIRED_CEILING_MARKER_FA),
        `the Persian ceilings note still claims the retired selection ceiling: ${JSON.stringify(editor.ceilings)}`);
      assert(editor.statements.length === 2, `the Persian editor shows ${editor.statements.length} statements`);
      assert(editor.statements.every((row) => row.parameter !== null), "the Parameter chooser disappeared under rtl");
      await capture(page, "13-persian-register");
      await closeWindow(page);
      await pinWorkspaceLanguage(page, "en");
      return { dir: fa.dir, persianCaptions: persianShare, total: fa.captions.length, statements: editor.statements.length };
    });

    await scenario("14", "a reader's window paints Help's box with no write path, and agrees with its own HTTP read", async () => {
      // Help's reader claim is about the privilege, so the reader has to reach a state where a specification is
      // open: this fixture is saved "Only me", and the register shows a row to another session only under
      // "All Users" or by name (src/construction_pm/global_change_definition.py:386-395). Witness run 50227432177
      // therefore handed the viewer an empty list, nothing was open, and the forced press stopped at the guard
      // that names the missing specification (apps/web/src/workspace-global-changes.ts:1957-1967) instead of the
      // privilege sentence at :1968-1970. Publishing the fixture here is what an admin does; it also puts a third
      // audience value through the same Save path that scenario 9 repaired.
      await openWindow(page);
      // openWindow resolves on the dialog's own [open] attribute, which the shell sets before the
      // register has painted. Run 50234849588 proved the difference: switchTab found no tab strip at all because
      // repair #9 asked for the definitions tab in the same tick the window opened. Wait for the row this claim
      // needs, which is also the precondition the reader's register will be compared against.
      const published0 = await settle(page, (state) => state.list.some((row) => row.id === composedId), 20000);
      assert(published0.tab === "definitions", `the admin register is painted on the ${published0.tab} tab, where no row can be opened`);
      await openDefinition(page, composedId, published0);
      await settle(page, (state) => state.definitionId === composedId);
      await typeField(page, "available_to", "all-users");
      const audienceBefore = await probe(page);
      assert(audienceBefore.editorHead.availableValue === "all-users",
        `the audience select reads ${JSON.stringify(audienceBefore.editorHead.availableValue)} before the save`);
      assert(audienceBefore.editorHead.userType === null, "the user name cell painted for an audience that cannot carry it");
      const publishWrites = apiWrites.length;
      await press(page, "save");
      const published = await settle(page, (state) => /Saved at revision/.test(state.notice.text ?? ""), 25000);
      assert(published.definitionId === composedId, `the Save moved the editor onto ${JSON.stringify(published.definitionId)}`);
      assert(apiWrites.slice(publishWrites).some((entry) => entry.method === "PUT"),
        `the audience change reached the register without a write: ${JSON.stringify(apiWrites.slice(publishWrites))}`);
      const stored = await api(page, "GET", REGISTER + "/" + encodeURIComponent(composedId));
      assert(stored.status === 200 && stored.body?.available_to === "all-users",
        `the register did not publish the fixture to all users -> ${JSON.stringify(stored).slice(0, 200)}`);
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
      const viewerClicked = await page.evaluate(`(() => {
        const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Viewer"));
        if (!button) return false;
        button.click();
        return true;
      })()`);
      assert(viewerClicked, "Viewer login button is missing");
      await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection as a viewer");
      await page.click(`[data-project-id="${PROJECT}"]`);
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows as a viewer");
      await pinWorkspaceLanguage(page, "en");
      const probeRead = await api(page, "GET", REGISTER);
      const writesBefore = apiWrites.length;
      await openWindow(page);
      const reader = await settle(page, (state) => state.canWrite === "false" || state.notice.text !== null, 20000);
      assert(reader.canWrite === "false", `the viewer session is painted as writable: data-can-write=${reader.canWrite}`);
      for (const caption of BOX_CAPTIONS) {
        assert(reader.toolbarLabels.includes(caption), `the reader's box lost Help's caption ${JSON.stringify(caption)}`);
      }
      const disabled = await page.evaluate(`(() => Object.fromEntries([...document.querySelectorAll(${JSON.stringify(`${DIALOG} [data-gchange-export-mode], ${DIALOG} [data-gchange-editor-actions]`)})]
        .flatMap((bar) => [...bar.querySelectorAll("button[data-gchange-action]")])
        .map((b) => [b.dataset.gchangeAction, Boolean(b.disabled)])))()`);
      assert(disabled.new === true && disabled["apply-change"] === true && disabled.import === true,
        `a reader can still press the write controls: ${JSON.stringify(disabled)}`);
      // Export is gated on a specification being open (`exportEnabled = Boolean(state.definition)`), not on
      // the privilege, so the reader claim can only be witnessed after a Modify — pages.txt:32209.
      assert(disabled.export === true, `Export is live with nothing open for any session: ${JSON.stringify(disabled)}`);
      const readerRow = reader.list[0] ?? null;
      let readerExport = { witnessed: false, reason: readerRow ? "the opened row did not paint" : "the register holds nothing this session may read" };
      if (readerRow) {
        await openDefinition(page, readerRow.id);
        const opened = await settle(page, (state) => state.definitionId === readerRow.id);
        assert(opened.canWrite === "false", "the reader session became writable by opening a row");
        const exportLive = await page.evaluate(`(() => Boolean(document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-action="export"]`)}).disabled))()`);
        assert(exportLive === false, `Export stays disabled for a reader on an open specification: ${exportLive}`);
        // Run 50265979718 settled why the reader's Export landed nothing: this realm does expose
        // showSaveFilePicker, and headless Chrome rejects it with AbortError, which the product reports as a
        // declined save (workspace-global-changes.ts:1879-1882). That answer is now asserted instead of waited
        // on for 20s, and the two branches a headed browser can reach are witnessed beside it: the picker
        // handle's bytes through a stand-in handle, then a real file once the realm holds no picker at all.
        // A browser affordance is not a CUBI capability, so substituting it changes no acceptance rule.
        const env14 = await pickerEnv(page);
        const pickerWrap14 = await tracePicker(page);
        const pickerExposed = await page.evaluate("(() => typeof globalThis.showSaveFilePicker === 'function')()");
        const preExport = await probe(page);
        const writesBeforeExport = apiWrites.length;
        const cancelBaseline = downloadState();
        await press(page, "export");
        await sleep(1600);
        const cancelState = await probe(page);
        const pickerTrace14 = await readPickerTrace(page);
        const traceRejected = pickerTrace14.some((entry) => entry.outcome === "rejected");
        const cancelBranch = {
          env: env14, wrap: pickerWrap14, exposed: pickerExposed, rejected: traceRejected,
          export_mode: cancelState.exportMode ?? null,
          notice: String(cancelState.notice?.text ?? "").replace(/\s+/g, " ").slice(0, 90),
          new_events: downloadState().events - cancelBaseline.events,
        };
        assert(pickerTrace14.length > 0 || cancelBranch.wrap === "absent",
          `the reader's Export reached no save branch at all: ${JSON.stringify(cancelBranch).slice(0, 220)}`);
        assert(!(traceRejected && cancelBranch.export_mode === "picker"),
          `a rejected picker still stamped the toolbar as a written export: ${JSON.stringify(cancelBranch).slice(0, 220)}`);
        const scripted14 = await scriptPicker(page);
        await press(page, "export");
        const picked14 = await settle(page, (state) => state.exportMode === "picker", 12000);
        const capture14 = await readPickerCapture(page);
        assert(scripted14 === "armed", `the reader's realm refused the stand-in handle: ${scripted14}`);
        assert(capture14 && !capture14.unparsed && capture14.bytes > 0 && capture14.closed,
          `the reader's picker export carried nothing: ${JSON.stringify(capture14).slice(0, 140)}`);
        assert(/Exported/.test(picked14.notice.text ?? ""),
          `the picker branch painted ${JSON.stringify(picked14.notice.text)} instead of naming the file`);
        const readerDoc = JSON.parse(capture14.text);
        assert(readerDoc.source?.definition_id === readerRow.id,
          `the reader exported ${JSON.stringify(readerDoc.source)} for ${readerRow.id}`);
        assert((readerDoc.specification?.statements ?? []).length === opened.statements.length,
          `the reader's export carried ${(readerDoc.specification?.statements ?? []).length} statements of ${opened.statements.length}`);
        assert(apiWrites.length === writesBeforeExport,
          `the reader's picker export reached the register: ${JSON.stringify(apiWrites.slice(writesBeforeExport).map((entry) => entry.url))}`);
        const dropped14 = await dropPicker(page);
        const beforeExport = downloadState();
        await press(page, "export");
        const landed = await awaitDownload(page, beforeExport, 20000, "s14-reader-export");
        readerExport = {
          witnessed: true,
          name: landed.name,
          // Run 50237548087 lost this claim to a count that could not see an overwrite. Recording which
          // mechanism proved the download keeps the reader's Export witnessed on its own terms.
          proved_by: landed.overwrote ? "same-name overwrite" : "new file",
          export_picker_exposed: pickerExposed,
          picker_wrap: pickerWrap14,
          picker_env: env14,
          cancel_branch: cancelBranch,
          picker_scripted: scripted14,
          picker_capture: { name: capture14.name, bytes: capture14.bytes, writes: capture14.writes, closed: capture14.closed },
          picker_dropped: dropped14,
          picker_trace: pickerTrace14,
          export_mode_before: preExport.exportMode ?? null,
          notice_before: String(preExport.notice?.text ?? "").replace(/\s+/g, " ").slice(0, 80),
          download_events_at_landing: landed.events,
          bytes: landed.bytes,
          mtime: new Date(landed.mtime).toISOString(),
          rows: opened.statements.length,
          writes: apiWrites.slice(writesBeforeExport).map((entry) => `${entry.method} ${entry.url}`),
        };
        assert(readerExport.writes.length === 0, `Exporting a file reached the register: ${JSON.stringify(readerExport.writes)}`);
      }
      if (probeRead.status === 200) {
        assert(reader.list.length > 0 || reader.listEmpty !== null, "the reader's read painted neither rows nor an empty-register line");
      } else {
        assert(reader.tab === null || /could not be read/.test(reader.notice.text ?? "") || reader.listEmpty !== null,
          `the register answered ${probeRead.status} but the window painted no refusal: ${JSON.stringify(reader.notice)}`);
      }
      // The handler is the authority, not the attribute: the button is disabled, so a real click is swallowed
      // by the browser and only a bubbling dispatched event reaches the delegated handler (pages.txt:32207).
      const forcedBefore = apiWrites.length;
      const forcedPressed = await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-action="apply-change"]`)});
        if (!button) return "missing";
        button.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
        return Boolean(button.disabled);
      })()`);
      assert(forcedPressed === true, `the forced Apply Change was not taken through a disabled control: ${forcedPressed}`);
      await sleep(500);
      assert(apiWrites.length === forcedBefore, `the reader's forced Apply Change wrote: ${JSON.stringify(apiWrites.slice(forcedBefore))}`);
      const forced = await probe(page);
      assert(/but applying a change writes/.test(forced.notice.text ?? ""),
        `the forced Apply Change painted ${JSON.stringify(forced.notice.text)} instead of naming the privilege`);
      assert(forced.tab !== "drive", "the refused Apply Change still moved the window onto the drive tab");
      await capture(page, "14-reader-window");
      return { status: probeRead.status, rows: reader.list.length, disabled, writes: apiWrites.length - writesBefore, notice: forced.notice.text, export: readerExport };
    });

    await scenario("15", "Help's pair row holds across the register: two operands paint, both are stored, and leaving the operator drops them", async () => {
      // Scenario 14 hands the browser to the viewer, and every claim below is a write, so the session has to
      // come back the way the harness booted it. Help's Replace procedure (pages.txt:34505-34507) types the
      // text to find and then the Replace With text; this is the window that row is composed in.
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after signing out of the reader session");
      const plannerBack = await page.evaluate(`(() => {
        const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
        if (!button) return false;
        button.click();
        return true;
      })()`);
      assert(plannerBack, "the Planner login button is missing on the way back in");
      await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection as a planner again");
      await page.click(`[data-project-id="${PROJECT}"]`);
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows as a planner again");
      await pinWorkspaceLanguage(page, "en");
      await openWindow(page);
      const writable = await settle(page, (state) => state.canWrite === "true" && state.tab === "definitions");
      assert(writable.open === true, "the register did not reopen for the planner session");

      // The catalogue, not this file, decides that short_name is the row's field: KIND_TEXT's assignment
      // operators are {set, replace_text} (src/construction_pm/global_change_api.py:78-80, :109) and the
      // served list sorts them (src/construction_pm/global_change_definition_api.py:175), which is what makes
      // choosing the field land the row on the pair operator (apps/web/src/workspace-global-changes.ts:2355-2362).
      const catalogue = await serverCatalogue(page);
      const pairSpec = (catalogue.fields ?? []).find((entry) => entry?.name === PAIR_FIELD) ?? null;
      assert(pairSpec?.kind === "text", `the catalogue does not offer ${PAIR_FIELD} as a text field: ${JSON.stringify(pairSpec)}`);
      assert((catalogue.assignment_fields ?? []).includes(PAIR_FIELD), `the register cannot assign ${PAIR_FIELD}: ${JSON.stringify(catalogue.assignment_fields)}`);
      assert(JSON.stringify(pairSpec.assignment_operators) === JSON.stringify(["replace_text", "set"]),
        `${PAIR_FIELD} offers ${JSON.stringify(pairSpec.assignment_operators)} rather than the engine's sorted KIND_TEXT pair`);
      const pairFields = (catalogue.fields ?? [])
        .filter((entry) => entry?.kind === "text" && (entry.assignment_operators ?? []).includes("replace_text"))
        .map((entry) => entry.name);
      assert(pairFields.includes(PAIR_FIELD), `no text field in the catalogue offers replace_text: ${JSON.stringify(pairFields)}`);

      await press(page, "new");
      painted = await settle(page, (state) => state.tab === "change" && state.definitionId === "");
      await typeField(page, "name", PAIR_NAME);
      await setCell(page, "condition", 0, 0, "field", TARGET_FIELD);
      await setCell(page, "condition", 0, 0, "operator", "equals");
      await setCell(page, "condition", 0, 0, "value", report.fixtureTarget);
      await setCell(page, "assignment", 0, 0, "field", PAIR_FIELD);
      const landed = await settle(page, (state) => state.statements[0]?.assignments[0]?.operator === "replace_text");
      const landedRow = landed.statements[0].assignments[0];
      const landedCells = (landedRow.cells ?? []).map((cell) => cell.cell);
      assert(JSON.stringify(landedCells) === JSON.stringify(["assignment-field", "assignment-operator", "assignment-value", "assignment-replace"]),
        `a ${PAIR_FIELD} row paints ${JSON.stringify(landedCells)}, which is not Help's row with the pair's two operands after the operator`);
      assert((landedRow.cells ?? []).every((cell) => ["assignment-field", "assignment-operator"].includes(cell.cell) ? cell.tag === "select" : cell.tag === "input"),
        `the row's cells are ${JSON.stringify((landedRow.cells ?? []).map((cell) => [cell.cell, cell.tag]))}`);
      const labels = Object.fromEntries((landedRow.cells ?? []).map((cell) => [cell.cell, cell.label]));
      assert(labels["assignment-value"] === "Find text" && labels["assignment-replace"] === "Replace with",
        `the two operands are named ${JSON.stringify([labels["assignment-value"], labels["assignment-replace"]])}, not Help's names at pages.txt:34505-34507`);
      assert(landedRow.value === "" && (landedRow.replace ?? "") === "", `the freshly landed pair row is not blank: ${JSON.stringify([landedRow.value, landedRow.replace])}`);

      // The first save types only the text to find. The engine treats an empty replace as a deletion
      // (src/construction_pm/global_change_api.py:329-346) and the client's guard refuses an empty find only
      // (apps/web/src/workspace-global-changes.ts:336-343), so this half states which of the two is optional.
      await setCell(page, "assignment", 0, 0, "value", PAIR_FIND);
      const typed = await settle(page, (state) => state.statements[0]?.assignments[0]?.value === PAIR_FIND);
      assert((typed.statements[0].assignments[0].replace ?? "") === "", "typing the first operand moved text into the second cell");
      const emptyWrites = definitionWrites().length;
      await press(page, "save");
      const saved = await settle(page, (state) => state.definitionId !== "" && state.notice.state === "ok", 25000);
      const posts = definitionWrites().slice(emptyWrites);
      assert(posts.length === 1 && posts[0].method === "POST", `the pair Save issued ${JSON.stringify(posts.map((entry) => `${entry.method} ${entry.url}`))}`);
      replaceId = saved.definitionId;
      const body = postedBody(posts[0]);
      const wireRow = ((body?.statements ?? [])[0]?.action?.assignments ?? [])[0] ?? null;
      assert(JSON.stringify(wireRow) === JSON.stringify({ field: PAIR_FIELD, operator: "replace_text", value: { find: PAIR_FIND, replace: "" } }),
        `the pair went out as ${JSON.stringify(wireRow)} - the wire shape is the contract's own (apps/web/src/global-change-contract.ts:307-318)`);

      // An empty text to find is the half that can never match, and the window must refuse it where it stands
      // rather than pay a request for the engine's answer.
      await setCell(page, "assignment", 0, 0, "value", "");
      const refusedWrites = definitionWrites().length;
      await press(page, "save");
      await sleep(500);
      const refused = await probe(page);
      assert(definitionWrites().length === refusedWrites, `a replace_text row with no text to find still reached the register: ${JSON.stringify(definitionWrites().slice(refusedWrites).map((entry) => `${entry.method} ${entry.url}`))}`);
      assert(refused.notice.state === "warn" && /not valid for its field/.test(refused.notice.text ?? ""),
        `the empty find painted ${JSON.stringify(refused.notice)} instead of the engine's own refusal`);
      assert(/statement 1/.test(refused.notice.text ?? ""), `the refusal does not say which statement it refuses: ${JSON.stringify(refused.notice.text)}`);
      assert(refused.definitionId === replaceId, `the refused Save moved the editor onto ${JSON.stringify(refused.definitionId)}`);

      // Now the second operand, and the read-back has to carry both halves rather than one.
      await setCell(page, "assignment", 0, 0, "value", PAIR_FIND);
      await setCell(page, "assignment", 0, 0, "replace", PAIR_PUT);
      const bothTyped = await settle(page, (state) => {
        const row = state.statements[0]?.assignments[0];
        return row?.value === PAIR_FIND && row?.replace === PAIR_PUT;
      });
      assert((bothTyped.statements[0].assignments[0].cells ?? []).filter((cell) => cell.cell === "assignment-replace").length === 1,
        "typing the second operand painted a second pair cell");
      // The window's own success sentence carries the revision it just wrote (:1464), so the second Save is
      // settled by a notice that differs from the first one's rather than by a state the first Save already
      // left painted - settling on state === "ok" here would return in the tick before the PUT went out.
      const putWrites = definitionWrites().length;
      await press(page, "save");
      const putSaved = await settle(page, (state) => /Saved at revision/.test(state.notice.text ?? "") && state.notice.text !== saved.notice.text, 25000);
      assert(/^Saved at revision \d+$/.test(putSaved.notice.text ?? ""), `the pair Save did not paint the register's revision sentence: ${JSON.stringify(putSaved.notice.text)}`);
      const puts = definitionWrites().slice(putWrites);
      assert(puts.length === 1 && puts[0].method === "PUT", `the second operand reached the register as ${JSON.stringify(puts.map((entry) => `${entry.method} ${entry.url}`))}`);
      const server = await serverDefinition(page, replaceId);
      const stored = statementTriples(server);
      assert(triplesKey(stored) === triplesKey([{ match: "all", conditions: [`${TARGET_FIELD} equals ${report.fixtureTarget}`],
        assignments: [`${PAIR_FIELD} replace_text ${PAIR_FIND}=>${PAIR_PUT}`] }]),
        `the register stored ${JSON.stringify(stored)} for a row composed as ${PAIR_FIELD} replace_text ${PAIR_FIND}=>${PAIR_PUT}`);
      const storedPair = server.statements?.[0]?.action?.assignments?.[0]?.value ?? null;
      assert(storedPair?.find === PAIR_FIND && storedPair?.replace === PAIR_PUT,
        `the register kept ${JSON.stringify(storedPair)} where the row was composed as ${PAIR_FIND} then ${PAIR_PUT}`);

      // Close and reopen: the repaint reads the pair out of the stored document, which is the half CB-66b
      // booked as open - before this, a reopened replace_text row painted a blank value and its next Save
      // quietly posted a scalar, so the statement changed kind without anyone asking.
      await closeWindow(page);
      await openWindow(page);
      const listed = await settle(page, (state) => state.list.some((row) => row.id === replaceId), 25000);
      assert(listed.list.some((row) => row.name === PAIR_NAME), `the pair fixture is not in the register list: ${JSON.stringify(listed.list.map((row) => row.name))}`);
      await openDefinition(page, replaceId, listed, PAIR_NAME);
      const reopened = await settle(page, (state) => state.definitionId === replaceId && (state.statements[0]?.assignments[0]?.cells ?? []).length === 4, 25000);
      const reopenedRow = reopened.statements[0].assignments[0];
      assert(reopenedRow.field === PAIR_FIELD && reopenedRow.operator === "replace_text",
        `the reopened row reads ${JSON.stringify([reopenedRow.field, reopenedRow.operator])}`);
      assert(reopenedRow.value === PAIR_FIND && reopenedRow.replace === PAIR_PUT,
        `the reopened row paints ${JSON.stringify([reopenedRow.value, reopenedRow.replace])} of the pair it was stored with`);
      const reopenedLabels = Object.fromEntries((reopenedRow.cells ?? []).map((cell) => [cell.cell, cell.label]));
      assert(reopenedLabels["assignment-value"] === "Find text" && reopenedLabels["assignment-replace"] === "Replace with",
        `the reopened operands are named ${JSON.stringify([reopenedLabels["assignment-value"], reopenedLabels["assignment-replace"]])}`);
      await capture(page, "15-pair-row-round-trip");

      // Leaving the pair operator has to take the second cell and the second operand with it, on the painted
      // row and on the wire: a row that keeps a hidden pair is a row that saves as something it does not show.
      await setCell(page, "assignment", 0, 0, "operator", "set");
      const scalar = await settle(page, (state) => state.statements[0]?.assignments[0]?.operator === "set");
      const scalarRow = scalar.statements[0].assignments[0];
      assert(JSON.stringify((scalarRow.cells ?? []).map((cell) => cell.cell)) === JSON.stringify(["assignment-field", "assignment-operator", "assignment-value"]),
        `dropping replace_text left the cells ${JSON.stringify((scalarRow.cells ?? []).map((cell) => cell.cell))}`);
      assert(scalarRow.replace === null, `the scalar row still paints a second operand reading ${JSON.stringify(scalarRow.replace)}`);
      assert(scalarRow.value === PAIR_FIND, `switching the operator moved the first operand to ${JSON.stringify(scalarRow.value)}`);
      const dropWrites = definitionWrites().length;
      await press(page, "save");
      const dropSaved = await settle(page, (state) => /Saved at revision/.test(state.notice.text ?? "") && state.notice.text !== putSaved.notice.text, 25000);
      assert(/^Saved at revision \d+$/.test(dropSaved.notice.text ?? ""), `the dropped-pair Save did not paint the register's revision sentence: ${JSON.stringify(dropSaved.notice.text)}`);
      const dropped = definitionWrites().slice(dropWrites);
      assert(dropped.length === 1, `the dropped pair cost ${JSON.stringify(dropped.map((entry) => `${entry.method} ${entry.url}`))}`);
      const droppedBody = postedBody(dropped[0]);
      const droppedRow = ((droppedBody?.statements ?? [])[0]?.action?.assignments ?? [])[0] ?? null;
      assert(JSON.stringify(droppedRow) === JSON.stringify({ field: PAIR_FIELD, operator: "set", value: PAIR_FIND }),
        `a row that no longer paints the pair posted ${JSON.stringify(droppedRow)}`);
      const afterDrop = statementTriples(await serverDefinition(page, replaceId));
      assert(triplesKey(afterDrop) === triplesKey([{ match: "all", conditions: [`${TARGET_FIELD} equals ${report.fixtureTarget}`],
        assignments: [`${PAIR_FIELD} set ${PAIR_FIND}`] }]),
        `the register kept ${JSON.stringify(afterDrop)} after the pair operator was dropped`);
      await capture(page, "15-pair-row-dropped");
      return { id: replaceId, cells: (landedRow.cells ?? []).map((cell) => [cell.cell, cell.tag, cell.label]),
        pairFields, wireRow, refusedNotice: refused.notice.text, stored, reopened: [reopenedRow.value, reopenedRow.replace],
        droppedRow, afterDrop };
    });

    await scenario("16", "the report takes a row selection, and Commit Changes writes only the ticked row", async () => {
      // Help p.19 step 5 of "Preview Global Change in a report" is a selection, not a formality:
      // "Select the rows to apply to your data." (pages.txt:23937). The python suite proves the engine
      // honours the list; only a browser can prove that the tick the operator pressed *is* the list that
      // goes out, that the unticked row keeps both its value and its record revision, and that the
      // register's own run detail then names one entry where the report painted two.
      await switchTab(page, "definitions");
      await press(page, "new");
      await settle(page, (state) => state.tab === "change" && state.definitionId === "");
      await typeField(page, "name", SEL_NAME);
      const activities = await api(page, "GET", `${P6}/activities`);
      assert(activities.status === 200 && Array.isArray(activities.body?.activities), `activity read -> ${JSON.stringify(activities).slice(0, 200)}`);
      const pool = activities.body.activities.map((entry) => entry.activity ?? entry).filter(Boolean)
        .filter((row) => /not started/i.test(String(row.status ?? row.status_code ?? "")))
        .filter((row) => Number.isFinite(Number(row.duration_value)))
        .map((row) => row.activity_id).filter(Boolean);
      const keep = report.fixtureTarget;
      const drop = pool.filter((id) => id !== keep).sort((left, right) => String(left).localeCompare(String(right)))[0];
      assert(keep && drop, `the selection fixture needs two writable activities, the pool is ${JSON.stringify(pool.slice(0, 6))} and the target is ${JSON.stringify(keep)}`);
      await setMatch(page, 0, "any");
      await setCell(page, "condition", 0, 0, "field", TARGET_FIELD);
      await setCell(page, "condition", 0, 0, "operator", "equals");
      await setCell(page, "condition", 0, 0, "value", keep);
      await press(page, "add-condition", 0);
      await setCell(page, "condition", 0, 1, "field", TARGET_FIELD);
      await setCell(page, "condition", 0, 1, "operator", "equals");
      await setCell(page, "condition", 0, 1, "value", drop);
      await setCell(page, "assignment", 0, 0, "field", FIRST_ASSIGN);
      await setCell(page, "assignment", 0, 0, "operator", "add");
      await setCell(page, "assignment", 0, 0, "value", "2");
      const composed16 = await settle(page, (state) => {
        const row = state.statements[0];
        return row?.parameter === "any" && (row?.conditions ?? []).length === 2 && row?.assignments?.[0]?.value === "2";
      });
      const wantedConditions = [`${TARGET_FIELD} equals ${keep}`, `${TARGET_FIELD} equals ${drop}`];
      const paintedConditions = composed16.statements[0].conditions.map((row) => `${row.field} ${row.operator} ${row.value}`);
      assert(JSON.stringify(paintedConditions) === JSON.stringify(wantedConditions), `the two-condition row reads ${JSON.stringify(paintedConditions)}`);
      const selWrites = definitionWrites().length;
      await press(page, "save");
      const savedSel = await settle(page, (state) => state.definitionId !== "" && state.notice.state === "ok", 25000);
      selectionId = savedSel.definitionId;
      const selPosts = definitionWrites().slice(selWrites);
      assert(selPosts.length === 1 && selPosts[0].method === "POST", `the selection fixture Save issued ${JSON.stringify(selPosts.map((entry) => `${entry.method} ${entry.url}`))}`);
      const storedSel = statementTriples(await serverDefinition(page, selectionId));
      assert(triplesKey(storedSel) === triplesKey([{ match: "any", conditions: wantedConditions, assignments: [`${FIRST_ASSIGN} add 2`] }]),
        `the register stored ${JSON.stringify(storedSel)} for a statement composed as any/${JSON.stringify(wantedConditions)}`);

      const readRow = async (id) => {
        const got = await api(page, "GET", `${P6}/activities/${encodeURIComponent(id)}`);
        assert(got.status === 200, `activity read ${id} -> ${JSON.stringify(got).slice(0, 160)}`);
        const row = got.body?.activity ?? {};
        return { duration: row.duration_value ?? null, revision: row.record_revision ?? row.revision ?? null };
      };
      const beforeRows = { [keep]: await readRow(keep), [drop]: await readRow(drop) };
      assert(typeof beforeRows[keep].revision === "number" && typeof beforeRows[drop].revision === "number",
        `the activity payload carries no record revision to compare: ${JSON.stringify(beforeRows)}`);

      await openDefinition(page, selectionId, savedSel, SEL_NAME);
      await press(page, "apply-change");
      const report16 = await pollUntil(page, (state) => state.previewTick.length >= 2, 25000);
      assert(report16.previewTick.length === 2, `the report painted ${report16.previewTick.length} rows for a two-activity statement: caption ${JSON.stringify(report16.previewCaption)}, placeholder ${JSON.stringify(report16.previewEmpty)}, steps ${JSON.stringify(report16.planSteps.map((step) => [step.position, step.state]))}`);
      assert([keep, drop].every((id) => report16.previewTick.some((row) => row.id === id)), `the report rows are ${JSON.stringify(report16.previewTick.map((row) => row.id))}, expected ${JSON.stringify([keep, drop])}`);
      // Step 5 starts from Help's own default: every row of the report is offered as selected, both in the
      // row's stamp and in the box the operator sees, and the caption counts them.
      assert(report16.previewTick.every((row) => row.selected === true && row.box?.checked === true && row.box.disabled === false),
        `a fresh report is not fully ticked: ${JSON.stringify(report16.previewTick.map((row) => [row.id, row.selected, row.box]))}`);
      assert(report16.previewTick.every((row) => (row.box?.label ?? "").startsWith("Commit this row")),
        `the row tick is not labelled as the commit it drives: ${JSON.stringify(report16.previewTick.map((row) => row.box?.label))}`);
      assert(report16.previewShown === "2" && report16.previewTotal === "2", `the table stamps ${JSON.stringify([report16.previewShown, report16.previewTotal])} of 2 rows`);
      assert(/2 selected/.test(report16.previewCaption ?? ""), `the caption does not count the ticks: ${JSON.stringify(report16.previewCaption)}`);
      assert(report16.selectAll?.checked === true && report16.selectAll.label === "Select every row of the report",
        `the header tick reads ${JSON.stringify(report16.selectAll)}`);
      assert(report16.reportBar?.count === "Rows selected: 2 / 2", `the report toolbar counts ${JSON.stringify(report16.reportBar?.count)}`);
      const bar16 = Object.fromEntries((report16.reportBar?.buttons ?? []).map((entry) => [entry.action, entry]));
      // Help names both buttons of steps 6 and 7, and this build states which one is which rather than
      // paraphrasing them away.
      assert(bar16["save-report"]?.caption === "Save to File" && bar16["cancel-preview"]?.caption === "Cancel Changes",
        `the report toolbar's captions are ${JSON.stringify((report16.reportBar?.buttons ?? []).map((entry) => [entry.action, entry.caption]))}, not Help's :23938/:23940 words`);
      assert(bar16["save-report"]?.disabled === false && bar16["cancel-preview"]?.disabled === false, "a report button is inert while the report is on screen");
      const live16 = (report16.applySteps ?? []).filter((row) => row.disabled === false);
      assert(live16.length === 1 && live16[0].caption === "Commit Changes", `the commit control reads ${JSON.stringify(report16.applySteps)} with a full selection`);

      // The press itself: the checkbox, not a scripted state mutation. A tick that only moved the Set
      // would leave the painted box checked and the report still counting two rows.
      const tickProof = await clickVisible(page, rowTickSelector(drop));
      const unticked = await settle(page, (state) => state.previewTick.some((row) => row.id === drop && row.selected === false));
      assert(unticked.previewTick.find((row) => row.id === keep)?.selected === true, `unticking ${drop} moved the other row too: ${JSON.stringify(unticked.previewTick.map((row) => [row.id, row.selected]))}`);
      assert(unticked.previewTick.find((row) => row.id === drop)?.box?.checked === false, `the box stayed painted checked: ${JSON.stringify(unticked.previewTick.find((row) => row.id === drop)?.box)}`);
      assert(unticked.previewShown === "1" && /1 selected/.test(unticked.previewCaption ?? ""), `the table reads ${JSON.stringify([unticked.previewShown, unticked.previewCaption])} after one untick`);
      assert(unticked.reportBar?.count === "Rows selected: 1 / 2", `the toolbar still counts ${JSON.stringify(unticked.reportBar?.count)}`);
      assert(unticked.selectAll?.checked === false, "the header tick still reads all-selected with one row unticked");
      const live16b = (unticked.applySteps ?? []).filter((row) => row.disabled === false);
      assert(live16b.length === 1, `a partial selection leaves the commit live for ${live16b.length} steps: ${JSON.stringify(unticked.applySteps)}`);

      const historyBefore16 = await api(page, "GET", ENGINE);
      const priorIds = new Set(((historyBefore16.body?.runs) ?? []).map((run) => run.run_id));
      const writesBefore16 = apiWrites.length;
      const commitProof = await clickVisible(page, `${DIALOG} [data-gchange-step="${live16b[0].position}"] [data-gchange-action="apply-step"]`);
      const done16 = await settle(page, (state) => state.planSteps.some((step) => step.state === "applied"), 30000);
      assert(done16.planSteps.filter((step) => step.state === "applied").length === 1, `the commit marked ${JSON.stringify(done16.planSteps.map((step) => [step.position, step.state]))}`);
      const applyBody = postedBody(apiWrites.slice(writesBefore16).find((entry) => entry.method === "POST" && entry.url === ENGINE) ?? {});
      assert(applyBody !== null, `CDP carried no apply body: ${JSON.stringify(apiWrites.slice(writesBefore16).map((entry) => `${entry.method} ${entry.url}`))}`);
      assert(JSON.stringify(applyBody?.selected_activity_ids) === JSON.stringify([keep]),
        `the commit posted ${JSON.stringify(applyBody?.selected_activity_ids)} where only ${keep} was ticked`);
      assert(typeof applyBody?.preview_token === "string" && applyBody.preview_token.length > 0, `the commit posted no token: ${JSON.stringify(applyBody).slice(0, 160)}`);
      const afterRows = { [keep]: await readRow(keep), [drop]: await readRow(drop) };
      // Both readings come off the engine as strings ("10"), which is why CI run 51736557003 went red here
      // while the write was correct: `"12" === Number("10") + 2` is false for every product, so this
      // assertion could not have passed however the ticked row behaved. Cast both sides, so the compare is
      // the arithmetic Help's "add" operator describes and not a type accident.
      assert(Number(afterRows[keep].duration) === Number(beforeRows[keep].duration) + 2,
        `the ticked row did not take the statement's own change: ${JSON.stringify({ beforeRows, afterRows })}`);
      assert(afterRows[keep].revision === beforeRows[keep].revision + 1,
        `the ticked row's record revision moved by ${JSON.stringify([beforeRows[keep].revision, afterRows[keep].revision])}`);
      // The claim CB-68 exists for, in its strongest form: the row nobody ticked is the row nobody wrote.
      assert(afterRows[drop].duration === beforeRows[drop].duration && afterRows[drop].revision === beforeRows[drop].revision,
        `the unticked row was written: ${JSON.stringify({ before: beforeRows[drop], after: afterRows[drop] })}`);

      // And the register's own audit trail agrees with the browser rather than with the request: the run
      // is read back through the window's Runs tab, opened with its Open control.
      await switchTab(page, "runs");
      const listed16 = await settle(page, (state) => state.runRows.some((row) => !priorIds.has(row.id)), 20000);
      const newRun = listed16.runRows.find((row) => !priorIds.has(row.id)) ?? null;
      assert(newRun !== null, `no new run appeared after the commit: ${JSON.stringify(listed16.runRows.map((row) => [row.id, row.status, row.cells?.[6]]))}`);
      await clickVisible(page, `${DIALOG} [data-gchange-action="open-run"][data-run-id="${newRun.id}"]`);
      const opened16 = await settle(page, (state) => state.runEntries.length > 0, 20000);
      assert(JSON.stringify(opened16.runEntries) === JSON.stringify([keep]),
        `the stored run of a one-row selection holds ${JSON.stringify(opened16.runEntries)}: ${JSON.stringify(newRun.cells)}`);
      assert(newRun.cells?.[5] === "2" && newRun.cells?.[6] === "1",
        `the run row reads matched ${JSON.stringify(newRun.cells?.[5])} / affected ${JSON.stringify(newRun.cells?.[6])}, so the narrowing is not in the trail: ${JSON.stringify(newRun.cells)}`);
      await switchTab(page, "drive");
      await capture(page, "16-report-row-selection");
      return {
        keep, drop, beforeRows, afterRows, posted: applyBody, tickProof, commitProof,
        run: newRun.id, runCells: newRun.cells, entries: opened16.runEntries, caption: unticked.previewCaption,
      };
    });

    await scenario("17", "Save to File lands the report as a real ASCII document that carries the tick state", async () => {
      // "To save the report, click Save to File and type a name for the report. The report saves as an
      // ASCII document." (pages.txt:23938-23939). The unit test covers the picker branch
      // (apps/web/src/workspace-global-changes.test.ts:1597-1622); this is the anchor branch, measured on
      // the bytes the download directory really holds rather than on a page-side capture, so "ASCII" is
      // measured rather than asserted.
      const env17 = await pickerEnv(page);
      await openDefinition(page, selectionId, null, SEL_NAME);
      await press(page, "apply-change");
      const report17 = await pollUntil(page, (state) => state.previewTick.length >= 2, 25000);
      assert(report17.previewTick.length === 2, `the second report painted ${report17.previewTick.length} rows: ${JSON.stringify(report17.previewCaption)}`);
      const drop17 = report17.previewTick[1].id;
      await clickVisible(page, rowTickSelector(drop17));
      const primed17 = await settle(page, (state) => state.previewTick.filter((row) => row.selected).length === 1);
      const kept17 = primed17.previewTick.filter((row) => row.selected).map((row) => row.id);
      const writesBefore17 = apiWrites.length;
      // The realm this press runs in is not the realm scenario 4 pressed in. CI run 51738696916 arrived here
      // with Chrome's native `showSaveFilePicker` restored — scenario 14's reader login hands the document back
      // to the prototype method — so headless Chrome rejected the save with AbortError and the window answered
      // with Help's declined-save sentence, "Report not saved; nothing was written.", and no file. That answer
      // is the product being right (workspace-global-changes.ts:2215-2220), so the harness has to neutralise
      // the realm before it can measure the anchor branch, exactly as scenario 14 does at :1741.
      const dropped17 = await dropPicker(page);
      const realm17 = await pickerEnv(page);
      assert(realm17.type === "undefined", `the anchor branch needs a picker-less realm; the drop measured ${JSON.stringify([dropped17, realm17])}`);
      const before17 = downloadState(reportFiles);
      // Measured rather than bare, for the reason scenario 18 spells out: run 51740376448 showed what a
      // report-toolbar press really is when the dialog has clipped that toolbar out of its own box.
      const saveProof17 = await clickVisible(page, `${DIALOG} [data-gchange-action="save-report"]`);
      assert(saveProof17.disabled === false, `Save to File was painted disabled: ${JSON.stringify(saveProof17)}`);
      const landed17 = await awaitDownload(page, before17, 20000, "s17-report", reportFiles);
      const path17 = join(downloadDir, landed17.name);
      const bytes = readFileSync(path17);
      const text = bytes.toString("utf8");
      // The document is ASCII at the byte level, which is the only reading of Help's sentence that can be
      // falsified: a Persian label inside the row would otherwise ride through in UTF-8 and still look
      // right in the window.
      const outside = [...bytes].filter((byte) => !(byte === 0x0a || (byte >= 0x20 && byte <= 0x7e)));
      assert(outside.length === 0, `the saved report is not an ASCII document: ${outside.length} byte(s) outside \\n and 0x20-0x7e, first ${JSON.stringify(outside.slice(0, 6))} in ${landed17.name}`);
      assert(text.startsWith("GLOBAL CHANGE REPORT\n==="), `the document opens with ${JSON.stringify(text.slice(0, 40))}`);
      assert(/^Selected: 1 of 2 rows$/m.test(text), `the document does not carry the tick count: ${JSON.stringify(text.split("\n").filter((line) => /Selected|Preview/.test(line)))}`);
      // The column legend must not read as a row: this count is the witness of step 5's tick state, and a
      // legend line that opened like a mark would be counted as a third row of a two-row report.
      const legend17 = (text.split("\n").find((line) => line.includes("ACTIVITY")) ?? "").trim();
      assert(legend17.length > 0, "the saved document has no column legend");
      assert(!/^\[(X| )\]/.test(legend17), `the legend reads as a row line: ${JSON.stringify(legend17)}`);
      const marks = text.split("\n").filter((line) => /^\[(X| )\] /.test(line));
      assert(marks.length === 2, `the document carries ${marks.length} row lines for a 2-row report: ${JSON.stringify(marks)}`);
      const tickedLines = marks.filter((line) => line.startsWith("[X] "));
      assert(tickedLines.length === 1 && tickedLines[0].includes(String(kept17[0])), `the [X] marks do not name the ticked row: ${JSON.stringify(marks)}`);
      assert(marks.some((line) => line.startsWith("[ ] ") && line.includes(String(drop17))), `the unticked row is not marked [ ]: ${JSON.stringify(marks)}`);
      assert(marks.every((line) => / rev \d+$/.test(line)), `a row line does not end with the record revision the report painted: ${JSON.stringify(marks)}`);
      assert(/Preview: 2 matched, \d+ unchanged, 2 rows shown/.test(text), `the counts line reads ${JSON.stringify((text.match(/Preview: .*/) ?? ["none"])[0])}`);
      assert(/appear as \\uXXXX escapes/.test(text), `the document does not state its own escaping convention: ${JSON.stringify(text.slice(-160))}`);
      const state17 = await probe(page);
      assert(state17.reportBar?.mode === "anchor", `the toolbar stamps the save branch as ${JSON.stringify(state17.reportBar?.mode)}`);
      assert(/^E2E-GC-sel-[0-9A-Z]+-statement-1\.txt$/.test(landed17.name), `the report landed as ${JSON.stringify(landed17.name)}`);
      assert(landed17.bytes > 0 && landed17.bytes === bytes.length, `the download reports ${landed17.bytes} bytes and the file holds ${bytes.length}`);
      assert((state17.notice.text ?? "").includes(landed17.name), `the notice after a save reads ${JSON.stringify(state17.notice.text)}`);
      // A save is not a commit: the same realm, the same report, and no run posted for it.
      const calls17 = apiWrites.slice(writesBefore17).map((entry) => `${entry.method} ${entry.url.replace(REGISTER, "<register>").replace(ENGINE, "<engine>")}`);
      assert(calls17.length === 0, `Save to File reached the server: ${JSON.stringify(calls17)}`);
      assert((await probe(page)).previewTick.length === 2, "saving the report dropped the report it saved");
      copyFileSync(path17, join(evidenceDir, "global-change-report.txt"));
      await capture(page, "17-ascii-report-saved");
      return {
        file: landed17.name, bytes: bytes.length, marks, kept: kept17, dropped: drop17,
        mode: state17.reportBar?.mode, pickerEnv: env17, pickerDrop: dropped17, pickerRealm: realm17.type,
        saveProof: saveProof17,
        notice: state17.notice.text,
        head: text.split("\n").slice(0, 10),
      };
    });

    await scenario("18", "Cancel Changes drops the report and writes nothing at all", async () => {
      // The other half of Help's step 7 (:23940-23941): "to cancel the Global Change and return the data to
      // its original state, click Cancel Changes". v1 has no revert, because a report that was never
      // committed never wrote anything - which is exactly what this scenario measures, row by row.
      await openDefinition(page, selectionId, null, SEL_NAME);
      const read18 = async (id) => {
        const got = await api(page, "GET", `${P6}/activities/${encodeURIComponent(id)}`);
        return { duration: got.body?.activity?.duration_value ?? null, revision: got.body?.activity?.record_revision ?? got.body?.activity?.revision ?? null };
      };
      await press(page, "apply-change");
      const report18 = await pollUntil(page, (state) => state.previewTick.length >= 2, 25000);
      assert(report18.previewTick.length === 2, `the report painted ${report18.previewTick.length} rows before the cancel: ${JSON.stringify(report18.previewCaption)}`);
      const rows18 = report18.previewTick.map((row) => row.id);
      const before18 = {};
      for (const id of rows18) before18[id] = await read18(id);
      const writesBefore18 = apiWrites.length;
      const engineBefore18 = enginePosts().length;
      // press() refuses a disabled control but cannot say whether a pointer could reach an enabled one:
      // Page.realClick (apps/web/e2e/preview-e2e.mjs:5358) dispatches at the element's own rect without
      // scrolling, and public/styles.css:3775-3783 holds this dialog to max-height:80vh, so a report that
      // runs plan table + preview table + toolbar paints its Cancel Changes below the clipped box. CI run
      // 51740376448 measured exactly that: the press found the button live and enabled, the pointer landed
      // under the dialog, and the scenario died as a bare SETTLE_TIMEOUT with the notice still reading
      // "Preview of statement 1: 2 matched" - the same fault class this file already documents for the Run
      // Plan's Apply button at :491-498. clickVisible scrolls, then refuses to click unless the point it
      // would click resolves to the button itself, so the artifact names the geometry either way.
      const cancelProof = await clickVisible(page, `${DIALOG} [data-gchange-action="cancel-preview"]`);
      assert(cancelProof.disabled === false, `Cancel Changes was painted disabled: ${JSON.stringify(cancelProof)}`);
      const cancelled = await settle(page, (state) => state.previewTick.length === 0 && state.previewEmpty !== null, 20000);
      assert(cancelled.reportBar === null, "the report toolbar survived the report it belonged to");
      assert((cancelled.applySteps ?? []).every((row) => row.disabled === true), `a step still offers commit after the cancel: ${JSON.stringify(cancelled.applySteps)}`);
      const calls18 = apiWrites.slice(writesBefore18).map((entry) => `${entry.method} ${entry.url.replace(REGISTER, "<register>").replace(ENGINE, "<engine>")}`);
      assert(enginePosts().length === engineBefore18, `Cancel Changes posted a run: ${JSON.stringify(calls18)}`);
      assert(/Report cancelled: 2 selected row\(s\) were not committed/.test(cancelled.notice.text ?? ""),
        `the cancel sentence is ${JSON.stringify(cancelled.notice.text)}`);
      assert(/preview writes nothing/.test(cancelled.notice.text ?? ""), `the cancel sentence does not say why the data is safe: ${JSON.stringify(cancelled.notice.text)}`);
      const after18 = {};
      for (const id of rows18) after18[id] = await read18(id);
      assert(JSON.stringify(after18) === JSON.stringify(before18),
        `the cancelled report had already moved a row: ${JSON.stringify({ before18, after18 })}`);
      // And the guard that stands behind the button, stated as what the served window really does. The
      // control is painted by the report itself - renderReportToolbar is called from renderPreviewTable's
      // preview branch (apps/web/src/workspace-global-changes.ts:1446) - so dropping the report removes
      // Cancel Changes with it, and the window has no press left that could pretend to cancel something.
      // run 51740376448 proved the harness's old second press could never find a control; the sentence at
      // workspace-global-changes.ts:2253 is the handler's contract for a click that arrives with no report,
      // and its witness now lives where such a click can be dispatched: the scripted leg
      // "CB-68f a cancel with no report on screen refuses in words" in
      // apps/web/src/workspace-global-changes.test.ts.
      const guard18 = await probe(page);
      assert(guard18.reportBar === null, "the report toolbar survived the cancel that dropped it");
      assert(!guard18.captions.includes("Cancel Changes"), `Cancel Changes is still painted for a dropped report: ${JSON.stringify(guard18.captions)}`);
      assert(guard18.notice.text === cancelled.notice.text, `the dropped report went on talking: ${JSON.stringify(guard18.notice.text)}`);
      assert(apiWrites.length === writesBefore18, `the cancel reached the server: ${JSON.stringify(apiWrites.slice(writesBefore18).map((entry) => `${entry.method} ${entry.url.replace(REGISTER, "<register>").replace(ENGINE, "<engine>")}`))}`);
      await capture(page, "18-cancel-changes");
      return {
        rows: rows18, before: before18, after: after18, notice: cancelled.notice.text, calls: calls18,
        cancelProof, guard: "cancel_control_drops_with_the_report", guardCaptions: guard18.captions,
      };
    });

    report.status = "passed";
  } finally {
    // Best-effort cleanup, outside the scenario list so a red scenario cannot orphan a fixture.
    const survivorIds = [composedId, importedId, replaceId, selectionId].filter(Boolean);
    if (survivorIds.length) {
      const cleanup = await page.evaluate(`(async () => {
        const out = [];
        for (const id of ${JSON.stringify(survivorIds)}) {
          const read = await fetch(${JSON.stringify(REGISTER)} + "/" + encodeURIComponent(id), { headers: { "Content-Type": "application/json" } });
          if (read.status !== 200) { out.push({ id, read: read.status }); continue; }
          const doc = await read.json();
          const gone = await fetch(${JSON.stringify(REGISTER)} + "/" + encodeURIComponent(id), {
            method: "DELETE",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ revision: doc.revision }),
          });
          out.push({ id, read: 200, delete: gone.status });
        }
        return out;
      })()`, { awaitPromise: true }).catch((error) => [{ error: String(error) }]);
      report.cleanup = cleanup;
    }
    report.finishedAt = new Date().toISOString();
    report.status = scenarios.some((entry) => entry.status === "fail") ? "failed" : report.status ?? "failed";
    writeReport();
    log(`\nEvidence: ${join(evidenceDir, "global-change-v26.json")}`);
    log(`status ${report.status} passed ${report.passed} failed ${report.failed} definitionWrites ${definitionWrites().length} enginePosts ${enginePosts().length} userReads ${userReads().length} exceptions ${exceptions.length} consoleErrors ${consoleErrors.length} 5xx ${apiFailures.length} dirty ${appsWebStatusAtCapture.length} duplicateFrames ${screenshots.length - new Set(Object.values(screenshotDigests)).size}`);
    await page.cdp.close?.();
    chrome.child?.kill?.();
    if (runtime) await runtime.stop();
  }

  return report;
}

/** Opens a listed specification through Help's Modify action. */
async function openDefinition(page, id, state = null, name = NAME) {
  // The listed rows and Help's Find box are both painted on the definitions tab (apps/web/src/workspace-global-changes.ts:871),
  // and a scenario can arrive here from the editor or the drive tab. Switch first: run 50212381698 lost scenario 8
  // to a lookup that could never have seen the row, and to a fallback filter that is not on that tab either.
  await switchTab(page, "definitions");
  const found = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-action="open"][data-definition-id="${id}"]`)});
    if (button) { button.click(); return "row"; }
    return "absent";
  })()`);
  if (found === "absent") {
    // The list is paginated and the fixture is the newest row, but a reader run or a re-run can
    // bury it: filter by the fixture name first, which is Help's Find box, then press Modify.
    const viaQuery = await page.evaluate(`(() => {
      const input = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-query]`)});
      if (!input) return "no find box";
      const tab = document.querySelector(${JSON.stringify(`${DIALOG} [data-gchange-tab="definitions"]`)});
      tab?.click();
      input.value = ${JSON.stringify(name)};
      input.dispatchEvent(new Event("input", { bubbles: true }));
      return "filtered";
    })()`);
    assert(viaQuery === "filtered", `the fixture is not on the page and the Find box is unusable: ${viaQuery}`);
    await sleep(300);
    const pressed = await page.evaluate(`(() => {
      const row = [...document.querySelectorAll(${JSON.stringify(`${DIALOG} tr[data-gchange-definition-row]`)})]
        .find((entry) => entry.dataset.definitionId === ${JSON.stringify(id)});
      const button = row?.querySelector('[data-gchange-action="open"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(pressed, `Modify is unreachable for ${id} even after filtering: ${JSON.stringify(state?.list ?? []).slice(0, 200)}`);
  }
  await sleep(320);
}

main()
  .then((result) => {
    if (result && result.status !== "passed") process.exitCode = 1;
  })
  .catch((error) => {
    log(`HARNESS ERROR: ${error instanceof Error ? error.stack ?? error.message : String(error)}`);
    const json = JSON.stringify({
      // The fallback describes the same run the green path would have written, so it carries the same
      // contract: a red artifact pinned to v2 while listing 18 scenarios reads as an older harness.
      contract: "cubi-global-change-v26.v3",
      status: "harness-error",
      error: error instanceof Error ? error.message : String(error),
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      appsWebStatusAtCapture,
      scenarios,
      exceptions,
      consoleErrors,
      apiFailures,
      apiWrites,
      // A red run used to lose the frame evidence a green run carries. The digests are how a stale or
      // duplicated screenshot is caught at all, and the failure path is where someone needs them.
      screenshots,
      screenshotDigests,
      duplicateFrames: screenshots.length - new Set(Object.values(screenshotDigests)).size,
      // The same clobbering hid the download trail: this fallback overwrote the fuller report that
      // writeReport() had already produced, so run 50265979718's artefact carried no downloadEvents, no
      // passed/failed tally, and no register-write census — the fields that decide whether a red scenario
      // is a product failure or an unwitnessed environment. A red run must be at least as readable as a
      // green one, so the fallback now carries every field writeReport() sets.
      downloadEvents: downloadEvents.slice(-60),
      definitionWrites: definitionWrites().map((entry) => `${entry.method} ${entry.url}`),
      enginePosts: enginePosts().map((entry) => `${entry.method} ${entry.url}`),
      userReads: userReads().map((entry) => entry.url),
      passed: scenarios.filter((entry) => entry.status === "pass").length,
      failed: scenarios.filter((entry) => entry.status === "fail").length,
      finishedAt: new Date().toISOString(),
    }, null, 2);
    writeFileSync(join(outDir, "global-change-v26.json"), json);
    writeFileSync(join(evidenceDir, "global-change-v26.json"), json);
    process.exitCode = 1;
  });
