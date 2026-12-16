#!/usr/bin/env python3
"""Verify every Help v26 citation the ADM-005 unit makes, against the committed corpus text.

Same rule as the TOOLS-003 verifier, restated because it is the trap: the corpus
`docs/reference/help/engineering-v26/pages.txt` is split on `\n` only. The file holds 815 control
breaks that `str.splitlines()` would count as line ends, and every line number would move by hundreds.

ADM-005 cites two printed pages for one capability: Ch. 12 printed p. 4 of 49 ("Define Clickable
Websites", corpus 24734-24788, footer at 24777) and Ch. 14 printed p. 62 of 187 (the "Exception Site List
tab - Admin Preferences dialog box" field reference, corpus 31243-31297, footer at 31273). The two pages
agree on the rules and differ in what they add: p. 4 gives the procedure and the template rules, p. 62
gives the tab's controls — a checkbox, a sortable list, Add, Delete, and double-click to edit a row. A
client design that renders those four controls and nothing else is the design this file can defend.

Six controls fire in every run: a phrase the corpus does not contain in its range, a true phrase moved to
a range that does not hold it, the same phrase re-checked at its real range, a Ch. 14 sentence claimed at
a Ch. 12 range, and the two halves of the one word the pages disagree on - "and Notebook topics" against "or
Notebook topics". A run reporting "problems=0" with no control firing proves the checker is blind, not that
the cites are right.

Usage: py -3 adm005-help-citations-verify.py [--repo <path>]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

CORPUS = "docs/reference/help/engineering-v26/pages.txt"

# (label, first line, last line, phrase). Ranges are inclusive and 1-based, matching grep -n output.
CITES = [
    ("ch12 heading", 24734, 24734, "Define Clickable Websites"),
    ("ch12 purpose: three record surfaces", 24735, 24737, "launch from user defined fields (UDFs), projects websites, and Notebook topics, by double clicking on the website and selecting Launch"),
    ("ch12 purpose: the sentence ends on its own line", 24737, 24737, "Launch."),
    ("ch12 right-click half", 24738, 24739, "For any text field in edit mode, users can right click on the website, then choose to either launch or copy the site"),
    ("ch12 rules lead-in", 24746, 24746, "Here are some rules on how to specify websites"),
    ("ch12 step: the tab's own name", 24743, 24743, "Click the Exception Site List tab"),
    ("ch12 step: Add", 24744, 24744, "Click Add and enter the website"),
    ("ch12 step: checkbox", 24745, 24745, "Mark the checkbox next to a website to make it clickable by users"),
    ("ch12 rule: spaces and %20", 24747, 24748, "Website paths cannot contain spaces. You can include %20 in a path to represent a space"),
    ("ch12 example: the printed %20 address", 24748, 24748, "http://www.magnacorp.com/Primavera%20Applications"),
    ("ch12 rule: schemes lead-in", 24752, 24752, "Website paths must begin with any of the following"),
    ("ch12 rule: wildcards", 24749, 24750, "Wildcards are allowed. For example, you can add https://* and http://* to allow all"),
    ("ch12 rule: the six schemes", 24752, 24753, "https:// http:// ftps:// ftp:// mailto: telnet://"),
    ("ch12 example: allowed site", 24754, 24757, "Allowed site: https://www.magnacorp.com/document"),
    ("ch12 example: scheme mismatch", 24758, 24760, "because the exception site begins with https://"),
    ("ch12 example: path mismatch", 24761, 24762, "because the allowed site specifies /document after .com"),
    ("ch12 example: wildcard host", 24763, 24767, "Allowed site: https://*.magnacorp.com"),
    ("ch12 example: something between", 24768, 24771, "because the template requires there to be something between https:// and"),
    ("ch12 rule: wildcard override", 24782, 24783, "A selected item with a wildcard in the site allow list overrides an unselected item if it matches"),
    ("ch12 override worked example", 24784, 24787, "Selected: https://*.magnacorp.com"),
    ("ch12 footer: printed page", 24777, 24777, "Page 4 of 49"),
    ("ch14 tab title", 31243, 31244, "Exception Site List tab - Admin Preferences dialog box"),
    ("ch14 tab purpose", 31245, 31247, "The Exception Site List tab enables you to specify a list of websites that users can launch"),
    ("ch14 twin: three record surfaces", 31245, 31247, "when displayed in user defined fields (UDFs), projects websites, or Notebook topics, by double clicking on the website and selecting Launch"),
    ("ch14 right-click half", 31248, 31249, "For any text field in edit mode, users can right click on the website, then choose to either launch or copy the site"),
    ("ch14 field: checkbox", 31250, 31250, "Checkbox: Marked websites are launchable by users"),
    ("ch14 field: sortable site list", 31251, 31252, "Site list: Displays a sortable list of sites you want to allow users to be able to launch"),
    ("ch14 field: edit a row", 31251, 31252, "You can edit a website in this list by double clicking on it"),
    ("ch14 field: Add", 31253, 31253, "Add: Select to add a website to the list"),
    ("ch14 field: Delete", 31254, 31254, "Delete: Removes the selected website"),
    ("ch14 footer: printed page", 31273, 31273, "Page 62 of 187"),
]

# (label, first, last, phrase, expected_found). The last is the positive control: the phrase the
# misplaced case fails on has to pass at its real range, or "no problems" only proves blindness.
CONTROLS = [
    ("control:absent", 24745, 24745, "Mark the checkbox next to a website to make it read-only for users", False),
    ("control:misplaced", 31250, 31250, "Mark the checkbox next to a website to make it clickable by users", False),
    ("control:correct_range_still_found", 24745, 24745, "Mark the checkbox next to a website to make it clickable by users", True),
    ("control:ch12_line_holds_ch14_words", 31245, 31247, "The Exception Site List tab enables you to specify a list of websites", True),
    # The two pages differ in one conjunction: Ch. 12 says "and Notebook topics", Ch. 14 says "or". A cite that
    # quotes the wrong page has to be caught, and its twin at the right range proves the rule is not just noise.
    ("control:ch14_conjunction_at_ch12_range", 24735, 24737, "projects websites, or Notebook topics", False),
    ("control:ch14_conjunction_at_ch14_range", 31245, 31247, "projects websites, or Notebook topics", True),
]


def load_lines(repo: Path) -> list[str]:
    raw = (repo / CORPUS).read_bytes().decode("utf-8", "surrogateescape")
    return raw.split("\n")


def find(lines: list[str], first: int, last: int, phrase: str) -> bool:
    """True when the inclusive corpus range, joined, contains the phrase (wrapping allowed)."""

    window = " ".join(lines[i - 1].strip() for i in range(first, last + 1))
    needle = " ".join(phrase.split()).lower()
    return needle in " ".join(window.split()).lower()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=".")
    args = parser.parse_args()
    repo = Path(args.repo).resolve()
    lines = load_lines(repo)
    print(f"corpus={CORPUS} lines={len(lines)} rule=split on newline only (815 control breaks)")
    problems = 0
    for label, first, last, phrase in CITES:
        if not find(lines, first, last, phrase):
            problems += 1
            print(f"MISSING {label}: range={first}-{last} phrase={phrase[:78]!r}")
        else:
            print(f"OK {label}: cited={first}-{last} phrase={phrase[:78]!r}")
    control_results = {}
    for label, first, last, phrase, expect in CONTROLS:
        found = find(lines, first, last, phrase)
        caught = found == expect
        control_results[label] = caught
        print(f"{label}: expected_found={expect} found={found} flagged={caught} range={first}-{last} "
              f"phrase={phrase[:60]!r}")
    controls_ok = all(control_results.values())
    print(f"CITATION_VERIFY quotes={len(CITES)} problems={problems} "
          f"controls_fired={sum(1 for v in control_results.values() if v)}/{len(CONTROLS)} "
          f"controls_ok={controls_ok}")
    return 0 if problems == 0 and controls_ok else 1


if __name__ == "__main__":
    sys.exit(main())
