# The eight NOT_AUDITED rows -- source evidence and executed tests

- Branch: `feat/line3-help-parity-2026-12-07`
- HEAD during this audit: `ef508b649d890be2090b762d22fb633875c68d91` (parent `6bd1a58092ac0fededb41d49a3f7537873c4dc5f`)
- Matrix read only: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` (383 lines, committed blob `6efd768c80fd273e6b1ff82aaeae8ead25aaf485`)
- Harness used: `py -m pytest` for the Python side and `apps/web/node_modules/.bin/tsx --test src/<name>.test.ts` for the TypeScript side. No Preview **browser** session was opened during this pass, so nothing here is claimed at rendered-page level. One Preview *server* process was started, on 127.0.0.1 only, for the socket-level check recorded in `util-001-global-change-status.md`.

Matrix reference copies: the file lives at one canonical path and is byte-identical in the
six worktrees that were checked (`consttruction-pm-platform`, `cubi-line3-impl`,
`cubi-eng-acceptance`, `cubi-admin-g57530`, `cubi-eng-admin`, `cubi-line2-scenario`):
`wc -l` 383, raw-byte sha1 `b603f3eef809fbecb833cfcab2fa019d91b266fb`, committed blob
`6efd768c80fd273e6b1ff82aaeae8ead25aaf485` in every one of them. The working copies hash to a
different git-blob id (`8b5d75284eec7da75161b86189bfbb4b5ad0b695`) because the checkout carries
CRLF line endings and the stored blob is LF-normalised; the raw bytes are identical across all six.

Row-count correction to the brief: this matrix copy has **76** requirement rows, of which
**49** are WIRED_WRITE, **12** WIRED_READ, **8** NOT_AUDITED, **6** VERIFIED
(WS-001, WS-008, ACT-018..021), **1** MISSING (UTIL-001). The brief's "50 WIRED_WRITE" is one
higher than the file supports on this HEAD.

## Result table

| Row | Previous | Action taken this pass | Executed test (real run) | Observed result | Proposed status | Gap that blocks VERIFIED |
|---|---|---|---|---|---|---|
| WS-009 RTL/LTR and eight-language coverage | NOT_AUDITED | Read the locale registry and its suites | `tsx --test src/workspace-localization.test.ts`, `src/workspace-language-switch.test.ts`, `src/public-site-locales.test.ts`, `src/login-locale.test.ts`, `src/workspace-surface-matrix.test.ts` | 10 + 1 + 7 + 4 + 5 = 27 tests, all pass; 10 locales registered (en, fa, de, zh, ar, fr, ja, ko, ru, tr) with declared direction; full-sentence catalog coverage asserted for every approved locale except de/zh; Intl date/number/sort per locale; surface matrix covers every navigation page and refuses a completion claim without wired evidence | PARTIAL (wired, unit-proven) | The row's proof is per-window: menus, dialogs, context menus and empty/error states rendered in RTL. No Preview capture exists at this SHA |
| WS-010 Theme and state-colour semantics | NOT_AUDITED | Read theme + visual system tests, searched for contrast assertions | `tsx --test src/workspace-theme.test.ts`, `src/cubi-visual-system.test.ts`, `src/workspace-icons.test.ts` | 4 + 4 + 4 = 12 tests, all pass: six themes recognised, invalid value fails back, persistence through the browser preference key, per-locale theme labels, brand anchors and single canonical logo | PARTIAL (wired) | `git grep -il contrast -- apps/web/src` returns nothing: there is no light/dark contrast test and no status-colour collision test, which is exactly what the row demands |
| SCH-005 Resource leveling and leveling log | NOT_AUDITED | Traced the leveling engine and its callers | `py -m pytest tests/resources/test_leveling.py tests/scheduling/test_leveling_scheduler.py tests/scheduling/test_leveling_boundary.py tests/scheduling/test_leveling_final_resource_demand.py tests/test_persisted_resource_leveling_resolver.py` | 3 + 55 + 10 + 5 + 9 = 82 tests, all pass | PARTIAL (engine proven, window absent) | No leveling log/report object exists (`git grep -iE "leveling_log\|level_report"` empty), no leveling route path, no gate rule; leveling only runs inside schedule evaluation through `leveling_input_resolver` in `http/production_composition.py` |
| SCH-006 All persisted schedule-eligible activities included | NOT_AUDITED | Read the completeness suite and the composer | `py -m pytest tests/test_activity_scale_snapshot_completeness.py tests/test_authoritative_schedule_snapshot_composer.py tests/test_schedule_evaluator.py tests/test_schedule_snapshot_materializer.py` | 3 + 34 + 16 + 66 = 119 tests, all pass. `test_composer_reads_every_persisted_activity_without_a_row_cap` stores 260 activities and asserts the snapshot has 260 with the exact id set | **WIRED_WRITE** (was *candidate, server-proven*); not VERIFIED | The row's proof is "stored count vs snapshot vs output count". PR #2358 supplies the output side at production scale — 2,100 stored activities through the production composition and through the preview composition, with `stored == snapshot == output == returned_facts`, the 105 non-driving ids named, and the served digest recomputable — evidence in `docs/workspace/evidence/line3-sch006-completeness-2026-12-10/`, §10 and §11. The browser count remains the one open cell: no clicked page has been read off the painted line, which is why the row stops at WIRED_WRITE. CI leg: the first pushed head failed all three python interpreters on two worktree-name path guards (`3 failed, 7852 passed, 24 skipped`), the corrected head went green on every real check (`test (3.11/3.12/3.13)` 9m59s / 7m24s / 12m29s, `postgres` 1m31s, `web` 3m50s, four typechecks), and #2358 squash-merged into main as `86d3218b0` on 2026-12-10 — bundle §13 |
| TRK-002 Tracking top/bottom layout and profiles | NOT_AUDITED | Read the tracking/layout suites, then looked for a server-side tracking-layout model | `tsx --test src/workspace-tracking.test.ts`, `src/workspace-layout-selector.test.ts`, `src/workspace-profile-options.test.ts`, `src/workspace-page-setup.test.ts` | 9 + 26 + 8 + 6 = 49 tests, all pass | PARTIAL (front-end wired) | `tracking_layout` appears only in `src/construction_pm/security_privileges.py`; there is no tracking-layout model, store or route in `src/construction_pm`, so save/open/share semantics live in the layout-persistence adapter only |
| CUBI-001 Form Builder and org/project libraries | NOT_AUDITED | Read the operational suite and the API surface | `py -m pytest tests/test_form_builder_operational.py` | 13 tests pass: org source immutable + independent project copy, submission pinned to its version, self-approval denied, sequential and parallel approval, delegated approval audited, PNG bytes preserved, print + Excel exports deterministic, assignment limits, return/reject reasons audited, full HTTP flow | PARTIAL (wired, unit-proven) | Only `tests/test_form_builder_operational.py` and the route-wiring test touch `form_builder`; the row's library publish/copy/version matrix in a real browser, and organisation-level assignment/approval UX, are not evidenced |
| CUBI-002 Engineering Intelligence Assistant | NOT_AUDITED | Read the assistant front-end and the action runtime | `py -m pytest tests/test_ai_assistant_orchestration.py tests/test_ai_action_runtime.py tests/test_ai_action_http_routes.py tests/test_ai_workbench_http.py` and `tsx --test src/ai-assistant-chat.test.ts src/assistant-chrome.test.ts src/assistant-guide.test.ts` | 15 + 8 + 13 + 29 = 65 Python tests and 4 + 3 + 9 = 16 TS tests, all pass | PARTIAL (wired, unit-proven) | Propose → approve → execute → verify is proven against stub/orchestrated transports, not against a live model plus a real Preview session with the audit event observed in the UI |
| CUBI-003 Project compare/difference | NOT_AUDITED | Searched every layer for a comparison capability | `git grep -lI -iE "project_compar\|compare_project\|ScheduleComparison\|comparison_run" -- src` -> no files | Nothing to run: no comparisons module, route or window exists | **MISSING** (proposal, from NOT_AUDITED) | Only adjacent facts exist: `p6_baseline_update.py` exposes a deterministic current-vs-baseline comparison with a signed `*_variance`, and the browser reads stored baseline windows through `GET /p6/baselines/{id}/activities`. That is baseline variance, not the V26 Comparisons window (immutable comparison runs, field variance table, WBS grouping, source revision) |

## What this pass did not do

No row was written to the matrix; the matrix is single-author. No row is called VERIFIED,
because no Preview browser session and no dev server run was part of this pass. The four
"gap" columns above are the actionable findings: a missing contrast test (WS-010), a missing
leveling log/window (SCH-005), a missing server-side tracking-layout model (TRK-002), and a
missing comparisons capability (CUBI-003).

## Follow-up (2026-12-10): the TRK-002 row is re-opened and closed

This pass left TRK-002 at PARTIAL with the gap "there is no tracking-layout model, store or route
in `src/construction_pm`". That gap has since closed, and the row's other half -- the window -- has
too, so this section records the drift rather than rewriting the table above.

- **Server half.** `src/construction_pm/tracking_layout.py` (the document model, `p6-tracking-layout.v1`,
  every refusal this file said did not exist), `tracking_layout_persistence.py` (append-only revisions,
  per-owner names, audience), `tracking_layout_api.py` and `http/tracking_layout_routes.py` are in the
  tree and mounted through `_build_tracking_layout_routes` in `http/production_composition.py`;
  `trk-002-tracking-layout-register.md` in this directory is that evidence.
- **Window half.** The register now has a surface that calls those routes: the Tracking Layouts window
  in `apps/web/src/workspace-tracking-layouts.ts`, reached from Help's `View > Layout > Open` row and the
  Layout rail, with the real-browser witness `apps/web/e2e/tracking-layouts-v26.mjs`. See
  `docs/workspace/evidence/trk-002-tracking-layout-window-2026-12-10/summary.md` for the scenario table,
  the tested SHA and the limits.
- **Nothing in this table is called VERIFIED by this section.** That judgement stays with the matrix
  owner; the window package states what it proved and what it did not.
