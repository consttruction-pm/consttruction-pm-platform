# AUTH-001 — Change my password from Edit ▸ User Preferences ▸ Password

Help v26 (G57535-02) ch. 2 "Setting User Preferences", procedure "Change my password", printed page
83 of 93 (`docs/reference/help/engineering-v26/pages.txt:6265-6281`):

> "1. Choose Edit, User Preferences. 2. Click the Password tab. 3. Click Password. 4. Type a new
> password. … 6. Type the password again to verify it. 7. Click OK."

The rule the same chapter states on printed page 84 of 93 (`pages.txt:6283-6300`) is the one this
unit is held to: with **Enable password policy** marked in Admin Preferences a password "must be
between 8 and 20 alphanumeric characters and contains at least one number and one letter", and
"passwords are case-sensitive"; with the checkbox cleared the self-service rule widens to "between 1
and 20" characters.

Status: **WIRED_WRITE**. The behaviour is implemented and witnessed in a real browser against the
production WSGI stack over PostgreSQL, so the row leaves `NOT_AUDITED`; it is not `VERIFIED` because
the deployed application has no owner-provided test account yet (the same blocker recorded for the
baseline dialogs), and because the two scoping decisions at the end of this document are the owner's.

## What was missing before this unit

The server half was partly there and the user half was not. `POST /api/account/password` was already
dispatched (`production_web.py:502` on `b757e77ff^`, handler `_change_password`, since `e1c72ccb46`),
but three things stood between it and Help's procedure:

- **No surface.** The client's User Preferences dialog offered Time Units, Dates, Currency and
  Application only, so Help's step 1 had no Password section to open, step 3 had nothing to click, and
  step 7 had no OK to press. Nothing in the client ever called the route.
- **The wrong rule.** The change judged the new credential with `identity_session.password_policy_error`
  (`identity_session.py:140`), which is length-only. Help's printed page 84 ties the rule to the
  **Enable password policy** checkbox in Admin Preferences — 8 to 20 alphanumeric characters with at
  least one number and one letter when marked, 1 to 20 when cleared — and that judgement already existed
  in `security_privileges.password_policy_error(password, policy_enabled=...)` (`:1092`) for the
  administrator path. The self-service path simply did not consult it.
- **No read, no confirmation.** There was no way to ask the product which rule it is about to enforce,
  so a panel could only invent one; and `change_password` never received the verification entry, so
  Help's step 6 was decided in the browser alone.


## What this unit does

| Surface | Change |
|---|---|
| `apps/web/src/workspace-dialogs.ts` | Adds the Password section to the User Preferences dialog, closed until Help's step 3, with the entries, the rule line, the status output, the panel's own OK and the divergence note. |
| `apps/web/src/account-password.ts` | New module: panel lookup, the step-3 reveal, the copy table (one key per server code), the policy read, the change post, and the render-carry snapshot pair. |
| `apps/web/src/workspace-desktop-shell.ts` | Carries an open Password panel across `renderDesktopShell`, the same way the Activity Filters dialog is carried. |
| `apps/web/src/main.ts` | Wires the reveal click, the policy read and the change post to the live panel; re-resolves the panel after each await. |
| `apps/web/src/personal-workbench.ts` | The admin-side credential form now sends `password_confirm`, so the confirmation is judged by the server there too. |
| `apps/web/src/workspace-command-icons.ts` | Registers the settings glyph for the new `edit.preferences` menu row. |
| `src/construction_pm/identity_session.py` | `change_password` gains `password_confirm` and `policy_enabled`, refuses a mismatched confirmation with `PASSWORD_CONFIRM_MISMATCH`, applies the Admin Preferences policy when it is enabled, and `tenant_of(token)` reads the tenant the session cookie proves. |
| `src/construction_pm/deployment/production_web.py` | `GET /api/account/password` answers the rule the change will enforce, read from the same Admin Preferences row the Administration window writes; the existing `POST` now judges the credential by that rule and by the verification entry. |
| `src/construction_pm/deployment/production_runtime.py` | Mounts the account route in the production runtime the deployed app serves. |
| `apps/web/e2e/production-login-server.py` | Creates the witness's own schema (`CUBI_E2E_SCHEMA`) so the rotation cannot reach a row another line depends on. |
| `apps/web/e2e/account-password-v26.mjs` | The rendered witness: 12 scenarios plus a negative control, with measured isolation. |

## Rendered defects found and fixed, each with its before/after witness

Three of these were product defects; the rest were the harness lying to itself. The rule for this
unit was that nothing changed unless the rendered run showed it broken, and every change is
answered by a measurement in the report.

1. **The step-3 reveal did not survive a shell render.** Before: run 2 died at A03 with
   `WAIT_TIMEOUT: entries usable (last read {"v":false})` — the entries went back to hidden as soon
   as the shell re-rendered, which is also why the policy sentence never appeared. `renderDesktopShell`
   replaces `host.innerHTML`, so the dialog node the click had opened was thrown away. After:
   `captureAccountPasswordPanel` / `restoreAccountPasswordPanel` carry the panel across a render
   exactly as the filters dialog does, and A03 passes in runs 6 and 7. Pinned by the unit test
   "a shell render that replaces the dialog carries the panel's state across".
2. **OK stayed disabled after step 3, so Help's step 7 had nothing to press.** Before: run 2 measured
   `disabled` for `[data-account-password-submit]`. After: `revealAccountPasswordFields` releases OK
   with the entries, and A04-A11 each press the panel's own OK; the accept/refuse decision stays with
   the server. Pinned by "step 3 releases the entries and the panel's own OK, which step 7 needs".
3. **The fetched answer was written to a discarded node.** Before: the policy read resolved after the
   render had replaced the dialog, so a 200 was written to a detached element. After: both handlers
   re-resolve the panel after their await (`accountPasswordPanelOf(host)`), so the sentence reaches the
   node on screen — measured in A03, where the rule line shown is the one the server says it enforces.
4. **Harness: the copy table is flat, not nested.** Before: run 3 died with
   `TypeError: Cannot read properties of undefined (reading 'PASSWORD_CONFIRM_MISMATCH')` because the
   probe read `copy.msg.CODE`; the rendered table carries `msg.PASSWORD_CONFIRM_MISMATCH` as one key.
   After: `declaredSentence` / `declaredInCopy` read the flat key and fail loudly if the rendered panel
   declares no sentence for it, instead of comparing against `undefined`.
5. **Harness: a submission's answer was taken positionally.** Before: run 4 reported A11 as
   `the panel shows state "error" for HTTP 200; a stale read is not an answer` — the first entry in the
   ledger window was the panel's policy **GET** on the same route, not the change **POST**. After: the
   slice is filtered by method and the run asserts exactly one POST per press; the product behaved
   correctly throughout.
6. **Harness: scenario facts overwrote the verdict.** Before: run 4's report writer crashed on
   `entry.status.toUpperCase is not a function` because A06 and A08 spread an HTTP status onto the
   entry that carries the pass/fail word. After: `record()` stores details as a field.
7. **Harness: the negative control assumed a re-render.** Before: run 5 failed NC1 with
   `the tab did not come back after the control`. After: the control removes the section, reports the
   absence, then puts the node back itself and waits for the tab to return — measured `"reinserted"`.
8. **Gate: the new Edit row had no icon.** `npm test` on the merged head refused with
   `edit/edit.preferences must carry an icon`; the row is registered with the settings glyph it shares
   with `view.preferences`, and the shell suite is green again (73/73 in
   `src/workspace-desktop-shell.test.ts`).
9. **Evidence: five screenshots showed the same pixels.** Run 7's A03, A04, A05, A08 and A11 PNGs were
   byte-identical (md5 `616dc61e7583f47025be044815b50dde`) because the Password section is the last of
   the stacked sections and sits below the fold, so every viewport shot captured the Time Units rows at
   the top of the dialog. The DOM and HTTP verdicts were unaffected, but the pictures proved nothing, so
   the witness now scrolls the section into view and asserts that what the scenario judges is painted
   inside the viewport before it captures. Run 8 carried that measurement and aborted on it (defect 10);
   run 9 records it passing.
10. **Evidence: the paint check demanded a sentence that had not been written yet.** Run 8 aborted at
    A03 with `the Password section is not painted in the viewport:
    {"painted":false,"top":430,"bottom":770,"height":340,"viewport":900,"message":{"top":659,"bottom":659}}`.
    The section, its entries and its OK were on screen (top 430, bottom 770, viewport 900); what failed
    the predicate was the status `<output>`, which is an empty inline box with `top == bottom == 659`
    before the server has answered — that is exactly what Help's step 3 looks like, so the check rejected
    the true state of the scenario it was meant to protect. The requirement is now the entries and the
    OK for every capture, plus the status line only when it carries text, and the measurement reports the
    text length so the record shows which of the two cases was on screen. This is a harness correction;
    no product file changed, and `git diff --name-only 75c0793aa cfbc03e87 -- src tests` is 0 files, so
    the client and Python gates measured on `75c0793aa` belong to the witnessed tree.

## Gates on the final head

Client, on `75c0793aa`. The recorded witness runs on `cfbc03e87`, and the two heads have the same gate
inputs: `git diff --name-only 75c0793aa cfbc03e87` is `apps/web/e2e/account-password-v26.mjs` alone — 0
files under `src/`, `tests/` or `apps/web/src/`, `tsconfig.json` includes only `src/**/*.ts` and
`tsconfig.test.json` only `src/**/*.test.ts`, and the one test that names the witness (`account-password.test.ts:9`)
mentions it in a doc comment — so these numbers describe the tree the witness ran on, and the served
`main.bundle.js` digest below is re-measured byte-for-byte inside that run:

- `npx tsc --noEmit` rc=0, 0 `error TS`; `tsc -p tsconfig.test.json` rc=0 (first stage of `npm test`).
- `npm test` rc=0. The three runners are reported separately and never summed: src runner **2279 /
  2279 passed / 0 failed**, preview-server runner **16 / 16 / 0**, e2e harness-selectors runner
  **2 / 2 / 0**.
- `npm run build` rc=0 → `dist/web/src/main.bundle.js` 5,486,850 bytes,
  sha256 `c790304830a18d2bd6105d65679bfe63e03d9b56956c7d9ece734e90cbfff592`.
- Generated parity artifacts, re-run on `cfbc03e87` from the repo root with the exit code taken from node
  itself rather than from a pipe (a first attempt piped to `tail` reported rc=0 for a crash, and pointed at
  `apps/web/scripts/`, which does not hold these tools — they are in `docs/qa/tools/v26-help-parity-audit/`):
  `node docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs --check` rc=0 → "CHECK OK: 26
  shortcut rows match DESKTOP_SHORTCUTS."; `…/build-help-coverage-matrix.mjs --check` rc=0 → "coverage
  ledger matches its inputs: 974 Help topics."; `…/build-toolbar-parity.mjs` rc=0 and `help-toolbar-parity.tsv`
  is unchanged in content — head and work-tree copies strip to the same sha256
  `a0f12d1662c4b7eaf829ed5db37ffe764b0a837b4fd8c12649ee8c5af038af74`, so the only difference is CRLF.
- New client tests: `src/account-password.test.ts`, 11 tests, all passing, including the two render-carry
  cases and a negative control that nothing is carried from a panel the user never opened.

Python, on the same head:

- Targeted: `pytest tests/test_production_web_app.py -k "password or account_password"` → **11 passed,
  52 deselected in 23.42 s**. Five of those are new here: the policy the Help tip names, the mismatched
  confirmation, the rejected credential reported as unchanged, the read naming the rule the change uses,
  and the cleared checkbox widening the self-service rule.
- Full suite: 22 disjoint chunks over 868 test files (`git ls-files tests | grep '\.py$' | grep
  '(^|/)test_' | sort`, `sort -u` also 868, `split -l 40`; per-chunk file counts add to 868). Final
  numbers: **8,666 passed / 395 skipped / 0 failed / 0 errors, plus 17 subtests passed** — 22 separate
  `pytest -q` processes (21 × 40 + 28 files), every one `rc=0` with no `FAILED` or `ERROR` line in its own
  log, 7,112 s of collected test time inside 2 h 08 m of wall clock (`03:02:45`–`05:15:10` UTC, in two
  waves because this host does not carry the suite in one process). `sum-auth001.py` re-proves the
  partition before it prints a total: the chunks' file counts sum to 868, equal to the live inventory, so
  no file was collected twice and none was missed. The pins are `head_before 75c0793aa…` and
  `head_after cfbc03e87…`, and the move between them is the witness file alone (0 files under `src/` or
  `tests/`), so the figure describes the tree the witness ran on. The 395 skips are the PostgreSQL
  families, which self-skip when no DSN is in the environment and run in CI's `postgres` job. No earlier
  unit's figure carries, because this unit changes Python source under `src/`.

## Witness

`apps/web/account-password-v26.mjs` drives a real Chrome against `production-login-server.py` — the
same `ProductionRuntime` callable `api/index.py` exports — over PostgreSQL. The preview server cannot
stand in: it has no password route and no CSRF handshake, so a run there would measure a fixture.

Run 7, on the committed head `75c0793aa` with a clean tree — functionally green, but rejected for
recording for the reason in defect 9, so its report lives outside the bundle as
`run7-screenshots-rejected.json` while the bundle carries run 9 below:

- **13 / 13 scenarios passed, 0 failed, `fatal: null`**, 0 page exceptions, 0 console errors, 0 API 5xx.
- Served bundles verified against disk: 5 bundles, 0 mismatches, fingerprint `73fc49df7e34f701`.
- Account-route ledger for the run: 9 requests — 2 GET 200 (the panel's policy reads), 5 POST 400 (the
  four halves of the rule in A04 plus the unchanged-credential refusal in A11), 1 POST 403 (a wrong-case
  current password in A06), 1 POST 200 (the change itself in A08). A05's mismatched verification is
  absent from the ledger on purpose: Help's step 6 is refused before anything leaves the page.

- Isolation measured, not intended: the shared `public` identity digest is
  `377c94f37450d3170b906a9cd9d704cc` before and after (39 `identity_users` rows, 0 attempts, 0 sessions),
  the run wrote inside its own schema `cubi_auth001_mxo43fgi7p5e`, and that schema is dropped at the end
  (`probe_after_drop.identity_users: null`).
- Negative control NC1: with the Password section removed the probe reports it absent
  (`planted_absence_reported: true`), and the undo is measured (`undo: "reinserted"`), so A02's pass is
  not vacuous.
- A01 records the rendered Edit menu rows, which now end in `edit.preferences` — Help's step 1 exists in
  the live DOM, not only in the source table.

Scenario chain: A01 step 1 opens the dialog · A02 steps 2-3, entries unusable until clicked · A03 step 3
opens the entries and shows the server's own rule · A04 each half of the rule refuses with its own code
and writes nothing · A05 step 6 names a mismatched verification without a request leaving the page ·
A06 the current password is case-sensitive, as printed page 84 states · A07 a second real session is
alive before the change · A08 steps 4-7 go through, the panel says so, the entries clear · A09 the old
credential is dead and the new one works on the product's own login route from a clean cookie jar ·
A10 the session minted before the change comes back signed out while the browser keeps working ·
A11/A11b the new credential cannot be submitted as its own change, in the browser and on the server.

Run 9 is the recorded witness, on the committed head `cfbc03e8720724fb479b4908ea029879bf5a459a` with 0
uncommitted files under `src` or `apps` (`runAt 2026-12-15T04:35:17.327Z`, server
`apps/web/e2e/production-login-server.py (ProductionRuntime over PostgreSQL)`, origin
`http://127.0.0.1:57830`, `account-password-v26.json`):

- **13 / 13 scenarios passed, 0 failed, `fatal: null`**, 0 page exceptions, 0 console errors, 0 API 5xx.
- Every panel capture records its own painted measurement first. A03 carries
  `{"painted":true,"top":430,"bottom":770,"height":340,"viewport":900,"message":{"top":659,"bottom":659,"textChars":0}}`
  — the empty status line that aborted run 8, now measured and accepted, because the entries and the OK
  are genuinely on screen — and the four scenarios that do have a sentence show it painted at top 651 /
  bottom 667 with 59 (A04), 46 (A05), 67 (A08) and 31 (A11) characters.
- The seven PNGs are seven different files — md5 `398c0f5f9e587c0325c51c2e3f90f4a8`,
  `cfa21f2e88ff2e46068613e218ad6fcd`, `05d06631653757fa173f0883382e32b2`, `216c8ae90f1ae80272ca41476f6d3132`,
  `175d778ed5a267f945a38deecd50678c`, `eaeab44670d1cc967e0864a3d772f18d`, `3da98e599048d06b95d9ccd247c00704`
  — against run 7's five panel shots sharing `616dc61e7583f47025be044815b50dde`. Each picture now shows
  the state its scenario judges, which is what made run 7 unacceptable for recording.
- Served bundles verified against disk: 5 bundles, 0 mismatches, fingerprint `73fc49df7e34f701`, and
  `main.bundle.js` at 5,486,850 bytes / sha256 `c790304830a18d2bd6105d65679bfe63e03d9b56956c7d9ece734e90cbfff592`
  — byte-identical to what run 7 served and to the build gate's digest, which is the measurement that
  shows the two witness corrections moved no product code.
- Account-route ledger for the run: 9 requests — 2 GET 200 (the panel's policy reads), 5 POST 400 (the
  four halves of the rule in A04 plus the unchanged-credential refusal in A11), 1 POST 403 (a wrong-case
  current password in A06), 1 POST 200 (the change itself in A08). A05's mismatched verification is
  absent from the ledger on purpose: Help's step 6 is refused before anything leaves the page, and the
  page answers it in Persian ("دو رمز عبوری که وارد کردید با هم برابر نیستند.").
- Isolation measured, not intended: the shared `public` identity digest is
  `377c94f37450d3170b906a9cd9d704cc` before and after (39 `identity_users` rows, 0 attempts, 0 sessions),
  every write landed inside the run's own schema `cubi_auth001_mxo7idz33d9m` (2 users, 9 sessions, 11
  attempts), and that schema is dropped at the end (`probe_after_drop.identity_users: null`).
- Negative control NC1: with the Password section removed the probe reports the four remaining tabs
  (`time-units, dates, currency, application`) and 0 inputs (`planted_absence_reported: true`), and the
  undo is measured (`undo: "reinserted"`), so A02's pass is not vacuous.
- A01 records the rendered Edit menu rows, ending in `edit.preferences` — Help's step 1 exists in the
  live DOM, not only in the source table.

Run 8 (`aaf8ba91b`, clean tree) is kept outside the bundle in the park directory as the run that found
defect 10: 2 of 3 scenarios, then the paint check refused A03's legitimately empty status line.

## Before/after run history

| Run | Head | Result | What it measured |
|---|---|---|---|
| 2 | pre-fix | FAIL A03, `WAIT_TIMEOUT: entries usable (last read {"v":false})` | the three product defects |
| 3 | after defects 1-3 | FAIL A05, `TypeError … 'PASSWORD_CONFIRM_MISMATCH'` | harness read a nested copy table that is flat |
| 4 | after defect 4 | FAIL A11 + report crash | a policy GET answered in place of the change POST |
| 5 | after defects 5-6 | FAIL NC1 | the control assumed a re-render |
| 6 | `a9e6ad7dd` (dirty tree) | 13/13, fingerprint `fa39be40aac43793` | green, but not on a committed head |
| 7 | `75c0793aa` (clean) | 13/13, fingerprint `73fc49df7e34f701` | the recorded witness; screenshots found unusable |
| 8 | `aaf8ba91b` (clean) | FAIL A03 at the paint check, defect 10 | the section was on screen, the empty status line was not |
| 9 | `cfbc03e87` (clean) | **13/13**, fingerprint `73fc49df7e34f701`, 7 distinct PNG md5s | the recorded witness: panel painted, screenshots hashed |

## Open decisions for the owner

1. Help's User Preferences dialog has twelve tabs; CUBI's dialog carries five sections (Time Units,
   Dates, Currency, Application, Password) stacked in one scroll. The Password section is therefore
   below the fold, which is what made run 7's screenshots identical. Stacking is a documented
   divergence, not a claim of parity; whether the dialog should get a real tab strip is the owner's call.
2. Help's tip hides the Password tab under LDAP and Cloud Connect authentication. CUBI authenticates
   against its own identity store, so the tab is always offered and the panel says so in its note. If
   CUBI ever fronts an LDAP directory, this section has to disappear, and the witness would then need a
   mode where its absence is the expected result.
3. `formatAccountPasswordRule` renders its sentence in English while the sibling strings in the same copy
   table are bilingual; the rule text comes from the server's answer, so the wording is not a locale
   lookup today. Whether the sentence should be localized like the rest is the owner's call.
