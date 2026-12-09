# TRK-002 — tracking-layout register: what is now real, and what is still a claim

Date: 2026-12-08. Line 3, branch `feat/line3-help-parity-2026-12-07`, HEAD before this package:
`bcb4f1a4ec894ad6110d2a1fcf5495462f5fddb2`.

## The audit gap this closes

`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` line 90 records TRK-002
("Tracking top/bottom layout and profiles") as **NOT_AUDITED**, with the acceptance evidence being
"Visibility, column, filter and Gantt/profile tests". The pass-2 audit notes carried in
`not-audited-rows-audit.md` describe the layout lifecycle as the blocked half of the row: the four
tracking views are `WIRED_READ`, while *layout save / open / share / import / export / delete* are
`BLOCKED_EXTERNAL` — there was no server-side object that could hold a named, revisable, shareable
layout, so the window had nothing to talk to.

This package builds that object on the server side: a document model, an append-only register, the
HTTP family, and the privilege gate — which is the one place CUBI can close that half without the
external system the audit blamed.

## What was added

| File | Lines | Role |
| --- | --- | --- |
| `src/construction_pm/tracking_layout.py` | 867 | The layout document: kinds, panes, columns, bars, profile, group/sort, timescale, filter, availability; `validate()`, `as_document()`/`as_entry()`, `canonical()` |
| `src/construction_pm/tracking_layout_persistence.py` | 546 | SQLite register + revision history (`tracking_layouts`, `tracking_layout_revisions`), visibility-filtered reads, optimistic head, replay detection |
| `src/construction_pm/tracking_layout_api.py` | 423 | Service: catalogue, list/open/revisions/export, save, save-as, share, delete, import; central audit per write |
| `src/construction_pm/http/tracking_layout_routes.py` | 674 | The `/api/projects/<id>/p6/tracking-layouts` family: `owns()`, verb table, gate order, error envelope |
| `src/construction_pm/http/production_composition.py` | +53/−3 | Builds the family only when a real SQLite connection exists; additive mount into `extra_routes` |
| `src/construction_pm/http/wsgi.py` | +1 | Carries the query string for the new namespace, same rule as the other families |
| `src/construction_pm/privilege_gates.py` | +14 | One gate rule (`global.edit_global_tracking_layouts`, v26 page 483) — no change to the owner bypass or the existing rules |

Contract: `p6-tracking-layout.v1`. Nothing in `tracking_read_model.py`,
`tests/test_tracking_read_model.py` or `http/project_lifecycle_routes.py` was touched, so the wired
`WIRED_READ` half of the row is exactly as it was.

## Help basis, and how it is kept honest

Every vocabulary tuple is pinned to the committed corpus
`docs/reference/help/engineering-v26/pages.txt` (G57535-02 Ch.8). Page derivation is the rule the
line already uses: split on `\f`, index *n* is PDF page *n*; chapter 8 begins at index 372, so index
*n* prints the footer `Page {n-371} of 31`. `tests/test_tracking_layout_model.py::help_page` asserts
that footer on every page it reads, so a corpus reshuffle fails the suite instead of quietly moving a
citation.

The pages this package leans on: 373 (open dialog, the four kinds, sharing), 374 (Save/Save As,
Export, Import, Delete, Expand/Collapse), 375 (hide top window, bottom window, left columns; "No
Bottom Layout"), 377 (the Any/All filter rows), 382 (Project Gantt/Profiles). The privilege
`global.edit_global_tracking_layouts` is G57530-01 p.63, and `tests/test_tracking_layout_http_routes.py::_box_citation`
searches the committed corpus for the sentence that heads the box and returns the index it found
(p.483) rather than trusting the number written into `privilege_gates.py`.

## Test evidence

Runtime origin is pinned to this worktree: `PYTHONPATH=src` resolves
`construction_pm.tracking_layout`, `construction_pm.http.tracking_layout_routes` and
`construction_pm.preview.runtime` to `C:\Users\SAAM FF\Documents\GitHub\cubi-line3-impl\src\...`
(checked with `py -3 -c "import ...; print(module.__file__)"`).

New suites, one command, `py -3 -m pytest` with `PYTHONPATH=src`:

```
tests/test_tracking_layout_model.py        30 passed   (document vocabulary + every refusal, against pages.txt)
tests/test_tracking_layout_store.py        21 passed   (append/replay/conflict, visibility, scoping, history)
tests/test_tracking_layout_routes.py       47 passed   (transport: namespace, gate order, verbs, envelopes)
tests/test_tracking_layout_http_routes.py   8 passed   (real WSGI app over open_preview_runtime)
                                        106 passed in 12.92s
```

Regressions the owner asked to protect, run separately:

```
tests/test_project_lifecycle_http_routes.py   118 passed in 3.80s
tests/test_global_change_routes.py  + test_global_change_api.py
  + test_privilege_gates_http.py + test_project_lifecycle_wsgi.py
                                               82 passed in 92.16s   (35 + 34 + 8 + 5, as before)
tests/test_privilege_gates_v26.py              79 passed in 0.48s
```

`global_admin` behaviour is untouched: the bypass branch in `privilege_gates.evaluate_gate` was not
edited, and `test_the_owner_runs_save_open_share_export_import_delete_over_http` shows an owner session
completing the whole lifecycle while `test_a_viewer_opens_the_window_but_cannot_save` and
`test_the_edit_global_tracking_layouts_box_is_what_opens_the_writes` show the refusals.

## Live observation (a socket, not an in-process call)

`live_preview_tracking_layout_check.py` ran against a preview process on **127.0.0.1:4188** with its own
database (`.preview/trk002-evidence.sqlite3 --reset`), so the owner's instance on 4187 was not used or
modified. Sign-in is the preview's own demo role picker (`POST /login role=admin`), no credentials.
Transcript: `trk-002-live-preview.txt`. It observed 401 before login, the four-kind catalogue, 201 create,
the entry listed back with its owner, revision 1 after hiding the left columns, a replayed Save staying
at head 1, a stale Save refused with `head=1 submitted=0`, history `[1, 0]`, Save As at revision 0, the
viewer seeing the all-users copy and being refused the write, the share reaching `preview-viewer`, an
export carrying no tenant/project/owner, `NAME_TAKEN` then a clean renamed import, delete requiring and
honoring the revision, 404 after delete, 5 revision rows surviving 2 register entries, all six
`tracking_layout.*` audit actions, and the activity durations and project revision unchanged at 7.

## Two contract refinements the tests forced

1. **Hiding is not a pane.** `TOP_PANES` originally included `"hidden"`, which made a hidden Gantt top
   window a different kind of layout. p.375 hides the top window with a "Hide Top Window" toggle while
   "No Bottom Layout" is a genuine bottom-pane choice, so the vocabulary is now
   `TOP_PANES = ("table", "bar-chart", "gantt")` and `BOTTOM_PANES = ("profile", "spreadsheet", "hidden")`;
   visibility is the `visible` flag alone.
2. **Missing revision vs malformed revision.** A body that never names a revision is a client that did
   not read the register (`TRACKING_LAYOUT_REVISION_REQUIRED`); a revision that is present but not a
   non-negative integer is a bug in what it sent (`TRACKING_LAYOUT_REVISION`). Both are covered in the
   parametrized route tests and observed live.

## What is deliberately **not** claimed

- The matrix row is **not** upgraded. TRK-002 stays `NOT_AUDITED` in
  `v26-window-traceability-and-acceptance-matrix.md`; the acceptance bar the owner set needs a UI test and
  image/interaction evidence, and CUBI has no Tracking Layouts window yet — the register is reachable, not
  clickable. A follow-up that wires the window should re-open this row.
- No visual/UI evidence exists for this row; the live run is API-level, and the transcript says so.
- p.375 "Change the table font, color, and row height" is **not modeled** in the document. It was left
  out deliberately rather than invented; if the window needs it, it is a contract addition.
- Global vs project governance is an interpretation worth the owner's eye: the route is project-scoped
  (`/api/projects/<id>/p6/tracking-layouts`) but the only tracking-layout box in the v26 privilege
  catalogue is the *global* "Edit Global Tracking Layouts" (G57530-01 p.63), matching the resources/roles
  precedent already in `GATE_RULES`. If the owner prefers a project-scope box, it is a one-line change to
  that rule plus its tests.
- Nothing was pushed or merged; the commit is local on the branch. The 4188 preview process is still
  listening on loopback (PID recorded in the transcript's header) and can be stopped freely.
