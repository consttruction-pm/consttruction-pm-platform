// CB-53 register sync: re-score the witnessed harness rows from their CI witness artifacts, never from memory.
//
// The register (docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv) carries a row per harness with
// passed / failed / scenarios / evidence_source / batch / isolated. For the six CB-53 harnesses the recorded
// numbers were "0+0-0" or "1" - the artifacts the old shape published carried no scenarios, so the numbers
// described an exit code rather than a run the CI verdict gate could read. Once line5-browser-witness has
// witnessed the converted harness on the exact head, the row must be rewritten from THAT artifact, and a
// hand-typed row is exactly how a register drifts away from its evidence.
//
//   node scenario-register-row-sync.mjs --artifacts=<dir> --register=<tsv> --head=<sha> --run=<id> [--apply]
//                                       [--only=<spec,spec>]
//
// --only restricts the run to named specs (CB-52). It exists because each witness run downloads exactly the
// harnesses it walked, while --head and --run are single values: three specs witnessed on three different
// heads are three invocations, and a sync that had no way to say "this directory holds one harness" would
// either refuse every other row it knows about or, worse, write a row from a stale artifact left in the tree.
// Every name in --only must be a harness this sync knows (exit 2 otherwise), and a named harness whose artifact
// is missing still counts as a refusal (exit 1) - filtering never turns "no evidence" into "nothing to say".
//
// Refusals (exit 1, nothing written):
//   * an artifact whose gitHead or testedCodeSha is not the witnessed head - a row must not claim a run it did
//     not make, and the verdict gate's own pin is reproduced here rather than trusted;
//   * a zero scenario count, an unlisted status, or a declared counter that disagrees with the scenario list;
//   * a stamped `failed`/`fail` verdict, or a non-empty `aborts` list beside it — WT-002 moved a run's own death out
//     of `scenarios`, so the leg list alone can no longer tell a finished walk from one that crashed on the way to
//     its teardown, and the row must read the harness's verdict and the abort records rather than the tally;
//   * non-empty exceptions / consoleErrors / apiFailures, which the gate treats as a red;
//   * a register row that does not have the header's column count;
//   * --head/--run values that do not look like a sha / a run id.
// With --allow-red <reason> a failing scenario set may still be written, as PARTIAL with that reason recorded -
// the register's honest-vocabulary options are VERIFIED / PARTIAL / BLOCKED, and a red witness never becomes
// VERIFIED by editing this file.
//
// With --root-cause <cause> the same invocation states the cause it measured for that red leg. It is applied to a
// red witness only: on a clean leg `rootCauseFor`'s "(fixed)" suffix is the derived, truthful word, and a typed
// cause there would be this file deciding a verdict instead of recording a measurement.
//
// HS-027 (row 101b) adds two things this file may write, and both are measurements rather than verdicts: when the
// run a clean row cites concluded `failure` on other legs, the row carries HS-016's disclosure - the run named, the
// retained-artifact harvest stated, and byte-identity claimed against the run's own head, which this tool checks
// with `git diff --quiet` before it will write the sentence, refusing a harness that has moved off that head; and a
// red row books with the cause the scoring unit measured, because carrying a base cell that says `(fixed)` onto a
// witness that reproduced the defect states the opposite of the measurement. Both readings are guarded by planted
// falsifications, and neither is available to a hand edit: writing the sentence or the cause into the TSV instead of
// composing them here is what HS-027's first booking did and what a later re-score would have erased.
//
// HS-020 changes two things about what this file may write, and neither is a verdict:
//   * the set of harnesses it will accept through --only is derived from apps/web/e2e/*-v26.mjs as well as the
//     annotated list below, so a witness that lands on main is bookable the day it lands (56 register rows named an
//     unlisted harness and could not be re-scored at all - see the block above `const HARNESS`);
//   * a re-score that comes out clean closes a stale `root_cause` with the register's own "(fixed)" suffix instead of
//     copying an unfixed defect claim into a VERIFIED row.
//
// Self-test (never let this instrument be always-green):
//   CB53_SYNC_CONTROL=1 node scenario-register-row-sync.mjs --artifacts=<dir> --register=<tsv> --head=<sha> --run=<id>
//     # plants twenty falsifications in a scratch copy of the inputs (foreign gitHead, a hidden failed scenario, a
//     # truncated row, a zero-scenario artifact, runtime noise in a clean-looking report, a note column that would
//     # stack a third "Previously:" level, a re-score that would echo its own sentence over the older claim, a red
//     # scenario whose stack trace would spill its row onto a second physical line, a scenario id shadowed by
//     # the runtime object its body returned - HS-020 - a scenario status shadowed the same way, and a cause column
//     # already closed mid-sentence that a clean re-score would append a second "(fixed)" to - HS-022 - and a report
//     # misfiled in a directory named after a sibling harness, whose correctly-filed twin books its own name - HS-023
//     # - and a clean artifact scored over a row whose cause is a documented product-scope decision, which must
//     # not be promoted to VERIFIED, with the hold named in the note - HS-024
//     # - and a VERIFIED row whose cause opens with `PRODUCT:` and closes with the register's own `(fixed)`
//     # vocabulary, which a clean witness must keep VERIFIED, never downgrade to a held PARTIAL - HS-025, and a
//     # HS-016 disclosure that a re-score pushes out of the row's live claim into its quoted history, a drifted
//     # harness that still claims byte-identity, a drift reading that cannot say no, a red row's `(fixed)` cause the
//     # witness just contradicted, and a clean row's cause typed over its own measurement - HS-027 - and a walk that
//     # died before its teardown, whose legs all pass and whose abort records sit beside the scenario list instead of
//     # inside it: that must refuse, as must the same death recorded as a failed leg and an `aborted` count that lies
//     # about its own list, while a green report with an empty abort list still books - WT-002)
//     # and requires
//     # each to be refused. With --only the control
//     # falsifies a named harness's artifact, so the flag cannot be used to dodge it.
//
// Exit: 0 = rows written (or proposed, without --apply) and consistent; 1 = a refusal; 2 = unusable input.
import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

// WT-003: what makes a record a run's own death is decided by the harness boot, which is where the shape was
// created and where `stampWitnessReport` still writes it. A copy of that rule here would drift from it, and a
// drifted copy is the defect this unit closes: the register counted a death as a leg because the writer and the
// reader of the artifact disagreed about what a scenario is. The import is static because `verdictOf` is called
// from the control suite as well as the walk, and a rule that is missing at booking time must stop the tool
// rather than fall back to a second answer.
const BOOT_PATH = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "..",
  "apps", "web", "e2e", "witness-boot.mjs");
const boot = await import(pathToFileURL(BOOT_PATH).href);
if (typeof boot.splitWitnessAborts !== "function" || typeof boot.isWitnessAbort !== "function") {
  die(2, "SYNC ABORT witness_boot_exports=missing",
    "HINT " + BOOT_PATH + " exports neither splitWitnessAborts nor isWitnessAbort; this sync reads the abort rule there and will not keep its own.");
}
const { splitWitnessAborts, isWitnessAbort } = boot;

const argv = process.argv.slice(2);
const flag = (name) => (argv.find((a) => a.startsWith("--" + name + "=")) || "").slice(name.length + 3);
const ARTIFACTS = flag("artifacts");
const REGISTER = flag("register");
const HEAD = flag("head");
const RUN = flag("run");
const APPLY = argv.includes("--apply");
const ALLOW_RED = (argv.find((a) => a.startsWith("--allow-red=")) || "").slice("--allow-red=".length) || null;
// HS-027 (row 101b): the cause measured for a red leg, written through this tool rather than typed into the cell.
// Mutable because the control suite plants it, exactly as `runMapOverride` plants the run map.
let ROOT_CAUSE = (argv.find((a) => a.startsWith("--root-cause=")) || "").slice("--root-cause=".length) || null;
const CONTROL = process.env.CB53_SYNC_CONTROL === "1";

const HARNESS_NAMED = [
  // HS-008: same cause, same fix - run 51046911795 was 6/6 green and still
  // refused as `no_evidence_json` before the directory moved.
  "help-online-preference-v26",
  // HS-008: the harness stamped its report all along; the gate could not see it
  // because the artifact directory was a shorter suite name than the file stem.
  "admin-time-abbreviations-v26",
  // HS-007: the walk became a witness when the harness took `ensurePreview` +
  // `stampWitnessReport`; CI run identity, not a local walk, scores the row.
  "auto-reorg-v26",
  // HS-007: same conversion, same reason - `status_absent` was the refusal.
  "tools005b-baseline-source-v26",
  // PRO-003c: the Cost window's earned-value measurement is witnessed here, so its scenario
  // count is scored from the artifact rather than by hand.
  "cost-capture-v26",
  "toolbars-v26",
  "gantt-fit-v26",
  "gantt-scroll-sync-v26",
  "gantt-options-v26",
  "activity-baseline-v26",
  "activity-details-v26",
  // CB-52: witnessed by line5-browser-witness after the noise-attribution change landed. Each of these three
  // carries its own artifact, from its own head, so --only is how their rows are re-scored.
  "wbs-cut-copy-paste-v26",
  "wbs-hierarchy-v26",
  "wbs-status-milestones-v26",
  // CB-55: the last two line-5 rows scored from hand-written logs. They were converted to the shared boot and
  // the witness stamp in the same unit, so their rows are re-scored from CI artifacts like every row above.
  "toolbar-rails-v26",
  "context-menus-v26",
  // CB-58: WS-004 and WS-006 leave the hand-written-log vocabulary with this unit. `workspace-window-tabs-v26`
  // is converted to the shared boot and the CI artifact path here; `activity-multi-select-v26` was converted by
  // CB-50 and its row has been cited from an isolated local log ever since, so both are re-scored from artifacts.
  "workspace-window-tabs-v26",
  "activity-multi-select-v26",
  // WS-009: this is a new harness, not a re-score, so it is listed here and given its register row in the same
  // PR. The order matters both ways: a harness missing from this list is a spec the sync cannot judge, and a
  // register row missing for a listed harness is a refusal (line ~208) rather than a silent no-op. The row's
  // VERIFIED status still comes only from the downloaded CI artifact, never from the row being typed up front.
  "command-surface-locale-v26",
  // WS-010: the six-skin served contrast walk, which line 3 had only ever scored from a local scan that the
  // files it walks had since moved past. New row, same rule as WS-009: the row is created empty and this sync
  // writes its status and counters out of the downloaded artifact, so the VERIFIED claim is the artifact's.
  "workspace-theme-contrast-v26",
  // ACT-group: five rows the register had carried since 2026-12-02/03 at "0+1-1" or "1+1-2" on evidence
  // "spec re-run (isolated runtime)" (schedule-check since 2026-12-15 on a local evidence dir), while the
  // harnesses declare 11 / 14 / 6 / 5 / 9 / 6 real `await scenario(...)` bodies - plus edit-find-v26, which had
  // no row at all and arrives as a new harness under the WS-009/WS-010 rule: created empty, scored here, so the
  // VERIFIED claim is still the artifact's. Listing them is what makes a CI artifact able to re-score them:
  // pickReports() matches a JSON to a harness only through this list, so an unlisted spec is skipped quietly,
  // which is the silent-no-op failure mode the plan job was built to refuse. Each is witnessed on a
  // main-reachable head, so the row it writes names a commit that exists on main.
  "activity-columns-v26",
  "activity-filters-v26",
  "activity-wbs-band-v26",
  "activity-table-font-v26",
  "edit-find-v26",
  "schedule-check-v26",
  // CB-59 (the re-attestation pass): two rows the sync could not previously score at all. `launcher-reference-project`
  // carried a CI evidence string but sat outside this list, so a --only run naming it aborted instead of re-scoring it;
  // `ws011-tab-groups-v26` is the WS-011 harness the acceptance matrix cites by blob and run, and it had no register row
  // until this unit created an empty one. Both are scored from a downloaded artifact on the same head as every other
  // row here, so neither claim rests on a hand-typed number.
  "launcher-reference-project",
  "ws011-tab-groups-v26",
  // COST-002c (line 3): `expenses-v26.mjs` had carried its 2026-12-01 local --reset census as a hand-typed row
  // ever since. Units 15b and 16 each added a served scenario, so the count in this file is now the artifact's
  // rather than a number someone remembered.
  "expenses-v26",
  // PUB-001 (line 3, witness governance): `project-website-v26.mjs` has sat on main since line 4's `0b307a370`
  // (PR #2609) with no register row at all, while the acceptance matrix still said the publish flow had "no
  // live-browser witness". Under the WS-009/WS-010 rule the row is created empty and this sync writes its status
  // from the downloaded artifact, so VERIFIED remains the artifact's claim rather than a typed one.
  "project-website-v26",
  // HS-001 (line 3, witness governance): the harness ADM-004d's own file carries, landed by line 4 in
  // `2adf26403` (#2635) and never dispatched through line5-browser-witness, so the register had no row for it
  // while the matrix cited one. Listed here so its row is written from the downloaded artifact, not typed.
  "code-separator-ceilings-v26",
  // HS-001 drift witness (line 3, witness governance): ADM-004l landed this harness on main in `38686dd07` (#2711)
  // with a matrix row and no register row, and the census gate went red the same afternoon - the ratchet catching a
  // real case one day after it was written. Scored here from run 51054979471 so the row is the artifact's, not a
  // transcription of someone else's prose.
  "admin-preferences-three-tabs-v26",
  // SC-41 drift witness (line 3, witness governance): line 4 landed this harness on main in `001d260ac`
  // (#2708) with matrix citations and no register row - the second arrival the census caught the same
  // afternoon. It is witnessed here too (run 51065488462) and its row is scored from that artifact, so the
  // numbers are the report's rather than a transcription; the harness file stays line 4's and is not edited.
  "project-delete-v26",
  // HS-001 drift witness, this time against line 2's own arrival: the census gate went red on #2706's merged
  // tree because `res007-d6-project-link-v26.mjs` landed with a matrix row and no register row. Registered
  // under the WS-009/WS-010 rule rather than pinned: the row was created empty and this sync writes its status
  // and counters from the downloaded artifact (run 51041483649 on `599f931d0`, 7 scenarios, 7 pass / 0 fail),
  // so VERIFIED stays the report's claim. The harness is line 2's and is not edited here.
  "res007-d6-project-link-v26",
  // HS-002 (line 3, witness governance): twenty-three of the forty-three harnesses HS-001 pinned as
  // unregistered already had a green CI witness whose artifact GitHub still retains - only the register row
  // was missing. Each is scored here from its own downloaded artifact on its own tested head, so no number is
  // typed and no dispatch is spent. The harvest table under
  // docs/workspace/evidence/line3-hs002-artifact-harvest-2026-12-22/ names, per harness, the run id, the
  // tested sha, the PR that landed that sha, and whether the harness file on main is still the byte the
  // witness ran. page-setup-v26 was the one harness deliberately absent from this list - its newest retained
  // artifact was a RED witness (a scenario that fails), and harvesting an older green artifact for it would have
  // buried a live failure - until CB-67 proved that red honest, CB-67b repaired the pagination, and #2816 booked
  // its row from CI run 51573673805 on `a3b25caa0`. It needs no entry here because HS-020 derives the allow list
  // from apps/web/e2e/*-v26.mjs as well as from the annotated names below. edit-replace-v26 was absent for the same
  // reason until CB-66: its newest artifact was a RED witness with an uncaught exception, and the unit answered
  // that with a harness repair rather than with an entry here. See the foot of the array.
  "activity-suspend-resume-v26",
  "activity-usage-spreadsheet-top-v26",
  "apply-actuals-v26",
  "assistant-document-audit-v26",
  "chart-box-v26",
  "documents-v26",
  "global-change-v26",
  "issue-navigator-v26",
  "launcher-open-recovery-v26",
  "level-resources-v26",
  "ref001-register-columns-v26",
  "reports-cascade-v26",
  "res006-primary-resource-v26",
  "res007-interval-preference-v26",
  "resource-explorer-v26",
  "schedule-settings-v26",
  "status-updates-v26",
  "summarize-v26",
  "suspend-resume-v26",
  // Line 2 added these two names on 2026-12-22, not to relax anything: both rows already existed at
  // `isolated-log`, which is the shape HS-001 exists to retire. Each harness now has a retained Actions
  // artifact on a main tip (thresholds-v26 run 51105597804, documents-v26 run 51105622852, both on
  // 399839f07), so the rows are re-scored from those reports instead of from a local transcript.
  "thresholds-v26",
  "tools005-summary-periods-v26",
  "top-down-estimation-v26",
  "tracking-layouts-v26",
  "usage-spreadsheet-options-v26",
  "wbs-milestone-row-names-v26",
  // HS-003 (line 3, witness governance): three harnesses HS-002 pinned because no retained artifact existed
  // for them. This unit dispatched them through `line5-browser-witness` on `c2667181f` (runs 51086174054,
  // 51086922477, 51087613295), and each artifact GitHub kept is a green witness on that head - the harness
  // file on main is still the byte the run executed (`git rev-list --count c2667181f..HEAD -- <file>` is 0
  // for all three). Listed here so their rows are written from those artifacts; the numbers are the
  // report's, and the provenance sentence naming run, head and dispatch is appended in step 4.
  "activity-box-template-v26",
  "activity-network-options-v26",
  "activity-network-positions-v26",
  // TRK-002 (line 2): a new harness, so the row was created empty in this same unit and this sync is the
  // only thing that can score it. Listing the name is what lets --only find its artifact; an unlisted spec
  // is skipped quietly, which is the failure mode HS-001 built this list to refuse. VERIFIED therefore stays
  // the downloaded report's claim, never a typed one.
  "trk002-layout-fields-v26",
  // HS-005b (line 3, witness governance): `localization-rtl-v26.mjs` was converted to the shared witness boot
  // in #2726 and its teardown noise was attributed on this branch, so a CI witness of it is now scoreable. This
  // is that run - 51141562646 on 28124aae9, witnessed on the head the conversion landed on - and the row below is written from
  // its artifact rather than typed.
  "localization-rtl-v26",
  // CB-62b (line 5): these two rails harnesses carried 2026-12-15 local evidence directories while CB-62b was
  // changing the code under them - `dictionary-codes-v26.mjs` had to show its family first because Chapter 2 keeps
  // Dictionaries and Publish off a first-run rail, and `admin-currencies-rail-v26.mjs` had to stop waiting on a
  // hard-coded 127.0.0.1:4235 before Actions could run it at all (both of CB-34's earlier CI attempts died at
  // `PREVIEW_DID_NOT_START: fetch failed`). Run 51187371611 on 8f6209617 witnesses all three rails harnesses from
  // one plan, so both rows move onto the CI-judged path with the artifact as their evidence, and their counts stay
  // 11 and 6 because neither unit added or removed a scenario body.
  "dictionary-codes-v26",
  "admin-currencies-rail-v26",
  // HS-009 (line 3, witness governance): ADM-006's own walk. It was green locally and unwitnessable in CI -
  // its report went to `artifactsDir/adm-006-industry-tab`, which the verdict step never reads, and it stamped
  // no verdict at all. The unit moved the directory to the harness's stem, added `ensurePreview` +
  // `stampWitnessReport`, and replaced the leg that reported itself a skip with three legs that measure the
  // stored industry's consumption. Listed here so its register row is written from the downloaded artifact.
  "adm006-industry-tab-v26",
  // HS-011 (line 3, witness governance): the CB-15 pair. Both were in the boot pin and the unregistered pin at the
  // same time - `|| "http://127.0.0.1:4198"` meant a dispatch polled a port nothing had opened, and no stamp meant a
  // green local walk still serialised an artifact the verdict step refused with `[status_absent]`. This unit moved
  // both onto `witness-boot.mjs`, and the first judged runs then read three latent harness defects (a stale
  // disabled-row expectation and four dead `assert` helper calls) that no local run had ever been able to report.
  // Listed so their rows are written from the downloaded artifacts, not typed.
  "report-wizard-v26",
  "report-organizations-v26",
  // HS-012: three harnesses that could not be scored because they could not boot. Listed so their rows come from
  // the downloaded artifacts; print-letters arrives red on a stale S3 assertion and is scored with --allow-red.
  "portfolio-v26",
  "print-letters-v26",
  "publish-layouts-v26",
  // ACT-009 (line 2): this unit's own harness, and the sibling its change invalidated. Both were witnessed on
  // the same head `417464318` - runs 51284752723 (11 legs) and 51284765174 (9 scenarios) - so neither row is
  // typed. The endpoint row is scored from its first CI witness; `gantt-bar-styles-v26` leaves `isolated-log`
  // because this unit moved `apps/web/styles.css`, `apps/web/public/styles.css` and `workspace-view.ts`, all
  // three of which that harness boots and reads, so its 2026-11-12 claim no longer describes this tree.
  "gantt-bar-endpoint-patterns-v26",
  "gantt-bar-styles-v26",
  // ACT-011 (line 2): the Gantt overlay harness whose row this unit re-sources. Its VERIFIED claim rested on a
  // local re-run at a head with 205 files dirty in the worktree, and this unit adds the leg that reads every
  // progress point back out of the drawn path, so the harness bytes change and only a CI artifact can book it.
  "activity-gantt-overlays-v26",
  // HS-013: converted onto the shared boot in the same shape as the trio above, so its row is scored from the
  // downloaded CI artifact rather than typed.
  "remote-exchange-v26",
  "activity-udf-values-v26",
  "external-applications-v26",
  "formula-columns-v26",

  // ADM-004n (line 1): the organization's row of the same dialog. It boots through `witness-boot.mjs`, writes
  // its report to the harness's own stem, and stamps the verdict, so the CI row is scoreable; it is listed
  // here so the register line is written from the downloaded artifact rather than typed from the transcript.
  "adm004n-application-wide-prefs-v26",

  // CB-66 (line 5, ENG-KEY-K037): the Replace witness CB-65b left out of the array above. Five dispatched runs died
  // before one lived - `WAIT_TIMEOUT: first load document` twice, then a row searched for inside a closed Edit
  // popup, then a fixed 900 ms sleep the runner lost - and the served runs behind them found the product defect:
  // the shipped dialog posted the find/replace pair in a sibling key where the engine validates it as `value`
  // (src/construction_pm/global_change_api.py:532-534 into _validate_replacement :352-363), so every Replace
  // preview answered 400. The unit repaired the boot order, the popup, the unpinned locale, the invented needle and
  // the sleep, put the pair on `value` in 4a37680e4 - a branch head no ref carries, which a reader opens only through the booked
  // head e6338947e below, and whose landed form is 155118944 (#2775) - and run 51322411837 on e6338947e came back 8 scenarios / 8
  // pass / 0 fail with 5 frames, 0 apiFailures and 0 unclaimed noise. Listed so this row is written from that
  // downloaded artifact: the local served runs were rehearsals, and a row scored from one would be the typed
  // VERIFIED CB-65b refused to leave in the register.
  "edit-replace-v26",
  // ACT-015 (line 2): `activity-usage-v26` is the row this unit re-sources, and the only one of the two usage
  // rows that was never on the CI path: its VERIFIED rested on `artifact-json` from an isolated --reset run, a
  // directory no reader can re-open or re-judge. Its sibling above, `activity-usage-spreadsheet-top-v26`, was
  // already listed by HS-002's harvest, so the instrument could score it and had simply never been pointed at a
  // witness taken after the boot pin existed. Run 51321917928 on 4501dae61 writes this row from its artifact;
  // the count stays 11 because this unit adds no scenario body, only the CI_CERTIFIABLE listing that holds both
  // harnesses to `ensurePreview`, so a future edit that drops the boot turns the row red instead of stale.
  "activity-usage-v26",

  // ADM-004o (line 1): the same dialog's user tier - the E-mail, Assistance and Application Startup tabs -
  // plus the two create wizards and the Welcome dialog this unit put on them. It boots through
  // `witness-boot.mjs`, writes its report to the harness's own stem, and stamps the verdict, so the row below
  // is scoreable; under the WS-009/WS-010 rule the row was created empty in this same unit, and this sync is
  // the only thing that may write a status into it.
  "adm004o-user-prefs-email-wizard-startup-v26",
  // HS-027 (row 101b): the register's own line 2. `activities-v26-scenarios.mjs` is the one name in
  // `PHANTOM_BASELINE` (`tests/test_e2e_harness_register_census.py:252`, the list under its comment block) whose harness file *does* exist: its
  // file name ends in `-scenarios.mjs`, so neither the witness workflow's discovery glob nor the derived half of
  // this universe (the `*-v26.mjs` scan above) can reach it, and the booked consequence was that the row could
  // only be re-scored "by an explicit `harness=` dispatch". WB-04 is the input that makes such a dispatch cheap
  // enough to actually spend: seventeen harnesses in one batch, this one included - run 51858102549 on
  // `152042083ac`, the head WB-04 landed on, whose retained artifact scores this row. That batch's conclusion is
  // `failure`, because two of its legs are the reds row 101b books PARTIAL, so the row carries the disclosure
  // sentence HS-016 asks for - the run named, the harvest stated, and a byte-identity claim the gate checks
  // against the run's head rather than taking on trust - and it is no longer left on the 2026-12-02
  // isolated-runtime transcript it carried.
  "activities-v26-scenarios",

  // ADM-004p (line 1): the tenant's Global Activity Codes window - the rail command, the scope filter that
  // makes an empty list a claim rather than a silence, the one POST whose body names the tenant, the same row
  // read from the tenant's other project, and the viewer the served gate refuses. New harness under the
  // WS-009/WS-010 rule: its register row was created empty in this unit and only this sync may write a status
  // into it, so VERIFIED is the downloaded artifact's claim. Listing it is also what lets --only find its
  // report - an unlisted spec is the silent no-op HS-001 built this list to refuse.
  "adm004p-global-activity-codes-v26",
  // ENG-KEY-K023b (line 2): the §6 Edit > Dissolve walk. The harness was listed in
  // `tests/test_e2e_harness_register_census.py`'s unregistered pin until the owner approved a dispatch, so
  // run 52977935628 on `0bef0fc1d` is the first artifact this row may rest on. Listed here for the same
  // reason as every name above - the annotation records why the row exists - and scored from that pack by
  // `tests/test_dissolve_register_booking.py`, not typed.
  "dissolve-v26",
];

// HS-020 - the list above is an annotation log, not the universe of harnesses this register can be scored from.
//
// `activity-relationships-v26` arrived as a green CI witness (run 51546048968, 11 scenarios / 11 pass on main
// `58b0d9ce2`) and this sync refused it: `--only names harnesses this sync does not know`. Reading the list against
// the tree, it knew 81 of the 140 harnesses in `apps/web/e2e`, and 56 of the register's 138 rows named a harness
// file that exists and is not listed. The consequence of that gap is the register's own drift: a row whose witness
// moved cannot be re-scored by the instrument that scores rows, so the next honest move is to hand-type the numbers
// - which is precisely the CB-65b shape this tool was written to refuse, and the same shape HS-019 found in the
// keyboard register's carry file. A list maintained by hand is a list that quietly stops matching the tree it is
// supposed to cover; the witness workflow says the same thing about its own matrix (`.github/workflows/line5-browser-witness.yml`)
// and derives it from `git` instead.
//
// So the universe is derived from the tree and the hand list is kept for what only it can carry: why each entry was
// added. A name that is listed but has no harness file (`launcher-reference-project`, whose harness is not a `-v26`
// witness) survives; a harness file that is not listed becomes bookable. Nothing here relaxes a verdict: a row still
// needs a scenario-bearing artifact whose `gitHead` and `testedCodeSha` are the witnessed head, and a spec the
// register does not carry is still refused.
//
// The derived half is deliberately NOT folded into the default batch (`--only` absent), which stays exactly the
// historical list: an unfiltered run over 140 names would print 139 refusals and read as a broken tool. Naming a
// harness with `--only` is an instruction, and an instruction now has to be checked against the tree rather than
// against somebody's memory of it.
const HERE = path.dirname(fileURLToPath(import.meta.url));
const E2E_DIR = path.resolve(HERE, "..", "..", "..", "..", "apps", "web", "e2e");
let treeHarnesses = [];
let treeHarnessError = "";
try {
  treeHarnesses = readdirSync(E2E_DIR).filter((f) => f.endsWith("-v26.mjs")).map((f) => f.slice(0, -".mjs".length)).sort();
} catch (e) {
  // An unreadable harness directory must not quietly degrade the universe back to the hand list: that is the failure
  // this block exists to close, arriving as a silence.
  treeHarnessError = e && e.code ? String(e.code) : String(e);
}
const HARNESS = [...HARNESS_NAMED, ...treeHarnesses.filter((h) => !HARNESS_NAMED.includes(h))];
console.log(`UNIVERSE named=${HARNESS_NAMED.length} tree=${treeHarnesses.length} union=${HARNESS.length} dir=${path.relative(path.resolve(HERE, "..", "..", "..", ".."), E2E_DIR).replace(/\\/g, "/")}${treeHarnessError ? " TREE_UNREADABLE=" + treeHarnessError : ""}`);

const COLUMNS = ["spec", "status", "passed", "failed", "scenarios", "evidence_source", "batch", "isolated", "root_cause", "note", "first_failure"];

// HS-027 (row 101b): the disclosure a VERIFIED row needs when the batch it cites did not conclude green.
//
// A batch carries one conclusion for every leg in it, so seventeen harnesses dispatched together can come back with
// two reds and fifteen greens - and HS-016 lets a green row stand on that run only when its own note names the run,
// states the retained-artifact harvest and claims byte-identity, the third of which
// `register-run-claims.mjs:171-183` re-measures against git. Written by hand into the ledger, that sentence does not
// stay where it was written: `buildRow` composes the note from its own claim and `chainHistory` keeps one level
// beneath it, so a re-score demotes the hand text instead of deleting it. Measured on `152042083ac` with the pre-fix
// sync over the hand booking: the disclosure left the live claim in 12 of 12 rows and survived only inside
// ` Previously: `, the rows' genuinely superseded provenance became the `(older notes: the history of this file)`
// marker in 12 of 12, and the notes fell from 967-1,350 characters to 826-1,145 - 2,181 characters across the
// twelve, 97 to 479 per row. Nothing outside this file noticed: `judgeRow` tests the whole cell, so the collapsed
// ledger and the composed one both answer "14 claims, 0 rows refusing". A row shape that degrades with no check
// watching it is the reason the sentence is composed here, out of readings this tool takes itself.
const ROOT = path.resolve(HERE, "..", "..", "..", "..");
const RUN_CLAIMS = path.join(HERE, "register-run-claims.json");
let runMapCache;
let runMapOverride = null;

/** What the captured map says about a run: was its conclusion success, on which commit, and which dispatch event. */
function citedRun(run) {
  if (runMapOverride) return runMapOverride;
  if (runMapCache === undefined) {
    runMapCache = {};
    if (existsSync(RUN_CLAIMS)) {
      try {
        runMapCache = JSON.parse(readFileSync(RUN_CLAIMS, "utf8").replace(/\r\n/g, "\n")).runs || {};
      } catch (e) {
        // An unreadable map means the disclosure cannot be measured, so no row gets one; `register-run-claims.mjs
        // --fetch` rewrites this file from the API and the gate's own read-back stays the authority.
        console.log("WARN register-run-claims.json is unreadable (" + e.code + "), so no disclosure is composed");
        runMapCache = {};
      }
    }
  }
  const info = runMapCache[run];
  if (!info) return null;
  return { green: info.status === "completed" && info.conclusion === "success", headSha: info.head_sha || "", event: info.event || "" };
}

/* The ledger rows the disclosure's measurements read. The control plants its own ledger here, so a falsification
   tests the reading against a measured input rather than against whatever register the host happens to carry. */
let registerLinesOverride = null;
function registerLines() {
  if (registerLinesOverride) return registerLinesOverride;
  try {
    return readRegister(REGISTER).lines;
  } catch {
    return null;
  }
}

/** Every ledger row citing this run, whatever its status: the register's own citation of the batch. */
function citingRowsOf(run) {
  const lines = registerLines();
  if (!lines) return [];
  const out = [];
  for (const line of lines.slice(1)) {
    const cells = line.split("\t");
    if (cells.length !== COLUMNS.length) continue;
    const found = /^github-actions\s+run\s+(\d{6,})/i.exec(cells[5]);
    if (found && found[1] === run) out.push({ spec: cells[0], status: cells[1].trim() });
  }
  return out;
}

/**
 * The rows this invocation writes that the batch is red on - scoped to this booking, never the whole ledger. Every
 * row this sync writes cites the run it harvested, so the run is the same fact the evidence column publishes; what
 * changes is whose legs may be named. The old reader took every PARTIAL row in the register citing the run and
 * printed them as "the legs this same unit books", which booked unit #4's field-chooser-v26 among unit #5's legs.
 */
function bookingRedLegs(selfStates) {
  const self = selfStates instanceof Map ? selfStates : new Map();
  return [...self.entries()].filter(([, status]) => status === "PARTIAL").map(([name]) => name).sort();
}

/**
 * Who the dispatch can be attributed to, measured rather than typed: the register's prior citation of the run when
 * it holds one outside this booking, else the run's own record (its dispatch head and event). "This unit dispatched
 * run X" was composed prose, and it stated a dispatch this invocation may never have made - unit #5 booking unit
 * #4's batch 52623691329 would have claimed PR #2894's dispatch as its own.
 */
function dispatchAttributionOf(run, selfStates, head) {
  const self = selfStates instanceof Map ? selfStates : new Map();
  const prior = citingRowsOf(run).map((r) => r.spec).filter((s) => !self.has(s)).sort();
  const quoted = (s) => "`" + s + "`";
  if (prior.length) return "run " + run + " was dispatched by the batch that booked " + prior.map(quoted).join(", ");
  const cited = citedRun(run) || {};
  const head9 = String(cited.headSha || head || "").slice(0, 9);
  return "run " + run + " was dispatched at " + head9 + " (event `" + (cited.event || "unrecorded") + "`)";
}

/** The same measurement `register-run-claims.mjs:114-129` calls `harvestState`. */
function harnessAgainstRunHead(name, headSha) {
  const rel = "apps/web/e2e/" + name + ".mjs";
  if (!existsSync(path.join(ROOT, rel))) return "no-file";
  if (!headSha) return "no-head";
  try {
    execFileSync("git", ["-C", ROOT, "cat-file", "-e", headSha + "^{commit}"], { stdio: "ignore" });
  } catch {
    return "no-head";
  }
  try {
    execFileSync("git", ["-C", ROOT, "diff", "--quiet", headSha, "--", rel], { stdio: "ignore" });
    return "same";
  } catch {
    return "changed";
  }
}

/**
 * HS-016's disclosure sentence, or the empty string when the row does not need or cannot support one.
 *
 * `harvest` is the caller's reading of the harness against the run's head: a claim of byte-identity is only ever
 * written when that reading came back `same`, because the alternative is this instrument publishing a trust-me.
 * `selfStates` is what this invocation writes (spec -> VERIFIED|PARTIAL): it scopes the leg list to this booking
 * and it is what `dispatchAttributionOf` excludes when the register's prior citation names the dispatching batch.
 */
function disclosureFor(name, v, head, run, harvest, selfStates) {
  if (!v.clean || harvest !== "same") return "";
  const cited = citedRun(run);
  if (!cited || cited.green) return "";
  const legs = bookingRedLegs(selfStates);
  const where = legs.length
    ? " on the " + legs.length + (legs.length === 1 ? " leg" : " legs") + " this booking writes PARTIAL ("
      + legs.map((s) => "`" + s + "`").join(", ") + ")"
    : "";
  const head9 = ((cited.headSha || head) || "").slice(0, 9);
  return " " + dispatchAttributionOf(run, selfStates, head) + " and this booking harvested the report GitHub"
    + " retains for it; that batch's own conclusion is failure" + where + ", which is a fact about the batch rather"
    + " than about this leg - the harvested report for `" + name + ".mjs` on head " + head9 + " records " + v.pass
    + " pass / " + v.fail + " fail - and `apps/web/e2e/" + name + ".mjs` as this checkout holds it is byte-identical"
    + " to the file that run witnessed, which is what HS-016's gate checks here rather than taking on trust.";
}

// --only is a narrowing, never a relaxation: an unknown name aborts (a typo would silently write nothing and
// still exit 0), and a named harness with no artifact in the directory is counted as a refusal below.
const ONLY = (argv.find((a) => a.startsWith("--only=")) || "").slice("--only=".length).split(",").map((s) => s.trim()).filter(Boolean);
if (ONLY.length) {
  const unknown = ONLY.filter((n) => !HARNESS.includes(n));
  // The message names both halves of the universe it checked, so an unknown name says what was searched rather than
  // dumping 140 words: a harness that exists under apps/web/e2e with any other suffix is exactly the typo to show.
  if (unknown.length) {
    die(2, "--only names harnesses this sync cannot book: " + unknown.join(", ")
      + ` - universe is ${HARNESS_NAMED.length} listed witnesses + ${treeHarnesses.length} files matching apps/web/e2e/*-v26.mjs`
      + (treeHarnessError ? ` (the tree half failed to read: ${treeHarnessError})` : ""));
  }
}
// The default batch stays the historical list; the derived half is reachable through --only, see HS-020 above.
const TARGETS = ONLY.length ? ONLY : HARNESS_NAMED;

// A TSV row is one physical line. A report error is a stack trace, so the cell that quotes it has to be
// flattened before it reaches the register - measured on HS-012, where print-letters-v26's red `first_failure`
// spilled `    at assert (file:///home/runner/...` onto its own line and the census read it as a phantom harness.
function singleLine(value) {
  return String(value).replace(/\s*\r?\n\s*/g, " | ").replace(/\s+/g, " ").trim();
}

function die(code, ...lines) {
  for (const l of lines) console.log(code === 2 ? "ABORT " + l : "REFUSE " + l);
  process.exit(code);
}

function findReports(dir) {
  const out = [];
  if (!existsSync(dir)) return out;
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...findReports(p));
    else if (entry.isFile() && entry.name.endsWith(".json")) out.push(p);
  }
  return out;
}

// Pick, per harness, the JSON that really is that harness's witness report: it must carry a scenario list and one
// of the identifying fields. A run directory may also hold screenshot manifests or per-step dumps.
// HS-023: a report belongs to the harness its own file name states, or to the harness its directory is named after,
// and where a name appears in both it is the LONGEST one that wins. The predicate below used to take the first
// harness in HARNESS order that merely started or contained the name, and HARNESS is hand-list-first then
// tree-sorted, so a short name listed early claimed a longer name's witness: `thresholds-v26` (index 53) claimed
// `monitor-thresholds-v26.json` (tree-only, index 116), and `context-menus-v26` (index 15) claimed the three
// `contract.json` files that live in `register-context-menus-v26-*` directories. Those are not hypothetical: with
// the counters truthful the same sync printed `ROW thresholds-v26 ... scenarios=15+0-15` over a `17+0-17` row and
// `ROW context-menus-v26 ... scenarios=9+0-9` over a `95+0-95` one, each below
// "GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head".
function ownersOf(dirname, basename) {
  let file = "";
  let dir = "";
  for (const h of HARNESS) {
    if ((basename === h || basename.startsWith(h + "-")) && h.length > file.length) file = h;
    if ((dirname === h || dirname.startsWith(h + "-")) && h.length > dir.length) dir = h;
  }
  return { file, dir };
}

function pickReports(dir) {
  const picked = new Map();
  const contested = [];
  for (const p of findReports(dir)) {
    let r;
    try {
      r = JSON.parse(readFileSync(p, "utf8"));
    } catch {
      continue;
    }
    if (!Array.isArray(r.scenarios)) continue;
    const basename = path.basename(p, ".json");
    const dirname = path.basename(path.dirname(p));
    const { file, dir: owner } = ownersOf(dirname, basename);
    if (file && owner && file !== owner) {
      // The file names one harness and its directory names another. Neither reading can be booked, and the refusal
      // below says so instead of leaving the reader to fetch a witness that is sitting in the wrong-named directory.
      contested.push(p + ": the file names " + file + " inside a " + owner + " directory");
      continue;
    }
    const harness = file || owner;
    if (!harness) continue;
    if (!picked.has(harness) || statSync(p).size > statSync(picked.get(harness)).size) picked.set(harness, p);
  }
  return { picked, contested };
}

// How a death record relates to the leg that was already red, measured from the artifact rather than assumed.
// WT-003 read all three tracked legacy shapes and they differ: administration-v26 and exchange-v26 repeat the
// failing scenario's message byte for byte, while tools005-summary-periods-v26 carries the same first line with
// the stack stripped off. A single typed sentence would be wrong for one of them, and a reader who is told the
// death is a second defect hunts a second defect.
function firstLineOf(value) {
  return String(value ?? "").replace(/^Error:\s*/, "").split("\n")[0].trim();
}

function abortErrorRelation(entry, legs) {
  const err = String((entry && entry.error) ?? "");
  if (!err) return "records no error of its own";
  const reds = legs.filter((s) => s.status !== "pass");
  for (const s of reds) if (String(s.error ?? "") === err) return `repeats scenario ${s.id}'s error byte for byte`;
  for (const s of reds) if (firstLineOf(s.error) && firstLineOf(s.error) === firstLineOf(err)) {
    return `carries scenario ${s.id}'s first line without its stack`;
  }
  return "names a refusal no product leg carries";
}

function verdictOf(name, report, head) {
  const problems = [];
  // WT-003: an artifact's scenario list is the union of what the product was asked to do and what the run itself
  // did. Before the shared stamp, a walk that died on the way to its teardown pushed `{ id: "<spec>-aborted",
  // name: "the run reaches its teardown without throwing", status: "fail" }` into that same list, so every tally
  // below scored the death as a leg. The three marks are the boot's, so the split is the boot's; everything here
  // reads the product legs and publishes the deaths beside them, never dropped.
  const carried = Array.isArray(report.aborts) ? report.aborts : [];
  const split = splitWitnessAborts(report.scenarios, carried);
  const inList = report.scenarios.filter((s) => isWitnessAbort(s));
  const ids = split.product.map((s) => s.id);
  if (new Set(report.scenarios.map((s) => s.id)).size !== report.scenarios.length) {
    problems.push("duplicate scenario ids in the artifact");
  }
  // HS-022: the sibling of the shadowed id. A body that returns `{ status: response.status, … }` spreads an HTTP
  // code over the record's own pass/fail, and the tally below silently scores that scenario as a failure - a row
  // neither green nor honestly red. Census on 2026-12-24: 22 harnesses return a reserved key at scenario-body top
  // level, 4 of them through a details-last recorder where the spread wins.
  const odd = split.product.filter((s) => s.status !== "pass" && s.status !== "fail");
  if (odd.length) {
    problems.push("scenario " + odd.slice(0, 3).map((s) => `${s.id} publishes status ${JSON.stringify(s.status)}`).join(", ")
      + (odd.length > 3 ? ` (+${odd.length - 3} more)` : "") + " - a scenario body returned the recorder's own `status` key");
  }
  const pass = split.product.filter((s) => s.status === "pass").length;
  const fail = split.product.length - pass;
  if (!split.product.length && !inList.length) problems.push("the artifact records zero scenarios, which is the shape this unit closes");
  for (const key of ["passed", "failed"]) {
    const derived = key === "passed" ? pass : fail;
    if (!(key in report) || Number(report[key]) === derived) continue;
    // A pre-WT-002 artifact's own counters include the death record, so the gap is explained rather than
    // reported as corruption - and only when the gap is exactly the deaths found in the list. A declared tally
    // that disagrees by any other amount is still the shape HS-007 was written to refuse.
    const explained = inList.length && Math.abs(Number(report[key]) - derived) === inList.length;
    problems.push(explained
      ? `declared ${key}=${report[key]} counts the run's own death record among the legs; the product legs are ${derived}`
      : `declared ${key}=${report[key]} disagrees with the scenario list (${derived})`);
  }
  const status = String(report.status ?? "");
  if (!["passed", "pass", "failed", "fail"].includes(status)) problems.push(`status "${status || "(absent)"}" is not one the verdict gate accepts`);
  // WT-002: the stamped verdict is a claim of its own, and after this unit it is the only one that can see a run
  // that died on the way to its teardown. Before it, an aborted walk always carried its death inside `scenarios`, so
  // `fail > 0` below refused it; now the shared stamp moves that record to `report.aborts` and the leg list can read
  // spotless over a run that stopped halfway. A sync that books what it sees there books a VERIFIED row for a walk
  // that never finished - the same silence HS-007 (a report that never says what happened) and HS-022 (a tally that
  // disagrees with its own list) were written to refuse.
  if (status === "failed" || status === "fail") problems.push(`the harness stamped ${status}`);
  const aborts = split.aborts;
  if (inList.length) {
    problems.push(`${inList.length} run abort(s) recorded inside the scenario list, before the shared stamp (${inList
      .map((a) => `${(a && a.id) || "(unnamed)"}, which ${abortErrorRelation(a, split.product)}`).join("; ")})`);
  }
  if (aborts.length - inList.length) {
    problems.push(`${aborts.length - inList.length} run abort(s) recorded outside the scenario list (${aborts
      .filter((a) => !inList.includes(a)).slice(0, 3).map((a) => (a && a.id) || "(unnamed)").join(", ")})`);
  }
  if ("aborted" in report && Number(report.aborted) !== aborts.length) {
    problems.push(`declared aborted=${report.aborted} disagrees with the abort list (${aborts.length})`);
  }
  if (String(report.gitHead ?? "") !== head) problems.push(`gitHead ${String(report.gitHead ?? "absent").slice(0, 12)} is not the witnessed head ${head.slice(0, 12)}`);
  if (String(report.testedCodeSha ?? "") !== head) problems.push(`testedCodeSha ${String(report.testedCodeSha ?? "absent").slice(0, 12)} is not the witnessed head ${head.slice(0, 12)}`);
  for (const collector of ["exceptions", "consoleErrors", "apiFailures"]) {
    const v = report[collector];
    if (Array.isArray(v) && v.length) problems.push(`${collector} carries ${v.length} entries`);
  }
  const clean = fail === 0 && !problems.length;
  if (fail > 0) problems.push(`${fail} scenario(s) recorded as failed`);
  const firstFailed = split.product.find((s) => s.status !== "pass");
  // Truncate, then flatten: slicing first would keep a newline that falls inside the 140 characters.
  const firstFailure = firstFailed
    ? singleLine(firstFailed.id + ": " + String(firstFailed.error ?? "recorded as failed without an error message").slice(0, 140))
    // An aborted run with every leg green has no failed scenario to quote, and `first_failure` is the one cell a
    // reader of a red row looks at. Name the death the artifact records instead of leaving the cell empty.
    : aborts.length
      ? singleLine(String((aborts[0] && aborts[0].id) || "abort") + ": the run never reached its teardown")
      : "";
  return { pass, fail, total: split.product.length, ids, problems, clean, firstFailure, aborted: aborts.length,
    inList: inList.length, finishedAt: report.finishedAt ?? report.capturedAt ?? "" };
}

function readRegister(file) {
  const raw = readFileSync(file, "utf8");
  const eol = raw.includes("\r\n") ? "\r\n" : "\n";
  const lines = raw.split(/\r?\n/);
  const header = lines[0].split("\t");
  if (header.join("\t") !== COLUMNS.join("\t")) die(2, `the register header is not the ${COLUMNS.length}-column shape this sync expects: ${header.join(",")}`);
  return { raw, eol, lines, trailing: lines[lines.length - 1] === "" };
}

// Exactly one level of "Previously:" is the whole point of the column: it names the claim this witness replaced.
// Left unbounded it stacks a chain inside a chain at every re-score — a row re-scored by CB-55 and again by CB-58
// would carry three, and a note nobody reads stops being evidence. What is dropped is named as history rather than
// repeated, because the full chain lives in git.
//
// Levels equal to the claim being written now are dropped first, which is what makes this sync idempotent. A lane
// downloads and scores as artifacts arrive, so the same row is routinely re-scored from the same report; without the
// filter the second pass pushed its own sentence into the history slot and the row's genuine superseded claim — the
// unreachable head this unit exists to replace — disappeared behind a self-echo.
function chainHistory(note, current) {
  const older = note.split(" Previously: ").map((s) => s.trim()).filter(Boolean).filter((p) => p !== current);
  if (!older.length) return "";
  const dropped = older.length > 1 ? " (older notes: the history of this file)" : "";
  return " Previously: " + older[0] + dropped;
}

// A row that comes out clean from a CI leg cannot keep a `root_cause` that names why it was red. Until HS-020 this
// sync copied the column through untouched, so re-scoring `activity-relationships-v26` - PARTIAL on
// `test-side:runtime-start`, green 11/11 on run 51546048968 - would have published a VERIFIED row whose stated cause
// is still an unfixed defect. Measured on the landed register, 31 rows carry a `test-side:`/`PRODUCT:` cause and 30
// of them already wear the register's own `(fixed)` suffix; that lone exception is the row this unit books, which is
// how the rule was found rather than invented.
//
// HS-024: a PARTIAL row whose cause opens with `PRODUCT:` is partial by decision, not by drift - the register holds
// a documented product-scope statement (the missing layers are backend work outside the witnessing line's
// declared scope), so a clean witness certifies the delivered layers, not the decided-out-of-scope ones. Mapping
// "clean" to VERIFIED would silently delete that decision: measured on 2026-12-25, scoring monitor-thresholds-v26's
// clean 15/0 artifact (run 51735996078, head 287c8796e) over its PRODUCT:-scoped row printed VERIFIED and would
// have appended " (fixed)" to a cause that never claimed a reproducible defect. The hold keeps status PARTIAL,
// leaves the cause byte-identical, and states the hold in the note so a reader sees why a green leg is not a
// green row. The cause column keeps its decision prose; the "Separately:" half it may carry names a defect that
// the row's own text already records as closed, and rewriting decided rows is not this sync's business.
function scopeHeld(existing) {
  // HS-025: the hold belongs to a row that is PARTIAL *now* - status is what carries the decision. Rows 18 and
  // 36 are VERIFIED while their causes open with `PRODUCT:` and carry the register's own `(fixed)` vocabulary
  // ("this cause does not reproduce on the witnessed leg"); the unguarded predicate measured a clean witness
  // booking activity-shortcuts-v26 as PARTIAL with a Scope-held note - a silent downgrade of a verified row, the
  // mirror image of the HS-024 damage. rootCauseFor's `(fixed)` branch already keeps those causes byte-identical.
  return String(existing[1] ?? "").trim() === "PARTIAL"
    && /^PRODUCT:/.test(String(existing[8] ?? "").trim());
}

// `(fixed)` is the register's existing vocabulary and it means "this cause does not reproduce on the witnessed leg",
// not "someone patched code", so it is the true word for a cause that turns out to have been the local preview
// failing to boot. A cause that already says so is left alone - and an already-green vocabulary
// (`verified-ci-witness`, `verified-isolated`) is never rewritten, because those rows are the sync's own output and
// re-scoring them has to stay a no-op.
//
// "already says so" is tested anywhere in the cell, not as a suffix. Causes are prose and some close the clause
// mid-sentence: `dialog-open-state-v26` and `workspace-responsive-v26` both read `… (fixed) — env-blocked: …`, so a
// suffix-only test misses them and the sync appends a dangling second ` (fixed)` - one closed cause becoming a row
// that looks like it still has an open one. Measured on the landed register those two are the only rows whose
// ` (fixed` is not a suffix, and in both the tail is explanation rather than a second cause.
function rootCauseFor(existing, v, name) {
  const had = String(existing[8] ?? "").trim();
  // HS-027: `if (!v.clean) return had` was the whole story for a red leg, which re-wrote the base cell onto it. On
  // the two rows this unit booked 0 pass / 2 fail that cell read `test-side:count-drift (fixed)` - and `(fixed)` is
  // this register's word for "does not reproduce on the witnessed leg" - so the instrument was set to publish the
  // contradiction it was handed. The correction goes through the flag for the same reason the disclosure does: a
  // cause typed into the TSV is not part of any sentence this file composes, and the next re-score replaces it.
  if (ROOT_CAUSE && !v.clean) return singleLine(ROOT_CAUSE);
  if (ROOT_CAUSE && v.clean) console.log("NOTE --root-cause is not applied to " + name + ": its witness is clean, so the cause stays derived from the row's own text");
  if (!v.clean || !had) return had || "unknown";
  if (scopeHeld(existing)) return had;
  if (/^(verified-ci-witness|verified-isolated)$/.test(had) || had.includes("(fixed")) return had;
  return `${had} (fixed)`;
}

function buildRow(existing, name, v, head, run, harvest, selfStates) {
  const held = scopeHeld(existing) && v.clean;
  const status = v.clean && !held ? "VERIFIED" : "PARTIAL";
  const evidence = `github-actions run ${run} (line5-browser-witness)`;
  const ids = v.ids.length > 8 ? v.ids.slice(0, 8).join(",") + ",+" + (v.ids.length - 8) : v.ids.join(",");
  // Unit-neutral on purpose: CB-53 named itself here, and a row re-scored by a later unit then read as if an
  // older batch had produced it. The evidence column (run id) and the head are what identify the witness.
  // "Conversion" is only true of a row that already carried a claim for this witness to replace. WS-009's
  // command-surface-locale-v26 arrived as a new harness with an empty note, and a note that calls it a conversion
  // sends a reviewer looking for a superseded claim that never existed, so the verb follows the row.
  const note = existing[9] ?? "";
  const claim = (verb) => `${verb} witnessed in CI on ${head.slice(0, 9)}: ${v.total} scenarios, ${v.pass} pass / ${v.fail} fail${v.finishedAt ? " (" + v.finishedAt + ")" : ""}; ids ${ids || "none"}.`;
  const carried = note.split(" Previously: ").map((s) => s.trim()).filter(Boolean);
  // The scope sentence rides inside the sentence this row writes, both for the verb's stability check and for
  // the history slot: compared against the bare claim, a re-scored held row flips its verb on every pass and
  // pushes its own note into history - HS-012's rescoring_echo defect, reached through a different door.
  const scopeNote = held
    ? " Scope held: PARTIAL by decision - the cause column's PRODUCT: scope statement stands; a clean witness certifies the delivered layers, not the decided-out-of-scope ones."
    : "";
  // The disclosure rides inside the sentence this row writes, exactly as the scope sentence does: compared against
  // the bare claim, a re-scored disclosed row would flip its verb and push its own sentence into the history slot.
  const disclose = disclosureFor(name, v, head, run, harvest, selfStates);
  const verb = carried.some((p) => p !== claim("Scenario conversion") + scopeNote + disclose
    && p !== claim("New harness") + scopeNote + disclose)
    ? "Scenario conversion" : "New harness";
  const witnessed = claim(verb) + scopeNote + disclose;
  // The history slot has to be compared against the whole sentence this row writes, redNote included. Compared
  // against the bare claim, a re-scored red row pushed its own `claim + Red because...` into the history slot and
  // displaced the sentence it superseded - measured by HS-012's own control run over print-letters-v26's artifact,
  // where `CONTROL rescoring_echo` reported caught=false while it reported caught=true over the two green ones.
  const redNote = v.clean ? "" : " Red because " + v.problems.join("; ") + (ALLOW_RED ? `; acceptance stated by the scoring unit: ${ALLOW_RED}` : "");
  const previous = chainHistory(note, witnessed + redNote);
  return [
    name,
    status,
    String(v.pass),
    String(v.fail),
    `${v.pass}+${v.fail}-${v.total}`,
    evidence,
    `${v.total}/${v.total}`,
    `${v.total}/${v.total}`,
    rootCauseFor(existing, v, name),
    singleLine(witnessed + redNote + previous),
    v.firstFailure,
  ];
}

if (!ARTIFACTS || !REGISTER || !HEAD || !RUN) die(2, "usage: --artifacts=<dir> --register=<tsv> --head=<sha> --run=<id> [--apply] [--allow-red=<reason>] [--root-cause=<measured cause>]");
if (!/^[0-9a-f]{7,40}$/.test(HEAD)) die(2, "--head must be a hex commit id");
if (!/^[0-9]+$/.test(RUN)) die(2, "--run must be a numeric Actions run id");
if (!existsSync(REGISTER)) die(2, "register " + REGISTER + " is unreadable");
if (!existsSync(ARTIFACTS)) die(2, "artifact directory " + ARTIFACTS + " does not exist");

const reg = readRegister(REGISTER);
const { picked, contested } = pickReports(ARTIFACTS);
const plan = [];
const refusals = [];
for (const name of TARGETS) {
  const file = picked.get(name);
  if (!file) {
    // Name the harness that actually owns what is in the directory, when one of them only looks similar. A refusal
    // that says only "no report found" sends the reader to fetch a witness that is already sitting there.
    const kin = [...picked.keys()].filter((h) => h !== name && (h.includes(name) || name.includes(h)));
    refusals.push(name + ": no scenario-bearing report found under " + ARTIFACTS
      + (kin.length ? " - the reports here belong to " + kin.join(", ") : "")
      + " - this sync will not write a row from memory");
    continue;
  }
  const report = JSON.parse(readFileSync(file, "utf8"));
  const v = verdictOf(name, report, HEAD);
  if (!v.clean && !ALLOW_RED) { refusals.push(name + ": " + v.problems.join("; ") + " (pass --allow-red=<reason> to record it as PARTIAL)"); continue; }
  const idx = reg.lines.findIndex((l) => l.split("\t")[0] === name);
  if (idx === -1) { refusals.push(name + ": the register has no row with this spec, so nothing can be re-scored"); continue; }
  const existing = reg.lines[idx].split("\t");
  if (existing.length !== COLUMNS.length) { refusals.push(name + ": register line " + (idx + 1) + " has " + existing.length + " columns, not " + COLUMNS.length); continue; }
  // HS-027: a clean row booked off a run that concluded failure needs the disclosure, and the disclosure needs its
  // own measurements. Take them here, so a harness that has moved away from the head that run tested is refused
  // rather than written with a byte-identity claim the gate would go on to break.
  let harvest = "";
  const cited = citedRun(RUN);
  if (v.clean && cited && !cited.green) {
    if (cited.headSha && cited.headSha !== HEAD) {
      refusals.push(name + ": the captured map says run " + RUN + " tested " + cited.headSha + ", not the --head this sync was given (" + HEAD + ")");
      continue;
    }
    harvest = harnessAgainstRunHead(name, cited.headSha || HEAD);
    if (harvest !== "same") {
      refusals.push(name + ": HS-016's disclosure cannot be written - apps/web/e2e/" + name + ".mjs reads '" + harvest
        + "' against run " + RUN + "'s head (the same reading register-run-claims.mjs calls harvestState)");
      continue;
    }
  }
  plan.push({ idx, name, existing, v, harvest, file });
}

/* Phase two: the rows are composed only once the whole booking is known, because the disclosure names the legs
   this invocation writes - a list that does not exist until every verdict above has been taken. */
const selfStates = new Map(plan.map((p) => [p.name, p.v.clean && !scopeHeld(p.existing) ? "VERIFIED" : "PARTIAL"]));
const rows = plan.map((p) => ({
  idx: p.idx, name: p.name, verdict: p.v, file: p.file,
  row: buildRow(p.existing, p.name, p.v, HEAD, RUN, p.harvest, selfStates),
}));

if (CONTROL) {
  // Twenty planted falsifications, each aimed at one claim above. A sync that accepts any of them would happily
  // publish a VERIFIED row for a run that never happened on this head.
  const scratch = path.join(tmpdir(), "cubi-sync-control-" + process.pid);
  rmSync(scratch, { recursive: true, force: true });
  mkdirSync(scratch, { recursive: true });
  let caught = 0;
  // One helper owns both numbers a control run reports. Before this, each falsification printed its own verdict
  // and the closing lines compared `caught` to a total written twice, once in a sentence and once in an exit code.
  let planted = 0;
  const control = (tag, ok, extra = "") => {
    planted++;
    console.log("CONTROL " + tag + " caught=" + ok + extra);
    if (ok) caught++;
  };
  const mutants = [
    ["foreign_gitHead", (r) => { r.gitHead = "1".repeat(40); }],
    ["hidden_failed_scenario", (r) => { r.scenarios = r.scenarios.map((s, i) => (i === 0 ? { ...s, status: "fail", error: "planted" } : s)); r.status = "passed"; }],
    ["zero_scenarios", (r) => { r.scenarios = []; r.passed = 0; r.failed = 0; }],
    ["clean_runtime_broken", (r) => { r.exceptions = ["planted exception"]; }],
    // HS-020: the defect this unit found in `activity-relationships-v26`'s own artifact. A scenario body that
    // returns the relationship it just drew spreads that runtime key over the scenario's own id, so scenario `02`
    // published `REL-MY1AZOA8-W5B2OT` and scenario `07` - which edits the same relationship - published it again.
    // The sync refused that run (`duplicate scenario ids in the artifact`), which is the right answer; until now no
    // falsification proved it still was, and the row stayed PARTIAL on a cause that no longer reproduces.
    ["shadowed_scenario_id", (r) => { if (r.scenarios.length > 1) r.scenarios[1] = { ...r.scenarios[1], id: r.scenarios[0].id }; }],
    // HS-022: the same spread one key over. `comparisons-window-v26`'s S2 body returns the response status it read,
    // and under a details-last recorder that number becomes the scenario's status; the sync used to score it as a
    // failure and book a red row off a green leg.
    ["shadowed_scenario_status", (r) => { if (r.scenarios.length) r.scenarios[0] = { ...r.scenarios[0], status: 200 }; }],
  ];
  for (const [tag, mutate] of mutants) {
    // Mutate whichever targeted artifact is actually present: the control asks "would this sync accept a
    // falsified report", which is the same question for any harness, and a control that silently skipped a
    // missing harness would report a pass it never measured. Under --only the fallback is restricted to the
    // targeted names, so naming a harness cannot also dodge its own falsification.
    const name = TARGETS.find((n) => picked.has(n));
    if (!name) die(2, "control mode needs at least one scenario-bearing artifact for a targeted harness");
    const report = JSON.parse(readFileSync(picked.get(name), "utf8"));
    mutate(report);
    const v = verdictOf(name, report, HEAD);
    control(tag, v.problems.length > 0, " problems=" + v.problems.length + " first=" + (v.problems[0] || "none").slice(0, 70));
  }
  const badRegister = path.join(scratch, "short.tsv");
  writeFileSync(badRegister, COLUMNS.join("\t") + "\n" + TARGETS.map((h) => [h, "VERIFIED", "1"].join("\t")).join("\n") + "\n");
  const truncated = readRegister(badRegister);
  const short = truncated.lines.slice(1).some((l) => l && l.split("\t").length !== COLUMNS.length);
  control("truncated_row", short);
  // Control mode scores its last three falsifications against the first selected harness that actually has an
  // artifact here. Read literally, TARGETS[0] is the first name in the HARNESS list, so a control run over an
  // --artifacts directory that holds one unrelated report died in readFileSync with ERR_INVALID_ARG_TYPE instead
  // of printing the seven verdicts - measured on 2026-12-22 while scoring code-separator-ceilings-v26.
  const SYNC_TARGET = TARGETS.find((h) => picked.has(h));
  if (!SYNC_TARGET) die(2, "control mode needs an artifact for one of the selected harnesses: pass --only=<harness> that is present in --artifacts");
  // The next falsification is aimed at this file's own note column rather than at a report: feed buildRow a note
  // that already stacks two superseded claims and require the row it writes to carry exactly one, with the older
  // ones named as history. A sync that quietly appends a level per unit turns the register into a paragraph no
  // reviewer reads, which is the drift the column exists to prevent.
  const deep = "oldest claim. Previously: middle claim. Previously: newer claim.";
  const chainRow = buildRow([SYNC_TARGET, "VERIFIED", "1", "0", "1+0-1", "old", "1/1", "1/1", "old-root", deep, ""], SYNC_TARGET, verdictOf(SYNC_TARGET, JSON.parse(readFileSync(picked.get(SYNC_TARGET), "utf8")), HEAD), HEAD, RUN);
  const levels = (chainRow[9].match(/ Previously: /g) || []).length;
  const chained = levels === 1 && /history of this file/.test(chainRow[9]) && chainRow[9].includes("oldest claim.");
  control("nested_history", chained, " levels=" + levels);
  // The following falsification asks the note column the question a live lane actually poses: score a row, then score
  // it again from the same artifact, and require the second write to be byte-identical. A pass that pushes its own
  // sentence into the history slot erases the superseded claim - which for this unit was the whole finding, the
  // unreachable head the row existed to correct.
  const v0 = verdictOf(SYNC_TARGET, JSON.parse(readFileSync(picked.get(SYNC_TARGET), "utf8")), HEAD);
  const once = buildRow([SYNC_TARGET, "VERIFIED", "1", "0", "1+0-1", "old", "1/1", "1/1", "old-root", "earlier claim on a head nobody can reach", ""], SYNC_TARGET, v0, HEAD, RUN);
  const twice = buildRow(once, SYNC_TARGET, v0, HEAD, RUN);
  const noEcho = once.join("\t") === twice.join("\t") && twice[9].includes("earlier claim on a head nobody can reach");
  control("rescoring_echo", noEcho, " (a re-score that echoes itself and drops the older claim escapes)");
  // HS-022's falsification is aimed at the cause column. A `root_cause` that closes its clause mid-sentence
  // (`… (fixed) — env-blocked: …`) already says the defect does not reproduce, but a suffix-only test reads it as an
  // open cause and appends a second ` (fixed)` - so a clean re-score publishes a row whose stated cause looks like it
  // still has an unfixed half. Two landed rows carry that shape (`dialog-open-state-v26`, `workspace-responsive-v26`);
  // a re-score must leave the cell byte-identical.
  const midFixed = "test-side:runtime-start (fixed) — env-blocked: the preview served a stale bundle";
  const causeRow = buildRow([SYNC_TARGET, "PARTIAL", "0", "1", "0+1-1", "old", "1/1", "1/1", midFixed, "earlier claim", ""], SYNC_TARGET, v0, HEAD, RUN);
  control("dangling_fixed_suffix", causeRow[8] === midFixed, " tail=" + JSON.stringify(causeRow[8].slice(-12)));
  rmSync(scratch, { recursive: true, force: true });
  // The last falsification is aimed at the row, not the report: a red scenario whose error is a stack trace has
  // to come out as ONE physical line. HS-012 learned this by breaking the register, and the census guard that
  // caught it only counts columns - a sync that writes two lines for one row is wrong before that guard runs.
  const stacky = {
    scenarios: [{ id: "S1", status: "fail", error: "boom\n    at assert (file:///x)\n    at main (file:///y)" }],
    status: "failed",
    passed: 0,
    failed: 1,
    gitHead: HEAD,
    testedCodeSha: HEAD,
  };
  const stackRow = buildRow([SYNC_TARGET, "PARTIAL", "0", "1", "0+1-1", "old", "1/1", "1/1", "old-root", "", ""], SYNC_TARGET, verdictOf(SYNC_TARGET, stacky, HEAD), HEAD, RUN);
  const stackCells = stackRow.join("\t");
  const oneLineRow = stackCells.split("\n").length === 1 && stackRow[10].includes(" | at assert");
  control("multiline_cell", oneLineRow, " lines=" + stackCells.split("\n").length);
  // HS-023's falsification is aimed at pickReports, not at any report's contents. The instrument used to take the
  // first HARNESS name that merely started or contained a report's name, so a short name listed early booked a
  // longer name's witness: two tree-backed mis-books were measured (`thresholds-v26` scoring 15+0-15 off
  // monitor-thresholds-v26's 17-scenario artifact, and `context-menus-v26` reading 9 out of a 95-row one), and four
  // of the six substring pairs were safe only by list order. The planted layouts require the misfiled report to be
  // contested (booked for nobody) and its correctly-filed twin to book for the name on its own file.
  const pair = HARNESS.flatMap((h) => HARNESS.filter((k) => k !== h && k.includes(h)).map((k) => [h, k]))[0];
  if (!pair) die(2, "control mode expects a substring collision pair in HARNESS to plant against");
  const [shortName, longName] = pair;
  const misfiled = path.join(scratch, "collide-a", shortName + "-x");
  const filed = path.join(scratch, "collide-b", longName + "-x");
  mkdirSync(misfiled, { recursive: true });
  mkdirSync(filed, { recursive: true });
  copyFileSync(picked.get(SYNC_TARGET), path.join(misfiled, longName + ".json"));
  copyFileSync(picked.get(SYNC_TARGET), path.join(filed, longName + ".json"));
  const a = pickReports(path.dirname(misfiled));
  const b = pickReports(path.dirname(filed));
  const siblingContested = a.picked.size === 0 && a.contested.length === 1
    && !a.picked.has(shortName) && !a.picked.has(longName);
  const siblingOwned = b.picked.get(longName) !== undefined && !b.picked.has(shortName);
  control("sibling_collision_layout", siblingContested && siblingOwned,
    " contested=" + a.contested.length + " shortBooked=" + (a.picked.has(shortName) || b.picked.has(shortName)));
  // HS-024's falsification is aimed at buildRow's status mapping, not at any report's contents. A row whose
  // cause opens with `PRODUCT:` is partial by decision, so a fully valid clean verdict on HEAD must keep the
  // row PARTIAL with the hold named in the note and the cause byte-identical. A sync that maps "clean" straight
  // to VERIFIED deletes the decision, and the same sync appends " (fixed)" to a cause that never claimed a
  // reproducible defect. The verdict is built from a synthetic report rather than the control's shared
  // artifact, whose own verdict may be unclean for reasons of its own (a foreign gitHead) - that would make
  // this check pass vacuously on both sides of the hold.
  const cleanScope = verdictOf(SYNC_TARGET, {
    scenarios: [{ id: "S1", status: "pass" }],
    status: "passed",
    passed: 1,
    failed: 0,
    gitHead: HEAD,
    testedCodeSha: HEAD,
  }, HEAD);
  const scopeRow = buildRow(
    [SYNC_TARGET, "PARTIAL", "0", "1", "0+1-1", "old", "1/1", "1/1",
      "PRODUCT: layer 1 is delivered; layers 2-3 are backend work outside the witnessing line's declared scope",
      "earlier claim", ""],
    SYNC_TARGET, cleanScope, HEAD, RUN);
  control("product_scope_hold", scopeRow[1] === "PARTIAL" && scopeRow[8].startsWith("PRODUCT:")
      && !scopeRow[8].includes("(fixed") && / Scope held: /.test(scopeRow[9]),
    " status=" + scopeRow[1] + " causeTouched=" + !scopeRow[8].startsWith("PRODUCT:"));
  // HS-025's falsification is aimed at the same mapping, from the verified side. Rows 18 and 36 of the register
  // are VERIFIED while their causes open with `PRODUCT:` and close with `(fixed)` - the register's own "does not
  // reproduce on the witnessed leg" vocabulary - so a clean witness must keep them VERIFIED with the cause
  // untouched and no Scope-held note. The predicate HS-024 shipped measured exactly this row shape booking as
  // PARTIAL (the regression HS-025 closes), so the planted row uses the register's real row-18 cause text.
  const verifiedScope = verdictOf(SYNC_TARGET, {
    scenarios: [{ id: "S1", status: "pass" }, { id: "S2", status: "pass" }],
    status: "passed",
    passed: 2,
    failed: 0,
    gitHead: HEAD,
    testedCodeSha: HEAD,
  }, HEAD);
  const verifiedRow = buildRow(
    [SYNC_TARGET, "VERIFIED", "2", "0", "2 scenarios, 2 pass / 0 fail", "old-evidence",
      "2/2", "2/2", "PRODUCT:shortcut-search-monolingual (fixed); PRODUCT:shortcut-search-query-lost-on-repaint-and-dismissal (fixed)",
      "browser witness on an older head", ""],
    SYNC_TARGET, verifiedScope, HEAD, RUN);
  control("verified_scope_not_held", verifiedRow[1] === "VERIFIED" && verifiedRow[8].startsWith("PRODUCT:")
      && verifiedRow[8].includes("(fixed") && !/ Scope held: /.test(verifiedRow[9]),
    " status=" + verifiedRow[1] + " heldNote=" + / Scope held: /.test(verifiedRow[9]));
  // HS-027's three falsifications are aimed at the disclosure sentence. First: score a clean artifact off a run the
  // map concludes `failure` and require the sentence to be written *and* to survive a second pass over its own
  // output byte-for-byte - the property the hand booking lacked, where re-applying the pre-fix sync over the twelve
  // disclosed rows of 152042083ac left the sentence in 0 of 12 live claims and cut their notes from 967-1,350
  // characters to 826-1,145. The harvest is handed in as the caller's reading rather than measured here, because this
  // control runs against a synthetic `--head` (HS-013's guard mutates this file into a temporary directory and
  // invokes it with a head that never held anything): asking a checkout whether its file equals a commit that never
  // contained it answers `changed`, which is the refusal state, so a git call inside this falsification would test
  // the fixture rather than the sentence. Second: a row whose reading is not `same` writes no byte-identity claim.
  // Third, and this is where the measurement itself is guarded: an unreadable head and an absent harness must not
  // answer `same`, because a `git diff --quiet` whose catch had been dropped answers `same` for every file, and the
  // sentence would then be the trust-me HS-016's gate was built to refuse.
  registerLinesOverride = [];
  runMapOverride = { green: false, headSha: HEAD, event: "workflow_dispatch" };
  const disclosedOnce = buildRow([SYNC_TARGET, "VERIFIED", "1", "0", "1+0-1", "old", "1/1", "1/1", "old-root", "earlier claim", ""],
    SYNC_TARGET, cleanScope, HEAD, RUN, "same");
  const disclosedTwice = buildRow(disclosedOnce, SYNC_TARGET, cleanScope, HEAD, RUN, "same");
  const discLevels = (disclosedTwice[9].match(/ Previously: /g) || []).length;
  control("disclosure_survives_a_rescore", disclosedOnce[1] === "VERIFIED"
      && /harvested the report GitHub retains/.test(disclosedOnce[9]) && /byte-identical/.test(disclosedOnce[9])
      && disclosedOnce.join("\t") === disclosedTwice.join("\t") && discLevels === 1
      && disclosedTwice[9].includes("earlier claim"),
    " status=" + disclosedOnce[1] + " levels=" + discLevels);
  const unmeasured = buildRow([SYNC_TARGET, "VERIFIED", "1", "0", "1+0-1", "old", "1/1", "1/1", "old-root", "earlier claim", ""],
    SYNC_TARGET, cleanScope, HEAD, RUN, "changed");
  control("disclosure_needs_a_measured_harvest", !/byte-identical/.test(unmeasured[9]),
    " claimed=" + /byte-identical/.test(unmeasured[9]));
  const unreadableHead = harnessAgainstRunHead(SYNC_TARGET, "0".repeat(40));
  const absentHarness = harnessAgainstRunHead("no-such-harness-for-this-control", HEAD);
  control("drift_measurement_can_say_no", unreadableHead !== "same" && absentHarness === "no-file",
    " head=" + unreadableHead + " absent=" + absentHarness);
  // HS-028's three falsifications are aimed at the disclosure's attribution and its leg list. The old sentence
  // opened "This unit dispatched run X" - composed prose stating a dispatch this invocation may never have made
  // (unit #5 booking unit #4's batch 52623691329 would have claimed PR #2894's dispatch as its own) - and listed
  // every PARTIAL row in the register citing that run as "the legs this same unit books", which booked unit #4's
  // field-chooser-v26 among unit #5's legs. Both halves now read measured inputs: the attribution comes from the
  // register's prior citation or the run's own record, and the leg list is scoped to the rows this booking writes.
  // The planted ledger cites a run id in the shape the evidence reader matches (`\d{6,}` - the control's own argv
  // run is `1`, which a real Actions id never is), so the citation and the scoping are measured through the same
  // reader the register goes through rather than through a fixture shaped unlike the ledger.
  const PLANT_RUN = "51322411837";
  const plantedLedger = [
    "spec\tstatus\tpassed\tfailed\tscenarios\tevidence_source\tbatch\tisolated\troot_cause\tnote\tfirst_failure",
    "other-unit-red\tPARTIAL\t0\t1\t0+1-1\tgithub-actions run " + PLANT_RUN + " (line5-browser-witness)\t1/1\t1/1\tother-root\tother unit's claim\t",
    "mine-clean\tVERIFIED\t1\t0\t1+0-1\tgithub-actions run " + PLANT_RUN + " (line5-browser-witness)\t1/1\t1/1\tmy-root\tmy claim\t",
    "mine-red\tPARTIAL\t0\t1\t0+1-1\tgithub-actions run " + PLANT_RUN + " (line5-browser-witness)\t1/1\t1/1\tmy-root\tmy claim\t",
  ];
  const plantedStates = new Map([["mine-clean", "VERIFIED"], ["mine-red", "PARTIAL"]]);
  const mineExisting = ["mine-clean", "VERIFIED", "1", "0", "1+0-1", "old", "1/1", "1/1", "old-root", "earlier claim", ""];
  registerLinesOverride = [];
  const runRecordLead = buildRow(mineExisting, "mine-clean", cleanScope, HEAD, PLANT_RUN, "same", plantedStates)[9];
  control("dispatch_attribution_is_measured_not_typed",
    /was dispatched at [0-9a-f]{7,9} \(event `workflow_dispatch`\)/.test(runRecordLead)
      && /harvested the report GitHub retains/.test(runRecordLead) && !/This unit dispatched/.test(runRecordLead),
    " lead=" + runRecordLead.slice(1, 60));
  registerLinesOverride = plantedLedger;
  const priorLead = buildRow(mineExisting, "mine-clean", cleanScope, HEAD, PLANT_RUN, "same", plantedStates)[9];
  control("prior_citation_names_the_dispatching_batch",
    /dispatched by the batch that booked `other-unit-red`/.test(priorLead) && !/This unit dispatched/.test(priorLead),
    " attribution=" + (priorLead.match(/run \d+ was dispatched[^;]*/) || ["none"])[0]);
  const legClause = (priorLead.match(/this booking writes PARTIAL \([^)]*\)/) || ["none"])[0];
  control("red_leg_list_is_scoped_to_this_booking",
    legClause.includes("`mine-red`") && !legClause.includes("other-unit-red"),
    " legs=" + legClause);
  registerLinesOverride = null;
  runMapOverride = null;
  // HS-027's third falsification: the cause a red leg is booked with. `rootCauseFor` answered a red witness with
  // the base cell untouched, so the two rows this unit measured as 0 pass / 2 fail went back out carrying
  // `test-side:count-drift (fixed)` - the register's own "does not reproduce" suffix on a defect that reproduced.
  // The override has to land *and* survive a re-score; a cause written once by hand is exactly what the next pass
  // walks over, which is the defect the disclosure above is the same unit closing.
  const redVerdict = verdictOf(SYNC_TARGET, {
    scenarios: [{ id: "01", status: "fail", error: "ASSERTION_FAILED: counted tabs" }, { id: "x-aborted", status: "fail", error: "leg aborted" }],
    status: "failed", passed: 0, failed: 2, gitHead: HEAD, testedCodeSha: HEAD,
  }, HEAD);
  ROOT_CAUSE = "product-parity:planted-cause - open, not fixed: the control's own measurement";
  const redOnce = buildRow([SYNC_TARGET, "VERIFIED", "1", "0", "1+0-1", "old", "1/1", "1/1", "test-side:count-drift (fixed)", "earlier claim", ""],
    SYNC_TARGET, redVerdict, HEAD, RUN, "");
  const redTwice = buildRow(redOnce, SYNC_TARGET, redVerdict, HEAD, RUN, "");
  control("red_cause_override_survives_a_rescore", redOnce[8] === ROOT_CAUSE && redTwice[8] === ROOT_CAUSE
      && !redTwice[8].includes("(fixed)") && redOnce.join("\t") === redTwice.join("\t") && /Red because /.test(redTwice[9]),
    " once=" + redOnce[8].slice(0, 34) + " twice=" + redTwice[8].slice(0, 34) + " status=" + redTwice[1]);
  // And the fourth: the flag must not become a way to type a verdict onto a green leg. A clean witness keeps the
  // derived `(fixed)` it has always been given, so `--root-cause` cannot smuggle an "open, not fixed" claim past
  // the measurement that would have to support it.
  const cleanOverridden = buildRow([SYNC_TARGET, "VERIFIED", "1", "0", "1+0-1", "old", "1/1", "1/1", "test-side:count-drift", "earlier claim", ""],
    SYNC_TARGET, cleanScope, HEAD, RUN, "");
  control("clean_row_ignores_a_typed_cause", cleanOverridden[8] === "test-side:count-drift (fixed)",
    " cause=" + cleanOverridden[8].slice(0, 40));
  ROOT_CAUSE = null;
  // WT-002's falsification is aimed at the same tally, from the side the shared stamp moved it. A harness that died
  // on the way to its teardown now publishes that death beside the leg list rather than inside it, so an artifact can
  // arrive with every scenario passing and a red verdict. Four readings are needed, not one: the aborting report must
  // not be clean (booking it certifies a walk that never finished), a green report with an empty abort list must stay
  // clean (refusing it would leave the sync unable to book any witness), the pre-WT-002 shape — the same death
  // recorded as a failed leg — must stay red through the leg list and not be rescued by the new field, and an
  // artifact whose declared abort count is a lie about its own list must be caught the way its counters are.
  const aborting = verdictOf(SYNC_TARGET, {
    scenarios: [{ id: "S1", status: "pass" }, { id: "S2", status: "pass" }],
    aborts: [{ id: "planted-aborted", status: "fail", phase: "teardown" }], aborted: 1,
    status: "failed", passed: 2, failed: 0, gitHead: HEAD, testedCodeSha: HEAD,
  }, HEAD);
  const stillGreen = verdictOf(SYNC_TARGET, {
    scenarios: [{ id: "S1", status: "pass" }], aborts: [], aborted: 0,
    status: "passed", passed: 1, failed: 0, gitHead: HEAD, testedCodeSha: HEAD,
  }, HEAD);
  const legListDeath = verdictOf(SYNC_TARGET, {
    scenarios: [{ id: "S1", status: "pass" }, { id: "planted-aborted", status: "fail", phase: "teardown" }],
    status: "failed", passed: 1, failed: 1, gitHead: HEAD, testedCodeSha: HEAD,
  }, HEAD);
  const lyingAbortCount = verdictOf(SYNC_TARGET, {
    scenarios: [{ id: "S1", status: "pass" }], aborts: [{ id: "planted-aborted", status: "fail" }], aborted: 0,
    status: "passed", passed: 1, failed: 0, gitHead: HEAD, testedCodeSha: HEAD,
  }, HEAD);
  control("aborted_run_is_not_a_witness", !aborting.clean
      && aborting.problems.some((p) => /run abort/.test(p)) && aborting.problems.some((p) => /stamped failed/.test(p))
      && aborting.firstFailure === "planted-aborted: the run never reached its teardown"
      && stillGreen.clean && !legListDeath.clean && !lyingAbortCount.clean,
    " aborts=" + aborting.problems.length + " greenClean=" + stillGreen.clean
    + " legListClean=" + legListDeath.clean + " counterClean=" + lyingAbortCount.clean);
  // WT-003's three falsifications aim at the shape the shared stamp did not exist for. The reading below is not
  // invented: administration-v26 and exchange-v26 on run 51858102549 and tools005-summary-periods-v26 on
  // 51484082146 are tracked artifacts that carry their death inside `scenarios` with these exact marks, and the
  // register booked "0 pass / 2 fail" from them. A sync that scores a death as a leg publishes a product
  // failure that no scenario in the walk ever was.
  const legacyRed = verdictOf(SYNC_TARGET, {
    scenarios: [
      { id: "01", status: "fail", name: "the painted tabs", error: "Error: ASSERTION_FAILED: tabs [a]" },
      { id: "planted-aborted", status: "fail", name: "the run reaches its teardown without throwing",
        error: "Error: ASSERTION_FAILED: tabs [a]" },
    ],
    status: "failed", passed: 0, failed: 2, gitHead: HEAD, testedCodeSha: HEAD,
  }, HEAD);
  const legacySentence = (legacyRed.problems.find((p) => /inside the scenario list/.test(p)) || "").trim();
  control("legacy_abort_is_not_a_product_leg",
    legacyRed.fail === 1 && legacyRed.total === 1 && !legacyRed.ids.includes("planted-aborted") && !legacyRed.clean
      && /repeats scenario 01\'s error byte for byte/.test(legacySentence)
      && legacyRed.problems.some((p) => /counts the run\'s own death record/.test(p))
      && legacyRed.firstFailure.startsWith("01: "),
    " fail=" + legacyRed.fail + " total=" + legacyRed.total + " ids=" + legacyRed.ids.join(",")
    + " note=" + legacySentence.slice(0, 40));
  // The relation between a death and the leg it repeats is measured per artifact, because the three tracked
  // shapes differ: two are byte-equal copies of the failing scenario, one carries the same first line with the
  // stack stripped. One typed clause would be wrong for the artifact this unit commits.
  const relationOf = (abortError) => (verdictOf(SYNC_TARGET, {
    scenarios: [
      { id: "S2", status: "fail", name: "the save", error: "Error: WAIT_TIMEOUT: save\n    at Page.waitFor (file:///x)" },
      { id: "planted-aborted", status: "fail", name: "the run reaches its teardown without throwing", error: abortError },
    ],
    status: "failed", passed: 0, failed: 2, gitHead: HEAD, testedCodeSha: HEAD,
  }, HEAD).problems.find((p) => /inside the scenario list/.test(p)) || "").trim();
  const relByte = relationOf("Error: WAIT_TIMEOUT: save\n    at Page.waitFor (file:///x)");
  const relStack = relationOf("WAIT_TIMEOUT: save");
  const relOwn = relationOf("Error: the browser closed before the teardown ran");
  control("abort_error_relation_is_measured",
    /repeats scenario S2\'s error byte for byte/.test(relByte) && /carries scenario S2\'s first line without its stack/
      .test(relStack) && /names a refusal no product leg carries/.test(relOwn),
    " byte=" + relByte.slice(-30) + " stack=" + relStack.slice(-38) + " own=" + relOwn.slice(-40));
  // And the green-legs shape: once the death leaves the tally nothing failed, so the only thing standing between
  // this artifact and a certified row is the refusal itself. Losing it books VERIFIED for a walk that never
  // reached its teardown, which is the outcome WT-002 made the death visible in order to prevent.
  const legacyGreen = verdictOf(SYNC_TARGET, {
    scenarios: [
      { id: "S1", status: "pass", name: "the tab paints" },
      { id: "planted-aborted", status: "fail", name: "the run reaches its teardown without throwing",
        error: "Error: page crashed" },
    ],
    status: "failed", passed: 1, failed: 1, gitHead: HEAD, testedCodeSha: HEAD,
  }, HEAD);
  control("legacy_death_with_green_legs_stays_refused",
    !legacyGreen.clean && legacyGreen.fail === 0 && legacyGreen.ids.length === 1
      && legacyGreen.firstFailure === "planted-aborted: the run never reached its teardown"
      && legacyGreen.problems.some((p) => /declared failed=1 counts the run\'s own death record/.test(p)),
    " clean=" + legacyGreen.clean + " fail=" + legacyGreen.fail + " ff=" + legacyGreen.firstFailure.slice(0, 30));
  // The sentence and the exit now read the same variable, and `planted >= 20` is the floor HS-012's drift needed:
  // a control that lost a falsification fails with its real tally instead of passing on seven of seven. The floor
  // tracks the shipped count, so HS-020's ninth, HS-022's tenth and eleventh, HS-023's twelfth, HS-024's
  // thirteenth and HS-025's fourteenth each raised it - a floor left at nine would wave through a control that
  // quietly lost HS-020's shadowed id - HS-027's five falsifications (the disclosure a re-score demotes out of
  // the live claim, the unmeasured byte-identity claim, a drift reading that cannot say no, the `(fixed)` cause on a
  // reproduced red, and a typed cause on a clean leg) raised it again, WT-002's aborted-run reading took it to
  // twenty, HS-028's three (a typed dispatch claim replaced by a measured one, the prior-citation attribution, and
  // a leg list scoped to this booking) took it to 23, and WT-003's three take it to 26: a pre-stamp death record
  // read as a product leg, an error relation typed instead of measured, and a green-legs-over-a-death artifact
  // certified because the tally came out clean. A floor left at 23 would pass a sync that lost the split entirely.
  const complete = planted >= 26 && caught === planted;
  console.log(complete ? "CONTROL PASS: all " + planted + " planted falsifications were refused" : "CONTROL FAIL escaped=" + (planted - caught) + " of " + planted + " (the floor this control enforces is 26 planted)");
  process.exit(complete ? 0 : 1);
}

for (const r of rows) {
  console.log("ROW " + r.name + " line=" + (r.idx + 1) + " status=" + r.row[1] + " scenarios=" + r.row[4] + " evidence=" + r.row[5] + " source=" + path.relative(ARTIFACTS, r.file));
  console.log("    " + r.row.join("\t"));
}
for (const r of refusals) console.log("REFUSE " + r);
console.log("harnesses=" + TARGETS.length + (ONLY.length ? " (only)" : " (all known)") + " rows_ready=" + rows.length + " refusals=" + refusals.length + " register=" + REGISTER + " head=" + HEAD.slice(0, 9) + " run=" + RUN + (ALLOW_RED ? " allow_red=" + ALLOW_RED : ""));
if (refusals.length) {
  console.log("SYNC FAIL refusing to write " + rows.length + " row(s) while " + refusals.length + " harness(es) are not certifiable");
  process.exit(1);
}

if (APPLY) {
  for (const r of rows) reg.lines[r.idx] = r.row.join("\t");
  const out = reg.lines.join(reg.eol);
  if (out !== reg.raw) writeFileSync(REGISTER, out);
  console.log("APPLIED " + rows.length + " rows to " + REGISTER + " (" + (out === reg.raw ? "no byte change" : "written") + ")");
} else {
  console.log("PROPOSED only - pass --apply to write " + rows.length + " rows");
}
console.log("GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head");
