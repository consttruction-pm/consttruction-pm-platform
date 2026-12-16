#!/usr/bin/env python3
"""Verify every Help v26 citation this unit's evidence makes, against the committed corpus text.

The corpus is `docs/reference/help/engineering-v26/pages.txt`. Its line numbering is grep-compatible —
split on `\n` only — because the file contains 815 control breaks that `str.splitlines()` treats as line
ends and every hit moves by 400+ lines. That mistake is why this script exists and why it states the rule.

For each (cited range, phrase) pair it prints the range and the phrase and says whether the corpus text
in that range contains the phrase, so a reader can check the quote's place instead of trusting a number. Phrases may wrap: the corpus breaks
"Possible values are Y and N." across 23044-23045 for <APIApplication> while putting it whole on 23093 for
<VisibleInMenu>, so a match is allowed to span the joined range. One planted control per run proves the
check can fail: a phrase the corpus does not contain in that range, and a correct phrase moved to a wrong
range. A run with no control firing is not evidence of anything.

Usage: py -3 tools003-help-citations-verify.py [--repo <path>]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

CORPUS = "docs/reference/help/engineering-v26/pages.txt"

# (label, first line, last line, phrase). Ranges are inclusive and 1-based, matching grep -n output.
CITES = [
    ("chapter title", 22973, 22973, "Launching External Applications"),
    ("how to open", 22975, 22975, "Open external applications from the Tools menu"),
    ("config file", 22980, 22980, "backup copy of the Primavera.Config.xml file"),
    ("unique name", 22999, 22999, "Each node must have a unique name"),
    ("<Menu_Name>", 23042, 23042, "Required. The text to be shown in the Tools menu"),
    ("<APIApplication>", 23043, 23045, "Possible values are Y"),
    ("<APIApplication> required", 23043, 23045, "Required. Specifies whether to invoke the P6 Integration"),
    ("<Application>", 23046, 23047, "Required. The path and name of the .exe file to be opened"),
    ("<EnableIfNoProjects>", 23048, 23049, "in the tools menu even if there are no projects open"),
    ("<Parameters> optional", 23064, 23065, "Optional. Specifies any parameters to be passed to the application"),
    ("<VisibleInMenu> tag", 23092, 23092, "<VisibleInMenu>"),
    ("<VisibleInMenu> sentence", 23092, 23093, "Possible values are Y and N."),
    ("<Working_Dir>", 23094, 23096, "Required. The working directory of the application to be called"),
    ("open-project rule", 23089, 23091, "the menu item will be disabled on the Tools menu"),
    ("open-project tokens", 23089, 23091, "$PROJECT_CODES or $PROJECT_IDS parameters"),
    ("semicolon separator", 23101, 23101, "you must use a semicolon as the separator"),
    ("global box", 26202, 26202, "Administer Global External Applications option"),
    ("global box words", 26203, 26204, "create, modify, and remove entries in the list of global external applications"),
    ("project box", 26415, 26415, "Administer Project External Applications option"),
    ("project box words", 26416, 26417, "modify entries in the External Applications feature"),
]

# (label, first, last, phrase, expected_found). The last case is a positive control: the same phrase the
# negative control fails on must pass at its real range, or a run that reports "no problems" only proves
# the checker never finds anything.
CONTROLS = [
    ("control:absent", 23044, 23044, "Possible values are Y and N. Everything else is refused", False),
    ("control:misplaced", 23092, 23092, "the menu item will be disabled on the Tools menu", False),
    ("control:correct_range_still_found", 23089, 23091, "the menu item will be disabled on the Tools menu", True),
]


def load_lines(repo: Path) -> list[str]:
    raw = (repo / CORPUS).read_bytes().decode("utf-8", "surrogateescape")
    return raw.split("\n")


def find(lines: list[str], first: int, last: int, phrase: str) -> bool:
    """True when the inclusive corpus range, joined, contains the phrase.

    Joining is what makes a wrapped sentence checkable: the corpus breaks
    "Possible values are Y and N." across two lines, so the phrase has to be looked for in the range's
    text rather than on one line. Nothing is reported as a "found line" for the same reason — with a
    joined window the line the phrase starts on would be an approximation dressed as a fact.
    """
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
            print(f"MISSING {label}: range={first}-{last} phrase={phrase[:70]!r}")
        else:
            print(f"OK {label}: cited={first}-{last} phrase={phrase[:70]!r}")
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
