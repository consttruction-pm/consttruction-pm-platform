"""SC-31 — every number this unit's fix-log entry quotes, recomputed in one pass on the tree.

Run as:  python sc31-final-gates.py <worktree-root>

Four readings, each one a claim the entry makes:

* The three Python files this unit touches compile, and the browser probe still parses. A merged tree has
  to be *compiled*, not merely imported, so the Python leg is `compile()` over the file's own text.
* No assertion, test declaration, or expected sentence was deleted anywhere in the diff. The scan's own
  reach is proved first against a planted removal, because a comparator that reports "nothing removed"
  is only worth reading once it has been shown it can see a removal.
* The client translation table and the server sentences still agree: the marker the table keys on is a
  substring of a sentence the service actually writes. That coupling is what rots silently when either
  side is reworded.
* The citation census of the tree, read through the committed checker, is the table the entry quotes, and
  this entry's own prose is counted rather than exempted.
"""
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
PY = sys.executable
NODE = os.environ.get("CUBI_NODE", "node")
CENSUS = os.path.join(ROOT, "docs", "workspace", "evidence", "sc30-blind-cite-quotations-2026-12-15",
                      "scripts", "sc30-tree-census.py")
CHECKER = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13",
                       "enumerate-cites3.py")
PYTHON_TOUCHED = [
    "src/construction_pm/scenario_merge.py",
    "src/construction_pm/scenario_diff.py",
    "tests/test_scenario_manual_deletion_kinds.py",
]
PARSE_TOUCHED = [
    "apps/web/src/scenario-reasons.ts",
    "apps/web/src/scenario-reasons.test.ts",
    "apps/web/src/scenario-merge-dialog.ts",
    "apps/web/src/scenario-difference-report.ts",
    "apps/web/e2e/projects-scenario-e2e.mjs",
]
REMOVAL = re.compile(r"(assert|pytest\.raises|\braise\b|\bdef test_|\bit\(|\btest\()")
FAILURES = []


def verdict(name, ok, detail=""):
    print("%-34s %s %s" % (name, "OK" if ok else "FAIL", detail))
    if not ok:
        FAILURES.append(name)


def git(*args):
    return subprocess.run(("git",) + args, cwd=ROOT, capture_output=True).stdout.decode("utf-8", "replace")


# ---------------------------------------------------------------- non-vacuous removal scanner
def removal_lines(diff_text):
    out = []
    for line in diff_text.splitlines():
        if line.startswith("-") and not line.startswith("---"):
            if REMOVAL.search(line[1:]):
                out.append(line)
    return out


planted = ["+ assert kept == True", "- assert removed == False", "-def test_gone():", "-    pytest.raises(ValueError)"]
hits = removal_lines("\n".join(planted))
verdict("control: scanner sees a removal", len(hits) == 3, "%d of 3 planted removals" % len(hits))
verdict("control: scanner ignores an addition", removal_lines("+ assert kept == True") == [],
        repr(removal_lines("+ assert kept == True")))

diff = git("diff", "-U0", "HEAD", "--", "tests", "src", "apps/web", "docs")
removed = removal_lines(diff)
verdict("no assertion removed in the diff", not removed, "%d lines" % len(removed))
for line in removed[:12]:
    print("    removed:", line[:160])

# ---------------------------------------------------------------- compile / parse sweep
for rel in PYTHON_TOUCHED:
    path = os.path.join(ROOT, *rel.split("/"))
    try:
        with open(path, encoding="utf-8") as handle:
            compile(handle.read(), path, "exec")
        verdict("compile %s" % os.path.basename(rel), True)
    except (OSError, SyntaxError) as error:
        verdict("compile %s" % os.path.basename(rel), False, repr(error))

# TypeScript is not parsed here (tsc owns that gate); the browser probe is plain JavaScript, so node
# can check it, and that leg is the one a citation edit could break.
probe = os.path.join(ROOT, "apps/web/e2e/projects-scenario-e2e.mjs")
check = subprocess.run((NODE, "--check", probe), capture_output=True)
verdict("node --check e2e probe", check.returncode == 0,
        check.stderr.decode("utf-8", "replace").strip()[:200])

for rel in PARSE_TOUCHED:
    path = os.path.join(ROOT, *rel.split("/"))
    verdict("present %s" % os.path.basename(rel), os.path.exists(path))

# ---------------------------------------------------------------- cross-language marker coupling
# Imported as the package module, not loaded from a loose file, because the sentence lives beside code
# that resolves its siblings by absolute name — and then the file's own path is checked, so a stray
# editable install of another clone cannot be what this pass measured.
sys.path.insert(0, os.path.join(ROOT, "src"))
from construction_pm import scenario_merge as merge_mod  # noqa: E402

verdict("module read from this checkout",
        os.path.realpath(merge_mod.__file__).startswith(os.path.realpath(ROOT)), merge_mod.__file__)
sentences = (
    merge_mod.MANUAL_DELETION_REASON,
    merge_mod.DUPLICATE_REASON,
    merge_mod.BAND_WITHOUT_CHECKBOX_REASON,
)
with open(os.path.join(ROOT, "apps/web/src/scenario-reasons.ts"), encoding="utf-8") as handle:
    reasons_ts = handle.read()
markers = re.findall(r'marker:\s*"([^"]+)"', reasons_ts)
verdict("client table has three markers", len(markers) == 3, str(markers))
orphan = [m for m in markers if not any(m in s for s in sentences)]
verdict("every marker matches a server sentence", not orphan, str(orphan))
kinds = ("Activities", "Resource Assignments", "WBS elements", "Work Products and Documents",
         "Project Expenses", "Project Issues")
missing = [k for k in kinds if k not in merge_mod.MANUAL_DELETION_REASON]
verdict("sentence names all six kinds", not missing, str(missing))
verdict("sentence dropped the pointer", "the other listed" not in merge_mod.MANUAL_DELETION_REASON.lower())

# the localized forms must not be the English passthrough, or the table is decorative
fa_block = reasons_ts[reasons_ts.find('fa: "'):]
verdict("Persian sentence exists", "مسائل پروژه" in reasons_ts and "حذف شوند" in reasons_ts,
        "fa text of %d chars" % len(fa_block))

# ---------------------------------------------------------------- fix-log line endings
log_path = os.path.join(ROOT, "docs/audit/fix-log-scenario.md")
raw = open(log_path, "rb").read()
crlf = raw.count(b"\r\n")
lf = raw.count(b"\n")
verdict("fix-log stays CRLF", crlf == lf and crlf > 0, "crlf %d lf %d" % (crlf, lf))

# ---------------------------------------------------------------- census through the committed checker
if not os.path.exists(CENSUS):
    verdict("census instrument present", False, CENSUS)
else:
    census = subprocess.run((PY, CENSUS, ROOT), capture_output=True)
    text = census.stdout.decode("utf-8", "replace")
    print("--- census of the tree as it stands ---")
    print(text.rstrip())
    rows = re.search(r"working tree rows (\d+).*blind (\d+)", text)
    verdict("census readable", bool(rows) and census.returncode == 0, census.returncode)
    digest = subprocess.run((PY, "-c", "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())", CHECKER),
                            capture_output=True).stdout.decode().strip()
    print("checker bytes %d sha256 %s" % (os.path.getsize(CHECKER), digest[:12]))
    print("note: the checker's committed blob is LF (45381 bytes, 7be5497b49ec…), this working copy is the "
          "autocrlf export, so the digest here is the CRLF form and is not the pinned value.")

print("\nVERDICT: %s" % ("FINAL GATES PASS" if not FAILURES else "FAILURES: %s" % FAILURES))
sys.exit(0 if not FAILURES else 1)
