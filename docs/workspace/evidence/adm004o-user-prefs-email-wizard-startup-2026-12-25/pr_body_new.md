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
request log in the artifact.

On the tree: `harness-selectors` 59/59, `witness-teardown` 14/14, `witness-boot` 12/12,
`workspace-preference-live-wiring` 6/6, `workspace-user-preferences` 17/17, `workspace-create-wizard`
13/13, `line5-closure-census` GREEN, `build-help-coverage-matrix --check` clean over 974 topics,
`register-run-claims --check` and `--control` exit 0, `pin_cites` ok over 46 code cites with its selftest
firing, plus `pin_booked_cites` over the booking prose (20 code cites and 2 doc cites span-checked,
0 unresolved). The booking's pytest guards - `test_e2e_harness_register_census`,
`test_help_coverage_matrix_check`, `test_register_evidence_citations`, `test_register_run_claim_gate`,
`test_witness_ci_boot_contract` - are 56 passed.

## Not claimed

Row 113 stays PARTIAL because the platform ships no mail transport, not because a field is missing; Help's
steps 4 and 8 press a Password button that has no job to do here. And whether a personal preference press
should be able to move a shared project presentation at all is left standing as a residual: the
fall-through is real and pre-existing, this unit measured it instead of asserting it away, and changing it
touches the layout contract other lines book against.
