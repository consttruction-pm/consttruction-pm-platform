"""Per-file citation census for SC-33's three CI reds, measured with the committed checker.

Why this file exists: `tests/test_help_quote_pairing.py` fails on the merged tree with two extra AGREE rows and one extra
blind row, and the fix depends on *which* citation produced each row. The repo's own checker reports only aggregate
kinds and the rows it considers bad, so it cannot show an extra AGREE. Rather than reimplement the pairing rules — which
would make the measurement incomparable to the CI numbers — this tool imports the committed checker and calls the same
functions `scan()` calls, in the same order, for one file at a time. Rows for a file depend only on that file plus the
corpus (`share_quotes` is called per file inside `scan`'s loop), so scoping to one file does not change a row's kind.

The corpus is always read from --corpus-root, which is the tree the red was measured on. That is deliberate: when a row
appears in the merged tree but not on main, the question is whether the *file* changed or the *booklet* changed, and
holding the corpus fixed answers it from the file alone.

Usage:
  python census-rows.py --root <tree with docs/reference/help/…/pages.txt> \
      --file <rel path, relative to that root> [--file ...] [--tree-label <name>]
  python census-rows.py ... --compare-with <sha>   # reads the same rel paths out of git at that sha

Prints, per (file, cited range): kind counts, then every AGREE/ANCHOR-AGREE row with its source line, and every blind
row with its source line, so a repair can be aimed at one specific quotation.
"""
import argparse
import collections
import importlib.util
import os
import subprocess
import sys
import tempfile

GREEN = ("AGREE", "ANCHOR-AGREE")
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")


def load_checker(root):
    path = os.path.join(root, "docs", "workspace", "evidence",
                        "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
    if not os.path.isfile(path):
        raise SystemExit("ABORT no committed checker at %s" % path)
    spec = importlib.util.spec_from_file_location("cites3", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cites3"] = mod
    spec.loader.exec_module(mod)
    return mod, path


def rows_for(mod, corpus, root, rel):
    """The body of checker.scan() for one file, function for function."""
    path = os.path.join(root, *rel.split("/"))
    if not os.path.isfile(path):
        return None
    lines = mod.read_text(path).split(chr(10))
    records = mod.quote_records(lines)
    frows = []
    for idx, line in enumerate(lines, 1):
        if rel.endswith(".md") and idx < 2:
            continue
        raw = list(mod.CITE.finditer(line))
        cites = [c for c in raw if not (rel.endswith(".md") and mod.in_code_span(line, c.start()))]
        for m in cites:
            cited = int(m.group(1))
            cited_to = int(m.group(2)) if m.group(2) else cited
            if not (1 <= cited <= 400):
                continue
            hint_size = mod.hint_for(corpus.sizes, lines, idx, m.end())
            kind, phrase, hits, qkey = mod.classify(
                corpus, lines, records, idx, m, hint_size, "v3",
                (mod.ANCHOR, mod.ANCHOR_MD), require_resolve=not rel.endswith(".md"))
            frows.append({"kind": kind, "rel": rel, "line": idx, "cited": cited, "cited_to": cited_to,
                          "hint": hint_size, "phrase": phrase, "hits": hits, "qkey": qkey,
                          "text": lines[idx - 1]})
    mod.share_quotes(frows)
    return frows


def resolve_ref(root, ref):
    """The commit a ref names right now, or empty when it names nothing.

    A census record is only usable if a later reader can tell which tree it measured, so main() refuses to print one
    whose head cannot be resolved, and --compare-with is reported by commit rather than by the moving ref the user typed.
    """
    out = subprocess.run(["git", "-C", root, "rev-parse", "--verify", "%s^{commit}" % ref],
                         capture_output=True, text=True)
    return out.stdout.strip()[:9] if out.returncode == 0 else ""


def blob_of(root, ref, rel):
    """The committed blob a path holds at a ref, used to say whether two trees can be compared at all."""
    out = subprocess.run(["git", "-C", root, "rev-parse", "--verify", "%s:%s" % (ref, rel)],
                         capture_output=True, text=True)
    return out.stdout.strip()[:9] if out.returncode == 0 else "absent"


def scope_overlap(root, other, subs):
    """(merge-base, paths the other ref changed, of those: how many fall inside the checker's scanned prefixes).

    A census moved between two trees is only transferable when the scan scope and the booklet are the same on both
    sides, so the record states the three conditions instead of leaving a reader to assume them.
    """
    base = subprocess.run(["git", "-C", root, "merge-base", "HEAD", other],
                          capture_output=True, text=True).stdout.strip()
    if not base:
        return "", 0, []
    paths = [p.strip() for p in subprocess.run(["git", "-C", root, "diff", "--name-only", base, other],
                                               capture_output=True, text=True).stdout.splitlines() if p.strip()]
    return base[:9], len(paths), [p for p in paths if p.startswith(tuple(subs))]


def git_file(root, sha, rel, into):
    out = subprocess.run(["git", "-C", root, "show", "%s:%s" % (sha, rel)],
                         capture_output=True)
    if out.returncode != 0:
        return None
    dst = os.path.join(into, *rel.split("/"))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "wb") as fh:
        fh.write(out.stdout)
    return dst


def report(mod, corpus, root, rel, frows, label):
    table = collections.defaultdict(lambda: collections.Counter())
    for r in frows:
        table[(r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]))][r["kind"]] += 1
    print("== %s :: %s (%d cite rows)" % (label, rel, len(frows)))
    for key in sorted(table):
        c = table[key]
        print("  range p.%d-%d | green %d (AGREE %d + ANCHOR-AGREE %d) | blind %d (NO-QUOTE %d + NOT-IN-CORPUS %d) | other %s"
              % (key[1], key[2], sum(c[k] for k in GREEN), c["AGREE"], c["ANCHOR-AGREE"],
                 sum(c[k] for k in BLIND), c["NO-QUOTE"], c["NOT-IN-CORPUS"],
                 {k: v for k, v in c.items() if k not in GREEN + BLIND} or "-"))
        for r in frows:
            k = (r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]))
            if k != key:
                continue
            tag = "GREEN" if r["kind"] in GREEN else ("BLIND" if r["kind"] in BLIND else "OTHER")
            print("     L%-5d %-15s %-5s cites p.%d%s | hits %s | %s"
                  % (r["line"], r["kind"], tag, r["cited"],
                     ("-" + str(r["cited_to"])) if r["cited_to"] != r["cited"] else "",
                     ", ".join("l%d:p%s/%s" % h for h in (r["hits"] or [])[:3]) or "-",
                     r["text"].strip()[:118]))
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--file", action="append", default=[])
    ap.add_argument("--label", default="working tree")
    ap.add_argument("--compare-with", default="")
    a = ap.parse_args()
    if not a.file:
        raise SystemExit("ABORT pass at least one --file")
    mod, checker = load_checker(a.root)
    corpus = mod.Corpus(os.path.join(a.root, "docs", "reference", "help", "engineering-v26", "pages.txt"))
    print("checker %s" % os.path.basename(checker))
    print("corpus  %s (%d lines, %d printed pages)" % (os.path.relpath(
        os.path.join(a.root, "docs", "reference", "help", "engineering-v26", "pages.txt"), a.root),
        len(corpus.lines), len(corpus.sizes)))
    resolved = resolve_ref(a.root, "HEAD")
    if not resolved:
        raise SystemExit("ABORT cannot resolve HEAD of %s, so this census could not name the tree it measured" % a.root)
    print("root    %s | label %s" % (a.root, a.label))
    print("head    %s (the tree the working files are read from; a record that cannot name its sha cannot be "
          "attributed to a commit)" % resolved)
    if a.compare_with:
        other = resolve_ref(a.root, a.compare_with)
        if not other:
            raise SystemExit("ABORT cannot resolve %s to a commit" % a.compare_with)
        # A ref is not a pin: origin/main moves, so the record names the commit it actually read.
        print("compare %s resolves to %s" % (a.compare_with, other))
        rel_ck = os.path.relpath(checker, a.root).replace(os.sep, "/")
        rel_pg = "docs/reference/help/engineering-v26/pages.txt"
        for what, rel in (("checker", rel_ck), ("corpus", rel_pg)):
            here, there = blob_of(a.root, "HEAD", rel), blob_of(a.root, other, rel)
            print("  %s blob head %s vs %s %s -> %s" % (what, here, other, there,
                  "identical, so a row's kind can be compared across the two trees"
                  if here == there else "DIFFERS, so the two censuses are not the same measurement"))
        base, ndelta, inside = scope_overlap(a.root, other, mod.SUBS)
        print("  %s changes %d path(s) over merge-base %s; %d of them fall inside the scanned prefixes %s"
              % (other, ndelta, base or "(none)", len(inside), ", ".join(mod.SUBS)))
        for p in inside[:20]:
            print("      SCANNED-SCOPE PATH %s" % p)
        tmp = tempfile.mkdtemp(prefix="census-compare-")
        # The comparison tree holds the same corpus and checker as --root (that is the point of the run), and only the
        # named files come from the other sha.
        for rel in a.file:
            dst = git_file(a.root, other, rel, tmp)
            print("  compared %s from %s: %s" % (rel, other, "absent at that sha" if dst is None else "read"))
        for rel in a.file:
            frows = rows_for(mod, corpus, tmp, rel)
            if frows is None:
                continue
            report(mod, corpus, tmp, rel, frows, "%s @ %s" % (other, rel))
    for rel in a.file:
        frows = rows_for(mod, corpus, a.root, rel)
        if frows is None:
            print("== %s absent under %s" % (rel, a.root))
            continue
        report(mod, corpus, a.root, rel, frows, a.label)
    return 0


if __name__ == "__main__":
    sys.exit(main())
