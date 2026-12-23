"""ADM-004n: let the harness header book the Actions witness rather than the local walk.

A rebase rewrote the branch's own shas, so the served walk that ran before it is no longer a witness of the tree the
row is booked on: its head does not resolve against the rebased branch, and 47 files under `apps/web/` differ between
the tree it served and this one. The Actions lane served the same harness at a head whose `apps/web/` tree is
byte-identical to HEAD's, so that run is now the booking, and three things in `header_walk.py` have to follow it:

* which artifact the header's constants are verified against,
* which transcript the repaint-gap census reads as "the booked run", and
* what the header's own pointer bullet names as the booked walk.

The census rule moves with it: a numbered local pass is excluded from the "earlier runs" only when it is the *same
generation as the booking*, which is what the booked artifact's bytes decide - so a booking that is a CI run leaves
every local pass in the census, and the copy `final_pass.sh` leaves beside a numbered run still counts once.

Applied by: `py -3 patch_header_walk.py`, then `py -3 header_walk.py` (which rewrites the comment spans), then
`py -3 rebook_docs.py`.
"""

from pathlib import Path

import re

P = Path("D:/Temp/adm004n/header_walk.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str) -> None:
    global t
    assert t.count(old) == 1, f"{tag}: {t.count(old)} matches"
    t = t.replace(old, new)
    print("applied", tag)


# 1. the census takes the booking's transcript and the booking's generation from the instrument that chose them
sub(
    'def gap_census() -> tuple[list[int], list[int], int, list[int]]:',
    'def gap_census(booked_log: Path, booked_art: Path) -> tuple[list[int], list[int], int, list[int]]:',
    "signature",
)
sub(
    """    `witness_final.log` is the booked run and is counted apart from the earlier ones. A CI witness transcript
    (`witness_ci*.log`, downloaded from the Actions lane rather than run on this machine) is counted apart too: the
    header's sentence enumerates runs, and a workflow id is not a run number a reader can place in the sequence.
    \"\"\"
    need, clean, booked, ci = [], [], None, []
    # the booked generation is often also a numbered run, because `final_pass.sh` copies the artifact out of the walk's
    # own directory; counting that transcript in the census would credit the booked run with being an earlier one
    fin = (SRC / "witness_final.json").read_bytes() if (SRC / "witness_final.json").exists() else None
    twin = next((int(re.search(r"\\d+", p.name).group()) for p in sorted(SRC.glob("witness_run*.json"))
                 if fin and p.read_bytes() == fin), None)""",
    """    The booked transcript is whichever served walk the row books (`rebook_facts.py` chooses it and prints it into
    `rebook_facts.json`), and it is counted apart from the earlier ones. A witness transcript from the Actions lane is
    counted apart too when it is not the booking: the header's sentence enumerates runs, and a workflow id is not a
    run number a reader can place in the sequence.
    \"\"\"
    need, clean, booked, ci = [], [], None, []
    # a numbered run is the same generation as the booking when its artifact is byte-identical to the booked one,
    # which is what `final_pass.sh` leaves behind when it copies the artifact out of the walk's own directory;
    # counting that transcript in the census would credit the booked pass with being an earlier one
    fin = booked_art.read_bytes() if booked_art.exists() else None
    twin = next((int(re.search(r"\\d+", p.name).group()) for p in sorted(SRC.glob("witness_run*.json"))
                 if fin and p.read_bytes() == fin), None)""",
    "census-doc",
)
sub(
    """        if path.name == "witness_final.log":
            booked = n
            continue
        if not re.fullmatch(r"witness_run\\d+\\.log", path.name):
            ci.append(n)
            continue""",
    """        if path.name == booked_log.name:
            booked = n
            continue
        if not re.fullmatch(r"witness_run\\d+\\.log", path.name):
            if path.name.startswith("witness_ci"):
                ci.append(n)
            continue""",
    "census-buckets",
)

# 2. the header's pointer bullet names the booked witness, and says where the local walk that found the defects sits
sub(
    """        f"- the booked green walk is `witness_final.log` in `{BUNDLE_DIR}`, beside its artifact "
        "`witness_final.json` (`npm run build` runs first because `witness-boot.mjs` does not build, so the "
        "report's gitHead and testedCodeSha are the same commit). Neither the head sha nor the run's own tallies are "
        "copied into this comment: the sha is the first field of that artifact and the tallies are printed into it by "
        "the pass, so quoting either here would give a moving fact a second home that no gate keeps honest\"""",
    """        f"- the booked green walk is {BOOKED_WITNESS} in `{BUNDLE_DIR}`, beside its artifact "
        f"`{BOOKED_ART}` (the lane runs `npm run build` before the harness because `witness-boot.mjs` does not build, "
        "so the report's gitHead and testedCodeSha are the same commit). The served walk this unit found its three "
        "defects on ships beside it as `witness_final.log` with `witness_final.json`, counted among the earlier passes "
        "rather than as the booking. Neither the head sha nor the run's own tallies are copied into this comment: the "
        "sha is the first field of that artifact and the tallies are printed into it by the pass, so quoting either "
        "here would give a moving fact a second home that no gate keeps honest\"""",
    "pointer-bullet",
)
sub(
    '    for token in ("the booked green walk is `witness_final.log`", f"`{BUNDLE_DIR}`",',
    '    for token in (f"the booked green walk is {BOOKED_WITNESS}", f"`{BUNDLE_DIR}`",',
    "token-check",
)

# 3. module-level resolution of the booking, used by the bullet text, the artifact the constants are checked against
#    and the census
sub(
    "def main() -> int:\n    art = json.loads((SRC / \"witness_final.json\").read_text(encoding=\"utf-8\"))",
    """def booking() -> tuple[Path, Path, str]:
    \"\"\"Which served walk the row books, taken from the instrument that chose it.

    `rebook_facts.py` selects the booking among every artifact in the scratch directory by the rule the row claims -
    nothing under `apps/web/` differing between the served head and HEAD but this harness's comment block - so the
    header must not pick its own favourite by filename or it would verify its sentences against a different walk than
    the one the register cites.
    \"\"\"
    f = SRC / "rebook_facts.json"
    if f.is_file():
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("booked_artifact"):
            return SRC / d["booked_artifact"], SRC / d["booked_log"], d.get("booked_from", "")
    return SRC / "witness_final.json", SRC / "witness_final.log", "the local walk in the scratch directory"


BOOKED_ART_PATH, BOOKED_LOG_PATH, BOOKED_FROM = booking()
BOOKED_ART = BOOKED_ART_PATH.name
BOOKED_WITNESS = f"`{BOOKED_LOG_PATH.name}`"


def main() -> int:
    art = json.loads(BOOKED_ART_PATH.read_text(encoding="utf-8"))""",
    "booking-helper",
)
sub(
    "    need, clean, booked_gap, ci_gaps = gap_census()",
    "    need, clean, booked_gap, ci_gaps = gap_census(BOOKED_LOG_PATH, BOOKED_ART_PATH)",
    "census-call",
)
sub(
    '    print(f"booked walk: witness_final.log, artifact head {art[\'gitHead\'][:9]} == testedCodeSha")',
    """    print(f"booked walk: {BOOKED_LOG_PATH.name} ({BOOKED_FROM}), artifact {BOOKED_ART} head "
          f"{art['gitHead'][:9]} == testedCodeSha; HEAD is {subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, "
          "capture_output=True, text=True).stdout.strip()[:9]}")""",
    "booked-print",
)

P.write_text(t, encoding="utf-8", newline="")
print("header_walk.py retargeted")
