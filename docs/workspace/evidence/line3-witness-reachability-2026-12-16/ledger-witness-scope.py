"""Scope and additivity control for the witness-pointer reachability unit.

Answers one question: did this unit touch anything it was not entitled to touch?

Against a base ref (the merge-base with origin/main) and a head ref it checks that

  paths     every changed path is the acceptance matrix or this evidence bundle;
  additive  the matrix gained lines and lost exactly one - SCH-006's 2026-12-14 pointer line, whose
            replacement must reduce to the original byte for byte once the documented clause is
            removed, and which must name both the pull request and the landed squash commit;
  status    no requirement-table status token moved, appeared or disappeared, and every section 2.1
            row other than the repair and this unit's own new row keeps its ID and "New status"
            cell, in order, with the new row provably a single positional insertion;
  census    the unit's own section 2.1 row cites no hex-shaped token and declares "no status
            change", so the unit cannot inflate the reachability numbers it reports;
  block     the prose and table inside section 2.3 are byte-identical to the bundle's source files;
  glyphs    no CJK, Arabic-Indic digit, U+06C0 or Arabic-presentation codepoint was introduced.

`--selftest` plants one mutant per guard, requires each to go red, then requires the clean tree to
be green again. Exit 0 = SCOPE=GREEN, 1 = SCOPE=RED or a control that failed to catch its mutant.

Usage:
    py -3 ledger-witness-scope.py                       # HEAD against merge-base with origin/main
    py -3 ledger-witness-scope.py --base <ref> --head <ref>
    py -3 ledger-witness-scope.py --selftest
"""
import argparse
import collections
import difflib
import importlib.util
import io
import os
import re
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "splicer", os.path.join(HERE, "ledger-witness-splice.py"))
splicer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(splicer)  # module body is import-safe; main() is __main__-guarded

MATRIX_REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
BUNDLE_REL = "docs/workspace/evidence/line3-witness-reachability-2026-12-16/"
HEX = re.compile(r"\b(?=[0-9a-f]{7,40}\b)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
BAD_RANGES = (("CJK", 0x3000, 0x9FFF), ("ArabicIndicDigit", 0x0660, 0x0669),
              ("PersicYehGoal", 0x06C0, 0x06C0), ("ArabicPresentation", 0xFB50, 0xFDFF))
SEPARATOR = set("- :|")


def root():
    return subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                          text=True).stdout.strip()


def git(root_dir, *a):
    r = subprocess.run(["git"] + list(a), cwd=root_dir, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or ""), (r.stderr or "")


def lines_of(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def cells(line):
    return [c.strip() for c in splicer.CELL.split(line.strip().strip("|"))]


def is_separator(c):
    return bool(c) and set("".join(c)) <= SEPARATOR


def req_rows(lines):
    return [l for l in lines if l.startswith("|") and len(cells(l)) == 6 and not is_separator(cells(l))]


def req_statuses(lines):
    out = []
    for l in req_rows(lines):
        c = cells(l)
        out.append((c[0], c[5].split()[0].strip("`(").upper() if c[5].split() else ""))
    return out


def hist_lines(lines):
    return [l for l in lines if l.startswith("|") and len(cells(l)) == 4 and not is_separator(cells(l))]


def hist_pairs(lines):
    return [(cells(l)[1], cells(l)[2]) for l in hist_lines(lines)]


def non_ascii(text):
    return sorted({hex(ord(ch)) for ch in text if ord(ch) > 127})


def bad_glyphs(text):
    return sorted({(name, hex(ord(ch))) for name, lo, hi in BAD_RANGES for ch in text
                   if lo <= ord(ch) <= hi})


def check(base_text, head_text, changed_paths, bundle_dir):
    reasons, notes = [], []
    for p in changed_paths:
        if not (p == MATRIX_REL or p.startswith(BUNDLE_REL)):
            reasons.append("out_of_scope_path:%s" % p)

    b, h = lines_of(base_text), lines_of(head_text)
    ops = [o for o in difflib.SequenceMatcher(None, b, h, autojunk=False).get_opcodes()
           if o[0] != "equal"]
    deleted = sum(o[2] - o[1] for o in ops)
    inserted = sum(o[4] - o[3] for o in ops)
    notes.append("matrix_lines=%d -> %d (+%d/-%d)" % (len(b), len(h), inserted, deleted))
    if deleted != 1:
        reasons.append("deleted_lines=%d_expected_1" % deleted)
    repl = [o for o in ops if o[0] == "replace"]
    if len(repl) != 1 or repl[0][2] - repl[0][1] != 1 or repl[0][4] - repl[0][3] != 1:
        reasons.append("replace_ops=%d_expected_one_1_for_1" % len(repl))

    if repl and len(repl) == 1:
        old, new = b[repl[0][1]], h[repl[0][3]]
        if "SCH-006" not in old:
            reasons.append("repair_line_is_not_sch006")
        if "2026-12-14" not in old:
            reasons.append("repair_line_is_not_the_2026-12-14_row")
        if old.replace(splicer.REPAIR_OLD, splicer.REPAIR_NEW) != new:
            reasons.append("repair_line_differs_beyond_the_documented_clause")
        if new.count("PR #2412") < 1 or new.count("14f229382766") < 1:
            reasons.append("repair_line_missing_pr_or_squash_pointer")
        m = HEX.search(old)
        if not m:
            reasons.append("repair_line_carries_no_original_sha")
        else:
            notes.append("repair_line_verified original_sha=%s added_chars=%d" %
                         (m.group(0), len(new) - len(old)))

    rb, rh = req_statuses(b), req_statuses(h)
    if rb != rh:
        moved = sum(1 for x, y in zip(rb, rh) if x != y)
        reasons.append("requirement_status_column_moved pairs=%d len_delta=%d" %
                       (moved, len(rh) - len(rb)))
    else:
        notes.append("requirement_status_column_unchanged rows=%d verified=%d" %
                     (len(rh), sum(1 for _, t in rh if t == "VERIFIED")))

    hb, hh = hist_pairs(b), hist_pairs(h)
    if len(hh) != len(hb) + 1:
        reasons.append("history_row_count=%d_expected_base_plus_1(%d)" % (len(hh), len(hb)))
    else:
        ins = [i for i in range(len(hh)) if hh[:i] + hh[i + 1:] == hb]
        if len(ins) != 1:
            reasons.append("history_insertion_not_a_single_positional_row candidates=%d" % len(ins))
        else:
            notes.append("history_rows=%d -> %d inserted_at=%d every_other_row_identical=True" %
                         (len(hb), len(hh), ins[0]))
        repaired = h[repl[0][3]] if len(repl) == 1 else None
        old_rep = b[repl[0][1]] if len(repl) == 1 else None
        added = [l for l in hist_lines(h) if l not in hist_lines(b) and l != repaired]
        removed = [l for l in hist_lines(b) if l not in hist_lines(h)]
        if removed != ([old_rep] if old_rep else []):
            reasons.append("four_cell_lines_removed_are_not_the_repair_only removed=%d" % len(removed))
        if len(added) != 1:
            reasons.append("added_four_cell_lines=%d_expected_1" % len(added))
        else:
            own = added[0]
            if HEX.search(own):
                reasons.append("own_history_row_cites_a_hex_token:%s" % HEX.search(own).group(0))
            if "no status change" not in own:
                reasons.append("own_history_row_does_not_declare_no_status_change")
            if "witness-pointer reachability" not in own:
                reasons.append("own_history_row_is_not_the_reachability_entry")
            src = os.path.join(bundle_dir, "history-row.md") if bundle_dir else ""
            if src and os.path.isfile(src):
                want = io.open(src, encoding="utf-8", newline="").read().replace("\r\n", "\n").strip()
                if want != own.strip():
                    reasons.append("own_history_row_differs_from_history_row.md")
                if HEX.search(want):
                    reasons.append("history_row.md_cites_a_hex_token")
            else:
                reasons.append("history_row_source_missing")

    if bundle_dir and os.path.isdir(bundle_dir):
        def rd(name):
            t = io.open(os.path.join(bundle_dir, name), encoding="utf-8", newline="").read()
            return [l.rstrip("\r") for l in t.replace("\r\n", "\n").split("\n") if l.strip()]
        prose, table = rd("section-23-prose.md"), rd("witness-table.md")
        i = next((k for k, l in enumerate(h) if l.startswith(splicer.HEADING)), None)
        j = next((k for k, l in enumerate(h) if l.strip() == splicer.ANCHOR), None)
        if i is None or j is None or j <= i:
            reasons.append("section_2.3_bounds_not_found heading=%s anchor=%s" % (i, j))
        else:
            block = [l for l in h[i:j] if l.strip()]
            want = prose + table
            if block != want:
                first = next((k for k in range(max(len(block), len(want)))
                              if block[k:k + 1] != want[k:k + 1]), None)
                reasons.append("section_2.3_block_not_identical_to_bundle first=%r"
                               % ((block[first] if first is not None and first < len(block) else "-")[:60],))
            else:
                notes.append("section_2.3_block_identical prose=%d table=%d block_lines=%d" %
                             (len(prose), len(table), len(block)))
            if len([l for l in table if len(cells(l)) != 7]) or len(prose) < 40:
                reasons.append("bundle_sources_are_malformed")
    else:
        reasons.append("bundle_dir_not_found")

    added_lines = [l for l in h if l not in b]
    removed_lines = [l for l in b if l not in h]
    added_text, removed_text = "".join(added_lines), "".join(removed_lines)
    ca = collections.Counter(c for c in added_text if ord(c) > 127)
    cr = collections.Counter(c for c in removed_text if ord(c) > 127)
    residue = [c for c in bad_glyphs(added_text) if c not in bad_glyphs(removed_text)]
    if residue:
        reasons.append("disallowed_glyphs_added=%s" % residue)
    extra = sorted("%s x%d" % (hex(ord(k)), v - cr.get(k, 0)) for k, v in ca.items()
                   if v > cr.get(k, 0))
    if extra:
        reasons.append("non_ascii_characters_added=%s" % extra)
    na_lines = [l for l in added_lines if any(ord(c) > 127 for c in l)]
    if len(na_lines) > 1:
        reasons.append("added_lines_carrying_non_ascii=%d_expected_at_most_1_the_repair" % len(na_lines))
    notes.append("added_lines=%d carrying_non_ascii=%d kinds=%d net_new_non_ascii=%s" %
                 (len(added_lines), len(na_lines), len(ca), extra or "none"))
    return reasons, notes


def report(reasons, notes):
    for n in notes:
        print("  note %s" % n)
    for r in reasons:
        print("  fail %s" % r)


def real_run(base, head):
    repo = root()
    rc, names, err = git(repo, "diff", "--name-only", "%s..%s" % (base, head))
    if rc != 0:
        print("SCOPE=RED reason=cannot_diff %s" % err[:120])
        return 1
    changed = [n.strip() for n in names.splitlines() if n.strip()]
    rc1, btext, _ = git(repo, "show", "%s:%s" % (base, MATRIX_REL))
    rc2, htext, _ = git(repo, "show", "%s:%s" % (head, MATRIX_REL))
    if rc1 or rc2:
        print("SCOPE=RED reason=cannot_read_matrix_at_base_or_head")
        return 1
    reasons, notes = check(btext, htext, changed, os.path.join(repo, BUNDLE_REL.rstrip("/")))
    print("base=%s head=%s changed_paths=%d" % (base, head, len(changed)))
    for p in changed:
        print("  path %s" % p)
    report(reasons, notes)
    print("SCOPE=%s" % ("GREEN" if not reasons else "RED reasons=%d" % len(reasons)))
    return 0 if not reasons else 1


def replace_once(text, old, new, label):
    if text.count(old) != 1:
        raise SystemExit("SELFTEST=RED reason=anchor_not_unique_for_%s count=%d"
                         % (label, text.count(old)))
    return text.replace(old, new, 1)


def selftest():
    repo = root()
    base = git(repo, "merge-base", "origin/main", "HEAD")[1].strip()
    btext = git(repo, "show", "%s:%s" % (base, MATRIX_REL))[1]
    htext = git(repo, "show", "HEAD:%s" % MATRIX_REL)[1]
    if not btext or not htext:
        print("SELFTEST=RED reason=cannot_read_matrix")
        return 1
    bundle = os.path.join(repo, BUNDLE_REL.rstrip("/"))
    paths = [MATRIX_REL] + [BUNDLE_REL + f for f in sorted(os.listdir(bundle))]
    reasons, notes = check(btext, htext, paths, bundle)
    report(reasons, notes)
    if reasons:
        print("SELFTEST=RED reason=clean_tree_not_green first=%s" % reasons[0])
        return 1
    print("clean=GREEN paths=%d" % len(paths))

    hlines = lines_of(htext)
    rl = req_rows(hlines)
    rb = req_statuses(hlines)
    victim = next((i for i, (_, tok) in enumerate(rb) if tok == "WIRED_WRITE"), None)
    mutants = []
    if victim is not None:
        cs = cells(rl[victim])
        planted = "| " + " | ".join(cs[:5] + ["MISSING (planted)"]) + " |"
        mutants.append(("status_token_moved",
                        replace_once(htext, rl[victim], planted, "status"),
                        "requirement_status_column_moved"))
    mutants.append(("second_edited_line", replace_once(
        htext, splicer.REPAIR_NEW, splicer.REPAIR_NEW.replace("captured", "captured  ", 1),
        "second_edit"), "repair_line_differs_beyond_the_documented_clause"))
    mutants.append(("repair_removed", replace_once(htext, splicer.REPAIR_NEW, splicer.REPAIR_OLD,
                                                   "repair_remove"), "deleted_lines=0_expected_1"))
    mutants.append(("own_row_cites_hex", replace_once(
        htext, "witness-pointer reachability (no row closed by this entry)",
        "witness-pointer reachability 98d224a50 (no row closed by this entry)", "own_hex"),
        "own_history_row_cites_a_hex_token"))
    mutants.append(("cjk_planted", replace_once(
        htext, "witness-pointer reachability (no row closed",
        "witness-pointer \u5dee reachability (no row closed", "cjk"), "disallowed_glyphs_added"))
    mutants.append(("table_tampered", replace_once(htext, "| Class against `98d224a50` |",
                                                   "| Class against `planted` |", "table"),
                    "section_2.3_block_not_identical_to_bundle"))
    mutants.append(("path_out_of_scope", None, "out_of_scope_path"))
    mutants.append(("bundle_history_row_reworded", None, "own_history_row_differs_from_history_row.md"))

    fails = 0
    for label, mutated, expect in mutants:
        if label == "path_out_of_scope":
            got, _ = check(btext, htext, paths + ["src/cubi/planted.py"], bundle)
        elif label == "bundle_history_row_reworded":
            tmp = os.path.join(tempfile.mkdtemp(), "bundle")
            os.makedirs(tmp, exist_ok=True)
            for f in ("section-23-prose.md", "witness-table.md", "history-row.md"):
                data = io.open(os.path.join(bundle, f), encoding="utf-8", newline="").read()
                if f == "history-row.md":
                    data = data.replace("no status change", "VERIFIED (planted)", 1)
                io.open(os.path.join(tmp, f), "w", encoding="utf-8", newline="").write(data)
            got, _ = check(btext, htext, paths, tmp)
        else:
            got, _ = check(btext, mutated, paths, bundle)
        caught = bool(got) and any(expect in r for r in got)
        print("mutant %-27s guard_fired=%-5s %s" % (label, caught, (got[:2] if got else ["none"])))
        if not caught:
            fails += 1

    again, _ = check(btext, htext, paths, bundle)
    print("restored=%s" % ("GREEN" if not again else "RED %s" % again[:1]))
    if again:
        fails += 1
    print("SELFTEST=%s planted=%d uncaught=%d" %
          ("GREEN" if fails == 0 else "RED", len(mutants), fails))
    return 0 if fails == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    repo = root()
    base = args.base or git(repo, "merge-base", "origin/main", args.head)[1].strip()
    if not base:
        print("SCOPE=RED reason=no_merge_base")
        return 1
    return real_run(base, args.head)


if __name__ == "__main__":
    raise SystemExit(main())
