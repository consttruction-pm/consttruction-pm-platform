"""Predict and prove the landing of the witness-pointer reachability unit.

The repository squash-merges, so the branch head this unit was gated against is not an ancestor of
`main` after the merge. Landing is therefore proved by tree equality, not by ancestry:

  tree        the landed commit's tree equals the `git merge-tree` prediction recorded at --predict;
  parent      the landed commit's parent is the merge-base that was measured, or main moved and the
              matrix blob at the parent is still the base blob the prediction started from;
  blobs       every path this unit authored has the same git blob at the landed commit as at the head;
  delta       the landed commit's diff against its parent is exactly the predicted matrix numstat and
              touches no path outside the matrix and this bundle;
  content     section 2.3's heading appears once, the repaired SCH-006 line once, the unit's own
              section 2.1 row once, and the table header inside the matrix matches the bundle table;
  census      at the landed ref, ledger-witness-reach.py reads 10 commit citations of which 7 are off
              `main` - one more reachable pointer than the base ref, and no new broken one.

Two controls must trip: the superseded matrix blob must not equal the head's, and a planted digest
substitution must be caught by the blob leg.

Usage:
    py -3 ledger-witness-landing-proof.py --predict --pr <n> [--pins <file>]
    py -3 ledger-witness-landing-proof.py --prove   <landed-sha> [--pins <file>]

Exit 0 = PREDICTED / PROVED, 1 = refused or red.
"""
import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys

def _toplevel():
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                       cwd=os.path.dirname(os.path.abspath(__file__)))
    return r.stdout.strip()


REPO = _toplevel()
MATRIX_REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
BUNDLE_REL = "docs/workspace/evidence/line3-witness-reachability-2026-12-16/"
REACH_REL = BUNDLE_REL + "ledger-witness-reach.py"
HEADING = "### 2.3 Witness-pointer reachability on `main`"
REPAIR_MARK = "the tested branch commit of PR #2412 which `main` does not contain"
OWN_ROW_MARK = "| 2026-12-16 | witness-pointer reachability (no row closed by this entry) |"
EXPECT_HEAD_COMMIT_CITATIONS = 10
EXPECT_HEAD_OFF_MAIN = 7


def git(*a):
    r = subprocess.run(["git"] + list(a), cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or ""), (r.stderr or "")


def gh(*a):
    r = subprocess.run(["gh"] + list(a), cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or ""), (r.stderr or "")


def blob(ref, path):
    rc, out, _ = git("rev-parse", "--verify", "%s:%s" % (ref, path))
    return out.strip() if rc == 0 else ""


def in_scope(p):
    return p == MATRIX_REL or p.startswith(BUNDLE_REL)


def predict(pr, pins_path):
    rc, out, err = gh("pr", "view", str(pr), "--json", "headRefOid,state,baseRefOid,mergeable")
    if rc != 0:
        print("PREDICT=RED reason=cannot_read_pr err=%s" % err[:200])
        return 1
    info = json.loads(out)
    if info["state"] != "OPEN":
        print("PREDICT=RED reason=pr_not_open state=%s" % info["state"])
        return 1
    head = info["headRefOid"].strip()
    base = git("merge-base", "origin/main", head)[1].strip()
    if not base:
        print("PREDICT=RED reason=no_merge_base")
        return 1
    num = git("diff", "--numstat", "%s..%s" % (base, head))[1]
    rows = [l.split("\t") for l in num.splitlines() if l.strip()]
    md = next((r for r in rows if r[2] == MATRIX_REL), None)
    paths = sorted(r[2] for r in rows)
    mt = git("merge-tree", "--write-tree", "origin/main", head)
    mtree = mt[1].strip().splitlines()[0] if mt[1].strip() else ""
    mt_clean = mt[0] == 0
    blobs = {p: blob(head, p) for p in paths}
    pins = {"pr": pr, "head": head, "base": base, "predicted_tree": mtree,
            "merge_tree_clean": mt_clean, "merge_tree_note": mt[2][:160],
            "matrix_added": md[0] if md else "", "matrix_deleted": md[1] if md else "",
            "paths": paths, "out_of_scope": [p for p in paths if not in_scope(p)],
            "base_matrix_blob": blob(base, MATRIX_REL), "head_matrix_blob": blob(head, MATRIX_REL),
            "blobs": blobs,
            "pr_body_sha256": hashlib.sha256(
                gh("pr", "view", str(pr), "--json", "body")[1].encode("utf-8")).hexdigest(),
            "origin_main_at_predict": git("rev-parse", "origin/main")[1].strip()}
    io.open(pins_path, "w", encoding="utf-8", newline="").write(
        json.dumps(pins, indent=1, sort_keys=True) + "\n")
    print("head=%s base=%s paths=%d" % (head[:11], base[:11], len(paths)))
    print("predicted_tree=%s merge_tree_clean=%s" % (mtree[:12], mt_clean))
    print("matrix_delta=+%s/-%s" % (pins["matrix_added"], pins["matrix_deleted"]))
    print("base_matrix_blob=%s head_matrix_blob=%s superseded=%s" % (
        pins["base_matrix_blob"][:12], pins["head_matrix_blob"][:12],
        pins["base_matrix_blob"] != pins["head_matrix_blob"]))
    print("out_of_scope=%s" % (pins["out_of_scope"] or "none"))
    print("pins=%s" % pins_path)
    good = mt_clean and mtree and md and not pins["out_of_scope"] and \
        pins["base_matrix_blob"] != pins["head_matrix_blob"]
    print("PREDICT=%s" % ("OK" if good else "RED"))
    return 0 if good else 1


def prove(landed, pins_path):
    if not os.path.isfile(pins_path):
        print("PROVE=RED reason=pins_missing run --predict first (%s)" % pins_path)
        return 1
    pins = json.loads(io.open(pins_path, encoding="utf-8").read())
    results = []

    def claim(name, passed, detail):
        results.append(passed)
        print("CLAIM %-8s %-4s %s" % (name, "PASS" if passed else "FAIL", detail))

    rc, parents, _ = git("rev-parse", "%s^" % landed)
    parents = parents.strip()
    tree = git("rev-parse", "%s^{tree}" % landed)[1].strip()
    if not tree:
        print("PROVE=RED reason=landed_commit_not_in_this_clone sha=%s" % landed[:11])
        return 1
    claim("tree", tree == pins["predicted_tree"], "landed=%s predicted=%s"
          % (tree[:12], pins["predicted_tree"][:12]))
    claim("parent", parents == pins["base"] or blob(parents, MATRIX_REL) == pins["base_matrix_blob"],
          "parent=%s base=%s matrix_blob_at_parent_equals_base=%s"
          % (parents[:11], pins["base"][:11],
             blob(parents, MATRIX_REL) == pins["base_matrix_blob"]))

    mism = [("%s landed=%s predicted=%s" % (p, blob(landed, p), d))
            for p, d in sorted(pins["blobs"].items()) if blob(landed, p) != d]
    claim("blobs", not mism, "paths=%d identical=%s%s" % (len(pins["blobs"]), not mism,
                                                          "" if not mism else " " + str(mism[:3])))

    rows = [l.split("\t") for l in git("diff", "--numstat", "%s..%s" % (parents, landed))[1]
            .splitlines() if l.strip()]
    md = next((r for r in rows if r[2] == MATRIX_REL), None)
    outside = [r[2] for r in rows if not in_scope(r[2])]
    claim("delta", bool(md) and md[0] == pins["matrix_added"] and
          md[1] == pins["matrix_deleted"] and not outside,
          "matrix=+%s/-%s expected=+%s/-%s changed=%d out_of_scope=%s" %
          (md[0] if md else "?", md[1] if md else "?", pins["matrix_added"], pins["matrix_deleted"],
           len(rows), outside or "none"))

    text = git("show", "%s:%s" % (landed, MATRIX_REL))[1].replace("\r\n", "\n")
    counts = (text.count(HEADING), text.count(REPAIR_MARK), text.count(OWN_ROW_MARK))
    claim("content", counts == (1, 1, 1), "heading=%d repair=%d own_row=%d" % counts)

    tbl = io.open(os.path.join(REPO, BUNDLE_REL, "witness-table.md"), encoding="utf-8",
                  newline="").read().replace("\r\n", "\n").split("\n")[0]
    hdr = [l for l in text.split("\n") if l.startswith("| Witness pointer cited for")]
    claim("table", bool(hdr) and hdr[0] == tbl, "matrix_header_equals_bundle=%s n=%d"
          % (bool(hdr) and hdr[0] == tbl, len(hdr)))

    r = subprocess.run([sys.executable, os.path.join(REPO, REACH_REL), "--ref", landed,
                        "--scope", "VERIFIED"], cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf8"))
    c = re.search(r"commit_citations=(\d+)", r.stdout)
    o = re.search(r"commit_citations_not_on_[^=]*=(\d+)", r.stdout)
    claim("census", r.returncode == 0 and bool(c) and bool(o) and
          int(c.group(1)) == EXPECT_HEAD_COMMIT_CITATIONS and
          int(o.group(1)) == EXPECT_HEAD_OFF_MAIN,
          "exit=%d commit_citations=%s off_main=%s (base reads 9 and 7)" %
          (r.returncode, c.group(1) if c else "?", o.group(1) if o else "?"))

    base_c = subprocess.run([sys.executable, os.path.join(REPO, REACH_REL), "--ref", pins["base"],
                             "--scope", "VERIFIED"], cwd=REPO, capture_output=True, text=True,
                            encoding="utf-8", errors="replace",
                            env=dict(os.environ, PYTHONIOENCODING="utf8"))
    bc = re.search(r"commit_citations=(\d+)", base_c.stdout)
    print("CONTROL base_census         commit_citations=%s (must be one fewer than the landed read)"
          % (bc.group(1) if bc else "?"))
    ctl_census = bool(bc) and int(bc.group(1)) == EXPECT_HEAD_COMMIT_CITATIONS - 1

    ctl_blob = pins["base_matrix_blob"] != pins["head_matrix_blob"] and \
        blob(landed, MATRIX_REL) == pins["head_matrix_blob"]
    forged = dict(pins["blobs"])
    key = sorted(forged)[0]
    forged[key] = "0" * 40
    ctl_forge = any(blob(landed, p) != d for p, d in forged.items())
    print("CONTROL superseded_blob     %-4s base=%s head=%s landed_equals_head=%s" %
          (ctl_blob, pins["base_matrix_blob"][:12], pins["head_matrix_blob"][:12],
           blob(landed, MATRIX_REL) == pins["head_matrix_blob"]))
    print("CONTROL planted_digest      %-4s forging %s must trip the blob leg" % (ctl_forge, key))
    red = results.count(False)
    print("PROVE=%s claims=%d failed=%d controls=%s" %
          ("GREEN" if not red and ctl_census and ctl_blob and ctl_forge else "RED",
           len(results), red, [ctl_census, ctl_blob, ctl_forge]))
    return 0 if not red and ctl_census and ctl_blob and ctl_forge else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--predict", action="store_true")
    ap.add_argument("--prove")
    ap.add_argument("--pr", type=int, default=0)
    ap.add_argument("--pins", default=os.path.join(os.environ.get("LOCALAPPDATA", "."), "cubi-gates",
                                                   "witness-landing-pins.json"))
    args = ap.parse_args()
    if args.predict:
        if not args.pr:
            print("PREDICT=RED reason=--pr_required")
            return 1
        return predict(args.pr, args.pins)
    if args.prove:
        return prove(args.prove.strip(), args.pins)
    print("nothing to do")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
