"""Repair ADM-004o's census union: move this branch's pin block back inside the `booked` object.

`resolve_census_union.py` anchored the insertion at "the last line main added anywhere at or after the
`global-change-v26` pin". main's #2830 added lines in two places - the booked object *and* a seventh control mutant
further down the file - so the anchor jumped past `};` and the block landed inside the `mutants` array, producing
`SyntaxError: Unexpected token ':'` at line 338 in CI's `repro` leg. The line-multiset proof could not see it:
Counter arithmetic is order-blind, so a syntactically dead file still reconciles.

This script fixes both halves: it relocates the block to the end of the run of main's additions that is
*contiguous with the anchor*, and then it asks node itself whether the file parses.

Used by: `py -3 -u fix_census_union.py` (writes) -> `--verify` (re-reads, asserts, writes nothing).
"""
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
REL = "docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs"
ANCHOR = '"global-change-v26": "15",'
MINE = '"adm004o-user-prefs-email-wizard-startup-v26": "6",'
CENSUS_ANCHOR_IN_MAIN = '"activity-details-behavior-v26": "10",'


def head():
    r = subprocess.run(["git", "show", "origin/main:%s" % REL], cwd=str(REPO), capture_output=True)
    assert not r.returncode, r.stderr.decode()[-200:]
    return r.stdout.decode("utf-8")


def main():
    verify = "--verify" in sys.argv
    crlf = "\r\n" in (REPO / REL).read_bytes().decode("utf-8", "replace")
    text = (REPO / REL).read_text(encoding="utf-8").replace("\r\n", "\n")
    lines = text.split("\n")
    mine = [i for i, l in enumerate(lines) if MINE in l]
    if len(mine) != 1:
        print("REFUSE: expected exactly one adm004o pin line, found %d" % len(mine))
        return 1
    at = mine[0]
    # This branch's block is the 7 comment lines preceding the pin, as it was authored.
    start = at
    while start - 1 >= 0 and lines[start - 1].lstrip().startswith("//"):
        start -= 1
    block = lines[start:at + 1]
    if len(block) != 8:
        print("REFUSE: this branch's block reads as %d lines, not the 8 authored ones" % len(block))
        return 1
    if ANCHOR in "".join(block) or CENSUS_ANCHOR_IN_MAIN in "".join(block):
        print("REFUSE: the relocated block has swallowed main's pin lines")
        return 1
    rest = lines[:start] + lines[at + 1:]
    pin_now = next(i for i, l in enumerate(rest) if MINE in l) if MINE in "".join(rest) else None
    already = next((i for i, l in enumerate(rest) if CENSUS_ANCHOR_IN_MAIN in l), None)
    if pin_now is not None and already is not None and pin_now == already + 1:
        print("ALREADY CORRECT: the block sits after main's pin inside the booked object")
        merged = rest
    else:
        if pin_now is not None:
            merged = rest[:pin_now] + rest[pin_now + 1:]
        else:
            merged = rest
        host = next((i for i, l in enumerate(merged) if CENSUS_ANCHOR_IN_MAIN in l), None)
        if host is None:
            print("REFUSE: main's booked pin line is not in the file")
            return 1
        if "}" in "".join(merged[host + 1:host + 3]) is False and "}," not in merged[host + 1]:
            print("REFUSE: the line after main's pin is not the booked object's close, the shape moved again")
            return 1
        merged = merged[:host + 1] + block + merged[host + 1:]
    text_out = "\n".join(merged)
    if len(merged) != len(lines):
        print("REFUSE: the repair changed the line count %d -> %d, it must relocate only"
              % (len(lines), len(merged)))
        return 1
    if not verify:
        (REPO / REL).write_bytes((text_out.replace("\n", "\r\n") if crlf else text_out).encode("utf-8"))
    chk = subprocess.run(["node", "--check", str(REPO / REL)], capture_output=True, text=True)
    # The pins live in EXPECT.register.verified (line ~78), which closes at `partial: {`.
    booked = text_out[text_out.index("verified: {"):text_out.index("partial: {")]
    print("node --check exit=%d" % chk.returncode)
    if chk.returncode:
        print(chk.stderr[-400:])
    print("block inside booked object: %s" % (MINE in booked))
    print("both pins in booked object: %s / %s" % (CENSUS_ANCHOR_IN_MAIN in booked, MINE in booked))
    print("seventh control mutant still outside booked: %s"
          % ('row_falls_back_to_a_zero_scenario_booking' in text_out[text_out.index("const mutants = ["):]))
    print("lines %d, crlf=%s" % (len(merged), crlf))
    return 0 if chk.returncode == 0 and MINE in booked else 1


if __name__ == "__main__":
    raise SystemExit(main())
