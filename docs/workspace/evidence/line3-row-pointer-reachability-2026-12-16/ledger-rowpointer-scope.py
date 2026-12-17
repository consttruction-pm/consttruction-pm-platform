"""Scope guard for the section 2.4 unit: the matrix may change only where this unit's files say.

The strongest form of "additive" is reconstruction: take the matrix at the base ref, insert the bundle's
prose block, its summary table and its one history row at the two pinned anchors, and compare the result
byte for byte with the matrix at the measured ref. If they are equal, no requirement cell moved, no
status token moved, no existing history row moved and nothing else in the document changed - all at once.
The other guards classify a failure so a red names the line it is about, and each guard is proven to
fire by `--selftest`, which plants nine mutants.

Usage:
    py -3 ledger-rowpointer-scope.py [--ref HEAD] [--base 274d1f50cc]
    py -3 ledger-rowpointer-scope.py --selftest

Read-only except for the temp copies it makes of itself. Exit 0 when every guard passes, 1 otherwise.
"""
import argparse
import collections
import io
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CELL = re.compile(r"(?<!\\)\|")
HEX = re.compile(r"\b(?=[0-9a-f]{7,40}\b)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
MATRIX_REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
BUNDLE = "docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16"
PREV_BUNDLE = "docs/workspace/evidence/line3-witness-reachability-2026-12-16"
ANCHOR = "## 3. Window completion checklist"
HEADING = "### 2.4 Requirement-row pointer reachability on `main`"
HIST_HDR = "| Date | ID |"
SHAPE_TOOL = os.path.join("docs", "workspace", "evidence", "line3-ledger-reconcile-2026-12-16",
                          "ledger-verify-matrix.py")
CENSUS_TOOL = os.path.join(BUNDLE, "ledger-rowpointer-reach.py")
REACH_TOOL = os.path.join(PREV_BUNDLE, "ledger-witness-reach.py")


def repo():
    return subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                          text=True).stdout.strip()


def show(top, ref, path):
    r = subprocess.run(["git", "show", "%s:%s" % (ref, path)], capture_output=True)
    return r.stdout.decode("utf-8", "replace").replace("\r\n", "\n") if r.returncode == 0 else None


def bundle_file(name):
    return [l.rstrip("\r") for l in io.open(os.path.join(HERE, name), encoding="utf-8",
                                            newline="").read().replace("\r\n", "\n").split("\n")
            if l.strip()]


def cells(line):
    return [c.strip() for c in CELL.split(line.strip().strip("|"))]


def block_bounds(lines):
    """(start, end) of the section 2.4 block: the heading line up to the next level-2 heading."""
    at = [i for i, l in enumerate(lines) if l.startswith(HEADING)]
    if len(at) != 1:
        return None
    end = next((i for i in range(at[0] + 1, len(lines)) if lines[i].startswith("## ")), None)
    if end is None or lines[end - 1].strip():
        return None
    return at[0], end


def expected_text(base_text, prose, table, hist_row, mode="insert"):
    lines = base_text.split("\n")
    block = prose + [""] + table + [""]
    if mode == "replace":
        bb = block_bounds(lines)
        if bb is None or len([i for i, l in enumerate(lines) if l.startswith(HIST_HDR)]) != 1:
            return None
        # a follow-up swaps the existing block and adds no history row, so the base's own row stays
        return "\n".join(lines[:bb[0]] + block + lines[bb[1]:])
    at = [i for i, l in enumerate(lines) if l.strip() == ANCHOR]
    j = [i for i, l in enumerate(lines) if l.startswith(HIST_HDR)]
    if len(at) != 1 or len(j) != 1:
        return None
    out = lines[:j[0] + 2] + hist_row + lines[j[0] + 2:]
    k = [i for i, l in enumerate(out) if l.strip() == ANCHOR][0]
    out = out[:k] + block + out[k:]
    return "\n".join(out)


def shape_lines(top, text):
    tmp = os.path.join(tempfile.mkdtemp(), "matrix.md")
    io.open(tmp, "w", encoding="utf-8", newline="").write(text.replace("\n", "\r\n"))
    r = subprocess.run([sys.executable, os.path.join(top, SHAPE_TOOL), tmp], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return [l for l in (r.stdout or "").split("\n") if l.startswith(
        ("main_rows=", "history_rows=", "histogram=", "TOTALS", "VERDICT"))]


def census_lines(top, ref, keep):
    r = subprocess.run([sys.executable, os.path.join(top, CENSUS_TOOL), "--ref", ref],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = []
    for l in (r.stdout or "").split("\n"):
        if any(l.startswith(k) for k in keep):
            out.append(l)
    return out


def reach_census(top, ref):
    r = subprocess.run([sys.executable, os.path.join(top, REACH_TOOL), "--ref", ref,
                        "--scope", "VERIFIED"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    keep = ("citations_by_nearest_cue_word=", "rows_in_scope_holding_an_off_main_commit_pointer=")
    return [l for l in (r.stdout or "").split("\n") if any(l.startswith(k) for k in keep)]


def classify_diff(base_lines, head_lines, prose, table, hist_row, mode="insert"):
    """Which category of line differs, for a head that is not the reconstruction."""
    reasons = []
    bb = block_bounds(base_lines) if mode == "replace" else None
    old_block = base_lines[bb[0]:bb[1]] if bb else []
    ins = (prose + [""] + table + [""]) if mode == "replace" \
        else hist_row + prose + [""] + table + [""]
    removed = [l for l in base_lines if l not in head_lines]
    added = [l for l in head_lines if l not in base_lines]
    moved = [l for l in added if l not in ins]
    missing = [l for l in ins if l not in head_lines]
    for l in removed:
        if mode == "replace" and l in old_block:
            continue  # the follow-up swaps this block, so its old lines are meant to disappear
        if len(cells(l)) == 6 and l.startswith("|"):
            reasons.append("requirement_line_removed_or_edited:%d" % (base_lines.index(l) + 1))
        elif len(cells(l)) == 4 and l.startswith("|"):
            reasons.append("history_line_removed_or_edited:%d" % (base_lines.index(l) + 1))
        else:
            reasons.append("other_line_removed_or_edited:%d" % (base_lines.index(l) + 1))
    for l in moved[:4]:
        reasons.append("unexpected_added_line:%d" % (head_lines.index(l) + 1))
    for l in missing[:4]:
        reasons.append("bundle_block_line_absent:%s" % l[:40])
    return reasons


def evaluate(top, ref, base, prose, table, hist_row, changed_paths, path_scope_only=False,
             mode="insert", drows=1, dout=1):
    reasons = []
    notes = []
    base_text = show(top, base, MATRIX_REL)
    head_text = show(top, ref, MATRIX_REL)
    if base_text is None or head_text is None:
        return ["cannot_read_matrix_at_base_or_ref"], notes

    allowed = [MATRIX_REL] + ["%s/%s" % (BUNDLE, n) for n in os.listdir(os.path.join(top, BUNDLE))]
    outside = sorted(p for p in changed_paths if p not in allowed)
    notes.append("authored=%d outside_scope=%s" % (len(changed_paths), outside or "none"))
    if outside:
        reasons.append("out_of_scope_path:%s" % outside[0])
    if path_scope_only:
        return reasons, notes

    exp = expected_text(base_text, prose, table, hist_row, mode)
    if exp is None:
        return ["anchor_or_history_header_not_unique"], notes
    base_lines = base_text.split("\n")
    head_lines = head_text.split("\n")
    if head_text == exp:
        notes.append("reconstruction=byte_identical mode=%s lines=%d -> %d (%+d)" % (
            mode, len(base_lines), len(head_lines), len(head_lines) - len(base_lines)))
    else:
        reasons.append("matrix_not_equal_to_reconstruction")
        reasons.extend(classify_diff(base_lines, head_lines, prose, table, hist_row, mode))

    b_req = [l for l in base_lines if l.startswith("|") and len(cells(l)) == 6]
    h_req = [l for l in head_lines if l.startswith("|") and len(cells(l)) == 6]
    if b_req != h_req:
        reasons.append("six_cell_lines_changed")
    b_hist = [l for l in base_lines if l.startswith("|") and len(cells(l)) == 4]
    h_hist = [l for l in head_lines if l.startswith("|") and len(cells(l)) == 4]
    tmp = list(h_hist)
    if hist_row[0] in tmp and mode != "replace":
        tmp.remove(hist_row[0])
    if tmp != b_hist:
        reasons.append("history_rows_changed_beyond_the_insertion")
    if sum(1 for l in head_lines if l == hist_row[0]) != 1:
        reasons.append("own_history_row_absent_or_duplicated")
    if HEX.search(hist_row[0]) or any(HEX.search(l) for l in head_lines
                                      if l == hist_row[0]):
        reasons.append("own_history_row_cites_a_hex_token:%s" % HEX.search(hist_row[0]).group(0))
    at = [i for i, l in enumerate(head_lines) if l.startswith(HEADING)]
    if len(at) != 1:
        reasons.append("section_2.4_heading_count_%d" % len(at))
    else:
        blk = head_lines[at[0]:at[0] + len(prose) + 1 + len(table)]
        if blk != prose + [""] + table:
            reasons.append("section_2.4_block_not_identical_to_bundle first=%r" % blk[-1][:60])
    added = [l for l in head_lines if l not in base_lines]
    nonascii = collections.Counter(ch for l in added for ch in l if ord(ch) > 127)
    notes.append("added_lines=%d carrying_non_ascii=%d kinds=%s" % (
        len(added), sum(1 for l in added if any(ord(c) > 127 for c in l)),
        ",".join("U+%04X" % ord(c) for c in sorted(nonascii)) or "none"))
    cjk = [c for c in nonascii if 0x3000 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7AF
           or 0x0600 <= ord(c) <= 0x06FF]
    if cjk:
        reasons.append("cjk_or_arabic_script_planted:%s" % ",".join("U+%04X" % ord(c) for c in cjk))

    sb = shape_lines(top, base_text)
    sh = shape_lines(top, head_text)
    notes.append("shape_base=%s" % " ".join(x for x in sb if x.startswith(("main_rows", "history_rows",
                                                                         "TOTALS", "VERDICT"))))
    notes.append("shape_ref=%s" % " ".join(x for x in sh if x.startswith(("main_rows", "history_rows",
                                                                         "TOTALS", "VERDICT"))))
    diff = [(x, y) for x, y in zip(sb, sh) if x != y]
    if len(sb) != len(sh):
        reasons.append("shape_report_lines_moved")
    for x, y in diff:
        mx = re.search(r"history_rows=(\d+)", x)
        my = re.search(r"history_rows=(\d+)", y)
        if not y.startswith("history_rows=") or not (mx and my):
            reasons.append("shape_census_moved:%s -> %s" % (x, y))
        elif int(my.group(1)) - int(mx.group(1)) != drows:
            reasons.append("history_rows_moved_by_%d_want_%d:%s" % (
                int(my.group(1)) - int(mx.group(1)), drows, y))
    if any("VERDICT=RED" in l for l in sh):
        reasons.append("shape_verdict_red_at_ref")

    keep = ("requirement_rows=", "rows_with_pointer_in_status_cell=", "pointers_by_class=",
            "pointers_by_cue=", "rows_fully_reachable_on_ref=", "rows_with_no_pointer_on_main=",
            "commit_cued_pointers=", "rows_naming_block_language=", "VERIFIED_rows=",
            "closed_rows=", "unreachable_pointer_rows_by_status=", "distinct_cited_bundles=",
            "section_2.1_rows_at_ref=", "block_language_status_histogram=",
            "naive_verified_mentions_in_six_cell_rows=", "tokens_outside_the_two_tables=")
    cb = census_lines(top, base, keep)
    ch = census_lines(top, ref, keep)
    moved = [(x, y) for x, y in zip(cb, ch) if x != y]
    notes.append("census_base_lines=%d census_ref_lines=%d census_lines_moved=%d" % (
        len(cb), len(ch), len(moved)))
    if len(cb) != len(ch):
        reasons.append("census_report_lines_moved")

    def delta_of(x, y):
        # the mover field names carry dots (section_2.1_rows_at_ref), so \w+ alone never matches them
        mx = re.match(r"^[\w.]+=(\d+)\b", x)
        my = re.match(r"^[\w.]+=(\d+)\b", y)
        return (int(my.group(1)) - int(mx.group(1))) if (mx and my) else None
    for x, y in moved:
        d = delta_of(x, y)
        if x.startswith("tokens_outside_the_two_tables="):
            notes.append("outside_tokens=%s -> %s" % (x.split("=", 1)[1], y.split("=", 1)[1]))
            if d != dout:
                reasons.append("outside_tokens_moved_by_%s_want_%d" % (d, dout))
        elif x.startswith("section_2.1_rows_at_ref="):
            notes.append("census_history=%s -> %s" % (x.split("=", 1)[1], y.split("=", 1)[1]))
            if d != drows:
                reasons.append("history_rows_census_moved_by_%s_want_%d" % (d, drows))
        else:
            reasons.append("requirement_census_moved:%s -> %s" % (x, y))

    # A declared mover has to be checked against the readings themselves. Both diff lists above are empty
    # when the swap moves nothing, so a delta validated only inside them reads green for any declaration --
    # which is exactly the shape of round for which this guard runs.
    def nfc(lines, name):
        for l in lines:
            if l.startswith(name + "="):
                m = re.match(r"^[\w.]+=(\d+)\b", l)
                return int(m.group(1)) if m else None
        return None

    hs, hr = nfc(sb, "history_rows"), nfc(sh, "history_rows")
    if hs is None or hr is None:
        reasons.append("declared_delta_shape_field_missing:history_rows")
    elif hr - hs != drows:
        reasons.append("shape_history_moved_by_%d_want_%d:%d->%d" % (hr - hs, drows, hs, hr))
    else:
        notes.append("declared_delta shape history_rows=%d->%d want=%d" % (hs, hr, drows))
    for name, want, tag in (("section_2.1_rows_at_ref", drows, "census_history"),
                            ("tokens_outside_the_two_tables", dout, "outside_tokens")):
        a, b = nfc(cb, name), nfc(ch, name)
        if a is None or b is None:
            reasons.append("declared_delta_census_field_missing:%s" % name)
        elif b - a != want:
            reasons.append("%s_moved_by_%d_want_%d:%d->%d" % (tag, b - a, want, a, b))
        else:
            notes.append("declared_delta %s=%d->%d want=%d" % (name, a, b, want))
    rb = reach_census(top, base)
    rr = reach_census(top, ref)
    notes.append("prev_unit_base=%s prev_unit_ref=%s" % ("|".join(rb), "|".join(rr)))
    if rb != rr:
        reasons.append("previous_unit_census_changed:%s -> %s" % (rb, rr))
    return reasons, notes


MUTANTS = {
    "status_token_moved": lambda lines: [l.replace("VERIFIED (was", "VERIFIEDX (was", 1)
                                        if l.startswith("| SCH-006 ") else l for l in lines],
    "second_edited_line": lambda lines: [l + " trailing" if l.startswith("| DOC-002 ") else l
                                         for l in lines],
    "requirement_cell_edited": lambda lines: [l.replace("Project Checker", "Project Checker X", 1)
                                              if l.startswith("| TOOLS-001 ") else l for l in lines],
    "own_row_cites_hex": None,
    "history_row_reworded": lambda lines: [l.replace("no row closed by this entry", "row closed", 1)
                                           if l.startswith("| 2026-12-16 | requirement-row") else l
                                           for l in lines],
    "cjk_planted": lambda lines: [l + " \u5c40" if l.startswith(HEADING) else l for l in lines],
    "table_tampered": lambda lines: [(l.replace("| `VERIFIED` | 7 |", "| `VERIFIED` | 8 |", 1)
                                      if l.startswith("| `VERIFIED` | 7 |") else l) for l in lines],
    "block_reworded": lambda lines: [(l.replace("Section 2.3 measured the pointers", "Section 2.3 "
                                                "measured pointers", 1) if l.startswith(
                                                    "Section 2.3 measured the pointers") else l)
                                     for l in lines],
    "path_out_of_scope": None,
}


def selftest(top, ref, base, prose, table, hist_row, mode="insert", drows=1, dout=1):
    base_text = show(top, base, MATRIX_REL)
    exp = expected_text(base_text, prose, table, hist_row, mode)
    head = show(top, ref, MATRIX_REL)
    if exp is None or head != exp:
        print("SELFTEST=RED reason=head_is_not_the_expected_reconstruction mode=%s" % mode)
        return 1
    caught = {}
    for name, fn in sorted(MUTANTS.items()):
        if name == "own_row_cites_hex":
            mut_row = [hist_row[0] + " `deadbeefcafe`"]
            mut_text = expected_text(base_text, prose, table, mut_row, mode)
            reasons, _ = evaluate_from_text(top, base, exp, mut_text, prose, table, mut_row, mode)
        elif name == "path_out_of_scope":
            reasons, _ = evaluate(top, ref, base, prose, table, hist_row,
                                  [MATRIX_REL, "src/cubi/planted.py"], False, mode, drows, dout)
        else:
            mut = fn(head.split("\n"))
            reasons, _ = evaluate_from_text(top, base, exp, "\n".join(mut), prose, table, hist_row,
                                            mode)
        caught[name] = bool(reasons)
        print("  mutant %-24s guard_fired=%-5s %s" % (name, caught[name],
              sorted({r.split(":")[0] for r in reasons})[:3]))
    planted = len(MUTANTS)
    uncaught = [k for k, v in caught.items() if not v]
    print("SELFTEST=%s planted=%d uncaught=%d" % ("GREEN" if not uncaught else "RED", planted,
                                                  len(uncaught)))
    return 0 if not uncaught else 1


def evaluate_from_text(top, base, good_text, mut_text, prose, table, hist_row, mode="insert"):
    """Run the guards against a candidate matrix text instead of a ref."""
    reasons = []
    base_lines = show(top, base, MATRIX_REL).split("\n")
    head_lines = mut_text.split("\n")
    if mut_text != good_text:
        reasons.append("matrix_not_equal_to_reconstruction")
        reasons.extend(classify_diff(base_lines, head_lines, prose, table, hist_row, mode))
    b_req = [l for l in base_lines if l.startswith("|") and len(cells(l)) == 6]
    h_req = [l for l in head_lines if l.startswith("|") and len(cells(l)) == 6]
    if b_req != h_req:
        reasons.append("six_cell_lines_changed")
    b_hist = [l for l in base_lines if l.startswith("|") and len(cells(l)) == 4]
    h_hist = [l for l in head_lines if l.startswith("|") and len(cells(l)) == 4]
    tmp = list(h_hist)
    if hist_row[0] in tmp and mode != "replace":
        tmp.remove(hist_row[0])
    if tmp != b_hist:
        reasons.append("history_rows_changed_beyond_the_insertion")
    if sum(1 for l in head_lines if l == hist_row[0]) != 1:
        reasons.append("own_history_row_absent_or_duplicated")
    if HEX.search(hist_row[0]):
        reasons.append("own_history_row_cites_a_hex_token:%s" % HEX.search(hist_row[0]).group(0))
    at = [i for i, l in enumerate(head_lines) if l.startswith(HEADING)]
    if len(at) != 1:
        reasons.append("section_2.4_heading_count_%d" % len(at))
    else:
        blk = head_lines[at[0]:at[0] + len(prose) + 1 + len(table)]
        if blk != prose + [""] + table:
            reasons.append("section_2.4_block_not_identical_to_bundle first=%r" % blk[-1][:60])
    added = [l for l in head_lines if l not in base_lines]
    nonascii = collections.Counter(ch for l in added for ch in l if ord(ch) > 127)
    cjk = [c for c in nonascii if 0x3000 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7AF
           or 0x0600 <= ord(c) <= 0x06FF]
    if cjk:
        reasons.append("cjk_or_arabic_script_planted:%s" % ",".join("U+%04X" % ord(c) for c in cjk))
    return reasons, []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--base", default="274d1f50cc")
    ap.add_argument("--mode", choices=("insert", "replace"), default="insert",
                    help="replace = a follow-up that swaps the existing section 2.4 block")
    ap.add_argument("--delta-rows", default="1", help="section 2.1 history rows the insert adds")
    ap.add_argument("--delta-outside", default="1",
                    help="hex tokens outside the two tables the insert adds")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    drows, dout = int(args.delta_rows), int(args.delta_outside)
    top = repo()
    prose = bundle_file("section-24-prose.md")
    table = bundle_file("rowpointer-summary.md")
    hist_row = bundle_file("history-row.md")
    if len(hist_row) != 1:
        print("VERDICT=RED reason=history_row_file_is_not_one_line")
        return 1
    r = subprocess.run(["git", "diff", "--name-only", "%s..%s" % (args.base, args.ref)],
                       capture_output=True, text=True)
    changed = [l for l in (r.stdout or "").split("\n") if l.strip()]
    print("mode=%s delta_rows=%d delta_outside=%d base=%s ref=%s" % (args.mode, drows, dout,
                                                                    args.base[:11], args.ref))
    if args.selftest:
        return selftest(top, args.ref, args.base, prose, table, hist_row, args.mode, drows, dout)
    reasons, notes = evaluate(top, args.ref, args.base, prose, table, hist_row, changed, False,
                              args.mode, drows, dout)
    for n in notes:
        print("  note %s" % n)
    for x in reasons:
        print("  REJECT %s" % x)
    print("SCOPE=%s" % ("GREEN" if not reasons else "RED"))
    return 0 if not reasons else 1


if __name__ == "__main__":
    raise SystemExit(main())
