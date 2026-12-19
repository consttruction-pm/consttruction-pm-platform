"""Materialise SC-37's pristine harness (the merge-base blob) as CRLF text for the patch instrument.

The instrument aborts on bare LF and its anchors were written against the CRLF working text, so the record and the
patch have to start from the same bytes. Nothing is guessed: the blob comes from git, and the script refuses an empty
blob or one that already carries CR.

  py -3 -X utf8 -B mk-sc37-pristine.py [ref]      -> pristine-for-record.mjs in this folder
"""
import pathlib
import subprocess
import sys

ROOT = r"C:/Users/SAAM FF/Documents/GitHub/cubi-line2-sc37"
HARNESS = "apps/web/e2e/projects-scenario-menu-state-e2e.mjs"
HERE = pathlib.Path(__file__).resolve().parent
ref = sys.argv[1] if len(sys.argv) > 1 else "d0c224691624d30c35763147d7e4df7c0e4e3f66"

raw = subprocess.run(["git", "show", "%s:%s" % (ref, HARNESS)], capture_output=True, cwd=ROOT).stdout
if not raw:
    print("ABORT empty blob for %s at %s" % (HARNESS, ref[:9]))
    raise SystemExit(1)
if b"\r" in raw:
    print("ABORT the blob already carries CR, so it is not the LF text the anchors were cut from")
    raise SystemExit(1)
out = raw.replace(b"\n", b"\r\n")
(HERE / "pristine-for-record.mjs").write_bytes(out)
print("pristine %s at %s: %d B LF -> %d B CRLF, %d lines"
      % (ref[:9], HARNESS.split("/")[-1], len(raw), len(out), out.count(b"\r\n")))
print("VERDICT: PRISTINE MATERIALISED")
raise SystemExit(0)
