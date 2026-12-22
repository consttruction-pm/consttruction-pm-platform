# HS-005b — boot census re-measured on both heads

Line 3 · Help parity and witness governance · 2026-12-22. Companion to PR #2726 (`2a69602db`), correcting the counts
that unit's own paragraph carried. Reproduce with `py tools/measure_boot3.py` from a checkout.

## What was wrong

`measure_boot.py`, the walk HS-005 first quoted, ran over the worktree *after* the conversion had been applied, but
the prose named the pre-conversion head. Same 131 files, one harness on the other side of the line, so the paragraph
read "twelve harnesses do neither" and "books the other eleven" where the head it cites has thirteen and eleven are
booked. The gate itself was never wrong: it compares the pin to a live walk of the tree it runs on, which is why CI
and the local run both stayed green on the corrected branch while the prose was off.

## Measured with `git show`, not from a worktree

| head | `*-v26.mjs` files | import `./witness-boot.mjs` | `startManagedRuntime` only | neither route |
|---|---|---|---|---|
| `5302fffe8` (HS-003's landing) | 131 | 97 | 21 | **13** |
| `2a69602db` (HS-005's landing, this head) | 131 | 98 | 21 | **12** |

The thirteen at `5302fffe8`, with what each one falls back to and whether its own `report` literal carries a
`status` key:

| harness | preview target at `5302fffe8` | report `status` |
|---|---|---|
| account-password-v26 | none via env — spawns its own `production-login-server.py` on a probed free port (`:296`, `:309`, `` :607 `) and throws without `CONSTRUCTION_PM_POSTGRES_DSN` (`:63-64`) | absent |
| activity-udf-values-v26 | `process.env.CUBI_PREVIEW_URL \|\| "http://127.0.0.1:4193"` | absent |
| admin-currencies-rail-v26 | `\|\| "http://127.0.0.1:4235"` | assigned later (`report.status`) |
| external-applications-v26 | `\|\| "http://127.0.0.1:4193"` | absent |
| formula-columns-v26 | `\|\| "http://127.0.0.1:4184"` | absent |
| **localization-rtl-v26** | `\|\| "http://127.0.0.1:4309"` → converted in #2726, now imports the boot | stamped (`stampWitnessReport`) |
| portfolio-v26 | `\|\| "http://127.0.0.1:4216"` | absent |
| print-letters-v26 | `\|\| "http://127.0.0.1:4216"` | absent |
| publish-layouts-v26 | `\|\| "http://127.0.0.1:4216"` | absent |
| remote-exchange-v26 | `\|\| "http://127.0.0.1:4377"` | absent |
| report-organizations-v26 | `\|\| "http://127.0.0.1:4198"` | absent |
| report-wizard-v26 | `\|\| "http://127.0.0.1:4198"` | absent |
| schedule-population-v26 | `process.env.CUBI_PREVIEW_URL?.replace(/\/$/, "") \|\| null` | no `const report = {` literal to read |

## The second correction, which matters more than the count

The landed comment said `account-password-v26` "names no preview target at all, so it never reaches a browser to
begin with". It does name one, and it does start a server — just not the preview that either CI-recognised boot
route starts, and not without a DSN the witness workflow does not provide. Booked against the right cause, the fix
for that harness is a Postgres leg plus a boot route; booked against the wrong cause, the next reader converts the
boot and still gets `CONSTRUCTION_PM_POSTGRES_DSN is required`. HS-003's own row already named the DSN as this
harness's blocker (`docs/workspace/evidence/line3-hs003-witness-dispatch-2026-12-22/`), so the two records now agree.

## Local witness of the converted harness (not a CI claim)

The conversion was also walked locally, because CI's legs certify the merge and the harness's own behaviour is a
separate question. `node e2e/localization-rtl-v26.mjs` in `apps/web` with no `CUBI_PREVIEW_URL`, on a tree built by
`npm install` + `npm run build`:

```
witness: no CUBI_PREVIEW_URL, booting a managed preview on a free port with its own temp database
witness: preview ready at http://127.0.0.1:64406 (log …/e2e/artifacts/preview-server.log)
REPORT {"scenarios":12,"passed":12,"failed":0,"locales":10,"rtlLocales":2,"observations":9,"screenshots":16,"exceptions":0,"consoleErrors":0,"apiFailures":0} status=passed
WITNESS CLEAN
```

That is the shape the register row needs — a self-booted preview, a stamped report, and the runtime released rather
than leaked. It is a local run, so it is recorded here and not as the register's evidence: the row is scored from
the `line5-browser-witness` artifact on the landing head, in `register.md`.
