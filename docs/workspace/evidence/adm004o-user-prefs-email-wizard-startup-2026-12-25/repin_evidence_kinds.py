"""Re-pin `register-evidence-kinds.json` so it describes the register this merge ships.

HS-022 (#2821) committed that file as a snapshot of the evidence census, and three booking tests on main
- `test_activity_relationships_booking.py:243`, `test_activity_network_booking.py:201`,
`test_workspace_responsive_booking.py:218` - assert `baseline["rows"] == len(rows())` against the live
register. ADM-004o's ledger row is the 140th row, so all three go red on the merged tree while every
claim they were written to hold stays exactly as HS-022 measured it. That is the intended friction in
their own comment ("Re-pinning a smaller set is a two-line edit justified by the register itself"), and
the two-line edit is what this script makes - no more of the file than the tool's own reading moves.

Nothing here is remembered. The numbers come from parsing `register-run-claims.mjs --check` on this
checkout, the same instrument the tests shell out to, and the write refuses if any other field would
have to change:

  * rows, and kinds.ci, which is `rows` minus the non-CI population the census prints;
  * captured_at and register, which name when and over which checkout the snapshot was taken;
  * kinds.resolvable, kinds["phrase-only"], kinds["dir-only"], phrase_only_specs, relocatable_rows,
    unresolvable, ambiguous, scoped - asserted identical to what the census reports for this tree.

The file's own shape is preserved: 2-space indent, key order, CRLF, no trailing newline (it is written by
`JSON.stringify(..., null, 2)` in JavaScript, and a reformat would make this diff look like a rewrite).

Used by: `py -3 -u repin_evidence_kinds.py` (prints the measured values and the exact delta), then
`--verify` to re-read and re-assert without writing.
Exit: 0 = the snapshot now matches the live census; 1 = a field disagreed and nothing was written.
"""
import json
import re
import subprocess
import sys
import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

REPO = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
TOOL = REPO / "docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs"
BASE = REPO / "docs/qa/tools/v26-help-parity-audit/register-evidence-kinds.json"
LEDGER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"


def measure():
    """The census as the shipped instrument reports it on this checkout."""
    proc = subprocess.run(["node", str(TOOL), "--check"], cwd=str(REPO), capture_output=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise SystemExit("register-run-claims --check exited %d:\n%s" % (proc.returncode, proc.stdout[-800:]))
    out = proc.stdout.replace("\r\n", "\n")
    reg = re.search(r"^register (\d+) rows", out, re.M)
    ev = re.search(r"^evidence (\d+) non-CI rows, (\d+) relocate, (\d+) resolve as written, "
                   r"(\d+) cite a directory, (\d+) phrase-only against a baseline of (\d+), "
                   r"(\d+) unresolvable, (\d+) ambiguous", out, re.M)
    if not (reg and ev):
        raise SystemExit("the census output does not carry the fields this script reads:\n" + out[-900:])
    rows, non_ci = int(reg.group(1)), int(ev.group(1))
    return dict(rows=rows, ci=rows - non_ci, resolvable=int(ev.group(3)), dir_only=int(ev.group(4)),
                phrase_only=int(ev.group(5)), baseline_pin=int(ev.group(6)), relocate=int(ev.group(2)),
                unresolvable=int(ev.group(7)), ambiguous=int(ev.group(8)))


def main() -> int:
    m = measure()
    print("census on this checkout:", json.dumps(m, sort_keys=True))
    for field, zero in (("relocate", m["relocate"]), ("unresolvable", m["unresolvable"]),
                        ("ambiguous", m["ambiguous"])):
        if zero != 0:
            print("REFUSE: the census reports %d %s row(s); this script only re-pins a clean census" % (zero, field))
            return 1

    raw = BASE.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    doc = json.loads(raw.replace("\r\n", "\n"))
    before = json.loads(json.dumps(doc))

    if doc["kinds"]["phrase-only"] != m["phrase_only"]:
        print("REFUSE: %d phrase-only specs are live against a pin of %d - the pinned set itself moved, "
              "which is a different claim than a row count" % (m["phrase_only"], doc["kinds"]["phrase-only"]))
        return 1
    if len(doc["phrase_only_specs"]) != m["baseline_pin"]:
        print("REFUSE: the tool judges a baseline of %d while this file lists %d specs"
              % (m["baseline_pin"], len(doc["phrase_only_specs"])))
        return 1

    doc["rows"] = m["rows"]
    doc["kinds"]["ci"] = m["ci"]
    doc["kinds"]["resolvable"] = m["resolvable"]
    doc["kinds"]["dir-only"] = m["dir_only"]
    doc["register"] = str(LEDGER)
    now = datetime.datetime.now(datetime.timezone.utc)
    doc["captured_at"] = now.strftime("%Y-%m-%dT%H:%M:%S.") + ("%03dZ" % (now.microsecond // 1000))

    for key in ("phrase_only_specs", "relocatable_rows", "unresolvable", "ambiguous", "scoped"):
        if doc[key] != before[key]:
            print("REFUSE: %s would have to change and this script does not touch it" % key)
            return 1
    if doc["kinds"]["phrase-only"] != before["kinds"]["phrase-only"]:
        print("REFUSE: the phrase-only kind count moved")
        return 1

    moved = ["%s %s -> %s" % (k, before[k], doc[k]) for k in ("rows", "register", "captured_at")
             if before[k] != doc[k]]
    moved += ["kinds.%s %s -> %s" % (k, before["kinds"][k], doc["kinds"][k])
              for k in ("ci", "resolvable", "dir-only") if before["kinds"][k] != doc["kinds"][k]]
    print("delta: " + "; ".join(moved))

    if "--verify" in sys.argv:
        print("--verify: nothing written; the measured census is what a write would pin")
        return 0

    text = json.dumps(doc, indent=2, ensure_ascii=False)
    BASE.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    back = json.loads(BASE.read_bytes().decode("utf-8").replace("\r\n", "\n"))
    if back["rows"] != m["rows"] or back["kinds"] != doc["kinds"]:
        print("SELFTEST the write did not survive the read-back")
        return 1
    if len(text) != len(raw) - 1:
        print("note: file length %d was %d (rows 139 -> %d changes one digit count)" % (len(text), len(raw), m["rows"]))
    print("RE-PINNED register-evidence-kinds.json to %d rows over %s (crlf=%s)" % (m["rows"], LEDGER.name, crlf))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
