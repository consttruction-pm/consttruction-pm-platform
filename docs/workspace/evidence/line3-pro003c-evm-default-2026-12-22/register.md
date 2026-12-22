# Line 3 - PRO-003c: the Earned Value tab answers the Cost window's ETC method (unit 17)

Date: 2026-12-22. Line 3 (Help v26 audit and coverage matrix). Branch `feat/line3-pro003c-evm-default`
off landed main `5932faa99` (unit 16's squash), code commits `58b5d1338` + `c60216cb1` + `db492eda6` +
`5cae37d88`, PR #2704.

## Help v26 basis

Engineering Guide `G57535-02`, read from `docs/reference/help/engineering-v26/pages.txt` (`latin-1`,
43,090 `\n`-lines, 815 form feeds, and `\r\n` inside the lines - a one-line `grep` for a sentence the
PDF wrapped across two lines finds nothing, which is what happened to `PF_ONE` here).

The tab itself - `:30972`:

- "The Earned Value tab enables you to specify default settings for calculating earned value." The page
  title at `:30965` is "Earned Value tab - Admin Preferences dialog box (P6 Professional Only)".

Its five ETC bullets - `:30989-31003`, "Technique for computing Estimate To Complete (ETC)". These are
the only words the guide prints for an ETC method, so they are the words CUBI reuses verbatim:

- `:30990` "ETC = remaining cost for activity: Choose to calculate …"
- `:30993-30994` "ETC = PF * (Budget at Completion – Earned Value Cost), where / PF = 1: Choose …" -
  one printed option split by the page's wrap, which is why the label had to be matched against a
  whitespace-flattened corpus rather than a single line.
- `:30996` "PF = 1/Cost Performance Index", `:30998` "PF = 1/ (Cost Performance Index * Schedule
  Performance Index)", `:31001` "PF =: … type a factor in the PF field."

The glossary makes the technique the answer, not a hint:

- `:37919-37922` - "Estimate to Complete (ETC): The estimated cost to complete the activity. Computed as
  either the remaining total cost for the activity (Remaining Total Cost), or as PF * (Budget at
  Completion - Earned Value Cost), **depending on the earned-value technique selected** for the
  activity's WBS."
- `:37910-37914` - Estimate at Completion "…= Actual Cost + Estimate to Complete. Note that the method
  for computing Estimate to Complete depends on the earned-value technique selected…".

## What was missing before this unit

The stored default existed and was honoured server-side - ADM-004f shipped the tab
(`p6_earned_value_defaults.py`, with `DEFAULT_EV_ETC_TECHNIQUE` at `:267`, the merge refusal for unknown
keys at `:299-317`, the unused-factor rule at `:364-367`, validation at `:377-393`) and the read model
resolves an unnamed measurement from it (`p6_earned_value_read_model.py:567`
`etc_method = ETC_METHOD_BY_TAB_TECHNIQUE[tab.etc_technique]`). The Cost window defeated that on every
submit. On `5932faa99`:

- `apps/web/src/workspace-cost.ts:850` opened its state on `etcMethod: "REMAINING_COST"`;
- `:524` set `etc_method: input.etcMethod` unconditionally, so the request always named a method and the
  server-side resolution never ran;
- `:1035` built the select as `${escapeHtml(method)}`, printing `PF_ONE` and `USER_PF` - stored tokens,
  which the guide never prints - while the Administration dialog already had the printed sentences.

So the window that measures cost was the one place an administrator's Earned Value tab could not be
seen, and it dressed its own default in the guide's absence.

## What shipped

- `apps/web/src/workspace-cost.ts`
  - `EVM_METHOD_PROJECT_DEFAULT = ""` (`:62`), `EtcMethodChoice` (`:63`), and `EVM_METHOD_CHOICES`
    (`:64`) which is the five methods with that choice in front.
  - `earnedValueChoiceLabel(value, translate)` (`:71`) - the printed sentence when the guide has one, the
    stored token when it does not. That second half is load-bearing: the answer's `pv_method` carries
    engine identities (`LINEAR_WORKING_DAYS_ACTIVITY_BUDGET`, `PERIOD_BUCKET_PV`) that are not Help
    vocabulary, and dressing them in borrowed wording would fake parity.
  - the payload builder (`:548-571`) omits `etc_method` for the default and sends `performance_factor`
    only with `USER_PF`; state opens on the default (`:889`); the form's leading option is
    `t("Earned Value tab default", "پیش‌فرض زبانهٔ ارزش کسب‌شده")` (`:1090`); each remaining option is
    painted through `earnedValueChoiceLabel`; the result cells credit whoever decided (`:1055-1061`);
    the submit handler writes the selection back to state (`:1641`), so the credit line describes the
    measurement on screen and not the last `change` event.
- `apps/web/src/workspace-administration.ts` - `EV_CHOICE_LABELS` is exported rather than restated, so
  the two windows share one Help vocabulary and a test cannot bless a paraphrase of the other's.
- `src/construction_pm/http/project_lifecycle_routes.py` and the read model were **not** changed - the
  server already answered an unnamed measurement. The route's blank-string guard (`:12074-12078`,
  `EVM_ETC_METHOD_INVALID`) is why "no choice" is an absent key rather than `""`.

## The six rules, and what witnesses each

| Rule | Help | Witness |
|---|---|---|
| A measurement that names no method is answered by the tab | `:30972` + `:37919-37922` | client payload + route (3 new) + browser act "tab answered the window" |
| The panel opens on the tab, not on a method of its own | `:30972` | client `methodOptions` + browser `openedOn` |
| Each method is painted the guide's own sentence | `:30989-31003` | client + browser (no stored spelling survives in the option list, and the answer cell equals the panel's `PF_ONE` label) |
| A method the guide does not name stays as stored | derived from `:30989-31003` | client (`LINEAR_WORKING_DAYS_ACTIVITY_BUDGET`, `PERIOD_BUCKET_PV`) |
| A measurement that names a method keeps it, and prices it | `:31001-31003` | client + served + browser (USER_PF × 2 → 1250.000 against the tab's 625.000) |
| The result says who set the method | derived - Help puts the setting on the tab only | submit-driven client case + browser `Method set by` wait |

The credit cell exists for the same reason `data-cost-default-source` did in unit 16: a field the
programme filled must not read as a decision the user made.

## Decision where Help is silent: the name of the absence

Help names the dialog (`:30965`) and the five bullets (`:30989-31003`), never a sixth label for
"defer to the tab". Three options:

1. **Invent a mechanism word** ("server default", "inherit") - rejected: the guide's own word for the
   place is the Earned Value tab, and a window is audited against printed text.
2. **Leave the option unlabelled** - rejected: an empty `<option>` reads as a validation failure.
3. **Name the tab, not the mechanism** - taken: "Earned Value tab default" / "پیش‌فرض زبانهٔ ارزش
   کسب‌شده", and the submitted value stays `""` so nothing travels that the guide does not describe.

## Not claimed / still open after this unit

- **The per-WBS half of the guide.** `:7261-7270` ("Define earned value settings for a specific work
  breakdown structure element") and the glossary's "selected for the activity's WBS" put the technique on
  the WBS element. CUBI models one project-level tab - `grep -rn etc_technique src/construction_pm`
  answers only `p6_earned_value_defaults.py` and the read model - so the window defers to that single
  stored default. Recorded as a modelling gap, not as parity; deciding it is a line-3 reconciliation
  question and is booked, not fixed under this unit.
- **The tab's other fields.** This unit moved the ETC half only. The performance-percent technique and
  the earned-value calculation mode stay where ADM-004f put them; the Cost window shows the answer's
  `pv_method` as stored, and no wording was invented for it.
- **The preview cannot show the tab's own default pricing.** `preview-rps-01` stores
  `etc_technique = REMAINING_COST` and its captured baseline carries no remaining cost, so the core
  refuses (`scheduling/earned_value.py:209-212`, `EARNED_VALUE_REMAINING_COST_REQUIRED`). Both RED runs
  below tripped on that. It is the seed's property, not a defect - and the same refusal is what the
  window used to guarantee on every submit, since its own opening method was `REMAINING_COST`.
- **Budget-line links, cost periodization, derived variance, Postgres mirror of cost facts** stay open on
  COST-002 as before; none of them is what the tab answers.

## Witnesses and numbers

| Layer | Result |
|---|---|
| python (new) | `tests/test_p6_earned_value_http.py` +3 - an unnamed POST is answered by the stored tab (PF_ONE, ETC 500, EAC 1350); a caller-named method beats the tab and a stored factor travels only with `USER_PF`; a blank `etc_method` is 400 `EVM_ETC_METHOD_INVALID` |
| python (suites) | that file **8 passed**; with `tests/test_p6_earned_value_read_model.py` **21 passed** |
| client | `apps/web/src/workspace-cost.test.ts` **30 passed / 0 failed** (7 new), `tsx --test`; with `apps/web/src/workspace-administration.test.ts` **220 passed / 0 failed** |
| browser harness | `apps/web/e2e/cost-capture-v26.mjs` +scenario 10, `node --check` clean, `node --test e2e/harness-selectors.test.mjs` **16 passed** |
| CI browser witness | run [`51033856594`](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51033856594) - `verdict=GREEN status=passed scenarios=10 pass=10 fail=0 gitHead=5cae37d88 testedCodeSha=5cae37d88`, artifact `cost-capture-v26.mjs-witness-ci-51033856594` (id 17537370470) |
| matrix | line 88 (PRO-003) status clause extended; §2.1 head row added; `tests/test_matrix_row_shape.py` **7 passed** |
| ledger | `cost-capture-v26` re-scored from that artifact by `scenario-register-row-sync.mjs`: `VERIFIED 10+0-10`, evidence `github-actions run 51033856594 (line5-browser-witness)`, the old 9-scenario claim kept as one `Previously:` level; `CB53_SYNC_CONTROL=1` on the same artifact refused all 7 planted falsifications |

Scenario 10's own record from the artifact: `openedOn: "Earned Value tab default"`, `tabAnswer: "ETC = PF
* (Budget at Completion – Earned Value Cost), where PF = 1"`, `etcFromTab: 625.000` with
`factorFromTab: 1`, `etcNamed: 1250.000` with `namedMethod: USER_PF` and `factorNamed: 2`,
`blank: EVM_ETC_METHOD_INVALID`, `restored: REMAINING_COST` with
`restoredAnswer: EARNED_VALUE_REMAINING_COST_REQUIRED`, and no exceptions, console errors or failed
requests. Three screenshots: `10-panel-opens-on-the-earned-value-tab.png`,
`10-earned-value-tab-answered-the-window.png`, `10-fa-panel-opens-on-the-tab.png`.

The two RED runs are part of the witness, not noise around it:

- [`51028997798`](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51028997798)
  - `verdict=RED scenarios=11 pass=9 fail=2 gitHead=c60216cb1`, `WAIT_TIMEOUT: the named measurement
  replaced the tab's answer`. `preview-server.log` showed the page's own POST answered 400: the named
  counterweight was `REMAINING_COST`, which this baseline cannot price. Fixed in `db492eda6` by naming
  `USER_PF` with a factor of 2 - a number the administrator never stored, so the two measurements must
  disagree in both method and amount - with a `sleep(400)` after the select because the change re-renders
  the panel and typing into the replaced input would type into a detached node.
- [`51031525848`](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51031525848)
  - same counts, `gitHead=db492eda6`, and one clause later: `ASSERTION_FAILED: an unnamed measurement
  outlived the tab it was answered by: undefined`. The restore round-trip was green; the key-less POST
  that followed answered 400 `EARNED_VALUE_REMAINING_COST_REQUIRED` because the tab had gone back to
  `REMAINING_COST`, and the assertion asked that default for a number it cannot give. Fixed in
  `5cae37d88` by grading the clause the way the engine can be graded on any tab: an unnamed measurement
  and one that names the restored technique must be indistinguishable in status *and* code, and only when
  the technique prices does the answer also have to carry it. A cached or invented method differs in
  either status or code, so the control got stronger, not weaker.

No local browser run: `line5-browser-witness.yml` is `workflow_dispatch`-only and this worktree has no
`node_modules` (its `npm run build` is what the managed preview needs), so the CI verdict above is the
browser witness.

## Mutation controls

Every clause had to be load-bearing. Each splice was written into the shipped file, run against the
client suite, and restored byte-identically (`restored byte-identical: True`).

| Mutant | Splice | Result |
|---|---|---|
| M1 - the window always sends the key | the omit-guard at `:562` → send `etc_method` unconditionally | 3 failed / 27 passed - "naming no method leaves the key out of the request…", "an unnamed measurement still posts, and a named one still names", and the submit-driven case |
| M2 - the panel opens on a method of its own | state init → `"REMAINING_COST"` | 1 failed / 29 passed - "the earned-value panel opens on the Earned Value tab rather than on a method of its own" |
| M3 - the stored spelling is painted | `earnedValueChoiceLabel` returns `value` | 4 failed / 26 passed - the wording case, the Persian case, the guide-absent case, and the submit-driven case |
| M4 - wording is invented for the tab | the option label → "Project default" | 1 failed / 29 passed - the opening case |
| M5 - a factor travels with the default | factor guard → send whenever the field is filled | 2 failed / 28 passed - "earned-value payload carries only the selection, never computed values" and the key-omission case |
| M6 - the cell never credits the tab | the `Method set by` ternary → a never-matching constant | 1 failed / 29 passed - the submit-driven case, on its second pass |

M6 is the reason the submit-driven case exists. On the first pass the five payload and render tests never
reached the result cells, and M6 survived its own suite - the driver printed "SURVIVED - the suite does
not measure this" - while a CI witness dispatch cannot be spliced cheaply. `submitEarnedValue` now posts
the panel's real form through the mount, behind a stubbed `FormData` and the same `[data-cost-evm-form]`
probe the listener uses, and asserts both halves of the credit line in the markup the mount rendered,
unnamed and named. The second pass killed M6 and moved M1 and M3 from 2 and 3 failures to 3 and 4, which
is the shape this table reports.

## Ledger

`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` carried `cost-capture-v26` at 9 scenarios from a
dated local census. `cost-capture-v26` is now in
`docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs`'s `HARNESS` list, so the row is
rewritten by that tool from the downloaded artifact (`10+0-10`, `github-actions run 51033856594
(line5-browser-witness)`, the 9-scenario claim kept as one `Previously:` level) rather than typed. The
instrument's falsification control (`CB53_SYNC_CONTROL=1`) still refuses planted edits on the same
artifact.

## One defect CI saw and the local suite could not

The first green-looking push of this unit failed both web typecheck jobs on `486b370c2`:

```
src/workspace-cost.test.ts(1220,22): error TS2554: Expected 2 arguments, but got 1.
src/workspace-cost.test.ts(1227,22): error TS2554: Expected 3-4 arguments, but got 2.
src/workspace-cost.test.ts(1230,16): error TS2722: Cannot invoke an object which is possibly 'undefined'.
src/workspace-cost.test.ts(1230,22): error TS2554: Expected 3 arguments, but got 2.
```

Cause: the stub transport that the new submit test wraps forwarded only the leading arguments, but
`ApiTransport` (`apps/web/src/client.ts:33-43`) requires the `ProjectContext` on every leg and declares
`delete` optionally. The suite stayed green locally because it runs through `tsx`, which strips types and
never checks arity - so the "30 passed / 0 failed" line above was true and insufficient at the same time.

Fixed in `d0fa2d993` by forwarding `context` (and `idempotencyKey`) on all three legs and guarding the
optional delete leg. Verified on this tree rather than on CI: `tsc --noEmit` in `apps/web` exits 0 and the
suite still reports 30 passed / 0 failed. A worktree has no `node_modules`, so the local typecheck was
reached by junctioning `apps/web/node_modules` to the base clone's copy
(`D:/CUBI/AppData/Local/cubi-base001/apps/web/node_modules`), which carries `typescript`; the junction is
scratch and lives outside the repo. Booking the general rule for line 3: **every apps/web test edit gets
`tsc --noEmit` locally, not only a `tsx --test` run.**

## Pointers

- Code: `apps/web/src/workspace-cost.ts` (`EVM_METHOD_PROJECT_DEFAULT` `:62`, `EVM_METHOD_CHOICES` `:64`,
  `earnedValueChoiceLabel` `:71`, `buildEarnedValuePayload` `:548-571`, state `:889`, cells `:1055-1061`,
  select `:1090`, submit `:1626-1647`), `apps/web/src/workspace-administration.ts` (`EV_CHOICE_LABELS`)
- Read for the tab's own register: `src/construction_pm/p6_earned_value_defaults.py` (`:267`,
  `:295-317`, `:364-393`), `src/construction_pm/p6_earned_value_read_model.py:560-567`,
  `src/construction_pm/scheduling/earned_value.py:209-212`,
  `src/construction_pm/http/project_lifecycle_routes.py:12061-12093`
- Tests: `tests/test_p6_earned_value_http.py`, `tests/test_p6_earned_value_read_model.py`,
  `apps/web/src/workspace-cost.test.ts`, `apps/web/e2e/cost-capture-v26.mjs` (scenario 10)
- Matrix: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` line 88
  (PRO-003) + section 2.1 head row; suite ledger `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`
  line 35
- Previous unit: `../line3-cost002c-project-default-expense-2026-12-22/register.md` (unit 16, landed
  `5932faa99`)
- PR: https://github.com/consttruction-pm/consttruction-pm-platform/pull/2704
