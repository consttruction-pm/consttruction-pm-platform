"""SC-24 control: the checker's verdicts must depend on the git blob, not on the checkout's line endings.

Builds two copies of the scanned surface — one with pure LF bytes (the git blob's text) and one with pure
CRLF bytes (what core.autocrlf=true smudges on Windows) — runs the working checker over both, and requires
the row sets to be identical. SC-23's crlf-read-hazard.txt measured exactly three rows moving between those
two reads before this unit's read_text fix; this control pins that number at zero.

The second half proves the control can go red: the same comparison is re-run with the normalization disabled
(the pre-fix read behavior restored), and it MUST show the rows EXPECTED_FLIPS names moving. A control that could not
observe the hazard would pass forever.

Run:  py -3 check-read-normalization.py > check-read-normalization.out
"""
import importlib.util
import os
import shutil
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13",
                  "enumerate-cites3.py")
CORPUS_REL = os.path.join("docs", "reference", "help", "engineering-v26", "pages.txt")
SUBS = ("src/construction_pm", "tests", "apps/web/src", "apps/web/e2e", "docs/audit")

# The rows SC-23's hazard note says moved between the two reads before the fix, in this control's direction: LF
# verdict (the blob) first, CRLF verdict (the smudged checkout) second. SC-23 named three. SC-25 anchored the two
# docs/audit/fix-log-scenario.md:1048 rows -- that line's p.22 claim became a backticked mention and its measured
# page got a same-line corpus band -- so a DISAGREE row is no longer there to move, and the seam stays observable
# through the .ts row. Re-baselined, not relaxed: the fixed half still demands zero, and the negative half still
# demands that removing the normalization reddens a named row.
EXPECTED_FLIPS = [
    ("apps/web/src/scenario-difference-report.ts", 702, 114, "NO-QUOTE", "AGREE"),
]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    argv = sys.argv
    sys.argv = [path]
    spec.loader.exec_module(mod)
    sys.argv = argv
    return mod


def scanned_files():
    files = []
    for sub in SUBS:
        d = os.path.join(ROOT, sub)
        if not os.path.isdir(d):
            continue
        for dirpath, dirnames, filenames in os.walk(d):
            for name in sorted(filenames):
                if not name.endswith((".py", ".ts", ".tsx", ".mjs", ".md")):
                    continue
                if "scenario" not in name and "e2e" not in name and "reflection" not in name:
                    continue
                if sub == "docs/audit" and name != "fix-log-scenario.md":
                    continue
                files.append(os.path.join(dirpath, name))
    return files


def build_tree(tmp, flavor):
    """Copy the scanned surface and the corpus into tmp with pure LF or pure CRLF bytes."""
    root = os.path.join(tmp, flavor)
    paths = scanned_files() + [os.path.join(ROOT, CORPUS_REL)]
    for src in paths:
        rel = os.path.relpath(src, ROOT)
        dst = os.path.join(root, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        data = open(src, "rb").read().replace(b"\r\n", b"\n")
        if flavor == "crlf":
            data = data.replace(b"\n", b"\r\n")
        with open(dst, "wb") as fh:
            fh.write(data)
    return root


def keyed(rows):
    seen, out = {}, {}
    for r in rows:
        k = (r["rel"], r["line"], r["cited"], r["cited_to"])
        n = seen.get(k, 0)
        seen[k] = n + 1
        out[k + (n,)] = r
    return out


def verdicts(ck, root):
    corpus = os.path.join(root, CORPUS_REL.replace(os.sep, "/"))
    return keyed(ck.scan(ck.Corpus(corpus), root, "v3")[1])


def diff(a, b):
    rows = []
    for k in sorted(set(a) | set(b)):
        ka = (a.get(k) or {}).get("kind")
        kb = (b.get(k) or {}).get("kind")
        if ka != kb:
            rows.append((k, ka, kb))
    return rows


ck = load(CK, "checker_readnorm")
tmp = tempfile.mkdtemp(prefix="sc24-read-normalization-")
try:
    lf_root = build_tree(tmp, "lf")
    crlf_root = build_tree(tmp, "crlf")

    lf_rows = verdicts(ck, lf_root)
    crlf_rows = verdicts(ck, crlf_root)
    print("fixed checker: LF tree %d rows | CRLF tree %d rows" % (len(lf_rows), len(crlf_rows)))
    moved = diff(lf_rows, crlf_rows)
    print("rows whose verdict moves between LF and CRLF copies: %d" % len(moved))
    for k, ka, kb in moved:
        print("  %-14s -> %-14s %s:%d p.%s" % (ka, kb, k[0], k[1], k[2]))
    if moved:
        print("FAIL the fix is incomplete — the verdicts still depend on the checkout's line endings")
        raise SystemExit(1)
    print("OK the verdicts depend on the git blob alone")

    print()
    print("negative control: same comparison with the pre-fix read restored")
    raw_text = lambda path: open(path, "rb").read().decode("utf-8", "replace")  # noqa: E731
    saved = ck.read_text
    ck.read_text = raw_text
    try:
        lf_raw = verdicts(ck, lf_root)
        crlf_raw = verdicts(ck, crlf_root)
    finally:
        ck.read_text = saved
    raw_moved = diff(lf_raw, crlf_raw)
    print("rows whose verdict moves without the fix: %d" % len(raw_moved))
    for k, ka, kb in raw_moved:
        print("  %-14s -> %-14s %s:%d p.%s" % (ka, kb, k[0], k[1], k[2]))
    got = sorted((k[0], k[1], k[2], ka, kb) for k, ka, kb in raw_moved)
    want = sorted(EXPECTED_FLIPS)
    if got != want:
        print("FAIL expected exactly the hazard-note rows %r, got %r" % (want, got))
        raise SystemExit(1)
    print("OK the control observes exactly the %d row(s) the hazard note still names, and the fix removes them" % len(want))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
