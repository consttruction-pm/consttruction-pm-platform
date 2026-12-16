"""Pointer reachability inside the requirement table's own status column (line 3, 2026-12-16).

Section 2.3 of the v26 matrix measured the pointers that section 2.1's history rows carry. This tool
measures the other half: the status cell of each requirement row, which is where a row's claim actually
lives ("WIRED_WRITE (stamped ... on the merged tree `72547d648`: ... landed on main as the squash
`5ddc866c4` ...)"). It asks of every hex-shaped token in those cells the same question the earlier unit
asked of section 2.1: can an auditor who clones `main` resolve it?

It also reads the document's own vocabulary rather than a hardcoded list: section 1 defines the allowed
status tokens, and the census reports which of them are used and which are defined but unused.

Usage:
    py -3 ledger-rowpointer-reach.py --ref <git-ref>
    py -3 ledger-rowpointer-reach.py --ref <git-ref> --json <file>
    py -3 ledger-rowpointer-reach.py --ref <git-ref> --emit <file> --emit-summary <file>

Read-only: it runs `git show`, `git rev-parse`, `git cat-file` and `git merge-base`, and writes only the
optional files named on the command line. Exit 0 when the census completes, 1 when it cannot read its
inputs. The reachability classes and the commit/identifier cue heuristic are imported from the landed
instrument `ledger-witness-reach.py`, so both halves of the matrix are measured by one set of rules.
"""
import argparse
import collections
import importlib.util
import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PREV_BUNDLE = "line3-witness-reachability-2026-12-16"
PREV_TOOL = os.path.join("docs", "workspace", "evidence", PREV_BUNDLE, "ledger-witness-reach.py")
MATRIX_REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
STATUS_HDR = "| Status | Meaning |"
CLOSED = ("VERIFIED", "NOT_APPLICABLE")
VERIFIED_RE = re.compile(r"VERIFIED")
NEGATIONS = ("not ", "never ")


def negation_profile(cell):
    """How many VERIFIED mentions a cell has, and how many sit behind a negation."""
    total = len(VERIFIED_RE.findall(cell))
    good = 0
    for m in VERIFIED_RE.finditer(cell):
        before = cell[max(0, m.start() - 12):m.start()].lower()
        if any(n in before for n in NEGATIONS):
            good += 1
    return total, good


def load_reach(root_dir):
    """Import the landed census instrument so both units share one set of rules."""
    path = os.path.join(root_dir, PREV_TOOL)
    if not os.path.isfile(path):
        raise SystemExit("the reachability instrument is not at %s" % PREV_TOOL)
    spec = importlib.util.spec_from_file_location("witness_reach", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def root():
    return subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                          text=True).stdout.strip()


def vocabulary(text):
    """The status tokens section 1 of this very document defines, in document order."""
    lines = text.split("\n")
    i = next((k for k, l in enumerate(lines) if l.startswith(STATUS_HDR)), None)
    if i is None:
        raise SystemExit("section 1's status vocabulary table not found")
    out = []
    for l in lines[i + 2:]:
        if not l.startswith("|"):
            break
        c = [x.strip() for x in re.split(r"(?<!\\)\|", l.strip().strip("|"))]
        if c and re.match(r"^[A-Z][A-Z0-9_]*$", c[0]):
            out.append(c[0])
    if len(out) < 5:
        raise SystemExit("the status vocabulary parsed to fewer than five tokens: %s" % out)
    return out


BLOCK_WORDS = ("block", "owner decision", "await", "refus", "deferred", "pending", "not wired")


def scan(req, reach, git, ref):
    """Per requirement row: status token, and one entry per distinct pointer in that cell."""
    cache = {}
    rows = []
    for line, c in req:
        rid, status = c[0], reach.status_token(c)
        cell = c[5]
        toks = sorted(set(reach.HEX.findall(cell)))
        hits = []
        for tok in toks:
            kind, info = reach.classify(git, tok, ref, cache)
            cite, cue = reach.citation_kind(cell, tok)
            hits.append({"token": tok, "class": kind, "info": info, "cite": cite, "cue": cue,
                         "prs": sorted(set(reach.PRNUM.findall(cell))),
                         "bundles": sorted(set(reach.EVPATH.findall(cell)))})
        low = cell.lower()
        rows.append({"id": rid, "line": line, "status": status, "tokens": toks, "hits": hits,
                     "has_pr": bool(reach.PRNUM.search(cell)),
                     "block_lang": next((w for w in BLOCK_WORDS if w in low), "")})
    return rows


def scan_outside(text, req, hist, reach, git, ref):
    """Hex-shaped tokens the document carries outside the requirement cells and section 2.1."""
    cache = {}
    skip = {ln for ln, _ in req} | {ln for ln, _ in hist}
    cls = collections.Counter()
    toks = []
    for i, l in enumerate(text.split("\n"), 1):
        if i in skip or not l.startswith("|"):
            continue
        for tok in sorted(set(reach.HEX.findall(l))):
            kind, _ = reach.classify(git, tok, ref, cache)
            cls[kind] += 1
            toks.append((i, tok, kind))
    return cls, toks


def tally(rows):
    cls = collections.Counter()
    cue = collections.Counter()
    by_status = collections.Counter()
    unreach_status = collections.Counter()
    objects = set()
    for r in rows:
        if not r["tokens"]:
            continue
        for h in r["hits"]:
            cls[h["class"]] += 1
            cue[h["cite"]] += 1
            objects.add(h["token"])
        if any(h["class"] != "on main" for h in r["hits"]):
            unreach_status[r["status"]] += 1
    for r in rows:
        by_status[r["status"]] += 1
    return cls, cue, by_status, unreach_status


def merge_prefix(tokens):
    """Distinct objects after merging the prefix forms of one sha (a cell may cite 8 and 8195bc7d4)."""
    groups = []
    for t in sorted(set(tokens), key=len):
        if not any(g.startswith(t) or t.startswith(g) for g in groups):
            groups.append(t)
    return groups


def bundle_state(git, ref, rows):
    named = {}
    for r in rows:
        for h in r["hits"]:
            for b in h["bundles"]:
                if b not in named:
                    rc, _, _ = git("cat-file", "-e", "%s:%s" % (ref, b))
                    named[b] = rc == 0
    return named


def summary_table(rows, ref, vocab):
    used = collections.Counter(r["status"] for r in rows)
    ptr_rows = [r for r in rows if r["tokens"]]
    lines = ["| Requirement rows grouped by status token | Rows | Rows with a pointer in the status "
             "cell | Pointers | On `%s` | Off `%s` | Not a commit | Absent | Any PR named | Cells "
             "naming a block or wait |" % (ref, ref),
             "|---|---|---|---|---|---|---|---|---|---|"]
    order = [t for t in vocab if used.get(t)] + sorted(set(used) - set(vocab))
    for tok in order:
        sel = [r for r in rows if r["status"] == tok]
        withp = [r for r in sel if r["tokens"]]
        hits = [h for r in withp for h in r["hits"]]
        lines.append("| `%s` | %d | %d | %d | %d | %d | %d | %d | %d | %d |" % (
            tok, len(sel), len(withp), len(hits),
            sum(1 for h in hits if h["class"] == "on main"),
            sum(1 for h in hits if h["class"] == "branch commit off main"),
            sum(1 for h in hits if h["class"] == "not a commit object"),
            sum(1 for h in hits if h["class"] == "absent from this clone"),
            sum(1 for r in sel if r["has_pr"]),
            sum(1 for r in sel if r["block_lang"])))
    hits = [h for r in ptr_rows for h in r["hits"]]
    lines.append("| **all rows** | %d | %d | %d | %d | %d | %d | %d | %d | %d |" % (
        len(rows), len(ptr_rows), len(hits),
        sum(1 for h in hits if h["class"] == "on main"),
        sum(1 for h in hits if h["class"] == "branch commit off main"),
        sum(1 for h in hits if h["class"] == "not a commit object"),
        sum(1 for h in hits if h["class"] == "absent from this clone"),
        sum(1 for r in rows if r["has_pr"]), sum(1 for r in rows if r["block_lang"])))
    return lines


def full_table(rows, ref):
    lines = ["| Requirement row | Status token | Pointers in that status cell | Class against `%s` |"
             " Cited as | PR numbers in that cell | Evidence bundles named |" % ref,
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        for h in r["hits"]:
            lines.append("| `%s` | `%s` | `%s` | %s | %s | %s | %s |" % (
                r["id"], r["status"], h["token"], h["class"], h["cite"],
                ", ".join("#" + p for p in h["prs"]) or "-",
                ", ".join("`%s`" % b.split("/")[-1] for b in h["bundles"][:2]) or "-"))
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="origin/main")
    ap.add_argument("--json", default="")
    ap.add_argument("--emit", default="")
    ap.add_argument("--emit-summary", default="")
    args = ap.parse_args()
    top = root()
    reach = load_reach(top)
    git = reach.make_git(top)
    rc, text, err = git("show", "%s:%s" % (args.ref, MATRIX_REL))
    if rc != 0 or not text:
        print("cannot read the matrix at %s: %s" % (args.ref, err[:160]))
        return 1
    text = text.replace("\r\n", "\n")
    vocab = vocabulary(text)
    req, hist = reach.parse(text)
    rows = scan(req, reach, git, args.ref)
    outside_cls, outside = scan_outside(text, req, hist, reach, git, args.ref)
    cls, cue, by_status, unreach = tally(rows)
    ptr_rows = [r for r in rows if r["tokens"]]
    all_tokens = [t for r in rows for t in r["tokens"]]
    groups = merge_prefix(all_tokens)
    bundles = bundle_state(git, args.ref, rows)
    ver = [r for r in rows if r["status"] == "VERIFIED"]
    ver_with = [r for r in ver if r["tokens"]]
    closed_rows = [r for r in rows if r["status"] in CLOSED]
    onmain_rows = [r for r in ptr_rows if all(h["class"] == "on main" for h in r["hits"])]
    none_onmain_rows = [r for r in ptr_rows if not any(h["class"] == "on main" for h in r["hits"])]
    commit_hits = [h for r in ptr_rows for h in r["hits"] if h["cite"] == "commit"]
    block_lang = [r for r in rows if r["block_lang"]]
    block_lang_unresolved = [r for r in block_lang if r["status"] not in CLOSED]
    unused_vocab = [t for t in vocab if not by_status.get(t)]
    foreign_vocab = sorted({s for s in by_status if s not in vocab})
    six_cell = [l for l in text.split("\n") if l.startswith("|") and len(reach.cells(l)) == 6]
    naive_all = sum(1 for l in six_cell if "VERIFIED" in l)
    naive_req = sum(1 for _, c in req if "VERIFIED" in c[5])

    print("ref=%s" % args.ref)
    print("requirement_rows=%d vocabulary_tokens=%d used=%d unused=%s not_in_vocabulary=%s"
          % (len(rows), len(vocab), len(vocab) - len(unused_vocab), ",".join(unused_vocab) or "none",
             ",".join(foreign_vocab) or "none"))
    print("status_histogram=" + " ".join("%s:%d" % (k, by_status[k])
                                         for k in ([t for t in vocab if by_status.get(t)]
                                                   + foreign_vocab)))
    print("rows_with_pointer_in_status_cell=%d tokens=%d distinct_objects=%d prefix_merged_groups=%d"
          % (len(ptr_rows), len(all_tokens), len(set(all_tokens)), len(groups)))
    print("pointers_by_class=" + " ".join("%s=%d" % (k, cls.get(k, 0)) for k in reach.CLASS_ORDER))
    print("pointers_by_cue=" + " ".join("%s=%d" % (k, cue.get(k, 0))
                                        for k in ("commit", "identifier", "bare")))
    print("rows_fully_reachable_on_ref=%d rows_holding_any_unreachable=%d "
          "rows_with_no_pointer_on_main=%d"
          % (len(onmain_rows), len(ptr_rows) - len(onmain_rows), len(none_onmain_rows)))
    print("none_on_main_rows=" + ",".join(r["id"] for r in none_onmain_rows))
    print("commit_cued_pointers=%d " % len(commit_hits) + " ".join(
        "%s=%d" % (k, sum(1 for h in commit_hits if h["class"] == k)) for k in reach.CLASS_ORDER))
    print("rows_naming_block_language=%d of_which_open=%d cue_histogram=%s"
          % (len(block_lang), len(block_lang_unresolved),
             " ".join("%s:%d" % (w, sum(1 for r in block_lang if r["block_lang"] == w))
                      for w in BLOCK_WORDS if any(r["block_lang"] == w for r in block_lang))))
    print("block_language_status_histogram=" + " ".join(
        "%s:%d" % (k, v) for k, v in sorted(collections.Counter(
            r["status"] for r in block_lang).items())))
    print("tokens_outside_the_two_tables=%d " % len(outside) + " ".join(
        "%s=%d" % (k, outside_cls.get(k, 0)) for k in reach.CLASS_ORDER))
    print("naive_verified_mentions_in_six_cell_rows=%d within_the_requirement_table=%d "
          "real_verified_tokens=%d" % (naive_all, naive_req, len(ver)))
    non_verified = [(c[0],) + negation_profile(c[5]) for _, c in req
                    if reach.status_token(c) != "VERIFIED" and "VERIFIED" in c[5]]
    mentions = sum(t for _, t, _ in non_verified)
    negated = sum(g for _, _, g in non_verified)
    print("verified_mentions_outside_the_token=rows=%d mentions=%d behind_a_negation=%d "
          "all_negated=%s" % (len(non_verified), mentions, negated, mentions == negated))
    print("VERIFIED_rows=%d VERIFIED_rows_with_a_pointer_in_their_cell=%d "
          "VERIFIED_rows_holding_an_unreachable_pointer=%d"
          % (len(ver), len(ver_with), sum(1 for r in ver_with
                                          if any(h["class"] != "on main" for h in r["hits"]))))
    print("closed_rows=%d open_rows=%d" % (len(closed_rows), len(rows) - len(closed_rows)))
    print("unreachable_pointer_rows_by_status=" + " ".join(
        "%s:%d" % (k, unreach[k]) for k in sorted(unreach)))
    print("distinct_cited_bundles=%d missing_on_ref=%d"
          % (len(bundles), sum(1 for v in bundles.values() if not v)))
    print("section_2.1_rows_at_ref=%d" % len(hist))
    for r in ptr_rows:
        for h in r["hits"]:
            print("  %-10s line=%-4d %-14s %-24s cite=%-10s %s" % (
                r["id"], r["line"], h["class"], "`%s`" % h["token"], h["cite"],
                ",".join("#" + p for p in h["prs"]) or "-"))

    if args.json:
        payload = {"ref": args.ref, "requirement_rows": len(rows), "vocabulary": vocab,
                   "unused_vocabulary": unused_vocab, "foreign_vocabulary": foreign_vocab,
                   "histogram": dict(by_status), "class_tally": dict(cls), "cue_tally": dict(cue),
                   "rows_with_pointer": len(ptr_rows), "tokens": len(all_tokens),
                   "naive_verified_mentions": naive_all,
                   "naive_verified_within_requirement_table": naive_req,
                   "verified_mention_rows": len(non_verified),
                   "verified_mentions": mentions,
                   "verified_mentions_negated": negated,
                   "distinct_objects": len(set(all_tokens)), "groups": len(groups),
                   "rows_fully_reachable": len(onmain_rows),
                   "rows_no_pointer_on_main": [r["id"] for r in none_onmain_rows],
                   "commit_cued": {k: sum(1 for h in commit_hits if h["class"] == k)
                                   for k in reach.CLASS_ORDER},
                   "block_language_rows": {r["id"]: r["block_lang"] for r in block_lang},
                   "outside_table_tokens": len(outside),
                   "outside_table_classes": dict(outside_cls),
                   "verified_rows": len(ver), "verified_rows_with_pointer": len(ver_with),
                   "closed_rows": len(closed_rows), "bundles": bundles,
                   "per_row": {r["id"]: r["hits"] for r in ptr_rows},
                   "status_by_row": {r["id"]: r["status"] for r in rows},
                   "line_by_row": {r["id"]: r["line"] for r in rows}}
        io.open(args.json, "w", encoding="utf-8", newline="").write(
            json.dumps(payload, indent=1, sort_keys=True) + "\n")
    if args.emit:
        io.open(args.emit, "w", encoding="utf-8", newline="").write(
            "\n".join(full_table(rows, args.ref)) + "\n")
    if args.emit_summary:
        io.open(args.emit_summary, "w", encoding="utf-8", newline="").write(
            "\n".join(summary_table(rows, args.ref, vocab)) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
