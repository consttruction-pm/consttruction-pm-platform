"""SC-33 - prove the reheared #2480 carry is a *merge*, not a text splice.

"Markers left: none" is the weakest possible claim: a hand-edit that deleted a `});` also leaves no markers. So this
checker asks four things of the resolved files:

  1. each one still parses, via the TypeScript compiler the manifest pins (parse only - no type check, no window);
  2. that gate can fail, proven by removing the closer the resolver inserted and requiring the compiler to convict it;
  3. both units' assertions survive: every `test("…")` title from either side is present in the union, with no
     duplicate and no title lost;
  4. neither unit's behavior was quietly dropped - SC-33's warnings surface and SC-32's record list are both asserted
     by selector, and SC-32's helper is the one that renders the manual-deletion markup.

Nothing here touches the real branch; it reads the rehearsal worktree that `resolve-rehearsal-merge.py` just wrote.
"""
import json
import pathlib
import re
import subprocess
import sys

REH = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-merge-rehearsal")
ROOT = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
# Resolved from the package's own manifest rather than guessed: the entry point is `lib/typescript.js`, not a
# top-level `typescript.js`, and a wrong path here would silently skip the parse gate.
_ts_pkg = ROOT / "apps" / "web" / "node_modules" / "typescript"
TS = str(_ts_pkg / json.loads((_ts_pkg / "package.json").read_text(encoding="utf-8")).get("main", "lib/typescript.js"))
SRC = pathlib.Path("apps/web/src")
THEIRS = "fa4d020d4"

FILES = ["scenario-api.ts", "scenario-api.test.ts", "scenario-merge-dialog.ts"]
TEST_FILES = ["scenario-api.test.ts", "scenario-reasons.test.ts", "scenario-merge-dialog.test.ts",
              "scenario-difference-report.test.ts"]


def show(rev, rel):
    # Forward slashes only: git reads `rev:path` as a pathspec, and a Windows-style backslash there matches nothing
    # and returns an empty blob - which would have made this checker compare against two silent empty sides.
    r = subprocess.run(["git", "-C", str(REH), "show", "%s:%s" % (rev, rel.replace("\\", "/"))],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else None


def parse_check(paths):
    p = subprocess.run(["node", str(pathlib.Path(__file__).with_name("parse-ts.js")), TS] + [str(x) for x in paths],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print("node parse harness failed:", (p.stderr or p.stdout)[:400])
        return None
    return json.loads(p.stdout)


def titles(text):
    return re.findall(r'^test\(\s*"([^"]+)"', text, re.M)


def next_after(text, needle):
    """The first non-blank line after `needle`, so ordering claims do not have to embed a newline in a literal."""
    i = text.index(needle)
    rest = text[i + len(needle):].split("\n")
    for line in rest:
        if line.strip():
            return line
    return ""


def main():
    rc = 0
    paths = [REH / SRC / f for f in FILES]
    res = parse_check(paths)
    if res is None:
        return 1
    for r in res:
        ok = not r["diagnostics"]
        print("parses %-28s %s%s" % (pathlib.Path(r["file"]).name, "YES" if ok else "NO",
                                      "" if ok else " | " + "; ".join(r["diagnostics"][:2])))
        rc |= 0 if ok else 1

    # 2. negative control: the closer the resolver wrote is load-bearing, so removing it must be convicted. The control
    #    is written outside `src` so no test glob can pick it up, and the resolved file is never mutated.
    testp = REH / SRC / "scenario-api.test.ts"
    text = testp.read_text(encoding="utf-8")
    theirs_first = 'test("the record list the hand-work instruction points at survives into the model", async () => {'
    anchor = "});\n\n" + theirs_first
    if text.count(anchor) != 1:
        print("control  anchor matched %d times, expected exactly 1" % text.count(anchor))
        return 1
    broken = text.replace(anchor, theirs_first, 1)
    bp = pathlib.Path(__file__).with_name("negcontrol-sc33.ts")
    bp.write_text(broken, encoding="utf-8", newline="")
    cres = parse_check([bp])
    convicted = bool(cres and cres[0]["diagnostics"])
    # The control must convict the *structure*, not a test it accidentally deleted alongside it.
    same_tests = titles(broken) == titles(text)
    restored = testp.read_text(encoding="utf-8") == text
    print("control  removing the inserted closer -> diagnostics %d  %s | titles unchanged %s | resolved file untouched %s"
          % (0 if not cres else len(cres[0]["diagnostics"]),
             "CONVICTED (guard works)" if convicted else "MISSED (guard is vacuous)", same_tests, restored))
    bp.unlink()
    rc |= 0 if (convicted and same_tests and restored) else 1

    # 3. every test title from either side is in the union, exactly once.
    for rel in TEST_FILES:
        ours = show("HEAD", str(SRC / rel)) or ""
        theirs = show(THEIRS, str(SRC / rel)) or ""
        if not ours or not theirs:
            # An empty side is an instrument failure, never a pass: "lost 0" against a silent empty blob would be
            # the vacuous claim this checker exists to avoid.
            print("tests    %-28s EMPTY SIDE (ours %d B, theirs %d B) - cannot compare" % (rel, len(ours), len(theirs)))
            rc |= 1
            continue
        merged = (REH / SRC / rel).read_text(encoding="utf-8")
        mo, mt, mm = titles(ours), titles(theirs), titles(merged)
        lost = [t for t in mo + mt if t not in mm]
        dupes = [t for t in set(mm) if mm.count(t) > 1]
        # a title only one side has, but present, is the union working; a title neither side has is invention
        invented = [t for t in mm if t not in mo and t not in mt]
        ok = not lost and not dupes and not invented
        print("tests    %-28s ours %d theirs %d merged %d | lost %d dup %d invented %d %s"
              % (rel, len(mo), len(mt), len(mm), len(lost), len(dupes), len(invented), "OK" if ok else "PROBLEM"))
        if lost:
            print("         lost: %s" % "; ".join(lost[:3]))
        rc |= 0 if ok else 1

    # 4. neither unit's behavior was dropped.
    api = (REH / SRC / "scenario-api.ts").read_text(encoding="utf-8")
    dlg = (REH / SRC / "scenario-merge-dialog.ts").read_text(encoding="utf-8")
    checks = [
        ("scenario-api.ts  SC-33 warning_keys field", "warning_keys" in api),
        ("scenario-api.ts  SC-32 manual_deletion_required field", "manual_deletion_required" in api),
        ("scenario-api.ts  SC-32 record mapping still called", "map(parseManualDeletionRecord" in api or "parseManualDeletionRecord" in api),
        ("dialog           SC-33 warnings ul", "data-scenario-warnings" in dlg),
        ("dialog           SC-32 helper call", "manualDeletionBlock(response, ui)" in dlg),
        ("dialog           SC-32 wrapper selector (via helper)", "data-scenario-manual-deletion" in dlg),
        # The class legitimately appears once, inside manualDeletionBlock; the defect would be SC-33's own inline copy
        # surviving next to the helper, which is two occurrences or one outside the helper.
        ("dialog           manual-deletion markup only inside the helper",
         dlg.count('class="cp-scenario-manual-deletion"') == 1
         and dlg.index('class="cp-scenario-manual-deletion"') > dlg.index("function manualDeletionBlock")),
        ("dialog           warnings expression sits right after the helper call",
         next_after(dlg, "${manualDeletionBlock(response, ui)}").strip().startswith("${warningLines.length")),
    ]
    for name, ok in checks:
        print("behavior %-46s %s" % (name, "yes" if ok else "NO"))
        rc |= 0 if ok else 1
    print("REHEARSAL MERGE CHECK %s" % ("PASS" if rc == 0 else "FAIL rc=%d" % rc))
    return rc


if __name__ == "__main__":
    sys.exit(main())
