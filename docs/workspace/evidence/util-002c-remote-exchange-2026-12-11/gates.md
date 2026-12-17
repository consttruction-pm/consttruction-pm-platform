### Numbers, read out of the files that carry them

Every figure below is printed by `tools-…` scripts from a committed artifact, not retyped from a
console: the witness table comes from `remote-exchange-v26.json`, the driver exits from the run logs
kept in this folder, and the citation lines from `citation-audit.txt` / `summary-quotes-check.txt`.

| witness field | value |
|---|---|
| contract | `cubi-remote-exchange-v26.v1` (server register `p6-remote-exchange.v1`) |
| surface | `http://127.0.0.1:4377`, project `preview-rps-01` — the local full-stack preview on its own SQLite file |
| `testedCodeSha` / `gitHead` | `1f5ce666c0990dd46b21e6e3370903c0823b8823` / `1f5ce666c0990dd46b21e6e3370903c0823b8823` — equal, so the run is stamped on a real commit |
| captured → finished | 2026-12-11T04:09:39.974Z → 2026-12-11T04:12:02.930Z (143.0 s) |
| served bundle | `/dist/main.bundle.js` 5,201,355 bytes, md5 `cc9d4a0e0dd50a19e2d450bada7b9186` (hashed from the bytes the page loaded) |
| scenarios | 9 passed, 0 failed of 9 |
| exchange traffic | 120 records = 60 requests + 60 responses; 200×49 + 201×5 + 204×1 + 400×2 + 403×3 |
| per endpoint | /catalogue 6, /sessions 6, /sessions/93b3ebc248924abab7f381cb321c6ff3 1, /sessions/<id>/advance 33, /sessions/<id>/preview 5, /sessions/<id>/apply 3, /sessions/09f47dde9a044f5d933485f809e1f946 1, /sessions/a72c1d2ec43749f583defa00c836c68e 5 |
| frames | 18 written, 16 distinct; canary f520e587… → 9dbad0ab… |
| frame bytes | 4,204,711 |
| clean-sheet counters | exceptions [], consoleErrors [], apiFailures [], failures [] |
| deliberate refusals | 403 /apply; 400 /advance; 400 /advance; 403 /p6/remote-exchange/sessions; 403 /api/projects/preview-rps-01/p6/remote-exchange/sessions; 403 /api/projects/preview-rps-01/p6/remote-exchange/sessions |
| currency leg | branch `offered`, offered ["USD"], chosen `USD`, re-read over `GET /sessions/<id>` at 200 as `USD` |
| register the walk saw | ["open-projects","file-check-in","source-file","import-action","baselines-to-import","update-project-options*","currency-type","finish"] |
| lease | start {"checkout_state":"checked_in","checked_out_by":""}; planner Finish `REMOTE_EXCHANGE_INTERCHANGE_DENIED`; after Check Out {"checkout_state":"checked_out","checked_out_by":"preview-admin","checked_out_at":"2026-12-11T04:10:33.535462+00:00"}; other member's write 409 `PROJECT_CHECKED_OUT_BY_OTHER`; after Check In {"checkout_state":"checked_in","checked_out_by":""}; same write 201; viewer open 403 `REMOTE_EXCHANGE_WRITE_NOT_AUTHORIZED` (draft false), viewer apply 403 `REMOTE_EXCHANGE_WRITE_NOT_AUTHORIZED` |

### Gates

| gate | measured | log in this folder |
|---|---|---|
| `npm run build` (before the witness, because `/app` serves the bundle) | exit 0, `apps/web/dist/web/src/main.bundle.js` 5,201,355 bytes | `build-run14.log` |
| `npm run typecheck` | exit 0 | `typecheck-run14.log` |
| `npm test` for `apps/web` (tsc + `tsx --test src/*.test.ts` + the preview-server node tests) | 2107 + 16 = 2123 pass / 0 + 0 = 0 fail across 2 runners (NPM_EXIT=0) | `npm-test-run14.log` |
| this unit's client suites | ℹ tests 42  ℹ pass 42  ℹ fail 0 | `client-unit-run14.log` |
| targeted python on the witnessed head | 238 passed in 24.14s (PYTEST_EXIT=0) | `targeted-py-run14.log` |
| whole backend suite | 8133 passed, 394 skipped, 33 warnings, 17 subtests passed in 4580.64s (1:16:20), PYTEST_EXIT=marker absent | `pytest-full-run10.log` |
| citation gate in shipped code | 16/16 derived citations name a page that carries the span; 12/12 whole sentences confirmed on the page the code cites. | `citation-audit.txt` |
| every clause quoted in this document | 31/31 summary quotations sit on the page whose own footer names them. | `summary-quotes-check.txt` |
| parity artifacts (the shell's line positions moved twice) | 125 commands over 23 families in cubi-command-register.tsv, 139 Help toolbar rows against 139 verdict rows in help-toolbar-parity.tsv, 26 shortcut rows in cubi-shortcut-catalogue.tsv | `parity-run14.log`, each re-checked with `--check` on the witnessed head |

### What the witnessed head contains, and why the backend number is still its own

The browser walk and every client gate above ran on `1f5ce666c0990dd46b21e6e3370903c0823b8823`, which is the merge of
`origin/main@96e8eeba2` into this branch. The code chain from the last full-suite tree to that head
is: `5621d3ea6` repaired two citation strings and their guard, `41f0b48dc` moved the Finish window's
`aria-busy` flag across its own preview read and gave the panel a marked body region, `0afd7141c`
merged a docs-only main (`9833bda71`, `PRODUCTION_VERCEL.md`), `94b12aa34` made a passing witness
release its browser, and `1f5ce666c` merged main's CB-27 publish-layout witness. The whole Python
suite was collected on `7b867c971`, and `git diff --stat 7b867c971..1f5ce666c -- src tests` is one
line in `tests/test_p6_remote_exchange.py` — main's incoming commits touch no file under `src/` or
`tests/` at all. So the backend figure is the same server code this head runs, and because that one
line sits in a file the witness depends on, the four exchange and lifecycle suites are re-run on the
head itself (238 passed in 24.14s (PYTEST_EXIT=0)) rather than the claim being carried over.

The merge does move the bundle: `96e8eeba2` adds 229 lines to `apps/web/src/main.ts` and rewrites the
desktop shell, so the generated keyboard catalogue conflicted and was regenerated on the merged tree
rather than hand-merged (26 `DESKTOP_SHORTCUTS` rows at their post-merge shell positions, `--check`
clean). That is why the witness was re-run here instead of the `94b12aa34` record being reused.

### Witness runs, kept rather than replaced

Run 11, on `5621d3ea6`, is the run that found the idle-window defect: 6 scenarios passed and 3 failed,
with S7 throwing before its Finish click and S8 and S9 failing behind it because the lease was never
released (`run11-witness.log` and `run11-failed-report.json` are in this folder next to the passing
record). Run 12 repeated the walk on the repaired tree and passed 9/9. Run 13, on `94b12aa34`, passed
9/9 with 120 exchange calls and is banked here as `run13-report.json`, `run13-witness.log`,
`build-run13.log`, `targeted-py-run13.log` and `client-unit-run13.log`. Run 14 is the record whose
numbers this table prints: the same walk on the merged head, after that head's own bundle rebuild.
