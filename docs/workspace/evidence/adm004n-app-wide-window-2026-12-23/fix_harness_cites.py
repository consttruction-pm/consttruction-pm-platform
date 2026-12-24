"""ADM-004n: make the harness's own citations resolvable, then prove every one of them is.

The harness header cites three files by scratch path. Two of them (`view_currency_probe.py`,
`persona_probe.py`) are instruments this unit ships in its evidence bundle, so the honest name is the bundle's, not
the folder that disappears when the unit closes; the third (`D:\\Temp\\row84\\cs-1.log`) is another unit's
measurement transcript, and that folder is gone, so the sentence keeps its attribution to ADM-004d and ADM-004l and
drops the path rather than pointing a reviewer at nothing.

Comment-only by construction: the script matches whole comment fragments, never a line of code, and after the
replacement it extracts every file name the header cites and checks each against the bundle directory or the git
index, so "resolvable" is a measured word here and not an intention.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
HARN = REPO / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs"
BUNDLE_DIR = "docs/workspace/evidence/adm004n-app-wide-window-2026-12-23"

PAIRS = [
    (
        "(ADM-004d, D:\\\\Temp\\\\row84\\\\cs-1.log, re-used by ADM-004l): a successful save runs",
        "(ADM-004d, re-used by ADM-004l; the transcript that first run filed was a scratch file and is not in "
        "the tree, so the shape is re-measured here by `count_marks.py`): a successful save runs",
    ),
    (
        "(D:/Temp/adm004n/view_currency_probe.py, 2026-12-23).",
        f"(`view_currency_probe.py` in {BUNDLE_DIR}, 2026-12-23).",
    ),
    (
        "(D:/Temp/adm004n/persona_probe.py):",
        f"(`persona_probe.py` in {BUNDLE_DIR}):",
    ),
    # the second generation of the same defect, caught after the instrument that reports existed. The first pass of
    # this script wrote `count_marks.py` into that sentence because `read_marks.py` was not written yet, and
    # `count_marks.py` is the patcher that made the harness file the tally: a reviewer who opened it found code that
    # edits the observer, not code that reads a result. So the citation moves to the reporter, and the claim it
    # supports - that the notice shape is re-measured here rather than inherited from ADM-004d - is left intact.
    (
        "the tree, so the shape is re-measured here by `count_marks.py`): a successful save runs",
        "the tree, so the shape is re-measured by the tally this harness files, which `read_marks.py` in the "
        "evidence directory prints out of the artifact): a successful save runs",
    ),
]


def main() -> int:
    raw = HARN.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")
    applied = 0
    for old, new in PAIRS:
        if old not in text:
            assert text.count(new) == 1, f"neither the old nor the new fragment is in the file: {old[:40]!r}"
            continue
        assert text.count(old) == 1, f"expected exactly one match for {old[:40]!r}, found {text.count(old)}"
        assert "\n" not in new, "a replacement fragment must not introduce a line break"
        text = text.replace(old, new)
        applied += 1
    if applied:
        HARN.write_bytes(text.replace("\n", nl).encode("utf-8"))
    # compare bytes to bytes: `raw` is decoded text, so counting it against the file's length prints a
    # difference on any file holding a non-ASCII character, which reads as an edit that did not happen
    before_bytes = HARN.read_bytes()
    assert applied == 0 or before_bytes != raw.encode("utf-8")
    print(f"{HARN.name}: {applied} citation(s) re-pointed, {len(before_bytes)} bytes on disk, "
          f"{len(raw)} characters of text")

    # nothing in this file may still name a scratch directory
    left = re.findall(r"D:[/\\\\]+Temp[/\\\\][^\s`'\")]+", text)
    print(f"scratch paths still in the harness: {left or 'none'}")
    assert not left, left

    # and every file name the harness cites has to exist in the tree or in this unit's bundle: a name that is
    # neither tracked nor sitting in the scratch folder that bundle.py copies from is a citation to nothing
    cited = set(re.findall(r"`?([A-Za-z0-9_.-]+\.(?:py|ts|tsx|mjs|md|txt|log|json))`?", text))
    tracked = {Path(t).name for t in subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True).stdout.splitlines()}
    staged = {p.name for p in Path("D:/Temp/adm004n").iterdir() if p.is_file()}
    # bundle.py writes these four into the bundle directory when it runs, so a citation to them resolves after the
    # booking commit even though the folder holds only its instruments until then
    produced = {"witness.json", "frames-index.txt", "README.md", "digests.txt"}
    bundled = {p.name for p in (REPO / BUNDLE_DIR).iterdir() if p.is_file()} if (REPO / BUNDLE_DIR).is_dir() else set()
    dangling = sorted(n for n in cited if n not in tracked and n not in staged and n not in bundled and n not in produced)
    print(f"file names the harness cites: {len(cited)}; tracked in the tree: {len(cited & tracked)}, "
          f"in or bound for the bundle: {len(cited & (staged | bundled | produced))}")
    print(f"unresolved: {dangling or 'none'}")
    assert not dangling, dangling
    diff = subprocess.run(["git", "diff", "--stat", "--", str(HARN.relative_to(REPO))], cwd=REPO, capture_output=True, text=True).stdout.strip()
    print(f"diff stat: {diff}")
    print("FIX-HARNESS-CITES ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
