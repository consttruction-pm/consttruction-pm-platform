"""ADM-004n: PR body, filled from the measurements rather than from memory.

The body carries the same numbers the matrix row and the register row carry, so a reviewer reading only the PR sees
the measurement, and `rebook_facts.json` is the single source: every substitution below is a key that instrument
asserted against the walk artifact, the transcripts, or the tracked tree. A key that is missing raises here rather
than printing an empty cell into a PR description. Two figures live outside that table because their instruments
run later: the drift census comes from `drift_control.log` and the ledger buckets from `ledgercensus.log`, and both
are grabbed by pattern with an assert, so a body written before those gates ran fails here instead of quoting the
previous pass. The drift bullet has two shapes because the census has two results: a tree whose matrix is stale
gets the census of the staleness, and a tree whose drift the rebase settled gets the closed measurement, so the
body never prints "0 differing rows confined to the `audit_evidence` column" as if that were a finding.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

OUT = Path("D:/Temp/adm004n")
f = json.loads((OUT / "rebook_facts.json").read_text(encoding="utf-8"))
REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")

# `rebook_facts.json` records the gap as of the pass that wrote it, which a later header commit silently widens:
# the body has to say what the tracked tree actually carries between the booked head and HEAD, so it asks git.
_web = subprocess.run(["git", "diff", "--name-only", f["head"], "HEAD", "--", "apps/web/"],
                      cwd=REPO, capture_output=True, text=True).stdout.split()
_extra = sorted(set(_web) - set(f["web_gap"]))
assert not _extra or _extra == [p for p in _web if p.endswith(".mjs")], (f["web_gap"], _web)
f["web_gap"] = _web


def grab(name: str, pat: str, cast=str):
    text = (OUT / name).read_text(encoding="utf-8", errors="replace")
    m = re.search(pat, text, re.M)
    assert m, f"{name} does not print {pat}"
    return m.group(1) if cast is str else cast(m.group(1))


drift_rows = grab("drift_control.log", r"^rows that differ: (\d+)", int)
drift_total = grab("drift_control.log", r"header \+ (\d+) topic rows", int)
drift_groups = grab("drift_control.log", r"^differing rows belong to: (\d+) chapter/section groups", int)
drift_top = grab("drift_control.log", r"^largest group label: (.+?) \(\d+ of \d+\)$").strip()
drift_top_rows = grab("drift_control.log", r"^largest group label: .+? \((\d+) of \d+\)$", int)
drift_prs = grab("drift_control.log", r"^merge requests the changed spans quote: (\d+) ", int)
drift_pr_list = grab("drift_control.log", r"^merge requests the changed spans quote: \d+ \((.+)\)$")
drift_ev = grab("drift_control.log", r"^rows differing in the evidence column: (\d+) of", int)
drift_moved = grab("drift_control.log", r"^rows also moving row_status or next_action: (\d+)", int)
_sr = re.search(r'^  status row: (.+?): row_status "(.+?)" -> "(.+)"$',
                (OUT / "drift_control.log").read_text(encoding="utf-8", errors="replace"), re.M)
_cols = re.search(r"^columns that differ: \[([\d, ]*)\]",
                  (OUT / "drift_control.log").read_text(encoding="utf-8", errors="replace"), re.M).group(1)
drift_col_span = ", ".join(f"`{c}`" for c in _cols.replace(" ", "").split(",") if c) or "no column"
drift_status_clause = (f", {drift_moved} of them also closing a rollup status (`{_sr.group(2)}` -> "
                       f"`{_sr.group(3)}` on `{_sr.group(1).rsplit(' / ', 1)[-1]}`)" if _sr else "")
# the same census reads two ways depending on whether it found rows, so the body has a sentence for each side of it
# rather than one sentence with zeroes in it
DRIFT_BODY = (
    f"- The coverage-matrix regeneration this branch carries is main's drift, not a claim about ADM-004n:\n"
    f"  `drift_control.py` prints the {drift_rows} differing rows out of {drift_total} topics, confined to the\n"
    f"  {drift_col_span} column{drift_status_clause}, all {drift_ev} of them moving an evidence span, spread over\n"
    f"  {drift_groups} chapter/section groups (largest: {drift_top} at\n"
    f"  {drift_top_rows}), citing {drift_prs} merge requests ({drift_pr_list}) - and it fails if any differing row names\n"
    f"  this unit."
    if drift_rows else
    f"- The coverage-matrix gate is closed on the tree this row is booked on, and the census says so rather than this\n"
    f"  prose: `drift_control.py` regenerates the committed matrix over {drift_total} topic rows and finds\n"
    f"  {drift_rows} differing ones, so no evidence span moves and no rollup status closes, and its\n"
    f"  verdict line names the tip the rebase put the branch on. `build-help-coverage-matrix.mjs --check` exits 0 on\n"
    f"  the same tree, which `docs_final.py` re-proves as a gate. The drift this branch used to carry was main's\n"
    f"  restamping of spans under bookings written before its merges landed, and rebase #15 landed those repairs\n"
    f"  underneath it; `rebase15.log` is that rebase's transcript.")
assert drift_rows or (drift_ev == drift_moved == drift_top_rows == drift_prs == drift_groups == 0 and not _sr
                      and "byte-identical to the committed one"
                      in (OUT / "drift_control.log").read_text(encoding="utf-8", errors="replace")), drift_rows
ledger_line = grab("ledgercensus.log", r"^HEAD bytes=(\d+ sha=\S+ rows=\d+ verdict_col=\d+ :: .+)$")
ledger_buckets = ledger_line.split(":: ")[1].strip()
ledger_rows = grab("ledgercensus.log", r"^HEAD bytes=\d+ sha=\S+ rows=(\d+)", int)
assert re.search(r"^bucket delta \(base -> head\): \{\}$", (OUT / "ledgercensus.log").read_text(encoding="utf-8", errors="replace"), re.M), \
    "the ledger buckets moved between the two heads; the body's sentence would be false"

# whether the register row has its CI stamp yet is a fact about the tracked tree, not about when this script was
# written: the body is regenerated once the lane is green, and it says different things on the two sides of that line
STEM = "adm004n-application-wide-prefs-v26"
REGISTER = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv")
cells = next(l for l in REGISTER.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
             if l.startswith(STEM + "\t")).split("\t")
ci_run = re.search(r"run (\d{6,})", cells[5])
CI_CLAIM = (
    f"- The CI witness number is in place: cell 6 reads `{cells[5]}` and cell 9 opens with "
    f"\"{cells[9].split(';')[0].strip()}\"."
    if "verified-ci-witness" in cells[8] and ci_run else
    "- No CI witness run number in the register row until this PR's Actions lane is green; the cell says "
    "`local-witness (CI stamp pending)` until then."
)


BODY = f"""ADM-004n gives the Administration window its organization-wide row: a tab of its own, a tier the dialog can name on
screen, and a served-browser witness of both. The client contract, the dialog control and the walk are the three
deliverables; nothing here adds a migration, an engine, or a second copy of anything.

## What changed

- **Client contract** - the Admin Preferences DTO learns which row answered. `parsePreferences` accepts
  `project` / `application` / `defaults`, reads an absent key as `project`, and throws on a fourth value, so a
  runtime that names no tier is reported as untyped rather than borrowed from the project.
- **Dialog control** - the organization's row gets a reserved tab (`data-admin-application-preferences-form`,
  `app-` field prefix, a separate `applicationDraft`) rendered by the same `generalFieldsHtml` the project tab uses,
  so the two identities cannot drift into two renderers. `ADMIN_TAB_KEYS` learns `application-preferences`.
- **Served walk** - `apps/web/e2e/adm004n-application-wide-prefs-v26.mjs`, six scenarios, one preview and one
  browser, boots its own managed preview when `CUBI_PREVIEW_URL` is absent and asserts `gitHead == testedCodeSha`.

## What the walk found that {f["dialog_legs"][0]} fake-host legs could not

1. The organization's `Save` was sending `view_currency`, which the reserved route refuses by name - every payload
   leg passed because the fake host accepted anything.
2. A preferences write queues two background reads, each rebuilding the window node; the one-shot tab hand-off was
   spent by the first repaint, so the tab the administrator had just written was dropped on the second. The answer
   is main's carrier from #2748, not a second mechanism: this unit's duplicate read was deleted in favour of
   `preserveAdminTabAcrossRender`, and what stays is the key that lets the carrier answer for this tab plus the
   window node's `data-admin-tab` mirror, which is the only thing a served sampler can read during the loading gap.
3. The organization's tab reused the project's banner and introduced itself as "This project has no Admin
   Preferences row of its own". `applicationScopeNotice` now speaks as the organization, per tier.

Two instrument defects were found in the walk itself and fixed on the branch: a post-save read that could land in
the remount's loading gap and report the tab as lost (run 25 reddened scenario 02 this way, and the settled read was
still needed on {f["gap_runs_word"]} of the earlier walks - {f["gap_runs"]} - while the booked walk logged
{f["gap_reads"]} reads landing in the gap), and it counts the gap rather than swallowing it; and a paint-mark list
that collapsed consecutive identical values, so a save that
remounted twice looked like one that never remounted - the observer now tallies tab-carrying paints beside the
sequence it collapses ({f["phrase_marks"]}).

## Measured, each figure at the head it was taken at

| figure | value |
| --- | --- |
| contract legs, `workspace-administration.test.ts` | {f["dialog_legs"][0]} pass / {f["dialog_legs"][2]} fail ({f["legs_before"]} at the base, so this unit's commit added {f["legs_added"]}) - measured on the checkout `legs_head.log` prints at its head, which the last rebase rewrote out of the branch |
| selector audits, `harness-selectors.test.mjs` | {f["selector_legs"][0]} pass / {f["selector_legs"][2]} fail (unchanged from the base's {f["selector_legs_base"]}: this unit adds no audit) - same transcript, same checkout |
| `npm run typecheck` | clean, `tsc --noEmit` printing no diagnostics - byte-identical to the {f["typecheck_twins"]} earlier transcripts in the bundle; taken before the last rebase, and this PR's own Actions Typecheck leg re-measures the merged tree |
| mutation plants | {f["plants"]["red"]} RED / {f["plants"]["still_green"]} STILL GREEN / {f["plants"]["skip"]} SKIP, taken at the same pre-rebase head; `plants_final.log` prints the three product blobs it reddened ({f["plant_blob_line"]}), which are the three this tree carries |
| served walk | {f["passed"]} scenarios pass / {f["failed"]} fail at gitHead {f["short"]} = testedCodeSha {f["tested"]} |
| coverage matrix | builder `--check` clean on the regenerated tree |
| SC-30 citation census | byte-identical before and after the booking |
| Help-topic ledger | one blob on `HEAD` and `origin/main` ({ledger_buckets} of {ledger_rows} scored rows), no commit of this unit writes the file, and the `Defining Administrative Preferences` section (ledger rows {f["ledger_family"]}) is MATCH except row {f["ledger_partials"]} |

Booked against `{f["head"]}`. What lands on top of it is documentary prose plus {("the header comment of `" + f["web_gap"][0].rsplit("/", 1)[-1] + "`") if f["web_gap"] else "nothing under apps/web/"}:
`verify_head_claims.py` lists every file under `apps/web/` that differs between the two heads, and for the harness it
strips the comment blocks from both revisions and compares the bytes the walk executed, so the booked walk still
describes this tree rather than a tree that used to exist.

## What the booking had to repair in its own prose

The row was falsified with the same instruments the code was, and the booked claims did not survive it. The harness
header named a walk and a head that several rebases had rewritten out of the branch, so it now names `{f["booked_log"]}` beside `{f["booked_artifact"]}` in the evidence directory - the Actions witness of run {f["booked_ci"]} - and keeps the local walk that found the defects beside it as an earlier pass; `header_walk.py`, re-run after each pass, prints ALREADY-TRUE only while the header still agrees with the
artifact, and it is comment-only by assertion: the script fails if any diff line lacks the ` * ` prefix, and it fails
if a cited anchor no longer sits on the assertion it cites. That header also learned a second rule the hard way. It
had quoted the paint/mark pair and the repaint-gap count of the run it was written at. The next pass moved them, which
made those sentences false while the product stood still. {f["phrase_pairmove"]}. And the {f["gap_transcripts"]}
transcripts that ship give one line of harness output as {f["gap_listing"]} - {f["gap_distinct"]} values for a single
figure. {f["phrase_src"].capitalize()}. Both sides of the comparison ship here - the booked witness in
`{f["booked_artifact"]}`, the pass that disagrees with it in `{f["other_artifact"]}`, and `read_marks.py`
printing the two out of those files into `marks-census.log` - so the rule is repeatable from the bundle rather than from a recollection. So a
tracked comment under `apps/web/` now carries no head sha and no run-dependent tally: only figures the scenarios
assert to a constant are quoted, each with the harness
line that asserts it, and the sampled fields - tab and key counts, `paintsAfterSave`, `bodiesAfterSave`,
`paintGapReads`, the wire census, `noiseAttribution` - stay in `witness.json`, where `read_marks.py` prints them into
`marks-census.log`. That script exists because the header had cited `count_marks.py` as the instrument that reads the
pair back, and `count_marks.py` is the patcher that made the harness report it: a citation a reviewer could not follow,
caught by opening the file the sentence named.
The "run 26 recorded one body mark where run 28 recorded three"
comparison, in that header and in D-722, named two artifacts that no longer exist; what `read_marks.py` prints instead
is the triple each surviving artifact holds and the gap line over every kept transcript, and it states in
`marks-census.log` when two artifacts turn out to be one generation rather than two - which, for the booked walk, is
exactly what they are. The repaint-gap sentence said
two runs needed the settled read and the booked run did not; the census over the transcripts that ship says it was
{f["gap_runs_word"]} of them - {f["gap_runs"]} - and the booked walk printed {f["gap_reads"]}. And the coverage
matrix drift counts, the differing chapter's label, the Help-topic buckets and both "before the unit" leg totals are
now read out of `drift_control.py`, `ledgercensus.py` and `rebook_facts.py` rather than typed into the row, because
each of them had gone stale at least once under a moving main - the Help-topic census included: between this unit's
two bookings upstream moved a toolbar topic out of PARTIAL, so the row prints the census the blob holds at this
head and names the delta ({f["ledger_delta"]}), with `git log` over the ledger path printing no commit of this unit.

## What this row does not claim

- No `VERIFIED` status for line ADM-004: Industry, Data Limits, Categories, Dictionaries, Currencies, User Defined
  Fields, the Options tab's online-help and exception-site controls, and the audit pages still have no browser
  witness. The residual narrows to the surfaces this walk did not enter.
{CI_CLAIM}
{DRIFT_BODY}

Evidence bundle: `docs/workspace/evidence/adm004n-app-wide-window-2026-12-23/` - every instrument, every transcript,
`digests.txt` with a directory-local `.gitattributes` (`* -text`) so the digests describe the bytes a checkout
keeps, and `verify_bundle.py`, which must report exactly the one path whose digest it corrupts.

"""


def main() -> int:
    (OUT / "pr_body.md").write_text(BODY, encoding="utf-8", newline="")
    print(f"pr_body.md written ({len(BODY)} chars) from rebook_facts.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
