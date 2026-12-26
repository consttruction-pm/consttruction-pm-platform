# HS-027 — row 36's dialog walk takes the operator step Help documents

Unit branch `line3/hs027-dialog-open-state-rail`, built on main `152042083` (HS-026/#2840) and merged to
`42d4fa062` after `ffc64cf26` (#2841) landed. The unit repairs a witness premise, not a product surface:
register row 36 (`dialog-open-state-v26`) sat at `PARTIAL 0+1-1` on an assertion that no first-run
workspace could ever satisfy.

## What the row actually said, and what the tree says

The row booked `PARTIAL 0+1-1` on

    1: ASSERTION_FAILED: dialog.resource-codes: no element bound to the command

with `status "harness-error"`, and HS-025's acceptance recorded it as "the binding's removal is a
workspace-shell finding to explain". Measured against the sources on this branch, nothing was removed:

- The walk clicks eight ids (`WINDOWS` in `apps/web/e2e/dialog-open-state-v26.mjs`). **Seven** of them are
  bound by a `command: "…"` row inside `apps/web/src/workspace-desktop-shell.ts`, which the menubar paints
  whether or not a menu is open — counted programmatically, not by eye. `dialog.resource-codes` is the
  eighth, and no row of that kind binds it: the shell knows the id - it stands in the command union at
  `:387` and maps to the `resource-codes` window at `:3660` - but it paints no menubar element carrying the
  `data-desktop-command` the walk clicks, which is the difference the row's assertion was measuring.
- Its only binding is the Dictionaries toolbar's Resource Codes row: `workspace-toolbar-registry.ts:495`
  (`cmd("dict.resource-codes", …, ["dictionaries"], run("dialog.resource-codes"), …)`), and
  `workspace-toolbar-view.ts:88` paints a row's *target* as the button's `data-desktop-command` when the
  row is enabled — which is why the booked artifact names `dict.resource-codes` as the element that answered.
- Help v26 prints of that toolbar: "By default, this toolbar is not displayed."
  (`docs/reference/help/engineering-v26/pages.txt:4300`, the section opening at :4296.) CB-62b shipped
  exactly that as `defaultVisible: false` on the family at `workspace-toolbar-registry.ts:68`.
- So on a first-run workspace there is no element bound to `dialog.resource-codes`: the click had nothing to
  hit. The harness seals on its first refusal, so the register received one scenario out of ten — and the
  row's own summary instrument, `dialog-open-state-v26-evidence-summary.mjs:40`, refuses any artifact whose
  scenario array is not exactly ten, so the row could not be summarised either.

Help also names the step that binds the command — "Right-click anywhere in the toolbar area or choose View,
then point to Toolbars … Select the toolbar you want to show or hide" (`pages.txt:2341-2345`) — and the flyout
that step opens is already witnessed on this register: row 72 `toolbar-rails-v26` holds `VERIFIED 51+0-51`
from run 51523460080.

## The repair (test-side, per register rule 1)

- The `WINDOWS` entry for the family declares what it needs:
  `{ command: "dialog.resource-codes", dialog: "resource-codes", toolbar: "dictionaries" }`.
- New `showToolbar(page, familyId, command)` runs the documented operator step against the served tree —
  View menu, Toolbars submenu, the `view.rail-toolbar-<family>` row — records whether that row was already
  ticked, then reads back the rail for a button bound to the command before `openWindow` is called, and
  refuses if none painted.
- Scenario 1 destructures the declared field, publishes `toolbarsShown` per scenario, and asserts that every
  declared family was actually displayed. The file's header bullet now names Help's step instead of assuming
  the binding.
- Nothing in the product moved: no file under `apps/web/src` or `src/construction_pm` is touched by this unit.

## Witnesses

Both legs ran line 5's `line5-browser-witness.yml` in dispatch-only mode (`harness=dialog-open-state-v26.mjs`,
`sha=<tested head>`; the workflow file is not edited by this line):

- run **51864793049** on `2d3229aab` (the pre-merge unit head): `status=passed`, 10 scenarios, 10 pass / 0
  fail, captured 2026-12-25T23:34:21.443Z; judged locally with
  `ci-witness-verdict.mjs <dir> --expect=2d3229aab…` → `VERDICT ok artifacts=1 red=0`. Its pack is not
  tracked; the booked row cites the merged leg below.
- run **51866903388** on `42d4fa062eed22e00bf83ab054a49ef354fae095` (main merged in): `completed/success`,
  same judgment — `verdict=GREEN status=passed scenarios=10 pass=10 fail=0 gitHead=42d4fa062
  testedCodeSha=42d4fa062 duplicateFrames=0` — and this pack is tracked as
  `docs/workspace/evidence/dialog-open-state-v26-ci-51866903388/` (`dialog-open-state-v26.json` at 18,612
  bytes plus 14 frames).
- The row's own instrument ran against that pack for the first time since the row went red and printed
  `scenarios 10/10, frames 14, writes 6, mutating 5, register-backed 3/4 false/false`; the generated
  `summary.md` sits beside the artifact and states that no number in it was typed by hand.
- Measured premise, straight from the booked artifact — scenario 1's census entry for the family:

      {"dialog":"resource-codes","route":"rail",
       "shown":{"family":"dictionaries","tickedBefore":false,"railButtons":139,"button":"dict.resource-codes"}}

  with `toolbarsShown: ["resource-codes=dictionaries:was-hidden"]`. `tickedBefore: false` is the shipped
  default doing what Help prints; the display step is what made the click answerable.

## The class guard

`apps/web/e2e/harness-selectors.test.mjs` gains a section that reads the walk as source rather than trusting
its green count: every command the walk clicks is either bound by a shipped menu row, or declares the rail
family that binds it — and a declared family must really be hidden by the shipped default, really paint a
row whose action runs that command, and really be displayed by the walk's own code (`view.rail-toolbar-…`
step plus the `showToolbar` call). Non-vacuity is pinned (eight `WINDOWS` entries, at least five menu-bound
ids, at least five hidden families, and exactly one declaration: `dialog.resource-codes=dictionaries`).
Four mutation controls keep the guard from rotting back into the assumption that booked this row red:

1. drop the `toolbar` declaration — the exact shipped shape that failed;
2. declare an always-visible family (`tools`);
3. add a dead-weight show step to a menu-bound command (`dialog.summarize` + `find`);
4. invent a command id no rail row runs (`dialog.resource-codes-absent`).

`node --test apps/web/e2e/harness-selectors.test.mjs` → `pass 63 / fail 0`.

## Booking and gates

- Row 36's cause cell moved from `PRODUCT: …` to `test-side:harness-premise (fixed by HS-027: …)`, keeping the
  CB-37 prose byte-for-byte, before the sync ran: the HS-024 hold is a predicate on `PARTIAL` plus a cause
  opening `PRODUCT:`, so the promotion is decided by the attribution rather than by a clean artifact
  overriding a documented scope statement.
- `scenario-register-row-sync.mjs --artifacts=docs/workspace/evidence/dialog-open-state-v26-ci-51866903388
  --register=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv --head=42d4fa062… --run=51866903388
  --only=dialog-open-state-v26 --apply` → `APPLIED 1 rows`, and the immediate re-run prints
  `(no byte change)`. The row books `VERIFIED 10+0-10`, batch/isolated `10/10`, `first_failure` empty, one
  ` Previously: ` level carrying the superseded red, then `(older notes: the history of this file)`.
  Register diff: exactly one line.
- `line5-closure-census.mjs` gains `"dialog-open-state-v26": "10"` under an HS-027 comment, so a future walk
  that loses the show step or a window reddens the ledger instead of re-earning a smaller booking. Plain run:
  `register=140 rows, line-5 verified=32 partial=1 zero-scenario=0` above `GREEN`;
  `LINE5_CENSUS_CONTROL=1` → `CONTROL PASS: all 8 planted falsifications were refused`.
- `tests/test_activity_dialog_booking.py`: the row-36 legs retarget to the merged green witness, and a new leg
  reads the toolbar step out of the booked artifact (`was-hidden`, `tickedBefore: false`, the target button).
  8 passed on this tree; the 14 planted falsifications of the sync still run through this file's control legs.
- `register-evidence-resolve.mjs --json=… --register=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` →
  `rows 140 kinds {"resolvable":20,"phrase-only":22,"ci":98} relocatable_rows 0 unresolvable 0 ambiguous 0`,
  `0 rows would change citation columns`, `GREEN`; the pin moves only its capture stamp and its `register`
  field, which this unit writes relative (the landed pin carried `D:\\Temp\\line3-hs025-wt\\…`, an absolute
  capture-machine path from an invocation without `--register`).
- `register-run-claims.mjs --fetch` on this tree wrote the map with 51866903388 (`completed/success`,
  `head_sha=42d4fa062eed22e00bf83ab054a49ef354fae095`) and retired 51748344195, which the promoted row cites
  only inside its single ` Previously: ` level. The bare check prints `14 claims, 0 rows refusing` and
  `register 140 rows, 133 citations, 129 distinct runs, 40 rows cite no run, 0 cited runs absent from the map`.
- Gates re-run on the head the branch actually lands, `6192fb1eb`, which already contains `82dd1d3c0`
  (CB-69/#2843): the class guard prints `tests 63 / pass 63 / fail 0`; `line5-closure-census.mjs` prints
  `register=140 rows, line-5 verified=32 partial=1 zero-scenario=0` above `GREEN` and its control leg prints
  `CONTROL PASS: all 8 planted falsifications were refused`;
  `pytest tests/test_register_evidence_citations.py tests/test_activity_dialog_booking.py` → 14 passed. The
  three Python-version legs belong to CI and are reported on the head that merges.
- Why the merged booking needs no carry argument: `git diff --name-only 42d4fa062..HEAD` puts exactly one path
  inside `apps/web/e2e/` (`harness-selectors.test.mjs`, the guard - imported by no leg of the walk) and none
  under `apps/web/src` or `src/construction_pm`, and the modules the certified head serves are
  blob-identical to the landing tree: `dialog-open-state-v26.mjs bf53a020b`, `preview-e2e.mjs b4e17e2ee`,
  `witness-boot.mjs 5de3d3f57`, `workspace-desktop-shell.ts d927a2b28`,
  `workspace-toolbar-registry.ts f29810dab`, `workspace-toolbar-view.ts 9c4c6121d`. So the witness ran on a
  tree that already carries CB-69, and the squash of a branch whose parent is main's tip lands that same tree.
- Line endings: register and decision register stay CRLF with no lone LF added; the harness file is LF as it
  was committed; the class guard and the census are CRLF with 0 lone LF.

## What this does not claim

The unit changes *when* the command is bound, not *what the window answers*: the code-dictionary assertions
this row certifies are the ones CB-37 wrote, and none of them is re-decided here. The witness proves the
rail binds and the window opens on a first-run workspace after the documented display step; it does not say
the toolbar should have been visible by default — Help prints that it should not, and CB-62b shipped that
reading. The other seven ids stay menu-bound, and the guard refuses a show step smuggled onto any of them, so
this repair cannot quietly widen into a walk that passes on states no operator had to reach.
