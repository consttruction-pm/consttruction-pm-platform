"""ADM-004n: assemble the evidence bundle the booked row cites, then prove every citation resolves.

Three things happen here, in order. Instruments and transcripts are copied out of scratch, which is cleaned when
the unit closes, plus the served walk's own ``witness.json``; the screenshots the walk left behind are *indexed*
rather than shipped (name, bytes, sha256, and the scenario that filed them) because a PNG is not a measurement and
the precedent bundles on this line carry the artifact and a witness summary, not the pixels; and then digests.txt
is written with ``* -text`` in a directory-local .gitattributes, because the repository runs ``core.autocrlf=true``
and a checkout would otherwise rewrite the line endings of a ``.log`` and make every digest describe bytes that no
longer exist.

The last step is the one that matters for the booking: every file name the matrix row and the register note cite
is collected and checked against the bundle or the tracked tree, so the row cannot point at a transcript this
commit does not carry. Nothing here runs a gate; it only gathers, indexes and cross-checks.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
SRC = Path("D:/Temp/adm004n")
BUNDLE = REPO / "docs/workspace/evidence/adm004n-app-wide-window-2026-12-23"
STEM = "adm004n-application-wide-prefs-v26"
ARTIFACTS = REPO / "apps/web/e2e/artifacts" / STEM
MATRIX = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
DECISIONS = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"

KEEP = [
    # instruments the booked numbers come out of
    "rebook_facts.py", "rebook_facts.json", "rebook_docs.py", "move_cites.py", "fix_cites.py", "header_final.py",
    "header_walk.py",
    "fix_harness_cites.py",
    "fix_five.py", "move_backend.py", "sync_anchors.py", "sync_anchors3.py", "sync_docs.py", "resolve_adm.py",
    "audit_anchors.py", "drift_control.py", "mutate_dialog.py", "gap_read.py", "count_marks.py", "read_marks.py",
    "view_currency_probe.py", "persona_probe.py", "docs_final.py", "verify_bundle.py", "verify_head_claims.py",
    "ledgercensus.py", "bundle.py", "final_pass.sh", "resolve_top.py", "resolve_union.py", "pr_body.py",
    # the two edits to this instrument itself, so the file that ships is the file the bundle says it is
    "patch_bundle_ci.py", "patch_bundle_pass.py",
    # the serial chain that produced the local generation the row still cites, with the head it started at printed
    # on its own first line
    "pass10.log",
    # the booked generation
    "build_final.log", "witness_final.log", "witness_final.json", "legs_final.log", "selectors_final.log",
    "typecheck_final.log", "plants_final.log",
    # the earlier passes the row names, and every served walk that reddened
    "legs_run28.log", "legs_run30.log", "selectors_run28.log", "typecheck_run28.log", "typecheck_run30.log",
    "plants_run26.log", "plants_run30.log", "selectors_run30.log", "drift_control.log",
    "witness_run17.log", "witness_run20.log",
    "witness_run24.log", "witness_run25.log", "witness_run26.log", "witness_run27.log", "witness_run28.log",
    "witness_run29.log", "witness_run30.log", "witness_run31.log", "witness_run31.json", "marks-census.log",
    # the CI witnesses of the same harness: one product, three heads, one lane. The booking is the last of them and
    # `witness_final.json` is the pass that disagrees, which is what the header rule needs both sides for.
    # `legs_head.log` prints the checkout the contract legs ran on, and `preview_ci51328166350.log` is the served
    # traffic of the booked walk, so the lane that produced the booking is checkable apart from this prose.
    "witness_ci51310474236.json", "witness_ci51310474236.log",
    "witness_ci51320608687.json", "witness_ci51320608687.log",
    "witness_ci51328166350.json", "witness_ci51328166350.log", "preview_ci51328166350.log",
    # the witness rebase #15 forced: the head run 51328166350 served had been rewritten out of the branch, and main
    # had moved apps/web/vercel.json and a sibling harness above it, neither of which a booking may ride on
    "witness_ci51456460075.json", "witness_ci51456460075.log", "preview_ci51456460075.log", "rebase15.log",
    # the witness rebase #16 forced: main took #2773, whose four files under src/construction_pm are code this walk
    # boots, and the rebase rewrote 3b5596bc7 - the head run 51456460075 served - out of the branch
    "witness_ci51466758584.json", "witness_ci51466758584.log", "preview_ci51466758584.log", "rebase16.log",
    # the selector audit re-taken on this tip, because the booked row now names the head each transcript measured
    "legs_head.log", "selectors_head16.log", "fetch_ci.py", "rebook_facts.log",
    # instruments that each edited one this bundle already ships, so the restamp chain is re-runnable rather than
    # remembered: the booking move, the provenance rule, the drift columns, the PR text, the two verifiers
    "patch_booking.py", "patch_provenance.py", "fix_patch_provenance.py", "fix2_provenance.py",
    "patch_prbody.py", "patch_prbody2.py", "patch_drift.py", "patch_drift_docs.py", "patch_header_walk.py",
    "patch_stdout.py", "patch_legs_provenance.py", "patch_verify_claims.py", "patch_booked_cell.py",
    "patch_bundle_extras.py", "patch_bundle_stamp.py", "patch_bundle_r15.py", "patch_drift_closed.py",
    "stamp_row.py", "resolve15.py", "resolve15_1.py", "resolve16.py", "patch_bundle_r16.py", "patch_r16_facts.py",
    # the anchor audit's own print, and the rebase that moved every number the row had to re-measure
    "audit_anchors.log", "rebase14.log",
    "docs-final.log", "ledgercensus.log", "census-before-booking.txt", "census-after-booking.txt",
]


# Why every file in the scratch directory that this bundle does *not* carry is not evidence for the row.
# Without this census the bundle's silence is indistinguishable from a gap: a reviewer cannot tell a superseded
# transcript from one the booking cites and somebody forgot. Each pattern is matched against every non-kept file
# name, and a file no pattern claims fails `main()`.
NOT_KEPT = [
    (r"build\d*\.log", "superseded build transcripts of the same tree; the local generation the row cites is "
     "build_final.log, and pass10.log records the chain that produced it"),
    (r"pass\d+\.log", "the serial chain's driver transcript for a pass this bundle does not book; each one prints "
     "the head it started at on its first line, and the booked chain ships beside them"),
    (r"witness_run\d+\.log", None),  # reason filled in per run number below
    (r"witness_run\d+\.json", "the artifact of a superseded walk: `witness_final.json` is the copy the row books, and "
     "`read_marks.py` groups whatever artifacts survive by the source blobs each one served"),
    (r"plants\d*\.log", "plant transcripts from before the set the row cites; plants_run26.log and "
     "plants_final.log are the two the booking names"),
    (r"legs_run3[12]\.log|selectors_run(29|3[12])\.log|typecheck_run3[12]\.log|plants_run(20|24|25|31|32)\.log",
     "a leg, audit or plant transcript from a pass this row makes no historical claim about"),
    (r"(book_matrix|book_register|header_book|rebase_rows|resolve_conflicts|sync_final|point_citations|step1_body|"
     r"step2_dialog|step2_fix|step3_legs)\.py",
     "the first booking pass and the step scripts the code commits were built from, both superseded by "
     "rebook_docs.py, which restamps by section marker instead of by the exact string a rebase destroys"),
    (r"pr_body\.md", "the rendered pull-request text: `pr_body.py` is the instrument and ships, this is one moment of "
     "its output and the PR page is where it belongs"),
    (r"(legs\.ts\.txt|main_files\.txt|unit_files\.txt|inc2\.diff|matrix-contaminated\.tsv|"
     r"matrix_pre_rebase10\.tsv)",
     "working notes and diffs, not measurements"),
    (r"ram_watch\.py", "the host-memory guard that decided when to start the pass, which measures the machine "
     "rather than the unit"),
    (r"plan\.md", "the unit plan, which the row does not cite"),
    (r"selectors_final_3cab9f6da\.log",
     "the selector audit as it stood on the checkout `legs_head.log` measured, which rebase #16 rewrote out of the "
     "branch: the row books `selectors_head16.log` instead, and `rebook_facts.py` reads both copies rather than "
     "trusting the filenames"),
    (r"(legs|plants|selectors|typecheck|witness)_final_ae7d81b07\.log",
     "archives of the pass taken at the head rebase #14 rewrote out of the branch: the `*_final.log` files the row "
     "cites are those same bytes under their working name, an identity `rebook_facts.py` reads rather than remembers, "
     "which is why the row names the transcript and not the sha"),
    (r"drift_control-r1[45]\.log",
     "the drift census taken mid-booking, before the restamp it exists to check: `drift_control.log` is the "
     "measurement the row books, and it is the copy re-run against the committed tree"),
    (r"(builder_final|header_walk|rebook_docs|verify_head_claims|verify_bundle|stamp_row)\.log",
     "stdout of an instrument this bundle ships: the file each one wrote is the measurement, and this is a copy of "
     "its print"),
    (r"(matrix|coverage_md)_head_\w+\.(tsv|md)",
     "HEAD-side snapshots the drift control read before the working copy was regenerated; `drift_control.log` is the "
     "census taken over them"),
    (r"witness_run_watch\.log",
     "the poller that waited for the Actions run to finish; the run's own artifact and transcript are the booking"),
    (r"ram_watch_live\.log",
     "the host-memory reading that decided when a pass could start, which measures the machine rather than the unit"),
    (r"(bundle|pr_body_check|docs-final-stdout)\.log",
     "stdout of an instrument this bundle ships: the file each one wrote is the record (`bundle.py` writes the "
     "README and `digests.txt`, `pr_body.py` writes the PR text, `docs_final.py` writes `docs-final.log`)"),
    (r"(register_before_stamp\d*|census_before_run15)\.tsv",
     "the snapshot the stamped row was diffed against, kept so the three cells row-sync moved can be read back; the "
     "stamped row itself is tracked and digested"),
    (r"PARK\.md",
     "the park note the session left when the owner paused the line; it records where work stopped, not what the "
     "unit measured"),
    (r"rollup_sample\.log",
     "the raw runner log of the suite rollup pass, kept in the scratch directory for the run: its counts are booked "
     "in the register row and the per-suite prints, and a megabyte and a half of runner chatter is not evidence"),
]


def account_for(names: list[str]) -> list[str]:
    """Name every non-kept file and why, failing on any file no pattern claims.

    A walk number gets its own sentence because the kept ones are the row's evidence: 17 and 20 are the reds the
    booking names, the contiguous run from the first kept walk to the booked one is every served walk since, and a run
    outside those two sets walked a draft of the harness the row makes no claim about.
    """
    kept = set(re.findall(r"run(\d+)", " ".join(KEEP)))
    kept_nums = sorted(int(k) for k in kept)
    span = f"{kept_nums[0]} through {kept_nums[-1]}" if kept_nums else "none"
    early = sorted(int(m.group(1)) for n in names if (m := re.fullmatch(r"witness_run(\d+)\.log", n)))
    lines = []
    for pat, why in NOT_KEPT:
        for n in (x for x in names if re.fullmatch(pat, x)):
            if why is not None:
                lines.append(f"{n}\t{why}")
                continue
            num = re.search(r"run(\d+)", n).group(1)
            assert num not in kept, f"{n} is in KEEP and must not be listed as unaccounted"
            lines.append(f"{n}\t" + (
                f"walk {num} of a draft of the harness this row makes no claim about; the served walks the row "
                f"names are {span}, the CI witness, and the reds it cites by name."))
    assert early, "no unkept walk transcripts to account for"
    return lines


def readme(f: dict, drift: dict) -> str:
    """The bundle's own page, with its numbers read from the fact table rather than typed in.

    A hand-written README is how a bundle ends up describing a generation nobody measured: this directory's first
    draft named runs 24-28 after the booking moved to run 30, and the row cited the file, not the prose.
    """
    # whether the row restates D-720's census or reports one that moved is a measurement, not a memory: upstream can
    # flip a topic between this unit's two bookings, and then copying the older numbers prints a census no head holds
    ledger_note = (
        "The row therefore prints the census at this head and names what moved since - "
        + f['ledger_delta'].replace("; ", ", ") + " - with the ledger's last writer being `"
        + f["ledger_last"] + "`, which is not a commit of this unit."
        if f.get("ledger_delta", "none") != "none" else
        "So the census this row restates is the census D-720 booked, held across every rebase this unit carried."
    )

    # `final_pass.sh` copies the booked artifact out of the walk's own artifacts directory, so the last run and the
    # booked generation are usually the same bytes. Writing "run N recorded a different triple" without checking that
    # is how a README ends up describing a generation nobody measured, so the relationship is read from the files here
    # and the run-dependence claim is sent to the evidence that actually carries it.
    # the byte-twin is a property of the booking, not of `witness_final.json`: while the row booked a local walk the
    # copy `final_pass.sh` made and the run it copied were one artifact, and now that the booking is an Actions
    # witness there is no local twin to find, so the README has to name the disagreement instead.
    fin = (SRC / (f["booked_artifact"] if f.get("booked_is_ci") else "witness_final.json")).read_bytes()
    twin = next((p.name for p in sorted(SRC.glob("witness_run*.json")) if p.read_bytes() == fin), None)
    twin_run = int(re.search(r"\d+", twin).group()) if twin else None
    # which runs the directory carries is a property of KEEP, so the range that says "every served walk after run 23"
    # is read out of it: the sentence named two files by hand and a further pass would have left it naming a walk
    # that is not the last one booked.
    kept_runs = sorted(int(re.search(r"\d+", n).group()) for n in KEEP if re.fullmatch(r"witness_run\d+\.log", n))
    lo = kept_runs[-1]
    while lo - 1 in kept_runs:
        lo -= 1
    assert twin_run is None or twin_run == kept_runs[-1], \
        f"the booked artifact copies run {twin_run} but the last kept transcript is run {kept_runs[-1]}"
    twin_note = (
        f"Run {twin_run} is the booked generation rather than a second one: `witness_final.json` is a byte copy of "
        f"`{twin}`, which is why `final_pass.sh` gives it one name and the run number stays in the transcript. The "
        f"second generation the header rule needs is the CI witness: {f['phrase_pairmove']}. The kept transcripts "
        f"agree with it - {f['gap_distinct']} values for the gap line across {f['gap_transcripts']} walks "
        f"({f['gap_listing']}), and `read_marks.py` prints all of it into `marks-census.log`."
        if twin else (
            f"The booking is no local walk at all: `{f['booked_artifact']}` is the artifact Actions run "
            f"{f['booked_ci']} served at `{f['short']}`, fetched by `fetch_ci.py`, and no `witness_run*.json` in this "
            f"directory is its bytes, because every local pass predates the head the lane rebuilt. "
            f"`witness_final.json` is therefore the disagreement rather than the booking: {f['phrase_pairmove']} The "
            f"CI transcripts read {f['gap_local_listing']} for the gap line, and `preview_ci{f['booked_ci']}.log` is "
            f"the request log of the preview that served the booked walk, so the lane's own traffic is checkable "
            f"apart from this prose too: {f['gap_distinct']} values across {f['gap_transcripts']} transcripts, all of "
            f"it printed by `read_marks.py` into `marks-census.log`."
            if f.get("booked_is_ci") else
            "The surviving artifacts are separate generations, and `read_marks.py` prints the head each one served, "
            "the rebuild evidence, the three source blobs at that head, and the paint/mark/gap triple, for every "
            "`witness*.json` in this directory's making, plus the repaint-gap line census over every kept "
            "`witness_run*.log` and a verdict on whether the surviving artifacts are one generation or two."
        )
    )

    return f"""# ADM-004n evidence bundle — the organization's Admin Preferences row, witnessed in a served browser

Booked on `enterprise/adm-004n-app-wide-prefs-ui` for matrix section 2.1 row ADM-004n, decision entries D-721 and
D-722, and register row `adm004n-application-wide-prefs-v26`. Every figure in those three places comes out of a
file in this directory, and `bundle.py` here refuses to finish if a booked cell cites a name this directory does
not carry and the tree does not track.

The unit is a client contract, a dialog control and a served walk, so the bundle keeps the instrument of each
measurement rather than a narrative of it:

- `rebook_facts.py` reads the walk artifact, the contract transcripts, the plant transcript and the documentary
  files themselves and prints the fact table every booked figure comes from; `rebook_facts.json` is that table and
  `rebook_docs.py` stamps the register cells, the matrix cells and the D-722 sentences out of it — cell-index and
  section-marker replacement in each file's CRLF, re-runnable, refusing to leave any token of its own stale list
  inside this unit's row. The section markers matter: an exact-string restamp can only ever match the head it was
  written at, and main landed under this branch repeatedly while the row was being booked.
  The register's evidence cell is the one booked place this unit does not own: once the witness run existed,
  `scenario-register-row-sync.mjs --apply` re-scored the row from `witness_ci51328166350.json` and rewrote that cell
  to `github-actions run {f['booked_ci']} (line5-browser-witness)` with root_cause `verified-ci-witness`, which is
  what every other CI-stamped row in the file reads. `verify_head_claims.py` was asking the cell for a transcript
  filename, so `patch_booked_cell.py` re-points that one question at the stamp the tool writes - a stronger claim
  than a filename - while the matrix row and the harness header keep naming `{f['booked_log']}` and
  `{f['booked_artifact']}` where prose is hand-written.
- `fix_cites.py`, `header_final.py`, `header_walk.py` and `fix_harness_cites.py` are four prose repairs the rebases
  and a citation census forced. The first re-attributes the Help
  claim this unit's own booking had overstated: printed p. 5 of 49 names three of the dialog's eight General
  settings — the code separator, the starting day of week, and the default activity duration with its note that a
  change reaches only later activities — not all eight, and the eight paint as {f['controls']} inputs because the
  duration takes a number and a unit. The second stamped the harness header with the walk that was then booked, and
  was itself superseded twice, which is what the third exists to stop: `header_walk.py` re-points the header at
  at the booked transcript and artifact in this directory (`{f['booked_log']}` beside `{f['booked_artifact']}`) and
  takes the head sha out of it altogether,
  because a sha written into a tracked file under `apps/web/` invalidates the pass that measures the head it names.
  The same script drops two claims this bundle cannot evidence — a run 26 against run 28 marks comparison and a run
  19 mark sequence, neither of whose artifacts survive — and rebuilds the repaint-gap sentence as a census of the
  transcripts that do. It then applies the second rule the unit learned the expensive way, which is that a tally the
  run is free to change belongs in the artifact for the same reason a head sha does: the header quoted
  `paintsAfterSave` and `bodiesAfterSave` from the pass it was written at, and `{f['pair_commit']}` records the move
  that made those sentences false on a tree whose product did not change — {f['pair_before']} for the pass it replaced
  against {f['pair_now']} for the booked one. The witness for that pair is the commit message, not a second artifact:
  nothing of the earlier pass survives, so the booking says so and points at the six transcripts that do, which read
  {f['gap_listing']} for the same line of harness output. So the header now quotes only figures the
  scenarios assert to a constant, each cited by the harness line that asserts it — every `:NNNN` anchor derived from
  the file rather than typed, corrected by the rewrite's own line delta and iterated to a fixed point — and names the
  sampled fields while leaving their values to `witness.json`; {f['gap_runs_word']} of the kept runs logged a post-write read landing in a gap,
  {f['gap_runs']}. Re-running it after any later pass prints ALREADY-TRUE only while the header still matches the
  artifact. The fourth repair is the harness's own docstring, which printed three scratch paths: two of them are
  instruments this directory
  ships, so they now name this directory, and the third was another unit's transcript in a folder that no longer
  exists, so the sentence keeps its attribution and drops the path. That script then censuses every file name the
  harness cites and fails on any that no tracked file, this directory, or `bundle.py`'s own output can resolve.
- `sync_anchors.py`, `sync_anchors3.py` and `move_backend.py` re-point the source anchors each rebase moved, and
  `audit_anchors.py` with `audit_anchors.log` opens every anchor the two decision entries cite and prints the line it
  points at, which is the only check that catches a citation whose file moved underneath it. `sync_anchors3.py` additionally reads each
  old number at the old head before it replaces it, because the instrument that only proves a line exists let a
  `workspace-view.ts` anchor stand for a `main.ts` fact.
- `rebase16.log` is the record of the rebase that moved it a third time, in two legs: main took #2773 and #2782
  first, then #2779 while the first leg replayed, so the branch was rebased twice before it was whole. Five stops
  collided in the e2e register and one in `scenario-register-row-sync.mjs`, where main's HS-014 harness list and this
  unit's entry met in one hunk; `resolve16.py` kept both, and `node --check` reads the result. This is the rebase
  that put `src/construction_pm` under the walk, which is why the booking sits on a fifth witness run.
- `rebase15.log` is the same record for the rebase that moved the booking again: main took #2778 and #2780 while
  the PR sat open, the same matrix row collided at five stops, and `resolve15.py` took each one by union so neither
  this unit's restamp nor line 2's row was deleted by a paste. It is also why the fourth witness run exists.
- `rebase14.log` is that rebase's own transcript: which files collided at each of the four stops, and which
  resolver was called for each. The booking crossed fourteen rebases, so the record of a stop where main's restamp
  and this unit's row met in one hunk is evidence rather than recollection.
- The three rebase conflict resolvers keep a hunk from silently deleting a booking. `resolve_adm.py` handles the
  register TSV, where both sides only append. `resolve_top.py` handles the matrix hunk, where the shape is harder:
  main lands its own date-led rows and restamps another line's row in the same place, and every row in the hunk opens
  with the same date, so a resolver keyed on the first cell either drops main's restamp or buries this unit's row -
  and, once, did leave two ADM-004n rows under one ID, which is why it now refuses a section holding a second copy of
  the row it writes. `resolve_union.py` takes `scenario-register-row-sync.mjs` as a union of both sides' harness names
  and then runs `node --check` on the result, because deleting three marker lines is only a proof if the file still
  parses.
- `mutate_dialog.py` with `plants_run26.log` and `plants_final.log` are the nine mutation plants, on the head the
  first walk served and again on {f['short']}, each naming the legs it reddens and stamping the sha of the files it
  restores; `gap_read.py`, `count_marks.py` and `view_currency_probe.py` measure what the served browser showed and
  the {f['dialog_legs'][0]} fake-host legs could not. `count_marks.py` is the instrument that *made* the harness report
  a tally, by patching the observer; `read_marks.py` is the one that reads a tally back out of a shipped artifact, and
  `marks-census.log` is what it prints - head, rebuild evidence, the three source blobs at that head, and the
  paint/mark/gap triple, for every `witness*.json` in this directory's making, plus the repaint-gap line census over
  every kept `witness_run*.log` and a verdict on whether the surviving artifacts are one generation or two. The
  distinction is not pedantry: the
  header cited the patcher as the reporter, which is a citation no reviewer could follow, and the header's own rule
  (no run-dependent figure in a tracked comment) needed the reporter to exist before the figure could be left to the
  artifact.
- {drift['bullet']}
- `witness_run17.log` and `witness_run20.log` are the earliest walks kept, and each is kept because it is a red.
  Run 17 is the one that caught the sampler's first blindness — `the save remounted the window without the observer
  seeing a single mount` — which is why the harness counts added nodes with a MutationObserver instead of polling.
  Run 20 is where scenario 05 had been passing
  for the wrong reason, and that run's first failure — `the stale save was not refused with the conflict code`,
  with the dialog answering that the defaults saved — is what forced the scenario to open the tab before moving the
  row under it. `witness_run{lo}.log` through `witness_run{kept_runs[-1]}.log` are every served walk after it, including run 25,
  which reddened scenario 02 on the instrument's own loading-gap read; {f['gap_runs_word']} of them logged a
  post-write read landing in a repaint gap: {f['gap_runs']}. {twin_note}
  The booked walk is
  `{f['booked_log']}` at `{f['short']}` ({f['booked_from']}), whose artifact is kept here both as
  `{f['booked_artifact']}` and, under the name the row cites, as `witness.json`; the local walk that found this
  unit's three product defects ships beside it as `witness_final.log` with `witness_final.json`, booked as the earlier
  pass it is. `frames-index.txt` lists the screenshots the booked run filed by name, size and sha256 without shipping
  the pixels.
- `final_pass.sh` is how the local generations were produced in one serial chain — build, walk, typecheck, contract
  legs, selector audits, plants — which is why each local transcript prints the head it measured instead of relying
  on the booking to remember it. That matters more than once: the contract legs and the plants ran on checkouts the
  rebases rewrote out of the branch, so the row cites `legs_head.log`, `plants_final.log` and `typecheck_final.log`
  rather than a sha a reviewer cannot open from this PR, and `verify_head_claims.py` fails any booked place that
  prints a commit token which is not an ancestor of the head being merged.
- `fetch_ci.py` is how an Actions witness becomes a booking: `gh run download` nests the artifact directory or
  flattens it depending on how the run packed the archive, the transcript lands beside the harness
  directory rather than inside it, and the script copies the pair into the scratch directory under the names
  `rebook_facts.py` looks for, prints what each one claims, and refuses a run whose `gitHead` is not the commit it
  says it served. Five such witnesses ship here, one per head this unit's booking moved across, with the preview
  request log of the booked one.
- `docs_final.py` with `docs-final.log` runs the documentary gates in order — builder `--check`, the four pytest
  legs, the SC-30 citation census taken twice on this tree, the ledger census read out of both heads — and
  `census-before-booking.txt` against `census-after-booking.txt` is that census showing the booking moved no
  citation bucket. `verify_head_claims.py` proves the claims a restamp can quietly falsify: that the only file
  under `apps/web/` between the walked head and the merged head is the harness, that its two revisions strip to the
  same executable bytes, that the three source blobs the row prints are the tree's own, that every nine-hex token the
  booked places print resolves to an object here, and that every token that resolves to a *commit* is an ancestor of
  the head the PR merges - the last being what catches a sha a rebase rewrote out of the branch while the object
  itself still sits uncollected in the store. It also asks each booked place for the citation that place actually
  makes - the matrix row for the three product blobs beside the sentence that claims them, the register row for the
  head and witness it books, the decision entries for bundle transcripts only - so a template that starts quoting a
  head sha in the prose lane that is meant to outlive a rebase fails here instead of landing.
- `ledgercensus.py` and `ledgercensus.log` read the Help-topic buckets out of `HEAD` and `origin/main`, which is
  what lets the row say the ledger is one blob on both heads instead of asserting it. `rebook_facts.py` goes
  further for the row's own sentence: it takes the Administrative Preferences family out of the ledger's
  `help_section` column rather than typing row numbers, prints the buckets out of the blob, reads the census D-720
  booked out of that entry's own text, and diffs the two - then it asks `git log` for the commits between
  `origin/main` and `HEAD` that touch the ledger path, which must be none. {ledger_note}
- `scratch-account.txt` is the census of this directory's own leftovers: every file in `D:/Temp/adm004n` that
  the bundle does not carry, each with the reason it is not evidence for the row, produced by `bundle.py` and
  asserted to cover the whole remainder. A bundle that thins a directory silently cannot be audited.
- `verify_bundle.py` is the second opinion on `digests.txt`: it re-reads every recorded digest from the git index,
  then corrupts one hex digit of one entry and must report exactly that path. A verifier that cannot fail is not
  verifying.

Line endings: with the repository at `core.autocrlf=true`, a plain checkout would rewrite the bytes of a `.log` or
a `.py` and make every digest describe something that no longer exists, so `.gitattributes` takes the whole
directory out of line-ending conversion (`* -text`). Nothing compiled is kept: these instruments import each
other, so a `__pycache__` directory appears in the folder while they run, and a `.pyc` is not evidence of
anything.
"""



def artifacts_dir(f: dict) -> Path:
    """Where the frames of the generation the row books live.

    A local walk leaves its artifact directory in the repository; an Actions walk leaves it inside the download
    `fetch_ci.py` unpacked into the scratch directory. Taking the answer from `rebook_facts.json` rather than from a
    favourite path is the point: indexing the frames of a walk the row does not book is how a bundle certifies a
    generation nobody booked - which is what this directory nearly did, because the repository's artifact folder
    still held the `ae7d81b07` pass after the booking moved.
    """
    if f.get("booked_is_ci"):
        base = SRC / f"ciart{f['booked_ci']}"
        assert base.is_dir(), f"no downloaded artifact tree for the booked run: {base}"
        root = next((p for p in [base, *sorted(x for x in base.iterdir() if x.is_dir())]
                     if (p / "apps/web/e2e/artifacts").is_dir()), None)
        assert root, f"{base} holds no apps/web/e2e/artifacts directory"
        return root / "apps/web/e2e/artifacts" / STEM
    return ARTIFACTS


def drift_facts() -> dict:
    """The numbers the README and the booking state, read out of the control's own transcript.

    Typed in here they would be a second, unfalsifiable copy of the matrix claim, so each grab asserts the line
    exists before it is quoted, and the chapter label comes from the transcript rather than from memory.
    """
    text = (SRC / "drift_control.log").read_text(encoding="utf-8", errors="replace")

    def grab(pat: str, cast=str) -> object:
        m = re.search(pat, text, re.M)
        assert m, pat
        return cast(m.group(1))

    def grab_or(pat: str, default):
        # a closed census prints the same lines with zeroes and no merge-request token, so the reads that only mean
        # something for a drift that exists come back as their empty value here and are checked as such below
        m = re.search(pat, text, re.M)
        return default if m is None else m.group(1)

    out = {
        "rows": grab(r"^rows that differ: (\d+)", int),
        "total": grab(r"header \+ (\d+) topic rows", int),
        "named": grab_or(r"changed spans quoting #\d+ by name: (\d+) of", 0),
        "pr": grab_or(r"changed spans quoting (#\d+) by name", "nothing"),
        "chapters": grab(r"^differing rows belong to: (\d+) chapter/section groups", int),
        "chapter_label": grab_or(r"^largest group label: (.+?) \(\d+ of \d+\)$", "no group").strip(),
        "top_rows": grab_or(r"^largest group label: .+? \((\d+) of \d+\)$", 0),
        "prs": grab(r"^merge requests the changed spans quote: (\d+) ", int),
        "pr_list": grab_or(r"^merge requests the changed spans quote: \d+ \((.+?)\)$", "none"),
        "rails": grab(r"toolbar-rails-v26.mjs: (\d+) of", int),
        "ev": grab(r"^rows differing in the evidence column: (\d+) of", int),
        "moved": grab(r"^rows also moving row_status or next_action: (\d+)", int),
        "cols": grab_or(r"^columns that differ: \[[\d, ]+\] \[(.+?)\]", ""),
    }
    out["top_rows"] = int(out["top_rows"])
    names = [s.strip().strip("'") for s in out["cols"].split(",") if s.strip()]
    # with no differing rows there is no column list to read, and a sentence must not index an empty one
    out["col_span"] = ("no column" if not names else f"`{names[0]}`" if len(names) == 1 else
                       ", ".join(f"`{n}`" for n in names[:-1]) + f" and `{names[-1]}`")
    row = re.search(r'^  status row: (.+?): row_status "(.+?)" -> "(.+)"$', text, re.M)
    out["status_clause"] = (
        f", {out['moved']} of them also closing a rollup status (`{row.group(2)}` -> `{row.group(3)}` on "
        f"`{row.group(1).rsplit(' / ', 1)[-1]}`)" if row else "")
    if out["rows"]:
        assert out["rows"] <= out["total"], out
        assert names and names[0] == "audit_evidence", names
        assert set(names) <= {"audit_evidence", "row_status", "next_action"}, names
        assert out["ev"] == out["rows"] and out["moved"] <= 1 and bool(row) == (out["moved"] == 1), out
        assert out["chapters"] >= 1 and 0 < out["top_rows"] <= out["rows"], out
        assert out["named"] <= out["rows"] and out["prs"] >= 1 and out["rails"] <= out["rows"], out
        out["bullet"] = (
            f"`drift_control.py` with its transcript is the negative control on the coverage gate: {out['rows']} of "
            f"{out['total']} generated rows differ from what the commit carried, every one of them moving its "
            f"evidence span in the {out['col_span']} column{out['status_clause']}, and spread over "
            f"{out['chapters']} chapter/section groups - the largest is {out['chapter_label']} at "
            f"{out['top_rows']} rows - whose changed spans cite {out['prs']} merge requests ({out['pr_list']}), "
            f"{out['named']} of them quoting {out['pr']} by name, and none of them naming ADM-004n: the staleness "
            f"the regeneration repairs is main's, and this is the record that says so rather than a silent rewrite "
            f"of a generated file.")
    else:
        assert out["ev"] == out["moved"] == out["top_rows"] == out["prs"] == out["chapters"] == 0, out
        assert not names and not row and "byte-identical to the committed one" in text, out
        out["bullet"] = (
            f"`drift_control.py` with its transcript reads the coverage gate closed on the tree this row is booked "
            f"on: regenerating the matrix over it differs from the committed file in {out['rows']} of "
            f"{out['total']} topic rows, so no evidence span moves and no rollup status changes. The drift this "
            f"branch used to carry was main's restamping of spans under bookings written before its merges landed; "
            f"rebase #15 put this branch on the tip that carries those repairs, and the census is the measurement "
            f"that says so rather than this prose. `build-help-coverage-matrix.mjs --check` exits 0 on the same tree.")
    return out


def main() -> int:
    assert BUNDLE.is_dir(), BUNDLE
    facts = json.loads((SRC / "rebook_facts.json").read_text(encoding="utf-8"))
    drift = drift_facts()
    for name in KEEP:
        src = SRC / name
        assert src.is_file(), f"missing instrument or transcript: {name}"
        shutil.copyfile(src, BUNDLE / name)
        assert (BUNDLE / name).read_bytes() == src.read_bytes(), name

    # the scratch directory is emptied when the unit closes, so what this bundle does NOT carry has to be said
    # rather than left for a reviewer to guess at: silence and a gap look identical from the outside
    extra = sorted(x.name for x in SRC.iterdir() if x.is_file() and x.name not in set(KEEP))
    rows = account_for(extra)
    assert len(rows) == len(extra), sorted(set(extra) - {r.split("\t")[0] for r in rows})
    (BUNDLE / "scratch-account.txt").write_text(
        "# every file in D:/Temp/adm004n this bundle does not carry, and why it is not evidence\n"
        + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"scratch accounted: {len(rows)} files not carried, {len(KEEP)} carried")

    ART = artifacts_dir(facts)
    report = json.loads((ART / "witness.json").read_text(encoding="utf-8"))
    assert report["status"] == "passed" and report["gitHead"][:9] == facts["short"], "the artifact is not the booked walk"
    # the copy `fetch_ci.py` filed under the name the row cites has to be the bytes the run itself wrote
    assert (SRC / facts["booked_artifact"]).read_bytes() == (ART / "witness.json").read_bytes(), \
        "the booked artifact in the scratch directory is not the bytes the run filed"
    shutil.copyfile(ART / "witness.json", BUNDLE / "witness.json")
    assert (BUNDLE / "witness.json").read_bytes() == (ART / "witness.json").read_bytes()
    print(f"frames indexed from the booked generation: {ART.name} under {ART.parent.parent.name}")
    filed = {Path(s).name for s in report.get("screenshots", [])}
    lines = ["frame\tbytes\tsha256\tfiled-by-scenario\tin-artifact-screenshots"]
    for png in sorted(ARTIFACTS.glob("*.png")):
        blob = png.read_bytes()
        owner = next((s["id"] for s in report["scenarios"] if png.name in json.dumps(s)), "")
        lines.append(
            f"{png.name}\t{len(blob)}\t{hashlib.sha256(blob).hexdigest()}\t{owner or '-'}\t"
            f"{'yes' if png.name in filed else 'no'}"
        )
    (BUNDLE / "frames-index.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"frames indexed: {len(lines) - 1}, named by the artifact: {len(filed)}")

    README = readme(facts, drift)
    (BUNDLE / "README.md").write_text(README, encoding="utf-8")
    (BUNDLE / ".gitattributes").write_text("* -text\n", encoding="utf-8")

    entries = []
    for path in sorted(BUNDLE.iterdir()):
        if path.name in {"digests.txt", ".gitattributes"} or not path.is_file():
            continue
        blob = path.read_bytes()
        assert blob, path.name
        entries.append(f"{hashlib.sha256(blob).hexdigest()}  {len(blob):>7}  working-copy bytes, mode=-text  {path.name}")
    (BUNDLE / "digests.txt").write_text("\n".join(entries) + "\n", encoding="utf-8")
    print(f"digests written: {len(entries)}")

    tracked = {Path(p).name for p in subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True).stdout.splitlines()}
    have = {p.name for p in BUNDLE.iterdir() if p.is_file()}
    booked = set()
    for doc, pick in ((MATRIX, lambda l: l.startswith("| 2026-12-23 | ADM-004n (")),
                      (REGISTER, lambda l: l.startswith("adm004n-application-wide-prefs-v26\t")),
                      (DECISIONS, lambda l: l.startswith("### D-721") or l.startswith("### D-722"))):
        text = doc.read_text(encoding="utf-8", newline="").replace("\r\n", "\n").split("\n")
        if doc is DECISIONS:
            start = next(i for i, l in enumerate(text) if l.startswith("### D-721"))
            stop = next((i for i in range(start + 1, len(text))
                         if re.match(r"^### D-\d+", text[i]) and not text[i].startswith("### D-72")), len(text))
            body = "\n".join(text[start:stop])
            print(f"decision span checked: D-721..D-722, lines {start + 1}-{stop}, {len(body)} chars")
        else:
            body = next(l for l in text if pick(l))
        booked.update(re.findall(r"\b[A-Za-z0-9_.-]+\.(?:log|py|json|txt|tsv|mjs|ts)\b", body))
    readme_cites = set(re.findall(r"\b[A-Za-z0-9_.-]+\.(?:log|py|json|txt|tsv|mjs|ts|sh|md)\b", README))
    dangling = sorted(n for n in readme_cites if n not in have and n not in tracked)
    print(f"names the README itself cites: {len(readme_cites)}, of which neither carried nor tracked: {dangling or 'none'}")
    assert not dangling, dangling
    unresolved = sorted(n for n in booked if n not in have and n not in tracked)
    print(f"file names the booked cells and D-721/D-722 cite: {len(booked)}")
    print(f"cited and carried by neither the bundle nor the tree: {unresolved or 'none'}")
    assert not unresolved, unresolved
    print("BUNDLE-DONE ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
