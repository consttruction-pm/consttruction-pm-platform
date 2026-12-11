import assert from "node:assert/strict";
import { test } from "node:test";

import {
  activityPublishRows,
  defaultPublishLayoutsDraft,
  layoutColumnEntries,
  layoutColumnLabels,
  nextPublishLayoutSort,
  publishFileName,
  publishSnapshotByteSize,
  publishSnapshotDocument,
  readPublishLayoutsForm,
  sortPublishRows,
  trackingLayoutSections,
  trackingPublishRows,
  type PublishLayoutRow,
} from "./workspace-publish-layouts.js";
import type { ColumnPresentation, LayoutDefinition } from "./p6-field-layout-foundation.js";
import type { TrackingLayoutDocument, TrackingLayoutEntry } from "./tracking-layout-api.js";
import type { WorkspaceActivityRow } from "./workspace-model.js";

/** A stored activity layout as `/p6/layouts/{scope}/activity` returns it. */
function layout(scope: "project" | "user", name: string, columns: Partial<LayoutDefinition["columns"][number]>[]): LayoutDefinition {
  return {
    schema_version: "p6-layout.v1",
    scope,
    view_id: "activity",
    revision: 3,
    metadata: { layoutName: name },
    columns: columns.map((column, index) => ({
      field_id: column.field_id ?? `field_${index}`,
      visible: column.visible ?? true,
      order: column.order ?? index,
      label: column.label,
      width: 120,
      alignment: "start",
      pinned: false,
      frozen: false,
    })),
  };
}

const activities: WorkspaceActivityRow[] = [
  { id: "A-1", wbsId: "1.1", code: "T1", name: "Excavate", cells: { "activity.status": "FS", "activity.float": -2 } },
  { id: "A-2", wbsId: "1.2", code: "T2", name: "Pour", cells: { "activity.status": "NT", "activity.float": null } },
];

test("the activity register offers the stored layouts by their own names and columns", () => {
  const rows = activityPublishRows(
    {
      project: layout("project", "Site progress", [
        { field_id: "activity_id" },
        { field_id: "activity_name", label: "Activity Name" },
        { field_id: "hidden.one", visible: false, label: "Never published" },
      ]),
      user: null,
    },
    "en",
  );
  // Help p.147 gives this dialog one column: "Activity View Name: Lists the activity
  // layouts available to publish". Display Type "displays only for tracking layouts"
  // (pages.txt:33543-33544), so it is null here rather than an invented value.
  assert.deepEqual(rows, [
    {
      id: "project",
      name: "Site progress",
      displayType: null,
      columns: [
        { id: "activity_id", label: "activity_id" },
        { id: "activity_name", label: "Activity Name" },
      ],
    },
  ]);
  // The column keeps both halves: the label Help prints over the cell and the field id
  // the snapshot must read the value through.
  assert.equal(rows[0]?.columns[1]?.id, "activity_name");
  assert.equal(rows[0]?.columns[1]?.label, "Activity Name");
});

test("a layout with no stored name falls back to its scope label, never a title", () => {
  const unnamed = layout("user", "   ", [{ field_id: "activity_id" }]);
  const rows = activityPublishRows({ project: null, user: unnamed }, "en");
  assert.equal(rows.length, 1);
  assert.equal(rows[0]?.name, "User layout");
});

test("column labels follow the definition's own order and drop hidden columns", () => {
  // Typed as the stored shape, because that is what both registers hand these helpers.
  const stored: ColumnPresentation[] = [
    { field_id: "third", visible: true, order: 2, width: 1, alignment: "start", pinned: false, frozen: false },
    { field_id: "gone", visible: false, order: 0, width: 1, alignment: "start", pinned: false, frozen: false },
    { field_id: "first", visible: true, order: 0, label: "  ", width: 1, alignment: "start", pinned: false, frozen: false },
  ];
  assert.deepEqual(layoutColumnLabels(stored), ["first", "third"]);
  // The blank stored label is headed by the field id, and the id itself travels with it so
  // the snapshot can still read the cell.
  assert.deepEqual(layoutColumnEntries(stored), [
    { id: "first", label: "first" },
    { id: "third", label: "third" },
  ]);
});

test("the tracking register names each layout and its Display Type", () => {
  const entries: TrackingLayoutEntry[] = [
    { layout_id: "TL1", name: "Weekly look-ahead", kind: "project-gantt-profile", available_to: "current-user", revision: 2, owner: "u1", created_by: "u1" },
    { layout_id: "TL2", name: "Cost sheet", kind: "project-table", available_to: "all-users", revision: 0, owner: "u1", created_by: "u1" },
  ];
  const rows = trackingPublishRows(entries, "en");
  assert.deepEqual(
    rows.map((row) => [row.id, row.name, row.displayType]),
    [
      ["TL1", "Weekly look-ahead", "Project Gantt/Profile"],
      ["TL2", "Cost sheet", "Project Table"],
    ],
  );
  // The list payload is `as_entry`, which carries no panes, so the columns are read from
  // the stored document at Select time rather than guessed here.
  assert.deepEqual(rows[0]?.columns, []);
});

test("sorting by Display Type cycles and leaves ties in the server's order", () => {
  const rows: PublishLayoutRow[] = [
    { id: "b", name: "Beta", displayType: "Table", columns: [] },
    { id: "a", name: "Alpha", displayType: "Gantt", columns: [] },
    { id: "c", name: "Gamma", displayType: "Table", columns: [] },
  ];
  assert.deepEqual(sortPublishRows(rows, "none").map((row) => row.id), ["b", "a", "c"]);
  assert.deepEqual(sortPublishRows(rows, "asc").map((row) => row.id), ["a", "b", "c"]);
  assert.deepEqual(sortPublishRows(rows, "desc").map((row) => row.id), ["b", "c", "a"]);
  assert.equal(nextPublishLayoutSort("none"), "asc");
  assert.equal(nextPublishLayoutSort("asc"), "desc");
  assert.equal(nextPublishLayoutSort("desc"), "none");
});

test("the form read keeps the live picks and the display sort", () => {
  const data = new FormData();
  data.append("publishLayoutPick", "project");
  data.append("publishLayoutPick", "TL2");
  data.append("publishTrackingLayoutsAction", "select");
  const draft = readPublishLayoutsForm(data, { selected: ["stale"], sort: "asc" });
  assert.deepEqual(draft.selected, ["project", "TL2"]);
  // Unchecked boxes are absent from FormData by definition, so an empty form is no picks.
  assert.deepEqual(readPublishLayoutsForm(new FormData(), defaultPublishLayoutsDraft()).selected, []);
  assert.equal(draft.sort, "asc");
});

test("only the visible panes of a tracking document are published", () => {
  const pane = (over: Record<string, unknown>) => ({
    pane: "table",
    visible: true,
    show_left_columns: true,
    columns: [{ field_id: "activity_id", visible: true, order: 0, label: "ID", width: 80, alignment: "start", pinned: false, frozen: false }],
    bars: [],
    timescale_fields: [],
    profile: null,
    ...over,
  });
  const document = {
    schema_version: "p6-tracking-layout.v1",
    layout_id: "TL1",
    name: "Weekly look-ahead",
    kind: "project-gantt-profile",
    available_to: "current-user",
    shared_user_id: null,
    revision: 2,
    top: pane({}),
    bottom: pane({ pane: "hidden", visible: false, columns: [] }),
    visibility_expand: "all",
    group_sort: { standard: "none", sort: "start", direction: "asc" },
    timescale: { major: "month", minor: "day", date_format: "yyyy-MM-dd" },
    filter: { combinator: "all", rows: [] },
    notes: null,
  } as unknown as TrackingLayoutDocument;
  const sections = trackingLayoutSections(document, "en");
  assert.equal(sections.length, 1);
  assert.deepEqual(sections[0]?.columns, [{ id: "activity_id", label: "ID" }]);
});

test("a published snapshot carries the layout's own columns and the project's rows", () => {
  const columns = [
    { id: "activity_name", label: "Activity Name" },
    { id: "activity.float", label: "Total Float" },
  ];
  const text = publishSnapshotDocument({
    kind: "activity",
    row: { id: "project", name: "Site progress", displayType: null, columns },
    sections: [{ title: "Activities", columns }],
    activities,
    projectLabel: "North Corridor",
    locale: "en",
    scopeLabel: "Project layout",
  });
  assert.match(text, /<title>Site progress — Activity Layout<\/title>/);
  assert.match(text, /<th>Activity Name<\/th><th>Total Float<\/th>/);
  assert.match(text, /<li>Activities: Activity Name, Total Float<\/li>/);
  // The label heads the column and the field id reads the cell, so the bytes carry the
  // values the grid's own accessor returns — a stored number and a null alike.
  assert.match(text, /<td>Excavate<\/td><td>-2<\/td>/);
  assert.match(text, /<td>Pour<\/td><td><\/td>/);
  assert.doesNotMatch(text, /<th>activity\.float<\/th>/);
  assert.match(text, /North Corridor/);
  assert.match(text, /Project layout/);
  // Help's Display Type column exists only for tracking layouts, so an activity snapshot
  // must not invent one.
  assert.doesNotMatch(text, /Display Type/);
  assert.ok(publishSnapshotByteSize(text) > 200);
});

test("a tracking snapshot names its Display Type and each published pane", () => {
  const text = publishSnapshotDocument({
    kind: "tracking",
    row: { id: "TL1", name: "Weekly look-ahead", displayType: "Project Gantt/Profile", columns: [] },
    sections: [
      { title: "Table", columns: [{ id: "activity_name", label: "Activity Name" }] },
      { title: "Bar chart", columns: [{ id: "activity.status", label: "Status" }] },
    ],
    activities,
    projectLabel: "North Corridor",
    locale: "en",
    scopeLabel: "All users",
  });
  assert.match(text, /Display Type: Project Gantt\/Profile/);
  assert.match(text, /<th>Activity Name<\/th>/);
  assert.match(text, /<th>Status<\/th>/);
  assert.match(text, /<td>FS<\/td>/);
  assert.equal((text.match(/<section class="publish-pane"/g) ?? []).length, 2);
});

test("the file name is the layout's own name as a slug, which Help keeps extension-free", () => {
  assert.equal(publishFileName("Weekly look-ahead"), "Weekly-look-ahead.publish.html");
  assert.equal(publishFileName("  ///  "), "layout.publish.html");
});
