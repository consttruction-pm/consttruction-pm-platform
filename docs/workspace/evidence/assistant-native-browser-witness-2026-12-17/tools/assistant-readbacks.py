#!/usr/bin/env python3
"""Assembles the acceptance readback table for one witness round from the logs the round wrote.

Every row is a measurement lifted out of the round's own output, never a restatement of what the driver was
supposed to do: the counts come from the npm logs, the verdicts from the console lines the wrapper printed, and
the plant rows from the ledgers themselves. A missing instrument is reported as MISSING rather than skipped, so
a round that never reached a check cannot read as a round that passed it.

Usage: py -3.13 tools/assistant-readbacks.py <round>   (run from the evidence bundle directory)
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROUND = sys.argv[1] if len(sys.argv) > 1 else "6"
BUNDLE = pathlib.Path(__file__).resolve().parents[1]
# bundle <- evidence <- workspace <- docs <- repo
REPO = BUNDLE.parents[3]
LOGS = REPO / "logs"


def text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf8", errors="replace") if path.exists() else ""


def console() -> str:
    return text(LOGS / f"assistant-trio-H{ROUND}-console.log")


def grep(line: str, pattern: str) -> str:
    found = re.search(pattern, line)
    return found.group(1) if found else "MISSING"


console_text = console()
legs = {}
for match in re.finditer(r"^leg=(\S+) exit=(\d+) (.*)$", console_text, re.M):
    legs[match.group(1)] = {"exit": match.group(2), "rest": match.group(3).strip()}

rows: list[tuple[str, str, str]] = []

web = text(LOGS / f"webtest-H{ROUND}.log")
counts = re.findall(r"ℹ (tests|pass|fail) (\d+)", web)
runner_blocks = re.findall(r"ℹ tests (\d+)\nℹ suites \d+\nℹ pass (\d+)\nℹ fail (\d+)", web)
rows.append((
    "`npm test` in `apps/web`",
    f"{' + '.join(f'{p} pass / {f} fail of {t}' for t, p, f in runner_blocks) if runner_blocks else 'MISSING'}; "
    f"leg exit {legs.get('webtest', {}).get('exit', 'MISSING')}",
    f"logs/webtest-H{ROUND}.log",
))

landed = []
for label in ("enabled", "fallback", "plant", "plant-fallback"):
    leg = legs.get(label)
    if not leg:
        landed.append(f"{label}=MISSING")
        continue
    verdict = grep(leg["rest"], r"WITNESS_VERDICT=([A-Z_]+)")
    landed.append(f"{label}: exit {leg['exit']}, {verdict}")
rows.append(("four witness legs land", " | ".join(landed), f"logs/assistant-trio-H{ROUND}-console.log"))

plant_rows = []
for label in ("plant", "plant-fallback"):
    path = BUNDLE / f"verdict-{label}.json"
    if not path.exists():
        plant_rows.append(f"{label}=MISSING")
        continue
    d = json.loads(path.read_text(encoding="utf8"))
    armed = (d.get("planted") or "").split(",")
    cov = d.get("plant_measurement") or {}
    # The markdown ledger's own bullet is what a reviewer reads, so the row status is lifted from there rather
    # than inferred from the JSON counters.
    ledger = text(BUNDLE / f"assistant-native-{label}.md")
    statuses = dict(re.findall(r"^- (\S+) (PASS|FAIL) -", ledger, re.M))
    rows_seen = [f"{name}:{statuses.get(name, 'MISSING')}" for name in armed]
    plant_rows.append(
        f"{label}: armed={','.join(armed)} fired={','.join(d.get('planted_fired') or [])} "
        f"unreached={','.join(d.get('planted_unreached') or []) or 'none'} "
        f"coverage={d.get('plant_coverage')} measurement={cov.get('coverage', 'MISSING')} "
        f"per_row={','.join(cov.get('per_row') or [])} ledger_rows={','.join(rows_seen) or 'MISSING'} "
        f"leg={d.get('verdict')} rows_pass={d.get('scenarios_pass')} rows_fail={d.get('scenarios_fail')}"
    )
rows.append(("plant coverage, by row", " | ".join(plant_rows), f"verdict-plant-H{ROUND} ledgers"))

attribution = []
for line in console_text.splitlines():
    if line.startswith("plant_proof="):
        attribution.append(line)
rows.append(("attribution of every plant-leg red", " | ".join(attribution) or "MISSING",
             f"logs/assistant-trio-H{ROUND}-console.log"))

contract = text(LOGS / f"witness-contract-H{ROUND}.log")
contract_blocks = re.findall(r"ℹ tests (\d+)\nℹ suites \d+\nℹ pass (\d+)\nℹ fail (\d+)", contract)
named = [name for name in (
    "a plant armed without a pending slot is refused",
    "a plant measures a red condition instead of claiming one",
    "the driver defers every forced red to the end of its own row",
    "a plant-leg red is only a finding when the clean leg cannot explain it",
    "coverage of a deferred plant counts rows, not measurement records",
    "the leg readback shares these rules instead of restating them",
) if f"✔ {name}" in contract or name in contract]
rows.append((
    "contract mutants fire",
    f"{contract_blocks[0][1] + ' pass / ' + contract_blocks[0][2] + ' fail of ' + contract_blocks[0][0] if contract_blocks else 'MISSING'}; "
    f"{len(named)}/6 plant-control tests present: " + "; ".join(named),
    f"logs/witness-contract-H{ROUND}.log",
))

leak = text(BUNDLE / "logs" / f"plant-readback-control-H{ROUND}.log")
rcs = re.findall(r"^(PLANT_[A-Z_]+ .*|rc=\d+)$", leak, re.M)
rows.append(("readback negative controls", " | ".join(rcs) or "MISSING",
             f"logs/plant-readback-control-H{ROUND}.log"))

reconcile = []
for label, clean in (("plant", "enabled"), ("plant-fallback", "fallback")):
    ppath, cpath = BUNDLE / f"verdict-{label}.json", BUNDLE / f"verdict-{clean}.json"
    if not ppath.exists() or not cpath.exists():
        reconcile.append(f"{label}=MISSING")
        continue
    p = json.loads(ppath.read_text(encoding="utf8"))
    c = json.loads(cpath.read_text(encoding="utf8"))
    plant_reds = set(p.get("red_rows") or [])
    clean_reds = set(c.get("red_rows") or [])
    fired = set(p.get("planted_fired") or [])
    reconcile.append(
        f"{label} vs {clean}: reds={sorted(plant_reds)} clean_reds={sorted(clean_reds) or 'none'} "
        f"only_in_plant={sorted(plant_reds - clean_reds)} unexplained={sorted((plant_reds - clean_reds) - fired)}"
    )
rows.append(("red_rows reconciles clean vs planted", " | ".join(reconcile), f"verdict-*.json H{ROUND}"))

fails = [name for name, detail, _ in rows if "MISSING" in detail]
out = [
    f"# Acceptance readbacks - round H{ROUND}",
    "",
    f"head `{subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}`",
    f"assembled by `tools/assistant-readbacks.py {ROUND}` from the round's own logs, "
    f"at {subprocess.run(['date', '-u', '+%FT%TZ'], capture_output=True, text=True).stdout.strip()}",
    "",
    "| condition | measured | source |",
    "| --- | --- | --- |",
]
for name, detail, source in rows:
    out.append(f"| {name} | {detail} | {source} |")
out += ["", f"missing_instruments={len(fails)}" + (f" -> {', '.join(fails)}" if fails else "")]

target = BUNDLE / f"assistant-readbacks-H{ROUND}.md"
target.write_text("\n".join(out) + "\n", encoding="utf8")
print("\n".join(out))
sys.exit(1 if fails else 0)
