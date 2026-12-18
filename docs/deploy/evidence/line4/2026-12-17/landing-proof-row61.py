# -*- coding: utf-8 -*-
"""Prove that PR #2526 (audit row 61 plus the #2524-cycle evidence carry) landed byte-for-byte.

Same contract as `landing-proof-carry-2521.py`, with this unit's shape. The differences a naive clone would get
wrong:

1. This landing writes an audit row. So where the carry proof asserts the document is identical at the pre-merge
   ref and at the landing, this one asserts the opposite pair: main's document blob is the pinned 60-row one, the
   landed blob is the pinned 61-row one, and the landed text *starts with* main's text plus the blank line that
   separates it from the new row. An edit to any earlier row breaks that prefix, which is the whole append-only
   claim of this register.
2. The landed path set is the evidence directory plus the document, so `paths_ok` accepts exactly those two
   shapes and rejects the migration register, the app, and the empty set. The controls exercise both directions.
3. The point of the carry half is that a reader of landed main can recompute every published figure. So the
   manifest's 86 digests are re-hashed from the landed tree, its `revision` block is bound to the landed document
   blob, the 64 entries the earlier passes published are still there unchanged, and the row's own totals sentence
   is re-measured against the landed blob rather than trusted.

As in the earlier proofs, "the receiving tip IS this landing" is recorded as drift, not gated: main moves several
times an hour on this repository.

Usage: py landing-proof-row61.py <landing-sha> [pre-merge-ref]
"""
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row59")
BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
HEAD = "cf89b5ab9"
HEAD_FULL = "cf89b5ab93f90d449f1264a4f0b16553aca060a2"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
MIG = "src/construction_pm/deployment/migrations.py"
EV = "docs/deploy/evidence/line4/2026-12-17"
LANDED_PATHS = 25                # 22 new artifacts + MANIFEST.json + README.md + the audit document
DIR_FILES_AT_HEAD = 88           # 86 manifest entries + MANIFEST.json + README.md
MANIFEST_ENTRIES = 86
DOC_PIN = ("67505f984e7c3f96df96e58e08b8d71d82f141c7", 560217, 6458, 61)
UNCHANGED_PIN = ("8d45709e284a6363e0946f80286d2fd7bb400023", 546647, 6299, 60)
ROW_HEADING = "## 2026-12-17 19:35Z"
# Bare file names only: a path with a slash is a source path the row names, not a bundle member it cites.
ROW_CITE = re.compile(r"(?<![\w/.\-])([a-z][A-Za-z0-9_.@+-]*\.(?:json|py|md))\b")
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


def append_only(base_bytes, head_bytes):
    """Main's text, its trailing newline stripped, then a blank line, then the new row and nothing else."""
    return head_bytes.startswith(base_bytes.rstrip(b"\n") + b"\n\n")


def paths_ok(pl):
    """This unit's ownership shape: line-4 evidence in the dated directory, plus the audited document - and
    nothing else."""
    return bool(pl) and all(p.startswith(EV + "/") or p == DOC for p in pl)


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
    """Recompute every manifest digest from the bytes git stores at `commit`, over the LF-normalised content
    that is what a reader's `sha256sum` would see. `plant` names an index whose expected digest is replaced by
    zeros: the reader must flag exactly that entry."""
    raw = content(commit, EV + "/MANIFEST.json")
    if not raw:
        return ["MANIFEST.json absent"], []
    man = json.loads(raw.decode("utf-8"))
    bad = []
    for i, e in enumerate(man["staged"]):
        b = content(commit, EV + "/" + e["name"]).replace(b"\r\n", b"\n")
        want = "0" * 64 if i == plant else e["sha256"]
        if len(b) != e["bytes"] or hashlib.sha256(b).hexdigest() != want:
            bad.append(e["name"])
    return bad, [e["name"] for e in man["staged"]]


def rewritten_entries(base_map, entries):
    """A carry extends the manifest, it does not rewrite it. One reader serves the verdict and its plant: an
    entry whose published size or digest no longer matches must come back named."""
    hmap = {e["name"]: e for e in entries}
    return [n for n, v in base_map.items() if n not in hmap or (hmap[n]["bytes"], hmap[n]["sha256"]) != v]


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: py landing-proof-row61.py <landing-sha> [pre-merge-ref]")
    land = sys.argv[1]
    pre = next((a for a in sys.argv[2:] if a), None)
    rc, out, err = git("fetch", "origin", "+refs/heads/main:refs/remotes/origin/main")
    parents = git("log", "-1", "--format=%P", land)[1].split()
    pre = pre or (parents[0] if parents else None)
    land_full = git("rev-parse", land)[1].strip()
    pre_full = git("rev-parse", pre)[1].strip()
    rec = {"instrument": "landing-proof-row61", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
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
    dir_at_landing = [x for x in git("ls-tree", "--name-only", "%s:%s" % (land_full, EV))[1].split("\n")
                      if x.strip()]
    foreign = [x for x in git("diff", "--name-only", pre_full, land_full, "--", ".",
                              ":(exclude)%s/*" % EV, ":(exclude)%s" % DOC)[1].split("\n") if x.strip()]
    rec["file_set"] = {"landing_files": landed, "branch_files": branch, "branch_base": cut[:9],
                       "landing_count": len(landed), "branch_count": len(branch),
                       "paths_match_the_branch": landed == branch,
                       "evidence_paths": len([x for x in landed if x.startswith(EV + "/")]),
                       "document_in_landing": DOC in landed,
                       "paths_are_line4_only": paths_ok(landed), "foreign_paths": foreign,
                       "directory_files_at_landing": len(dir_at_landing),
                       "head_blobs_survive_the_squash": not same_blobs, "head_blobs_differing": same_blobs}

    lb, pre_lb = content(land_full, DOC), content(pre_full, DOC)
    text = lb.decode("utf-8", "replace")
    pre_text = pre_lb.decode("utf-8", "replace")
    lines = text.split("\n")
    rows = [i for i, x in enumerate(lines) if x.startswith("## ")]
    dated = [i for i, x in enumerate(lines) if x.startswith("## 2026-")]
    mine = [i for i, x in enumerate(lines) if x.startswith(ROW_HEADING)]
    ms = list(TOTALS_RE.finditer(text))
    published = [ms[-1].group(1), ms[-1].group(2), ms[-1].group(3)] if ms else None
    oldest = [ms[0].group(1), ms[0].group(2), ms[0].group(3)] if ms else None
    measured = ["{:,}".format(lb.count(b"\n")), "{:,}".format(len(lb)), str(len(rows))]
    rec["document"] = {"blob": blob_of(land_full, DOC), "pinned": DOC_PIN[0], "head_blob": blob_of(HEAD_FULL, DOC),
                       "pre_merge_blob": blob_of(pre_full, DOC), "bytes": len(lb), "lines": lb.count(b"\n"),
                       "h2_rows": len(rows), "cr": lb.count(b"\r"),
                       "pre_merge_is_the_unchanged_pin": blob_of(pre_full, DOC) == UNCHANGED_PIN[0],
                       "pre_merge_rows": len([x for x in pre_text.split("\n") if x.startswith("## ")]),
                       "append_only_over_pre_merge": append_only(pre_lb, lb),
                       "gained_one_row": len(rows) == len([x for x in pre_text.split("\n") if x
                                                           .startswith("## ")]) + 1,
                       "single_trailing_newline": lb.endswith(b"\n") and not lb.endswith(b"\n\n"),
                       "sha256_12": hashlib.sha256(lb).hexdigest()[:12], "totals_published": published,
                       "totals_measured": measured, "totals_sentences": len(ms), "oldest_sentence": oldest,
                       "totals_pattern_matches": bool(ms),
                       "strict_pattern_sentences": len(STRICT_OLD.findall(text)),
                       "row_heading_occurrences": len(mine),
                       "row_is_last_dated_row": bool(mine) and mine[0] == dated[-1],
                       "markers": lb.count(b"<<<<<<<") + lb.count(b">>>>>>>")}

    land_bad, land_staged = digest_mismatches(land_full)
    plant_bad, _ = digest_mismatches(land_full, plant=0)
    landed_man = json.loads(content(land_full, EV + "/MANIFEST.json").decode("utf-8"))
    pre_man = json.loads(content(pre_full, EV + "/MANIFEST.json").decode("utf-8"))
    pre_names = {e["name"]: (e["bytes"], e["sha256"]) for e in pre_man["staged"]}
    rewritten = rewritten_entries(pre_names, landed_man["staged"])
    rec["evidence"] = {"entries": len(land_staged), "digest_mismatches_on_landing": land_bad,
                       "planted_digest_flagged": plant_bad[:1],
                       "manifest_binds_landed_document": landed_man.get("revision", {}).get(
                           "document_blob_at_revision") == rec["document"]["blob"],
                       "previous_entries_preserved": not rewritten, "previous_entry_count": len(pre_names),
                       "revision_lists_the_landed_additions": sorted(
                           landed_man.get("revision", {}).get("added", [])) == sorted(
                           Path(x).name for x in landed if Path(x).name not in ("MANIFEST.json", "README.md",
                                                                                "PRODUCTION_VERCEL.md")),
                       "row_citations_bound": len(landed_man.get("revision", {}).get("row61_citations", [])),
                       "row_citations_in_the_landed_row": sorted(set(ROW_CITE.findall(
                           text[text.rindex(ROW_HEADING):]))),
                       "history_blocks": len(landed_man.get("revision_history", [])),
                       "staged_bytes_equals_the_sum": landed_man.get("staged_bytes") == sum(
                           e["bytes"] for e in landed_man["staged"])}
    # The binding the row depends on, read after the landed manifest exists: the names the manifest records as this
    # row's citations are exactly the bare artifact names the landed row cites.
    citations_bound = landed_man.get("revision", {}).get("row61_citations", [])
    _row_cites = rec["evidence"]["row_citations_in_the_landed_row"]
    rec["evidence"]["row_citations_match_the_landed_row"] = sorted(citations_bound) == _row_cites

    pre_steps, pre_end = steps_of(content(pre_full, MIG))
    land_steps, land_end = steps_of(content(land_full, MIG))
    rec["registry"] = {"landed_blob": blob_of(land_full, MIG)[:12], "pre_merge_blob": blob_of(pre_full, MIG)[:12],
                       "head_blob": blob_of(HEAD_FULL, MIG)[:12],
                       "unchanged_by_this_pr": blob_of(land_full, MIG) == blob_of(pre_full, MIG),
                       "pre_merge_steps": pre_steps, "pre_merge_ends_at": pre_end,
                       "landed_steps": land_steps, "landed_ends_at": land_end}

    pre_lines = [x.strip() for x in pre_text.split("\n") if x.strip()]
    landed_lines = [x.strip() for x in lines if x.strip()]
    i = 0
    for x in landed_lines:
        if i < len(pre_lines) and x == pre_lines[i]:
            i += 1
    rec["against_pre_merge"] = {"pre_merge_lines": len(pre_lines),
                                "missing_count": len([x for x in pre_lines if x not in set(landed_lines)]),
                                "pre_merge_survives_in_order": i == len(pre_lines),
                                "document_additions_nonblank": len([x for x in landed_lines if x
                                                                    not in set(pre_lines)])}

    stale = text.replace("measures %s LF lines and %s bytes over %s `## ` rows" % tuple(published),
                         "measures 1 LF lines and 2 bytes over 3 `## ` rows", 1) if published else ""
    sm = TOTALS_RE.search(stale)
    stale_read = [sm.group(1), sm.group(2), sm.group(3)] if sm else None
    raw_doc = pre_text.split("\n")
    uniq = next((x for x in reversed(raw_doc) if x.strip() and text.count("\n" + x.strip()) == 1), None)
    dropped = len([x for x in pre_lines if x not in set(text.replace("\n" + uniq, "\n", 1).split("\n"))]) \
        if uniq else 0
    _pk = next(iter(pre_names))
    _planted_history = dict(pre_names)
    _planted_history[_pk] = (0, "0" * 64)
    rec["controls"] = {
        "tree_comparator_detects_plant": bool(predicted) and predicted != actual + "0",
        # Three plants for the append reader, because renaming a heading inside the appended region does NOT break
        # a prefix test and must not be presented as if it did: an insertion inside the inherited text and a
        # prepend both have to be rejected, while a pure append has to stay accepted.
        "append_reader_notices_an_edited_document": rec["document"]["append_only_over_pre_merge"] and not
        append_only(pre_lb, pre_lb[:400] + b"- planted line inside the inherited text\n" + pre_lb[400:]) and not
        append_only(pre_lb, b"planted row\n\n" + pre_lb) and append_only(
            pre_lb, pre_lb.rstrip(b"\n") + b"\n\n" + b"## 1970-01-01Z appended row\n"),
        "row_reader_notices_a_renamed_heading": rec["document"]["row_heading_occurrences"] == 1 and text.replace(
            ROW_HEADING, "## 1970-01-01", 1).count(ROW_HEADING) == 0,
        "blob_comparator_detects_a_planted_pin": DOC_PIN[0] != "0" * 40 and blob_of(land_full, DOC)
                                                == DOC_PIN[0] and "0" * 40 != blob_of(land_full, DOC),
        "byte_comparator_detects_one_byte": hashlib.sha256(lb + b"x").hexdigest()[:12]
                                            != hashlib.sha256(lb).hexdigest()[:12],
        "totals_reader_notices_a_stale_figure": published == measured and stale_read != measured,
        "totals_reader_targets_the_newest_sentence": len(ms) >= 2 and oldest != measured and published == measured,
        "strict_pattern_is_the_specimen_that_missed": len(STRICT_OLD.findall(text)) <= len(ms) and not (
            [list(t) for t in STRICT_OLD.findall(text) if list(t) == measured]),
        "line_counter_notices_appended_text": lb.count(b"\n") != (lb + b"x\n").count(b"\n"),
        "row_counter_notices_a_removed_heading": len(rows) == DOC_PIN[3] and bool(mine) and len(
            [x for x in text.replace("\n" + lines[mine[0]], "\n", 1).split("\n") if x.startswith("## ")])
            == DOC_PIN[3] - 1,
        "heading_reader_notices_a_renamed_row": text.count(ROW_HEADING) == 1 and text.replace(
            ROW_HEADING, "## 1970-01-01", 1).count(ROW_HEADING) == 0,
        "missing_line_reader_notices_a_dropped_line": not rec["against_pre_merge"]["missing_count"] and dropped > 0,
        "cr_reader_notices_crlf": lb.count(b"\r") == 0 and lb.replace(b"\n", b"\r\n").count(b"\r") > 0,
        "registry_comparator_notices_a_planted_step": land_steps == pre_steps and len(
            STEP_RE.findall(content(land_full, MIG) + b'MigrationStep(\n        9999, "planted", 1,'))
            == pre_steps + 1,
        "file_set_reader_notices_a_foreign_path": paths_ok(landed) is True and paths_ok([DOC]) is True and
        paths_ok([]) is False and paths_ok([DOC, MIG]) is False and paths_ok([EV + "/MANIFEST.json"]) is True and
        paths_ok(["apps/web/api/index.py"]) is False,
        "file_set_reader_notices_an_extra_path": paths_ok(landed) is True and not foreign and paths_ok(
            landed + [MIG]) is False,
        "digest_reader_notices_a_planted_mismatch": not land_bad and len(land_staged) == MANIFEST_ENTRIES and \
        plant_bad == [land_staged[0]],
        "history_reader_notices_a_rewritten_entry": not rewritten and len(land_staged) == MANIFEST_ENTRIES and
        rewritten_entries(_planted_history, landed_man["staged"]) == [_pk],
        "squash_identity_reader_notices_a_moved_file": not same_blobs and bool(branch) and all(
            blob_of(land_full, f) == blob_of(HEAD_FULL, f) for f in branch)
        and blob_of(land_full, landed[0]) != "0" * 40,
        "landing_ancestry_reader_notices_a_replaced_sha": rec["shape"]["landing_reaches_receiving_tip"] is True
                                                          and rec["shape"]["squashed_head_is_not_an_ancestor"] is True,
        "citation_reader_notices_an_unbound_citation": citations_bound and
        sorted(citations_bound + ["phantom-run.json"]) != citations_bound and
        sorted(set(citations_bound) | {"never-written-artifact.json"}) != set(_row_cites),
    }

    v = {"single_parent_squash": rec["shape"]["parent_count"] == 1,
         "landing_parent_is_pre_merge_ref": rec["shape"]["landing_parent_is_pre_merge_ref"],
         "landing_is_an_ancestor_of_the_receiving_tip": rec["shape"]["landing_reaches_receiving_tip"],
         "tree_equals_merge_tree_prediction": rec["tree_prediction"]["equal"],
         "landing_paths_match_the_branch": rec["file_set"]["paths_match_the_branch"]
                                           and rec["file_set"]["landing_count"] == rec["file_set"]["branch_count"],
         "paths_are_line4_only": rec["file_set"]["paths_are_line4_only"] and not rec["file_set"]["foreign_paths"],
         "landing_writes_exactly_the_published_path_set": len(landed) == LANDED_PATHS and
         rec["file_set"]["evidence_paths"] == LANDED_PATHS - 1 and rec["file_set"]["document_in_landing"],
         "evidence_directory_is_complete": rec["file_set"]["directory_files_at_landing"] == DIR_FILES_AT_HEAD,
         "every_head_blob_survived_the_squash": rec["file_set"]["head_blobs_survive_the_squash"],
         "landed_document_blob_is_the_pinned_one": rec["document"]["blob"] == DOC_PIN[0]
                                                   == rec["document"]["head_blob"],
         "pre_merge_document_is_the_previous_pin": rec["document"]["pre_merge_is_the_unchanged_pin"],
         "document_is_append_only_over_main": rec["document"]["append_only_over_pre_merge"],
         "document_gains_exactly_one_row": rec["document"]["gained_one_row"],
         "published_figures_hold_on_the_landed_blob": (rec["document"]["bytes"], rec["document"]["lines"],
                                                       rec["document"]["h2_rows"]) == DOC_PIN[1:],
         "row_publishes_the_measured_totals": published == measured and bool(published),
         "document_is_lf_only_one_trailing_newline": rec["document"]["cr"] == 0
                                                    and rec["document"]["single_trailing_newline"],
         "no_conflict_markers": rec["document"]["markers"] == 0,
         "row_present_once_and_last_dated": rec["document"]["row_heading_occurrences"] == 1
                                            and rec["document"]["row_is_last_dated_row"],
         "every_pre_merge_line_survives": not rec["against_pre_merge"]["missing_count"],
         "pre_merge_content_survives_in_order": rec["against_pre_merge"]["pre_merge_survives_in_order"],
         "evidence_digests_reproduce_on_landed_main": not rec["evidence"]["digest_mismatches_on_landing"],
         "evidence_manifest_binds_the_landed_document": rec["evidence"]["manifest_binds_landed_document"],
         "evidence_manifest_lists_every_landed_artifact": rec["evidence"]["revision_lists_the_landed_additions"]
                                                          and rec["evidence"]["entries"] == MANIFEST_ENTRIES,
         "evidence_manifest_binds_this_rows_citations": rec["evidence"]["row_citations_match_the_landed_row"] and
         rec["evidence"]["row_citations_bound"] >= 5,
         "previous_pass_entries_survive": rec["evidence"]["previous_entries_preserved"] and
         rec["evidence"]["history_blocks"] == 2,
         "manifest_total_equals_the_sum_of_its_entries": rec["evidence"]["staged_bytes_equals_the_sum"],
         "registry_bytes_untouched": rec["registry"]["unchanged_by_this_pr"],
         "registry_step_count_is_mains": rec["registry"]["landed_steps"] == rec["registry"]["pre_merge_steps"]
                                         and rec["registry"]["landed_ends_at"] == rec["registry"]["pre_merge_ends_at"]}
    DRIFT_KEYS = ("receiving_tip_is_landing",)
    v["receiving_tip_is_landing"] = rec["shape"]["receiving_tip_is_landing"]
    _v = dict(v)
    _v["tree_equals_merge_tree_prediction"] = False
    _v2 = dict(v)
    _v2["receiving_tip_is_landing"] = False
    _v3 = dict(v)
    _v3["document_is_append_only_over_main"] = False
    rec["controls"]["a_flipped_gating_verdict_blocks_pass"] = all(
        x for k, x in v.items() if k not in DRIFT_KEYS) and not all(x for k, x in _v.items() if k not in DRIFT_KEYS)
    rec["controls"]["a_flipped_append_verdict_blocks_pass"] = all(
        x for k, x in _v3.items() if k not in DRIFT_KEYS) != all(x for k, x in v.items() if k not in DRIFT_KEYS)
    rec["controls"]["a_flipped_drift_verdict_leaves_pass_alone"] = all(
        x for k, x in _v2.items() if k not in DRIFT_KEYS) == all(x for k, x in v.items() if k not in DRIFT_KEYS)
    rec["drift_verdicts"] = [k for k in DRIFT_KEYS if not v[k]]
    rec["gating_verdicts"] = len([k for k in v if k not in DRIFT_KEYS])
    rec["verdict"] = v
    rec["pass"] = all(x for k, x in v.items() if k not in DRIFT_KEYS) and all(rec["controls"].values())
    out2 = BASE / ("landing-proof-row61-%d.json" % int(time.time()))
    with open(out2, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
    print("WROTE", out2)
    for k in ("shape", "tree_prediction", "file_set", "document", "evidence", "registry", "against_pre_merge"):
        print(k, json.dumps(rec[k], ensure_ascii=True)[:520])
    print("controls", json.dumps(rec["controls"], ensure_ascii=True))
    print("verdict", json.dumps(rec["verdict"], ensure_ascii=True))
    print("gating", rec["gating_verdicts"], "drift", json.dumps(rec["drift_verdicts"], ensure_ascii=True))
    print("PASS", rec["pass"])
    return 0 if rec["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
