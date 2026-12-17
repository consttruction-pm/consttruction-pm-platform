# Line 3 → Line 5: mount boundary for the Dissolve and Fill Down services (2026-12-10)

Asked: line 5 wants to mount two new services in `src/construction_pm/http/project_lifecycle_routes.py` and
`src/construction_pm/http/production_composition.py`, and states that both files are line 3's ownership.
Answered below from the working branches of this line; nothing else on line 3 was paused for it — the full
`pytest -q` gate on the PRO-001 head was running while this was measured, and PR #2348's merge state is
unchanged by this note.

## 1. What line 3 has in flight in those two files (measured, not assumed)

`project_lifecycle_routes.py` (11,885 lines on main `ad094dd84`) — **no line-3 change anywhere.** Checked
against `origin/main` on every live branch of this line:

| Line 3 branch | `project_lifecycle_routes.py` | `production_composition.py` |
|---|---|---|
| `feat/line3-pro001-update-progress` (PR #2348, unmerged) | not in the diff | **4 hunks, listed below** |
| `feat/line3-pro002-apply-actuals` (merged as `5ddc866c4`) | not in the diff | its hunks are already in main |
| `feat/line3-sch006-schedule-completeness` | not in the diff | not in the diff |
| `feat/line3-help-parity-2026-12-07` | not in the diff | not in the diff |
| `docs/line3-matrix-reflections-sc13-2026-12-10` (docs only) | not in the diff | not in the diff |

PRO-001's exact footprint in `production_composition.py`, in main's line numbers (`git diff -U0
origin/main...feat/line3-pro001-update-progress`):

| Hunk | Main position | What it is |
|---|---|---|
| `@@ -158,0 +159,3 @@` | after the `apply_actuals_routes` import | 3 import lines for the Update Progress route module |
| `@@ -455,0 +459,75 @@ def _build_apply_actuals_routes` | between `_build_apply_actuals_routes` (ends ~455) and `_build_comparisons_routes` (456) | one **new** module-level function `_build_update_progress_routes` (75 lines) |
| `@@ -894,0 +973,15 @@ def build_project_lifecycle_wsgi_app` | inside `build_project_lifecycle_wsgi_app` | a 15-line mount block that calls the builder and appends the routes |
| `@@ -992,0 +1086 @@ def build_project_lifecycle_wsgi_app` | same function | 1 line passing an extra argument |

Every hunk is additive (0 deletions), and two of the four sit inside `build_project_lifecycle_wsgi_app`.
That function is the only real collision surface, and it disappears for anyone who branches off main after
#2348 merges.

## 2. Ownership, corrected once

The Line 3 charter (بند ۶) gives this line **`docs/`, the matrix and the register** — not the HTTP plumbing.
Both files named in the question are shared composition that several lines already mount into: PRO-002
(`5ddc866c4`), Global Change on the Postgres deployment (`f58b24346`), Comparisons and the leveling log
(`_build_comparisons_routes` at main line 456, `_build_leveling_log_routes` at 372). **Line 3 has no veto
here and grants this mount now**; the only constraints worth respecting are merge order and a zero-file
intersection, which is what §3 is about.

## 3. Suggested mount boundary (keeps the intersection at zero)

1. Put every new behaviour in **new files** — `http/dissolve_routes.py`, `http/fill_down_routes.py`, plus
   their own api/persistence modules and their own composition test
   (`tests/test_dissolve_production_composition.py`, `tests/test_fill_down_production_composition.py`).
   Neither composition file should contain logic.
2. In `production_composition.py`, **append rather than interleave**:
   - define `_build_dissolve_routes(...)` and `_build_fill_down_routes(...)` as module-level functions at the
     **end of the file** (after `build_project_lifecycle_wsgi_app`) — Python resolves them at call time, so
     placement costs nothing and the hunk can no longer touch anyone's context lines;
   - call them from a mount block placed **after the last existing mount statement** inside
     `build_project_lifecycle_wsgi_app` (i.e. after Update Progress once #2348 is in main), as one
     contiguous added block;
   - follow the fail-closed shape the two merged families use: the builder returns `None` unless its
     repositories and a real `sqlite3.Connection` are present, and the mount block skips cleanly when it
     does, so the composed app answers 404 rather than 500 where a dependency is absent;
   - do **not** restructure an existing builder the way `f58b24346` did (81 insertions / 31 deletions in the
     same functions) — that is what produces cross-line conflicts, and it is avoidable for a new family.
3. In `project_lifecycle_routes.py`, prefer a **route table or `register_*` function appended at the end of
   the file**, called from the composition block, instead of inserting new verbs into the long dispatcher
   chain. If a dispatcher branch is unavoidable, keep it as one contiguous block immediately before the
   fallthrough 404 and say so in the PR body, so the row/witness note can point at the exact region.
4. Branch off `origin/main` **after #2348 merges** (the merge SHA will be recorded in
   `docs/workspace/evidence/line3-audit-followup-2026-12-07/update-progress-register.md` with the gate
   numbers). Off that base the diff of a Dissolve/Fill-Down mount against line 3's files is empty by
   construction, so the ordering rule in charter بند ۷ costs nothing here.
5. Register the mount in the matrix through the owning line's own row and witness; line 3 records row status
   only against the evidence the implementing line submits.
