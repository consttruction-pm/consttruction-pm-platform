"""Count what each queued leg must collect, statically, from the committed tree.

The runner's verdict has to be about tallies as well as exit codes: `tsx --test` and `npm test` both exit 0 on a run
that collected nothing, and a pytest leg that silently deselects a file still says "passed". These numbers are the
floors the runner quotes; each is measured by counting the test declarations in the file, not by running it.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(sys.argv[1])
TESTS = ROOT / "tests"
WEB = ROOT / "apps" / "web" / "src"

py_files = sorted(TESTS.glob("test_scenario_*.py"))
total = 0
print("== leg B: tests/test_scenario_*.py")
for f in py_files:
    n = len(re.findall(r"^def test_", f.read_text(encoding="utf-8"), re.M))
    total += n
    print("   %-46s %3d" % (f.name, n))
print("   TOTAL B = %d over %d files" % (total, len(py_files)))

for name in ("test_help_quote_pairing.py", "test_scenario_merge.py"):
    n = len(re.findall(r"^def test_", (TESTS / name).read_text(encoding="utf-8"), re.M))
    print("== leg C/D single file %s = %d tests" % (name, n))

print("== leg F: the four client files")
cli = 0
for name in ("scenario-api.test.ts", "scenario-reasons.test.ts", "scenario-merge-dialog.test.ts",
             "scenario-difference-report.test.ts"):
    txt = (WEB / name).read_text(encoding="utf-8")
    n = len(re.findall(r"^\s*await test\(|^test\(|^\s*test\(", txt, re.M))
    cli += n
    print("   %-38s %3d" % (name, n))
print("   TOTAL F = %d" % cli)

print("== leg G: everything `npm test` collects")
allt = 0
for f in sorted(WEB.glob("*.test.ts")):
    allt += len(re.findall(r"^\s*await test\(|^test\(|^\s*test\(", f.read_text(encoding="utf-8"), re.M))
print("   src/*.test.ts files %d, declared tests %d" % (len(list(WEB.glob('*.test.ts'))), allt))
prev = ROOT / "apps" / "web" / "preview-server.test.mjs"
if prev.is_file():
    print("   preview-server.test.mjs %d" % len(re.findall(r"^\s*await test\(|^test\(", prev.read_text(encoding="utf-8"), re.M)))
hs = ROOT / "apps" / "web" / "e2e" / "harness-selectors.test.mjs"
if hs.is_file():
    print("   harness-selectors.test.mjs %d" % len(re.findall(r"^\s*await test\(|^test\(", hs.read_text(encoding="utf-8"), re.M)))
print("   TOTAL G floor = %d" % allt)
