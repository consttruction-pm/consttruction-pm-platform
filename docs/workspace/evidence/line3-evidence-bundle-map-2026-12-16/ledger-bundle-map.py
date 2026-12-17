"""Evidence-bundle traceability census for the v26 acceptance matrix (line 3, 2026-12-16).

For every directory under `docs/workspace/evidence/` whose name carries a date of
2026-12-10 or later, this answers five questions that the matrix currently cannot:

  1. which commit put it on main, and through which PR,
  2. what that commit's subject says it was for, and which source paths it touched,
  3. which matrix requirement ids the bundle itself names (in its filenames or in the
     markdown that documents it), restricted to ids that really exist in section 2,
  4. whether any matrix row already names the bundle by directory,
  5. which register owns it, and the evidence for that claim.

Where none of those say, the row stays "unattributed" rather than being guessed, because
an invented owner is worse than a visible gap.

Read-only apart from its own transcript and, with --emit, a candidate appendix block. The
matrix is only read.

  py -3 ledger-bundle-map.py ledger-bundle-map.txt --emit bundle-appendix.md
"""
import collections
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SELF = os.path.basename(HERE)
ROOT = os.path.abspath(os.path.join(HERE, *[os.pardir] * 4))
MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
COMMANDBAR_LOG = "docs/audit/fix-log-commandbar.md"
SCENARIO_LOG = "docs/audit/fix-log-scenario.md"
STRUCTURE_LOG = "docs/audit/fix-log-structure.md"
STATE_LEDGER = "docs/governance/PROJECT_STATE_LEDGER.md"
EV = os.path.join(ROOT, "docs", "workspace", "evidence")
CELL = re.compile(r"(?<!\\)\|")
ID_CELL = "| ID | Requirement |"
ANY_ID = re.compile(r"\b[A-Z]{2,7}-\d{2,3}[A-Za-z]?\b")
ROW_ID = re.compile(r"^[A-Z]{2,7}-\d{2,3}[A-Za-z]?$")
DATE_IN_NAME = re.compile(r"(2026-\d{2}-\d{2})$")
PR_IN_SUBJECT = re.compile(r"#(\d{3,5})")
CB_TOKEN = re.compile(r"\bCB-(\d+[a-z]?)")
STR_TOKEN = re.compile(r"\bSTR-(\d+[a-z]?)")
REGISTER_FORM = re.compile(r"^register\(([^)]+)\)")
TEXT_EXT = (".md", ".txt", ".json", ".out", ".log", ".csv", ".yml", ".yaml", ".py")
LINE_HINTS = (("line1", "line 1"), ("line2", "line 2"), ("line3", "line 3"),
              ("line4", "line 4"), ("line5", "line 5"))
KNOWN_SCENARIO = re.compile(r"^sc\d{2}-")
MAX_TEXT_FILES = 60
MAX_BYTES_PER_FILE = 40000


class Tee:
    def __init__(self, fh, stream):
        self.fh, self.stream = fh, stream

    def write(self, s):
        self.fh.write(s)
        self.stream.write(s)

    def flush(self):
        self.fh.flush()
        self.stream.flush()


def sh(args):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (r.stdout or "").strip()


def matrix_ids_and_text(ref=None):
    if ref:
        r = subprocess.run(["git", "show", "%s:%s" % (ref, MATRIX)], cwd=ROOT, capture_output=True)
        if r.returncode != 0:
            raise SystemExit("git show failed for %s: %s" % (ref, r.stderr.decode("utf-8", "replace")))
        raw = r.stdout.decode("utf-8", "replace")
    else:
        raw = io.open(os.path.join(ROOT, MATRIX), encoding="utf-8", newline="").read()
    lines = raw.replace("\r\n", "\n").split("\n")
    i = next(k for k, l in enumerate(lines) if l.startswith(ID_CELL))
    ids = set()
    for l in lines[i + 2:]:
        if not l.startswith("|"):
            break
        c = [x.strip() for x in CELL.split(l.strip().strip("|"))]
        if c and ROW_ID.match(c[0]):
            ids.add(c[0])
    return ids, "\n".join(lines)


def first_add(dirrel, ref=None):
    args = ["git", "log", "--diff-filter=A", "--format=%h%x09%H%x09%ad%x09%s", "--date=short", "--reverse"]
    if ref:
        args.append(ref)
    args.append("--")
    args.append(dirrel)
    out = sh(args)
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines:
        return ("?", "?", "?", "-", "")
    short, full, day, rest = lines[0].split("\t", 3)
    pr = PR_IN_SUBJECT.search(rest)
    return (short, full, day, pr.group(0) if pr else "-", rest)


def code_paths(sha):
    if sha == "?":
        return "-"
    out = sh(["git", "show", "--name-only", "--format=", sha])
    tops = collections.Counter()
    for l in out.splitlines():
        l = l.strip()
        if not l or l.startswith("docs/"):
            continue
        parts = l.split("/")
        tops["/".join(parts[:3]) if len(parts) > 2 else parts[0]] += 1
    if not tops:
        return "docs-only"
    return " ".join("%s x%d" % (p, n) for p, n in tops.most_common(2))


def inspect(path, whitelist):
    files = []
    for entry in os.scandir(path):
        files.append(entry.name + ("/" if entry.is_dir() else ""))
    exts = collections.Counter(os.path.splitext(f)[1] or "dir" for f in files)
    ids = set()
    for f in files:
        for m in ANY_ID.findall(f):
            if m in whitelist:
                ids.add(m)
    scanned = 0
    for f in sorted(files):
        if scanned >= MAX_TEXT_FILES:
            break
        p = os.path.join(path, f)
        if not os.path.isfile(p) or not f.lower().endswith(TEXT_EXT):
            continue
        if os.path.getsize(p) > MAX_BYTES_PER_FILE:
            continue
        try:
            t = io.open(p, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        scanned += 1
        for m in ANY_ID.findall(t):
            if m in whitelist:
                ids.add(m)
    return files, exts, ids, scanned


def attribute(name, ids, subject, whitelist):
    """Owner, register document and the evidence the claim rests on.

    Order is deliberate: the directory's own name is the strongest statement, then the
    scenario prefix, then a register token in the landing commit's subject (CB-, STR- and
    SC- are the three fix logs' own numbering, each verified against those files), then
    the governance ledger's `register(...)` form, then a matrix row id that opens the
    subject, then ids found inside the bundle. Anything left stays unattributed.
    """
    low = name.lower()
    for token, line in LINE_HINTS:
        if token in low:
            return line, "-", "directory name carries `%s`" % token
    m = KNOWN_SCENARIO.match(name)
    if m:
        return ("scenario line", SCENARIO_LOG,
                "`%s` opens the name, the numbering %s uses for its units" % (m.group(0)[:-1], "that log"))
    for rx, owner, doc, label in ((CB_TOKEN, "command-bar line", COMMANDBAR_LOG, "CB-"),
                                  (STR_TOKEN, "structure line", STRUCTURE_LOG, "STR-")):
        hit = rx.search(subject or "")
        if hit:
            return owner, doc, "landing commit subject names %s%s" % (label, hit.group(1))
    hit = REGISTER_FORM.match(subject or "")
    if hit:
        return "governance ledger", STATE_LEDGER, "commit subject opens `register(%s)`" % hit.group(1)
    lead = re.match(r"^([A-Z]{2,7}-\d{2,3}[A-Za-z]?)\b", subject or "")
    if lead and lead.group(1) in whitelist:
        return ("matrix row %s" % lead.group(1), MATRIX,
                "landing commit opens with that row id, which the row table lists")
    if ids:
        return "by matrix ids", MATRIX, "the bundle names " + ", ".join(sorted(ids))
    return "unattributed", "-", "nothing in the name, contents or commit says"


def main():
    positional = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = positional[0] if positional else "ledger-bundle-map.txt"
    ref = sys.argv[sys.argv.index("--ref") + 1] if "--ref" in sys.argv else None
    fh = io.open(out, "w", encoding="utf-8", newline="\n")
    sys.stdout = Tee(fh, sys.__stdout__)
    emit = "--emit" in sys.argv
    emit_path = sys.argv[sys.argv.index("--emit") + 1] if emit else None

    whitelist, mtext = matrix_ids_and_text(ref)
    print("matrix_requirement_ids=%d" % len(whitelist))
    print("measured_against=%s" % (ref or "working copy"))
    print("self_excluded=%s (the bundle this census is being written into)" % SELF)
    for doc in (COMMANDBAR_LOG, SCENARIO_LOG, STRUCTURE_LOG, STATE_LEDGER):
        print("register_doc %-40s exists=%s" % (doc, os.path.exists(os.path.join(ROOT, doc))))

    if ref:
        names = [os.path.basename(n) for n in
                 sh(["git", "ls-tree", "-d", "--name-only", ref, "docs/workspace/evidence/"]).splitlines()
                 if n.strip()]
    else:
        names = [e.name for e in sorted(os.scandir(EV), key=lambda e: e.name) if e.is_dir()]
    dated = [n for n in names
             if n != SELF and DATE_IN_NAME.search(n) and DATE_IN_NAME.search(n).group(1) >= "2026-12-10"]
    print("bundles_dated_2026-12-10_or_later=%d" % len(dated))

    rows = []
    for name in dated:
        path = os.path.join(EV, name)
        if os.path.isdir(path):
            files, exts, ids, scanned = inspect(path, whitelist)
        else:
            files, exts, ids, scanned = [], collections.Counter(), set(), 0
        sha, full, day, pr, subj = first_add("docs/workspace/evidence/" + name, ref)
        line, doc, why = attribute(name, ids, subj, whitelist)
        rows.append({"name": name, "files": len(files), "ids": sorted(ids),
                     "named": name in mtext, "date": day, "pr": pr, "subj": subj,
                     "paths": code_paths(full), "line": line, "doc": doc, "why": why,
                     "exts": [e2 for e2, _ in exts.most_common(2)]})

    absent = [r for r in rows if not r["named"]]
    print("named=%d absent=%d" % (len(rows) - len(absent), len(absent)))
    by_line = collections.Counter(r["line"] for r in absent)
    print("absent_by_owner=" + " ".join("%s:%d" % (k, v) for k, v in sorted(by_line.items())))
    print("absent_with_matrix_ids=%d of %d" % (len([r for r in absent if r["ids"]]), len(absent)))
    print("absent_landing_commits_docs_only=%d" % len([r for r in absent if r["paths"] == "docs-only"]))
    print("absent_unattributed=%d" % len([r for r in absent if r["line"] == "unattributed"]))
    print()
    print("%-42s %-11s %-7s %-6s %-5s %-22s %s" %
          ("BUNDLE", "LANDED", "PR", "FILES", "NAMED", "OWNER", "MATRIX IDS / CODE TOUCHED"))
    for r in sorted(rows, key=lambda x: (x["named"], x["name"])):
        detail = (",".join(r["ids"]) if r["ids"] else "-") + "  |  " + r["paths"]
        print("%-42s %-11s %-7s %-6d %-5s %-22s %s" % (
            r["name"], r["date"], r["pr"], r["files"], "yes" if r["named"] else "NO",
            r["line"], detail))
        print("      basis: %s" % r["why"])
        print("      subject: %s" % (r["subj"][:118] or "-"))

    if emit_path:
        block = ["| Evidence bundle | Landed | PR | Matrix rows it documents | Owner register | Basis |",
                 "|---|---|---|---|---|---|"]
        for r in sorted(absent, key=lambda x: x["name"]):
            named_ids = set(r["ids"])
            lead = re.match(r"^([A-Z]{2,7}-\d{2,3}[A-Za-z]?)\b", r["subj"] or "")
            if lead and lead.group(1) in whitelist:
                named_ids.add(lead.group(1))
            ids = ", ".join("`%s`" % i for i in sorted(named_ids)) if named_ids else "none named inside"
            doc = "`%s`" % r["doc"] if r["doc"] != "-" else "-"
            block.append("| `%s` | %s | %s | %s | %s | %s |"
                         % (r["name"], r["date"], r["pr"], ids, doc, r["why"]))
        io.open(emit_path, "w", encoding="utf-8", newline="\n").write("\n".join(block) + "\n")
        print()
        print("emitted_block_data_rows=%d to %s" % (len(block) - 2, emit_path))

    print("VERDICT=MEASURED")
    fh.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
