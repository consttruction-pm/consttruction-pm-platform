import assert from "node:assert/strict";
import { test } from "node:test";

import type { ProjectContext } from "./client.js";
import {
  DEFAULT_EXPLORER_QUERY,
  DEFAULT_VISIBLE_COLUMNS,
  EXPLORER_SCALES,
  FILTER_OPERATORS,
  RESOURCE_EXPLORER_API_VERSION,
  defaultVisibleColumns,
  explorerFieldLabel,
  explorerFilterFieldsFor,
  explorerFilterLabel,
  explorerFiltersFor,
  explorerGroupFieldsFor,
  explorerGroupLabel,
  explorerPath,
  explorerSortsFor,
  parseExplorerRead,
  renderExplorerPane,
  type ExplorerPaneInput,
  type ExplorerQuery,
} from "./resource-explorer.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const PATH = "/api/projects/P-1/tracking/resource-explorer";

/**
 * The fixtures below are written from the projection's own serializer in
 * src/construction_pm/resource_explorer.py, so a client assertion that passes
 * against them proves the two halves agree on the wire shape.
 */
function element(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    key: "resource:R-CIV",
    kind: "resource",
    resource_id: "R-CIV",
    name: "Civil crew",
    resource_type: "labor",
    parent_resource_id: null,
    level: 0,
    unit_of_measure: "h",
    is_active: true,
    primary_role: "ROLE-WORK",
    primary_role_basis: "role_dictionary_primary_flag",
    assignment_count: 1,
    activity_count: 1,
    activity_ids: ["A1"],
    planned_units: "8",
    actual_units: "2",
    remaining_units: "6",
    planned_cost: "800",
    actual_cost: "200",
    remaining_cost: "600",
    currency: "USD",
    periods: [{ bucket: "2026-10-05", units: "8", cost: "800" }],
    in_master: true,
    group_key: null,
    group_label: null,
    tree_level: 0,
    ...overrides,
  };
}

function totals(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    planned_units: "8",
    actual_units: "2",
    remaining_units: "6",
    planned_cost: "800",
    actual_cost: "200",
    remaining_cost: "600",
    assignment_count: 1,
    activity_count: 1,
    currency: "USD",
    periods: [{ bucket: "2026-10-05", units: "8", cost: "800" }],
    ...overrides,
  };
}

function selection(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    requested: [],
    resolved: [],
    unknown: [],
    superseded: [],
    resource_ids: [],
    period_basis: "none_selected",
    totals: {
      planned_units: "0",
      actual_units: "0",
      remaining_units: "0",
      planned_cost: "0",
      actual_cost: "0",
      remaining_cost: "0",
      assignment_count: 0,
      activity_count: 0,
      currency: null,
      periods: [],
    },
    ...overrides,
  };
}

const RESOURCE_COLUMNS = [
  "resource_id",
  "name",
  "resource_type",
  "primary_role",
  "assignment_count",
  "planned_units",
  "actual_units",
  "remaining_units",
];

function payload(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: RESOURCE_EXPLORER_API_VERSION,
    scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 7 },
    basis: {
      assignments: "persisted_assignments",
      periods: "persisted_assignment_periods",
      resource_master: "persisted_resource_master",
      primary_role: "role_dictionary_primary_flag",
      scope: "project",
    },
    divergence: [
      {
        code: "ENTERPRISE_FILTER_SCOPE_PROJECT",
        detail: "Filter scope is the current project.",
      },
    ],
    security: null,
    columns: RESOURCE_COLUMNS.map((field) => ({ field, numeric: field.endsWith("_count") || field.endsWith("_units") })),
    elements: [element()],
    groups: [],
    totals: totals(),
    selection: selection(),
    warnings: [],
    ...overrides,
  };
}

function query(overrides: Partial<ExplorerQuery> = {}): ExplorerQuery {
  return { ...DEFAULT_EXPLORER_QUERY, ...overrides };
}

function paneInput(overrides: Partial<ExplorerPaneInput> = {}): ExplorerPaneInput {
  return {
    locale: "en",
    query: query(),
    status: "loaded",
    errorCode: null,
    read: parseExplorerRead(payload()),
    visibleColumns: defaultVisibleColumns("resource"),
    filterEditorOpen: false,
    columnPickerOpen: false,
    ...overrides,
  };
}

function params(path: string): URLSearchParams {
  return new URLSearchParams(path.slice(path.indexOf("?") + 1));
}

test("explorerPath names the documented endpoint and leaves the pane defaults implicit", () => {
  const path = explorerPath(context, query());
  assert.ok(path.startsWith(`${PATH}?`), path);
  assert.deepEqual(params(path).toString(), "view=resource&filter=current_project&group=level");
});

test("explorerPath sends every Display Options control the Help documents", () => {
  const path = explorerPath(
    context,
    query({
      view: "role",
      filter: "customize",
      group: "customize",
      groupField: "parent_role_id",
      sort: "resource_count",
      direction: "desc",
      scale: "month",
      selected: ["role:DES", "role:Unassigned"],
    }),
  );
  const sent = params(path);
  assert.equal(sent.get("view"), "role");
  assert.equal(sent.get("filter"), "customize");
  assert.equal(sent.get("group"), "customize");
  assert.equal(sent.get("group_field"), "parent_role_id");
  assert.equal(sent.get("sort"), "resource_count");
  assert.equal(sent.get("direction"), "desc");
  assert.equal(sent.get("scale"), "month");
  assert.equal(sent.get("selected"), "role:DES,role:Unassigned");
});

test("explorerPath encodes filter rows as JSON so a comma value survives", () => {
  const path = explorerPath(
    context,
    query({
      filter: "customize",
      combinator: "any",
      filterRows: [
        { field: "name", is: "is one of", value: "Crew,Pump" },
        { field: "unit_of_measure", is: "is empty", value: "h" },
      ],
    }),
  );
  const sent = params(path);
  assert.equal(sent.get("filter_combinator"), "any");
  assert.deepEqual(JSON.parse(sent.get("filter_rows") ?? ""), [
    { field: "name", is: "is one of", value: "Crew,Pump" },
    // A unary operator takes no value: the projection refuses a blank one.
    { field: "unit_of_measure", is: "is empty", value: null },
  ]);
});

test("the option lists match the projection's accepted vocabularies", () => {
  assert.deepEqual([...EXPLORER_SCALES], ["day", "week", "month"]);
  assert.deepEqual([...explorerFiltersFor("resource")], ["all", "all_active", "current_project", "customize"]);
  assert.deepEqual([...explorerFiltersFor("role")], ["all", "current_project", "customize"]);
  // Parity with RESOURCE_SORTS / ROLE_SORTS in src/construction_pm/resource_explorer.py.
  assert.deepEqual([...explorerSortsFor("resource")], [
    "resource_id",
    "name",
    "resource_type",
    "primary_role",
    "assignment_count",
    "activity_count",
    "planned_units",
    "actual_units",
    "remaining_units",
    "planned_cost",
    "actual_cost",
    "remaining_cost",
    "level",
  ]);
  assert.equal(explorerSortsFor("role").includes("resource_count"), true);
  assert.equal(explorerSortsFor("role").includes("primary_role"), false);
  assert.equal(explorerSortsFor("role").length, 11);
  assert.deepEqual([...explorerGroupFieldsFor("role")], ["parent_role_id", "name"]);
  assert.deepEqual(explorerFilterFieldsFor("resource"), [
    "resource_id",
    "name",
    "resource_type",
    "primary_role",
    "unit_of_measure",
    "is_active",
    "parent_resource_id",
  ]);
  assert.deepEqual(explorerFilterFieldsFor("role"), ["role_id", "name", "parent_role_id"]);
  assert.equal(FILTER_OPERATORS.length, 14);
});

test("parser keeps every projected value verbatim", () => {
  const read = parseExplorerRead(payload());
  assert.equal(read.contractVersion, RESOURCE_EXPLORER_API_VERSION);
  assert.equal(read.scope.projectRevision, 7);
  assert.equal(read.basis.periods, "persisted_assignment_periods");
  assert.equal(read.elements[0].key, "resource:R-CIV");
  assert.equal(read.elements[0].values.planned_units, "8");
  assert.equal(read.elements[0].resourceIds.join(","), "R-CIV");
  assert.equal(read.elements[0].periods[0].bucket, "2026-10-05");
  assert.equal(read.totals.assignment_count, 1);
  assert.equal(read.divergence[0].code, "ENTERPRISE_FILTER_SCOPE_PROJECT");
  assert.equal(read.security, null);
  assert.equal(read.selection.periodBasis, "none_selected");
});

test("parser reports resource security exactly as the projection serializes it", () => {
  const read = parseExplorerRead(
    payload({ security: { mode: "restricted", reason: "resource_security", unrestricted: false, visible_count: 4 } }),
  );
  assert.deepEqual(read.security, { mode: "restricted", reason: "resource_security", unrestricted: false, visibleCount: 4 });
});

test("parser derives the resource ids a role row covers", () => {
  const read = parseExplorerRead(
    payload({
      columns: ["role_id", "name", "resource_count", "assignment_count"].map((field) => ({
        field,
        numeric: field === "assignment_count" || field === "resource_count",
      })),
      elements: [
        {
          key: "role:Unassigned",
          kind: "role",
          role_id: "Unassigned",
          name: "Unassigned",
          resource_count: 2,
          resource_ids: ["R-CON", "R-CIV-2"],
          assignment_count: 1,
          periods: [],
          synthetic: true,
        },
      ],
    }),
  );
  assert.equal(read.elements[0].detached, false);
  assert.deepEqual(read.elements[0].resourceIds, ["R-CIV-2", "R-CON"]);
});

test("parser fails closed on a payload that contradicts itself", () => {
  const cases: Array<[string, Record<string, unknown>]> = [
    ["contract", payload({ contract_version: "resource-explorer.v2" })],
    ["no elements array", payload({ elements: null })],
    ["duplicate element key", payload({ elements: [element(), element()], totals: totals({ assignment_count: 2 }) })],
    ["key does not match kind", payload({ elements: [element({ kind: "role" })], totals: totals() })],
    ["resource element without an id", payload({ elements: [element({ resource_id: null })], totals: totals() })],
    ["group that no element joins", payload({
      groups: [
        {
          key: "resource_type:labor",
          label: "labor",
          element_keys: [],
          element_count: 0,
          assignment_count: 1,
          periods: [],
        },
      ],
      elements: [element({ group_key: null })],
      totals: totals(),
    })],
    ["group header off its members", payload({
      groups: [
        {
          key: "resource_type:labor",
          label: "labor",
          element_keys: ["resource:R-CIV"],
          element_count: 1,
          assignment_count: 7,
          periods: [],
        },
      ],
      elements: [element({ group_key: "resource_type:labor", group_label: "labor" })],
      totals: totals(),
    })],
    ["element outside every group while groups exist", payload({
      groups: [
        {
          key: "resource_type:labor",
          label: "labor",
          element_keys: ["resource:OTHER"],
          element_count: 1,
          assignment_count: 1,
          periods: [],
        },
      ],
      elements: [element()],
      totals: totals(),
    })],
    ["totals disagree with the rows", payload({ totals: totals({ assignment_count: 4 }) })],
    ["selection answers an unasked key", payload({ selection: selection({ resolved: ["resource:R-CIV"] }) })],
    ["selection both resolves and refuses a key", payload({
      selection: selection({ requested: ["resource:R-CIV"], resolved: ["resource:R-CIV"], unknown: ["resource:R-CIV"] }),
    })],
    ["period bucket is not a date", payload({ elements: [element({ periods: [{ bucket: "2026-10", units: "8", cost: "800" }] })], totals: totals() })],
    ["period units are not a decimal", payload({ elements: [element({ periods: [{ bucket: "2026-10-05", units: 8, cost: "800" }] })], totals: totals() })],
    ["duplicate columns", payload({ columns: [{ field: "name", numeric: false }, { field: "name", numeric: false }] })],
    ["basis values must be text", payload({ basis: { assignments: 1 } })],
  ];
  for (const [label, value] of cases) {
    assert.throws(() => parseExplorerRead(value), /INVALID_EXPLORER_RESPONSE/, label);
  }
});

test("parser rejects shapes that are not a projection at all", () => {
  for (const value of [null, undefined, 7, "resource-explorer", []]) {
    assert.throws(() => parseExplorerRead(value), /INVALID_EXPLORER_RESPONSE/);
  }
});

test("a grouped projection passes the Tip's consistency rule", () => {
  const read = parseExplorerRead(
    payload({
      groups: [
        {
          key: "primary_role:ROLE-WORK",
          label: "ROLE-WORK",
          element_keys: ["resource:R-CIV"],
          element_count: 1,
          planned_units: "8",
          actual_units: "2",
          remaining_units: "6",
          planned_cost: "800",
          actual_cost: "200",
          remaining_cost: "600",
          assignment_count: 1,
          activity_count: 1,
          currency: "USD",
          periods: [{ bucket: "2026-10-05", units: "8", cost: "800" }],
        },
      ],
      elements: [
        element({
          group_key: "primary_role:ROLE-WORK",
          group_label: "ROLE-WORK",
        }),
      ],
    }),
  );
  assert.equal(read.groups[0].label, "ROLE-WORK");
  assert.equal(read.groups[0].values.planned_units, "8");
  assert.equal(read.elements[0].groupKey, "primary_role:ROLE-WORK");
});

test("the pane offers the Display Options controls named in the Help", () => {
  const html = renderExplorerPane(paneInput());
  assert.match(html, /data-explorer-pane/);
  assert.match(html, /data-explorer-status="loaded"/);
  assert.match(html, /Display Options/);
  assert.match(html, /Select View/);
  assert.match(html, /data-explorer-view="resource" aria-pressed="true"/);
  assert.match(html, /data-explorer-view="role" aria-pressed="false"/);
  assert.match(html, /By Resource/);
  assert.match(html, /By Role/);
  assert.match(html, /Filter By/);
  assert.match(html, /<option value="all_active"[^>]*>All Active Resources</);
  assert.match(html, /Group and Sort By/);
  assert.match(html, /<option value="level"[^>]*>Default \(level\)</);
  assert.match(html, /<option value="list"[^>]*>List</);
  assert.match(html, /<option value="primary_role"[^>]*>Primary Role</);
  assert.match(html, /<option value="customize"[^>]*>Customize</);
  assert.match(html, /data-explorer-action="columns"/);
  assert.match(html, /data-explorer-action="refresh"/);
});

test("the role view filters by role instead of resource", () => {
  const html = renderExplorerPane(paneInput({ query: query({ view: "role" }) }));
  assert.match(html, /<option value="all"[^>]*>All Roles</);
  assert.match(html, /Current Project&#39;s Roles/);
  assert.doesNotMatch(html, /All Active Resources/);
});

test("the pane renders the projected rows, the total row and the clicked state", () => {
  const html = renderExplorerPane(
    paneInput({
      query: query({ selected: ["resource:R-CIV"] }),
      read: parseExplorerRead(
        payload({
          selection: selection({
            requested: ["resource:R-CIV"],
            resolved: ["resource:R-CIV"],
            resource_ids: ["R-CIV"],
            period_basis: "persisted_assignment_periods",
            totals: { ...totals(), periods: [{ bucket: "2026-10-05", units: "8", cost: "800" }] },
          }),
        }),
      ),
    }),
  );
  assert.match(html, /data-explorer-table/);
  assert.match(html, /<th scope="col">Resource ID<\/th>/);
  assert.match(html, /data-explorer-element="resource:R-CIV" aria-selected="true"/);
  assert.match(html, /Civil crew/);
  assert.match(html, /data-explorer-totals/);
  assert.match(html, /data-explorer-selection/);
  assert.match(html, /data-explorer-period="2026-10-05"/);
  assert.match(html, /data-explorer-action="clear-selection"/);
  assert.match(html, /data-explorer-count>1 rows</);
});

test("the pane shows group headers with their member count and marks a filtered-out parent", () => {
  const html = renderExplorerPane(
    paneInput({
      query: query({ group: "customize", groupField: "resource_type" }),
      read: parseExplorerRead(
        payload({
          groups: [
            {
              key: "resource_type:labor",
              label: "labor",
              element_keys: ["resource:R-CHILD"],
              element_count: 1,
              assignment_count: 1,
              periods: [],
            },
          ],
          elements: [
            element({
              key: "resource:R-CHILD",
              resource_id: "R-CHILD",
              name: "Helper",
              group_key: "resource_type:labor",
              group_label: "labor",
              detached: true,
            }),
          ],
        }),
      ),
    }),
  );
  assert.match(html, /data-explorer-group="resource_type:labor"/);
  assert.match(html, /class="cp-explorer-count">1</);
  assert.match(html, /data-explorer-element="resource:R-CHILD"/);
  assert.match(html, /cp-explorer-detached/);
});

test("the pane states loading, refusal and empty states without inventing rows", () => {
  assert.match(renderExplorerPane(paneInput({ status: "loading", read: null })), /data-explorer-loading/);
  assert.match(
    renderExplorerPane(paneInput({ status: "error", errorCode: "RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE", read: null })),
    /data-explorer-error="RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE"/,
  );
  assert.match(
    renderExplorerPane(paneInput({ read: parseExplorerRead(payload({ elements: [], totals: totals({ assignment_count: 0 }) })) })),
    /data-explorer-empty/,
  );
});

test("the loaded pane keeps the read's own divergence, security and warning notices", () => {
  // renderExplorerPane used to draw renderStatus only for loading and error, so a pane full of rows
  // silently dropped the route's ENTERPRISE_FILTER_SCOPE_PROJECT statement and any security limit. The
  // projection's honesty block has to sit beside the rows it qualifies.
  const html = renderExplorerPane(
    paneInput({
      read: parseExplorerRead(
        payload({
          security: {
            mode: "restricted",
            reason: "resource_security_profile",
            unrestricted: false,
            visible_count: 2,
          },
          warnings: [{ code: "RESOURCE_EXPLORER_PERIOD_SOURCE_UNAVAILABLE", count: null, ids: [] }],
        }),
      ),
    }),
  );
  assert.match(html, /data-explorer-basis/);
  assert.match(html, /Filter scope is the current project\./);
  assert.match(html, /Resource security limits this view/);
  assert.match(html, /data-explorer-warning="RESOURCE_EXPLORER_PERIOD_SOURCE_UNAVAILABLE"/);
  assert.match(html, /data-explorer-element="resource:R-CIV"/);
  // The block is the read's own, not a fixed caption: with basis.periods wired, the "columns stay empty"
  // sentence (resource-explorer.ts:873-874) must not appear, and it must appear exactly once.
  assert.doesNotMatch(html, /Time-phased columns stay empty/);
  assert.equal(html.split("data-explorer-basis>").length - 1, 1);
  // The statement is bilingual like the rest of the pane, and an unknown code keeps the server's own
  // sentence instead of collapsing to its identifier.
  const fa = renderExplorerPane(
    paneInput({
      locale: "fa",
      read: parseExplorerRead(
        payload({
          divergence: [
            { code: "ENTERPRISE_FILTER_SCOPE_PROJECT", detail: "Filter scope is the current project." },
            { code: "RESOURCE_EXPLORER_FUTURE_DIVERGENCE", detail: "A sentence the pane has no translation for." },
          ],
        }),
      ),
    }),
  );
  assert.match(fa, /فرهنگ‌های همین پروژه را می‌خوانند/);
  assert.doesNotMatch(fa, /Filter scope is the current project\./);
  assert.match(fa, /A sentence the pane has no translation for\./);
});

test("the customize filter editor exposes Parameter, Is and Value", () => {
  const html = renderExplorerPane(
    paneInput({
      filterEditorOpen: true,
      query: query({ filter: "customize", filterRows: [{ field: "is_active", is: "is", value: "" }] }),
    }),
  );
  assert.match(html, /data-explorer-filter-editor/);
  assert.match(html, /name="explorer-combinator"/);
  assert.match(html, /<option value="all"[^>]*selected/);
  assert.match(html, /name="explorer-filter-field-0"/);
  assert.match(html, /<option value="is not one of"/);
  assert.match(html, /name="explorer-filter-value-0"/);
  assert.match(html, /data-explorer-action="add-filter-row"/);
  assert.match(html, /data-explorer-action="remove-filter-row" data-explorer-row-index="0"/);
});

/*
 * The substring test above passed while the pane was broken, which is how the defect the browser witness
 * found survived: renderFilterEditor left the Match <select> unclosed, so the HTML parser swallowed the
 * "Add condition" button and the whole condition row into it - data-explorer-filter-row stayed in the
 * string, but no explorer-filter-field-N control was ever reachable on the page. This test parses the
 * emitted markup the way the parser does, so an unclosed element cannot pass again.
 */
test("every control the filter editor emits is closed before the next one starts", () => {
  const html = renderExplorerPane(
    paneInput({
      filterEditorOpen: true,
      query: query({ filter: "customize", filterRows: [{ field: "resource_type", is: "is one of", value: "labor,material" }] }),
    }),
  );
  const editor = html.slice(html.indexOf("data-explorer-filter-editor"));
  assert.ok(editor.length > 0, "the editor region is missing from the pane");
  let openSelect: string | null = null;
  const offenders: string[] = [];
  for (const token of editor.match(/<(\/?)select[^>]*>|<(button|input|label)[^>]*>/g) ?? []) {
    if (token.startsWith("</select>")) {
      if (!openSelect) offenders.push("a </select> with no opening select");
      openSelect = null;
      continue;
    }
    if (token.startsWith("<select")) {
      if (openSelect) offenders.push(`nested <select> inside ${openSelect}`);
      openSelect = token.match(/name="([^"]+)"/)?.[1] ?? "<select>";
      continue;
    }
    if (openSelect) offenders.push(`${token.split(" ")[0]} inside the unclosed ${openSelect}`);
  }
  if (openSelect) offenders.push(`${openSelect} is never closed`);
  assert.deepEqual(offenders, [], `the editor markup nests: ${offenders.join("; ")}`);
  // The row's three controls have to be reachable after the combinator, in Help's Field / Operator / Value
  // order (printed p. 17), and the buttons must sit outside the label so a click cannot activate the
  // select instead.
  const combinator = editor.indexOf("<select name=\"explorer-combinator\">");
  const combinatorEnd = editor.indexOf("</select>", combinator);
  assert.ok(combinator >= 0 && combinatorEnd > combinator, "the combinator select is not closed");
  assert.ok(editor.indexOf("</label>") <= combinatorEnd + "</select>".length + "</label>".length);
  for (const name of ["explorer-filter-field-0", "explorer-filter-op-0", "explorer-filter-value-0"]) {
    assert.ok(editor.indexOf(name) > combinatorEnd, `${name} does not follow the closed combinator`);
  }
  assert.ok(editor.indexOf('data-explorer-action="add-filter-row"') > editor.indexOf("</label>"), "Add condition sits inside the label");
});

test("a unary condition disables the value input", () => {
  const html = renderExplorerPane(
    paneInput({
      filterEditorOpen: true,
      query: query({ filter: "customize", filterRows: [{ field: "name", is: "is empty", value: null }] }),
    }),
  );
  assert.match(html, /name="explorer-filter-value-0" type="text"[^>]*disabled/);
});

test("the column picker ticks the visible projection columns", () => {
  const html = renderExplorerPane(paneInput({ columnPickerOpen: true }));
  assert.match(html, /data-explorer-columns/);
  assert.match(html, /Column data to display/);
  assert.match(html, /name="explorer-column" value="resource_id"[\s\S]*?checked/);
  // activity_ids and in_master are projection detail, not ticked defaults.
  assert.doesNotMatch(html, /name="explorer-column" value="activity_ids"/);
});

test("hidden columns drop out of the table but the first cell stays readable", () => {
  const html = renderExplorerPane(paneInput({ visibleColumns: ["resource_id", "planned_units"] }));
  assert.match(html, /<th scope="col">Resource ID<\/th><th scope="col">Planned Units<\/th>/);
  assert.doesNotMatch(html, /<th scope="col">Primary Role<\/th>/);
});

test("the pane is bilingual", () => {
  const fa = renderExplorerPane(paneInput({ locale: "fa" }));
  assert.match(fa, /کاوشگر منبع/);
  assert.match(fa, /گزینه‌های نمایش/);
  assert.match(fa, /بر پایه نقش/);
  // Nothing is clicked yet, so the strip carries the instruction, not the button.
  assert.match(fa, /برای هدایت چیدمان جاری با داده یک عنصر/);
  assert.doesNotMatch(fa, /پاک کردن انتخاب/);
  const clicked = renderExplorerPane(
    paneInput({
      locale: "fa",
      query: query({ selected: ["resource:R-CIV"] }),
      read: parseExplorerRead(
        payload({
          selection: selection({
            requested: ["resource:R-CIV"],
            resolved: ["resource:R-CIV"],
            resource_ids: ["R-CIV"],
            period_basis: "persisted_assignment_periods",
          }),
        }),
      ),
    }),
  );
  assert.match(clicked, /پاک کردن انتخاب/);
  assert.equal(explorerGroupLabel("level", "fa"), "پیش‌فرض (سطح)");
  assert.equal(explorerFilterLabel("resource", "all_active", "fa"), "همه منابع فعال");
  assert.equal(explorerFieldLabel("planned_units", "en"), "Planned Units");
});

test("defaultVisibleColumns hands out a copy of the shared list", () => {
  const columns = defaultVisibleColumns("resource");
  assert.deepEqual(columns, DEFAULT_VISIBLE_COLUMNS.resource);
  columns.push("activity_ids");
  assert.ok(!DEFAULT_VISIBLE_COLUMNS.resource.includes("activity_ids"));
});
