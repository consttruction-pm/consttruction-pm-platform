## Merge gate on the carried tree: seven legs executed on `4b20a2f0a`, which carried main `10936dc0b` when the window opened

Main kept moving while this PR waited, so the heavy legs were re-run rather than re-quoted. The chain queued for free RAM against the calibrated floor of 2.66 GB, needed a streak of two consecutive reads, and opened its window at 2026-12-17T11:18:55Z at 3.25 GB free; no leg was started before that line and no sibling lane's process was touched. Working tree `4b20a2f0a`, tree `b08aff564c3b`, dirty: no. The runner re-read the worktree when its window opened and recorded the same head and tree (`head-at-fire 4b20a2f0a`), so the legs ran on the tree this comment names.

| leg | result |
| --- | --- |
| A | exit 0 |
| B | exit 0 |
| C | exit 0 |
| D | exit 0 |
| E | exit 0 |
| F | exit 0 |
| G | exit 0 |

Counts are read from each leg's own output, not from an aggregate line: leg A's harness prints `legs 12 failed 0` about its own twelve static checks, which is not a test count. The pytest legs state their summary line, the client legs the rollup the runner printed.

| leg | what ran | result |
| --- | --- | --- |
| A | `scripts/sc32-final-gates.py` on the carried checkout — 12 static legs, no test run | exit 0, `VERDICT: FINAL GATES PASS`; census rows 527 blind 307 |
| B | scenario suites, one process (`pytest -q tests/test_scenario_*.py`, 10 files) | exit 0, 180 passed, 0 failed |
| C | `tests/test_help_quote_pairing.py` | exit 0, 7 passed, 0 failed |
| D | the two manual-deletion suites alone | exit 0, 15 passed, 0 failed |
| E | `npm run typecheck` in `apps/web` | exit 0 (a compile gate, it prints no count) |
| F | `npx tsx --test` over the four scenario client files | exit 0, 81 tests, 0 fail |
| G | `npm test` in `apps/web` — the whole client suite | exit 0, 2462 tests, 0 fail |

**Chain verdict.** `VERDICT: CARRIED GATES PASS` — the line the runner prints only when all seven legs returned zero.

**Landing state read at render time.** GitHub reports this PR's head as `8b2a9f65a` (state OPEN, mergeable MERGEABLE, head ref `line2/sc32-manual-deletion-record-list-2026-12-15`), and `origin/main` is an ancestor of that commit: True. The chain recorded main's tip as `10936dc0b`; the measured head lacks `0` commit(s) of it, so main was inside the tree the legs ran on: yes.

**Measured head and carried head.** The legs measured `4b20a2f0a`; origin carries `8b2a9f65a` above it — `5` docs-only commit(s), `94` paths, none outside `docs/` — which is what puts the instruments this comment cites on the branch.

The instruments, the log, and this comment's generator are in `docs/workspace/evidence/sc32-manual-deletion-record-list-2026-12-15/` on this branch, so every number above is re-measurable from the branch rather than from this chat.
