# CUBI Engineering - P6 Professional v26 context-menu parity matrix (2026-12-01)

Runtime evidence: `apps/web/e2e/artifacts/stage40/context-menus.json` captured at 2026-12-02T04:29:36.489Z by
`docs/qa/tools/v26-help-parity-audit/probe-v2.mjs` (PHASES=ctxmenu). Authority: P6 Professional Help v26
(`docs/reference/help/engineering-v26/`), chapter-relative printed pages. This matrix covers right-click surfaces only;
keyboard and menu-bar parity lives in `CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.

Every row is one menu item the probe actually saw (or, for `engine=help-only`, one Help item with no CUBI
contract). `executed` records that the row was clicked in a live browser and the workspace changed; a row can
only be VERIFIED through that observation, never through a code read (section 7).

## Totals

Rows: **193** across **18** surfaces.

| disposition | rows |
| --- | --- |
| VERIFIED | 180 |
| PARTIAL | 0 |
| FAILED | 0 |
| BLOCKED | 9 |
| NOT TESTED | 0 |
| DOCUMENTED DIVERGENCE | 4 |

## Per surface

| surface | window | Help reference | rows | VERIFIED | PARTIAL | FAILED | BLOCKED | NOT TESTED | DOCUMENTED DIVERGENCE |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `table-activity` | Activity Table | Ch.2 p.48-49 (Assign family, shortcut menu on an activity row) | 26 | 24 | 0 | 0 | 1 | 0 | 1 |
| `table-header` | Activity Table | Ch.2 p.33 (Line Numbers) / Ch.3 p.56 (Customize Columns) | 9 | 9 | 0 | 0 | 0 | 0 | 0 |
| `table-wbs` | Activity Table (WBS row) | Ch.3 p.3 (Expand/Collapse the EPS and WBS) / Ch.2 p.12 (WBS Details) | 6 | 5 | 0 | 0 | 1 | 0 | 0 |
| `gantt-activity` | Gantt Chart | Ch.2 p.48-49 (same activity menu on the bar) | 17 | 17 | 0 | 0 | 0 | 0 | 0 |
| `gantt-wbs` | Gantt Chart (WBS bar) | Ch.3 p.3 (expand/collapse a WBS row) | 6 | 5 | 0 | 0 | 1 | 0 | 0 |
| `gantt-link` | Gantt Chart (relationship) | Ch.5 p.21-22 (Predecessors / Successors tab columns, relationship edits) | 4 | 3 | 0 | 0 | 1 | 0 | 0 |
| `gantt-timescale` | Gantt Chart (timescale) | Ch.6 p.13 (Gantt Chart and select Timescale) | 7 | 7 | 0 | 0 | 0 | 0 | 0 |
| `gantt-chart` | Gantt Chart (empty chart area) | Ch.2 p.9 (white space in any window) / Ch.2 p.49-50 (bottom layout) | 13 | 13 | 0 | 0 | 0 | 0 | 0 |
| `activity-details` | Activity Details | Ch.5 p.24 (details-tab column customization) | 4 | 1 | 0 | 0 | 0 | 0 | 3 |
| `toolbar-rail` | Toolbar (button) | Ch.2 p.21-22 (icon right-click menu) | 32 | 32 | 0 | 0 | 0 | 0 | 0 |
| `toolbar-rail-multi` | Toolbar (second button) | Ch.2 p.21-22 (icon right-click menu) | 32 | 32 | 0 | 0 | 0 | 0 | 0 |
| `toolbar-family` | Toolbar (family) | Ch.2 p.19-20 (toolbar area, floating toolbars, lock) | 16 | 16 | 0 | 0 | 0 | 0 | 0 |
| `toolbar-dock` | Toolbar (dock strip) | Ch.2 p.19 (right-click anywhere in the toolbar area) | 16 | 16 | 0 | 0 | 0 | 0 | 0 |
| `risk-register` | Risk Register | Ch.7 risks section (register row shortcut menu) | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| `threshold-register` | Thresholds | Ch.7 thresholds section (register row shortcut menu) | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| `report-register` | Reports | Ch.6 p.4 (right-click on the report) | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| `expense-register` | Expenses | Ch.5 p.57 (Customize Expense Columns) | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| `cost-account-register` | Cost Accounts | Ch.5 cost section (register row shortcut menu) | 1 | 0 | 0 | 0 | 1 | 0 | 0 |

## Rows

| id | surface | command | label | state | gating condition | executed | observed effect | disposition |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ENG-CTX-001 | table-activity | `details` | Activity Details | enabled | - | yes | window-strip, dom-structure:13278->13122 | VERIFIED |
| ENG-CTX-002 | table-activity | `edit.cut` <br>Ctrl+X | Cut | enabled | - | yes | operation-notice, dom-structure:13278->13122 | VERIFIED |
| ENG-CTX-003 | table-activity | `edit.copy` <br>Ctrl+C | Copy | enabled | - | yes | operation-notice, dom-structure:13277->13122 | VERIFIED |
| ENG-CTX-004 | table-activity | `edit.paste` <br>Ctrl+V | Paste | disabled | Copy or cut an activity first; the clipboard is empty. | no | ROW_DISABLED:Copy or cut an activity first; the clipboard is empty. | VERIFIED |
| ENG-CTX-005 | table-activity | `edit.fill-down` <br>Ctrl+E | Fill Down | disabled | Fill Down needs editable table cells; CUBI edits each activity in Activity Details. | no | ROW_DISABLED:Fill Down needs editable table cells; CUBI edits each activity in Activity Details. | VERIFIED |
| ENG-CTX-006 | table-activity | `add` <br>Ins | Add | enabled | - | yes | drawer-open:tools, focus-into-control:input[text], dom-structure:13277->13121 | VERIFIED |
| ENG-CTX-007 | table-activity | `edit.delete` <br>Del | Delete | enabled | - | no | DATA_SAFETY_SCOPE: mutating command, §9 keeps the audit off seeded …; pressed by apps/web/e2e/context-menus-v26.mjs | BLOCKED |
| ENG-CTX-008 | table-activity | `edit.dissolve` | Dissolve | disabled | Dissolving a WBS band while keeping its activities has no server contract; move its activi | no | ROW_DISABLED:Dissolving a WBS band while keeping its activities has no server contract; move its activi | VERIFIED |
| ENG-CTX-009 | table-activity | `edit.renumber` | Renumber Activity IDs | disabled | Activity identifiers are assigned by the project service; bulk renumbering has no server c | no | ROW_DISABLED:Activity identifiers are assigned by the project service; bulk renumbering has no server c | VERIFIED |
| ENG-CTX-010 | table-activity | `edit.export-excel` | Export to Excel | enabled | - | yes | dom-structure:13277->13122 | VERIFIED |
| ENG-CTX-011 | table-activity | `edit.assign` | Assign | enabled | - | yes | submenu-open:edit.assign(0->1) | VERIFIED |
| ENG-CTX-012 | table-activity | `link` | Link Activities | enabled | - | yes | drawer-open:tools, focus-into-control:SELECT, dom-structure:13277->13121 | VERIFIED |
| ENG-CTX-013 | table-activity | `columns` | Columns… | enabled | - | yes | dialog, focus-into-control:input[search] | VERIFIED |
| ENG-CTX-014 | table-activity | `line-numbers` | Line Numbers | enabled | - | yes | dom-structure:13277->13143, api-write | VERIFIED |
| ENG-CTX-015 | table-activity | `font-row` | Table Font and Row… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-016 | table-activity | `filters` | Filters… | enabled | - | yes | dialog, focus-into-control:input[checkbox] | VERIFIED |
| ENG-CTX-017 | table-activity | `group-sort` | Group and Sort… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-018 | table-activity | `expand-all` <br>Ctrl+Num + | Expand All | enabled | - | yes | dom-structure:13278->8840 | VERIFIED |
| ENG-CTX-019 | table-activity | `collapse-all` <br>Ctrl+Num - | Collapse All | enabled | - | yes | row-visibility, selection:A100->none(0), dom-structure:13278->8421, layout:collapsedBranches:0->6 | VERIFIED |
| ENG-CTX-020 | table-activity | `collapse-to` | Collapse To… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-021 | table-activity (flyout of `edit.assign`) | `edit.assign.resources` | Resources… | enabled | - | yes | active-window, surface, window-strip, dom-structure:13278->12864 | VERIFIED |
| ENG-CTX-022 | table-activity (flyout of `edit.assign`) | `edit.assign.roles` | Roles… | enabled | - | yes | active-window, surface, window-strip, dom-structure:13291->12767, layout:detailsHidden:false->true,detailsCollapsed:fals | VERIFIED |
| ENG-CTX-023 | table-activity (flyout of `edit.assign`) | `edit.assign.activity-codes` | Activity Codes (Dictionaries)… | enabled | - | yes | active-window, admin-tab, surface, window-strip, dom-structure:13309->12810 | VERIFIED |
| ENG-CTX-024 | table-activity (flyout of `edit.assign`) | `edit.assign.predecessors` | Predecessors… | enabled | - | yes | drawer-open:tools, dom-structure:13327->13171 | VERIFIED |
| ENG-CTX-025 | table-activity (flyout of `edit.assign`) | `edit.assign.successors` | Successors… | enabled | - | yes | drawer-open:tools, dom-structure:13327->13171 | VERIFIED |
| ENG-CTX-026 | table-header | `columns` | Columns… | enabled | - | yes | dialog, focus-into-control:input[search] | VERIFIED |
| ENG-CTX-027 | table-header | `sort-asc` | Sort Ascending | enabled | - | yes | dom-structure:12761->12704 | VERIFIED |
| ENG-CTX-028 | table-header | `sort-desc` | Sort Descending | enabled | - | yes | dom-structure:12762->12704 | VERIFIED |
| ENG-CTX-029 | table-header | `hide-column` | Hide Column | enabled | At least one column must stay visible. | yes | columns:8->7, dom-structure:12762->12673, api-write | VERIFIED |
| ENG-CTX-030 | table-header | `line-numbers` | Line Numbers | enabled | - | yes | dom-structure:12731->12682, api-write | VERIFIED |
| ENG-CTX-031 | table-header | `font-row` | Table Font and Row… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-032 | table-header | `reset-column-widths` | Reset Column Widths | enabled | - | yes | dom-structure:12733->12676, api-write | VERIFIED |
| ENG-CTX-033 | table-header | `filters` | Filters… | enabled | - | yes | dialog, focus-into-control:input[checkbox] | VERIFIED |
| ENG-CTX-034 | table-header | `group-sort` | Group and Sort… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-035 | table-wbs | `collapse-wbs` | Collapse This Branch | enabled | - | yes | dom-structure:12716->8250, layout:collapsedBranches:6->1 | VERIFIED |
| ENG-CTX-036 | table-wbs | `collapse-to` | Collapse To… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-037 | table-wbs | `wbs-add-activity` | Add Activity in This WBS | enabled | - | no | DATA_SAFETY_SCOPE: mutating command, §9 keeps the audit off seeded …; pressed by apps/web/e2e/context-menus-v26.mjs | BLOCKED |
| ENG-CTX-038 | table-wbs | `wbs-details` | WBS Details | enabled | - | yes | drawer-open:wbs, dom-structure:8290->12634 | VERIFIED |
| ENG-CTX-039 | table-wbs | `group-wbs` | Group by WBS | checked | - | yes | dom-structure:12674->12634 | VERIFIED |
| ENG-CTX-040 | table-wbs | `layout-options` | Layout Options… | enabled | - | yes | dialog | VERIFIED |
| ENG-CTX-041 | gantt-activity | `details` | Activity Details | enabled | - | yes | dom-structure:13232->13122 | VERIFIED |
| ENG-CTX-042 | gantt-activity | `add` <br>Ins | Add | enabled | - | yes | drawer-open:tools, focus-into-control:input[text], dom-structure:13232->13122 | VERIFIED |
| ENG-CTX-043 | gantt-activity | `link` | Link Activities | enabled | - | yes | drawer-open:tools, focus-into-control:SELECT, dom-structure:13232->13122 | VERIFIED |
| ENG-CTX-044 | gantt-activity | `edit.assign` | Assign | enabled | - | yes | submenu-open:edit.assign(0->1) | VERIFIED |
| ENG-CTX-045 | gantt-activity | `bars` | Bar Styles… | enabled | - | yes | dialog | VERIFIED |
| ENG-CTX-046 | gantt-activity | `font-row` | Table Font and Row… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-047 | gantt-activity | `filters` | Filters… | enabled | - | yes | dialog, focus-into-control:input[checkbox] | VERIFIED |
| ENG-CTX-048 | gantt-activity | `group-sort` | Group and Sort… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-049 | gantt-activity | `relationships` | Show Relationships | checked | - | yes | dom-structure:13232->13041 | VERIFIED |
| ENG-CTX-050 | gantt-activity | `expand-all` <br>Ctrl+Num + | Expand All | enabled | - | yes | dom-structure:13232->8840 | VERIFIED |
| ENG-CTX-051 | gantt-activity | `collapse-all` <br>Ctrl+Num - | Collapse All | enabled | - | yes | row-visibility, selection:A100->none(0), dom-structure:13232->8421, layout:collapsedBranches:0->6 | VERIFIED |
| ENG-CTX-052 | gantt-activity | `collapse-to` | Collapse To… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-053 | gantt-activity (flyout of `edit.assign`) | `edit.assign.resources` | Resources… | enabled | - | yes | active-window, surface, window-strip, dom-structure:13232->12864 | VERIFIED |
| ENG-CTX-054 | gantt-activity (flyout of `edit.assign`) | `edit.assign.roles` | Roles… | enabled | - | yes | active-window, surface, window-strip, dom-structure:13245->12767, layout:detailsHidden:false->true,detailsCollapsed:fals | VERIFIED |
| ENG-CTX-055 | gantt-activity (flyout of `edit.assign`) | `edit.assign.activity-codes` | Activity Codes (Dictionaries)… | enabled | - | yes | active-window, admin-tab, surface, window-strip, dom-structure:13263->12810 | VERIFIED |
| ENG-CTX-056 | gantt-activity (flyout of `edit.assign`) | `edit.assign.predecessors` | Predecessors… | enabled | - | yes | drawer-open:tools, dom-structure:13281->13171 | VERIFIED |
| ENG-CTX-057 | gantt-activity (flyout of `edit.assign`) | `edit.assign.successors` | Successors… | enabled | - | yes | drawer-open:tools, dom-structure:13281->13171 | VERIFIED |
| ENG-CTX-058 | gantt-wbs | `collapse-wbs` | Collapse This Branch | enabled | - | yes | row-visibility, selection:A100->none(0), dom-structure:13211->8314, layout:collapsedBranches:0->1 | VERIFIED |
| ENG-CTX-059 | gantt-wbs | `collapse-to` | Collapse To… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-060 | gantt-wbs | `wbs-add-activity` | Add Activity in This WBS | enabled | - | no | DATA_SAFETY_SCOPE: mutating command, §9 keeps the audit off seeded …; pressed by apps/web/e2e/context-menus-v26.mjs | BLOCKED |
| ENG-CTX-061 | gantt-wbs | `wbs-details` | WBS Details | enabled | - | yes | drawer-open:wbs, selection:A100->none(0), dom-structure:13211->13273 | VERIFIED |
| ENG-CTX-062 | gantt-wbs | `group-wbs` | Group by WBS | checked | - | yes | dom-structure:13313->13273 | VERIFIED |
| ENG-CTX-063 | gantt-wbs | `layout-options` | Layout Options… | enabled | - | yes | dialog | VERIFIED |
| ENG-CTX-064 | gantt-link | `relationship-edit` | Edit Relationship… | enabled | - | yes | drawer-open:tools, focus-into-control:SELECT, dom-structure:13299->13273 | VERIFIED |
| ENG-CTX-065 | gantt-link | `relationship-delete` | Delete Relationship | enabled | The relationship was not found in the current schedule. | no | DATA_SAFETY_SCOPE: mutating command, §9 keeps the audit off …; pressed by apps/web/e2e/activity-relationships-v26.mjs | BLOCKED |
| ENG-CTX-066 | gantt-link | `relationship-predecessor` | Go to Predecessor | enabled | - | yes | selection:none->A100(1), focus-into-row:A100, dom-structure:13299->13264 | VERIFIED |
| ENG-CTX-067 | gantt-link | `relationship-successor` | Go to Successor | enabled | - | yes | selection:A100->A110(1), focus-into-row:A110, dom-structure:13290->13264 | VERIFIED |
| ENG-CTX-068 | gantt-timescale | `layout-options` | Timescale… | enabled | - | yes | dialog | VERIFIED |
| ENG-CTX-069 | gantt-timescale | `scale-day` | Day | enabled | - | yes | dom-structure:13309->13291, layout:ticks:4->38 | VERIFIED |
| ENG-CTX-070 | gantt-timescale | `scale-week` | Week | enabled | - | yes | dom-structure:13336->13264, layout:ticks:38->11 | VERIFIED |
| ENG-CTX-071 | gantt-timescale | `scale-month` | Month | checked | - | yes | dom-structure:13309->13223, layout:ticks:11->4 | VERIFIED |
| ENG-CTX-072 | gantt-timescale | `scale-quarter` | Quarter | enabled | - | yes | dom-structure:13302->13252, layout:ticks:4->2 | VERIFIED |
| ENG-CTX-073 | gantt-timescale | `scale-year` | Year | enabled | - | yes | dom-structure:13297->13215, layout:ticks:2->1 | VERIFIED |
| ENG-CTX-074 | gantt-timescale | `relationships` | Show Relationships | checked | - | yes | dom-structure:13296->13136 | VERIFIED |
| ENG-CTX-075 | gantt-chart | `scale-day` | Day | enabled | - | yes | dom-structure:13334->13291, layout:ticks:1->38 | VERIFIED |
| ENG-CTX-076 | gantt-chart | `scale-week` | Week | enabled | - | yes | dom-structure:13374->13264, layout:ticks:38->11 | VERIFIED |
| ENG-CTX-077 | gantt-chart | `scale-month` | Month | enabled | - | yes | dom-structure:13347->13257, layout:ticks:11->4 | VERIFIED |
| ENG-CTX-078 | gantt-chart | `scale-quarter` | Quarter | enabled | - | yes | dom-structure:13340->13252, layout:ticks:4->2 | VERIFIED |
| ENG-CTX-079 | gantt-chart | `scale-year` | Year | checked | - | yes | dom-structure:13335->13251, layout:ticks:2->1 | VERIFIED |
| ENG-CTX-080 | gantt-chart | `layout-options` | Timescale… | enabled | - | yes | dialog | VERIFIED |
| ENG-CTX-081 | gantt-chart | `bars` | Bar Styles… | enabled | - | yes | dialog | VERIFIED |
| ENG-CTX-082 | gantt-chart | `font-row` | Table Font and Row… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-083 | gantt-chart | `user-preferences` | User Preferences… | enabled | - | yes | dialog, focus-into-control:SELECT | VERIFIED |
| ENG-CTX-084 | gantt-chart | `relationships` | Show Relationships | checked | - | yes | dom-structure:13334->13170 | VERIFIED |
| ENG-CTX-085 | gantt-chart | `reset-table-split` | Reset Table Split | enabled | - | yes | dom-structure:13334->13251 | VERIFIED |
| ENG-CTX-086 | gantt-chart | `reset-details-split` | Reset Details Split | enabled | - | yes | dom-structure:13334->13251 | VERIFIED |
| ENG-CTX-087 | gantt-chart | `reset-column-widths` | Reset Column Widths | enabled | - | yes | dom-structure:13334->13252, api-write | VERIFIED |
| ENG-CTX-088 | activity-details | `customize-details` | Customize Activity Details… | enabled | - | yes | dialog | VERIFIED |
| ENG-CTX-089 | toolbar-rail | `move-button` | Move UpThis is the first button on the toolbar. | disabled | This is the first button on the toolbar. | no | ROW_DISABLED:This is the first button on the toolbar. | VERIFIED |
| ENG-CTX-090 | toolbar-rail | `move-button` | Move Down | enabled | - | yes | rail-buttons:reordered, rail-captions:reordered | VERIFIED |
| ENG-CTX-091 | toolbar-rail | `move-to-family` | Project (Left rail)This button belongs to another toolbar's  | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-092 | toolbar-rail | `move-to-family` | Planning (Left rail)This button belongs to another toolbar's | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-093 | toolbar-rail | `move-to-family` | Resources & Cost (Left rail)This button belongs to another t | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-094 | toolbar-rail | `move-to-family` | Information (Left rail)This button belongs to another toolba | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-095 | toolbar-rail | `move-to-family` | CUBI Administration (Left rail)This button belongs to anothe | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-096 | toolbar-rail | `move-to-family` | Project Tools (Right rail)This button belongs to another too | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-097 | toolbar-rail | `move-to-family` | Assign (Right rail)This button belongs to another toolbar's  | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-098 | toolbar-rail | `move-to-family` | Edit (Right rail)This button belongs to another toolbar's co | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-099 | toolbar-rail | `move-to-family` | Layout (Right rail)This button belongs to another toolbar's  | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-100 | toolbar-rail | `move-to-family` | Print (Right rail)This button belongs to another toolbar's c | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-101 | toolbar-rail | `move-to-family` | Action (Right rail)This button belongs to another toolbar's  | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-102 | toolbar-rail | `move-to-family` | Administrator (Right rail)This button belongs to another too | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-103 | toolbar-rail | `move-to-family` | Bottom Layout (Right rail)This button belongs to another too | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-104 | toolbar-rail | `move-to-family` | Display (Right rail)This button belongs to another toolbar's | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-105 | toolbar-rail | `move-to-family` | Find (Right rail)This button belongs to another toolbar's co | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-106 | toolbar-rail | `move-to-family` | Dictionaries (Right rail)This button belongs to another tool | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-107 | toolbar-rail | `move-to-family` | Publish (Right rail)This button belongs to another toolbar's | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-108 | toolbar-rail | `move-to-family` | Standard Reports (Right rail)This button belongs to another  | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-109 | toolbar-rail | `move-to-family` | Tools (Right rail)This button belongs to another toolbar's c | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-110 | toolbar-rail | `move-to-family` | Activity (Right rail)This button belongs to another toolbar' | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-111 | toolbar-rail | `move-to-family` | Critical Check (Right rail)This button belongs to another to | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-112 | toolbar-rail | `move-to-family` | Schedule (Right rail)This button belongs to another toolbar' | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-113 | toolbar-rail | `hide-button` | Hide Button | enabled | - | yes | rail-buttons:-navigation:nav.all, rail-families:, rail-style:, rail-labels:reordered, rail-captions:-navigation:nav.all= | VERIFIED |
| ENG-CTX-114 | toolbar-rail | `rename-apply` | Apply | enabled | - | yes | rail-captions:-navigation:nav.all=All Menu  +navigation:nav.all=Audit Renamed Button, rail-caption-accepted:Audit Rename | VERIFIED |
| ENG-CTX-115 | toolbar-rail | `reset-rename` | Reset | enabled | - | yes | rail-captions:-navigation:nav.all=Audit Dirty Label +navigation:nav.all=All Menu  | VERIFIED |
| ENG-CTX-116 | toolbar-rail | `style-family` | ✓Default Style (Icon) | checked | - | no | radio row already holding the active value: re-selecting it is a no-op by design, and its siblings (style:text, style:bo | VERIFIED |
| ENG-CTX-117 | toolbar-rail | `style-family` | Text Only | enabled | - | yes | rail-style:+text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/tex | VERIFIED |
| ENG-CTX-118 | toolbar-rail | `style-family` | Image and Text | enabled | - | yes | rail-style:+both/both/both/both/both/both/both/both/both/both/both/both/both/both/both/both/both/both/both/both/both/bot | VERIFIED |
| ENG-CTX-119 | toolbar-rail | `toggle-separator` | Begin a Group | enabled | - | yes | rail-separators:0->1 | VERIFIED |
| ENG-CTX-120 | toolbar-rail | `reset-family` | Reset Toolbar | enabled | - | yes | rail-style:-text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/text/tex | VERIFIED |
| ENG-CTX-121 | toolbar-rail-multi | `move-button` | Move Up | enabled | - | yes | rail-buttons:reordered, rail-captions:reordered | VERIFIED |
| ENG-CTX-122 | toolbar-rail-multi | `move-button` | Move Down | enabled | - | yes | rail-buttons:reordered, rail-captions:reordered | VERIFIED |
| ENG-CTX-123 | toolbar-rail-multi | `move-to-family` | Navigation (Left rail)This button belongs to another toolbar | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-124 | toolbar-rail-multi | `move-to-family` | Project (Left rail)This button belongs to another toolbar's  | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-125 | toolbar-rail-multi | `move-to-family` | Planning (Left rail)This button belongs to another toolbar's | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-126 | toolbar-rail-multi | `move-to-family` | Resources & Cost (Left rail)This button belongs to another t | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-127 | toolbar-rail-multi | `move-to-family` | Information (Left rail)This button belongs to another toolba | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-128 | toolbar-rail-multi | `move-to-family` | Project Tools (Right rail)This button belongs to another too | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-129 | toolbar-rail-multi | `move-to-family` | Assign (Right rail)This button belongs to another toolbar's  | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-130 | toolbar-rail-multi | `move-to-family` | Edit (Right rail)This button belongs to another toolbar's co | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-131 | toolbar-rail-multi | `move-to-family` | Layout (Right rail) | enabled | - | yes | rail-buttons:-administration:prefs.user, rail-families:reordered, rail-style:, rail-labels:reordered, rail-captions:-adm | VERIFIED |
| ENG-CTX-132 | toolbar-rail-multi | `move-to-family` | Print (Right rail)This button belongs to another toolbar's c | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-133 | toolbar-rail-multi | `move-to-family` | Action (Right rail)This button belongs to another toolbar's  | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-134 | toolbar-rail-multi | `move-to-family` | Administrator (Right rail) | enabled | - | yes | rail-buttons:-administration:prefs.user, rail-families:reordered, rail-style:, rail-labels:reordered, rail-captions:-adm | VERIFIED |
| ENG-CTX-135 | toolbar-rail-multi | `move-to-family` | Bottom Layout (Right rail)This button belongs to another too | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-136 | toolbar-rail-multi | `move-to-family` | Display (Right rail)This button belongs to another toolbar's | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-137 | toolbar-rail-multi | `move-to-family` | Find (Right rail)This button belongs to another toolbar's co | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-138 | toolbar-rail-multi | `move-to-family` | Dictionaries (Right rail)This button belongs to another tool | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-139 | toolbar-rail-multi | `move-to-family` | Publish (Right rail)This button belongs to another toolbar's | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-140 | toolbar-rail-multi | `move-to-family` | Standard Reports (Right rail)This button belongs to another  | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-141 | toolbar-rail-multi | `move-to-family` | Tools (Right rail)This button belongs to another toolbar's c | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-142 | toolbar-rail-multi | `move-to-family` | Activity (Right rail)This button belongs to another toolbar' | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-143 | toolbar-rail-multi | `move-to-family` | Critical Check (Right rail)This button belongs to another to | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-144 | toolbar-rail-multi | `move-to-family` | Schedule (Right rail)This button belongs to another toolbar' | disabled | This button belongs to another toolbar's commands. | no | ROW_DISABLED:This button belongs to another toolbar's commands. | VERIFIED |
| ENG-CTX-145 | toolbar-rail-multi | `hide-button` | Hide Button | enabled | - | yes | rail-buttons:-administration:prefs.user, rail-families:, rail-style:, rail-labels:reordered, rail-captions:-administrati | VERIFIED |
| ENG-CTX-146 | toolbar-rail-multi | `rename-apply` | Apply | enabled | - | yes | rail-captions:-administration:prefs.user=U er Preference  +administration:prefs.user=Audit Renamed Button, rail-caption- | VERIFIED |
| ENG-CTX-147 | toolbar-rail-multi | `reset-rename` | Reset | enabled | - | yes | rail-captions:-administration:prefs.user=Audit Dirty Label +administration:prefs.user=U er Preference  | VERIFIED |
| ENG-CTX-148 | toolbar-rail-multi | `style-family` | ✓Default Style (Icon) | checked | - | no | radio row already holding the active value: re-selecting it is a no-op by design, and its siblings (style:text, style:bo | VERIFIED |
| ENG-CTX-149 | toolbar-rail-multi | `style-family` | Text Only | enabled | - | yes | rail-style:+text/text/text/text, rail-labels:+Form Builder/U er Preference /Language/Permi ion Matrix
    R, dom-structu | VERIFIED |
| ENG-CTX-150 | toolbar-rail-multi | `style-family` | Image and Text | enabled | - | yes | rail-style:+both/both/both/both, rail-labels:+Form Builder/U er Preference /Language/Permi ion Matrix
    R, dom-structu | VERIFIED |
| ENG-CTX-151 | toolbar-rail-multi | `toggle-separator` | Begin a Group | enabled | - | yes | rail-separators:0->1 | VERIFIED |
| ENG-CTX-152 | toolbar-rail-multi | `reset-family` | Reset Toolbar | enabled | - | yes | rail-style:-text/text/text/text, rail-labels:-Form Builder/U er Preference /Language/Permi ion Matrix
    R, dom-structu | VERIFIED |
| ENG-CTX-153 | toolbar-family | `toggle-family` | ✓Navigation | checked | - | yes | rail-buttons:-navigation:nav.all/navigation:nav.projects/navigation:nav.wbs/navigation:nav.activities/navigation:nav.pro | VERIFIED |
| ENG-CTX-154 | toolbar-family | `toggle-family` | ✓Project | checked | - | yes | rail-buttons:-project:project.properties/project:project.interchange/project:project.baselines, rail-families:, rail-sty | VERIFIED |
| ENG-CTX-155 | toolbar-family | `toggle-family` | ✓Planning | checked | - | yes | rail-buttons:-planning:planning.add-wbs/planning:planning.add-activity/planning:planning.collapse-to/planning:tools.sche | VERIFIED |
| ENG-CTX-156 | toolbar-family | `toggle-family` | ✓Resources & Cost | checked | - | yes | rail-buttons:-resources-cost:resources.create/resources-cost:assignments.create/resources-cost:roles.create/resources-co | VERIFIED |
| ENG-CTX-157 | toolbar-family | `toggle-family` | ✓Information | checked | - | yes | rail-buttons:-information:documents.create/information:risks.create/information:issues.create/information:reports.wizard | VERIFIED |
| ENG-CTX-158 | toolbar-family | `toggle-family` | ✓CUBI Administration | checked | - | yes | rail-buttons:-administration:forms.open/administration:prefs.user/administration:admin.language/administration:admin.per | VERIFIED |
| ENG-CTX-159 | toolbar-family | `open-add-remove` | Add or Remove Buttons — Navigation | enabled | - | yes | rail-families:, dom-structure:13184->13212 | VERIFIED |
| ENG-CTX-160 | toolbar-family | `open-add-remove` | Add or Remove Buttons — Project | enabled | - | yes | rail-families:, dom-structure:13184->13155 | VERIFIED |
| ENG-CTX-161 | toolbar-family | `open-add-remove` | Add or Remove Buttons — Planning | enabled | - | yes | rail-families:, dom-structure:13184->13158 | VERIFIED |
| ENG-CTX-162 | toolbar-family | `open-add-remove` | Add or Remove Buttons — Resources & Cost | enabled | - | yes | rail-families:, dom-structure:13184->13164 | VERIFIED |
| ENG-CTX-163 | toolbar-family | `open-add-remove` | Add or Remove Buttons — Information | enabled | - | yes | rail-families:, dom-structure:13184->13158 | VERIFIED |
| ENG-CTX-164 | toolbar-family | `open-add-remove` | Add or Remove Buttons — CUBI Administration | enabled | - | yes | rail-families:, dom-structure:13184->13159 | VERIFIED |
| ENG-CTX-165 | toolbar-family | `open-customize` | Customize… | enabled | - | yes | dialog, rail-families: | VERIFIED |
| ENG-CTX-166 | toolbar-family | `toggle-lock` | Lock Toolbars | enabled | - | yes | rail-lock-icon:settings->lock | VERIFIED |
| ENG-CTX-167 | toolbar-family | `reset-all` | Reset All Toolbars | enabled | - | yes | rail-buttons:+navigation:nav.all/navigation:nav.projects/navigation:nav.wbs/navigation:nav.activities/navigation:nav.pro | VERIFIED |
| ENG-CTX-168 | toolbar-family | `create-custom` | Create Custom Toolbar… | enabled | - | yes | dialog, rail-families: | VERIFIED |
| ENG-CTX-169 | toolbar-dock | `toggle-family` | ✓Navigation | checked | - | yes | rail-buttons:-navigation:nav.all/navigation:nav.projects/navigation:nav.wbs/navigation:nav.activities/navigation:nav.pro | VERIFIED |
| ENG-CTX-170 | toolbar-dock | `toggle-family` | ✓Project | checked | - | yes | rail-buttons:-project:project.properties/project:project.interchange/project:project.baselines, rail-families:, rail-sty | VERIFIED |
| ENG-CTX-171 | toolbar-dock | `toggle-family` | ✓Planning | checked | - | yes | rail-buttons:-planning:planning.add-wbs/planning:planning.add-activity/planning:planning.collapse-to/planning:tools.sche | VERIFIED |
| ENG-CTX-172 | toolbar-dock | `toggle-family` | ✓Resources & Cost | checked | - | yes | rail-buttons:-resources-cost:resources.create/resources-cost:assignments.create/resources-cost:roles.create/resources-co | VERIFIED |
| ENG-CTX-173 | toolbar-dock | `toggle-family` | ✓Information | checked | - | yes | rail-buttons:-information:documents.create/information:risks.create/information:issues.create/information:reports.wizard | VERIFIED |
| ENG-CTX-174 | toolbar-dock | `toggle-family` | ✓CUBI Administration | checked | - | yes | rail-buttons:-administration:forms.open/administration:prefs.user/administration:admin.language/administration:admin.per | VERIFIED |
| ENG-CTX-175 | toolbar-dock | `open-add-remove` | Add or Remove Buttons — Navigation | enabled | - | yes | rail-families:, dom-structure:13184->13212 | VERIFIED |
| ENG-CTX-176 | toolbar-dock | `open-add-remove` | Add or Remove Buttons — Project | enabled | - | yes | rail-families:, dom-structure:13184->13155 | VERIFIED |
| ENG-CTX-177 | toolbar-dock | `open-add-remove` | Add or Remove Buttons — Planning | enabled | - | yes | rail-families:, dom-structure:13184->13158 | VERIFIED |
| ENG-CTX-178 | toolbar-dock | `open-add-remove` | Add or Remove Buttons — Resources & Cost | enabled | - | yes | rail-families:, dom-structure:13184->13164 | VERIFIED |
| ENG-CTX-179 | toolbar-dock | `open-add-remove` | Add or Remove Buttons — Information | enabled | - | yes | rail-families:, dom-structure:13184->13158 | VERIFIED |
| ENG-CTX-180 | toolbar-dock | `open-add-remove` | Add or Remove Buttons — CUBI Administration | enabled | - | yes | rail-families:, dom-structure:13184->13159 | VERIFIED |
| ENG-CTX-181 | toolbar-dock | `open-customize` | Customize… | enabled | - | yes | dialog, rail-families: | VERIFIED |
| ENG-CTX-182 | toolbar-dock | `toggle-lock` | Lock Toolbars | enabled | - | yes | rail-lock-icon:settings->lock | VERIFIED |
| ENG-CTX-183 | toolbar-dock | `reset-all` | Reset All Toolbars | enabled | - | yes | rail-buttons:+navigation:nav.all/navigation:nav.projects/navigation:nav.wbs/navigation:nav.activities/navigation:nav.pro | VERIFIED |
| ENG-CTX-184 | toolbar-dock | `create-custom` | Create Custom Toolbar… | enabled | - | yes | dialog, rail-families: | VERIFIED |
| ENG-CTX-185 | risk-register | `(surface)` | shortcut menu | unreachable | - | no | the right-click produced no menu (register rows=0, create …; pressed by apps/web/e2e/register-context-menus-v26.mjs | BLOCKED |
| ENG-CTX-186 | threshold-register | `(surface)` | shortcut menu | unreachable | - | no | the right-click produced no menu (register rows=0, create …; pressed by apps/web/e2e/register-context-menus-v26.mjs | BLOCKED |
| ENG-CTX-187 | report-register | `(surface)` | shortcut menu | unreachable | - | no | the right-click produced no menu (register rows=0, create …; pressed by apps/web/e2e/register-context-menus-v26.mjs | BLOCKED |
| ENG-CTX-188 | expense-register | `(surface)` | shortcut menu | unreachable | - | no | the right-click produced no menu (register rows=0, create …; pressed by apps/web/e2e/register-context-menus-v26.mjs | BLOCKED |
| ENG-CTX-189 | cost-account-register | `(surface)` | shortcut menu | unreachable | - | no | the right-click produced no menu (register rows=0, create …; pressed by apps/web/e2e/register-context-menus-v26.mjs | BLOCKED |
| ENG-CTX-190 | activity-details | `customize-resource-columns` | Customize Resource Columns | absent | - | no | Help documents a per-tab column customizer on the Resource/Role tabs of Activity Details. CUBI renders those tabs from f … (full reason in the .tsv) | DOCUMENTED DIVERGENCE |
| ENG-CTX-191 | activity-details | `customize-expense-columns` | Customize Expense Columns | absent | - | no | Same contract gap as the resource tab: the Expenses tab has no column model of its own. The register-level Expenses colu … (full reason in the .tsv) | DOCUMENTED DIVERGENCE |
| ENG-CTX-192 | activity-details | `customize-steps-columns` | Customize Steps Columns | absent | - | no | Steps tab columns are fixed by the steps service projection; no per-tab customizer exists to wire. | DOCUMENTED DIVERGENCE |
| ENG-CTX-193 | table-activity | `edit.assign.resources-by-role` | Resources by Role | absent | - | no | Help's Assign family names a Resources-by-Role editor. CUBI has no twin window, and the shell comment at … (full reason in the .tsv) | DOCUMENTED DIVERGENCE |

## Reading the dispositions

- **VERIFIED** - the probe opened the menu and either saw the command change workspace state, or saw the row
  inactive with the localized condition the desktop reference also applies. An inactive row with no reason text
  would be FAILED, because section 3 says an unexplained inactive control is a defect.
- **PARTIAL** - the row works but only part of its documented behaviour is measurable on this route; the
  cross-referenced e2e script covers the rest.
- **FAILED** - a real product defect found by this audit and listed for fixing in Issue #2212.
- **BLOCKED** - the audit could not reach the row without a permission section 9 withholds (seeded-data mutation,
  or an empty register); the reason names the fixture-based e2e that does execute it.
- **NOT TESTED** - the row exists but the probe could not reach it on this run; the reason is recorded so the
  gap is visible instead of silently absent.
- **DOCUMENTED DIVERGENCE** - Help documents the capability, CUBI has no canonical contract for it, and
  section 4 forbids inventing a parallel one.

