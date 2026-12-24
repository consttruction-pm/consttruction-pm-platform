# HS-018 — F-CITATION-COVERAGE: the register's non-CI citations get pointed at files that exist

Witnessed offline 2026-12-24. Nothing in this unit launches a browser and nothing re-runs a suite: the question is not
whether a VERIFIED row is true but whether a reader can follow its evidence. The witness for the claim "this citation
resolves" is `git ls-files`, and the witness for the instrument is `--control` on the gate.

## 1. The finding, measured

`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` is 136 rows. HS-016's gate judges the 86 that cite an Actions run. The
other 50 rest on prose. Read against the index (`register-evidence-resolve.mjs`, propose mode, before the pass):

```
rows 136 kinds {"relocatable":25,"phrase-only":24,"ci":86,"dir-only":1} relocatable_rows 25 unresolvable 0 ambiguous 0
```

So of the 50 non-CI rows: 25 name a file, **0 of the 25 resolve as written**, 1 cites a tracked directory and resolves,
24 name nothing at all. `activities-v26-scenarios` says `logs/localewave13-activities-v26-scenarios.log`; the tracked
file is `docs/qa/tools/v26-help-parity-audit/logs/localewave13-activities-v26-scenarios.log`. Resolved by basename
against the index, the 26 relocated mentions land on 23 files under that tool's `logs/` directory, one inside each of
`docs/workspace/evidence/activity-shortcuts-v26-2026-12-15/` and `docs/workspace/evidence/monitor-thresholds-v26-2026-12-16/`,
and one on `docs/reference/help/engineering-v26/pages.txt`. None is missing or untracked.

That distinction is the whole unit. A fabricated citation is a lie; a citation written relative to a directory no row
names is a dead link. CB-42's drift census left the same shape of hole in the harness assertions — the book saying
something true in a form that cannot be checked — and HS-016 measured it for CI rows. This is its twin for the prose
half, and it is cheaper: 25 string rewrites, no re-witnessing.

## 2. Claims, sources, witnesses

| claim in this unit | source | witness |
| --- | --- | --- |
| 25 non-CI rows name a file that does not resolve from the repo root | `register-evidence-resolve.mjs` propose mode, pre-pass stdout above | reproduced by `test_the_resolver_never_touches_a_verdict_column`, which re-plants one relocation on a temp copy |
| none of the 25 was fabricated | same pass, `unresolvable 0 ambiguous 0`; basename→index map | `git ls-files`, plus the post-apply loop in the same test |
| the pass changes no verdict | `git diff --stat` on the register: 25 insertions, 25 deletions | column audit: cells moved per column = `{note: 25}`; verdict columns touched = none; the tool also refuses at write time |
| the pass is idempotent | re-run propose after apply: `relocatable_rows 0 ... PROPOSED only - 0 rows would change` | `test_the_resolver_never_touches_a_verdict_column`, second pass assertion |
| 24 rows name nothing, and that class is now pinned | `register-evidence-kinds.json` (`captured_at` 2026-12-24T03:00:13.954Z, `phrase_only_specs` 24) | `test_the_phrase_only_class_is_pinned_as_a_set_not_a_count` |
| every new claim can refuse | `register-run-claims.mjs --control` → `ok True claims 14 unguarded [] unfixed []` | `test_register_gate_can_fail_every_claim_it_makes` |

## 3. The resolver, and the two rules that let generic names resolve

`register-evidence-resolve.mjs` judges each row into `ci / resolvable / relocatable / unresolvable / ambiguous /
dir-only / phrase-only / no-citation`, and rewrites a bare mention to its tracked path — in `evidence_source`, `note`
and `first_failure` only. `status`, `passed`, `failed`, `scenarios`, `isolated` and `root_cause` are refused at write
time by a `FORBIDDEN` loop that exits 1 rather than trusting the caller's intent.

Two rows would otherwise have been reported ambiguous, and the honest reading is not "give up":

- *cited directory*: `activity-shortcuts-v26` names `docs/workspace/evidence/activity-shortcuts-v26-2026-12-15` in one
  column and `summary.md` in another. 53 tracked files are called `summary.md`. One candidate inside the directory the
  row itself cites resolves; two, or none, stays a genuine ambiguity.
- *named help book*: `monitor-thresholds-v26` cites `pages.txt:33364-33375`. Six tracked files are called `pages.txt`,
  one per help book, and the row already names its authority. A candidate whose parent directory is named in the row is
  the row's meaning.

Four mentions needed a rule; the pass reports them as `SCOPED` so a reader can see which resolutions are direct and
which were inferred, and only from the row's own text. The rewrite uses a lookbehind so it never doubles a prefix that
is already correct — that is what makes re-running it a no-op instead of a corruption.

## 4. What landed in the register

25 `note` cells. `logs/<wave>-<spec>.log` became its tracked path; a bare `pages.txt` became
`docs/reference/help/engineering-v26/pages.txt`. No status, count or `root_cause` cell moved, and every rewritten path
is index-verified by the tool itself before it writes. 24 rows were deliberately left naming nothing: back-filling them
with a plausible path would manufacture the evidence HS-018 exists to require.

Re-run on main's tip after HS-017 landed (#2793), where the register is 138 rows:

```
rows 138 kinds {"resolvable":25,"phrase-only":24,"ci":88,"dir-only":1} relocatable_rows 0 unresolvable 0 ambiguous 0 phrase_only 24
```

The 25 rows needing relocation are the same 25, and the two rows other lines added are both CI rows — so the pinned
class did not grow, and the baseline file was regenerated from this state rather than carried over. That is the pass the
`--check` census above was read from.

## 5. The gate family

`register-run-claims.mjs` now carries 14 claims; the 5 new ones are `evidence-citation-unresolvable`,
`evidence-citation-ambiguous`, `evidence-phrase-only-grew`, `evidence-baseline-stale`, `evidence-baseline-missing`. A
row whose `evidence_source` is the Actions phrase is owned by the CI half and skipped by the evidence half, so the two
instruments never double-book one row. `--check` prints the census next to the CI summary:

```
14 claims, 0 rows refusing
evidence 50 non-CI rows, 0 relocate, 25 resolve as written, 1 cite a directory, 24 phrase-only against a baseline of 24, 0 unresolvable, 0 ambiguous
```

The baseline file is read through the index (`git ls-files`), so an untracked baseline reports
`evidence-baseline-missing` and the gate fails closed rather than judging against nothing.

One flag-parsing defect surfaced while HS-017 was landing: `arg()` matched only the space form, so
`register-run-claims.mjs --fetch=<path>` read as "no mode given" and silently ran `--check` — exit 1 with a
`primary-run-missing` census that looked like the register refusing when the tool had simply ignored its own argument.
`arg` now accepts `--name=<value>` as well, and `test_both_flag_spellings_run_the_mode_they_name` pins that both
spellings produce the same verdict.

## 5b. The ratchet refused its own pass

The first run of `tests/test_register_evidence_citations.py` failed two tests, and both failures were the instrument
teaching itself rather than the code being wrong.

`test_the_resolver_never_touches_a_verdict_column` asserted the landed register still had relocatable citations. It no
longer does — the pass this same commit ships is what fixed them. The test now plants one relocation back into a temp
copy, so it proves the guard on every future commit instead of describing one historical state.

`test_a_phrase_only_row_leaves_the_class_only_by_naming_a_tracked_target` read the stronger way. Giving a pinned
phrase-only row a real tracked log dropped the class to 23 against a baseline of 24, and the gate stayed silent —
because the rule was written as "refuse growth, refuse a swap", and a shrink left a committed baseline that no longer
described the register. That is not a benign staleness: a stale-high floor permits the class to refill to 24 with
nobody re-reading it, which is the ratchet quietly reverting itself. `evidenceCensus` now compares both directions, so
lowering the number is legal but must be recorded — the two-line baseline edit is justified by the register itself, and
the refusal message says so.

## 6. What the 24 still owe

`activity-add-edit-v26, activity-grid-keyboard-v26, activity-relationships-v26, activity-scale-v26, activity-usage-v26,
backup-v26, budget-v26, calendars-jalali-v26, calendars-usage-v26, field-chooser-v26, gantt-calendar-exceptions-v26,
issues-v26, layout-trace-v26, project-details-v26, project-status-v26, project-tabs-v26, register-context-menus-v26,
relationships-v26, reports-v26, risks-v26, roles-v26, tracking-v26, workspace-canonical-v26,
workspace-visual-acceptance-v26` — 17 rows whose verb is `isolated-log`, 6 `artifact-json`, 1 `batch-log`. Two of them
(`activity-relationships-v26`, still PARTIAL with its reason only in prose, and `workspace-visual-acceptance-v26`) are
already queued for re-witnessing; each one that comes back naming its artifact drops the baseline by one. Going forward
the four phrases are still in use, so the instrument binds new bookings and not merely the past ones: a new row that
says `isolated-log` without a target trips `evidence-phrase-only-grew` on the spot.
