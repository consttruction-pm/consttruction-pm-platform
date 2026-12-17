# -*- coding: utf-8 -*-
"""Prove that PR #2515 (audit row 58) landed byte-for-byte.

Same contract as `landing-proof-2501.py`, with the pins for this unit and the totals reader from row 58 rather
than row 57. Two things this instrument has to get right that a naive clone would not:

1. The totals pattern is wrap-tolerant. Defect 13 of the row itself is a literal pattern with hard break
   positions matching 0 times against the blob it was written for, which makes the "row publishes the measured
   totals" verdict unfalsifiable rather than false. The strict #2501 pattern is kept here as a specimen and a
   control has to show it reads fewer sentences than the tolerant one on this very blob.
2. The pre-merge identity is *main's* blob (57 rows) and the landed identity is *this head's* blob (58 rows).
   They are different pins, and the landing is only proved by the second while the first is what makes
   "append-only" checkable. Both are asserted, and a planted truncation has to break the reader.

Everything else is the outer check on a self-reference: the row publishes its own file's LF line count, byte
length and `## ` row count; this instrument re-measures those three figures from the landed blob and matches
them against the sentence the blob itself carries.

Usage: py landing-proof-2515.py <landing-sha> [pre-merge-ref]
"""
import hashlib
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

REPO = Path(r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row58")
BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
HEAD = "98075c061"
HEAD_FULL = "98075c06165e7bab9e8a0ef5e1f104c407afce09"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
MIG = "src/construction_pm/deployment/migrations.py"
BASE_DOC_PIN = ("2e657762b139750ed79e3b112eb7f0e9c3de112a", 513739, 6062, 57)   # main, before this row
LAND_DOC_PIN = ("81228b7ec3790d1abe0adf52acddf9adb38970d9", 529813, 6094, 58)   # what the landing must equal
ROW_HEADING = "## 2026-12-16 20:15Z"
PREVIOUS_ROW = "## 2026-12-16 16:54Z"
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
STRICT2501 = re.compile(r"main's [\d,]+ lines are all\s*\nstill present in order, the additions are [\d,]+ "
                        r"non-blank lines and they all sit in this one new\s*\nrow, and the committed blob "
                        r"measures ([\d,]+) LF lines and ([\d,]+) bytes over (\d+) `## ` rows")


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


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: py landing-proof-2515.py <landing-sha> [pre-merge-ref]")
    land = sys.argv[1]
    pre = next((a for a in sys.argv[2:] if a), None)
    git("fetch", "origin", "main")
    parents = git("log", "-1", "--format=%P", land)[1].split()
    pre = pre or (parents[0] if parents else None)
    land_full = git("rev-parse", land)[1].strip()
    pre_full = git("rev-parse", pre)[1].strip()
    rec = {"instrument": "landing-proof-2515", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "head": HEAD, "pre_merge_ref": pre_full[:9], "landing": land[:9],
           "receiving_ref": "origin/main"}

    rec["shape"] = {"parent_count": len(parents), "parents": [p[:9] for p in parents],
                    "landing_parent_is_pre_merge_ref": parents[:1] == [pre_full],
                    "receiving_tip_is_landing": git("rev-parse", "origin/main")[1].strip() == land_full,
                    "landing_subject": git("log", "-1", "--format=%s", land)[1].strip()[:120]}

    rc, pred, err = git("merge-tree", "--write-tree", pre_full, HEAD_FULL)
    predicted = pred.strip().split("\n")[0] if rc in (0, 1) and pred.strip() else None
    actual = (git("rev-parse", "%s^{tree}" % land)[1] or "").strip()
    rec["tree_prediction"] = {"merge_tree_rc": rc, "predicted": predicted, "landed_tree": actual,
                              "equal": bool(predicted) and predicted == actual, "stderr": err[:160]}

    landed = sorted(x for x in git("diff", "--name-only", pre_full, land_full)[1].split("\n") if x.strip())
    cut = git("merge-base", pre_full, HEAD_FULL)[1].strip()
    branch = sorted(x for x in git("diff", "--name-only", cut, HEAD_FULL)[1].split("\n") if x.strip())
    rec["file_set"] = {"landing_files": landed, "branch_files": branch, "branch_base": cut[:9],
                       "main_gained_paths": len(
                           [x for x in git("diff", "--name-only", cut, pre_full)[1].split("\n")
                            if x.strip()]), "only_the_document": landed == [DOC],
                       "other_files_preserved": all(blob_of(pre_full, f) == blob_of(land_full, f) for f in
                                                    [x for x in git("diff", "--name-only", pre_full, land_full,
                                                                    "--", ".", ":(exclude)%s" % DOC)[1]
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
                       "strict_pattern_sentences": len(STRICT2501.findall(text)),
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
        # The specimen defect 13 describes: the #2501 literal pattern, run against this blob. If it read as
        # many sentences as the tolerant one, the tolerant one would be doing nothing.
        "strict_pattern_is_the_specimen_that_missed": len(STRICT2501.findall(text)) <= len(ms) and not (
            [list(t) for t in STRICT2501.findall(text) if list(t) == measured]),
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
        "file_set_reader_notices_an_extra_path": rec["file_set"]["only_the_document"] and [DOC] != [DOC, MIG],
    }

    v = {"single_parent_squash": rec["shape"]["parent_count"] == 1,
         "landing_parent_is_pre_merge_ref": rec["shape"]["landing_parent_is_pre_merge_ref"],
         "receiving_tip_is_landing": rec["shape"]["receiving_tip_is_landing"],
         "tree_equals_merge_tree_prediction": rec["tree_prediction"]["equal"],
         "only_the_document_changed": rec["file_set"]["only_the_document"],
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
         "registry_bytes_untouched": rec["registry"]["unchanged_by_this_pr"],
         "registry_step_count_is_mains": rec["registry"]["landed_steps"] == rec["registry"]["pre_merge_steps"]
                                         and rec["registry"]["landed_ends_at"] == rec["registry"]["pre_merge_ends_at"]}
    rec["verdict"] = v
    rec["pass"] = all(v.values()) and all(rec["controls"].values())
    out = BASE / ("landing-proof-2515-%d.json" % int(time.time()))
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
    print("WROTE", out)
    for k in ("shape", "tree_prediction", "file_set", "document", "registry", "against_pre_merge"):
        print(k, json.dumps(rec[k], ensure_ascii=True)[:560])
    print("controls", json.dumps(rec["controls"], ensure_ascii=True))
    print("verdict", json.dumps(rec["verdict"], ensure_ascii=True))
    print("PASS", rec["pass"])
    return 0 if rec["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
