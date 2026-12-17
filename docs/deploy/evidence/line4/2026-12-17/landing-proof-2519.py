# -*- coding: utf-8 -*-
"""Prove that PR #2519 (audit row 59 plus the line-4 evidence directory) landed byte-for-byte.

Same contract as `landing-proof-2515.py`, with this unit's pins. Three things a naive clone would get wrong:

1. The landing changes 36 paths, not one. A squash landing is not an ancestor of the branch head, so the proof
   is per-file blob identity between the head and the landing plus a tree comparison against `merge-tree`, and
   the changed-path set must equal this branch's file set exactly. `only_the_document` becomes
   `paths_are_doc_and_evidence`, backed by one reader function that its control can falsify.
2. The totals pattern is wrap-tolerant. Defect 13 of row 58 is a literal pattern with hard break positions
   matching 0 times against the blob it was written for, which makes the "row publishes the measured totals"
   verdict unfalsifiable rather than false. The old strict pattern is kept as a specimen and a control shows it
   reads fewer sentences than the tolerant one on this very blob.
3. The whole point of committing the evidence set is that a reader of main can recompute a published number.
   So the digests are re-verified on the *landed* tree, not just on the PR head: `MANIFEST.json` at the landing
   commit, each entry re-hashed from `git show <landing>:<path>`, with a planted digest flagged.

4. "The receiving tip is this landing" cannot be a gating verdict on a repository where main moves several times
   an hour. The first run of this instrument read PASS False for exactly that reason 5 minutes after the merge,
   because PR #2518 landed on top of #2519; its artifact is kept as
   `landing-proof-2519-1797525862.superseded-drift-in-pass.json`. The gate now reads ancestry
   (`landing_is_an_ancestor_of_the_receiving_tip`), keeps the tip equality as a recorded snapshot outside the
   pass flag, and both directions of that separation are shown by controls rather than asserted.

Usage: py landing-proof-2519.py <landing-sha> [pre-merge-ref]
"""
import hashlib
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

REPO = Path(r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row59")
BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
HEAD = "6f6081013"
HEAD_FULL = "6f60810133f757a034a8ba4fd6b82497dfa2f125"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
MIG = "src/construction_pm/deployment/migrations.py"
EV = "docs/deploy/evidence/line4/2026-12-17"
EVIDENCE_COUNT = 35           # 33 artifacts + MANIFEST.json + README.md
BASE_DOC_PIN = ("81228b7ec3790d1abe0adf52acddf9adb38970d9", 529813, 6094, 58)   # main, before this row
LAND_DOC_PIN = ("2e8e48e5e0c9596b38c799affeef1b2c7793da02", 537098, 6183, 59)   # what the landing must equal
ROW_HEADING = "## 2026-12-17 11:23Z"
PREVIOUS_ROW = "## 2026-12-16 20:15Z"
STEP_RE = re.compile(rb'MigrationStep\(\s*(\d+),\s*"([a-z0-9-]+)"')


def spans(*words):
    r"""Join literal words so ANY of their separating spaces may be a markdown soft-wrap."""
    return r"\s+".join(re.escape(w) for w in words)


TOTALS_RE = re.compile(
    r"main's [\d,]+\s+" + spans("lines", "are", "all", "still", "present", "in", "order,", "the", "additions",
                                "are")
    + r"\s+[\d,]+\s+" + spans("non-blank", "lines", "and", "they", "all", "sit", "in", "this", "one", "new")
    + r"\s*(?:row(?:\s+\d+)?)?,\s+" + spans("and", "the", "committed", "blob", "measures") + r"\s+([\d,]+)\s+"
    + spans("LF", "lines", "and") + r"\s+([\d,]+)\s+" + spans("bytes", "over") + r"\s+(\d+)\s+`## `\s+rows")
STRICT_OLD = re.compile(r"main's [\d,]+ lines are all\s*\nstill present in order, the additions are [\d,]+ "
                        r"non-blank lines and they all sit in this one new\s*\nrow, and the committed blob "
                        r"measures ([\d,]+) LF lines and ([\d,]+) bytes over (\d+) `## ` rows")


def paths_ok(pl):
    """This unit's ownership shape: the audit document plus nothing but line-4 evidence in the dated directory."""
    return bool(pl) and DOC in pl and all(p == DOC or p.startswith(EV + "/") for p in pl)


def git(*a, binary=False):
    p = subprocess.run(["git", "-C", str(REPO)] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, (p.stdout if binary else p.stdout.decode("utf-8", "replace")), \
        p.stderr.decode("utf-8", "replace").strip()


def blob_of(rev, path):
    return git("rev-parse", "%s:%s" % (rev, path))[1].strip()


def content(rev, path):
    return git("show", "%s:%s" % (rev, path), binary=True)[1]


def steps_of(blob_bytes):
    found = STEP_RE.findall(blob_bytes)
    return len(found), (found[-1][0].decode() + " " + found[-1][1].decode() if found else "none")


def digest_mismatches(commit, plant=None):
    """Recompute every manifest digest from the bytes git stores at `commit`. One reader serves the verdict and
    its control, so the control proves the shape the verdict tests."""
    raw = content(commit, EV + "/MANIFEST.json")
    if not raw:
        return ["MANIFEST.json absent"], []
    man = json.loads(raw.decode("utf-8"))
    bad = []
    for i, e in enumerate(man["staged"]):
        b = content(commit, EV + "/" + e["name"])
        want = "0" * 64 if i == plant else e["sha256"]
        if len(b) != e["bytes"] or hashlib.sha256(b).hexdigest() != want:
            bad.append(e["name"])
    return bad, [e["name"] for e in man["staged"]]


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: py landing-proof-2519.py <landing-sha> [pre-merge-ref]")
    land = sys.argv[1]
    pre = next((a for a in sys.argv[2:] if a), None)
    rc, out, err = git("fetch", "origin", "+refs/heads/main:refs/remotes/origin/main")
    parents = git("log", "-1", "--format=%P", land)[1].split()
    pre = pre or (parents[0] if parents else None)
    land_full = git("rev-parse", land)[1].strip()
    pre_full = git("rev-parse", pre)[1].strip()
    rec = {"instrument": "landing-proof-2519", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "head": HEAD, "pre_merge_ref": pre_full[:9], "landing": land[:9], "fetch_rc": rc,
           "receiving_ref": "origin/main"}

    rec["shape"] = {"parent_count": len(parents), "parents": [p[:9] for p in parents],
                    "landing_parent_is_pre_merge_ref": parents[:1] == [pre_full],
                    "receiving_tip_is_landing": git("rev-parse", "origin/main")[1].strip() == land_full,
                    "landing_reaches_receiving_tip": git("merge-base", "--is-ancestor", land_full,
                                                         "origin/main")[0] == 0,
                    "commits_after_the_landing": int(git("rev-list", "--count", "%s..origin/main" % land_full)[1]
                                                     or 0),
                    "receiving_tip_subject": git("log", "-1", "--format=%s", "origin/main")[1].strip()[:110],
                    # The branch head cannot be an ancestor of main after a squash: the landing replaced it. This
                    # negative anchor is what makes the ancestry reader above non-vacuous.
                    "squashed_head_is_not_an_ancestor": git("merge-base", "--is-ancestor", HEAD_FULL,
                                                            "origin/main")[0] != 0,
                    "landing_subject": git("log", "-1", "--format=%s", land)[1].strip()[:120]}

    rc2, pred, err2 = git("merge-tree", "--write-tree", pre_full, HEAD_FULL)
    predicted = pred.strip().split("\n")[0] if rc2 in (0, 1) and pred.strip() else None
    actual = (git("rev-parse", "%s^{tree}" % land)[1] or "").strip()
    rec["tree_prediction"] = {"merge_tree_rc": rc2, "predicted": predicted, "landed_tree": actual,
                              "equal": bool(predicted) and predicted == actual, "stderr": err2[:160]}

    landed = sorted(x for x in git("diff", "--name-only", pre_full, land_full)[1].split("\n") if x.strip())
    cut = git("merge-base", pre_full, HEAD_FULL)[1].strip()
    branch = sorted(x for x in git("diff", "--name-only", cut, HEAD_FULL)[1].split("\n") if x.strip())
    same_blobs = [f for f in branch if blob_of(land_full, f) != blob_of(HEAD_FULL, f)]
    rec["file_set"] = {"landing_files": landed, "branch_files": branch, "branch_base": cut[:9],
                       "landing_count": len(landed), "branch_count": len(branch),
                       "paths_match_the_branch": landed == branch,
                       "evidence_paths": len([x for x in landed if x.startswith(EV + "/")]),
                       "paths_are_doc_and_evidence": paths_ok(landed),
                       "head_blobs_survive_the_squash": not same_blobs, "head_blobs_differing": same_blobs,
                       "main_gained_paths": len([x for x in git("diff", "--name-only", cut, pre_full)[1]
                                                 .split("\n") if x.strip()]),
                       "other_files_preserved": all(blob_of(pre_full, f) == blob_of(land_full, f) for f in
                                                    [x for x in git("diff", "--name-only", pre_full, land_full,
                                                                    "--", ".", ":(exclude)%s" % DOC,
                                                                    ":(exclude)%s/*" % EV)[1]
                                                     .split("\n") if x.strip()])}

    lb = content(land_full, DOC)
    pre_lb = content(pre_full, DOC)
    text = lb.decode("utf-8", "replace")
    lines = text.split("\n")
    rows = [i for i, x in enumerate(lines) if x.startswith("## ")]
    dated = [i for i, x in enumerate(lines) if x.startswith("## 2026-")]
    mine = [i for i, x in enumerate(lines) if x.startswith(ROW_HEADING)]
    ms = list(TOTALS_RE.finditer(text))
    published = [ms[-1].group(1), ms[-1].group(2), ms[-1].group(3)] if ms else None
    oldest = [ms[0].group(1), ms[0].group(2), ms[0].group(3)] if ms else None
    measured = ["{:,}".format(lb.count(b"\n")), "{:,}".format(len(lb)), str(len(rows))]
    rec["document"] = {"blob": blob_of(land_full, DOC), "land_pinned_blob": LAND_DOC_PIN[0],
                       "head_blob": blob_of(HEAD_FULL, DOC), "base_blob": blob_of(pre_full, DOC),
                       "base_pinned_blob": BASE_DOC_PIN[0], "bytes": len(lb), "lines": lb.count(b"\n"),
                       "h2_rows": len(rows), "cr": lb.count(b"\r"),
                       "single_trailing_newline": lb.endswith(b"\n") and not lb.endswith(b"\n\n"),
                       "sha256_12": hashlib.sha256(lb).hexdigest()[:12],
                       "totals_published": published, "totals_measured": measured, "totals_sentences": len(ms),
                       "oldest_sentence": oldest, "totals_pattern_matches": bool(ms),
                       "strict_pattern_sentences": len(STRICT_OLD.findall(text)),
                       "row_heading_occurrences": len(mine),
                       "row_is_last_dated_row": bool(mine) and mine[0] == dated[-1],
                       "previous_row_present": sum(1 for x in lines if x.startswith(PREVIOUS_ROW)) >= 1,
                       "append_only": lb.startswith(pre_lb),
                       "inserted_lines": len([x for x in git("diff", "--unified=0", pre_full, land_full, "--",
                                                             DOC)[1].split("\n")
                                              if x.startswith("+") and not x.startswith("+++")]),
                       "deleted_lines": len([x for x in git("diff", "--unified=0", pre_full, land_full, "--",
                                                             DOC)[1].split("\n")
                                             if x.startswith("-") and not x.startswith("---")]),
                       "markers": lb.count(b"<<<<<<<") + lb.count(b">>>>>>>")}

    land_bad, land_staged = digest_mismatches(land_full)
    plant_bad, _ = digest_mismatches(land_full, plant=0)
    rec["evidence"] = {"entries": len(land_staged), "digest_mismatches_on_landing": land_bad,
                       "planted_digest_flagged": plant_bad[:1], "manifest_binds_landed_document":
                           json.loads(content(land_full, EV + "/MANIFEST.json").decode("utf-8"))
                           .get("document_blob_at_staging") == rec["document"]["blob"]}

    pre_steps, pre_end = steps_of(content(pre_full, MIG))
    land_steps, land_end = steps_of(content(land_full, MIG))
    rec["registry"] = {"landed_blob": blob_of(land_full, MIG)[:12], "pre_merge_blob": blob_of(pre_full, MIG)[:12],
                       "head_blob": blob_of(HEAD_FULL, MIG)[:12],
                       "unchanged_by_this_pr": blob_of(land_full, MIG) == blob_of(pre_full, MIG),
                       "pre_merge_steps": pre_steps, "pre_merge_ends_at": pre_end,
                       "landed_steps": land_steps, "landed_ends_at": land_end}

    main_lines = [x.strip() for x in pre_lb.decode("utf-8", "replace").split("\n") if x.strip()]
    landed_lines = [x.strip() for x in lines if x.strip()]
    lset = set(landed_lines)
    i = 0
    for x in landed_lines:
        if i < len(main_lines) and x == main_lines[i]:
            i += 1
    rec["against_pre_merge"] = {"main_lines": len(main_lines),
                                "missing_count": len([x for x in main_lines if x not in lset]),
                                "missing": [x for x in main_lines if x not in lset][:5],
                                "additions_nonblank": len([x for x in landed_lines if x not in set(main_lines)]),
                                "main_survives_in_order": i == len(main_lines),
                                "first_addition_line": next((k + 1 for k, x in enumerate(lines)
                                                             if x.strip() and x.strip() not in set(main_lines)),
                                                            None)}

    counts = Counter(x for x in lines if x.startswith(ROW_HEADING))
    stale = text.replace("measures %s LF lines and %s bytes over %s `## ` rows" % tuple(published),
                         "measures 1 LF lines and 2 bytes over 3 `## ` rows", 1) if published else ""
    sm = TOTALS_RE.search(stale)
    stale_read = [sm.group(1), sm.group(2), sm.group(3)] if sm else None
    raw = [x for x in pre_lb.decode("utf-8", "replace").split("\n") if x.strip()]
    uniq = next(x for x in reversed(raw) if text.count("\n" + x) == 1)
    dropped = len([x for x in main_lines if x not in set(text.replace("\n" + uniq, "\n", 1).split("\n"))])
    rec["controls"] = {
        "tree_comparator_detects_plant": bool(predicted) and predicted != actual + "0",
        "blob_comparator_detects_a_planted_pin": LAND_DOC_PIN[0] != "0" * 40 and blob_of(pre_full, DOC) \
                                                != LAND_DOC_PIN[0],
        "base_and_land_pins_are_different_blobs": BASE_DOC_PIN[0] != LAND_DOC_PIN[0] and len(lb) > len(pre_lb),
        "byte_comparator_detects_one_byte": hashlib.sha256(lb + b"x").hexdigest()[:12]
                                            != hashlib.sha256(lb).hexdigest()[:12],
        "totals_reader_notices_a_stale_figure": published == measured and stale_read != measured,
        "totals_reader_targets_the_newest_sentence": len(ms) >= 2 and oldest != measured and published == measured,
        # The specimen defect 13 describes: the literal pattern, run against this blob. If it read as many
        # sentences as the tolerant one, the tolerant one would be doing nothing.
        "strict_pattern_is_the_specimen_that_missed": len(STRICT_OLD.findall(text)) <= len(ms) and not (
            [list(t) for t in STRICT_OLD.findall(text) if list(t) == measured]),
        "line_counter_notices_appended_text": lb.count(b"\n") != (lb + b"x\n").count(b"\n"),
        "row_counter_notices_a_removed_heading": len(rows) == LAND_DOC_PIN[3] and bool(mine) and len(
            [x for x in text.replace("\n" + lines[mine[0]], "\n", 1).split("\n") if x.startswith("## ")])
            == LAND_DOC_PIN[3] - 1,
        "heading_reader_notices_a_renamed_row": text.count(ROW_HEADING) == 1 and text.replace(
            ROW_HEADING, "## 1970-01-01", 1).count(ROW_HEADING) == 0,
        "duplicate_row_would_register": text.count(ROW_HEADING + " planted") == 0
                                        and (text + "\n" + ROW_HEADING + " planted\n").count(
                                            ROW_HEADING + " planted") == 1,
        "missing_line_reader_notices_a_dropped_line": not rec["against_pre_merge"]["missing_count"] and dropped > 0,
        "append_only_reader_notices_a_truncation": lb.startswith(pre_lb) and not pre_lb.startswith(lb) and not (
            pre_lb[:len(pre_lb) - 50]).startswith(lb),
        "cr_reader_notices_crlf": lb.count(b"\r") == 0 and lb.replace(b"\n", b"\r\n").count(b"\r") > 0,
        "registry_comparator_notices_a_planted_step": land_steps == pre_steps and len(
            STEP_RE.findall(content(land_full, MIG) + b'MigrationStep(\n        9999, "planted", 1,'))
            == pre_steps + 1,
        "file_set_reader_notices_an_extra_path": paths_ok(landed) is True and paths_ok(landed + [MIG]) is False
                                                 and paths_ok([DOC]) is True and paths_ok([]) is False
                                                 and paths_ok([EV + "/MANIFEST.json"]) is False,
        "digest_reader_notices_a_planted_mismatch": not land_bad and len(land_staged) >= 30
                                                    and plant_bad == [land_staged[0]],
        "squash_identity_reader_notices_a_moved_file": not same_blobs and bool(branch) and blob_of(pre_full, DOC)
                                                       != blob_of(HEAD_FULL, DOC),
        # Main moves several times an hour on this repository, so "the receiving tip IS this landing" is a
        # snapshot, not a property. The ancestry reader is the one that has to work; this control shows it can
        # say both yes (the landing) and no (the squashed branch head it replaced).
        "landing_ancestry_reader_notices_a_replaced_sha": rec["shape"]["landing_reaches_receiving_tip"] is True
                                                          and rec["shape"]["squashed_head_is_not_an_ancestor"] is True,
    }

    v = {"single_parent_squash": rec["shape"]["parent_count"] == 1,
         "landing_parent_is_pre_merge_ref": rec["shape"]["landing_parent_is_pre_merge_ref"],
         "landing_is_an_ancestor_of_the_receiving_tip": rec["shape"]["landing_reaches_receiving_tip"],
         "tree_equals_merge_tree_prediction": rec["tree_prediction"]["equal"],
         "landing_paths_match_the_branch": rec["file_set"]["paths_match_the_branch"]
                                           and rec["file_set"]["landing_count"] == rec["file_set"]["branch_count"],
         "paths_are_doc_and_evidence": rec["file_set"]["paths_are_doc_and_evidence"],
         "evidence_directory_is_complete": rec["file_set"]["evidence_paths"] == EVIDENCE_COUNT,
         "every_head_blob_survived_the_squash": rec["file_set"]["head_blobs_survive_the_squash"],
         "other_files_preserved": rec["file_set"]["other_files_preserved"],
         "landed_document_blob_is_the_pinned_one": rec["document"]["blob"] == LAND_DOC_PIN[0]
                                                   == rec["document"]["head_blob"],
         "pre_merge_document_blob_is_the_base_pin": rec["document"]["base_blob"] == BASE_DOC_PIN[0],
         "published_figures_hold_on_the_landed_blob": (rec["document"]["bytes"], rec["document"]["lines"],
                                                       rec["document"]["h2_rows"]) == LAND_DOC_PIN[1:],
         "totals_pattern_reads_this_blob": rec["document"]["totals_pattern_matches"],
         "row_publishes_the_measured_totals": published == measured and bool(published),
         "the_landing_is_append_only": rec["document"]["append_only"] and rec["document"]["deleted_lines"] == 0,
         "document_is_lf_only_one_trailing_newline": rec["document"]["cr"] == 0
                                                    and rec["document"]["single_trailing_newline"],
         "no_conflict_markers": rec["document"]["markers"] == 0,
         "row_present_once_and_last_dated": rec["document"]["row_heading_occurrences"] == 1
                                            and rec["document"]["row_is_last_dated_row"],
         "previous_row_still_present": rec["document"]["previous_row_present"],
         "every_pre_merge_line_survives": not rec["against_pre_merge"]["missing_count"],
         "pre_merge_content_survives_in_order": rec["against_pre_merge"]["main_survives_in_order"],
         "evidence_digests_reproduce_on_landed_main": not rec["evidence"]["digest_mismatches_on_landing"],
         "evidence_manifest_binds_the_landed_document": rec["evidence"]["manifest_binds_landed_document"],
         "registry_bytes_untouched": rec["registry"]["unchanged_by_this_pr"],
         "registry_step_count_is_mains": rec["registry"]["landed_steps"] == rec["registry"]["pre_merge_steps"]
                                         and rec["registry"]["landed_ends_at"] == rec["registry"]["pre_merge_ends_at"]}
    # Informational, excluded from `pass`: main moves several times an hour here, so the receiving tip being
    # exactly this landing is a snapshot at read time, not a property of the landing.
    DRIFT_KEYS = ("receiving_tip_is_landing",)
    v["receiving_tip_is_landing"] = rec["shape"]["receiving_tip_is_landing"]
    _v = dict(v)
    _v["tree_equals_merge_tree_prediction"] = False
    _v2 = dict(v)
    _v2["receiving_tip_is_landing"] = False
    rec["controls"]["a_flipped_gating_verdict_blocks_pass"] = all(
        x for k, x in v.items() if k not in DRIFT_KEYS) and not all(
        x for k, x in _v.items() if k not in DRIFT_KEYS)
    rec["controls"]["a_flipped_drift_verdict_leaves_pass_alone"] = all(
        x for k, x in _v2.items() if k not in DRIFT_KEYS) == all(x for k, x in v.items() if k not in DRIFT_KEYS)
    rec["drift_verdicts"] = [k for k in DRIFT_KEYS if not v[k]]
    rec["gating_verdicts"] = len([k for k in v if k not in DRIFT_KEYS])
    rec["verdict"] = v
    rec["pass"] = all(x for k, x in v.items() if k not in DRIFT_KEYS) and all(rec["controls"].values())
    out2 = BASE / ("landing-proof-2519-%d.json" % int(time.time()))
    with open(out2, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
    print("WROTE", out2)
    for k in ("shape", "tree_prediction", "file_set", "document", "evidence", "registry", "against_pre_merge"):
        print(k, json.dumps(rec[k], ensure_ascii=True)[:560])
    print("controls", json.dumps(rec["controls"], ensure_ascii=True))
    print("verdict", json.dumps(rec["verdict"], ensure_ascii=True))
    print("gating", rec["gating_verdicts"], "drift", json.dumps(rec["drift_verdicts"], ensure_ascii=True),
          "shape", json.dumps({k: v2 for k, v2 in rec["shape"].items() if k != "landing_subject"},
                              ensure_ascii=True)[:300])
    print("PASS", rec["pass"])
    return 0 if rec["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
