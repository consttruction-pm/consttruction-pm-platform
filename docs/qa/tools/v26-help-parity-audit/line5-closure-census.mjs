// Line-5 closure census: what "the command-bar/toolbar line is closed" is allowed to mean.
//
// Line 5's boundary is the per-window command bar and rail toolbars, the menu bar and its submenus, the icon and
// hot-key/command paths, right-click menus, the clipboard commands and the filter/search/display-setting command
// paths (docs/audit/fix-log-commandbar.md, "Boundary"). Every one of those surfaces is graded in a ledger this
// line does not own - the keyboard matrix, the context-menu matrix, the shortcut/search matrix, the toolbar
// verdicts - and its harnesses are scored in the E2E register. "Closed" therefore cannot be a sentence in a
// journal: it is a claim about four ledgers and one register at a named tree, and this instrument is that claim.
//
// It pins the disposition totals and the exact sets that are allowed to stay open (BLOCKED / DOCUMENTED
// DIVERGENCE / ENTERPRISE_SCOPE / P6_DESKTOP_ONLY / GAP), requires every open row to carry the reason it is open,
// and requires the one register row still without a scenario triple to be the only zero-scenario row left. When
// any of that moves, the census goes red and names the row - a line that quietly reopens is the failure mode this
// file exists for.
//
// What it does NOT do: it never edits a ledger, never re-grades a row and never claims a product behaviour. The
// three ledgers and the toolbar verdicts belong to the audit line; this only reads them.
//
//   node line5-closure-census.mjs          # census the checkout this file lives in
//   LINE5_CENSUS_CONTROL=1 node line5-closure-census.mjs
//       # self-test: eleven planted falsifications (a blanked status, an unknown status, a BLOCKED row that lost
//       # its reason, a MATCH toolbar row with no command, a line-5 register row that lost its CI evidence, a
//       # register row whose scenario triple disagrees with its counters, a visual row that drops a cell, a row that
//       # falls back to a zero-scenario booking, a closed row re-typed to its own old red, a blocked collision
//       # promoted to VERIFIED, and a decision sheet that loses one of the twelve) and requires every one to be refused.
//
// Exit: 0 = census green; 1 = at least one finding; 2 = an input is unusable.

import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const repo = process.env.CUBI_REPO ? path.resolve(process.env.CUBI_REPO) : path.resolve(HERE, "..", "..", "..", "..");
const CONTROL = process.env.LINE5_CENSUS_CONTROL === "1";

const FILES = {
  keyboard: "docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv",
  context: "docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.tsv",
  search: "docs/qa/CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.tsv",
  toolbar: "docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv",
  register: "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv",
  // KB-05: the two halves of the collision adjudication - the hand-authored claims and the table the audit
  // derives from the dumps. The census pins the set they cover, because a collision row that quietly leaves
  // the adjudication leaves the register asking the owner for a decision nobody costed.
  collisionClaims: "docs/qa/tools/v26-help-parity-audit/key-collision-claims.tsv",
  collisionAdjudication: "docs/qa/tools/v26-help-parity-audit/key-collision-adjudication.tsv",
};

// Pinned at the CB-56 tree and re-derived by CB-65b, which found the same numbers. A count is not
// decoration: the ledgers are exhaustive over Help's rows, so a total that moves is a ledger edit, and every one of
// those arrives with a unit that must re-pin this file.
const EXPECT = {
  keyboard: {
    rows: 136,
    // CB-65b re-derived these from a clean regeneration and they did not move. Regenerating had turned
    // ENG-KEY-K037 from BLOCKED into VERIFIED - `3cbc94f79` re-statused it in `ROW_DISPOSITIONS` on merged code
    // and tests without ever rewriting the artefact - and the row is held at BLOCKED instead, because the
    // inventory requires an operational witness and the cited stage41 probe predates PR #2351 by a week.
    // CB-66 is the witness the sentence above waits for: CI run 51322411837 on e6338947e, 8 scenarios / 8 pass /
    // 0 fail, committed under docs/workspace/evidence/edit-replace-v26-ci-51322411837/, re-graded by
    // ci-witness-verdict.mjs. The hold discharges and K037 leaves the blocked set; the recount below is what the
    // tool measures, so this line moves only with a witnessed row.
    // KB-03 moves one row across the line and no other: ENG-KEY-K136 (Help's Online Help, Ctrl+Alt+F1) leaves
    // DOCUMENTED DIVERGENCE because the sentence it carried - "CUBI's Help surface is the product's own
    // documentation page" - describes the menu that 9fd321013 (#2271, ADM-004b) superseded. The shipped shell
    // has the row (apps/web/src/workspace-desktop-shell.ts:2256-2263 with accessKey "o" at :1239 and
    // shortcut.online-help at :2643), the chord table pins it (workspace-desktop-shell.test.ts:1959-1969), and
    // the re-staged stage44 probe on gitHead 45d2c2b05 measured the press opening the Oracle topic page for the
    // active window beside the /documentation/ tab that Ctrl+F1 had just opened. The blocked set does not move:
    // K130 stays BLOCKED, and KB-03 re-earned its text rather than its verdict - the row is blocked on the
    // absent spelling surface, which a fresh dump cannot supply.
    statuses: { VERIFIED: 91, BLOCKED: 21, "DOCUMENTED DIVERGENCE": 24 },
    blocked: ["ENG-KEY-K005", "ENG-KEY-K009", "ENG-KEY-K014", "ENG-KEY-K023", "ENG-KEY-K026", "ENG-KEY-K033",
      "ENG-KEY-K034", "ENG-KEY-K038", "ENG-KEY-K039", "ENG-KEY-K040", "ENG-KEY-K047", "ENG-KEY-K049",
      "ENG-KEY-K050", "ENG-KEY-K052", "ENG-KEY-K058", "ENG-KEY-K086", "ENG-KEY-K104", "ENG-KEY-K105",
      "ENG-KEY-K110", "ENG-KEY-K119", "ENG-KEY-K130"],
    // KB-04 re-stages the cascade family onto stage47 (gitHead 19dfd040b, bundle 6,721,684 bytes) and the tally
    // moves in both directions. Six rows leave BLOCKED or DOCUMENTED DIVERGENCE for the commits that shipped their
    // surfaces - K011/K012 (4223ae865, #2398), K092 (fd5588c5f, #2601), K094 (36cb5372b, #2301), K106 (03d2ccd31,
    // #2279), K107 (304449405, #2277) - K026 newly enters it on the stage47 flyout read (L is NESTED_LETTER_UNBOUND
    // against inventory row 42 still Missing), and the twelve that enter as BLOCKED_LETTER_COLLISION (K009, K034,
    // K038, K039, K040, K047, K049, K050, K052, K058, K086, K110) published VERIFIED until KB-04 found that
    // helpMatch() rule 3 compared a row's command to itself whenever the row carried no command. Each of those
    // twelve names, in its own cell, the letter that really answers and where the documented command lives;
    // re-lettering them toward Help is KB-05, so they stay open here rather than keeping a verdict the row's own
    // measurement contradicts.
    // KB-05 does not resolve them either: it adjudicates them, which means re-deriving each cell from stage47 and
    // writing the owner's decision sheet (key-collision-adjudication.tsv). The set is pinned here because the
    // register is what makes it - a thirteenth collision appears the moment a re-stage binds a letter to a second
    // row, and a fourteenth leaving it without its verdict moving is a register that stopped matching its evidence.
    collisions: ["ENG-KEY-K009", "ENG-KEY-K034", "ENG-KEY-K038", "ENG-KEY-K039", "ENG-KEY-K040", "ENG-KEY-K047",
      "ENG-KEY-K049", "ENG-KEY-K050", "ENG-KEY-K052", "ENG-KEY-K058", "ENG-KEY-K086", "ENG-KEY-K110"],
  },
  context: {
    rows: 193,
    statuses: { VERIFIED: 180, BLOCKED: 9, "DOCUMENTED DIVERGENCE": 4 },
    blocked: ["ENG-CTX-007", "ENG-CTX-037", "ENG-CTX-060", "ENG-CTX-065", "ENG-CTX-185", "ENG-CTX-186",
      "ENG-CTX-187", "ENG-CTX-188", "ENG-CTX-189"],
  },
  search: { rows: 52, statuses: { VERIFIED: 44, "DOCUMENTED DIVERGENCE": 8 } },
  toolbar: {
    rows: 139,
    // CB-69's booking moves one row across the line: `Tools Toolbar > Progress Spotlight` leaves GAP because the
    // surface now exists and its three served scenarios are green in CI (run 51866600734 on 82dd1d3c0). It lands on
    // PARTIAL rather than MATCH because Help's own next step is still unreachable - Ch.6's Update Progress takes
    // "all highlighted activities in the Gantt Chart" (pages.txt:15079-15080) and the band has no channel to the
    // server. The verdict table's reason names that ceiling; the count is the tool's, not a typed wish.
    statuses: { MATCH: 84, PARTIAL: 28, GAP: 15, ENTERPRISE_SCOPE: 6, DOCUMENTED_DIVERGENCE: 5, P6_DESKTOP_ONLY: 1 },
  },
  // The harness rows line 5 made CI-attestable (the six CB-53 conversions, the three CB-52 re-scores, the two
  // CB-55 conversions, the two CB-58 conversions, the WS-009/WS-010 new harnesses, the six ACT-group rows and the
  // two rails harnesses CB-62b moved off their 2026-12-15 local directories, and the CB-66 Replace harness that
  // its own unit had to repair before any artifact could score it)
  // plus the one line-5 product row that is PARTIAL by design rather than by a red witness.
  register: {
    verified: {
      "toolbars-v26": "15", "gantt-fit-v26": "10", "gantt-scroll-sync-v26": "12", "gantt-options-v26": "18",
      "activity-baseline-v26": "11", "activity-details-v26": "18",
      "wbs-cut-copy-paste-v26": "8", "wbs-hierarchy-v26": "7", "wbs-status-milestones-v26": "9",
      // CB-62a took toolbar-rails-v26 to 29 observations (Reset All leaving a hidden custom toolbar alone), CB-61
      // added six more (the icon rename, the group and style choices, Reset taking all three back, and the three
      // View > Lock All Toolbars rows), and CB-62b adds three first-run rows (the thirteen toolbars Ch.2 displays
      // paint, the five it hides do not, Customize shows them back, and Reset All returns them to absent).
      // CB-64 adds the eight View > Toolbars rows (the flyout, its ticks, the hide, the reload, the restore,
      // View > Toolbars > Customize, View > Reset All Toolbars and the command-strip boundary), and CB-63 adds the
      // two per-icon rows - one icon styled across a reload, and the icon menu's Reset taking name, style and group
      // back. CB-62c adds three more, all of them about the first-run icon set that now comes out of Help's own
      // "Displays by default?" column rather than a typed list: every painted toolbar's checklist agrees with the
      // derived set, the checklist reveals a Help-hidden icon and Reset Toolbar returns it to Help's No, and an icon
      // Help hides per button returns through its toolbar's Add or Remove checklist. Re-scored from artifact
      // 51523460080 on 6b7371918 (#2801's squash, the main tip at 06:02:15Z) by scenario-register-row-sync, which is
      // also what re-pins this number: 46 observations on 714a139ea became 48 when the CB-63 scenarios joined the
      // suite (the two earlier CB-63 witness attempts, 51266875169 and 51272163320, scored nothing here because each
      // died at 32 of 33) and 51 on the landed CB-62c head - the three ids above are read out of that artifact.
      "toolbar-rails-v26": "51", "context-menus-v26": "95",
      // CB-62b had to change these two rails harnesses to show their toolbar before acting on it (a family that
      // Help hides by default is absent on first run), which made their 2026-12-15 local evidence directories
      // describe code that no longer exists. The CB-62c witness batch that re-scored toolbar-rails-v26 certified
      // them too (dictionary-codes-v26 still rests on run 51187371611, admin-currencies-rail-v26 moved to run
      // 51523467795 on 6b7371918), so they sit on the CI-judged path with the register's own counts as pins: a
      // re-run that loses a scenario is this file going red, not a directory nobody can re-open.
      "dictionary-codes-v26": "11", "admin-currencies-rail-v26": "6",
      // CB-58: the two rows the owner transferred from line 3 were the last line-5 rows still cited from a local
      // log — tabs from a 2026-12-02 "4/5 needs-review" re-run and multi-select from an isolated --reset log.
      // Both now publish on the CI-judged path, so their pins move from "VERIFIED somehow" to "VERIFIED at this
      // scenario count from a downloaded artifact"; a re-run that changes a count makes this file red.
      "workspace-window-tabs-v26": "12", "activity-multi-select-v26": "9",
      // WS-009: a new harness rather than a re-score, and the first line-5 row whose evidence is a locale witness.
      // Pinned at the scenario count the artifact recorded, so a re-run that loses a scenario is this file going red.
      "command-surface-locale-v26": "12",
      // WS-010: the six-skin served contrast walk, which had never left line 3's local scan. Nine dispatches,
      // six product repairs, and the pin is the scenario count the green artifact recorded on d3a43dfdf.
      "workspace-theme-contrast-v26": "12",
      // ACT-group: five rows that sat at "VERIFIED" on a 2026-12-02/03 hand re-run (or, for schedule-check, on a
      // 2026-12-15 local browser evidence dir) while their harnesses declared far more scenarios than the row
      // recorded, plus edit-find, which had no row at all. Each pin is the scenario count that row's own CI
      // artifact stamped on 8673de2ee, so a re-run that loses a scenario is this file going red.
      // ACT-004 moved one of those pins UP, and it moved because the row gained a leg rather than because the
      // register was re-typed: `activity-wbs-band-v26` now reads each band's own painted background and ink, and
      // CI artifact 51316398717 on 7714d3150 stamped 7 scenarios / 7 pass / 0 fail. Same rule as every pin here -
      // it is the count a downloaded artifact recorded, so a re-run that drops leg 07 goes red on this line.
      "activity-columns-v26": "11", "activity-filters-v26": "14", "activity-wbs-band-v26": "7",
      "activity-table-font-v26": "5", "edit-find-v26": "9", "schedule-check-v26": "6",
      // CB-59 (re-attestation): the twelve rows above were scored from CI artifacts whose head was no longer an
      // ancestor of main, so each certificate named a commit the trunk cannot check out. All twelve were re-witnessed
      // serially on a main-reachable head and re-scored from the downloaded artifacts; the two pins here are the rows
      // that had no place in the sync's HARNESS list before this unit and so could not be re-scored at all.
      // `ws011-tab-groups-v26` is the harness the acceptance matrix cites for WS-011 - it had no register row until
      // this unit created an empty one and let the artifact fill it.
      "launcher-reference-project": "10", "ws011-tab-groups-v26": "15",
      // CB-66 (ENG-KEY-K037): a new harness row, not a re-score. CB-65b left the name in the unregistered pin
      // because its newest artifact was a RED witness, and four more dispatches died before one lived. This pin is
      // the scenario count that green artifact stamped: run 51322411837 on e6338947e, 8 pass / 0 fail, 0
      // apiFailures, committed under docs/workspace/evidence/edit-replace-v26-ci-51322411837/. The row was written
      // by scenario-register-row-sync.mjs --apply from that downloaded artifact, so a re-run that loses a scenario
      // turns this file red instead of leaving a claim nobody can re-open.
      "edit-replace-v26": "8",
      // CB-67b (page-setup parity): the row this pin now holds was the harness HS-006 refused to score from an
      // older green run, because its newest witness was red on two heads. CB-67 proved the red honest and CB-67b
      // made the sheet count, the band's edge, the token identity and the locale conditions the leg produces
      // (contract `cubi-page-setup-v26.v5`). This pin is the scenario count that green CI artifact stamped: run
      // 51573673805 on a3b25caa0, 19 pass / 0 fail, 0 exceptions / consoleErrors / apiFailures, 13 printed PDFs,
      // committed under docs/workspace/evidence/page-setup-v26-ci-51573673805/, and the row written from it by
      // scenario-register-row-sync.mjs --apply - so a witness that loses a leg turns this file red.
      "page-setup-v26": "19",
      // CB-66c (Help's pair row, "Combine text fields" at pages.txt:23952-23957 = printed p.20 of Ch.11,
      // "Then: Activity ID = Activity ID & Location"): this row is a re-score, not a new booking - global-change-v26 was already VERIFIED at 14 scenarios from run 50341009743,
      // which HS-002 had harvested from a retained artifact rather than from a dispatch. The harness gained the
      // pair-row leg (scenario 15: two operands paint, both are stored, and leaving the operator drops them), so
      // the pin moved with it. This is the scenario count that green CI artifact stamped: run 51695123792 on
      // 014971a8a - which is an ancestor of main - 15 pass / 0 fail, 0 exceptions / consoleErrors / apiFailures,
      // 17 screenshots under docs/workspace/evidence/global-change-v26-ci-51695123792/, and the row written from
      // it by scenario-register-row-sync.mjs --apply. Same rule as every pin here: a re-run that loses a leg
      // turns this file red instead of leaving an unguarded claim.
      // CB-68f moves this pin, and it moves because the harness gained three witnessed legs rather than because the
      // register was re-typed: CB-68's row selection (scenario 16), the ASCII report save (17) and the Cancel Changes
      // drop (18) could not be read off a served window until three harness faults were fixed - a string compared to
      // a number, a native save picker in the realm that pressed Save, and a report toolbar painted below the dialog's
      // own `max-height: 80vh` clip. This is the count the green artifact stamped: run 51748090285 on 6ab00fa31 -
      // main's tip at dispatch, the squash commit of #2833 - 18 pass / 0 fail, 0 exceptions / consoleErrors / apiFailures,
      // 20 screenshots, the three export documents and the saved ASCII report under docs/workspace/evidence/global-change-v26-ci-51748090285/,
      // and the row written from that downloaded file by scenario-register-row-sync.mjs --apply (13 falsifications controlled).
      "global-change-v26": "18",
      // HS-023 (row 99): this row sat at "VERIFIED" with a "0+0-0" triple since 2026-12-02 - a hand-carried note
      // from a localewave4 re-run taken at head c6a2098 with 222 files dirty in that worktree, so nothing on trunk
      // could re-open what it attested while the harness declared ten scenarios and sat in the boot contract. It is
      // now scored from the artifact this unit dispatched: run 51720339914 on 424adfa55 (main's own tip, harness
      // blob e748583c0 unchanged since), 10 pass / 0 fail, 0 exceptions / consoleErrors / apiFailures, 11
      // screenshots, written back by scenario-register-row-sync.mjs --apply. The pin is that count, so a re-run
      // that loses the Customize Tabs leg or the per-window visibility leg goes red here rather than quietly
      // re-earning a zero-scenario booking.
      "activity-details-behavior-v26": "10",
      // ADM-004o books its own row the same way: the harness is new, so the ledger line arrived empty under
      // the WS-009/WS-010 rule and scenario-register-row-sync.mjs --apply wrote it from the downloaded artifact.
      // This is the scenario count that green CI artifact stamped - run 51713107562 on d192c9710, 6 pass / 0 fail,
      // 0 exceptions / consoleErrors / apiFailures, prefWrites 0, gitHead == testedCodeSha - and the walk got
      // there on a third dispatch: 51697010928 reddened on an invented payload count, 51710082632 on a window
      // tab the walk had never opened. A re-run that loses a leg turns this file red instead of leaving the
      // ledger's VERIFIED unguarded.
      "adm004o-user-prefs-email-wizard-startup-v26": "6",
      // ADM-004p books its own row the same way. Six legs, and each of them owes a served fact rather than a
      // DOM guess: the first-run rail and its Customize, a planted PROJECT-scope row behind the empty state,
      // one POST whose answer names the catalogue sentinel at revision 0, the same row from the tenant's other
      // project with zero writes sent there, the five absent controls counted against a planted set, and the
      // viewer's 403 rendered in the window's own words. A re-run that loses a leg turns this file red instead
      // of leaving the ledger's VERIFIED unguarded.
      // ADM-004q re-walked this same harness rather than writing a second one, and the CI artifact it booked (run
      // 52276185402 on 17a20f064, D-742) stamped nine scenarios - 9 pass / 0 fail, editCensus 4 over 07:1, 08:2,
      // 09:1, 3 code writes, 8 session writes, 0 from the tenant's other project - so the pin moves with the
      // booking. It names this run and neither of the two before it, because getting out from under the numbers
      // main took rewrote comment lines inside paths this harness boots: the D-740 -> D-741 renumber voided run
      // 52230245371 on 8a541ad60 and the D-741 -> D-742 one voided run 52250994738 on 8ff510ead, so a pin left on
      // either would guard a tree the branch no longer has, and prove_walked_surface_q.py in
      // docs/workspace/evidence/adm004q-code-edit-and-colour-2026-12-28 is the instrument that says so. The three
      // legs the walk added are the ones this unit ships: 07 paints a colour on a stored value through one
      // accepted PUT and reads it back from the answer, the reload, the wire and the tenant's other project; 08
      // renames the row for 200 and takes the 409 that refuses a moving identity; 09 refuses twice before the
      // wire with 0 PUTs sent and then takes the served 403. The six legs above stay inside the nine - 01-06 keep
      // their names and their assertions - so a re-run that loses any of the nine turns this file red instead of
      // leaving the ledger's VERIFIED unguarded.
      "adm004p-global-activity-codes-v26": "9",
      // HS-024 (row 100): the register's last row that carried no scenario triple at all. `workspace-visual-acceptance-v26`
      // sat VERIFIED on `isolated-log` with a "single-scenario spec" note while its walk iterated three viewports
      // times the en/fa pair; the artifact could not have said otherwise because a failing cell unwound the whole
      // loop. With each cell recorded and sealed as a scenario, the walk's first CI witness (run 51740478370 on
      // 9bcb54858) stamped six, and the re-certification on the merged head (run 51756826471 on 32474582f) is the
      // booking the row carries. This pin is that count: a walk that loses a viewport, or never renders the fa
      // half, goes red here instead of re-earning a booking nothing can re-open. `zeroScenario` is empty for the
      // first time, so no row can be booked from prose again without the census naming it.
      "workspace-visual-acceptance-v26": "6",
      // HS-027 (row 101b): seventeen rows whose `scenarios` cell contradicted their own `passed`/`failed`
      // counters - in every case a phantom leg, the tally's failed digit beside a `failed` column of 0 - all seventeen carried on 2026-12-02/03
      // `spec re-run (isolated runtime)` transcripts whose notes state their worktree held 147 to 381 files dirty.
      // WB-04's batch input let this unit re-dispatch all seventeen as one CI witness and re-book every row from
      // the downloaded artifacts. Run 51858102549 on 152042083ac dispatched all seventeen and returned sixteen
      // artifacts, fourteen of them clean; run 51862043303 produced the seventeenth because the first run cancelled
      // `activity-wbs-collapse-v26` before its harness step ran; run 51866060963 re-witnessed those fourteen clean
      // legs on the same bytes and lost two of them - `layout-selector-v26` at 13/1, and `progress-history-v26`
      // aborted with three of its eight scenarios recorded - and run 51867366648 then brought both back green.
      // A batch has one conclusion for seventeen legs, so no amount of re-dispatching makes the first batch
      // "green"; the twelve rows that stay on it disclose it under HS-016 instead. The pins below are tallies
      // rather than run ids, which is what makes them survive all four dispatches: a leg that gains or loses a
      // scenario goes red here whatever run it cites.
      // These are the seventeen green tallies - HS-027 (row 101c) moved `exchange-v26` and `administration-v26`
      // up from `partial`, where they had been booked off the same red batch. Their causes were stale equalities
      // over sets the product owns, so each assertion is now the relation the scenario guards (the served
      // catalogue against the painted select, the walked tabs in ADMIN_TAB_KEYS order, the rendered matrix against
      // the list permission_matrix() builds) with the measured cardinality kept as a floor, and HS-028 re-measures
      // the three product sets from the tree the test runs on: the day a dataset, a tab or a grant ships, this
      // file goes red naming the number. The two tallies below are what run 51929741402 on 4cc492af4 stamped -
      // exchange 8 pass / 0 fail, administration 9 pass / 0 fail, both written by scenario-register-row-sync.mjs
      // --apply, whose replay on the closed rows prints "no byte change".
      // A re-run that loses a scenario, or a row someone types again, goes red here - and this file's own
      // `test_e2e_harness_register_census.py` now refuses a triple that is not its row's arithmetic, register-wide.
      "activities-v26-scenarios": "18",
      "activity-export-assign-v26": "4",
      "activity-group-sort-v26": "15",
      "activity-scope-v26": "15",
      "activity-trace-logic-v26": "9",
      "activity-wbs-collapse-v26": "10",
      "administration-v26": "9",
      "calendars-v26": "10",
      "documents-binary-v26": "8",
      "exchange-v26": "8",
      "gantt-calendar-nonworking-toggle-v26": "14",
      "layout-selector-v26": "15",
      "layout-undo-redo-v26": "9",
      "progress-history-v26": "8",
      "project-register-v26": "9",
      "projects-v26": "6",
      "workspace-shell-v26": "7",
      // HS-027 (row 36): the walk's eighth window is bound only by the Dictionaries rail, which the shipped
      // default hides - pages.txt:4300 prints "By default, this toolbar is not displayed" and CB-62b shipped
      // `defaultVisible: false` at registry:68 - so on a first-run workspace nothing answered the click until
      // the harness took Help's own View > Toolbars step. The row now books `10+0-10` from CI run 51866903388
      // on `42d4fa062`. This pin is that count: a walk that skips the show step, or loses one of the eight
      // windows, turns the census red instead of quietly re-earning a booking from a smaller witness.
      "dialog-open-state-v26": "10",
      // CB-69 (Progress Spotlight): the harness gained three witnessed legs - the band Help measures from the data
      // date one timescale increment, the drag that widens it by whole increments, and the same edge as a keyboard
      // slider - so the row moved 8 -> 11 because the suite grew rather than because the ledger was re-typed. This
      // is the scenario count that green CI artifact stamped: run 51866600734 on 82dd1d3c0 (the squash of #2843,
      // main's tip at dispatch), 11 pass / 0 fail, 0 exceptions / consoleErrors / apiFailures, gitHead ==
      // testedCodeSha, 10 screenshots under docs/workspace/evidence/activity-gantt-overlays-v26-ci-51866600734/,
      // and the row written from that downloaded artifact by scenario-register-row-sync.mjs --apply with the 14
      // falsification controls refusing first. The row had no pin before this unit, so a re-run that lost a
      // spotlight leg used to re-earn the VERIFIED unguarded; now it turns this file red.
      "activity-gantt-overlays-v26": "11",
    },
// HS-024: the row's PARTIAL is a decision, so its status stays PARTIAL, but its citation now follows the
// sync's own booking - run 51735996078 on 287c8796e (a main ancestor), 15 pass / 0 fail, written back by
// scenario-register-row-sync.mjs --apply, and the row's note carries the scope hold. Same rule as every
// pin here: a re-run that loses a leg turns this file red instead of leaving an unguarded claim.
    // HS-027 (row 101c): this bucket is back to the one row whose PARTIAL is a scope decision. The two witness
    // rows that sat here - `exchange-v26`, pinned at six datasets against a registry declaring sixteen, and
    // `administration-v26`, pinned at four tabs against the window's nineteen - left it when their stale
    // equalities were replaced by derived relations plus a measured floor, and their cause cells now carry that
    // closed reading. What did NOT close is the parity question: Help v26 names none of the four counts - the
    // dataset list, the importability flag, the tab cardinality (`dataset` and `importable` appear 0 times in
    // docs/reference/help/engineering-v26/pages.txt, and the Admin Preferences dialog is cited only by tab name
    // at :2202, :6839, :8967, :9907) - so the matrix gap row 101b reported stays open, and the paint latency
    // these legs measured is booked on row 101d. See D-729.
    partial: {
      "monitor-thresholds-v26": "github-actions run 51735996078 (line5-browser-witness)",
    },
    // HS-024: empty for the first time. Every witnessed row in the register is now scored from an artifact
    // that states its own scenarios, so a future zero-scenario booking is a finding here rather than an
    // expected shape - the class this file used to excuse has nothing left to excuse.
    zeroScenario: [],
    columns: 11,
  },
};

function readTable(rel) {
  const file = path.join(repo, rel);
  if (!existsSync(file)) {
    console.log("CENSUS ABORT: " + rel + " is not in " + repo);
    process.exit(2);
  }
  const lines = readFileSync(file, "utf8").split(/\r?\n/).filter(Boolean);
  return { header: lines[0].split("\t"), rows: lines.slice(1).map((l) => l.split("\t")), file };
}

function load() {
  const t = {};
  for (const [k, rel] of Object.entries(FILES)) t[k] = readTable(rel);
  return t;
}

const sorted = (a) => [...a].sort().join(",");
const countBy = (rows, idx) => rows.reduce((m, r) => ((m[r[idx]] = (m[r[idx]] ?? 0) + 1), m), {});
// Key order follows the ledger's first appearance, which is not the pinned order; compare by sorted keys so a
// total that did not move never reads as drift.
const stable = (o) => JSON.stringify(Object.fromEntries(Object.entries(o).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))));

function census(t) {
  const out = [];

  // Keyboard matrix: every Help hot key, one row, graded VERIFIED / BLOCKED / DOCUMENTED DIVERGENCE.
  {
    const { header, rows } = t.keyboard;
    const s = header.indexOf("status");
    const div = header.indexOf("divergence");
    const ev = header.indexOf("evidence");
    if (rows.length !== EXPECT.keyboard.rows) out.push("keyboard: " + rows.length + " rows, expected " + EXPECT.keyboard.rows);
    const got = countBy(rows, s);
    if (stable(got) !== stable(EXPECT.keyboard.statuses)) out.push("keyboard: status totals " + JSON.stringify(got));
    const blocked = rows.filter((r) => r[s] === "BLOCKED").map((r) => r[0]);
    if (sorted(blocked) !== sorted(EXPECT.keyboard.blocked)) out.push("keyboard: blocked set drifted: " + blocked.join(","));
    for (const r of rows) {
      if (!["VERIFIED", "BLOCKED", "DOCUMENTED DIVERGENCE"].includes(r[s])) out.push("keyboard " + r[0] + ": status '" + r[s] + "'");
      if ((r[s] === "BLOCKED" || r[s] === "DOCUMENTED DIVERGENCE") && (r[div] ?? "").length < 20) out.push("keyboard " + r[0] + ": open row carries no divergence reason");
      if (r[s] === "VERIFIED" && !(r[ev] ?? "").trim()) out.push("keyboard " + r[0] + ": VERIFIED with no evidence");
    }
    // KB-05: the collision set, the two tables that hold it, and what each adjudicated row is allowed to say.
    {
      const collisions = rows.filter((r) => (r[div] ?? "").includes("BLOCKED_LETTER_COLLISION")).map((r) => r[0]);
      if (sorted(collisions) !== sorted(EXPECT.keyboard.collisions)) {
        out.push("keyboard: collision set drifted: " + (collisions.join(",") || "none")
          + " against the pinned " + EXPECT.keyboard.collisions.join(","));
      }
      const idOf = (t2) => t2.rows.map((r) => "ENG-KEY-" + r[t2.header.indexOf("row_id")]);
      const claims = idOf(t.collisionClaims);
      const adjud = idOf(t.collisionAdjudication);
      if (sorted(claims) !== sorted(collisions)) out.push("keyboard: claims adjudicate " + claims.length + " rows while the register carries " + collisions.length + " collisions");
      if (sorted(adjud) !== sorted(collisions)) out.push("keyboard: the adjudication table covers " + adjud.length + " rows while the register carries " + collisions.length + " collisions");
      for (const rid of collisions) {
        const r = rows.find((x) => x[0] === rid);
        if (r[s] !== "BLOCKED") out.push("keyboard " + rid + ": BLOCKED_LETTER_COLLISION published as " + r[s] + ", so an unresolved collision entered VERIFIED coverage");
      }
      const ah = t.collisionAdjudication.header;
      const cell = (r, c) => (r[ah.indexOf(c)] ?? "").trim();
      for (const ar of t.collisionAdjudication.rows) {
        const blank = ["pressed", "occupant_id", "target_state", "free_letters_count", "personas_agree", "decision", "dump"].filter((c) => !cell(ar, c));
        if (blank.length) out.push("adjudication " + ar[0] + ": states no " + blank.join(", "));
        if (cell(ar, "status") !== "BLOCKED") out.push("adjudication " + ar[0] + ": status " + (cell(ar, "status") || "blank"));
        const free = cell(ar, "free_letters");
        if (String(free.length) !== cell(ar, "free_letters_count")) out.push("adjudication " + ar[0] + ": free_letters_count " + cell(ar, "free_letters_count") + " disagrees with the " + free.length + " letters listed");
        if (free.includes(cell(ar, "pressed"))) out.push("adjudication " + ar[0] + ": offers " + cell(ar, "pressed").toUpperCase() + " as a free letter while that is the blocked one");
        if (!["yes", "n/a"].includes(cell(ar, "personas_agree"))) out.push("adjudication " + ar[0] + ": personas_agree '" + cell(ar, "personas_agree") + "' is not a settled cross-persona read");
        const dump = cell(ar, "dump");
        if (dump && !existsSync(path.join(repo, "docs", "workspace", "evidence", "v26-keyboard-parity-2026-12-01", dump))) out.push("adjudication " + ar[0] + ": cites " + dump + ", which is not in the checkout");
      }
    }
  }

  // Context-menu matrix: Help's right-click surfaces.
  {
    const { header, rows } = t.context;
    const s = header.indexOf("disposition");
    const note = header.indexOf("note");
    if (rows.length !== EXPECT.context.rows) out.push("context: " + rows.length + " rows, expected " + EXPECT.context.rows);
    const got = countBy(rows, s);
    if (stable(got) !== stable(EXPECT.context.statuses)) out.push("context: disposition totals " + JSON.stringify(got));
    const blocked = rows.filter((r) => r[s] === "BLOCKED").map((r) => r[0]);
    if (sorted(blocked) !== sorted(EXPECT.context.blocked)) out.push("context: blocked set drifted: " + blocked.join(","));
    for (const r of rows) {
      if (!["VERIFIED", "BLOCKED", "DOCUMENTED DIVERGENCE"].includes(r[s])) out.push("context " + r[0] + ": disposition '" + r[s] + "'");
      if (r[s] !== "VERIFIED" && (r[note] ?? "").length < 60) out.push("context " + r[0] + ": open row carries no note");
      if (r[s] === "VERIFIED" && !(r[note] ?? "").trim()) out.push("context " + r[0] + ": VERIFIED with no note recording what the click did");
    }
  }

  // Shortcut/search matrix.
  {
    const { header, rows } = t.search;
    const s = header.indexOf("status");
    const basis = header.indexOf("basis");
    const ev = header.indexOf("evidence_file");
    if (rows.length !== EXPECT.search.rows) out.push("search: " + rows.length + " rows, expected " + EXPECT.search.rows);
    const got = countBy(rows, s);
    if (stable(got) !== stable(EXPECT.search.statuses)) out.push("search: status totals " + JSON.stringify(got));
    for (const r of rows) {
      if (!["VERIFIED", "DOCUMENTED DIVERGENCE"].includes(r[s])) out.push("search " + r[0] + ": status '" + r[s] + "'");
      if (!(r[ev] ?? "").trim()) out.push("search " + r[0] + ": no evidence file");
      if (r[s] !== "VERIFIED" && (r[basis] ?? "").length < 40) out.push("search " + r[0] + ": divergence carries no basis");
    }
  }

  // Toolbar verdicts: Help's toolbar leaves against the shipped registry.
  {
    const { header, rows } = t.toolbar;
    const s = header.indexOf("status");
    const cmd = header.indexOf("cubi_command");
    const reason = header.indexOf("reason");
    if (rows.length !== EXPECT.toolbar.rows) out.push("toolbar: " + rows.length + " rows, expected " + EXPECT.toolbar.rows);
    const got = countBy(rows, s);
    if (stable(got) !== stable(EXPECT.toolbar.statuses)) out.push("toolbar: status totals " + JSON.stringify(got));
    for (const r of rows) {
      const label = r[0] + " > " + r[1];
      if (!(EXPECT.toolbar.statuses[r[s]] >= 0)) out.push("toolbar " + label + ": unknown status '" + r[s] + "'");
      if (r[s] === "MATCH" && !(r[cmd] ?? "").trim() && !(r[reason] ?? "").trim()) out.push("toolbar " + label + ": MATCH with neither a cubi_command nor a reason");
      if (r[s] !== "MATCH" && (r[reason] ?? "").length < 20) out.push("toolbar " + label + ": " + r[s] + " without its reason");
    }
  }

  // E2E register: the line's witnessed rows, and the one row still carrying no scenario triple.
  {
    const { rows } = t.register;
    if (rows.some((r) => r.length !== EXPECT.register.columns)) {
      out.push("register: a line does not carry " + EXPECT.register.columns + " columns");
    }
    const byName = new Map(rows.map((r) => [r[0], r]));
    for (const [name, passed] of Object.entries(EXPECT.register.verified)) {
      const r = byName.get(name);
      if (!r) { out.push("register: " + name + " is gone"); continue; }
      if (r[1] !== "VERIFIED") out.push("register " + name + ": status " + r[1] + ", expected VERIFIED");
      if (!/^github-actions run \d+ \(line5-browser-witness\)$/.test(r[5])) out.push("register " + name + ": evidence '" + r[5] + "' is not a CI witness");
      if (Number(r[2]) !== Number(passed) || Number(r[3]) !== 0) out.push("register " + name + ": counters " + r[2] + "/" + r[3] + " disagree with the pinned " + passed + "/0");
      if (r[4] !== passed + "+0-" + passed) out.push("register " + name + ": scenario triple '" + r[4] + "' disagrees with its counters");
    }
    for (const [name, dir] of Object.entries(EXPECT.register.partial)) {
      const r = byName.get(name);
      if (!r) { out.push("register: " + name + " is gone"); continue; }
      if (r[1] !== "PARTIAL") out.push("register " + name + ": status " + r[1] + ", expected PARTIAL");
      if (!r[5].startsWith(dir)) out.push("register " + name + ": evidence '" + r[5] + "' is not " + dir);
      // HS-024: the bucket holds both shapes the register now carries - the legacy prose summary of a
      // hand-carried dir citation, and the booked tally the sync writes from a run citation.
      const prose = /^\d+ scenarios, \d+ pass \/ \d+ fail$/.test(r[4]);
      const tally = /^\d+\+\d+-\d+$/.test(r[4]);
      if (!prose && !tally) out.push("register " + name + ": scenario summary '" + r[4] + "'");
      if (prose && r[4] !== r[2] + " scenarios, " + r[2] + " pass / " + r[3] + " fail") out.push("register " + name + ": summary disagrees with its counters");
      if (tally && r[4] !== r[2] + "+" + r[3] + "-" + (Number(r[2]) + Number(r[3]))) out.push("register " + name + ": summary disagrees with its counters");
    }
    const zero = rows.filter((r) => r[4] === "0+0-0").map((r) => r[0]);
    if (sorted(zero) !== sorted(EXPECT.register.zeroScenario)) out.push("register: zero-scenario rows are " + zero.join(","));
  }
  return out;
}

const tables = load();
if (CONTROL) {
  // Nine falsifications, each aimed at one class of claim above. A census that accepts any of them would print a
  // closure it did not measure.
  const mutants = [
    ["blanked_keyboard_status", (t) => { t.keyboard.rows[0][t.keyboard.header.indexOf("status")] = ""; }],
    ["unknown_toolbar_status", (t) => { t.toolbar.rows[0][t.toolbar.header.indexOf("status")] = "LOOKS_FINE"; }],
    ["blocked_without_reason", (t) => {
      const r = t.keyboard.rows.find((x) => x[t.keyboard.header.indexOf("status")] === "BLOCKED");
      r[t.keyboard.header.indexOf("divergence")] = "";
    }],
    ["match_without_command", (t) => {
      // A MATCH may legitimately answer Help with a shell-local control (Reset All Toolbars) whose reason is the
      // only record of what runs, so the falsification is a MATCH row with neither command nor reason.
      const r = t.toolbar.rows.find((x) => x[t.toolbar.header.indexOf("status")] === "MATCH");
      r[t.toolbar.header.indexOf("cubi_command")] = "";
      r[t.toolbar.header.indexOf("reason")] = "";
    }],
    ["line5_row_lost_its_witness", (t) => {
      const r = t.register.rows.find((x) => x[0] === "toolbar-rails-v26");
      r[5] = "spec re-run (isolated runtime)";
    }],
    ["triple_disagrees_with_counters", (t) => {
      const r = t.register.rows.find((x) => x[0] === "context-menus-v26");
      r[4] = "94+0-94";
    }],
    ["visual_row_loses_a_cell", (t) => {
      // HS-024 (row 100): the shape that made this row uncitable was a walk that published fewer scenarios
      // rather than a failed one, so the pin has to refuse a five-cell booking exactly as loudly as it refuses
      // a zero-cell one - the dropped viewport and the unwound loop are the same finding to a reader.
      const r = t.register.rows.find((x) => x[0] === "workspace-visual-acceptance-v26");
      r[2] = "5";
      r[3] = "0";
      r[4] = "5+0-5";
    }],
    ["row_falls_back_to_a_zero_scenario_booking", (t) => {
      // HS-023 (row 99): the shape this unit retired. `activity-details-behavior-v26` spent three weeks VERIFIED at
      // "0+0-0" on a hand-carried note while its harness declared ten legs, so a re-run that loses its artifact must
      // not be able to slip back into that class quietly - the pinned count and the zero-scenario set both refuse it.
      const r = t.register.rows.find((x) => x[0] === "activity-details-behavior-v26");
      r[2] = "0";
      r[3] = "0";
      r[4] = "0+0-0";
    }],
    ["closed_row_reopens_on_the_old_red", (t) => {
      // HS-028 (row 101c): the booking this unit removed. `exchange-v26` really did sit PARTIAL on run
      // 51858102549 - the batch whose artifact recorded 2 scenarios, 0 pass / 2 fail - so the falsification is that
      // row typed back to its own measured history after its harness was repaired. Two pins refuse it: the status
      // is not the VERIFIED the tally demands, and the counters are not its pinned 8/0. Nothing here keys on the
      // run id, which is deliberate - tallies survive re-dispatch in a way a pinned run number cannot.
      const r = t.register.rows.find((x) => x[0] === "exchange-v26");
      r[1] = "PARTIAL";
      r[2] = "0";
      r[3] = "2";
      r[4] = "0+2-2";
      r[5] = "github-actions run 51858102549 (line5-browser-witness)";
    }],
    ["collision_row_reverified", (t) => {
      // KB-05: the shape the owner refused - a blocked collision promoted to VERIFIED because the letter reads as
      // bound. Both the tally and the collision rule refuse it, so this plant proves the set pin is not decoration.
      const r = t.keyboard.rows.find((x) => (x[t.keyboard.header.indexOf("divergence")] ?? "").includes("BLOCKED_LETTER_COLLISION"));
      r[t.keyboard.header.indexOf("status")] = "VERIFIED";
    }],
    ["adjudication_loses_a_collision", (t) => {
      // And its mirror: the register keeps twelve collisions, the decision sheet silently drops one, so the owner
      // is handed a table that reads complete.
      const at = t.collisionAdjudication.rows.findIndex((x) => x[0] === "K040");
      if (at < 0) throw new Error("CENSUS_CONTROL_SETUP the adjudication table has no K040 to drop");
      t.collisionAdjudication.rows.splice(at, 1);
    }],
  ];
  let caught = 0;
  for (const [tag, mutate] of mutants) {
    const clone = structuredClone(tables);
    mutate(clone);
    const found = census(clone);
    if (found.length) caught++;
    console.log("CONTROL " + tag + " caught=" + Boolean(found.length) + " findings=" + found.length + " first=" + (found[0] || "none").slice(0, 100));
  }
  console.log(caught === mutants.length
    ? "CONTROL PASS: all " + mutants.length + " planted falsifications were refused"
    : "CONTROL FAIL escaped=" + (mutants.length - caught));
  process.exit(caught === mutants.length ? 0 : 1);
}

const findings = census(tables);
console.log(
  "census keyboard=" + tables.keyboard.rows.length + " (" + JSON.stringify(countBy(tables.keyboard.rows, tables.keyboard.header.indexOf("status"))) + ")" +
  " context=" + tables.context.rows.length + " (" + JSON.stringify(countBy(tables.context.rows, tables.context.header.indexOf("disposition"))) + ")" +
  " search=" + tables.search.rows.length + " (" + JSON.stringify(countBy(tables.search.rows, tables.search.header.indexOf("status"))) + ")",
);
console.log(
  "census toolbar=" + tables.toolbar.rows.length + " (" + JSON.stringify(countBy(tables.toolbar.rows, tables.toolbar.header.indexOf("status"))) + ")" +
  " register=" + tables.register.rows.length + " rows, line-5 verified=" + Object.keys(EXPECT.register.verified).length +
  " partial=" + Object.keys(EXPECT.register.partial).length + " zero-scenario=" + EXPECT.register.zeroScenario.length,
);
for (const f of findings) console.log("RED " + f);
console.log(findings.length ? "LINE5 CLOSURE FAIL red=" + findings.length : "GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins");
process.exit(findings.length ? 1 : 0);
