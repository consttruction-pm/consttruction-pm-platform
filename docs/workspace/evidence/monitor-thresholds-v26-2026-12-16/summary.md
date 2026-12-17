# CB-39 - Tools > Monitor Thresholds: the dialog reads the register and runs a real batch (Help v26)

Generated from the witness artifact by `docs/qa/tools/v26-help-parity-audit/monitor-thresholds-v26-evidence-summary.mjs`;
no number below is typed by hand. The generator refuses a run that is not clean, and every per-scenario claim is
re-derived from the fields the harness recorded.

## Run

- Contract: `cubi-monitor-thresholds-v26.v1`
- Measured tree: `gitHead` = `testedCodeSha` = `b96c379cbff89cd302d9c6b022182c7625accca4`.
- Captured: 2026-12-16T18:08:23.821Z -> 2026-12-16T18:10:29.396Z; preview http://127.0.0.1:57594.
- Scenarios 15 pass / 0 fail; monitor POSTs 7; exceptions 0; console errors 0; API failures 0; duplicate screenshot frames 1.
- `appsWebStatusAtCapture` [] - the tree was clean when the browser started, so this artifact credits the commit that produced the served bundle.
- Screenshots: 12 files, [object Object] digests.

## Authority

- dialogBox: docs/reference/help/engineering-v26/pages.txt:33364-33375 (printed p.103 of 187)
- procedure: docs/reference/help/engineering-v26/pages.txt:16862-16880 (printed pp.46-47 of 61)
- disabledNote: docs/reference/help/engineering-v26/pages.txt:16889-16890

## What the browser proved, scenario by scenario

- **(1) the served bundle carries the command and the window opens onto a register read of its own** - buttons[monitor,reload]; source=0 active and 0 disabled thresholds in the open project.; route=rail
- **(2) Help's five control names are painted, with exactly the two window choices** - choices=[{"value":"original","label":"Use original threshold monitor windows","checked":true,"disabled":false},{"value":"new"...; dates=[{"marker":"from","name":"monitorThresholdFromDate","label":"From Date","value":"","disabled":true},{"marker":"to","n...; monitorLabel=Monitor
- **(3) Help's first choice is the default, and its date pair is empty and disabled** - dates=[{"marker":"from","name":"monitorThresholdFromDate","label":"From Date","value":"","disabled":true},{"marker":"to","n...
- **(4) an empty register is reported as nothing monitored, not as a pass** - tally=0 monitored, 0 refused, 0 disabled and not monitored.; outcomeEmpty=Nothing was monitored. No active threshold was found in the register.
- **(5) three fixtures reach the register, and Reload counts them the way the store does** - source=2 active and 1 disabled thresholds in the open project.; created=[{"id":"E2E-MT-20261216180735-A","status":200},{"id":"E2E-MT-20261216180735-B","status":200},{"id":"E2E-MT-2026121618...; active=2; inactive=1
- **(6) clicking the new-window radio enables the pair where it is clicked, with no submit** - dates=[{"marker":"from","name":"monitorThresholdFromDate","label":"From Date","value":"","disabled":false},{"marker":"to","...
- **(7) a new window with no dates is refused before any write leaves the page** - error=MT_FROM_REQUIRED; posts=0
- **(8) a reversed window is refused and the register is untouched** - error=MT_WINDOW_ORDER; runsBefore={"E2E-MT-20261216180735-A":0,"E2E-MT-20261216180735-B":0,"E2E-MT-20261216180735-OFF":0}
- **(9) a valid window posts one monitor per active threshold and names the disabled row** - tally=2 monitored, 0 refused, 1 disabled and not monitored.; posts=["/api/projects/preview-rps-01/thresholds/E2E-MT-20261216180735-A/monitor","/api/projects/preview-rps-01/thresholds/E...; windowNote=Window run: 2026-03-02 to 2026-03-10.; before={"E2E-MT-20261216180735-A":0,"E2E-MT-20261216180735-B":0,"E2E-MT-20261216180735-OFF":0}; after={"E2E-MT-20261216180735-A":1,"E2E-MT-20261216180735-B":1,"E2E-MT-20261216180735-OFF":0}
- **(10) the original choice monitors again and stops claiming a window** - tally=2 monitored, 0 refused, 1 disabled and not monitored.; windowNote=Original threshold monitor windows.; after={"E2E-MT-20261216180735-A":2,"E2E-MT-20261216180735-B":2,"E2E-MT-20261216180735-OFF":0}
- **(11) the draft is the dialog's own state: close/reopen keeps it, switching clears it** - reopenedChoice=new; reopenedDates=[{"marker":"from","name":"monitorThresholdFromDate","label":"From Date","value":"2026-04-01","disabled":false},{"mark...
- **(12) a row created outside the window appears only after Reload** - before={"active":2,"disabled":1}; after={"active":3,"disabled":1}
- **(13) a failed read leaves nothing countable and disables Monitor, while the batch that ran survives** - errorCleared=true; offlineConsoleLines=0; tallyHeld=2 monitored, 0 refused, 1 disabled and not monitored.
- **(14) the same flow under Persian runs the same batch** - posts=3; labels=["از پنجره‌های پایش اصلی آستانه‌ها استفاده کن","از پنجرهٔ پایش جدید آستانه‌ها استفاده کن"]; echoed=پنجرهٔ اجرا: از 2026-05-01 تا 2026-05-31.
- **(15) the fixtures are removed, and the run wrote only what a monitor batch writes** - removed=4 recorded; remaining=0; mutating=16; monitorPosts=7; otherWrites=9 recorded

## Writes this run caused

- monitor POSTs recorded: 7; distinct thresholds: 3.
  - `/api/projects/preview-rps-01/thresholds/E2E-MT-20261216180735-A/monitor` body "{}"
  - `/api/projects/preview-rps-01/thresholds/E2E-MT-20261216180735-B/monitor` body "{}"
  - `/api/projects/preview-rps-01/thresholds/E2E-MT-20261216180735-A/monitor` body "{}"
  - `/api/projects/preview-rps-01/thresholds/E2E-MT-20261216180735-B/monitor` body "{}"
  - `/api/projects/preview-rps-01/thresholds/E2E-MT-20261216180735-A/monitor` body "{}"
  - `/api/projects/preview-rps-01/thresholds/E2E-MT-20261216180735-B/monitor` body "{}"
  - `/api/projects/preview-rps-01/thresholds/E2E-MT-20261216180735-C/monitor` body "{}"
- per-scenario `mutating` fields sum to 16 - the run wrote only what a monitor batch writes.

## Fixtures and ceilings

- fixtures: E2E-MT-20261216180735-A (active), E2E-MT-20261216180735-B (active), E2E-MT-20261216180735-OFF (inactive), E2E-MT-20261216180735-C (active)
- ceiling `window-not-carried`: the monitor contract takes no date arguments, so the dates describe this batch rather than a server-side range
- ceiling `disabled-threshold-refused`: threshold_application.py:246-247 raises THRESHOLD_INACTIVE, so disabled rows are counted and not posted - DOCUMENTED DIVERGENCE from Help's "all thresholds"

## Carry and gate

- Served-tree identity: `apps/web` = `049aa634abb705000f4d4d20a53775eeade8e738` on the witnessed head `b96c379cb` and `049aa634abb705000f4d4d20a53775eeade8e738` on the gate head `19477d507` - identical, so this artifact describes the tree that was gated.
- Landed main `d5717a9fd` carries `apps/web` = `049aa634abb705000f4d4d20a53775eeade8e738` - identical to the witnessed tree, so no second browser run is owed.
- `test (3.11)`: 9669 passed, 25 skipped, 0 failed in 822.95s (CI run 49932219972)
- `test (3.12)`: 9669 passed, 25 skipped, 0 failed in 721.51s (CI run 49932219972)
- `test (3.13)`: 9669 passed, 25 skipped, 0 failed in 632.86s (CI run 49932219972)
- `web`: 2412 + 16 + 3 = 2431 tests, 2431 pass, 0 fail (CI run 49932220093)
- The local pytest leg through the detached watcher produced no verdict (0-byte log, no `.done` marker); recorded as `no-verdict`, and the branch adds 0 `.py` files, so the suite evidence above is the repository's own CI on this tree.

## Status

Register row `monitor-thresholds-v26` is recorded **PARTIAL**, not VERIFIED: the bulk fan-out is real and
measured above, but the ceiling `window-not-carried` holds - Help's From/To window cannot reach the engine,
so the dialog states that limit instead of claiming a server-side range.

