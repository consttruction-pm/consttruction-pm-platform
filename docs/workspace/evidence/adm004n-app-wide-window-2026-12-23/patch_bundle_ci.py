"""ADM-004n: teach bundle.py that the booking is an Actions witness, not the local walk.

Three things were written while the booking was a local pass and are false now that it is run 51328166350: the frames
are indexed out of the repository's gitignored artifact directory, which still holds the walk at `ae7d81b07`; the
README says the booked walk is `witness_final.log` and that `final_pass.sh` is why no transcript comes from another
tree; and the byte-twin the "one artifact under two names" sentence leans on is looked for against
`witness_final.json` instead of against the booked artifact. The patch makes the bundle read the booking out of
`rebook_facts.json` - the table the row and the header already read - carries the three CI witnesses with their
preview request log, `legs_head.log` and the instruments that produced them, accounts for the leftovers those passes
created, and corrects the four README sentences that name the superseded booking.

Applied by: `py -3 patch_bundle_ci.py`, before `bundle.py`.
"""

from pathlib import Path

P = Path("D:/Temp/adm004n/bundle.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str) -> None:
    global t
    assert t.count(old) == 1, f"{tag}: {t.count(old)} matches"
    t = t.replace(old, new)
    print("applied", tag)


sub(
    r'''ARTIFACTS = REPO / "apps/web/e2e/artifacts/adm004n-application-wide-prefs-v26"
''',
    r'''STEM = "adm004n-application-wide-prefs-v26"
ARTIFACTS = REPO / "apps/web/e2e/artifacts" / STEM
''',
    "stem-constant",
)

sub(
    r'''def drift_facts() -> dict:''',
    r'''def artifacts_dir(f: dict) -> Path:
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


def drift_facts() -> dict:''',
    "artifacts-dir-helper",
)

sub(
    r'''    report = json.loads((ARTIFACTS / "witness.json").read_text(encoding="utf-8"))
    assert report["status"] == "passed" and report["gitHead"][:9] == facts["short"], "the artifact is not the booked walk"
    shutil.copyfile(ARTIFACTS / "witness.json", BUNDLE / "witness.json")
    assert (BUNDLE / "witness.json").read_bytes() == (ARTIFACTS / "witness.json").read_bytes()
''',
    r'''    ART = artifacts_dir(facts)
    report = json.loads((ART / "witness.json").read_text(encoding="utf-8"))
    assert report["status"] == "passed" and report["gitHead"][:9] == facts["short"], "the artifact is not the booked walk"
    # the copy `fetch_ci.py` filed under the name the row cites has to be the bytes the run itself wrote
    assert (SRC / facts["booked_artifact"]).read_bytes() == (ART / "witness.json").read_bytes(), \
        "the booked artifact in the scratch directory is not the bytes the run filed"
    shutil.copyfile(ART / "witness.json", BUNDLE / "witness.json")
    assert (BUNDLE / "witness.json").read_bytes() == (ART / "witness.json").read_bytes()
    print(f"frames indexed from the booked generation: {ART.name} under {ART.parent.parent.name}")
''',
    "frames-from-booked",
)

sub(
    r'''    # the CI witness of the same harness: the second generation that makes the tally comparison repeatable, since the
    # local final and the last run are one artifact under two names
    "witness_ci51310474236.json", "witness_ci51310474236.log",
''',
    r'''    # the CI witnesses of the same harness: one product, three heads, one lane. The booking is the last of them and
    # `witness_final.json` is the pass that disagrees, which is what the header rule needs both sides for.
    # `legs_head.log` prints the checkout the contract legs ran on, and `preview_ci51328166350.log` is the served
    # traffic of the booked walk, so the lane that produced the booking is checkable apart from this prose.
    "witness_ci51310474236.json", "witness_ci51310474236.log",
    "witness_ci51320608687.json", "witness_ci51320608687.log",
    "witness_ci51328166350.json", "witness_ci51328166350.log", "preview_ci51328166350.log",
    "legs_head.log", "fetch_ci.py", "rebook_facts.log",
    # instruments that each edited one this bundle already ships, so the restamp chain is re-runnable rather than
    # remembered: the booking move, the provenance rule, the drift columns, the PR text, the two verifiers
    "patch_booking.py", "patch_provenance.py", "fix_patch_provenance.py", "fix2_provenance.py",
    "patch_prbody.py", "patch_drift_docs.py", "patch_legs_provenance.py", "patch_verify_claims.py",
''',
    "keep-additions",
)

sub(
    r'''    (r"plan\.md", "the unit plan, which the row does not cite"),
]
''',
    r'''    (r"plan\.md", "the unit plan, which the row does not cite"),
    (r"(legs|plants|selectors|typecheck|witness)_final_ae7d81b07\.log",
     "archives of the pass taken at the head rebase #14 rewrote out of the branch: the `*_final.log` files the row "
     "cites are those same bytes under their working name, an identity `rebook_facts.py` reads rather than remembers, "
     "which is why the row names the transcript and not the sha"),
    (r"(builder_final|header_walk|rebook_docs|verify_head_claims)\.log",
     "stdout of an instrument this bundle ships: the file each one wrote is the measurement, and this is a copy of "
     "its print"),
    (r"(matrix|coverage_md)_head_\w+\.(tsv|md)",
     "HEAD-side snapshots the drift control read before the working copy was regenerated; `drift_control.log` is the "
     "census taken over them"),
    (r"witness_run_watch\.log",
     "the poller that waited for the Actions run to finish; the run's own artifact and transcript are the booking"),
    (r"ram_watch_live\.log",
     "the host-memory reading that decided when a pass could start, which measures the machine rather than the unit"),
]
''',
    "not-kept-additions",
)

sub(
    r'''    fin = (SRC / "witness_final.json").read_bytes()
''',
    r'''    # the byte-twin is a property of the booking, not of `witness_final.json`: while the row booked a local walk the
    # copy `final_pass.sh` made and the run it copied were one artifact, and now that the booking is an Actions
    # witness there is no local twin to find, so the README has to name the disagreement instead.
    fin = (SRC / (f["booked_artifact"] if f.get("booked_is_ci") else "witness_final.json")).read_bytes()
''',
    "twin-against-booking",
)

sub(
    r'''        if twin else
        "The surviving artifacts are separate generations, and `read_marks.py` prints each one's head, source blobs "
        "and paint/mark/gap triple into `marks-census.log` rather than leaving the comparison to this prose."
    )
''',
    r'''        if twin else (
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
''',
    "twin-note-ci-branch",
)

sub(
    r'''  `witness_final.log` and `witness_final.json` in this directory and takes the head sha out of it altogether,
''',
    r'''  at the booked transcript and artifact in this directory (`{f['booked_log']}` beside `{f['booked_artifact']}`) and
  takes the head sha out of it altogether,
''',
    "header-walk-sentence",
)

sub(
    r'''  The booked walk is `witness_final.log` at
  `{f['short']}`, whose `witness.json` is kept here beside `witness_final.json`; `frames-index.txt` lists the
  screenshots that run filed by name, size and sha256 without shipping the pixels.
''',
    r'''  The booked walk is
  `{f['booked_log']}` at `{f['short']}` ({f['booked_from']}), whose artifact is kept here both as
  `{f['booked_artifact']}` and, under the name the row cites, as `witness.json`; the local walk that found this
  unit's three product defects ships beside it as `witness_final.log` with `witness_final.json`, booked as the earlier
  pass it is. `frames-index.txt` lists the screenshots the booked run filed by name, size and sha256 without shipping
  the pixels.
''',
    "booked-walk-sentence",
)

sub(
    r'''- `final_pass.sh` is how the booked generation was produced in one serial chain — build, walk, typecheck, contract
  legs, selector audits, plants — so no transcript in this directory comes from a tree other than `{f['short']}`.
''',
    r'''- `final_pass.sh` is how the local generations were produced in one serial chain — build, walk, typecheck, contract
  legs, selector audits, plants — which is why each local transcript prints the head it measured instead of relying
  on the booking to remember it. That matters more than once: the contract legs and the plants ran on checkouts the
  rebases rewrote out of the branch, so the row cites `legs_head.log`, `plants_final.log` and `typecheck_final.log`
  rather than a sha a reviewer cannot open from this PR, and `verify_head_claims.py` fails any booked place that
  prints a commit token which is not an ancestor of the head being merged.
- `fetch_ci.py` is how an Actions witness becomes a booking: `gh run download` nests the artifact directory or
  flattens it depending on how the run packed the archive, the transcript is `<stem>.mjs.log` beside the harness
  directory rather than inside it, and the script copies the pair into the scratch directory under the names
  `rebook_facts.py` looks for, prints what each one claims, and refuses a run whose `gitHead` is not the commit it
  says it served. Three such witnesses ship here, one per head this unit's booking moved across, with the preview
  request log of the booked one.
''',
    "final-pass-and-fetch",
)

sub(
    r'''  itself still sits uncollected in the store.
''',
    r'''  itself still sits uncollected in the store. It also asks each booked place for the citation that place actually
  makes - the matrix row for the three product blobs beside the sentence that claims them, the register row for the
  head and witness it books, the decision entries for bundle transcripts only - so a template that starts quoting a
  head sha in the prose lane that is meant to outlive a rebase fails here instead of landing.
''',
    "verify-claims-bullet",
)

P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("bundle.py carries the Actions booking")
