# TOOLS-007 — Tools ▸ Visualizer: closed as a product-boundary refusal, not a build

Branch `docs/line3-pct001-records-and-tools007-close`, measured on `75092c80a` (the PCT-001 squash
that landed PR #2574). This unit changes one status cell and adds one change-log row in
`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`. No product code, no
migration, no route, no test, and no coverage-ledger row moves.

## Help basis

G57535-02 (Engineering), Ch. 11: `P6 Visualizer` → `P6 Visualizer overview` → `Launching P6 Visualizer
from P6 Professional`, chapter pages 3–4 of 31 = register pages 426–427; the contents block is at
`docs/reference/help/engineering-v26/pages.txt:956-958`. The printed procedure is a single sentence:

```
23152: To launch P6 Visualizer, click Tools, Visualizer.
```

The overview states the product boundary in the same chapter (`pages.txt:23121-23127`): "Visualizer can
be launched as a standalone application that can connect to P6 Professional and P6 EPPM databases. You
can also open Visualizer from P6 Professional by selecting Tools, Visualizer. To access Visualizer, you
need to have Visualizer module access. Project data is not sent from P6 Professional to Visualizer." The
toolbar and button tables name the same command (`pages.txt:3823` "Visualizer — Opens the Primavera P6 …
Activities / Tools Toolbar", `:3914` "Schedule Comparison — Launches Visualizer.", `:5706` the button row
whose path column reads "Tools > Visualizer"). Nothing in the chapter describes a P6-side Visualizer
*window* — the target surface lives in the separate Visualizer help, which is why `visualizer-help-v26`
is named as the governing document in the cell this unit replaces.

## What the tree already said, before this row moved

Four artifacts had already ruled on this surface, and they agreed except for line 118:

- `docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs:233` classifies every
  `/visualizer/` topic `OTHER_PRODUCT` — "P6 Visualizer is a separate Oracle reporting application
  installed alongside P6; no Engineering surface drives it". That is why the three Ch. 11 topics already
  land as `OUT_OF_SCOPE` rows at `help-coverage-matrix.tsv:779-781` (printed pages 426/426/427).
- The builder's exclusion accounting (`:361-374`) counts the rows each rule claims and throws unless the
  total equals `counts.OUT_OF_SCOPE`, so a verdict row for these topics is not merely unhelpful — it
  breaks `--check`. No verdict row was added and none may be.
- Owner decision D-50, `docs/qa/CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md:470`: "Visualizer
  stays out of `MODULES` **by decision, not by omission**", applied in row 23 of that closure (`:167`),
  which keeps PARTIAL precisely because of it.
- The Line 3 reconcile audit already reached the same conclusion:
  `docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/ledger-reconcile-audit.md:285` — "TOOLS-007
  should not be built as written. D-50 refuses it".
- `src/construction_pm/p6_code_reference.py:735-744` `VIZ-001` carries `coverage=INVENTORY_REQUIRED`,
  `regression_tests=()`, and `product_context="P6 Visualizer is a separate companion product; treat this
  as an equivalent CUBI visualization capability"`.

## What CUBI has, and why none of it is a Visualizer

`visualizer_login` is an administrative preference and nothing more: the key at
`src/construction_pm/administration_persistence.py:1007`, its label at `:1015`, the client list at
`apps/web/src/workspace-administration.ts:2006` and its label at `:2026`. Help ties that flag to a
consent notice, not to a launch (`pages.txt:30020-30021` — "Visualizer login: Enables you to create a
consent notice a user must accept before they log into P6 Visualizer"), and the Admin Guide's module
access sentence is about login attempts (`pages.txt:25950-25951`).

The Tools menu has been administrator-defined since TOOLS-003
(`apps/web/src/workspace-external-applications.ts:20-23`: `EXTERNAL_APPLICATION_SCOPES`,
`RESERVED_ENTRY_NAMES`, `NO_OPEN_PROJECT_REASON`, `NOT_VISIBLE_REASON`), and the launch verb answers
`execution: "not_performed"` under owner decision D1 — "Help's <Application> is a workstation executable
and this deployment has no workstation". Wiring an entry named "Visualizer" through that path would
print a Tools-menu row that resolves an executable CUBI does not have and does nothing when clicked.
That is the fake parity D-50 exists to prevent, so it was not built.

## The gate hazard — handed over, deliberately not changed

The row asked for "its entitlement gate". `src/construction_pm/privilege_gates.py:992`
`evaluate_module_gate` cannot provide one for an unlisted module. After the platform-owner check
(`:1016`) and the no-profile-store check (`:1018`), `:1021-1022` answers

```python
if module_key not in stored:
    return GateDecision(True, "legacy-module-bridge", None)
```

so `evaluate_module_gate(module_key="visualizer", …)` **grants** entry rather than refusing it. The
default is intentional for accounts the Module Access tab has never touched (documented at `:1005-1010`),
and it is the reason a Visualizer gate built on that call would be a door, not a lock. `MODULES` stays
the two `ModuleDefinition`s `engineering` and `enterprise` — measured on this head,
`security_privileges.MODULE_KEYS == ('engineering', 'enterprise')` — and
`tests/test_role_architecture_guards_v26.py:437-495` pins behaviour around that list. Flipping the
unlisted-key default from grant to refuse is a security-behaviour change for every future module key,
which is an owner decision, not a side effect of closing a ledger row. **Reported here as a finding for
the owner; this unit changes no security behaviour.**

The owner decided it on the same day, and the answer was refuse: the write side of the same tab already
raises `MODULE_UNKNOWN` for a key outside `MODULE_KEYS` (`security_profiles.py:1590`, and Admin > Users
answers the same code at `user_directory.py:868` and `:1078`), so the read side granting entry was an
asymmetry rather than a policy. The fix travels as its own security unit — branch
`sec/line3-module-gate-unlisted-key`, gate reason `module-unknown`, platform-owner and the account-level
bridge untouched — and carries its own tests and evidence bundle. Nothing in this row's citations moves
with it: `:992`, `:1021-1022` are measured on `75092c80a`, the head this bundle describes.

## Merging main under this row (`d0c224691`, PR #2573)

The branch's first push conflicted with main at exactly the two places this unit writes: the section 1
TOOLS-007 row and the top of the section 2.1 change log. `d0c224691` re-scored six rows from a measured
sweep on `1a18a26e1` and, for line 118, pinned the same coordinate drift this bundle found
(`administration_persistence.py:987` → `:1007`, label `:1015`) while deliberately keeping the row MISSING
("not marked NOT_APPLICABLE either"). Both readings are kept: the status cell stays this unit's
`NOT_APPLICABLE` under D-50, and main's measurements were folded into it — the 35 server hits for
visualizer (all consent copy or the documentation catalogue, quoted rule at `:994`, entries at
`p6_code_reference.py:1362` and `scheduling-reference-catalog.generated.ts:1898`), the launch-verb sweep
returning 0 hits over `src` and `apps/web/src`, and the tools-menu sweep shape. One of main's numbers is
stale on the merged head and was re-measured rather than copied: the sweep finds **33** `id: "tools.`
rows in `workspace-desktop-shell.ts`, not 31, because PCT-001 added a Tools entrance between
`1a18a26e1` and `75092c80a`. The change log keeps main's six rows and this unit's row, newest first, with
a supersession sentence so a reader is not left with two opposite rulings on the same line.

Re-run on the merged tree: `ledger-verify-matrix.py` → `main_rows=105 main_shape_problems=0`,
`history_rows=142 history_shape_problems=0`,
`histogram=MISSING:2 NOT_APPLICABLE:4 SHELL_ONLY:1 VERIFIED:10 WIRED_READ:15 WIRED_WRITE:73`,
`open=91`, `VERDICT=GREEN`. The three audit instruments stay green (`--check`: 974 Help topics, 139
toolbar rows and 139 verdicts, 27 shortcut rows), and `tests/test_help_quote_pairing.py` +
`tests/test_permission_matrix_authority_v26.py` → 12 passed. The resolution touched no product file.

## Instruments

- `docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/ledger-verify-matrix.py`, escaped-pipe-aware,
  before: `main_rows=105 main_shape_problems=0 history_rows=134 history_shape_problems=0`,
  `histogram=MISSING:6 NOT_APPLICABLE:3 SHELL_ONLY:1 VERIFIED:10 WIRED_READ:14 WIRED_WRITE:71`,
  `open=92`, `VERDICT=GREEN` (measured on `42bae8a9c`, the PCT-001 records head).
  After this unit, on `75092c80a`: `main_rows=105 problems=0`, `history_rows=136 problems=0`,
  `histogram=MISSING:4 NOT_APPLICABLE:4 SHELL_ONLY:1 VERIFIED:10 WIRED_READ:14 WIRED_WRITE:72`,
  `open=91`, `VERDICT=GREEN`. The two-row difference in the histogram and the two added history rows
  between those readings include `febf5d6b1` (TOOLS-006 line 117 MISSING → WIRED_WRITE), which landed on
  main between them; this unit accounts for exactly one MISSING → NOT_APPLICABLE and one history row.
- The coverage ledger is untouched by design: `help-topic-verdicts.tsv` gains no Visualizer row, and
  `build-help-coverage-matrix.mjs --check` stays green on the unchanged inputs.

## A citation trap found while re-measuring this row

`pages.txt` is CRLF throughout *and* carries 815 form-feed (`0x0C`) bytes. Reading it with
`open(...).read().splitlines()` therefore reports 43904 "lines" where the file has 43090, because
`splitlines()` breaks on `\f` as well as `\n`. Line numbers derived that way are systematically too
high past the first page break — it moved `23152` to `23578`, `3823` to `3894`, `3914` to `3986` and
`5706` to `5807` in a draft of this note, and every one of those was wrong. The corpus citations in this
bundle are counted on `\n` (verified byte-wise: `open(path,'rb').read().split(b'\n')`), which matches
`grep -n`/`sed -n`, i.e. the convention the rest of the ledger uses. Code files are not affected:
`status_update.py` is pure LF and the `.py`/`.ts` files cited here are pure CRLF with no form feeds, so
their `splitlines()` numbers equal their `grep -n` numbers.

## What is not claimed

Nothing was built, launched or witnessed for Visualizer, and `NOT_APPLICABLE` is not a claim that CUBI
covers the surface — it records the owner's exclusion of a different product. `visualizer-help-v26`
remains the governing document for the target surface, and `VIZ-001` remains `INVENTORY_REQUIRED` for
whatever CUBI visualization capability is scheduled in its own unit.

## Landing (PR #2577, squash-merged as `36b760e1d`)

CI on head `23f02c7d9`: `test (3.11)`, `test (3.12)`, `test (3.13)` and all four `typecheck` legs
(`apps/web`, `apps/client-sync`, `apps/desktop`, `apps/mobile`) reported SUCCESS. The three Vercel legs
are the deployment rate limit on the account, not a verdict on this head (`…?upgradeToPro=build-rate-limit`),
which is the same external condition every recent line-3 PR has carried.

Landing proof: `git merge-tree --write-tree --name-only origin/main 23f02c7d9` exited 0 with tree
`f5b7a0a09ee7d5a1dc9c5d1691b05cdbb075c394` before the merge; after the squash merge,
`git rev-parse origin/main^{tree}` on `36b760e1d` is the same OID, so the tree that landed is the tree that
was predicted. The branch's second merge of main (`d0c224691`, PR #2573) and its conflicts are recorded in
the merging section above.

The finding this row handed over — the `legacy-module-bridge` grant for an unlisted key — was decided by the
owner in the meantime and closed in code on `sec/line3-module-gate-unlisted-key` (PR #2579, reason
`module-unknown`); see `docs/workspace/evidence/sec-line3-module-gate-unlisted-2026-12-19/README.md`.
