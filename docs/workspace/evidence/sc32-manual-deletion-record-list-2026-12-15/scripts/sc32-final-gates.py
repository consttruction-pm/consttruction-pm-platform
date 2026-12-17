"""SC-32 — one pass that recomputes every claim the unit's entry makes, on whatever tree it is pointed at.

Run from anywhere: `python scripts/sc32-final-gates.py [ROOT]`, ROOT defaulting to the SC-32 worktree.
Each leg prints its own verdict line; the last line is the unit's. The point of the script is that a
later reader can re-measure the entry without re-deriving the commands, including after a merge, where
the same tree must still produce the same census and the same test counts.

Legs: file presence, module syntax of the browser probe, the Python compile sweep, the negative
controls over the pins, the static e2e check, working-tree hygiene, the census against the recorded
base, and a removed-assertion scanner whose own pattern is tested before it is trusted.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Users/SAAM FF/Documents/GitHub/cubi-line2-sc32")
BASE = "ad586ae9a"
HERE = Path(__file__).resolve().parent
PY = Path(sys.executable)
NODE = "node"

# Census expectations for the tree this branch carries. The unit's own reading was 517 rows / 102 AGREE / 307 blind
# against `ad586ae9a`; SC-31 then landed on main with the ten citations SC-18w had brought to the probe paired, and
# carrying main in adds exactly those ten rows as AGREE and no blind row at all. Re-measured on the merged tree, and
# still an exact pin: rows, blind and every verdict count must match what the committed checker prints.
EXPECT = {"rows": 527, "blind": 307, "AGREE": 112, "ANCHOR-AGREE": 84, "GROUP": 24,
          "NO-QUOTE": 172, "NOT-IN-CORPUS": 135, "files": 40, "fixlog_rows": 152, "fixlog_blind": 84}

results: list[tuple[str, bool, str]] = []


def leg(name: str, ok: bool, note: str = "") -> None:
    results.append((name, bool(ok), str(note).replace("\n", " ")[:220]))
    print(f"{name:52s} {'ok' if ok else 'RED'}  {str(note).replace(chr(10), ' ')[:220]}", flush=True)


def run(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    import os
    e = dict(os.environ)
    e["PYTHONPATH"] = f"{ROOT};{ROOT / 'src'}"
    if env:
        e.update(env)
    return subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True, text=True, encoding="utf-8", env=e)


# 1. The files the unit claims to have changed exist.
paths = ["apps/web/src/scenario-api.ts", "apps/web/src/scenario-reasons.ts", "apps/web/src/scenario-merge-dialog.ts",
         "apps/web/src/scenario-difference-report.ts", "apps/web/e2e/projects-scenario-e2e.mjs",
         "apps/web/src/scenario-api.test.ts", "apps/web/src/scenario-reasons.test.ts",
         "apps/web/src/scenario-merge-dialog.test.ts", "apps/web/src/scenario-difference-report.test.ts",
         "tests/test_scenario_manual_deletion_records.py"]
missing = [p for p in paths if not (ROOT / p).is_file()]
leg("all ten touched paths exist", not missing, f"missing {missing}")

# 2. The browser probe parses, and the record list is asserted in it.
checked = run([NODE, "--check", str(ROOT / "apps/web/e2e/projects-scenario-e2e.mjs")])
probe = (ROOT / "apps/web/e2e/projects-scenario-e2e.mjs").read_text(encoding="utf-8")
leg("e2e probe parses", checked.returncode == 0, checked.stderr[:200])
leg("e2e probe reads the record list", probe.count("data-scenario-manual-deletion-record") >= 1
    and "the dialog lists exactly the records the plan refused" in probe, "")

# 3. Compile sweep over the Python this unit touches.
comp = run([str(PY), "-m", "py_compile", "src/construction_pm/scenario_merge.py",
            "src/construction_pm/http/scenario_routes.py", "tests/test_scenario_manual_deletion_records.py",
            "tests/test_scenario_manual_deletion_kinds.py"])
leg("python compile sweep", comp.returncode == 0, comp.stderr[:200])

def last(out: str) -> str:
    """A leg's own closing line, or the reason it printed nothing — never a traceback where a verdict belongs."""
    lines = [l for l in (out or "").strip().splitlines() if l.strip()]
    return lines[-1] if lines else "no stdout"


# 4. The pins' negative controls, measured on this tree.
ctl = run([str(PY), str(HERE / "sc32-controls.py"), str(ROOT)])
leg("controls over the pins", ctl.returncode == 0 and "failed 0" in ctl.stdout,
    last(ctl.stdout) if "failed 0" in (ctl.stdout or "") else last(ctl.stdout) + " | " + last(ctl.stderr))

# 5. The static legs over the new probe lines.
stt = run([NODE, str(HERE / "sc32-e2e-static.cjs"), str(ROOT)])
leg("static e2e checks", stt.returncode == 0 and "failed 0" in stt.stdout, last(stt.stdout))

# 6. Line endings and stray NULs in whatever is still uncommitted.
hyg = run([str(PY), str(HERE / "sc32-bytescan.py"), str(ROOT)])
leg("working-tree hygiene", hyg.returncode == 0, last(hyg.stdout))

# 7. The census, against the base recorded for this unit.
cen = run([str(PY), str(ROOT / "docs/workspace/evidence/sc30-blind-cite-quotations-2026-12-15/scripts/sc30-tree-census.py"), str(ROOT)])
line = cen.stdout.splitlines()[0] if cen.stdout else ""
nums = {m.group(1): int(m.group(2)) for m in re.finditer(r"\b(rows|files|blind) (\d+)", line)} if line else {}
kinds = dict((k, int(v)) for k, v in re.findall(r"'([A-Z-]+)': (\d+)", line))
print("   census line:", line[:200])
fixline = cen.stdout.splitlines()[1] if len(cen.stdout.splitlines()) > 1 else ""
fixnums = {m.group(1): int(m.group(2)) for m in re.finditer(r"\b(rows|blind) (\d+)", fixline)}
leg("census rows and blind", nums.get("rows") == EXPECT["rows"] and nums.get("blind") == EXPECT["blind"],
    f"rows {nums.get('rows')} blind {nums.get('blind')} (expected {EXPECT['rows']}/{EXPECT['blind']})")
leg("census kind table", all(kinds.get(k) == v for k, v in
                            (("AGREE", EXPECT["AGREE"]), ("ANCHOR-AGREE", EXPECT["ANCHOR-AGREE"]),
                             ("GROUP", EXPECT["GROUP"]), ("NO-QUOTE", EXPECT["NO-QUOTE"]),
                             ("NOT-IN-CORPUS", EXPECT["NOT-IN-CORPUS"]))), str(kinds))
leg("fix-log rows unchanged by the entry",
    fixnums.get("rows") == EXPECT["fixlog_rows"] and fixnums.get("blind") == EXPECT["fixlog_blind"], str(fixnums))

# 8. No test was weakened: count removed assertion lines in the diff against the unit's base.
PATTERNS = ("assert ", "def test_", "pytest.raises", "assert.ok", "assert.equal", "assert.deepEqual")


def removed_assertions(text: str) -> list[str]:
    out = []
    for ln in text.splitlines():
        if not ln.startswith("-") or ln.startswith("---"):
            continue
        body = ln[1:].strip()
        if any(p in body for p in PATTERNS) and not body.startswith(("//", "#", "*")):
            out.append(body[:90])
    return out


# Prove the scanner first: three planted removals, one per shape, must all be reported, and an added
# line must not be.
planted = "\n".join([
    "-    assert plan.as_dict()[WIRE_FIELD] == plan.manual_deletions",
    "-def test_the_wire_name_the_client_parses_is_the_name_the_plan_writes() -> None:",
    "-    with pytest.raises(KeyError):",
    "+    assert 1 == 1",
])
found = removed_assertions(planted)
leg("removal scanner detects all three planted removals", len(found) == 3, f"found {len(found)}")
diff = run(["git", "-C", str(ROOT), "diff", "--unified=0", BASE, "--", *paths])
real = removed_assertions(diff.stdout)
print("   removed assertion-shaped lines:", len(real))
for body in real:
    print("     -", body)


def assertions(text: str) -> int:
    return sum(1 for ln in text.splitlines() if any(p in ln for p in PATTERNS)
               and not ln.strip().startswith(("//", "#", "*")))


# A rewritten assertion is not a weakened one, so the gate is per file and directional: the working
# copy of every touched test file has to hold at least as many assertion lines as the base held.
drift = []
for rel in paths:
    if not rel.endswith((".test.ts", ".py")):
        continue
    shown = run(["git", "-C", str(ROOT), "show", f"{BASE}:{rel}"])
    if shown.returncode != 0:
        continue  # a new file has no base to shrink from; its count only ever adds
    before = assertions(shown.stdout)
    after = assertions((ROOT / rel).read_text(encoding="utf-8"))
    if after < before:
        drift.append(f"{rel}: {before} -> {after}")
leg("no touched test file lost assertion lines", not drift, "; ".join(drift))

failed = sum(1 for _n, ok, _x in results if not ok)
print("legs", len(results), "failed", failed)
print("VERDICT:", "FINAL GATES PASS" if not failed else "FINAL GATES RED")
sys.exit(0 if not failed else 1)
