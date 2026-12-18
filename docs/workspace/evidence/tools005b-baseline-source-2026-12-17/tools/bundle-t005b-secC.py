# -*- coding: utf-8 -*-
r"""Bundle Section C's evidence: register the gate logs (with supersession notes on the two red legs) and
copy the instruments that produced them into the bundle.

Refuses if a destination file already exists with different bytes, so a re-run cannot quietly overwrite a
registered witness.
"""

import pathlib
import shutil
import sys

bundle = pathlib.Path("docs/workspace/evidence/tools005b-baseline-source-2026-12-17")
gates = bundle / "gates"
tools = bundle / "tools"
gates.mkdir(parents=True, exist_ok=True)
tools.mkdir(parents=True, exist_ok=True)

SUPERSEDED = {
    "t005b-secC-route.txt": (
        "SUPERSEDED by t005b-secC-route2.txt. 6 red: the new tests assigned the summary slot under role "
        "PRIMARY, and P6BaselineRoleAssignment.validate refuses CURRENT_PROJECT there with "
        "BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED. That is the product correct — Tools > Summarize reads "
        "the PROJECT slot (p6_baseline_assignment.py:54) — so the tests were fixed, not the claim."
    ),
    "t005b-secC-route2.txt": (
        "SUPERSEDED by t005b-secC-route3.txt. 1 red: the shared-connection fixture re-saved the WBS tree "
        "and the repository answered REVISION_CONFLICT, which is the CAS guard working. Harness-only fix "
        "(seed only the database the fixture created); product untouched."
    ),
    "t005b-secC-families.txt": (
        "Green leg; the 4 skips are attributed by t005b-secC-skips.txt."
    ),
    "t005b-secC-skips.txt": (
        "-rs pass over the same selection: all 4 skips are CONSTRUCTION_PM_POSTGRES_DSN unset (ports "
        "closed on this host), graded by the postgres CI job."
    ),
    "t005b-secC-route3.txt": "GREEN leg for the route family: 49 passed, 0 failed, 0 skipped.",
    "t005b-secC-composition.txt": (
        "GREEN leg for the composition call sites that the new kwarg touches: 50 passed, 0 skipped."
    ),
    "t005b-pr-create.txt": "Section A: PR #2523 creation, registered with this unit's Section C commit.",
    "t005b-push.txt": "Section A: the first push of this branch, registered with this unit's Section C commit.",
}

for name, note in SUPERSEDED.items():
    # The two Section-A legs were captured to the repo-root gates/ directory before the bundle existed;
    # the Section C legs are under e2e-tmp/gates/.
    src = pathlib.Path("e2e-tmp") / "gates" / name
    if not src.exists():
        src = pathlib.Path("gates") / name
    if not src.exists():
        print(f"REFUSED: missing log {name}")
        sys.exit(1)
    body = src.read_text(encoding="utf-8", errors="replace")
    header = f"# {note}\n\n"
    text = body if body.startswith("# ") else header + body
    dst = gates / name
    rendered = text.replace("\n", "\r\n").encode("utf-8")
    if dst.exists() and dst.read_bytes() != rendered:
        print(f"REFUSED: {dst} exists with different bytes")
        sys.exit(1)
    dst.write_bytes(rendered)
    print("registered", dst)

for name in (
    "patch-t005b-secC-fixture.py",
    "patch-t005b-secC-tests.py",
    "probe-t005b-secC-fixture.py",
):
    src = pathlib.Path("e2e-tmp") / name
    dst = tools / name
    shutil.copyfile(src, dst)
    print("shipped instrument", dst)
