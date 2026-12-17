# CB-39 plan - Monitor Thresholds dialog (planning only, measured 503313d7b, re-measured on the merged head dc88c495e, 2026-12-16)

Nothing here is implemented. The unit is queued behind the CB-37 witness because both need the same memory
window, and per the owner's ruling of 2026-12-16 the register's MATCH for `tools.monitor-thresholds` is not
confirmed. This file lives in the session directory; the repository is untouched.

**Provenance of the numbers below.** The plan was written against `503313d7b`; rule 2 then merged `origin/main`,
and that tree is the one CB-39 will be implemented on, so every `file:line` token here was re-located mechanically
(`cb37-prose-pin-check.mjs` with `CB37_PRE=503313d7b`, log `cb37-prose-pin-cb39-apply.log`): 31 pins, 19 moved, 12
already true, 0 unresolved, and the applied result re-proved from the two git blobs
(`VERIFY relocated=19 text_equal=19 mismatch=0 blank=0 doc_state_off=0 controls=19/19 unchanged_red=0`). That checker
counts every citation in the document, so its total moves as this file is edited: 31 slots at the apply moment, 32
once the provenance paragraph quoted a relocated line of its own, and 36 after §2's window-target census and §6's gate
list were written. The citation measure this plan stands on is therefore `cb39-plan-cites.mjs`
(`PLAN_CITES ok red=0 A=22 B=3 C=11 planted_controls=3`), which grades each of those 36 by *how* it is proved instead
of by one aggregate count. The relocation-mode rescan was re-run after these edits and disagreed, because it assumes
every citation predates the merge; its output is kept aside as `cb39-plan-rescan-superseded-36slot.log` rather than
quoted as a pass. One pin
(`apps/web/src/main.ts:5348`, was 5269) needed the narrow-window rule because main edited the line *above* the
anchor, so the five-line context exists nowhere in the merged tree while the anchor and its successor are
byte-identical; the fallback only accepts a unique match. The counts the plan quotes were then re-measured rather
than re-pinned (`cb39-census-merged.mjs` → `cb39-census-merged.log`): `DesktopDialogName` is 22 names on both trees
with nothing added or removed and `monitor-thresholds` absent, the rail registry is 125 distinct `cmd("...")` on
both trees and names this id 0 times, `tools.*` menu rows are 21 on both trees, `apps/web/src/main.ts` names the id
0 times, the rails coverage test 0 times, and no `apps/web/e2e` harness names it. In short: the merge moved lines,
it did not move the facts this plan rests on.

## 1. What Help actually requires

- apps/web/src/workspace-desktop-shell.ts:1644 renders the row, and its access key is apps/web/src/workspace-desktop-shell.ts:944 (printed p.16 of 93 lists the letter, printed p.42 of 93 the toolbar row).
- Procedure, printed p.46 of 61: 1. Choose Tools, Monitor Thresholds. 2. To monitor the thresholds using their original monitor timeframe, choose Use Original Threshold Monitor Windows. To specify a new monitor timeframe, choose Use New Threshold Monitor Window, then, in the From Date and To Date fields, click
- Dialog reference, printed p.103 of 187, which names five controls verbatim:
  - L33366: Use original threshold monitor windows: Choose to monitor all thresholds with their original
  - L33368: Use new threshold monitor window: Choose to specify a new time window to monitor all
  - L33372: From Date: To specify a start date for the new monitor time window, click .
  - L33374: To Date: To specify a finish date for the new monitor time window, click .
  - L33375: Monitor: Monitors all thresholds according to the options you specify.

So the Help surface is a dialog with a two-way choice (original monitor windows versus one new window), a
From Date picker, a To Date picker, and a Monitor action - and it operates on *all of the open project's
thresholds at once*, i.e. project-scoped bulk monitoring, not the per-threshold monitor that exists today.

Verbatim from the corpus on `dc88c495e` (`cb39-help-verbatim.mjs`; the quoted rows are re-proved as text-on-line
by `cb39-help-gates.mjs` → `HELP_GATES ok=7/7 red=0`, footer `Page 103 of 187` located at L33380). Two
consequences the implementation must carry: every row wraps onto a second line, so an acceptance string has to
be the joined pair rather than the single `L…` line the plan cites above; and the extraction drops the inline
picker glyph, which is why L33372 and L33374 read `click .` with a gap — Help describes clicking something in the
From Date / To Date fields, so a bare text input that no click can open does not satisfy the row.
```text
L33364  Monitor Thresholds dialog box
L33365  Use the Monitor Thresholds dialog box to monitor all of the open project's thresholds at once.
L33366  Use original threshold monitor windows: Choose to monitor all thresholds with their original
L33367  monitor time windows.
L33368  Use new threshold monitor window: Choose to specify a new time window to monitor all
L33369  thresholds. To select a new time window to monitor, click in the From Date and To Date
L33370  fields, then click Monitor.
L33371  
L33372  From Date: To specify a start date for the new monitor time window, click .
L33373  
L33374  To Date: To specify a finish date for the new monitor time window, click .
L33375  Monitor: Monitors all thresholds according to the options you specify.
```

**Acceptance strings, generated rather than transcribed.** `cb39-help-rows.mjs` reads this block off the corpus blob
on the measured head and writes `cb39-help-rows.json`: 5 rows, 2 of them wrapped across extra lines, and 3 carrying a
dropped-glyph gap (runs of 7, 12 and 9 spaces). `cb39-help-rows-verify.mjs` re-derives every joined sentence from the
cited line range independently and plants five falsifications - the first line taken as the whole row, the range
shifted by one line, a marker appended blindly, a gap-collapsed range, and a gap count not read from the blob - and
comes back `HELP_ROWS ok red=0 rows=5 wrapped=2 gap_rows=3 planted_controls=5`. Consequence for the unit's witness:
assert the joined strings, never the leading line alone, and treat each gap as a control that must be clickable.

## 2. What CUBI has on the measured head

- The row is a window switch only: apps/web/src/workspace-desktop-shell.ts:1644 sets `window: "thresholds"`, the same target as
  apps/web/src/workspace-desktop-shell.ts:1501, reached through apps/web/src/main.ts:3703; the Thresholds page itself mounts at
  apps/web/src/main.ts:7020 from workspace-thresholds.js, whose API base is apps/web/src/workspace-thresholds.ts:169.
- Four rows still open that window and only one of them is CB-39's: the literal target appears at
  apps/web/src/workspace-desktop-shell.ts:1501 (`project.thresholds`), apps/web/src/workspace-desktop-shell.ts:1644
  (`tools.monitor-thresholds`) and apps/web/src/workspace-desktop-shell.ts:1834 (`toolbar.thresholds-window`), and the
  rail points at the same window through `win("thresholds")` at apps/web/src/workspace-toolbar-registry.ts:227.
  Measured on the merged head (`cb37-windows-audit.mjs`), `tools.monitor-thresholds` is bound as a command zero times in
  the shell, the registry and main, while the eight windows the CB-37 harness censuses are each bound once or more
  (menu-only 2, rail-only 1, both 5). So layer 1 is one row plus its test, not a sweep: the other three openers are
  correct as window targets, which is how Help lists them.
- The registry defines 125 `cmd("...")` rail commands and names `tools.monitor-thresholds`
  zero times, and `apps/web/src/main.ts` names the id 0 times, so there is no dispatch case
  to witness - only a window to activate.
- Backend: `POST /api/projects/{pid}/thresholds/{tid}/monitor` is per threshold (src/construction_pm/http/project_lifecycle_routes.py:6183 ->
  src/construction_pm/threshold_api.py:196 -> src/construction_pm/threshold_application.py:230). Its arguments are tenant, project, project revision,
  threshold id, context, actor, occurred_at - **no date window**. The observed value is point-in-time:
  src/construction_pm/threshold_application.py:250 calls src/construction_pm/threshold_metrics.py:32, whose parameters are tenant, project, revision,
  `parameter`, `currency`.
- Data model: the persisted `Threshold` record carries tenant_id, project_id, threshold_id, name, monitoring_subject, parameter, currency, lower_threshold, upper_threshold, warning_level, issue_level, responsible_manager, status. There is no stored
  monitor window, so *'their original monitor timeframe' has no representation in CUBI today*.
- Authorization exists but is unused by the web shell: src/construction_pm/security_privileges.py:783 with the description "Run the threshold monitor for a project." (src/construction_pm/security_privileges.py:787).
- Evidence gap that this plan is built on, measured on this head: apps/web/src=3, apps/web/e2e=0, docs/qa=8 files mention the
  id - the source files are workspace-command-icons.ts=1, workspace-desktop-shell.test.ts=1, workspace-desktop-shell.ts=2, and no `apps/web/e2e` harness names it at
  all, which matches the CB-15 census reading of 0/126 for this command.

## 3. Where the work actually sits

The dialog is not one layer, and the split decides the queue:

1. **Shell/dialog (line 5's own scope).** Six measured insertion points, each with an in-tree precedent:
   - the `DesktopDialogName` union (apps/web/src/workspace-desktop-shell.ts:2696, 22 names, terminating at apps/web/src/workspace-desktop-shell.ts:2718) gains `monitor-thresholds`;
   - the menu row at apps/web/src/workspace-desktop-shell.ts:1644 swaps `window` for `command`, the shape already used by apps/web/src/workspace-desktop-shell.ts:1592 (`command: "tools.run-schedule"`);
   - no new switch case is needed: apps/web/src/main.ts:3097 routes any `dialog.`-prefixed command to
     `openDesktopDialog`, and the click path that reaches it is measured - apps/web/src/workspace-desktop-shell.ts:3067 hands the row
     to apps/web/src/main.ts:5348. apps/web/src/main.ts:3913 is the hand-written case only non-dialog rows need;
   - apps/web/src/workspace-desktop-shell.ts:2947 returns silently unless the host already renders the node, so
     `workspace-dialogs.ts` must add the body next to apps/web/src/workspace-dialogs.ts:3594;
   - the access-key map keeps apps/web/src/workspace-desktop-shell.ts:944 unchanged, and a command-help entry follows apps/web/src/workspace-command-help.ts:123.
   - the rail row belongs in apps/web/src/workspace-toolbar-registry.ts, which defines 125 `cmd("...")` commands and names this
     id 0 times; its coverage test apps/web/src/workspace-toolbar-rails.test.ts names it 0 times, so a witness for the rail
     path needs both, while apps/web/src/workspace-desktop-shell.test.ts:1578 is the menu path.
   The test that currently locks the old contract is apps/web/src/workspace-desktop-shell.test.ts:1578, which asserts this id's
   `window` equals `thresholds`; per the atomic-step rule that assertion moves in the same commit as the row.
2. **Monitor-window contract (backend, not line 5's declared scope).** `monitor` must accept an optional
   `from_date` / `to_date`, validate the ISO shape and the ordering, and record the window on the run.
   Precedents measured in this tree: the ISO guard at apps/web/src/p6-capacity-api.ts:287 and the ordering rule at
   apps/web/src/p6-capacity-api.ts:298; the date-pair control precedent is apps/web/src/schedule-cycle.ts:1178 plus the
   from/to inputs in `apps/web/src/p6-capacity-panel.ts`.
3. **Period-scoped metrics (backend, largest unknown).** For the window to *mean* anything, `observe` must be
   able to answer 'the value of this parameter over this range'. Today it answers 'the value now', and the
   `Threshold` record has no window to fall back on. This is the only part with no existing contract to copy.

## 4. Options, with what each one can honestly claim

- **A - full parity (layers 1+2+3).** Delivers Help's behaviour, and the row may then read MATCH with a
  witness. Cost: a schema decision, an API contract change, per-parameter window semantics, plus the dialog.
  Risk: it needs the backend owner's line, and rule 6 forbids line 5 quietly rewriting `src/construction_pm`.
- **B - the dialog first (layer 1 + the window carried through 2 for the run record only).** Every control
  Help names exists and is witnessed, the monitor runs store the chosen window, but the observed metric stays
  point-in-time. Verdict ceiling: **PARTIAL**, with the Help paragraph cited as the reason. This is exactly
  what the owner predicted ('the present implementation is a partial match'), and it is line-5 work that can
  start the moment the CB-37 window is closed.
- **C - DOCUMENTED DIVERGENCE only.** Keep the window switch, cite p.46 of 61 and p.103 of 187, change nothing.
  Cheapest, and it contradicts the owner's recommendation, so it is listed for completeness, not proposed.

Recommended sequence: **B now, then A as its own backend unit** - B never leaves the row claiming more than
it proves (the verdict moves from an unconfirmed MATCH to PARTIAL with a witness), and it turns layer 3 into a
costed backend request instead of a guess.

## 5. What B would have to carry as evidence

- Unit: dialog parse/read of the two radio states, From/To validation (ISO shape, `to >= from`, and the
  disabled pair while the original-windows choice is active), and the bulk fan-out over the project's active
  thresholds with the inactive ones refused (the service raises on inactive thresholds).
- Witness (browser, RAM-gated): press the menu row, assert the dialog opens with the two choices and two date
  fields; switch to the new window and assert the pickers become usable; run with the original windows and
  assert one monitor request per active threshold; run with a window and assert the window reaches the request;
  assert the closed-then-reopened state carries no stale result, which is the CB-37 class this row belongs to.
- Registers: the command register row CB-15 measured as missing (one of the 6 drift ids with no harness), a
  `toolbar-verdicts.tsv` line citing the two Help pages, and the E2E suite-status row. Per the owner's order,
  none of these move on planning - only on a measured result.

## 6. Verification of this plan

- HEAD `dc88c495eac9e13675ad23688253520882f93fde` (the merged CB-37 witness head, so the anchors match the tree the
  witness runs on). The plan was written on `503313d7b` and re-located mechanically; see the provenance paragraph.
- Citation strength is measured, not claimed: `cb39-plan-cites.mjs` splits this document's 36 `file:line` citations
  into A=22 carried by the anchor table below (token on the exact line, once in the file, tied to the plan text), B=3
  span-confirmed against the blob in that same run, and C=11 reference-only - file present, line in range, line not
  blank - which it states as the weak claim it is (`PLAN_CITES ok red=0 broken=0`, three differential plantings: a
  shifted line moves a B row to C, a renamed file is reported broken, a deleted citation lowers the count). The split
  exists because the relocation checker's head mode was caught being weak: pointed at a line 1 774 rows away it still
  reported every citation as ok, so `PROSE_PINS ok` in that mode proves a file exists, not that a token sits on a line.
  Help text is re-read from `pages.txt` and its page comes from the enclosing `Page N of M` footer, never from the
  register index.
- Quote gates: 7 Help control lines plus the footer proved at their exact corpus positions (`HELP_GATES ok=7/7
  red=0 footer=true`), the row joins and glyph gaps proved by `cb39-help-rows-verify.mjs` (`HELP_ROWS ok red=0
  planted_controls=5`), and the 16 §3 insertion/precedent anchors proved located-and-unique by
  `cb39-anchors-verify.mjs` (`ANCHORS ok red=0 anchors=16 unique=16 in_plan=16 planted_controls=5`). Each anchor token
  is spelled out in that instrument: a token derived from the cited line matches it by construction, and the planted
  control measures that 4 of the 5 words this gate used to derive recur between 2 and 39 times in their own file.
- Same instrument re-measures the shapes §3 relies on rather than repeating them: the `DesktopDialogName` union runs
  L2696-L2718 as 23 lines carrying 22 quoted names, the rail registry is 522 lines with 125 `cmd("...")` and names
  this id 0 times, and the command-help catalogue runs 280 lines and names the id 0 times too - so the new row there is
  an addition beside the cited neighbour, not an edit of an existing entry.
- Two gate-free pre-flight instruments written for the CB-37 witness also bound what CB-39's own witness may assert,
  both green on this head. `cb37-windows-audit.mjs` (`WINDOWS ok red=0 entries=8 union=22 planted_controls=5`) parses
  the harness's window list with a real function evaluation and proves each command is *bound* rather than merely
  mentioned - menu row, rail `run("...")`, or hand-written case - since `openWindow` clicks an element carrying
  `data-desktop-command`; the control row is CB-39's own id, which binds nothing today and appears only as a window
  target three times. `cb37-markers-audit.mjs` (`MARKERS ok red=0 queried=45 src_attrs=2006 busy_notes=9
  planted_controls=4`) intersects the 45 DOM attributes the probe counts against the 2 006 attributes the client tree
  emits, so a selector the merged code no longer draws is caught here instead of inside a RAM window.
- The document's own hygiene is measured, by two instruments written for this round.
  `cb39-plan-verbatim-fidelity.mjs` compares every corpus-labelled row inside the fenced block of §1 to the same row of
  `cb39-help-verbatim.txt` byte-for-byte: `HELP_QUOTES ok red=0 rows=12 planted_controls=2`. That is what licenses the
  narrow exemption below, because the two corpus-blank rows the generator emits as a label plus two spaces (L33371 and
  L33373) are quoted Help text, not authoring drift - stripping their trailing spaces would make the plan disagree with
  its own artifact. `cb39-plan-prose-scan.mjs` then checks literal backslash escapes, CJK and fullwidth codepoints,
  U+06C0, Arabic-Indic digits, invisible width characters, tab indents, trailing whitespace outside fences, list items
  that interrupt a column-0 paragraph, citation roots and fence balance:
  `PROSE_SCAN ok red=0 citations=36 planted_controls=7 ascii_source=true`. Its first run printed two reds that were the
  scanner's bugs rather than the document's, so both rules were re-scoped: 17 of 17 list flags were items following the
  *indented continuation* of the previous item, which CommonMark allows (the rule is that a list cannot interrupt a
  column-0 paragraph), and the U+06C0 class had been typed as a character and landed as U+0700 - a checker blind to the
  codepoint it claimed to test. Classes are therefore built from codepoints and self-tested against a probe character,
  and every plant is anchored on a line read back out of this file: three plants in the first draft targeted headings
  that do not exist here, `replace` handed back the input unchanged, and unless the instrument also asserts that the
  planted text differs from the original, those controls pass while proving nothing.

