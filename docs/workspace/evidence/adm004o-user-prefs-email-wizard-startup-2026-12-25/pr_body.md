## What this lands

Parity ledger rows 113 (E-mail), 114 (Assistance) and 116 (Application Startup) of Edit > User
Preferences. Each had client code and unit tests on this tree and no served-browser witness, and no
proof that a mail credential could not ride the OK press into a stored preference or onto the wire.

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

## Registration

The harness is named in `scenario-register-row-sync.mjs` and given its register row in this PR,
created empty under the WS-009/WS-010 rule, and pinned in `tests/test_witness_ci_boot_contract.py`.
VERIFIED will be booked from the downloaded `line5-browser-witness` artifact, not typed here.

## Verification so far

- `npx tsc -p tsconfig.test.json --noEmit` exit 0 on the merged tree (rebased on main).
- `node --test e2e/harness-selectors.test.mjs` 56 pass / 0 fail.
- `node --test e2e/witness-boot.test.mjs` 12 pass / 0 fail.
- `pytest tests/test_witness_ci_boot_contract.py tests/test_e2e_harness_register_census.py` 39 passed.
- Browser walk: booked from CI (run id lands in the register row and here once downloaded).
