"""Preserve a superseded CI witness artifact that the next run's parker overwrote, and annotate its record.

Why: `mk-sc37-green.py` writes each run's evidence JSON to the same bundle path, so parking the second green run
(733047111) replaced the first one (52592d3d9) in `artifacts/`. The first record claims a report blob, and a
bundle must not silently lose the bytes a committed record digests. This instrument takes those bytes back out of
git - the blob id is quoted in the record itself - stores them under `artifacts/superseded-run-<id>/`, and appends
a measured annotation to that record naming where the file went and which run now owns the folder.

It refuses rather than guess: the blob has to be the one the record claims, the current folder has to hold the
newer report, and the annotation is written once (re-running changes nothing).

  py -3 -X utf8 -B mk-sc37-supersede.py --root <sc37 worktree> --run 50510744604 --by 50518435077
"""
import argparse
import hashlib
import pathlib
import re
import subprocess

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
ART = "artifacts"
MARK = "SUPERSEDED"


def sh(*args, cwd=None, stdin=None):
    p = subprocess.run(list(args), capture_output=True, shell=False, cwd=str(cwd) if cwd else None, input=stdin)
    return p.returncode, p.stdout, p.stderr


def git_blob_id(data, root):
    """The id git would give these bytes. sha1sum of the content alone is not it: a blob object hashes the
    "blob <len>" header with a NUL in front of the payload, which is why a plain content digest never matches a
    tree entry. Feed the bytes to git itself rather than reimplementing the framing."""
    rc, out, err = sh("git", "hash-object", "--stdin", cwd=root, stdin=data)
    oid = out.decode().strip()
    if rc != 0 or not re.fullmatch(r"\w{40}", oid):
        raise SystemExit("ABORT git hash-object could not name the blob (%s)" % err.decode()[:80])
    return oid


def blob_of_commit(commit, rel, root):
    rc, out, _ = sh("git", "rev-parse", "%s:%s" % (commit, rel), cwd=root)
    return out.decode().strip() if rc == 0 else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--run", required=True, help="the superseded Actions run id")
    ap.add_argument("--by", required=True, help="the run that superseded it")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    rec = root / BUNDLE / ("ci-witness-run-%s-green.txt" % a.run)
    problems = []
    if not rec.is_file():
        print("ABORT no record for run %s at %s" % (a.run, rec.relative_to(root)))
        return 1
    text = rec.read_text(encoding="utf-8", errors="replace")
    if MARK in text:
        print("annotation for run %s already present, writing nothing" % a.run)
        print("VERDICT: SC37 SUPERSEDE ANNOTATION ALREADY THERE")
        return 0
    m = re.search(r"report blob committed here \.+ (\w{40})", text)
    hm = re.search(r"harness blob the run executed \.+ (\w{40})", text)
    jm = re.search(r"(projects-scenario-menu-state-evidence\.json)", text)
    if not (m and hm and jm):
        print("ABORT the record does not name its report blob, harness blob or json file")
        return 1
    want, harness_blob, fname = m.group(1), hm.group(1), jm.group(1)
    rel = "%s/%s/%s" % (BUNDLE, ART, fname)

    # Find the commit whose copy of that path is the blob the record claims.
    rc, out, _ = sh("git", "log", "--format=%H", "--", rel, cwd=root)
    found = ""
    for c in out.decode().split():
        if blob_of_commit(c, rel, root) == want:
            found = c
            break
    if not found:
        problems.append("no commit touching %s carries the blob %s the record claims" % (rel, want[:9]))
    now = root / BUNDLE / ART / fname
    rc_h, disk_blob, _ = sh("git", "hash-object", "--", rel, cwd=root)
    disk_blob = disk_blob.decode().strip()
    if found and disk_blob == want:
        problems.append("the file on disk is still the claimed blob, so nothing was superseded")
    preserved = root / BUNDLE / ART / ("superseded-run-%s" % a.run) / fname

    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: SC37 SUPERSEDED ARTIFACT NOT PRESERVED")
        return 1

    rc, data, err = sh("git", "cat-file", "blob", want, cwd=root)
    if rc != 0 or not data:
        print("PROBLEM git cat-file could not read the claimed blob %s" % want[:9])
        print("VERDICT: SC37 SUPERSEDED ARTIFACT NOT PRESERVED")
        return 1
    if git_blob_id(data, root) != want:
        problems.append("git hash-object of the cat-file bytes is not the claimed blob, so the read is wrong")
    # Control: one flipped byte has to change the id, or the equality check above is vacuous.
    flipped = bytearray(data)
    flipped[40] ^= 0x01
    if git_blob_id(bytes(flipped), root) == want:
        problems.append("the digest control passed: mutated bytes still name the same blob")
    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: SC37 SUPERSEDED ARTIFACT NOT PRESERVED")
        return 1
    preserved.parent.mkdir(parents=True, exist_ok=True)
    preserved.write_bytes(data)
    back = preserved.read_bytes()
    got = git_blob_id(back, root)
    if got != want or back != data:
        raise SystemExit("ABORT the preserved file is not the blob it was taken to be")
    json_head = re.search(r'"gitHead"\s*:\s*"(\w{9,40})"', data.decode("utf-8", errors="replace"))
    cur = now.read_bytes() if now.is_file() else b""
    cur_head = re.search(r'"gitHead"\s*:\s*"(\w{9,40})"', cur.decode("utf-8", errors="replace")) if cur else None
    where = str(preserved.relative_to(root)).replace("\\", "/")

    ann = [
        "",
        "-" * 72,
        "%s - this witness was superseded by Actions run %s, annotated 2026-12-19 by" % (MARK, a.by),
        "scripts/mk-sc37-supersede.py, which reads every number below out of git rather than restating them.",
        "",
        "  the tree this run measured ..... %s, which main passed while this unit carried it in"
        % re.search(r"witness job ran against head \.+ (\w{9,40})", text).group(1),
        "  the harness it executed ........ %s" % harness_blob,
        "  that harness blob is now ....... %s (different bytes: carrying main's boot contract edits)"
        % blob_of_commit("HEAD", "apps/web/e2e/projects-scenario-menu-state-e2e.mjs", root),
        "  this run's report blob ........ %s" % want,
        "  restored from git into ......... %s" % where,
        "  bundle artifacts/ now holds .... %s (run %s, gitHead %s)"
        % (git_blob_id(cur, root) if cur else "(absent)", a.by,
           (cur_head.group(1) if cur_head else "(unreadable)")),
        "",
        "Everything above this line stays as it was written: the run did happen, its gate lines did print, and",
        "its artifact is readable at the path named here. What changed is that the branch's shipped harness is",
        "no longer these bytes, so this record certifies history and run %s certifies the tree that lands." % a.by,
        "",
    ]
    new_text = text.rstrip(NL) + NL + NL.join(ann)
    rec.write_text(new_text, encoding="utf-8", newline="")
    back_rec = rec.read_text(encoding="utf-8")
    if not back_rec.startswith(text.rstrip(NL)):
        raise SystemExit("ABORT annotating the record rewrote the text that was there")
    if back_rec.count(MARK) != 1:
        raise SystemExit("ABORT the annotation marker appears more than once")
    print("preserved %s (%d B, sha1 %s) and annotated %s (%d B -> %d B)"
          % (preserved.relative_to(root), len(data), got[:9], rec.name, len(text.encode("utf-8")),
             len(new_text.encode("utf-8"))))
    print("VERDICT: SC37 SUPERSEDED WITNESS PRESERVED AND ANNOTATED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
