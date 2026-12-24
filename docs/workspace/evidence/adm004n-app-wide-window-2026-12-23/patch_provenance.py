"""ADM-004n: put the booking's provenance into the instruments instead of into memory.

Two things moved when the branch was rebased. The row books the Actions witness now, so every sentence that says
"local served witness", "the bundle was rebuilt", "no CI witness run number yet" describes the pass it no longer
books. And the contract legs split by date: `legs_final.log`/`selectors_final.log` were re-run on this checkout
(`legs_head.log` records the head beside the two exit codes), while `plants_final.log` and `typecheck_final.log` are
byte-identical to the copies taken at a head the rebased branch does not carry - so a row that cites them at
$short would be citing a commit nobody can reach, which is the same mistake the row-sync gate calls
`earlier claim on a head nobody can reach`.

The fix is measured rather than reworded: `rebook_facts.py` reads the legs head out of `legs_head.log`, checks the
three blobs the plant transcript prints against the blobs HEAD carries, and counts the earlier typecheck transcripts
that are byte-identical to the booked one; `rebook_docs.py` then branches its witness wording on `booked_is_ci` and
names the plant/typecheck evidence by transcript, which is what a reviewer can open.

Applied by: `py -3 patch_provenance.py`, then `py -3 rebook_facts.py`, then `py -3 rebook_docs.py`.
"""

from pathlib import Path

# ------------------------------------------------------------------ rebook_facts.py
P = Path("D:/Temp/adm004n/rebook_facts.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str, body: str) -> str:
    assert body.count(old) == 1, f"{tag}: {body.count(old)} matches"
    print("applied", tag)
    return body.replace(old, new)


t = sub(
    '    assert "restored byte-identically" in plants\n    dialog_legs = counts(OUT / "legs_final.log")',
    '    assert "restored byte-identically" in plants\n'
    '    # which head each local transcript measured, because a rebase moves the head a run was taken at. The two\n'
    '    # light legs write their own record; the plant and typecheck transcripts carry no head line, so what the row\n'
    '    # can lean on is what they print: the plant transcript names the three blobs it reddened, and the archive\n'
    '    # copies taken before the rebase are byte-identical to them.\n'
    '    m_legs = re.search(r"^head=(\\w{9})", (OUT / "legs_head.log").read_text(encoding="utf-8", errors="replace"), re.M)\n'
    '    assert m_legs, "legs_head.log prints no head"\n'
    '    legs_run_head = m_legs.group(1)\n'
    '    plant_blobs = dict(re.findall(r"(main\\.ts|workspace-administration(?:\\.test)?\\.ts) sha (\\w{9})", plants))\n'
    '    assert len(plant_blobs) == 3, plant_blobs\n'
    '    for rel, sha in sorted(plant_blobs.items()):\n'
    '        at_head = git("rev-parse", f"HEAD:apps/web/src/{rel}").stdout.strip()[:9]\n'
    '        assert at_head == sha, (rel, sha, at_head)\n'
    '    pb = (OUT / "plants_final.log").read_bytes()\n'
    '    plants_prior = next((re.search(r"_(\\w{9})\\.log$", p.name).group(1)\n'
    '                         for p in sorted(OUT.glob("plants_final_*.log")) if p.read_bytes() == pb), "")\n'
    '    assert plants_prior and plants_prior not in commits, ("the plant archive names no lost head", plants_prior)\n'
    '    tc = (OUT / "typecheck_final.log").read_bytes()\n'
    '    typecheck_twins = sum(1 for p in OUT.glob("typecheck_run*.log") if p.read_bytes() == tc)\n'
    '    print(f"legs/selectors measured at {legs_run_head}; plants/typecheck byte-identical to the copies taken at "\n'
    '          f"{plants_prior}, a head this branch no longer carries, on three product blobs HEAD still carries; "\n'
    '          f"typecheck clean with {typecheck_twins} identical earlier transcripts")\n'
    '    dialog_legs = counts(OUT / "legs_final.log")',
    "provenance", t,
)
t = sub(
    '        "plants": {"red": plants.count("RED: "), "still_green": plants.count("STILL GREEN"), "skip": plants.count("SKIP ")},\n',
    '        "plants": {"red": plants.count("RED: "), "still_green": plants.count("STILL GREEN"), "skip": plants.count("SKIP ")},\n'
    '        "legs_run_head": legs_run_head, "plants_prior_head": plants_prior, "typecheck_twins": typecheck_twins,\n'
    '        "plant_blob_line": " ".join(plant_blobs[k] for k in sorted(plant_blobs)),\n',
    "facts-keys", t,
)
P.write_text(t, encoding="utf-8", newline="")
compile(t, str(P), "exec")

# ------------------------------------------------------------------ rebook_docs.py
D = Path("D:/Temp/adm004n/rebook_docs.py")
d = D.read_text(encoding="utf-8")

d = sub(
    'c, r = f["commits"], f["roles"]\nby_subject = {v: k for k, v in c.items()}',
    'c, r = f["commits"], f["roles"]\nby_subject = {v: k for k, v in c.items()}\n'
    '# the booking names a lane, and the lane decides how the witness is described: the row may not say "local" about\n'
    '# a run that happened in Actions, nor "no CI run number yet" once the CI run is the booking itself\n'
    'CI_BOOK = bool(f.get("booked_is_ci"))\n'
    'f["build_reason"] = ("the lane runs npm run build before the harness" if CI_BOOK else "the bundle was rebuilt before the walk")\n'
    'f["witness_log"] = f.get("booked_log", "witness_final.log")\n'
    'f["witness_art"] = f.get("booked_art", f.get("booked_artifact", "witness_final.json"))\n'
    'f["status_tail"] = (\n'
    '    f"on the Actions lane\'s served witness of run {f[\'booked_ci\']} at {f[\'short\']}, stamped onto that run\'s artifact "\n'
    '    "by the row-sync gate" if CI_BOOK else f"on a local served witness at {f[\'short\']} with the CI stamp to follow")\n'
    'f["no_claim_ci"] = (\n'
    '    "a second served walk on this machine at the booked head (the lane carries it; the local legs stay "\n'
    '    "measured on the checkout)" if CI_BOOK else "no CI witness run number yet, which the register row carries "\n'
    '    "once the lane\'s Actions leg is green")',
    "lane-branch", d,
)
d = sub(
    'EVIDENCE = Template(\n'
    '    "local served witness on $short (bundle rebuilt at that head with npm run build; transcript witness_final.log "\n'
    '    "and the witness.json artifact in " + BUNDLE + ")"\n'
    ')',
    'EVIDENCE = Template(\n'
    '    ("Actions witness of run $booked_ci on $short, on a tree whose apps/web/ bytes are this row\'s: transcript "\n'
    '     "$witness_log beside artifact $witness_art and the frames in " + BUNDLE + " (the lane runs npm run build "\n'
    '     "before the harness, so gitHead and testedCodeSha are the same commit); the local walk that found this "\n'
    '     "unit\'s defects ships beside it as witness_final.log with witness_final.json"\n'
    '     if CI_BOOK else\n'
    '     "local served witness on $short (bundle rebuilt at that head with npm run build; transcript witness_final.log "\n'
    '     "and the witness.json artifact in " + BUNDLE + ")")\n'
    ')',
    "evidence-cell5", d,
)
d = sub(
    "the same commit, because the bundle was rebuilt before the walk:",
    "the same commit, because $build_reason:",
    "note-lane", d,
)
d = sub(
    '    "$stem registered VERIFIED $passed+$failed-$scenarios on a local served witness at $short with the CI stamp to "\n'
    '    "follow"\n',
    '    "$stem registered VERIFIED $passed+$failed-$scenarios $status_tail"\n',
    "status-tail", d,
)
d = sub(
    '    "apps/web/e2e/harness-selectors.test.mjs (`selectors_final.log`, $selector_legs_base at the base too because "\n'
    '    "this unit adds no audit of its own), npm run typecheck clean "\n'
    '    "(`typecheck_final.log`), and nine mutation plants (`mutate_dialog.py` with `plants_final.log` at $short and "\n'
    '    "`plants_run26.log` at the head the first walk served) each reddening named legs with $still_green STILL GREEN "\n'
    '    "and $skip SKIP, restored byte-identically ($phrase_after_walk: main.ts $blob_main, "\n',
    '    "apps/web/e2e/harness-selectors.test.mjs (`selectors_final.log`), both measured on this checkout at "\n'
    '    "$legs_run_head - `legs_head.log` keeps that record beside the two exit codes, $selector_legs_base selector "\n'
    '    "audits at the base too because this unit adds no audit of its own. The typecheck and the nine mutation "\n'
    '    "plants ran before the last rebase, on a head the rebased branch does not carry, so the row cites them by "\n'
    '    "transcript rather than by sha: `typecheck_final.log` is `tsc --noEmit` printing no diagnostics, byte-identical "\n'
    '    "to the $typecheck_twins earlier typecheck transcripts in $BUNDLE_REF, and `plants_final.log` prints the three "\n'
    '    "product blobs it reddened ($plant_blob_line), which are the three this tree carries - `plants_run26.log` "\n'
    '    "being the same nine reddening from the head the first walk served. Each plant reddened named legs with "\n'
    '    "$still_green STILL GREEN and $skip SKIP, restored byte-identically ($phrase_after_walk: main.ts $blob_main, "\n',
    "legs-prose", d,
)
d = sub(
    '    "evidence, one preview and one browser at gitHead $short with testedCodeSha $tested, the "\n'
    '    "bundle rebuilt first because witness-boot.mjs does not build (transcript witness_final.log, artifact and "\n'
    '    "frames indexed in the evidence bundle): 01 the reserved tab paints an unwritten row',
    '    "evidence, one preview and one browser at gitHead $short with testedCodeSha $tested, the "\n'
    '    "tree built first because witness-boot.mjs does not build (transcript $witness_log, artifact $witness_art and "\n'
    '    "frames indexed in the evidence bundle): 01 the reserved tab paints an unwritten row',
    "served-prose", d,
)
d = sub(
    '    "$BUNDLE_REF). What this row does not claim: no CI witness run number yet, which the register row carries "\n'
    '    "once the lane\'s Actions leg is green, and no VERIFIED status for line ADM-004, because Industry, Data "',
    '    "$BUNDLE_REF). What this row does not claim: $no_claim_ci, and no VERIFIED status for line ADM-004, because Industry, Data "',
    "no-claim", d,
)

D.write_text(d, encoding="utf-8", newline="")
compile(d, str(D), "exec")
print("booking provenance wired")
