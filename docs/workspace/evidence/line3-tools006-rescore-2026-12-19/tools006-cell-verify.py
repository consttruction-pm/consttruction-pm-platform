"""TOOLS-006: re-verify every coordinate the new matrix cell cites, on the tree being cited.

Reads the row 117 status cell out of the committed matrix at the given ref (default HEAD), so a
claim is only accepted if the file at that ref really has the needle at that line. Includes a
planted-mismatch control (a deliberately wrong coordinate must come out RED) so the loop cannot
print ok vacuously.
"""
import io
import re
import subprocess
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

REF = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
PAGES = "docs/reference/help/engineering-v26/pages.txt"


def show(path):
    raw = subprocess.run(["git", "show", "%s:%s" % (REF, path)], capture_output=True).stdout
    return raw.decode("utf-8", "replace").replace("\r\n", "\n")


def lines_of(path):
    return show(path).split("\n")


cell = ""
for l in lines_of(MATRIX):
    if l.startswith("| TOOLS-006 |"):
        parts = l.split("|")
        assert len(parts) == 8, "row 117 raw pipe cells: %d" % len(parts)
        cell = parts[6]
assert cell.lstrip().startswith("WIRED_WRITE"), "row 117 is not re-scored at %s" % REF
assert "(Adjusted Units = Units * Adjustment" in cell, "the Ch.14 contradiction is not quoted in the cell"
print("cell read: %d bytes at %s" % (len(cell.encode("utf-8")), REF))

FILES = {}


def body(path):
    if path not in FILES:
        FILES[path] = lines_of(path)
    return FILES[path]


CLAIMS = [
    ("routes contract table", "src/construction_pm/http/top_down_estimation_routes.py", 7, "| GET |"),
    ("routes contract table end", "src/construction_pm/http/top_down_estimation_routes.py", 18, "| POST |"),
    ("_action_for dispatch", "src/construction_pm/http/top_down_estimation_routes.py", 559, "def _action_for"),
    ("register migration", "src/construction_pm/deployment/migrations.py", 1829, "top_down_estimation"),
    ("register table list", "src/construction_pm/deployment/migrations.py", 2101, "top_down_estimation"),
    ("Tools row in the shell", "apps/web/src/workspace-desktop-shell.ts", 1716, "top-down"),
    ("client dispatch", "apps/web/src/main.ts", 4129, "tools.top-down-estimation"),
    ("client mount", "apps/web/src/main.ts", 4140, "mountWorkspaceTopDownEstimationDialog"),
    ("vaf formula", "src/construction_pm/top_down_estimation.py", 437, "value_adjustment_factor"),
    ("vaf formula end", "src/construction_pm/top_down_estimation.py", 452, "final_adjusted_function_points"),
    ("adjusted units rule", "src/construction_pm/top_down_estimation.py", 541, "adjusted"),
    ("adjusted units rule end", "src/construction_pm/top_down_estimation.py", 549, "quantize_units"),
    ("function point weights", "src/construction_pm/top_down_estimation.py", 153, "FUNCTION_POINT_WEIGHTS"),
    ("weights basis disclosure", "src/construction_pm/top_down_estimation.py", 160, "FUNCTION_POINT_WEIGHTS_BASIS"),
    ("privilege verbs", "tests/test_privilege_gates_v26.py", 182, "top-down-estimation"),
    ("privilege verbs end", "tests/test_privilege_gates_v26.py", 190, "top-down-estimation"),
]

red = 0
for label, path, line, needle in CLAIMS:
    b = body(path)
    if line > len(b):
        print("RED %-30s %s:%d past EOF (%d lines)" % (label, path, line, len(b)))
        red += 1
        continue
    text = b[line - 1]
    ok = (needle.lower() in text.lower()) if needle else bool(text.strip())
    if not ok:
        print("RED %-30s %s:%d expected %r got %r" % (label, path, line, needle, text[:80]))
        red += 1
    else:
        print("ok  %-30s %s:%d -> %s" % (label, path, line, text.strip()[:64]))

# "twelve routes named in the contract table at :7-18"
route_rows = [r for r in body("src/construction_pm/http/top_down_estimation_routes.py")[6:18]
              if re.match(r"^\|\s*(GET|POST|PUT|DELETE|PATCH)\s*\|", r)]
twelve = len(route_rows) == 12
print("%s route rows counted in the cited range 7-18: %d" % ("ok" if twelve else "RED", len(route_rows)))
red += 0 if twelve else 1

# "enforced for all seven write verbs" at tests/test_privilege_gates_v26.py:182-190
verbs = [(m.group(1), m.group(2)) for l in body("tests/test_privilege_gates_v26.py")[181:190]
         for m in re.finditer(r'"(PUT|POST|DELETE|GET|PATCH)",\s*"([^"]*top-down[^"]*)"', l)]
writes = [v for v in verbs if v[0] != "GET"]
seven = len(writes) == 7
print("%s write verbs in that block: %d -> %s" % ("ok" if seven else "RED", len(writes),
                                                  sorted({v[0] for v in writes})))
red += 0 if seven else 1

# pages.txt anchors the cell quotes
pages = body(PAGES)
for anchor, needle in [
    (30841, "Adjusted Units = Units * Adjustment %"),
    (37115, "Adjusted Units = Units * Adjustment %"),
]:
    text = pages[anchor - 1] if anchor <= len(pages) else ""
    ok = bool(text.strip()) and ((needle in text) if needle else True)
    print("%s pages.txt:%d -> %r" % ("ok" if ok else "RED", anchor, text.strip()[:64]))
    red += 0 if ok else 1

# ranged anchors: every needle must appear somewhere inside the cited line range
for lo, hi, needles in [
    (24383, 24386, ["400.00", "600.00", "50%"]),
    (24445, 24449, ["estimated weights assigned to the project's WBS elements and activities",
                    "proportion of resource units that each WBS element and activity should receive"]),
    (24457, 24459, ['"Add/Edit Activities Except Relationships" privilege']),
    (31664, 31672, ["0.65 + (0.01 *", "Estimated Units is the product of the Final Adjusted Function Point Count"]),
]:
    window = re.sub(r"\s+", " ", "\n".join(pages[lo - 1:hi]))
    miss = [n for n in needles if n not in window]
    print("%s pages.txt:%d-%d holds %d/%d quoted clauses%s" % ("ok" if not miss else "RED", lo, hi,
             len(needles) - len(miss), len(needles), "" if not miss else " (missing %s)" % miss))
    red += 0 if not miss else 1


def near(anchor, footer, window=400):
    lo, hi = max(0, anchor - window), min(len(pages), anchor + window)
    return any(footer in p for p in pages[lo:hi])


for anchor, footer in [
    (24383, "Page 28 of 31"),
    (24445, "Page 29 of 31"),
    (31664, "Page 70 of 187"),
    (30841, "Page 54 of 187"),
    (37115, "Page 177 of 187"),
]:
    hit = near(anchor, footer)
    print("%s pages.txt:%d carries the printed footer %r within 400 lines"
          % ("ok" if hit else "RED", anchor, footer))
    red += 0 if hit else 1

# control: near() must be able to say no, or the footer check is vacuous
bogus = near(24383, "Page 999 of 31")
print("control: a footer that is not near reports absent -> %s" % (not bogus))
red += 0 if not bogus else 1

# control: the same needle loop must refuse a planted wrong coordinate
planted_path, planted_line, planted_needle = "src/construction_pm/top_down_estimation.py", 3, "FUNCTION_POINT_WEIGHTS"
ptext = body(planted_path)[planted_line - 1]
caught = planted_needle.lower() not in ptext.lower()
print("control: planted wrong line reports RED -> %s (line 3 reads %r)" % (caught, ptext.strip()[:50]))
red += 0 if caught else 1

print("CELL VERDICT claims_red=%d" % red)
sys.exit(1 if red else 0)
