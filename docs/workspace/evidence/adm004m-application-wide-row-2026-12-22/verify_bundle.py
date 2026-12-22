"""Independent re-verification of the ADM-004m bundle's digests.txt against the git index.

bundle.py writes the digests and does its own check; a checker written by the same author in the same run proves
little. This instrument reads digests.txt as a stranger would: for every recorded line it takes the *index* blob
(`git show :<path>`, forward-slash path form - backslashes make git show nothing on Windows and the first
version of this file reported fifteen false mismatches that way), recomputes sha256 and byte count, and compares.

Then the negative control: one file's recorded sha is perturbed by a single hex digit and the verifier must
report exactly that path as mismatched. A verifier that cannot fail is not verifying anything.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
BUNDLE = Path("docs/workspace/evidence/adm004m-application-wide-row-2026-12-22")


def index_blob(rel: str) -> bytes:
    proc = subprocess.run(["git", "show", f":{rel}"], cwd=REPO, capture_output=True)
    if proc.returncode:
        raise SystemExit(f"index read failed for {rel}: {proc.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return proc.stdout


def verify(digests: dict[str, tuple[str, int]]) -> tuple[list[str], list[str]]:
    bad, empty = [], []
    for rel, (want, want_bytes) in digests.items():
        blob = index_blob(rel)
        got = hashlib.sha256(blob).hexdigest()
        if got != want or len(blob) != want_bytes:
            bad.append(f"{Path(rel).name}: index {got[:16]}/{len(blob)} vs recorded {want[:16]}/{want_bytes}")
        if not blob:
            empty.append(Path(rel).name)
    return bad, empty


def main() -> int:
    # Every path handed to `git show :<path>` is forward-slashed: `str(Path("a/b"))` on Windows is
    # "a\b", and git reads that as a path that exists on disk but not in the index, which is how the
    # first pass of this verifier died on its own argument rather than on a digest.
    listing = [
        line.replace("\\", "/")
        for line in subprocess.run(
            ["git", "ls-files", BUNDLE.as_posix()], cwd=REPO, capture_output=True, text=True
        ).stdout.splitlines()
        if line.strip()
    ]
    print(f"tracked paths in bundle: {len(listing)}")
    digests = {}
    for line in index_blob((BUNDLE / "digests.txt").as_posix()).decode("utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 4 and len(parts[0]) == 64:
            digests[(BUNDLE / parts[-1]).as_posix()] = (parts[0], int(parts[1]))
    print(f"digests recorded: {len(digests)}")
    uncovered = [p for p in listing if Path(p).name not in {"digests.txt", ".gitattributes"} and p not in digests]
    print(f"tracked but undigested: {[Path(p).name for p in uncovered] or 'none'}")

    bad, empty = verify(digests)
    print(f"PASS 1 clean: mismatches={len(bad)} empty_blobs={len(empty)}")
    for b in bad:
        print("   ", b)

    victim = sorted(digests)[0]
    want, nbytes = digests[victim]
    flipped = ("0" if want[0] != "0" else "1") + want[1:]
    digests[victim] = (flipped, nbytes)
    bad2, _ = verify(digests)
    names = [Path(x.split(":")[0]).name for x in bad2]
    print(
        f"PASS 2 planted mismatch on {Path(victim).name}: reported={len(bad2)} "
        f"exact={bad2 == [x for x in bad2 if Path(victim).name in x]} names={names}"
    )
    ok = not bad and not empty and not uncovered and len(bad2) == 1
    print(f"VERIFY-DONE {'ok' if ok else 'PROBLEM'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
