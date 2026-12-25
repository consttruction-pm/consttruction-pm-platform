## What this lands

Parity ledger rows 113 (Enter email settings), 114 (Set wizard options) and 116 (Set startup options)
of Edit > User Preferences. Each had client code and unit tests on this tree and no served-browser
witness, and no proof that a mail credential could not ride the OK press into a stored preference or
onto the wire.

- A per-user preference register (`cubi:workspace-user-preferences:v1:<user id>` in localStorage) for
  the mail profile, the two wizard boxes and the three Application Startup choices. There is no
  user-tier server route, and the pytest companion proves that negatively over the served preview.
- The E-mail, Assistance and Application tabs on the User Preferences dialog, grouped as the corpus
  groups them, with the Password button deliberately absent rather than painted empty.
- The Welcome dialog and the two at-startup dialogs, raised once per page load.
- One wizard engine (`cubi-create-wizard.v1`) over the New Activity and New Resource forms, so the
  boxes change which markup the same create button opens.
- `apps/web/e2e/adm004o-user-prefs-email-wizard-startup-v26.mjs`: six scenarios over one preview and
  one browser, plus three extra boots for the Application tab.

## Boundary

No secret ever lands in a stored preference, a log or an artifact. The harness proves the credential
fields are absent from the payload rather than merely empty, three ways (not in the DOM, not in the
submitted FormData, no credential-shaped key in the stored record) and non-vacuously: it plants a
`userPrefs.mail.password` input the product does not ship, shows the same instrument reads it, and
shows the register refuses the whole write with the stored bytes unmoved.

## Booking

The harness is named in `scenario-register-row-sync.mjs`, given its register row under the WS-009/WS-010
rule (created empty, scored from the artifact), and pinned in `tests/test_witness_ci_boot_contract.py`
and in `line5-closure-census.mjs` at six scenarios.

Booked from Actions run **51713107562** on `d192c9710`: 6 scenarios, 6 pass / 0 fail, 0 exceptions,
0 consoleErrors, 0 apiFailures, `gitHead == testedCodeSha`, `prefWrites 0`. The ledger row reads
VERIFIED 6+0-6 with that run as its evidence, written by `--apply` after the dry pass and the control's
9 planted falsifications. Help-topic rows move on the same artifact: 113 GAP -> PARTIAL (the three
groups, the protocol/port/security rules, per-account persistence and the read-out are witnessed; no
credential ships and no mail transport exists), 114 GAP -> MATCH, 116 GAP -> MATCH. Over 192 scored rows
the register goes GAP 44 -> 41, PARTIAL 90 -> 91, MATCH 56 -> 58, and the coverage ledger was regenerated
to agree.

The walk went red on five dispatches before it held, and decision register D-723 records why rather than
only that. Two were the product: `syncUserPreferencePanels` was reachable only at dialog open (run
51686401799 timed out on server fields the dialog believed it had opened) and an accepted OK left the
dialog standing behind the render that reopened it (run 51689913644, five scenarios at once) - both fixes
ship here. The other three were one shape: an invented payload count asserted with the wrong predicate; a
wire census promised empty when an accepted personal-preference OK legitimately publishes the shared
activity layout (a pre-existing fall-through, now measured as one publish per accepted press and none per
refusal, with writes classified by whole path after `/activit/i` was caught matching the publish); and a
window tab reached for instead of a window opened, replaced by `openResourcesWindow` with the shell's own
active-window marker as the wait.

## Verification

Served browser: run 51713107562, six legs green, three extra boots, nine screenshots and the preview's
request log in the retained artifact, all indexed in
`docs/workspace/evidence/adm004o-user-prefs-email-wizard-startup-2026-12-25/`.

On the tree: `harness-selectors` 59/59, `witness-teardown` 14/14, `witness-boot` 12/12,
`workspace-preference-live-wiring` 6/6 (`npx --yes tsx --test`), `workspace-user-preferences` 17/17,
`workspace-create-wizard` 13/13, `line5-closure-census` GREEN, `build-help-coverage-matrix --check` clean
over 974 topics, `register-run-claims --check` and `--control` exit 0, `pin_cites` ok over 46 code cites
with its selftest firing, plus `pin_booked_cites` over the booking prose (77 lines: 20 code cites and 2
located doc/corpus cites span-checked, 17 bare spans continuing the nearest preceding file, 0 unresolved;
its `--selftest` fires 4 locator and 4 check falsifications).

On the sixth merged tree (`124286a6a`, main `76f788487` inside) — superseded by the ninth merge below, kept because
the legs that greened ran on it — every one of those gates was re-read rather than carried:
`line5-closure-census` GREEN over `register=140 rows, line-5 verified=30 partial=1 zero-scenario=1` with
`CONTROL PASS: all 7 planted falsifications were refused`, `build-help-coverage-matrix --check` matching its inputs
over 974 Help topics, `register-run-claims --check` at `14 claims, 0 rows refusing` and `--control` exit 0,
`build-key-matrix --check` `GREEN written=0 compared=3`, the row-sync dry pass re-scoring this unit's row at
`line=141 status=VERIFIED scenarios=6+0-6` with `git status --porcelain` clean over the ledger afterwards and its
control refusing 12 plants, `harness-selectors` **61/61** (this head's 59, line 4's row-98 Save-press referee from #2827, and main's new row-99
leg-count guard from #2830), `witness-boot` 12/12, `identity-source` 38/38, typecheck clean on the compiler `apps/web` ships,
`pin_cites` / `pin_booked_cites` ok with their plants firing, and `pytest -q` over the ten booking/guard files answers
**89 passed / 0 failed in 4:55** — two files more and thirteen tests more than the eight-file/76-test reading above,
because main's fourth move brought HS-023's `test_witness_attribution.py` and line 5's
`test_res006_primary_resource_decisions.py` into the set this unit has to be green against.

## After main moved (HS-022, #2821)

`424adfa55` changed `scenario-register-row-sync.mjs` so a clean re-score closes an open root cause, which
rewrote this branch's row through the merged tool: the only cell that moved is root_cause `unknown` ->
`unknown (fixed)`. One file conflicted - `register-run-claims.json`, a cache both sides appended to - and
the repair was proven as a set relation before being typed: base 123 runs, ours 124, theirs 124, merged
125 equal to `ours | theirs` with nothing dropped from either side.

HS-022 also pinned `register-evidence-kinds.json` as a snapshot of the evidence census, and three booking
tests on main assert it equals the live register; ADM-004o's row is the 140th, so all three refused the
merge. The snapshot was re-pinned from `register-run-claims.mjs --check` on this checkout rather than by
hand - `rows 139 -> 140`, `kinds.ci 92 -> 93`, plus the two provenance fields - and nothing else in the
file moved. The merged tree then answered **76 passed / 0 failed in 7:49** across those eight pytest files.

One leg needed a repeat and it is booked as history: `witness-teardown` read 13/14 on its first merged-tree
run, next to a concurrent Actions fetch on a 2-core host, and 14/14 on the two runs after.

## After main moved again (`4e31187a0` #2824, `769dcc66f` #2825, `dc20863bd` #2827)

main moved three times under this branch while its CI was being read. The third move is line 4's own docs
booking (`dc20863bd`) on a file this unit never touched, so it was taken whole and the merge proves it: index
blob `6a3293f60` equals `origin/main`'s, and one path is staged. For the second move, every file main changed
since the base `424adfa55` is accounted for - 14 byte-identical to main, 3 documented unions, 0 left behind.

`apps/web/e2e/harness-selectors.test.mjs` conflicted because both sides appended a guard block to the end of
the same file: ADM-004o's driver contract and line 4's row-98 Save-press referee. `resolve_guard_conflict.py`
strips the markers as ours-then-theirs and refuses unless the result is exactly that - one conflict region, no
marker surviving, `test(` counts adding up, every non-blank line of both stage blobs present, no line neither
side wrote, file still closing on a block. It reported 2711 -> 2708 lines, and the merged suite answers
**60 tests / 60 pass / 0 fail**: 59 from this head plus row 98's, with both new test names running side by
side (`harness-selectors.test.mjs:2592` and `:2649`).

`register-run-claims.json` conflicted as a cache both lines appended to. It was re-captured through the shipped
instrument (`register-run-claims.mjs --fetch`) rather than merged by hand, since the map is a projection of the
register: 125 runs, main's 124 entries present with unchanged contents, `51484082146` retired because row 98's
re-score stopped citing it as a claim and `51710848652` added because it now does. `--check` on the merged tree
agrees independently: `140 rows, 129 citations, 125 distinct runs, 0 cited runs absent from the map`. The
ledger took both sides too - row 98's re-score is the only thing of theirs it changed, and ADM-004o's row is
byte-identical to the head it was booked from.

`register-evidence-kinds.json` needed no second re-pin, and that is a reading rather than an assumption: the
live census on the merged tree still answers `rows 140`, `ci 93`, `47 non-CI / 0 relocate / 23 as written /
1 dir-only / 23 phrase-only`, because row 98 changed which run it names without changing the kind of evidence.

Gates were re-run on the merged tree, not carried over: `line5-closure-census` GREEN over 140 ledger rows,
`build-help-coverage-matrix.mjs --check` clean over 974 topics, `register-run-claims.mjs --check` and
`--control` exit 0, `harness-selectors` 60/60, `identity-source` 38/38, `identity-environments` 9/9, typecheck
clean, `pin_cites` ok over 46 code cites (5 primitive + 4 tally negatives firing) and `pin_booked_cites` ok
over 77 booked lines (4 locator + 4 check plants firing), and `pytest -q` over the eight booking/guard files
answers **76 passed / 0 failed in 3:47**.

## After main moved a fourth time (`287c8796e` #2828, `ffd2daa5b` #2831)

main took HS-023's witness-attribution rule and line 5's CB-68 Global Change unit while this PR's full python
suite was still running. This merge conflicted in no file at all, which is a claim to check rather than enjoy,
so `prove_merge3.py` reads every file main changed since the previously merged main head `dc20863bd` and files
it as carried, unioned or left behind:

    files main changed since dc20863bd: 22
    carried byte-identical to main: 18
    unions: help-coverage-matrix.tsv (theirs +2 ours +3), help-topic-verdicts.tsv (theirs +2 ours +3),
            scenario-register-row-sync.mjs (theirs +73 ours +6),
            v26-window-traceability-and-acceptance-matrix.md (theirs +1 ours +1) - 0 lost, 0 invented
    left behind: 0

The four unions are the two parity tables (CB-68 books Global Change rows, this unit books 113/114/116), the
§2.1 change log (two rows appended at different offsets) and the row-sync tool, where HS-023's rewrite -
`ownersOf`, longest-name match plus a contested refusal - lands beside this branch's six-line `HARNESS_NAMED`
annotation. HS-023 is exactly the rule this unit met from the other side when a dispatch was refused with
`HARNESS_NOT_ON_TARGET: adm004o-user-prefs-email-wizard-startup-v26 is not apps/web/e2e/…`, so the tool and the
branch agree; the row was re-scored dry under main's new matcher and did not move. The three files that
conflicted in the earlier merges - the ledger, `register-run-claims.json`, `harness-selectors.test.mjs` - are
not in main's changed set this time.

## Two tracked reds were this branch's own doing

**`Line 5 keyboard matrix reproducibility`.** Run 51732388986 failed on this PR's head while main's own push of
the same workflow was green. This unit adds 104 lines to `apps/web/src/workspace-desktop-shell.ts` above the
shortcut catalogue, so every generated cite below that point moves by a uniform +34 - `shortcut.new` reads
`:2537` where the committed register still says `:2503`. 19 rows of K115-K136 differ in both
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` and the `.md`, with no line-count or byte-count change,
no verdict moving, and no coverage figure moving. It was repaired by the instrument's own generate path rather
than by editing the register, and the leg's three steps were then read locally: `build-key-matrix.mjs --check` →
`CHECK RESULT GREEN written=0 compared=3`, `line5-closure-census.mjs` → GREEN over the same 140 register rows,
and with `LINE5_CENSUS_CONTROL=1` → `CONTROL PASS: all 6 planted falsifications were refused`. The generator's
third output, `key-audit-v26/search-matrix.tsv`, came back byte-identical and EOL-smudged only, so it was
restored rather than committed. CI agrees: run 51734108163 is green on this head.

**`ConstructionPM CI`.** Run 51734108122 answered **1 failed / 12,789 passed** on each of 3.11, 3.12 and 3.13,
one test: `tests/test_res006_primary_resource_decisions.py::test_d2_the_field_belongs_to_activity_details_and_the_create_dialog_does_not_offer_it`,
`assert [] == ['activity_id', ...]`. Main has no `activityCreateControls` in `apps/web/src/workspace-view.ts`
and this head has three, so the break is this branch's, not line 2's: RES-006's D2 pin read the New Activity
form as twelve literal `name="..."` attributes between the form tag and its first `</form>`, and ADM-004o row
114 moved that markup into one control map that both the flat form and the New Activity Wizard page - a guide
that re-declared the controls would be a second writer of the create form. The pin now reads the form where it
lives with the same claim: the map's keys in order must be exactly those twelve, each key's own element must be
named for its key, the flat branch must list the same twelve, the wizard branch must still draw from the map,
and `primary_resource` must appear in none of it. It also refuses a source whose anchors moved out from under
it, naming which one, because a pin that silently returns `[]` reports the product as broken when it is the pin
that is broken. Four plants are booked as their own test - a thirteenth `primary_resource` control, a renamed
duration element, a flat order missing `cost_account_id`, and each anchor replaced - and the file answers
**8 passed**.

One consequence of the keyboard-matrix repair belongs to line 5 and is disclosed rather than silently fixed:
main reads `overrides: … premise moved 0`, this head reads `premise moved 3`.
`key-matrix-overrides.tsv` pins three dispositions (K130, K133, K134) by a fingerprint of a span in the same
file this unit moved, and re-capturing authored evidence against a new tree is that line's booking. Those rows
are untouched here.

## After main moved a fifth and sixth time (`4a01bd6db` #2830, `76f788487` #2832)

main took HS-023's row-99 re-score and then its landing booking while this PR's gates were being re-read. Six files
changed and three conflicted, all of them pin tables or projections both lines append to, so each was resolved by
construction and read back. `prove_merge4.py` first fires 8 plants on its own re-capture exemption - a dropped run
entry, a rewritten conclusion, a halved citation class and any differing key outside the whitelist still refuse - and
then classifies the merge:

    files main changed since ffd2daa5b: 6
    carried byte-identical to main: 1          docs/deploy/PRODUCTION_VERCEL.md
    unions: harness-selectors.test.mjs (theirs +96 ours +188)
            CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv (theirs +1 ours +1)
            line5-closure-census.mjs (theirs +24 ours +8) - 0 lost, 0 restored, 0 invented
    re-captured projections: register-evidence-kinds.json, register-run-claims.json
    node --check over the merged script files: all parse
    PROVEN: 0 file(s) left behind over 6 changed by main

`register-run-claims.json` was again re-captured through `register-run-claims.mjs --fetch` rather than merged by hand,
and proved as a set relation: base 124 runs, ours 125, theirs 125, merged 126 - every one of main's 125 entries
present with byte-identical contents, every one of ours present, the only addition over main being `51713107562`.
`register-evidence-kinds.json` was re-pinned from `register-run-claims.mjs --check` on the merged tree, which answers
`rows 140, ci 94, resolvable 22, phrase-only 23, dir-only 1, relocate 0, unresolvable 0, ambiguous 0`: both sides'
readings compose, main moved ci 92 -> 93 for row 99 and this branch moved rows 139 -> 140, so the merged snapshot is
neither parent's 93 but this tree's 94.

That proof also settled the third-walk question **for the tree at `124286a6a`**: no byte moved between
`798dc517b` — the head run 51738676493 served and certified — and that merged tree, across `apps/web/src`,
`src/construction_pm` whole, `apps/web/identity-source.test.mjs` and this unit's own harness file. The eighth merge
narrows the claim rather than dropping it: main's #2826 does move 6 files under `src/construction_pm`, so the
argument is re-issued against the surface the walk actually drove and is carried by its own instrument,
`prove_walked_surface.py`, which reads all 7 walked paths (`apps/web/src`, the harness, `identity-source.test.mjs`,
`src/construction_pm/preview`, `http/project_lifecycle_routes.py`, `security_privileges.py`, `privilege_gates.py`)
UNCHANGED from `798dc517b` to `3f2b08212` — and refuses to certify if its negative control, `mcp_server.py` over the
same range, fails to report movement. It reports `MOVED`, so the loop is not blind.

## The third tracked red was the fifth merge's own doing

Run 51742144152 died in the `repro` leg's census step with `SyntaxError: Unexpected token ':'`. The cause was this
branch's merge repair, not main's and not the product: `resolve_census_union.py` anchored my 8-line pin block at "the
last line main added at or after the `global-change-v26` anchor", and #2830 added lines in *two* places in
`line5-closure-census.mjs` - the `EXPECT.register.verified` object and a seventh control mutant further down - so the
block landed inside the `mutants` array, past the object's close.

The line-wise reconciliation could not see it: Counter arithmetic is order-blind, and every line either side wrote was
present, in the wrong block. So the instrument grew the guard that was missing - `prove_merge4.py` now hands every
merged `.mjs` in main's changed set to `node --check` against the **committed** blob, and that gate fires on
`670c58bfb` (the head that shipped the misplaced block) with `DOES NOT PARSE …line5-closure-census.mjs`, then reports
`all parse` on the repaired tree. The repair (`fix_census_union.py`) relocates the block after main's
`"activity-details-behavior-v26": "10"` pin, refuses any change in the file's line count (16 lines move: +8 at 164,
-8 at 336), and asks node whether the result parses. On the merged tree the census then reads
`keyboard=136 context=193 search=52 toolbar=139 register=140 rows, line-5 verified=30 partial=1 zero-scenario=1` ->
GREEN, and `LINE5_CENSUS_CONTROL=1` -> `CONTROL PASS: all 7 planted falsifications were refused`, main's seventh
included.

`apps/web/e2e/witness-teardown.test.mjs` read 13/14 on one merged-tree run and 14/14 on the runs before and after it,
same shape as the earlier occurrence: its holder process gets a fixed 1200 ms to open the leaf before the probe, and
that grace expires on a 2-core host while a sibling line's typecheck and selector suite are both running. The leg is
not in any tracked workflow (`grep -rn "witness-teardown\|node --test" .github/workflows/*.yml` returns nothing), so
it is recorded here as a measured local flake rather than repaired in another line's file from this branch.

## Main moved three more times; the eighth merge had to be taken (`fe43dfda4` #2829, `00136a7fe` #2826, `a377b993a` #2834)

The first of those was a pure carry and was going to be landed over rather than merged: at `124286a6a`,
`git merge-tree --write-tree origin/main HEAD` against `fe43dfda4` answered `b4eb95cf8…` with a clean exit, and
#2829's only file (`docs/design/CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md`) sits in no path this branch changes —
the merged tree carries main's blob `66f335293…`, not the `391d56c8f…` this head held. Then main took two moves that
change what the gate measures: **#2826** edits 6 files under `src/construction_pm` and 6 test files, and **#2834**
(HS-024) moves the ledger, `line5-closure-census.mjs`, `scenario-register-row-sync.mjs` and both generated caches. A
main delta carrying Python is not a carry, so this branch merged all three in one pass — head `3f2b08212`, nine
merges of main in total.

`prove_merge5.py` (the same instrument, retargeted, with its 9-plant exemption selftest firing first) classifies
every file main changed since `76f788487`:

    files main changed since 76f788487: 36            (+2439 / -112)
    carried byte-identical to main: 31
    unions: CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv (theirs +1 ours +1)
            line5-closure-census.mjs (theirs +12 ours +8)
            scenario-register-row-sync.mjs (theirs +58 ours +6) - 0 lost, 0 restored, 0 invented
    re-captured projections: register-evidence-kinds.json, register-run-claims.json
    node --check over the merged scripts: all parse
    compile() over the merged python main touched: 16 files, 0 failures
    PROVEN: 0 file(s) left behind over 36 changed by main

The merge commit's tree `77c8dccaa…` differs from the raw `merge-tree` prediction `2c0f8f1d0…` in **exactly** those
two cache paths — the citable line that git resolved nothing by hand and the only hand-work was re-capture. The
ledger auto-merged to 141 lines (header + 140 data rows) holding both `adm004o-user-prefs-email-wizard-startup-v26`
and main's `monitor-thresholds-v26`; ADM-004o's census pin survives at `:174` beside main's new `partial` pin at
`:172`; this branch's `HARNESS_NAMED` entry survives at `:291` under HS-024's rewrite.

HS-024 is the reason the row-sync leg is not a formality here. Its new `scopeHeld()` refuses to promote a row whose
cause opens with `PRODUCT:` — a documented scope decision survives a clean witness. ADM-004o's cause column reads
`unknown (fixed)`, so the hold does not apply and a dry re-score over run 51713107562 still prints
`line=141 status=VERIFIED scenarios=6+0-6` and rewrites nothing: `git diff` of the register against the merge's own
index is 0 lines. The control grew with the rule — 12 plants on `124286a6a`, **13** on this tree, and
`CONTROL PASS: all 13 planted falsifications were refused`, `product_scope_hold` among them.

Both caches were re-captured, not merged: `register-run-claims.mjs --fetch` read 127 distinct runs from the Actions
API (main's `51735996078` and this unit's `51713107562` both `completed|success`), and
`repin_evidence_kinds.py` moved the snapshot `rows 139 -> 140`, `kinds.ci 94 -> 95` from that same `--check` output —
neither parent's numbers, this tree's. `--check` answers `register 140 rows, 131 citations, 127 distinct runs,
0 cited runs absent from the map; 14 claims, 0 rows refusing`, and the census reads
`register=140 rows, line-5 verified=30 partial=1 zero-scenario=1` → GREEN with all 7 planted falsifications refused.

**Does this merge owe a third walk?** #2826 makes "no product byte moved" false, and this unit does not pretend
otherwise — 6 server files moved. What the booked walk depends on is narrower, and `prove_merge5.py` prints it path
by path: `apps/web/src`, the harness itself, `apps/web/identity-source.test.mjs`, `src/construction_pm/preview`,
`http/project_lifecycle_routes.py`, `security_privileges.py` and `privilege_gates.py` are all **UNCHANGED** between
`124286a6a` and `3f2b08212`. Main's MCP work is confined to `mcp_*`, `http/mcp_http_routes.py`,
`http/production_composition.py` and `deployment/production_runtime.py` — none of which the served preview composes
for the routes this walk drove — and it is carried by the python legs on this head, whose collection #2834 and
#2826 also grew by 10 test files (2 new).

## Gates re-read on the branch head that lands (`3f2b08212`, main `a377b993a` inside)

Not carried from `124286a6a` — every instrument ran again over the ninth merge, sequentially on a 2-core host that
had a sibling line's legs to share with (`gates_merge7.log`):

    line5-closure-census                      GREEN, register=140 rows, line-5 verified=30 partial=1 zero-scenario=1
    LINE5_CENSUS_CONTROL=1                    CONTROL PASS: all 7 planted falsifications were refused
    build-help-coverage-matrix --check        exit 0 over 974 Help topics
    register-run-claims --check / --control   140 rows, 131 citations, 127 runs, 0 refusing / exit 0
    build-key-matrix --check                  CHECK RESULT GREEN written=0 compared=3 eol_only=1
    row-sync dry over run 51713107562         line=141 status=VERIFIED scenarios=6+0-6, then `git status
                                              --porcelain -- <register>` prints nothing: the committed merge row
                                              is what the tool re-scores
    CB53_SYNC_CONTROL=1                       CONTROL PASS: all 13 planted falsifications were refused
    harness-selectors                         61 tests / 61 pass / 0 fail
    witness-boot                              12 / 12     witness-teardown  14 / 14     identity-source  38 / 38
    tsc --noEmit -p apps/web                  exit 0
    pin_cites / pin_booked_cites (+selftest)  46 code cites ok, 77 booked lines ok, 5+4 and 4+4 plants refused
    pytest over twelve files                  119 passed in 5:02

Twelve files, not ten: #2834's `tests/test_monitor_thresholds_booking.py` and #2826's
`tests/test_mcp_project_context.py` join the set, because they are the booking guards whose tallies (control floor,
register row count) this merge moved. 76 → 89 → 119 is that growth measured, not drift.

## Tracked legs on the landing head

`124286a6a` was the head the legs graded before the eighth merge, and they were all green on it: `Client Typecheck`,
`ConstructionPM Web CI`, `ConstructionPM CI` (run 51743532867, `test (3.11)`, `test (3.12)` and `test (3.13)` each
success), and `Line 5 keyboard matrix reproducibility` — that last one being the leg the misplaced census block
killed on `670c58bfb` (run 51742144152), now passing on the repaired tree. That rollup read 10 checks, 9 completed
SUCCESS, 0 failed. `3f2b08212` is the head the merge is matched to, so its own runs are the gate; the legs that
`124286a6a` bought did not carry over — a push restarts the suite, which is the cost the merge was accepted for.

They came back green on `3f2b08212` (all four workflows dispatched 07:42:51Z):

    Client Typecheck                        51749412939  typecheck (apps/web) 07:44:34Z, (apps/desktop) 07:43:29Z,
                                                         (apps/mobile) 07:43:42Z, (apps/client-sync) 07:43:28Z
    ConstructionPM Web CI                   51749412816  web 07:48:20Z
    ConstructionPM CI                       51749412876  test (3.11) 07:56:24Z, test (3.12) 08:03:21Z,
                                                         test (3.13) 08:05:33Z
    Line 5 keyboard matrix reproducibility  51749412825  repro 07:43:20Z

`gh pr view --json statusCheckRollup` on that head reads 11 checks, 10 COMPLETED SUCCESS, 0 failed, and the eleventh
is the `Vercel – cubi-web-preview` StatusContext external that has never gated a landing on this repository;
`mergeable=MERGEABLE`, `mergeStateStatus=CLEAN`, `headRefOid=3f2b08212bf12730a9fc2e273f47b8d671cec4b5`. The
`repro` leg is the one the misplaced census block killed on `670c58bfb` (run 51742144152), and it passes on this tree.

## Main's tenth move (`6ab00fa31`, CB-68f #2833) — carried by the squash, measured, not merged

After `3f2b08212` was pushed, main took one more commit: `6ab00fa31 CB-68f: three harness faults that left CB-68
unwitnessable (#2833)`. It is not merged into this branch, and that is a measured decision rather than a race:

    merge-base(HEAD, origin/main)                 a377b993a  (the main this branch already carries)
    files main changed since that base            2   apps/web/e2e/global-change-v26.mjs
                                                    apps/web/src/workspace-global-changes.test.ts
    files this branch changed since that base     120
    overlap of the two name lists                 empty
    .py paths in main's delta                     0     (src/ and tests/ are byte-identical)
    scenarios in global-change-v26.mjs            18 before, 18 after — so no census or ledger pin of this unit re-reads
    imports of the new CB-68f test                client.ts (types), workspace-global-changes.ts, global-change-api.ts
                                                  — none of them in this branch's 120 paths
    git merge-tree --write-tree origin/main HEAD  17afb244ec6fc6d8773884a50211f5d93fd2d576, clean exit, 0 conflict markers

Main's delta therefore cannot move anything this unit's gates measure: it adds one test to a module this unit never
edits, in a suite whose run this unit's client half passes beside, and it leaves every Python blob where this head has
them. So the branch keeps the head CI graded, and GitHub's squash writes the combined tree — which is the number above,
and the landing is rejected unless main's tree equals it (`prove_landing.py`, selftested over two planted falsifications
before use). A tenth merge would restart the Python matrix only to re-measure byte-identical blobs, and the union of
these two trees is graded on `main` itself seconds after landing: `ci.yml`, `client-typecheck.yml` and `web.yml` all
trigger on `push: branches: [main]`.

## Confirmation of the merged tree


The booked walk ran on `d192c9710`; nine merges of main later, the branch head that lands is `3f2b08212` (main's tenth
move `6ab00fa31` joins it in the squash, as measured above).
Two confirmation walks were
therefore dispatched against merged heads and are read from their own artifacts: run **51734996438** on
`8d89b2b63` answers `status passed, passed 6 failed 0 of 6, exceptions 0, consoleErrors 0, apiFailures 0,
gitHead 8d89b2b63 == testedCodeSha`, 9 screenshots, `prefWrites 0`, `prefReads 42`, `otherWrites 9`,
`sessionWrites 4` - every figure the booking states, unchanged on the merged tree - and run **51738676493** on the
landing head `798dc517b` answers the same walk again: `passed 6 failed 0 of 6`, `exceptions 0`, `consoleErrors 0`,
`apiFailures 0`, `gitHead 798dc517b == testedCodeSha`, 9 screenshots, `prefWrites 0`, `prefReads 42`, `otherWrites 9`,
`sessionWrites 4`, with the six scenario ids and the six `PASS` marks in the transcript agreeing. The dispatch before
51734996438, run 51734442536, was refused by the workflow's own guard with `HARNESS_NOT_ON_TARGET` because the
`harness` input lacked its `.mjs` suffix; the refusal is carried in the bundle as evidence that the guard binds a
dispatch to the named file rather than to a name that merely contains it.

## Not claimed

Row 113 stays PARTIAL because the platform ships no mail transport, not because a field is missing; Help's
steps 4 and 8 press a Password button that has no job to do here. And whether a personal preference press
should be able to move a shared project presentation at all is left standing as a residual: the
fall-through is real and pre-existing, this unit measured it instead of asserting it away, and changing it
touches the layout contract other lines book against.
