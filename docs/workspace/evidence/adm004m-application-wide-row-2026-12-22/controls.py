"""Mutation controls for ADM-004m: each plant must redden a named leg, then revert byte-identically."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
MODULE = "tests/test_admin_application_preferences_v26.py"

TEXT_PLANTS = [
    (
        "P1 resolver ignores presence",
        "src/construction_pm/administration_scope.py",
        '    if getattr(own, "row_present", False):',
        '    if False and getattr(own, "row_present", False):',
        ["test_a_project_without_a_row_follows_the_application_row_then_its_own"],
    ),
    (
        "P2 create skips the ceiling",
        "src/construction_pm/application/project_lifecycle.py",
        '            ).check("project_id", project_id.strip())',
        '            ).check("project_id", "")',
        ["test_the_register_create_is_bounded_by_the_application_row"],
    ),
    (
        "P3 unknown keys dropped not refused",
        "src/construction_pm/administration_api.py",
        "    if unknown:\n        raise AdministrationPersistenceError(\"INVALID_ADMIN_APPLICATION_FIELD\")",
        "    if unknown and False:\n        raise AdministrationPersistenceError(\"INVALID_ADMIN_APPLICATION_FIELD\")",
        ["test_a_row_saved_at_the_shipped_values_is_not_an_unset_tab",
         "test_the_application_row_refuses_the_values_its_tabs_refuse"],
    ),
    (
        "P4 DTO loses its scope",
        "src/construction_pm/administration_api.py",
        "    if scope:\n        dto[\"scope\"] = scope",
        "    if scope and False:\n        dto[\"scope\"] = scope",
        ["test_a_project_without_a_row_follows_the_application_row_then_its_own"],
    ),
    (
        "P5 inherited revision used as the lock",
        "src/construction_pm/administration_application.py",
        "        if scope == SCOPE_APPLICATION:",
        "        if False and scope == SCOPE_APPLICATION:",
        ["test_a_project_without_a_row_follows_the_application_row_then_its_own"],
    ),
    (
        "P6 tab error wrapped, losing its code",
        "src/construction_pm/administration_api.py",
        "        return cls.merged(getattr(current, key), changes.get(key))",
        "        try:\n            return cls.merged(getattr(current, key), changes.get(key))\n"
        "        except ValueError as inner:\n"
        "            raise AdministrationPersistenceError(str(inner)) from inner",
        ["test_the_application_row_refuses_the_values_its_tabs_refuse",
         "test_a_patch_body_merges_over_the_stored_row_and_never_leaves_its_scope"],
    ),
    (
        "P7 application scope reported as project",
        "src/construction_pm/administration_scope.py",
        "            SCOPE_APPLICATION if is_application_scope(project_id) else SCOPE_PROJECT",
        "            SCOPE_PROJECT",
        ["test_one_resolution_rule_answers_the_service_and_the_five_tabs",
         "test_a_project_without_a_row_follows_the_application_row_then_its_own"],
    ),
]

LINE_PLANTS = [
    (
        "P8 store stops reporting presence",
        "src/construction_pm/administration_persistence.py",
        2016,
        "            row_present=True,",
        "            row_present=False,",
        ["test_a_project_without_a_row_follows_the_application_row_then_its_own"],
    ),
]


def run_legs() -> tuple[list[str], str]:
    proc = subprocess.run(
        [
            sys.executable, "-u", "-m", "pytest", MODULE, "-q", "--no-header",
            "-p", "no:cacheprovider", "--tb=no", "-rf",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
    )
    failed = sorted(
        line.split("::", 1)[1].split(" ")[0]
        for line in proc.stdout.splitlines()
        if line.startswith("FAILED ")
    )
    summary = next(
        (line for line in reversed(proc.stdout.splitlines()) if " passed" in line or " failed" in line or "error" in line),
        "(no summary line)",
    )
    return failed, summary


def stamp() -> None:
    """Name the tree the plants ran on and pin every file they touch.

    A control transcript that does not say which head it reddened is only evidence for some tree, which is how a
    post-rebase row ends up quoting a pre-rebase measurement. Each planted file's blob sha is printed too, so a
    reader can prove the bytes the plant edited are still the bytes the merged head carries.
    """

    def git(*a: str) -> str:
        return subprocess.run(("git",) + a, cwd=REPO, capture_output=True, text=True).stdout.strip()

    head, base, mb = git("rev-parse", "HEAD"), git("rev-parse", "origin/main"), git("merge-base", "HEAD", "origin/main")
    print(f"CONTROLS PASS 1 head={head[:9]} origin/main={base[:9]} merge_base={mb[:9]} ancestor={mb == base}")
    for rel in sorted({p[1] for p in TEXT_PLANTS} | {p[1] for p in LINE_PLANTS} | {MODULE}):
        print(f"    blob {rel} head_sha={git('rev-parse', f'HEAD:{rel}')[:12]}")
    print(f"    python={sys.executable}")


def main() -> int:
    stamp()
    wrong = 0
    for name, rel, old, new, expected in TEXT_PLANTS:
        path = REPO / rel
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()[:10]
        text = raw.decode("utf-8")
        if text.count(old) != 1:
            print(f"{name}: ANCHOR-NOT-UNIQUE count={text.count(old)} - skipped")
            wrong += 1
            continue
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        failed, summary = run_legs()
        path.write_bytes(raw)
        restored = hashlib.sha256(path.read_bytes()).hexdigest()[:10] == digest
        hit = [leg for leg in expected if any(leg in f for f in failed)]
        ok = bool(hit) and restored
        wrong += 0 if ok else 1
        print(
            f"{name}: reddened={len(failed)} expected_hit={len(hit)}/{len(expected)} "
            f"restored={restored} :: {summary}"
        )
        for leg in failed:
            print(f"    - {leg}")
    for name, rel, lineno, expect, new, expected in LINE_PLANTS:
        path = REPO / rel
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()[:10]
        lines = raw.decode("utf-8").splitlines(keepends=True)
        before = lines[lineno - 1]
        # A line-indexed plant edits whatever happens to sit on that line, so the line is matched before it is
        # replaced and its own terminator is kept: this working copy is CRLF and writing bare "\n" would make
        # the "restored" comparison restore something other than what was read.
        if before.rstrip("\r\n") != expect:
            print(f"{name}: ANCHOR-MISMATCH line {lineno} is {before.rstrip()!r} - skipped")
            wrong += 1
            continue
        lines[lineno - 1] = new + ("\r\n" if before.endswith("\r\n") else "\n")
        path.write_bytes("".join(lines).encode("utf-8"))
        failed, summary = run_legs()
        lines[lineno - 1] = before
        path.write_bytes("".join(lines).encode("utf-8"))
        restored = hashlib.sha256(path.read_bytes()).hexdigest()[:10] == digest
        hit = [leg for leg in expected if any(leg in f for f in failed)]
        ok = bool(hit) and restored
        wrong += 0 if ok else 1
        print(
            f"{name}: reddened={len(failed)} expected_hit={len(hit)}/{len(expected)} "
            f"restored={restored} :: {summary}"
        )
        for leg in failed:
            print(f"    - {leg}")
    print(f"controls run: {len(TEXT_PLANTS) + len(LINE_PLANTS)}, wrong: {wrong}")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
