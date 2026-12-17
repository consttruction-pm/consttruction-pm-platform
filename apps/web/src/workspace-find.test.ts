/**
 * UTIL-002d — the rules Help states for Edit > Find / Find Next, asserted against the corpus and
 * against the modules that render the rows this surface searches.
 *
 * Help v26 authority (grep these out of the committed pages.txt before changing any sentence here;
 * every table row below is printed across several lines with its columns inline on the first one):
 *   pages.txt:3011-3015  "Find" / "Opens the Find dialog box." + "In this dialog box, you can search
 *                        for a value you specify in the active window.", with the window column "All"
 *                        and the group "Find Toolbar" inline on line 3011 (printed p.30).
 *   pages.txt:3016-3025  the multi-view Tip: "you must select an object in the area of the window in
 *                        which you want to conduct the search".
 *   pages.txt:3026-3029  "Find Next" / "Finds the next occurrence" + "of the search criteria you
 *                        previously entered in the Find dialog box." — the columns interrupt the
 *                        sentence, which is why the gate below matches the interrupted form.
 *   pages.txt:5056-5060, 5070-5073  the same two rows in the Hot Keys table against Ctrl+F /
 *                        Edit > Find and F3 / Edit > Find Next (printed p.63).
 *   pages.txt:2089-2090  "Alt-E, F Find" and "Alt-E, N Find Next" in the Edit menu table (printed p.14).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  FIND_ROW_MARKERS,
  activityFindHits,
  clearWorkspaceFindSession,
  elementFindHits,
  findDialogMarkup,
  findText,
  findWindowRows,
  nextFindCursor,
  rememberWorkspaceFind,
  repeatWorkspaceFind,
  wbsFindHits,
  workspaceFindSession,
  type FindCriteria,
  type FindHit,
} from "./workspace-find.js";

function criteria(value: string, caseSensitive = false): FindCriteria {
  return { value, caseSensitive };
}

// ---------------------------------------------------------------- help corpus citations

test("Help's Find sentences come from the printed pages this module cites", () => {
  const corpus = readFileSync(new URL("../../../docs/reference/help/engineering-v26/pages.txt", import.meta.url), "utf8");
  const lines = corpus.split("\n");
  const row = (line: string, oneBased: number): void => {
    const text = (lines[oneBased - 1] ?? "").replace(/\s+/g, " ").trim();
    assert.ok(text.startsWith(line), `pages.txt:${oneBased} says "${text}"`);
  };
  // pages.txt closes a printed page with its "Page N of 93" footer, so the page a line sits on is the
  // first footer at or after it — the footer that opens a chunk belongs to the page above, not this one.
  const printedPage = (oneBased: number): string => {
    for (let index = oneBased - 1; index < lines.length; index += 1) {
      const found = lines[index].match(/Page (\d+) of (\d+)/u);
      if (found) return `${index + 1}:${found[0]}`;
    }
    return "none";
  };
  row("Find", 3011);
  row("Find Next", 3026);
  row("Opens the Find dialog box.", 5056);
  row("Finds the next occurrence", 5070);
  row("Alt-E, F Find", 2089);
  row("Alt-E, N Find Next", 2090);

  // The Find row must carry the sentence this module implements, on the page it cites.
  const joined = lines.slice(3010, 3033).join(" ").replace(/\s+/g, " ");
  assert.match(joined, /Opens the Find dialog box\. All Find Toolbar In this dialog box, you can search for a value you specify in the active window/u);
  assert.match(joined, /you must select an object in the area of the window in which you want to conduct the search/u);
  // Find Next is printed with its columns inline, so the gate quotes the interrupted sentence.
  assert.match(joined, /Find Next Finds the next occurrence All Find Toolbar of the search criteria you previously entered in the Find dialog box/u);
  assert.match(joined, /Replace Replaces text found in All Find Toolbar search results with new text you specify/u);

  // The Hot Keys table binds the same two sentences to the keyboard and the Edit menu.
  const hotKeys = lines.slice(5055, 5077).join(" ").replace(/\s+/g, " ");
  assert.match(hotKeys, /Opens the Find dialog box\. Ctrl\+F Edit > Find/u);
  assert.match(hotKeys, /Finds the next occurrence F3 Edit > Find Next of the search criteria you previously entered in the Find dialog box/u);
  assert.match(hotKeys, /Replaces text found in Ctrl\+R Edit > Replace/u);

  assert.equal(printedPage(3011), printedPage(3026), "both Toolbars rows are closed by one footer");
  assert.equal(printedPage(3011), "3039:Page 30 of 93", "the Toolbars row is printed p.30");
  assert.equal(printedPage(5056), "5114:Page 63 of 93", "the Hot Keys row is printed p.63");
  assert.equal(printedPage(2089), "2112:Page 14 of 93", "the Edit-menu chord is printed p.14");

  // The corpus never calls this a global search; a future rename would break here on purpose.
  assert.equal((corpus.match(/global search/giu) ?? []).length, 0, "Help has no global search");
});

// ---------------------------------------------------------------- the row markers are real

test("every window's row marker exists in the module that renders it", () => {
  const MODULES: Record<string, string> = {
    project: "./workspace-view.ts",
    resources: "./workspace-resources.ts",
    roles: "./workspace-roles.ts",
    risks: "./workspace-risks.ts",
    issues: "./workspace-issues.ts",
    documents: "./workspace-documents.ts",
    expenses: "./workspace-expenses.ts",
    thresholds: "./workspace-thresholds.ts",
    reports: "./workspace-reports.ts",
    calendars: "./workspace-calendars.ts",
    assignments: "./workspace-assignments.ts",
  };
  const entries = Object.entries(FIND_ROW_MARKERS) as Array<[keyof typeof MODULES, string]>;
  assert.equal(entries.length, Object.keys(MODULES).length, "the marker map and the module table agree");
  for (const [window, selector] of entries) {
    const attribute = selector.match(/\[([a-z0-9-]+)(?:=|\])/u)?.[1];
    assert.ok(attribute, `${window} marker is an attribute selector`);
    const source = readFileSync(new URL(MODULES[window], import.meta.url), "utf8");
    assert.ok(source.includes(attribute), `${attribute} is no longer rendered by ${MODULES[window]}`);
  }
});

// ---------------------------------------------------------------- the hits

const ACTIVITIES = [
  { id: "A-1", wbsId: "WBS-1", code: "R1.1", name: "Excavate foundation", cells: { "activity.duration": 5 } },
  { id: "A-2", wbsId: "WBS-1", code: "R1.2", name: "Pour concrete", cells: { "activity.duration": 3 } },
  { id: "A-3", wbsId: "WBS-2", code: "R2.1", name: "Install pump", cells: { "activity.activity_type": "Task Dependent" } },
] as never;

const COLUMNS = [
  { id: "activity.duration", label: "Duration", dataType: "integer" },
  { id: "activity.activity_type", label: "Activity Type", dataType: "text" },
] as never;

test("Find searches the fields the grid displays, one hit per matching row", () => {
  const hits = activityFindHits(ACTIVITIES, COLUMNS, criteria("concrete"), "en");
  assert.deepEqual(hits.map((hit) => hit.key), ["activity:A-2"]);
  assert.equal(hits[0]?.detail, "Activity Name");

  const byCell = activityFindHits(ACTIVITIES, COLUMNS, criteria("5"), "en");
  assert.deepEqual(byCell.map((hit) => [hit.key, hit.detail]), [["activity:A-1", "Duration"]]);

  const byWbs = activityFindHits(ACTIVITIES, COLUMNS, criteria("WBS-2"), "en");
  assert.deepEqual(byWbs.map((hit) => hit.key), ["activity:A-3"]);

  assert.deepEqual(activityFindHits(ACTIVITIES, COLUMNS, criteria("   "), "en"), []);
});

test("case sensitivity is the user's choice, not a guess", () => {
  assert.equal(activityFindHits(ACTIVITIES, COLUMNS, criteria("POUR"), "en").length, 1, "default is insensitive to case");
  assert.equal(activityFindHits(ACTIVITIES, COLUMNS, criteria("pour"), "en").length, 1);
  assert.equal(activityFindHits(ACTIVITIES, COLUMNS, criteria("POUR", true), "en").length, 0, "match case is honoured");

  const mixed = [
    { id: "A-1", wbsId: "WBS-1", code: "R1.1", name: "Pour CONCRETE", cells: { "activity.duration": 5 } },
    { id: "A-2", wbsId: "WBS-1", code: "R1.2", name: "Pour concrete", cells: { "activity.duration": 3 } },
    { id: "A-3", wbsId: "WBS-2", code: "R2.1", name: "Install pump", cells: { "activity.activity_type": "Task Dependent" } },
  ] as never;
  assert.deepEqual(
    activityFindHits(mixed, COLUMNS, criteria("CONCRETE", true), "en").map((hit) => hit.key),
    ["activity:A-1"],
    "match case picks the row that spells it the same way",
  );
  assert.equal(activityFindHits(mixed, COLUMNS, criteria("concrete"), "en").length, 2, "the default finds both spellings");
});

test("the WBS window searches code and name together", () => {
  const nodes = [
    { id: "W1", localCode: "R1", name: "Substation", parentKind: "project", parentWbsId: null, sequenceNumber: 1, recordRevision: 3, status: "active" },
    { id: "W2", localCode: "R2", name: "Pump station", parentKind: "wbs", parentWbsId: "W1", sequenceNumber: 2, recordRevision: 3 },
  ] as never;
  assert.deepEqual(wbsFindHits(nodes, criteria("pump")).map((hit) => hit.key), ["wbs:W2"]);
  assert.deepEqual(wbsFindHits(nodes, criteria("R1")).map((hit) => hit.key), ["wbs:W1"]);
  assert.deepEqual(wbsFindHits(nodes, criteria("active")).map((hit) => hit.key), ["wbs:W1"], "status is part of the row text");
  assert.deepEqual(wbsFindHits(nodes, criteria("R3")).map((hit) => hit.key).sort(), ["wbs:W1", "wbs:W2"], "the revision column is searchable");
  assert.deepEqual(wbsFindHits(nodes, criteria("2")).map((hit) => hit.key), ["wbs:W2"], "the sequence column is searchable");
});

/**
 * The WBS search text mirrors the register's own cells, so the two cannot drift: the module that paints
 * the row has to keep emitting the code cell, the name button and the `R<n>` revision the search reads.
 */
test("the WBS search text mirrors the cells the register paints", () => {
  const source = readFileSync(new URL("./workspace-view.ts", import.meta.url), "utf8");
  for (const fragment of ['class="cp-wbs-code-cell"', "cp-wbs-revision-cell", "R${node.recordRevision}", "${node.sequenceNumber}"]) {
    assert.ok(source.includes(fragment), `the WBS register no longer paints ${fragment}`);
  }
});

// ---------------------------------------------------------------- the rows of a window

type FakeRow = { marker?: string; role?: string; isTr?: boolean; text: string; cells?: string[] };

/** Stands in for a rendered row: text plus the cells a register table would put inside it. */
function fakeRowEl(row: FakeRow): unknown {
  return {
    textContent: row.text,
    querySelectorAll: (selector: string) =>
      selector === "td, th" ? (row.cells ?? []).map((text) => ({ textContent: text })) : [],
  };
}

/**
 * A root that answers the two selector shapes `findWindowRows` uses: a bare/prefixed attribute
 * selector (`[data-resource-row]`, `tr[data-project-row]`) matches the row that carries that attribute,
 * and a tag selector (`tbody tr`, `[role="row"]`) matches by element kind — so the fallback cannot
 * accidentally return the rows the named marker already claimed.
 */
function fakeRoot(rows: FakeRow[]): Element {
  const matches = (row: FakeRow, alternative: string): boolean => {
    const attribute = alternative.match(/\[([a-z0-9-]+)(?:="([^"]*)")?\]/u);
    if (attribute) {
      const [, name, value] = attribute;
      const actual = name === "role" ? row.role : row.marker;
      return value === undefined ? actual === name : actual === value;
    }
    return (alternative.split(/\s+/).pop() ?? "") === "tr" ? row.isTr === true : false;
  };
  return {
    querySelectorAll(selector: string) {
      return rows
        .filter((row) => selector.split(",").some((alternative) => matches(row, alternative.trim())))
        .map((row) => fakeRowEl(row));
    },
  } as unknown as Element;
}

const rowText = (row: Element): string => (row.textContent ?? "").trim();

test("a window's rows are its named marker, falling back to any table row", () => {
  const root = fakeRoot([
    { marker: "data-resource-row", text: "Pump Crew A" },
    { marker: "data-resource-row", text: "   " },
    { isTr: true, text: "fallback row" },
  ]);
  assert.deepEqual(findWindowRows(root, "resources").map(rowText), ["Pump Crew A"], "the marker wins, and an empty row is not a row");
  assert.deepEqual(findWindowRows(root, "cost").map(rowText), ["fallback row"], "a window this map has not named is still searchable");
  assert.deepEqual(findWindowRows(fakeRoot([{ isTr: true, text: "only a table row" }]), "resources").map(rowText), ["only a table row"]);
  assert.deepEqual(findWindowRows(fakeRoot([]), "resources"), []);
});

test("element hits name the cell that matched", () => {
  const root = fakeRoot([
    { marker: "data-risk-row", text: "R1 Rain delay", cells: ["R1", "Rain delay"] },
    { marker: "data-risk-row", text: "R2 Vendor slip", cells: ["R2", "Vendor slip"] },
  ]);
  const hits = elementFindHits(findWindowRows(root, "risks"), criteria("rain"));
  assert.deepEqual(hits.map((hit) => [hit.key, hit.detail]), [["row:0", "Rain delay"]]);
});

test("Find Next wraps to the first occurrence after the last", () => {
  assert.equal(nextFindCursor(-1, 3), 0);
  assert.equal(nextFindCursor(0, 3), 1);
  assert.equal(nextFindCursor(2, 3), 0);
  assert.equal(nextFindCursor(0, 0), -1);
});

// ---------------------------------------------------------------- the remembered criteria

function sessionFixture(): { hits: FindHit[]; revealed: Array<[string, number]> } {
  const hits = [
    { key: "activity:A-1", label: "Excavate foundation", detail: "Activity Name" },
    { key: "activity:A-3", label: "Install pump", detail: "Activity Name" },
  ];
  const revealed: Array<[string, number]> = [];
  rememberWorkspaceFind({
    window: "schedule",
    criteria: criteria("a"),
    collect: () => hits,
    reveal: (hit, index) => revealed.push([hit.key, index]),
  });
  return { hits, revealed };
}

test("Find Next repeats the previous criteria, and stops being honest when they no longer apply", () => {
  clearWorkspaceFindSession();
  assert.equal(repeatWorkspaceFind("schedule"), false, "no Find has run yet");

  const { revealed } = sessionFixture();
  assert.deepEqual(workspaceFindSession(), { window: "schedule", criteria: criteria("a"), hits: 2 });
  assert.equal(repeatWorkspaceFind("resources"), false, "another window's rows were never searched");
  assert.equal(repeatWorkspaceFind("schedule"), true);
  assert.deepEqual(revealed, [["activity:A-1", 0]], "the first occurrence is revealed before the wrap");
  assert.equal(repeatWorkspaceFind("schedule"), true);
  assert.deepEqual(revealed.map((entry) => entry[0]), ["activity:A-1", "activity:A-3"]);
  assert.equal(repeatWorkspaceFind("schedule"), true);
  assert.deepEqual(revealed.map((entry) => entry[1]), [0, 1, 0], "F3 wraps back to the first row");

  rememberWorkspaceFind({ window: "schedule", criteria: criteria("z"), collect: () => [], reveal: () => undefined });
  assert.equal(repeatWorkspaceFind("schedule"), false, "a criteria set with no rows left must not claim a hit");
  clearWorkspaceFindSession();
  assert.equal(workspaceFindSession(), null);
});

// ---------------------------------------------------------------- the dialog body

test("the dialog says which window it searches and escapes what the user typed", () => {
  const hits: FindHit[] = [{ key: "activity:A-2", label: 'Pour "concrete"', detail: "Activity Name" }];
  const markup = findDialogMarkup({
    windowTitle: "Activities",
    criteria: criteria("<img src=x onerror=alert(1)>"),
    hits,
    cursor: 0,
    notice: null,
    locale: "en",
  });
  assert.match(markup, /data-find-window="Activities"/u);
  assert.match(markup, /Search in window/u);
  assert.ok(!markup.includes("<img"), "the typed value is escaped, not parsed");
  assert.ok(!markup.includes('value="<'), "the value attribute never opens with raw markup");
  assert.match(markup, /&lt;img src=x onerror=alert\(1\)&gt;/u);
  assert.ok(markup.includes("Pour &quot;concrete&quot;"), "the hit label's quotes are escaped");
  assert.ok(!markup.includes('Pour "concrete"'), "no unescaped row text reaches the markup");
  assert.match(markup, /class="cp-find-hit is-current" data-find-hit="0"/u);
  assert.match(markup, /data-find-matched>1</u);
});

test("both refusals and both locales are rendered from one string table", () => {
  const blank = findDialogMarkup({ windowTitle: "Resources", criteria: criteria(""), hits: [], cursor: -1, notice: "blank", locale: "en" });
  const none = findDialogMarkup({ windowTitle: "Resources", criteria: criteria("q"), hits: [], cursor: -1, notice: "none", locale: "fa" });
  assert.match(blank, /data-find-note="blank"/u);
  assert.match(blank, /Enter a value to find\./u);
  assert.match(none, /data-find-note="none"/u);
  assert.equal(none.includes("No occurrence"), false, "the Persian render carries no English string");
  assert.match(none, /هیچ موردی در این پنجره پیدا نشد/u);
  assert.equal(findText("en", "title"), "Find");
  assert.equal(findText("fa", "findNext"), "یافتن مورد بعدی");
});
