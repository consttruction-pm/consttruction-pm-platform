"""Predict and prove the landing of a section 2.4 unit by tree equality, pinned to the landing parent.

The repository squash-merges, so the branch head a unit was gated against is not an ancestor of `main`
after the merge. Landing is therefore proved by tree equality. The earlier version of this instrument
pinned the landed matrix blob to the branch's own blob and compared requirement lines against the
merge-base; both are wrong whenever `main` moves and another unit's landing edits the same matrix, which
is what happened to PR #2514 (merge-base `274d1f50cc`, landing parent `10936dc0b`, landed `fd23c4890`).
This version pins every claim to the commit the merge actually landed on top of.

  tree        the landed commit's tree equals the `git merge-tree` prediction recorded at --predict;
  parent      the landed commit's parent is `main` as measured at --predict (or the merge-base), and the
              instrument reports whether that parent's matrix blob already differed from the base's;
  blobs       every path the unit authored that `main` does not touch has the same blob at the landed
              commit as at the head, and the matrix has the merged blob the prediction named;
  delta       the landed diff against its parent is exactly the predicted matrix numstat and touches no
              path outside the matrix and this bundle;
  content     the unit's heading appears once, its own history row appears once, and the requirement
              table's six-cell lines are byte-identical to the landing parent's;
  table       the summary table header inside the matrix equals the bundle's emitted header;
  census      the census run at the landing parent and at the landed commit agrees on every
              requirement-cell figure, and moves on exactly the two lines the unit intends to move;
  published   at the ref the subsection publishes its figures, the census still reads them verbatim;
  carryforward section 2.3's instrument reads identical output at the parent and the landed commit.

Four controls. Two must trip: forging a digest in the pins must be caught by the blob leg, and planting
a status-token move in the landed matrix must be caught by the shape leg. Two must hold: the requirement
census is equal at parent and landed, and the supersession detector agrees with the blobs it read - so a
landing where `main` moved must be reported as superseded rather than asserted as identical.

Usage:
    py -3 ledger-rowpointer-landing-proof.py --predict --pr <n> [--pins <file>]
    py -3 ledger-rowpointer-landing-proof.py --predict --head <sha> [--main <sha>] [--mode insert|replace]
        [--delta-rows N] [--delta-outside N] [--pins <file>]
    py -3 ledger-rowpointer-landing-proof.py --prove   <landed-sha> [--pins <file>]

The second form needs no open pull request, which is what lets the fix be regression-tested against an
already-merged PR. Exit 0 = PREDICTED / PROVED, 1 = refused or red.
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
SCOPE_REL = BUNDLE_REL + "ledger-rowpointer-scope.py"
HEADING = "### 2.4 Requirement-row pointer reachability on `main`"
OWN_ROW_MARK = "| 2026-12-16 | requirement-row pointer reachability (no row closed by this entry) |"
TBL_HDR = "| Requirement rows grouped by status token"
# the ref whose figures section 2.4 prints, and the figures it prints there
PUBLISHED_REF = "274d1f50cc"
PUBLISHED = {"requirement_rows": "104", "vocabulary_tokens": "8",
             "rows_with_pointer_in_status_cell": "37", "tokens": "89", "distinct_objects": "70",
             "prefix_merged_groups": "66", "rows_fully_reachable_on_ref": "18",
             "rows_with_no_pointer_on_main": "10", "commit_cued_pointers": "31",
             "rows_naming_block_language": "18", "real_verified_tokens": "7",
             "naive_verified_mentions_in_six_cell_rows": "19",
             "pointers_by_class": "on main=40 branch commit off main=40 not a commit object=0 "
                                  "absent from this clone=9",
             "none_on_main_rows": "WS-004,WS-005,WS-008,WS-009,ACT-017,ACT-020,ACT-021,PRJ-001,"
                                  "REL-001,ISSUE-002"}
# figures a unit's own insert must never move
INVARIANT = ["requirement_rows", "vocabulary_tokens", "rows_with_pointer_in_status_cell", "tokens",
             "distinct_objects", "prefix_merged_groups", "pointers_by_class", "pointers_by_cue",
             "rows_fully_reachable_on_ref", "rows_holding_any_unreachable",
             "rows_with_no_pointer_on_main", "none_on_main_rows", "commit_cued_pointers",
             "rows_naming_block_language", "block_language_status_histogram",
             "naive_verified_mentions_in_six_cell_rows", "real_verified_tokens",
             "verified_mentions_outside_the_token",
             "VERIFIED_rows", "VERIFIED_rows_with_a_pointer_in_their_cell",
             "VERIFIED_rows_holding_an_unreachable_pointer", "closed_rows", "open_rows",
             "distinct_cited_bundles", "unreachable_pointer_rows_by_status"]
MOVERS = ["section_2.1_rows_at_ref", "tokens_outside_the_two_tables"]
# what the landed section 2.3 subsection publishes; the carry-forward leg re-reads both numbers
EXPECT_PREV = {"commit_citations": "10", "commit_citations_not_on_ref": "7",
               "requirement_rows": "104", "history_rows_matched": "8", "VERIFIED_rows": "7",
               "distinct_objects_cited": "13", "identifier_citations": "3",
               "mixed_class_groups": "0", "distinct_cited_bundles": "8", "missing_on_ref": "0"}
# summary lines the carry-forward leg reads, with the field name that embeds the measured ref folded
PREV_KEYS = ["requirement_rows", "history_rows", "history_rows_matched", "VERIFIED_rows", "pointers",
             "citations_by_nearest_cue_word", "distinct_objects_cited", "commit_citations",
             "identifier_citations", "commit_citations_not_on_ref", "mixed_class_groups",
             "distinct_cited_bundles", "missing_on_ref",
             "rows_in_scope_holding_an_off_main_commit_pointer"]
CORE_CENSUS_FIELDS = ["requirement_rows", "rows_with_pointer_in_status_cell", "tokens",
                      "pointers_by_class", "real_verified_tokens"]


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
    m = re.search(r"(?<![A-Za-z0-9_.])" + re.escape(key) + r"=(\S+)", out)
    return m.group(1) if m else "?"


def line_of(out, prefix):
    for l in out.replace("\r\n", "\n").split("\n"):
        if l.startswith(prefix):
            return l[len(prefix):].strip()
    return "?"


def figures(out):
    f = {k: field(out, k) for k in INVARIANT}
    f["pointers_by_class"] = line_of(out, "pointers_by_class=")
    f["pointers_by_cue"] = line_of(out, "pointers_by_cue=")
    f["none_on_main_rows"] = line_of(out, "none_on_main_rows=")
    f["block_language_status_histogram"] = line_of(out, "block_language_status_histogram=")
    f["unreachable_pointer_rows_by_status"] = line_of(out, "unreachable_pointer_rows_by_status=")
    return f


def mover(out, key):
    return field(out, key)


def prev_figures(out):
    """The section 2.3 instrument's summary figures, with the ref-dependent field name folded.

    That instrument prints `commit_citations_not_on_<the ref you measured>`, so a raw diff of two runs
    at two refs is never empty, and every per-pointer detail line shifts by one when a subsection is
    inserted above section 3. The figures that subsection publishes are the values, not the key or the
    line numbers, so the key is normalised, only the summary block before the detail sections is read,
    and each value is the text up to the next published key. That keeps a value like
    `pointers=18 on main=4 branch commit off main=7` whole instead of cutting it at the first space.
    """
    t = out.replace("\r\n", "\n")
    t = re.sub(r"commit_citations_not_on_[0-9a-f]{7,40}=", "commit_citations_not_on_ref=", t)
    summary = []
    for line in t.split("\n"):
        if line.startswith("---"):
            break
        if line.startswith("ref="):
            continue
        summary.append(line)
    text = "\n".join(summary)
    hits = []
    for k in PREV_KEYS:
        for m in re.finditer(r"(?<![A-Za-z0-9_.])" + re.escape(k) + r"=", text):
            hits.append((m.start(), k))
    hits.sort()
    f = {k: "?" for k in PREV_KEYS}
    for i, (pos, k) in enumerate(hits):
        stop = hits[i + 1][0] if i + 1 < len(hits) else len(text)
        val = text[pos + len(k) + 1:stop].split("\n")[0].strip()
        if k not in f or f[k] == "?":
            f[k] = val
    return f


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
    return r.returncode, (r.stdout or "").replace("\r\n", "\n")


def run_scope(ref, base, drows, dout):
    """Re-run the bundle's reconstruction guard between two refs.

    This is the claim that replaces "the patch deletes nothing" for a round whose edit swaps the existing
    section 2.4 block: the guard rebuilds the committed matrix from the base matrix plus this bundle's prose,
    table and history row and compares byte for byte, so a passing run proves that the deletions are exactly
    the block being replaced and that no requirement cell or existing history row moved.
    """
    r = subprocess.run([sys.executable, os.path.join(REPO, *SCOPE_REL.split("/")), "--ref", ref,
                        "--base", base, "--mode", "replace", "--delta-rows", str(drows),
                        "--delta-outside", str(dout)], cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf8"))
    return r.returncode, (r.stdout or "").replace("\r\n", "\n")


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


def numstat(a, b):
    rows = [l.split("\t") for l in git("diff", "--numstat", "%s..%s" % (a, b))[1].splitlines()
            if l.strip()]
    return rows


def predict(pr, pins_path, head_arg=None, main_arg=None, deltas=(1, 1), mode="insert"):
    drows, dout = deltas
    if head_arg:
        head = git("rev-parse", "--verify", "%s^{commit}" % head_arg)[1].strip()
        if not head:
            print("PREDICT=RED reason=head_ref_unreadable ref=%s" % head_arg)
            return 1
        info = {"state": "LOCAL"}
    else:
        rc, out, err = gh("pr", "view", str(pr), "--json", "headRefOid,state,baseRefOid,mergeable")
        if rc != 0:
            print("PREDICT=RED reason=cannot_read_pr err=%s" % err[:200])
            return 1
        info = json.loads(out)
        if info["state"] != "OPEN":
            print("PREDICT=RED reason=pr_not_open state=%s" % info["state"])
            return 1
        head = info["headRefOid"].strip()
    main_ref = main_arg or "origin/main"
    base = git("merge-base", main_ref, head)[1].strip()
    if not base:
        print("PREDICT=RED reason=no_merge_base")
        return 1
    rows = numstat(base, head)
    md = next((r for r in rows if r[2] == MATRIX_REL), None)
    paths = sorted(r[2] for r in rows)
    mt = git("merge-tree", "--write-tree", main_ref, head)
    mtree = mt[1].strip().splitlines()[0] if mt[1].strip() else ""
    mt_clean = mt[0] == 0
    main_tip = git("rev-parse", "--verify", main_ref)[1].strip()
    rc_b, out_b = run_census(base)
    rc_p, out_p = run_census(main_tip)
    rc_r, out_r = run_reach(main_tip)
    pins = {"pr": pr or None, "head": head, "base": base, "predicted_tree": mtree,
            "merge_tree_clean": mt_clean, "merge_tree_note": mt[2][:160],
            "matrix_added": md[0] if md else "", "matrix_deleted": md[1] if md else "",
            "paths": paths, "out_of_scope": [p for p in paths if not in_scope(p)],
            "base_matrix_blob": blob(base, MATRIX_REL), "head_matrix_blob": blob(head, MATRIX_REL),
            "parent": main_tip, "parent_matrix_blob": blob(main_tip, MATRIX_REL),
            "predicted_matrix_blob": blob(mtree, MATRIX_REL) if mtree else "",
            "blobs": {p: blob(head, p) for p in paths if p != MATRIX_REL},
            "main_moved_past_base": main_tip != base,
            "parent_matrix_differs_from_base": blob(main_tip, MATRIX_REL) != blob(base, MATRIX_REL),
            "mode": mode,
            "census_exit_at_base": rc_b, "census_exit_at_parent": rc_p, "reach_exit_at_parent": rc_r,
            "census_at_base": figures(out_b),
            "census_at_parent": figures(out_p),
            "rows_at_base": mover(out_b, "section_2.1_rows_at_ref"),
            "rows_at_parent": mover(out_p, "section_2.1_rows_at_ref"),
            "outside_at_base": mover(out_b, "tokens_outside_the_two_tables"),
            "outside_at_parent": mover(out_p, "tokens_outside_the_two_tables"),
            "prev_at_parent": prev_figures(out_r),
            "delta_rows": str(drows), "delta_outside": str(dout),
            "origin_main_at_predict": main_tip,
            "pr_body_sha256": hashlib.sha256(
                gh("pr", "view", str(pr), "--json", "body")[1].encode("utf-8")).hexdigest()
                if pr else ""}
    io.open(pins_path, "w", encoding="utf-8", newline="").write(
        json.dumps(pins, indent=1, sort_keys=True) + "\n")
    print("head=%s base=%s parent=%s paths=%d" % (head[:11], base[:11], main_tip[:11], len(paths)))
    print("predicted_tree=%s predicted_matrix_blob=%s merge_tree_clean=%s"
          % (mtree[:12], pins["predicted_matrix_blob"][:12], mt_clean))
    print("matrix_delta=+%s/-%s" % (pins["matrix_added"], pins["matrix_deleted"]))
    print("main_moved_past_base=%s parent_matrix_differs_from_base=%s"
          % (pins["main_moved_past_base"], pins["parent_matrix_differs_from_base"]))
    print("base_matrix_blob=%s parent_matrix_blob=%s head_matrix_blob=%s"
          % (pins["base_matrix_blob"][:12], pins["parent_matrix_blob"][:12],
             pins["head_matrix_blob"][:12]))
    print("section_2.1_rows base=%s parent=%s expected_tokens_outside_parent=%s"
          % (pins["rows_at_base"], pins["rows_at_parent"], pins["outside_at_parent"]))
    print("out_of_scope=%s" % (pins["out_of_scope"] or "none"))
    print("declared_deltas section_2.1_rows=+%d tokens_outside=+%d" % (drows, dout))
    print("pins=%s" % pins_path)
    print("instrument_sha256_16=%s" % hashlib.sha256(io.open(__file__, "rb").read()).hexdigest()[:16])
    # The census at the merge-base and the census at the landing parent are expected to differ when
    # another unit landed between them: that drift is what section 2.4 exists to measure, so it is
    # reported here, not gated. What predict gates is that both readings are usable and that the
    # merge itself is clean, in scope and additive. The parent-to-landed equality is prove()'s job.
    fb, fp = pins["census_at_base"], pins["census_at_parent"]
    unreadable = ["%s@%s" % (tag, k) for tag, f in (("base", fb), ("parent", fp))
                  for k in CORE_CENSUS_FIELDS if f.get(k) in ("?", "", None)]
    drift = [(k, fb.get(k), fp.get(k)) for k in INVARIANT
             if fb.get(k, "?") not in ("?", "") and fp.get(k, "?") != fb.get(k, "?")]
    print("census_base_to_parent_drift=%d %s" % (len(drift), drift or "none"))
    cond = [("merge_tree_clean", mt_clean), ("merge_tree_wrote_a_tree", bool(mtree)),
            ("matrix_in_the_delta", bool(md)), ("in_scope", not pins["out_of_scope"]),
            ("merge_product_has_a_matrix_blob", bool(pins["predicted_matrix_blob"])),
            ("census_fields_readable", not unreadable),
            ("census_ran_at_base", rc_b == 0), ("census_ran_at_parent", rc_p == 0),
            ("section_2_3_instrument_ran_at_parent", rc_r == 0),
            ("carry_forward_matches_published",
             pins["prev_at_parent"].get("commit_citations") == EXPECT_PREV["commit_citations"])]
    # An additive round proves itself by deleting nothing. A replace round deletes the block it swaps, so its
    # equivalent claim is the reconstruction: base matrix + this bundle's authored blocks == committed matrix.
    if mode == "replace":
        # The reconstruction is authored against the matrix at the merge-base. When main moved without
        # touching that file the two blobs are the same object and the reading transfers to the landing
        # parent; when they differ the guard has to run against the parent, and the head is then not a
        # descendant of it, so its changed-path list carries other units' files and the run is not usable.
        sbase = main_tip if pins["parent_matrix_differs_from_base"] else base
        src, sout = run_scope(head, sbase, drows, dout)
        cond.append(("block_swap_reconstructs_the_matrix", src == 0 and "SCOPE=GREEN" in sout))
        print("scope_guard_parent_blob_matches_base=%s between=%s and %s: exit=%d %s" % (
            not pins["parent_matrix_differs_from_base"], sbase[:11], head[:11], src,
            " | ".join(x for x in sout.strip().split("\n")
                       if x.startswith(("mode=", "reconstruction", "SCOPE", "  REJECT",
                                        "delta", "history_rows")))[:260]))
    else:
        cond.append(("purely_additive", pins["matrix_deleted"] == "0"))
    bad = [k for k, ok in cond if not ok]
    if unreadable:
        print("unreadable_census_fields=%s" % unreadable[:6])
    print("prev_at_parent: commit_citations=%s unreachable=%s history_rows=%s"
          % (pins["prev_at_parent"].get("commit_citations"),
             pins["prev_at_parent"].get("commit_citations_not_on_ref"),
             pins["prev_at_parent"].get("history_rows")))
    print("mode=%s conditions=%d unmet=%s" % (mode, len(cond), bad or "none"))
    print("PREDICT=%s" % ("OK" if not bad else "RED"))
    return 0 if not bad else 1


def prove(landed, pins_path):
    if not os.path.isfile(pins_path):
        print("PROVE=RED reason=pins_missing run --predict first (%s)" % pins_path)
        return 1
    pins = json.loads(io.open(pins_path, encoding="utf-8").read())
    parent = pins.get("parent") or pins.get("base")
    results = []

    def claim(name, passed, detail):
        results.append(passed)
        print("CLAIM %-11s %-4s %s" % (name, "PASS" if passed else "FAIL", detail))

    parents = git("rev-parse", "%s^" % landed)[1].strip()
    tree = git("rev-parse", "%s^{tree}" % landed)[1].strip()
    if not tree:
        print("PROVE=RED reason=landed_commit_not_in_this_clone sha=%s" % landed[:11])
        return 1
    claim("tree", tree == pins["predicted_tree"], "landed=%s predicted=%s"
          % (tree[:12], pins["predicted_tree"][:12]))
    claim("parent", parents in (pins["parent"], pins["base"]),
          "parent=%s measured_parent=%s merge_base=%s parent_matrix_blob=%s base_matrix_blob=%s "
          "main_moved=%s" % (parents[:11], pins["parent"][:11], pins["base"][:11],
                             blob(parents, MATRIX_REL)[:12], pins["base_matrix_blob"][:12],
                             blob(parents, MATRIX_REL) != pins["base_matrix_blob"]))
    mism = [("%s landed=%s head=%s" % (p, blob(landed, p), d))
            for p, d in sorted(pins["blobs"].items()) if blob(landed, p) != d]
    mtx_ok = blob(landed, MATRIX_REL) == pins["predicted_matrix_blob"]
    claim("blobs", not mism and mtx_ok, "bundle_paths=%d identical=%s matrix_equals_merged_blob=%s%s"
          % (len(pins["blobs"]), not mism, mtx_ok, "" if not mism else " " + str(mism[:3])))
    rows = numstat(parents, landed)
    md = next((r for r in rows if r[2] == MATRIX_REL), None)
    outside = [r[2] for r in rows if not in_scope(r[2])]
    claim("delta", bool(md) and md[0] == pins["matrix_added"] and
          md[1] == pins["matrix_deleted"] and not outside,
          "matrix=+%s/-%s expected=+%s/-%s changed=%d out_of_scope=%s" %
          (md[0] if md else "?", md[1] if md else "?", pins["matrix_added"], pins["matrix_deleted"],
           len(rows), outside or "none"))

    text = git("show", "%s:%s" % (landed, MATRIX_REL))[1].replace("\r\n", "\n")
    parent_text = git("show", "%s:%s" % (parent, MATRIX_REL))[1].replace("\r\n", "\n")
    counts = (text.count(HEADING), text.count(OWN_ROW_MARK))
    req_same = six_cell(text) == six_cell(parent_text)
    claim("content", counts == (1, 1) and req_same,
          "heading=%d own_row=%d requirement_lines_identical_to_parent=%s n=%d"
          % (counts[0], counts[1], req_same, len(six_cell(text))))
    tbl = io.open(os.path.join(REPO, *BUNDLE_REL.split("/"), "rowpointer-summary.md"),
                  encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")[0]
    hdr = [l for l in text.split("\n") if l.startswith(TBL_HDR)]
    claim("table", bool(hdr) and hdr[0] == tbl, "matrix_header_equals_bundle=%s n=%d"
          % (bool(hdr) and hdr[0] == tbl, len(hdr)))

    prc, pout = run_census(parent)
    lrc, lout = run_census(landed)
    fig_p, fig_l = figures(pout), figures(lout)
    moved = [(k, fig_p.get(k), fig_l.get(k)) for k in INVARIANT
             if fig_p.get(k, "?") not in ("?", "") and fig_l.get(k, "?") != fig_p.get(k)]
    drows = int(pins.get("delta_rows", 1))
    dout = int(pins.get("delta_outside", 1))
    want_rows = str(int(pins["rows_at_parent"]) + drows)
    got_rows = mover(lout, "section_2.1_rows_at_ref")
    got_out = mover(lout, "tokens_outside_the_two_tables")
    want_out = str(int(pins["outside_at_parent"]) + dout)
    claim("census", prc == 0 and lrc == 0 and not moved and got_rows == want_rows
          and got_out == want_out,
          "parent_exit=%d landed_exit=%d requirement_fields_moved=%s rows=%s want=%s outside=%s want=%s"
          % (prc, lrc, moved or "none", got_rows, want_rows, got_out, want_out))

    brc, bout = run_census(PUBLISHED_REF)
    multi = ("pointers_by_class", "none_on_main_rows")
    got_pub = {k: (line_of(bout, k + "=") if k in multi else field(bout, k))
               for k in sorted(PUBLISHED)}
    bad_pub = ["%s want=%s got=%s" % (k, PUBLISHED[k], got_pub[k])
               for k in sorted(PUBLISHED) if got_pub[k] != PUBLISHED[k]]
    claim("published", brc == 0 and not bad_pub, "ref=%s mismatch=%s"
          % (PUBLISHED_REF, bad_pub or "none"))

    lreach = run_reach(landed)
    preach = run_reach(parent)
    fp, fl = pins.get("prev_at_parent") or {}, prev_figures(lreach[1])
    pmiss = ["%s want=%s got=%s" % (k, EXPECT_PREV[k], fl.get(k)) for k in sorted(EXPECT_PREV)
             if (fl.get(k) or "?").split()[0] != EXPECT_PREV[k]]
    pmoved = [(k, fp.get(k), fl.get(k)) for k in PREV_KEYS
              if fp.get(k) not in (None, "?") and fl.get(k) != fp.get(k)]
    want_prev_hist = str(int(fp.get("history_rows", "0") or 0) + drows)
    claim("carryforward", lreach[0] == 0 and preach[0] == 0 and not pmiss
          and all(k == "history_rows" for k, _, _ in pmoved)
          and fl.get("history_rows") == want_prev_hist,
          "commit_citations=%s unreachable=%s history_rows=%s want=%s fields_moved=%s published=%s" % (
              fl.get("commit_citations"), fl.get("commit_citations_not_on_ref"),
              fl.get("history_rows"), want_prev_hist,
              [k for k, _, _ in pmoved] or "none", pmiss or "all_match"))

    moved_parent = pins["parent_matrix_blob"] != pins["base_matrix_blob"]
    landed_is_merged = blob(landed, MATRIX_REL) == pins["predicted_matrix_blob"]
    landed_is_head = blob(landed, MATRIX_REL) == pins["head_matrix_blob"]
    ctl_census = not moved
    ctl_supersede = (not moved_parent) or (landed_is_merged and not landed_is_head)
    forged = dict(pins["blobs"])
    key = sorted(forged)[0]
    forged[key] = "0" * 40
    ctl_forge = any(blob(landed, p) != d for p, d in forged.items())
    mutant = text.replace("VERIFIED (was", "VERIFIEDX (was", 1)
    ctl_shape = "VERIFIED:7" not in run_shape(mutant)
    print("CONTROL requirement_census  %-4s parent=%s landed=%s requirement fields moved=%d "
          "(must be 0: no cell edited by this unit)" % (ctl_census, pins["rows_at_parent"], got_rows,
                                                        len(moved)))
    print("CONTROL superseded_blob     %-4s main_moved=%s parent_blob_differs=%s landed==merged=%s "
          "landed==head=%s" % (ctl_supersede, pins["main_moved_past_base"], moved_parent,
                               landed_is_merged, landed_is_head))
    print("CONTROL planted_digest      %-4s forging %s must trip the blob leg" % (ctl_forge, key))
    print("CONTROL planted_status_move %-4s moving a VERIFIED token must trip the VERIFIED:7 pin"
          % ctl_shape)
    controls = [ctl_census, ctl_supersede, ctl_forge, ctl_shape]
    red = results.count(False)
    ok = not red and all(controls)
    print("PROVE=%s claims=%d failed=%d controls=%s" %
          ("GREEN" if ok else "RED", len(results), red, controls))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--predict", action="store_true")
    ap.add_argument("--prove")
    ap.add_argument("--pr", type=int, default=0)
    ap.add_argument("--head", default="", help="predict without a pull request")
    ap.add_argument("--main", default="", help="the commit the merge is expected to land on top of")
    ap.add_argument("--delta-rows", default="1", help="section 2.1 history rows this unit's insert adds")
    ap.add_argument("--delta-outside", default="1",
                    help="hex tokens outside the two tables this unit's insert adds")
    ap.add_argument("--mode", default="insert", choices=("insert", "replace"),
                    help="insert: the patch may delete no matrix line; replace: the deletions must be exactly"
                         " the section 2.4 block, proved by the scope guard's byte reconstruction")
    ap.add_argument("--pins", default=os.path.join(os.environ.get("LOCALAPPDATA", "."), "cubi-gates",
                                                   "rowpointer-landing-pins.json"))
    args = ap.parse_args()
    if args.predict:
        if not args.pr and not args.head:
            print("PREDICT=RED reason=--pr_or_--head_required")
            return 1
        return predict(args.pr, args.pins, args.head or None, args.main or None,
                       (int(args.delta_rows), int(args.delta_outside)), args.mode)
    if args.prove:
        return prove(args.prove.strip(), args.pins)
    print("nothing to do")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
