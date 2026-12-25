"""ADM-004o: print the figures this unit is about to book, out of the artifact, so they are copied and not remembered.

This began as a copy of ADM-004n's instrument and carried that unit whole: its scratch directory, its harness, three
`paintsAfterSave`-shaped fields that ADM-004o's report has never had, and a closing `assert strong` that demanded two
surviving artifacts on one product triple with different tallies. That demand was ADM-004n's own invariant-2 witness;
this unit cannot produce it, because the only two artifacts it will ever hold sit on different products - run
51686401799 served the head before the live-sync fix and the next run serves the head after it. Borrowing the old
unit's witness for a rule is legitimate (the rule is stated in the header and proved where it was proved), printing a
verdict this script did not reach is not. So the pair census below reports what it finds and says plainly when the
pair does not exist, and the instrument's job is narrowed to what ADM-004o actually needs before a number goes into a
register row, a matrix row or a PR body.

For every `witness*.json` here it prints the head the walk served and whether the bundle was rebuilt at that head, the
source blobs that head carried for the files this unit's claims rest on, the per-scenario figures the rows quote, and
the report-level write counters that prove the negative claims (no preference route written, no register field on the
wire, one activity create). Refusals, so a green printout means something: an artifact whose scenario ids are not the
harness's six, a leg whose status is neither pass nor a backfilled non-completion, a write counter that contradicts the
scenario that asserts it, and a head git cannot resolve are all named rather than averaged away.

Used by: `py -3 read_marks.py` in D:/Temp/adm004o after `fetch_ci.py` has landed a `witness_ci<run>.json`.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
SRC = Path("D:/Temp/adm004o")
STEM = "adm004o-user-prefs-email-wizard-startup-v26"
HARN = f"apps/web/e2e/{STEM}.mjs"
# The claims this unit books live in these files, so a pair of artifacts can only be called "the same product" when
# all four blobs agree.
BLOBS = [
    "apps/web/src/workspace-desktop-shell.ts",
    "apps/web/src/workspace-dialogs.ts",
    "apps/web/src/workspace-user-preferences.ts",
    HARN,
]
SCENARIO_IDS = ["01", "02", "03", "04", "05", "06"]
# Report-level counters the rows quote. Each one is a negative claim's witness, so an unexpected value is a finding.
# The three the scenarios assert rather than the report (wireMarkerHits, registerCarryingWrites, registerKeys) are
# deliberately absent here: requiring them at report level would let a missing field satisfy an `== 0` check.
COUNTERS = ["prefWrites", "prefReads", "otherWrites", "sessionWrites", "screenshots", "exceptions", "consoleErrors",
            "apiRequests", "apiFailures"]
MANDATORY = ["prefWrites", "otherWrites", "sessionWrites", "screenshots", "exceptions", "consoleErrors", "apiFailures"]
NOT_COMPLETED = "did not complete"


def blob(ref: str, rel: str) -> str:
    out = subprocess.run(["git", "rev-parse", f"{ref}:{rel}"], cwd=REPO, capture_output=True, text=True)
    return out.stdout.strip()[:9] if out.returncode == 0 else "UNRESOLVED"


def harness_pref_paths(ref: str) -> list[str]:
    """The routes the walk itself declares off-limits, read out of the harness it ran.

    Restating them here would let the instrument and the harness drift: the walk could stop watching one path
    while this census still claimed the negative on its behalf.
    """
    text = subprocess.run(["git", "show", f"{ref}:{HARN}"], cwd=REPO, capture_output=True, text=True).stdout
    block = re.search(r"const PREF_PATHS = \[([^\]]*)\]", text)
    assert block, f"{ref[:9]} carries no PREF_PATHS literal in {HARN}"
    project = re.search(r'const PROJECT = "([^"]+)"', text)
    assert project, f"{ref[:9]} carries no PROJECT literal in {HARN}"
    paths = re.findall(r"`([^`]+)`", block.group(1))
    out = [p.replace("${PROJECT}", project.group(1)) for p in paths]
    assert len(out) == 2, out
    return out


def length(value):
    return len(value) if isinstance(value, list) else value


def paths_on_wire(art: dict) -> list[str]:
    """Every write path the walk recorded, so 'no preference route was written' is checked and not assumed."""
    out = []
    for entry in art.get("otherWrites", []) + art.get("prefWrites", []) + art.get("sessionWrites", []):
        url = (entry or {}).get("url", "")
        path = url.split("?", 1)[0].split("://", 1)[-1].split("/", 1)[-1]
        method = (entry or {}).get("method", "?")
        if method in ("POST", "PUT", "PATCH", "DELETE"):
            out.append(f"{method} /{path}")
    return sorted(set(out))


def describe(art: dict) -> dict:
    scen = {s.get("id"): s for s in art.get("scenarios", [])}
    assert sorted(scen) == SCENARIO_IDS, f"the artifact carries {sorted(scen)}, not the harness's {SCENARIO_IDS}"
    legs = {}
    for sid in SCENARIO_IDS:
        s = scen[sid]
        status = s.get("status")
        name = s.get("name") or ""
        # The harness records "pass", or "failed" either from an assertion inside a leg or from the backfilled
        # "NN did not complete" rows the finally block writes for legs a throw skipped.
        assert status in ("pass", "failed") or NOT_COMPLETED in name, (sid, status, name[:120])
        legs[sid] = {
            "status": status,
            "name": name[:58],
            "keys": sorted(k for k in s if k not in ("id", "name", "at", "status")),
        }
    counters = {c: length(art.get(c)) for c in COUNTERS if c in art}
    missing = [c for c in MANDATORY if c not in art]
    assert not missing, f"the artifact carries no {missing} field, so a zero check on it would be vacuous"
    return {
        "head": art["gitHead"], "rebuilt": art["gitHead"] == art["testedCodeSha"],
        "status": art["status"], "passed": art["passed"], "failed": art["failed"],
        "legs": legs, "counters": counters,
        "blobs": {b: blob(art["gitHead"], b) for b in BLOBS},
        "prefPaths": harness_pref_paths(art["gitHead"]),
        "writes": paths_on_wire(art),
    }


def main() -> int:
    artifacts = sorted(SRC.glob("witness*.json"))
    assert artifacts, "no witness artifact in the scratch directory yet"
    parsed = {}
    for path in artifacts:
        art = json.loads(path.read_text(encoding="utf-8"))
        parsed[path.name] = describe(art)
        r = parsed[path.name]
        print(f"\n{path.name}: head {r['head'][:9]} rebuilt-at-head {r['rebuilt']}  {r['status']} "
              f"{r['passed']}+{r['failed']} of {len(SCENARIO_IDS)}")
        print(f"  counters: {json.dumps(r['counters'], sort_keys=True)}")
        print(f"  writes on the wire: {', '.join(r['writes']) if r['writes'] else 'none'}")
        for sid, leg in r["legs"].items():
            print(f"  {sid} {str(leg['status']):<7} {leg['name']}")
            print(f"     fields: {', '.join(leg['keys'])}")
        print(f"  product blobs: " + "  ".join(f"{k.split('/')[-1]}={v}" for k, v in r["blobs"].items()))

    # The pair census, reported rather than demanded.
    groups: dict[tuple, list[str]] = {}
    for name, r in parsed.items():
        if "UNRESOLVED" not in r["blobs"].values():
            groups.setdefault(tuple(r["blobs"].values()), []).append(name)
    for blobs, names in groups.items():
        tallies = {(parsed[n]["passed"], parsed[n]["failed"], json.dumps(parsed[n]["counters"], sort_keys=True)) for n in names}
        print(f"\nblob set {' '.join(blobs)}: {len(names)} artifact(s) ({', '.join(names)}) over {len(tallies)} distinct result set(s)")
        if len(names) > 1 and len(tallies) == 1:
            print("  one generation printed twice, not two passes")
        elif len(names) > 1:
            for n in names:
                print(f"  {n}: {parsed[n]['passed']}+{parsed[n]['failed']} {json.dumps(parsed[n]['counters'], sort_keys=True)[:160]}")
    if len(groups) == len(parsed) and len(parsed) > 1:
        print("\npair census: every artifact here sits on its own product blob set, so this unit cannot witness "
              "'same product, moving tally' between them; the header rule is carried from ADM-004n's record, where "
              "that pair exists, and is asserted here rather than re-proved.")

    # The figure the register row books: six legs, all passing, and the three negative counters that make the row's
    # claims about the wire.
    for name, r in parsed.items():
        if r["status"] != "passed":
            print(f"\n{name}: not green ({r['status']} {r['passed']}+{r['failed']}); nothing bookable from it")
            continue
        assert r["passed"] == len(SCENARIO_IDS) and r["failed"] == 0, (r["passed"], r["failed"])
        assert all(leg["status"] == "pass" for leg in r["legs"].values()), name
        assert r["counters"]["prefWrites"] == 0, f"a preference route was written: {r['counters']}"
        assert r["counters"]["exceptions"] == 0 and r["counters"]["consoleErrors"] == 0, name
        assert r["counters"]["apiFailures"] == 0, name
        hits = [w for w in r["writes"] if any(path in w for path in r["prefPaths"])]
        assert not hits, f"a route the harness declares off-limits was written: {hits}"
        print(f"\n{name}: bookable - {r['passed']} legs green, no preference route written, no marker on the wire, "
              f"head {r['head'][:9]}")
    print("\nMARKS-CENSUS ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
