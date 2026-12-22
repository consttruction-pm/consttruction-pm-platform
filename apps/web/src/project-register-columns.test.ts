/**
 * REF-001 — the Projects register's column model (Help v26, printed page 24 of 61).
 *
 * Help's reflection FAQ does not describe a fixed table, it walks a procedure:
 *
 *   "3. In the General section of the Available Options column, select Source Project and click
 *      [Add] to move the Source Project field into the Selected Options column.
 *    4. Use the [Up] and [Down] buttons to move the field's position."
 *   — docs/reference/help/engineering-v26/pages.txt:15637-15641 (PDF 286)
 *
 * These tests hold the two things that procedure depends on: the Available/Selected split is
 * exhaustive and lossless (a field leaves one list exactly when it enters the other, so no
 * register field can be painted out of reach), and the position buttons reorder without dropping.
 * The cell markup itself is asserted in `workspace-view.test.ts`, because that is where the
 * read-only rule of the same Help page lives.
 */
import test from "node:test";
import assert from "node:assert/strict";

import {
  addProjectRegisterColumn,
  availableProjectRegisterColumns,
  DEFAULT_PROJECT_REGISTER_COLUMNS,
  moveProjectRegisterColumn,
  normalizeProjectRegisterColumns,
  PROJECT_REGISTER_COLUMNS,
  PROJECT_REGISTER_COLUMNS_STORAGE_KEY,
  projectRegisterColumnLabel,
  projectRegisterColumnsDialogMarkup,
  readStoredProjectRegisterColumns,
  removeProjectRegisterColumn,
  writeStoredProjectRegisterColumns,
  type ProjectRegisterColumnId,
} from "./project-register-columns.js";

const ALL_IDS: readonly ProjectRegisterColumnId[] = PROJECT_REGISTER_COLUMNS.map((column) => column.id);

/** The fake the other register-preference tests use: a plain map behind the Storage shape. */
function fakeStorage(initial: Record<string, string> = {}): Storage & { data: Record<string, string> } {
  const data: Record<string, string> = { ...initial };
  return {
    data,
    get length() {
      return Object.keys(data).length;
    },
    key: (index: number) => Object.keys(data)[index] ?? null,
    getItem: (key: string) => (key in data ? data[key] : null),
    setItem: (key: string, value: string) => {
      data[key] = String(value);
    },
    removeItem: (key: string) => {
      delete data[key];
    },
    clear: () => {
      for (const key of Object.keys(data)) delete data[key];
    },
  };
}

test("the default selection is every catalogue field in catalogue order", () => {
  // Before this dialog existed the register painted nine columns unconditionally, so opening
  // Customize must not restyle a user's project list on first use.
  assert.deepEqual([...DEFAULT_PROJECT_REGISTER_COLUMNS], [...ALL_IDS]);
  assert.deepEqual(normalizeProjectRegisterColumns(undefined), [...ALL_IDS]);
});

test("every catalogue field carries an English and a Persian header", () => {
  for (const column of PROJECT_REGISTER_COLUMNS) {
    const [en, fa] = column.label;
    assert.ok(en.length > 0, `${column.id} has no English header`);
    assert.ok(fa.length > 0, `${column.id} has no Persian header`);
    assert.notEqual(en, fa, `${column.id} is not translated`);
    assert.equal(projectRegisterColumnLabel("en", column.id), en);
    assert.equal(projectRegisterColumnLabel("fa", column.id), fa);
  }
  // The two lists are a partition: a field is in one of them and never in both.
  const available = availableProjectRegisterColumns(DEFAULT_PROJECT_REGISTER_COLUMNS);
  assert.deepEqual(available, [], "the default selection leaves a field the user can never see");
});

test("removing a field hands it to Available Options and adding takes it back at the end", () => {
  const withoutSource = removeProjectRegisterColumn(DEFAULT_PROJECT_REGISTER_COLUMNS, "source_project");
  assert.ok(!withoutSource.includes("source_project"));
  assert.deepEqual(availableProjectRegisterColumns(withoutSource), ["source_project"]);

  const restored = addProjectRegisterColumn(withoutSource, "source_project");
  // Step 3 adds at the end of Selected Options; step 4 is what puts it where the user wants it.
  assert.deepEqual(restored, [...ALL_IDS.filter((id) => id !== "source_project"), "source_project"]);
  assert.equal(restored.length, ALL_IDS.length, "re-adding a field dropped another one");
});

test("Add appends, and refuses an unknown or already-selected field without rewriting the list", () => {
  const removed = removeProjectRegisterColumn(DEFAULT_PROJECT_REGISTER_COLUMNS, "status");
  assert.equal(removed.at(-1), "open", "the register's Open column is not last once Status leaves");
  // Step 3 puts the field at the end of Selected Options, where the next Up/Down click can move it.
  assert.equal(addProjectRegisterColumn(removed, "status").at(-1), "status");
  assert.deepEqual(addProjectRegisterColumn(removed, "status").slice(0, -1), removed);

  assert.deepEqual(addProjectRegisterColumn(removed, "not_a_field"), removed);
  assert.deepEqual(addProjectRegisterColumn(removed, null), removed);
  assert.deepEqual(addProjectRegisterColumn(removed, "project_id"), normalizeProjectRegisterColumns(removed));
});

test("the Up and Down buttons move a field one step and hold at the ends", () => {
  const start: ProjectRegisterColumnId[] = ["project_id", "project_name", "source_project", "open"];
  const up = moveProjectRegisterColumn(start, "source_project", -1);
  assert.deepEqual(up, ["project_id", "source_project", "project_name", "open"]);
  assert.deepEqual(moveProjectRegisterColumn(start, "source_project", 1), ["project_id", "project_name", "open", "source_project"]);

  // An edge is a no-op, not a wrap: the dialog prints the position, so a field that teleports to the
  // far end when the arrow is already dead reads as a bug.
  assert.deepEqual(moveProjectRegisterColumn(start, "project_id", -1), start);
  assert.deepEqual(moveProjectRegisterColumn(start, "open", 1), start);
  assert.deepEqual(moveProjectRegisterColumn(start, "business_domain", -1), start);
  assert.deepEqual(moveProjectRegisterColumn(start, "source_project", Number.NaN), start);

  // The input array is never mutated in place, so a Cancel can still throw the draft away.
  const frozen = [...start];
  moveProjectRegisterColumn(start, "source_project", -1);
  assert.deepEqual(start, frozen);
});

test("a stored selection is cleaned rather than trusted", () => {
  assert.deepEqual(
    normalizeProjectRegisterColumns(["status", "bogus", "status", "project_name", 7, null]),
    ["status", "project_name"],
  );
  // An empty table is not a layout a person can read; Help's OK always answers with a register.
  assert.deepEqual(normalizeProjectRegisterColumns([]), [...ALL_IDS]);
  assert.deepEqual(normalizeProjectRegisterColumns(["bogus"]), [...ALL_IDS]);
  for (const junk of [undefined, null, "project_id", 42, {}, true]) {
    assert.deepEqual(normalizeProjectRegisterColumns(junk), [...ALL_IDS], String(junk));
  }
});

test("the preference round-trips through storage and falls back when storage lies", () => {
  const storage = fakeStorage();
  // The first occurrence wins, which is what makes a hand-edited or duplicated store settle on one
  // column rather than painting the same field twice.
  const trimmed: ProjectRegisterColumnId[] = ["status", ...removeProjectRegisterColumn(DEFAULT_PROJECT_REGISTER_COLUMNS, "status")];
  writeStoredProjectRegisterColumns(storage, trimmed);
  assert.equal(typeof storage.data[PROJECT_REGISTER_COLUMNS_STORAGE_KEY], "string");
  assert.deepEqual(readStoredProjectRegisterColumns(storage), trimmed, "a duplicate entry survived the round-trip");

  assert.deepEqual(readStoredProjectRegisterColumns(fakeStorage({ [PROJECT_REGISTER_COLUMNS_STORAGE_KEY]: "{not json" })), [...ALL_IDS]);
  assert.deepEqual(readStoredProjectRegisterColumns(fakeStorage({ [PROJECT_REGISTER_COLUMNS_STORAGE_KEY]: '"project_id"' })), [...ALL_IDS]);
  assert.deepEqual(readStoredProjectRegisterColumns(null), [...ALL_IDS]);

  // Refused storage (private mode, quota) must not lose the session's own choice.
  const refusing = fakeStorage();
  refusing.setItem = () => {
    throw new Error("quota");
  };
  assert.doesNotThrow(() => writeStoredProjectRegisterColumns(refusing as Storage, trimmed));
  const throwingRead = fakeStorage();
  throwingRead.getItem = () => {
    throw new Error("blocked");
  };
  assert.deepEqual(readStoredProjectRegisterColumns(throwingRead as Storage), [...ALL_IDS]);
});

test("the dialog prints Help's two option lists and one control per field", () => {
  const draft = moveProjectRegisterColumn(
    removeProjectRegisterColumn(DEFAULT_PROJECT_REGISTER_COLUMNS, "source_project"),
    "open",
    -1,
  );
  const html = projectRegisterColumnsDialogMarkup({ locale: "en", columns: draft, open: true });

  assert.match(html, /<dialog [^>]*data-project-columns-dialog[^>]*\bopen\b/);
  assert.match(html, />Available Options</);
  assert.match(html, />Selected Options</);
  // Step 3: the field Help names is reachable from Available Options by an Add button.
  assert.match(html, /<button type="button" data-project-columns-add="source_project">Source Project<\/button>/);
  // Step 4: position is printed, and only the arrows that would actually move a field are live.
  assert.match(html, /data-project-columns-entry="open" data-project-columns-position="7"/);
  assert.match(html, /data-project-columns-entry="project_id" data-project-columns-position="1"/);
  assert.match(html, /data-project-columns-entry="status" data-project-columns-position="8"/);
  assert.match(html, /data-project-columns-move="open" data-delta="-1"(?! disabled)/);
  assert.match(html, /data-project-columns-move="open" data-delta="1"(?! disabled)/);
  assert.match(html, /data-project-columns-move="project_id" data-delta="-1" disabled/);
  assert.match(html, /data-project-columns-move="status" data-delta="1" disabled/);
  assert.match(html, /data-project-columns-remove="status"/);
  assert.match(html, /data-project-columns-ok/);
  assert.match(html, /data-project-columns-cancel/);

  // The nine fields are still accounted for: 8 selected + 1 available.
  assert.equal((html.match(/data-project-columns-entry="/g) ?? []).length, draft.length);
  assert.equal((html.match(/data-project-columns-available-entry="/g) ?? []).length, 1);
});

test("an abandoned customization and a closed dialog leave nothing behind", () => {
  const closed = projectRegisterColumnsDialogMarkup({ locale: "en", columns: DEFAULT_PROJECT_REGISTER_COLUMNS, open: false });
  assert.doesNotMatch(closed, /<dialog [^>]*\bopen\b/);
  assert.match(closed, /Every field is already in the register\./);
});

test("the dialog answers in Persian and keeps the read-only rule visible", () => {
  const fa = projectRegisterColumnsDialogMarkup({
    locale: "fa",
    columns: removeProjectRegisterColumn(DEFAULT_PROJECT_REGISTER_COLUMNS, "source_project"),
    open: true,
  });
  assert.match(fa, /گزینه‌های موجود/);
  assert.match(fa, /گزینه‌های انتخاب‌شده/);
  assert.match(fa, /data-project-columns-add="source_project">پروژهٔ مبدأ</);
  assert.match(fa, /فیلد «پروژهٔ مبدأ» در هر جایی فقط‌خواندنی می‌ماند/);
});

test("the read-only Source Project rule is printed whatever the selection", () => {
  // p.24: "Note that this field is read-only." The dialog is where a user learns that moving the
  // column does not make it editable, so the sentence must survive every draft state.
  const drafts: readonly (readonly ProjectRegisterColumnId[])[] = [
    DEFAULT_PROJECT_REGISTER_COLUMNS,
    ["project_id"],
    availableProjectRegisterColumns(["status", "open"]),
  ];
  for (const columns of drafts) {
    const html = projectRegisterColumnsDialogMarkup({ locale: "en", columns, open: true });
    assert.match(html, /The Source Project field stays read-only whatever its position/);
  }
});

test("dialog text is escaped, not interpolated", () => {
  const junk = '"><b>x' as unknown as ProjectRegisterColumnId;
  const html = projectRegisterColumnsDialogMarkup({ locale: "en", columns: [junk, "project_id"], open: true });
  assert.doesNotMatch(html, /"><b>/, "a field id reached the markup unescaped");
  assert.equal((html.match(/data-project-columns-entry="/g) ?? []).length, 1, "junk entered the selected list");
  // Every attribute value in the dialog is quoted, so a stray quote cannot open a new one.
  for (const attr of html.match(/\sdata-project-columns-[a-z]+="[^"]*"/g) ?? []) {
    assert.doesNotMatch(attr.slice(attr.indexOf('=') + 2, -1), /["<>&]/, attr);
  }
});
