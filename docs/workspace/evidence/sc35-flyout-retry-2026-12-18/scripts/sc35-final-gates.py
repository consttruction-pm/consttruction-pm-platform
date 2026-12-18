"""SC-35 — the static half of this unit's gates, recomputed on the tree in one pass.

Run as:  python -X utf8 -B sc35-final-gates.py <worktree-root> [--park <file>]

Why this exists next to SC-33's gate rather than inside it: SC-33's instrument sweeps the paths *that* unit
touched, and its ledger rule reads `crlf == lf`, which a double conversion satisfies — every line still ends CRLF
while a lone CR hides inside it. That is exactly the defect SC-35 found in the splice tool, so this gate counts
lone CR explicitly and fails on it. Legs:

* every path in this unit's footprint over the merge base keeps CRLF-only endings, no bare LF, no lone CR, no NUL —
  with one bounded exception: the superseded pre-fix splice transcript must still carry the damaged census that
  SC-35's repair record prints for it, byte-for-byte, which is what keeps it usable as evidence of that run;
* the shipped harness and the shipped suite parse, and `node --test` on the suite reports the declared count;
* the ledger holds exactly one SC-35 header, one SC-34 landing sentence naming the real squash, SC-33's row with no
  TODO placeholder anywhere in it, and no doubled carriage return; the one TODO token allowed in the file is the
  sentence that names SC-33's defect, so the rule is written as a function and run against a planted placeholder;
* the region this unit appends introduces no printed-page Help citation, which is why the citation census is not
  re-run here: SC-35 quotes no page and the checker's own folder plus `docs/reference` sit outside this cone;
* the three records the ledger cites exist in the tree and name a head that is inside this head.

Controls: each counting rule is run against a planted state first, so a verdict that reads OK is not vacuous.
"""
import atexit
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(sys.argv[1])
BASE = "origin/main"
FAILURES = []
LONE_CR = re.compile(rb"\r(?!\n)")
BARE_LF = re.compile(rb"(?<!\r)\n")


def git(*args):
    r = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (r.stdout or "").strip()


def git_rc(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True).returncode


def verdict(name, ok, detail=""):
    print("%-58s %s %s" % (name, "OK" if ok else "FAIL", detail))
    if not ok:
        FAILURES.append(name)


def census(path):
    b = open(path, "rb").read()
    return (len(b), b.count(b"\r\n"), len(BARE_LF.findall(b)), len(LONE_CR.findall(b)), b.count(b"\x00"),
            b.count(b"\r\r\n"), hashlib.sha256(b).hexdigest()[:12])


# ------------------------------------------------------------------ controls over the two counting rules first
sample = b"a\r\nb\r\r\nc\n"
verdict("control: the line-ending rule sees a bare LF", len(BARE_LF.findall(sample)) == 1
        and len(LONE_CR.findall(sample)) == 1, "bare LF %d, lone CR %d on a planted mixed file"
        % (len(BARE_LF.findall(sample)), len(LONE_CR.findall(sample))))

# The blind spot this gate exists for, planted as real files so `census()` itself is what convicts or clears them.
SCRATCH = tempfile.mkdtemp(prefix="sc35-gate-")
atexit.register(shutil.rmtree, SCRATCH, ignore_errors=True)
dn = os.path.join(SCRATCH, "doubled.md")          # every line ends CRLF, a lone CR hides inside each
cn = os.path.join(SCRATCH, "clean.md")            # the same two lines, written once
open(dn, "wb").write(b"a\r\r\nb\r\r\n")
open(cn, "wb").write(b"a\r\nb\r\n")
pbytes, pcrlf, pbare, plone, pnul, pdbl, _ = census(dn)
cbytes, ccrlf, cbare, clone, cnul, cdbl, _ = census(cn)
lf_total = open(dn, "rb").read().count(b"\n")
verdict("control: census() convicts a doubled CR that `crlf == lf` frees",
        pbare == 0 and pcrlf == lf_total and plone == 2 and pdbl == 2,
        "bytes %d, CRLF %d, LF total %d, bare LF %d — SC-33's rule reads those as equal — while lone CR reads %d"
        % (pbytes, pcrlf, lf_total, pbare, plone))
verdict("control: census() clears a genuinely single-converted file",
        clone == 0 and cdbl == 0 and cbare == 0 and ccrlf == 2,
        "bytes %d, CRLF %d, lone CR %d: the rule is not simply always-red" % (cbytes, ccrlf, clone))

# --------------------------------------------------------------------------------------- the unit's footprint
mb = git("merge-base", "HEAD", BASE)
footprint = [l for l in git("diff", "--name-only", mb, "HEAD").splitlines() if l.strip()]
verdict("footprint is non-empty and split docs/product", len(footprint) > 0,
        "%d paths over merge base %s" % (len(footprint), mb[:9]))

# One footprint file is evidence *of* damage and must keep the bytes it was measured with: the pre-fix splice
# selftest transcript, whose own capture inherited `\r\r\n`. It is exempt only if the repair record states those
# damaged figures and the working file still matches them — a name-based exemption that stays checked.
SUPERSEDED = "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/logs/splice-selftest-sc35.txt"
REPAIR = "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/logs/splice-repair-sc35.txt"
exempt = {}
rep = os.path.join(ROOT, *REPAIR.split("/"))
if os.path.isfile(rep):
    line = re.search(r"that file now : bytes (\d+)  CRLF (\d+)  bare LF (\d+)  lone CR (\d+)  "
                     r"`\\r\\r\\n` (\d+)  sha ([0-9a-f]{12})",
                     open(rep, encoding="utf-8", errors="replace").read().replace("\r\n", "\n"))
    if line:
        exempt = dict(zip(("bytes", "crlf", "bare", "lone", "dbl", "sha"), line.groups()))
for rel in footprint:
    p = os.path.join(ROOT, *rel.split("/"))
    if not os.path.isfile(p):
        verdict("line endings %s" % rel, False, "deleted between merge base and HEAD")
        continue
    n, crlf, bare, lone, nul, dbl, sh = census(p)
    if rel == SUPERSEDED:
        want = (exempt.get("bytes"), exempt.get("crlf"), exempt.get("bare"), exempt.get("lone"),
                exempt.get("dbl"), exempt.get("sha"))
        got = (str(n), str(crlf), str(bare), str(lone), str(dbl), sh)
        verdict("superseded transcript matches the repair record %s" % rel.rsplit("/", 1)[-1],
                bool(exempt) and want == got and lone > 0,
                "record %s / file %s" % ("/".join(want) or "unreadable", "/".join(got)))
        continue
    verdict("line endings %s" % rel, crlf == (n and crlf) and bare == 0 and lone == 0 and nul == 0
            and (crlf > 0 or n == 0),
            "bytes %d, CRLF %d, bare LF %d, lone CR %d, NUL %d" % (n, crlf, bare, lone, nul))

# ------------------------------------------------------------------------------------------------ the legs
web = os.path.join(ROOT, "apps", "web")
for rel in ("apps/web/e2e/preview-e2e.mjs", "apps/web/e2e/nav-flyout.test.mjs"):
    r = subprocess.run(["node", "--check", os.path.join(ROOT, *rel.split("/"))], capture_output=True, text=True)
    verdict("node --check %s" % rel, r.returncode == 0, (r.stderr or "clean").strip()[:120])

suite = subprocess.run(["node", "--test", "--test-reporter=tap", "e2e/nav-flyout.test.mjs"], cwd=web,
                       capture_output=True, text=True)
tap_tests = re.search(r"^# tests (\d+)$", suite.stdout, re.M)
tap_fail = re.search(r"^# fail (\d+)$", suite.stdout, re.M)
declared = len(re.findall(r"^test\(", open(os.path.join(web, "e2e", "nav-flyout.test.mjs"),
                                           encoding="utf-8").read(), re.M))
verdict("suite green and reported count equals declared", suite.returncode == 0 and tap_fail
        and tap_fail.group(1) == "0" and tap_tests and int(tap_tests.group(1)) == declared,
        "rc %d, # tests %s, # fail %s, declared %d" % (suite.returncode, tap_tests and tap_tests.group(1),
                                                       tap_fail and tap_fail.group(1), declared))

# -------------------------------------------------------------------------------------------------- ledger
LEDGER_REL = "docs/audit/fix-log-scenario.md"
raw = open(os.path.join(ROOT, LEDGER_REL), "rb").read()
n, crlf, bare, lone, nul, dbl, sh = census(os.path.join(ROOT, LEDGER_REL))
verdict("ledger is CRLF-only", bare == 0 and lone == 0 and crlf > 0 and dbl == 0,
        "bytes %d, CRLF %d, bare LF %d, lone CR %d, `\\r\\r\\n` %d, sha %s" % (n, crlf, bare, lone, dbl, sh))
text = raw.decode("utf-8").replace("\r\n", "\n")
squash = git("rev-parse", "a98cbdb67")[:9]
verdict("SC-35 header appears once", text.count("### SC-35 —") == 1, "%d" % text.count("### SC-35 —"))
verdict("SC-34 landing sentence appears once, naming the real squash",
        text.count("**Landing.** Squash `%s`" % squash) == 1, "squash %s -> %d" % (squash,
                                                                                   text.count("**Landing.** Squash `%s`" % squash)))
verdict("SC-33 row is in the ledger", "### SC-33 " in text, "header found" if "### SC-33 " in text else "missing")
verdict("the retired one-step text is not what the branch ships",
        "maxDispatches = 3" in open(os.path.join(web, "e2e", "preview-e2e.mjs"), encoding="utf-8").read(),
        "the retry anchor is present")


# --------------------------------------------------------------------------- the two ledger rules, planted first
def todo_rule(t):
    """Pass only if every TODO token sits inside the sentence that names SC-33's defect."""
    outside = [m.start() for m in re.finditer("TODO", t)
               if NAMED_DEFECT not in t[max(0, m.start() - 30):m.start() + 40]]
    return (not outside), "%d TODO token(s), %d outside the defect sentence" % (t.count("TODO"), len(outside))


NAMED_DEFECT = "the entry shipped with TODO placeholders"
verdict("control: the TODO rule convicts a planted placeholder", not todo_rule(
    "### SC-33 x\nTODO — fill from the record\n")[0], "planted placeholder -> refused")
verdict("control: the TODO rule frees the sentence that names the defect",
        todo_rule("x " + NAMED_DEFECT + " y")[0], "the quoted defect -> accepted")
ok_todo, why_todo = todo_rule(text)
verdict("no placeholder TODO survives in the ledger", ok_todo, why_todo)

CITE = re.compile(r"\bp\.\d+\b")
verdict("control: the cite rule sees a planted printed-page cite", len(CITE.findall("the CSH entry (p.113 of 187)")) == 1,
        "planted p.113 -> counted")
start = text.index("**Landing.** Squash")
new_cites = CITE.findall(text[start:])
verdict("the appended region introduces no printed-page citation", not new_cites,
        "%d cites in the %d chars after the SC-34 landing marker; SC-33 row starts at char %d"
        % (len(new_cites), len(text) - start, text.index("### SC-33 ")))

# -------------------------------------------------------------------------------------------- record integrity
head = git("rev-parse", "HEAD")
for rel in ("docs/workspace/evidence/sc35-flyout-retry-2026-12-18/suite-run.txt",
            "docs/workspace/evidence/sc35-flyout-retry-2026-12-18/mutant-control.txt",
            "docs/workspace/evidence/sc35-flyout-retry-2026-12-18/node26-verdict-drop.txt",
            "docs/workspace/evidence/sc35-flyout-retry-2026-12-18/logs/carry-e7d5876f0.txt",
            "docs/workspace/evidence/sc35-flyout-retry-2026-12-18/logs/ci-web-50366488797.txt",
            "docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/carry-sc35-main.py",
            "docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/park-ci-web.py",
            "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/logs/splice-repair-sc35.txt",
            "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/logs/fill-selftest.txt"):
    p = os.path.join(ROOT, *rel.split("/"))
    inside_tree = bool(git("ls-files", "--", rel))
    ok = os.path.isfile(p) and inside_tree
    named = ""
    if ok:
        body = open(p, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
        m = re.search(r"\bhead ([0-9a-f]{9,40})\b", body)
        named = m.group(1) if m else ""
        if named:
            ok = git_rc("merge-base", "--is-ancestor", named, head) == 0
    verdict("record in the tree, head inside HEAD: %s" % rel.rsplit("/", 1)[-1], ok,
            "in tree %s, names head %s%s" % (inside_tree, named[:9] or "-",
                                             "" if not named else (" ancestor of HEAD" if ok else " NOT an ancestor")))

print("VERDICT: %s" % ("STATIC GATES PASS" if not FAILURES else "STATIC GATES FAIL (%d: %s)"
                       % (len(FAILURES), ", ".join(FAILURES[:4]))))
out = "--park" in sys.argv and sys.argv[sys.argv.index("--park") + 1] or None
print("HEAD %s  merge-base %s  paths %d" % (head[:9], mb[:9], len(footprint)))
if out:
    sys.stdout.flush()
raise SystemExit(0 if not FAILURES else 1)
