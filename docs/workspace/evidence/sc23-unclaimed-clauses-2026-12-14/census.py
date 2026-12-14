"""SC-23 census: SC-22's checker (enumerate-cites3.py) over this tree, with reads normalized CRLF->LF.

Why the normalization, in one sentence: the checker keeps carriage returns inside quote content and the
quote regex caps that content at 220 characters, so on a `core.autocrlf=true` Windows checkout the same
git blob produces two different censuses. The bytes git stores are LF and Linux CI runs those bytes, so
this census is taken on them and the CRLF reading is reported beside it instead of being absorbed
(`crlf-read-hazard.txt` carries the byte-level proof).

Run:  py -3 census.py --root <this tree> --baseline-root <sc22 tree> --baseline-census <sc22 census.txt> > census.txt

The standard v3 block below is the checker's own report (its `main()`, minus `--compare`). Three proof
sections follow it:

  1. rows differing from the SC-22 tree under the same normalized rule (keyed without line numbers, so a
     shifted line is not a changed row) — the unit's real content delta, and nothing else;
  2. rows differing between raw and normalized reads of this tree — the read-sensitive rows, named;
  3. count delta against SC-22's committed `census.txt` artifact, parsed from that file, which is the
     comparison the merge witness quotes.
"""
import argparse
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CK = os.path.normpath(
    os.path.join(HERE, "..", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    argv = sys.argv
    sys.argv = [path]
    spec.loader.exec_module(mod)
    sys.argv = argv
    return mod


class NormBytes:
    """Bytes with CRLF flattened to LF, so decode() sees the blob's own text."""

    def __init__(self, data):
        self._data = data.replace(b"\r\n", b"\n")

    def read(self):
        return self._data


def normalized_open(open_fn):
    def wrapper(path, mode="r", *args, **kwargs):
        if "b" in mode:
            fh = open_fn(path, mode, *args, **kwargs)
            try:
                return NormBytes(fh.read())
            finally:
                fh.close()
        return open_fn(path, mode, *args, **kwargs)

    return wrapper


def key_of(row, occurrence):
    """Row identity without line numbers: a shifted line is the same claim, not a new one."""
    return (row["rel"], row["cited"], row["cited_to"], row.get("phrase") or "", occurrence)


def key_of_line(row, occurrence):
    """Row identity with the line number but without the phrase: the two reads of one tree see the
    same lines, while carriage returns change the phrase text itself."""
    return (row["rel"], row["line"], row["cited"], row["cited_to"], occurrence)


def keyed(rows, keyfn=key_of):
    seen, out = {}, {}
    for r in rows:
        if keyfn is key_of:
            k = (r["rel"], r["cited"], r["cited_to"], r.get("phrase") or "")
        else:
            k = (r["rel"], r["line"], r["cited"], r["cited_to"])
        n = seen.get(k, 0)
        seen[k] = n + 1
        out[keyfn(r, n)] = r
    return out


def scan_with(ck, corpus_path, root, mode):
    """mode 'norm' flattens CRLF on every read the checker makes; 'raw' leaves the checkout alone."""
    saved = getattr(ck, "open", None)  # the checker falls back to the builtin; the attribute may not exist
    ck.open = normalized_open(open) if mode == "norm" else open
    try:
        return ck.scan(ck.Corpus(corpus_path), root, "v3")
    finally:
        if saved is None:
            del ck.open
        else:
            ck.open = saved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--baseline-root", required=True)
    ap.add_argument("--baseline-census", required=True)
    ap.add_argument("--checker", default=DEFAULT_CK)
    a = ap.parse_args()

    corpus = os.path.join(a.root, "docs", "reference", "help", "engineering-v26", "pages.txt")
    ck = load(a.checker, "enumerate_cites3")

    # The standard block: the checker's own report over normalized reads.
    argv, sys.argv = sys.argv, [a.checker, a.root]
    saved = getattr(ck, "open", None)
    ck.open = normalized_open(open)
    try:
        ck.main()
    finally:
        if saved is None:
            del ck.open
        else:
            ck.open = saved
        sys.argv = argv

    files_n, rows_n, _ = scan_with(ck, corpus, a.root, "norm")
    _, rows_raw, _ = scan_with(ck, corpus, a.root, "raw")
    baseline_corpus = os.path.join(
        a.baseline_root, "docs", "reference", "help", "engineering-v26", "pages.txt"
    )
    _, rows_b, _ = scan_with(ck, baseline_corpus, a.baseline_root, "norm")

    print()
    print("=== 1. rows differing from the SC-22 tree under the same normalized rule ===")
    kb, kn = keyed(rows_b), keyed(rows_n)
    moved = 0
    for k in sorted(set(kb) | set(kn)):
        kind_b = (kb.get(k) or {}).get("kind")
        kind_n = (kn.get(k) or {}).get("kind")
        if kind_b != kind_n:
            moved += 1
            print("  %-14s -> %-14s %s p.%s%s | %r | %s"
                  % (kind_b, kind_n, k[0], k[1], ("-" + str(k[2])) if k[2] != k[1] else "",
                     k[3], (kn.get(k) or kb.get(k)).get("phrase")))
    print("rows that differ between the two trees under one rule: %d" % moved)

    print()
    print("=== 2. rows differing between raw and normalized reads of this tree ===")
    kraw, knorm = keyed(rows_raw, key_of_line), keyed(rows_n, key_of_line)
    moved2 = 0
    for k in sorted(set(kraw) | set(knorm)):
        kind_r = (kraw.get(k) or {}).get("kind")
        kind_f = (knorm.get(k) or {}).get("kind")
        if kind_r != kind_f:
            moved2 += 1
            print("  %-14s -> %-14s %s:%d p.%s%s"
                  % (kind_r, kind_f, k[0], k[1], k[2],
                     ("-" + str(k[3])) if k[3] != k[2] else ""))
    print("rows whose verdict changes under CRLF->LF normalization: %d" % moved2)

    print()
    print("=== 3. count delta against SC-22's committed census.txt artifact ===")
    with open(a.baseline_census, "r", encoding="utf-8") as fh:
        text = fh.read()
    # The artifact carries v2r/v2 comparison blocks after the standard v3 block; only the first
    # "scanned files" tally is the census this unit compares against.
    first = text.split("scanned files", 1)[1].split("\n\n", 1)[0]
    counts = {}
    for m in re.finditer(r"^  ([A-Z-]+)\s+(\d+)$", "scanned files" + first, re.M):
        counts[m.group(1)] = int(m.group(2))
    tally = {}
    for r in rows_n:
        tally[r["kind"]] = tally.get(r["kind"], 0) + 1
    for kind in sorted(set(counts) | set(tally)):
        print("  %-14s baseline %3d -> now %3d (%+d)"
              % (kind, counts.get(kind, 0), tally.get(kind, 0),
                 tally.get(kind, 0) - counts.get(kind, 0)))


if __name__ == "__main__":
    sys.exit(main())
