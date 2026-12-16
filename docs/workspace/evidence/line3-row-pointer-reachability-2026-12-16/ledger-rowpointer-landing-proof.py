"""Predict and prove the landing of the section 2.4 requirement-pointer unit.

The repository squash-merges, so the branch head this unit was gated against is not an ancestor of
`main` after the merge. Landing is therefore proved by tree equality, not by ancestry:

  tree        the landed commit's tree equals the `git merge-tree` prediction recorded at --predict;
  parent      the landed commit's parent is the measured merge-base, or main moved and the matrix blob
              at the parent is still the base blob the prediction started from;
  blobs       every path this unit authored has the same git blob at the landed commit as at the head;
  delta       the landed commit's diff against its parent is exactly the predicted matrix numstat and
              touches no path outside the matrix and this bundle;
  content     section 2.4's heading appears once, this unit's section 2.1 row appears once, and the
              requirement table's six-cell lines are byte-identical to the base ref's;
  table       the summary table header inside the matrix equals the bundle's emitted header;
  census      at the landed ref, ledger-rowpointer-reach.py still reads 37 pointer rows, 89 tokens and
              the 40/40/0/9 classes, and section 2.1's row count is the base count plus one.

Four controls, of which two must trip: forging a digest in the pins must be caught by the blob leg, and
planting a status-token move in the matrix must be caught by the shape leg. The other two prove that the
readings this unit depends on did not move: section 2.3's VERIFIED census reads the same numbers at the
base and the landed ref, and the requirement-table census is identical at both.

Usage:
    py -3 ledger-rowpointer-landing-proof.py --predict --pr <n> [--pins <file>]
    py -3 ledger-rowpointer-landing-proof.py --prove   <landed-sha> [--pins <file>]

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
import tempfile


def _toplevel():
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                       cwd=os.path.dirname(os.path.abspath(__file__)))
    return r.stdout.strip()


REPO = _toplevel()
MATRIX_REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
BUNDLE_REL = "docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/"
CENSUS_REL = BUNDLE_REL + "ledger-rowpointer-reach.py"
PREV_BUNDLE_REL = "docs/workspace/evidence/line3-witness-reachability-2026-12-16/"
REACH_REL = PREV_BUNDLE_REL + "ledger-witness-reach.py"
SHAPE_REL = "docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/ledger-verify-matrix.py"
HEADING = "### 2.4 Requirement-row pointer reachability on `main`"
OWN_ROW_MARK = "| 2026-12-16 | requirement-row pointer reachability (no row closed by this entry) |"
TBL_HDR = "| Requirement rows grouped by status token"
EXPECT = {"rows_with_pointer_in_status_cell": "37", "tokens": "89",
          "requirement_rows": "104", "rows_fully_reachable_on_ref": "18",
          "rows_with_no_pointer_on_main": "10"}
EXPECT_POINTERS = {"on main": "40", "branch commit off main": "40", "not a commit object": "0",
                   "absent from this clone": "9"}
EXPECT_PREV = {"commit_citations": "10"}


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


def field(out, key):
    m = re.search(r"(?<![A-Za-z0-9_])" + re.escape(key) + r"=(\S+)", out)
    return m.group(1) if m else "?"


def line(out, prefix):
    for l in out.replace("\r\n", "\n").split("\n"):
        if l.startswith(prefix):
            return l
    return ""


def run_census(ref):
    r = subprocess.run([sys.executable, os.path.join(REPO, *CENSUS_REL.split("/")), "--ref", ref],
                       cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf8"))
    return r.returncode, (r.stdout or "")


def run_reach(ref):
    r = subprocess.run([sys.executable, os.path.join(REPO, *REACH_REL.split("/")), "--ref", ref,
                        "--scope", "VERIFIED"], cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf8"))
    return r.returncode, (r.stdout or "")


def run_shape(text):
    tmp = os.path.join(tempfile.mkdtemp(), "matrix.md")
    io.open(tmp, "w", encoding="utf-8", newline="").write(text.replace("\n", "\r\n"))
    r = subprocess.run([sys.executable, os.path.join(REPO, *SHAPE_REL.split("/")), tmp], cwd=REPO,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf8"))
    return (r.stdout or "").replace("\r\n", "\n")


def six_cell(text):
    return [l for l in text.replace("\r\n", "\n").split("\n")
            if l.startswith("|") and len([c for c in re.split(r"(?<!\\)\|", l.strip().strip("|"))]) == 6]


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
    pins = {"pr": pr, "head": head, "base": base, "predicted_tree": mtree,
            "merge_tree_clean": mt_clean, "merge_tree_note": mt[2][:160],
            "matrix_added": md[0] if md else "", "matrix_deleted": md[1] if md else "",
            "paths": paths, "out_of_scope": [p for p in paths if not in_scope(p)],
            "base_matrix_blob": blob(base, MATRIX_REL), "head_matrix_blob": blob(head, MATRIX_REL),
            "blobs": {p: blob(head, p) for p in paths},
            "history_rows_at_base": field(run_shape(git("show", "%s:%s" % (base, MATRIX_REL))[1]),
                                          "history_rows="),
            "origin_main_at_predict": git("rev-parse", "origin/main")[1].strip(),
            "pr_body_sha256": hashlib.sha256(
                gh("pr", "view", str(pr), "--json", "body")[1].encode("utf-8")).hexdigest()}
    io.open(pins_path, "w", encoding="utf-8", newline="").write(
        json.dumps(pins, indent=1, sort_keys=True) + "\n")
    print("head=%s base=%s paths=%d" % (head[:11], base[:11], len(paths)))
    print("predicted_tree=%s merge_tree_clean=%s" % (mtree[:12], mt_clean))
    print("matrix_delta=+%s/-%s" % (pins["matrix_added"], pins["matrix_deleted"]))
    print("base_matrix_blob=%s head_matrix_blob=%s superseded=%s" % (
        pins["base_matrix_blob"][:12], pins["head_matrix_blob"][:12],
        pins["base_matrix_blob"] != pins["head_matrix_blob"]))
    print("history_rows_at_base=%s origin_main=%s" % (pins["history_rows_at_base"],
                                                      pins["origin_main_at_predict"][:11]))
    print("out_of_scope=%s" % (pins["out_of_scope"] or "none"))
    print("pins=%s" % pins_path)
    good = mt_clean and mtree and md and not pins["out_of_scope"] and \
        pins["matrix_deleted"] == "0" and pins["base_matrix_blob"] != pins["head_matrix_blob"]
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
    base_text = git("show", "%s:%s" % (pins["base"], MATRIX_REL))[1].replace("\r\n", "\n")
    counts = (text.count(HEADING), text.count(OWN_ROW_MARK))
    req_same = six_cell(text) == six_cell(base_text)
    claim("content", counts == (1, 1) and req_same,
          "heading=%d own_row=%d requirement_lines_identical=%s n=%d"
          % (counts[0], counts[1], req_same, len(six_cell(text))))
    tbl = io.open(os.path.join(REPO, *BUNDLE_REL.split("/"), "rowpointer-summary.md"),
                  encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")[0]
    hdr = [l for l in text.split("\n") if l.startswith(TBL_HDR)]
    claim("table", bool(hdr) and hdr[0] == tbl, "matrix_header_equals_bundle=%s n=%d"
          % (bool(hdr) and hdr[0] == tbl, len(hdr)))

    crc, cout = run_census(landed)
    bad = ["%s=%s" % (k, field(cout, k)) for k, v in sorted(EXPECT.items()) if field(cout, k) != v]
    plc = dict(re.findall(r"([a-z][a-z ]*)=(\d+)", line(cout, "pointers_by_class=")))
    bad += ["class:%s=%s" % (k, plc.get(k, "?")) for k, v in sorted(EXPECT_POINTERS.items())
            if plc.get(k) != v]
    h_landed = field(cout, "section_2.1_rows_at_ref")
    claim("census", crc == 0 and not bad and h_landed == str(int(pins["history_rows_at_base"]) + 1),
          "exit=%d mismatch=%s history_rows=%s base=%s" % (crc, bad or "none", h_landed,
                                                            pins["history_rows_at_base"]))

    prc, pout = run_reach(landed)
    brc, bout = run_reach(pins["base"])
    same_prev = pout == bout
    claim("carryforward", prc == 0 and brc == 0 and same_prev and
          field(pout, "commit_citations") == EXPECT_PREV["commit_citations"],
          "section_2.3_census_identical_at_base_and_landed=%s commit_citations=%s" % (
              same_prev, field(pout, "commit_citations")))

    crc_b, cout_b = run_census(pins["base"])
    ctl_census = all(field(cout_b, k) == field(cout, k) for k in EXPECT)
    print("CONTROL requirement_census  %-4s base=%s landed=%s (must be equal: no cell edited)" % (
        ctl_census, [field(cout_b, k) for k in sorted(EXPECT)],
        [field(cout, k) for k in sorted(EXPECT)]))
    ctl_blob = pins["base_matrix_blob"] != pins["head_matrix_blob"] and \
        blob(landed, MATRIX_REL) == pins["head_matrix_blob"]
    forged = dict(pins["blobs"])
    key = sorted(forged)[0]
    forged[key] = "0" * 40
    ctl_forge = any(blob(landed, p) != d for p, d in forged.items())
    mutant = text.replace("VERIFIED (was", "VERIFIEDX (was", 1)
    ctl_shape = "VERIFIED:7" not in run_shape(mutant)
    print("CONTROL superseded_blob     %-4s base=%s head=%s landed_equals_head=%s" %
          (ctl_blob, pins["base_matrix_blob"][:12], pins["head_matrix_blob"][:12],
           blob(landed, MATRIX_REL) == pins["head_matrix_blob"]))
    print("CONTROL planted_digest      %-4s forging %s must trip the blob leg" % (ctl_forge, key))
    print("CONTROL planted_status_move %-4s moving SCH-006's token must trip the VERIFIED:7 pin"
          % ctl_shape)
    controls = [ctl_census, ctl_blob, ctl_forge, ctl_shape]
    red = results.count(False)
    ok = not red and all([ctl_census, ctl_blob, ctl_forge, ctl_shape])
    print("PROVE=%s claims=%d failed=%d controls=%s" %
          ("GREEN" if ok else "RED", len(results), red, controls))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--predict", action="store_true")
    ap.add_argument("--prove")
    ap.add_argument("--pr", type=int, default=0)
    ap.add_argument("--pins", default=os.path.join(os.environ.get("LOCALAPPDATA", "."), "cubi-gates",
                                                   "rowpointer-landing-pins.json"))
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
