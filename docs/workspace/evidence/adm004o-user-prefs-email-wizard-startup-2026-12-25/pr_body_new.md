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
`workspace-preference-live-wiring` 6/6, `workspace-user-preferences` 17/17, `workspace-create-wizard`
13/13, `line5-closure-census` GREEN, `build-help-coverage-matrix --check` clean over 974 topics,
`register-run-claims --check` and `--control` exit 0, `pin_cites` ok over 46 code cites with its selftest
firing, plus `pin_booked_cites` over the booking prose (77 lines: 20 code cites and 2 located doc/corpus
cites span-checked, 17 bare spans continuing the nearest preceding file, 0 unresolved; its `--selftest`
fires 4 locator and 4 check falsifications).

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

## The one red tracked leg was this branch's own doing

`Line 5 keyboard matrix reproducibility` failed on this PR's head (run 51732388986) while main's own push of
the same workflow was green. This unit adds 104 lines to `apps/web/src/workspace-desktop-shell.ts` above the
shortcut catalogue, so every generated cite below that point moves by a uniform +34 - `shortcut.new` reads
`:2537` where the committed register still says `:2503`. 19 rows of K115-K136 differ in both
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` and the `.md`, with no line-count or byte-count
change, no verdict moving, and no coverage figure moving.

It was repaired by the instrument's own generate path rather than by editing the register, and the leg's
three steps were then read locally: `build-key-matrix.mjs --check` → `CHECK RESULT GREEN written=0
compared=3`, `line5-closure-census.mjs` → GREEN over the same 140 register rows, and with
`LINE5_CENSUS_CONTROL=1` → `CONTROL PASS: all 6 planted falsifications were refused`. The generator's third
output, `key-audit-v26/search-matrix.tsv`, came back byte-identical and EOL-smudged only, so it was restored
rather than committed.

One consequence belongs to line 5 and is disclosed rather than silently fixed: main reads
`overrides: … premise moved 0`, this head reads `premise moved 3`. `key-matrix-overrides.tsv` pins three
dispositions (K130, K133, K134) by a fingerprint of a span in the same file this unit moved, and
re-capturing authored evidence against a new tree is that line's booking. Those rows are untouched here.


## Not claimed

Row 113 stays PARTIAL because the platform ships no mail transport, not because a field is missing; Help's
steps 4 and 8 press a Password button that has no job to do here. And whether a personal preference press
should be able to move a shared project presentation at all is left standing as a residual: the
fall-through is real and pre-existing, this unit measured it instead of asserting it away, and changing it
touches the layout contract other lines book against.
