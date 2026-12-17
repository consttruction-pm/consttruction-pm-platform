#!/usr/bin/env python3
"""Resolve the main-merge conflicts on the TOOLS-005 branch.

Both sides appended a migration step, and both numbered it 53. Main's TOOLS-003 step is already
on main and, per line3-tools003 landing proof, already deployed, so its number is authoritative:
the external-application dictionary keeps 53 and this unit's two steps move to 54 and 55. Every
conflict is then resolved as a union of both sides with this unit's numbers shifted, never as a
choice between them.

The script only ever rewrites text between conflict markers, asserts the shape it expected inside
each block, and refuses to run if a file's block count differs from the plan.
"""

from __future__ import annotations

import re
import sys

# This host keeps the working copy in CRLF (core.autocrlf), and git writes the conflict markers in that
# same style, so the pattern tolerates both and the resolvers only ever see LF.
BLOCK_RE = re.compile(
    r"<<<<<<< HEAD\r?\n(.*?)=======\r?\n(.*?)>>>>>>> [0-9a-f]+\r?\n",
    re.S,
)


def split(text: str) -> list[str]:
    return text.splitlines(keepends=True)


def join(lines: list[str]) -> str:
    return "".join(lines)


def expect(block_head: str, *needles: str) -> None:
    for needle in needles:
        if needle not in block_head:
            raise AssertionError(f"expected {needle!r} in HEAD block:\n{block_head}")


def plan(name: str, resolvers) -> tuple[str, list]:
    return name, resolvers


def comment(first: str, rest: list[str]) -> str:
    return join([first.rstrip("\n") + "\n"] + [r.rstrip("\n") + "\n" for r in rest])


# --- resolvers: each takes (head_text, theirs_text) and returns the replacement text -------------------

def matrix_row(head, theirs):
    expect(head, "TOOLS-005 (Tools > Summarize honours the stored summarization periods)")
    expect(theirs, "TOOLS-003 (Tools > Launch Application")
    return head + theirs


def migration_functions(head, theirs):
    expect(head, "def _initialize_summary_register(")
    expect(theirs, "def _initialize_external_application_dictionary(")
    # main's step keeps its slot, so its function is defined first and this unit's after it.
    return theirs.rstrip("\n") + "\n\n\n" + head.lstrip("\n")


def migration_steps(head, theirs):
    expect(head, '"project-administration-summarize-periods"', "MigrationStep(54, \"project-summary-register\"")
    expect(theirs, '"external-application-dictionary"')
    return (
        theirs.rstrip("\n")
        + "\n"
        + "    MigrationStep(\n"
        + "        54,\n"
        + '        "project-administration-summarize-periods",\n'
        + "        1,\n"
        + "        _initialize_summarize_periods,\n"
        + "    ),\n"
        + "    MigrationStep(55, \"project-summary-register\", 1, _initialize_summary_register),\n"
    )


def tail_two(head, theirs):
    """A list whose HEAD side ends with one extra step number; the union has two."""
    expect(head, "54,")
    return head.replace("        54,\n", "        54,\n        55,\n", 1)


def pending_comment(head, theirs, *, total: str, names: list[str]) -> str:
    expect(head, "summarization-periods cell")
    expect(theirs, "external-application-dictionary")
    out = ["    # " + names[0]]
    for line in names[1:]:
        out.append("    # " + line)
    out[-1] = out[-1].replace("\n", "") + (" " + total if total else "\n")
    text = join(out)
    if not text.endswith("\n"):
        text += "\n"
    return text


def admin_categories_comment(head, theirs):
    return (
        "    # (the proposals idempotency column), 53 (the external-application dictionary), 54 (the Admin\n"
        "    # Preferences summarization-periods cell) and 55 (the summary register) are pending too, and the\n"
        "    # registry runs the steps in version order, so a boot past step 31 converges on all twenty-four.\n"
    )


def consent_comment(head, theirs):
    return (
        "    # (the proposals idempotency column), 53 (the external-application dictionary), 54 (the Admin\n"
        "    # Preferences summarization-periods cell) and 55 (the summary register) follow the consent\n"
        "    # register, so a database recorded through step 35 now applies all twenty of them.\n"
    )


def financial_comment(head, theirs):
    return (
        "    # OAuth authorization server), step 52 (the proposals idempotency column), step 53 (the\n"
        "    # external-application dictionary), step 54 (the Admin Preferences summarization-periods cell)\n"
        "    # and step 55 (the summary register), so a boot recorded through the currency step converges on\n"
        "    # the whole tail.\n"
    )


def baseline_block(head, theirs):
    expect(head, "46,", "54,")
    return (
        "    # Steps 49 (the tracking-layout register), 50 (the leveling-log register),\n"
        "    # 51 (the OAuth authorization server), 52 (the proposals idempotency column), 53 (the\n"
        "    # external-application dictionary), 54 (the Admin Preferences summarization-periods cell) and 55\n"
        "    # (the summary register) were appended after the global change registers, and the\n"
        "    # registry runs in version order.\n"
        "    assert [step[\"version\"] for step in report.applied] == [\n"
        "        46,\n"
        "        47,\n"
        "        48,\n"
        "        49,\n"
        "        50,\n"
        "        51,\n"
        "        52,\n"
        "        53,\n"
        "        54,\n"
        "        55,\n"
    )


def global_change_block(head, theirs):
    expect(head, "48,", "54,")
    return (
        "    # 51 (the OAuth authorization server), 52 (the proposals idempotency column), 53 (the\n"
        "    # external-application dictionary), 54 (the Admin Preferences summarization-periods cell) and 55\n"
        "    # (the summary register) land on the same boot, in version order.\n"
        "    assert [step[\"version\"] for step in report.applied] == [\n"
        "        48,\n"
        "        49,\n"
        "        50,\n"
        "        51,\n"
        "        52,\n"
        "        53,\n"
        "        54,\n"
        "        55,\n"
        "    ]\n"
    )


def identity_comment_list(head, theirs):
    expect(head, "47,", "54,")
    return (
        "    # Steps 48 to 55 (the global change, tracking-layout, leveling-log, OAuth\n"
        "    # authorization server and proposals-idempotency registers, the external-application\n"
        "    # dictionary, the summarization-periods cell and the summary register) are pending on the same\n"
        "    # boot, and the registry runs in version order.\n"
        "    assert [step[\"version\"] for step in report.applied] == [\n"
        "        47,\n"
        "        48,\n"
        "        49,\n"
        "        50,\n"
        "        51,\n"
        "        52,\n"
        "        53,\n"
        "        54,\n"
        "        55,\n"
        "    ]\n"
    )


def oauth_like_list(head, theirs):
    """The 49..54 / 49..53 shape shared by oauth_authorization and tracking_registers."""
    expect(head, "49,", "54,")
    return (
        "    # 51 (the OAuth authorization server), 52 (the proposals idempotency column), 53 (the\n"
        "    # external-application dictionary), 54 (the Admin Preferences summarization-periods cell) and 55\n"
        "    # (the summary register) all follow the global change step, and the registry runs in version order.\n"
        "    assert [step[\"version\"] for step in report.applied] == [\n"
        "        49,\n"
        "        50,\n"
        "        51,\n"
        "        52,\n"
        "        53,\n"
        "        54,\n"
        "        55,\n"
        "    ]\n"
    )


def report_org_comment(head, theirs):
    expect(head, "len(PRODUCTION_STEPS) == 54")
    return (
        "    # Steps 48 to 55 (the global change, tracking-layout, leveling-log, OAuth\n"
        "    # authorization server, proposals-idempotency and external-application registers, the\n"
        "    # summarization-periods cell and the summary register) now close the registry.\n"
        "    assert len(PRODUCTION_STEPS) == 55\n"
    )


def name_union(indent: str, note: str):
    def resolve(head, theirs):
        expect(head, '"project-administration-summarize-periods"', '"project-summary-register"')
        expect(theirs, '"external-application-dictionary"')
        return (
            f"{indent}# {note}\n"
            f"{indent}\"external-application-dictionary\",\n"
            f"{indent}\"project-administration-summarize-periods\",\n"
            f"{indent}\"project-summary-register\",\n"
        )

    return resolve


def ai_floor(head, theirs):
    expect(head, ">= step.version")
    expect(theirs, "> step.version")
    return (
        "    # Steps 53 (the external-application dictionary), 54 (the summarization-periods cell) and 55\n"
        "    # (the summary register) were appended after this one, so the claim here is that this register\n"
        "    # holds its own slot, not that it is the last entry.\n"
        "    assert PRODUCTION_STEPS[-1].version > step.version\n"
    )


def ai_test_name(head, theirs):
    expect(head, "applies_the_pending_steps")
    return (
        "def test_a_database_recorded_through_step_51_applies_the_pending_steps() -> None:\n"
        "    # This is the deployed ledger: fifty-one recorded steps. Steps 53 (the external-application\n"
        "    # dictionary), 54 (the Admin Preferences summarization-periods cell) and 55 (the summary\n"
        "    # register) were appended after this one, so a boot from the deployed state applies all four\n"
        "    # pending steps, in version order.\n"
    )


def ai_pending_assert(indent: str):
    def resolve(head, theirs):
        expect(head, "[52, 53, 54]", "_PENDING_NAMES")
        return (
            f"{indent}assert [step[\"version\"] for step in report.applied] == [52, 53, 54, 55]\n"
            f"{indent}assert [step[\"name\"] for step in report.applied] == _PENDING_NAMES\n"
        )

    return resolve


def tail_two_indent(indent: str):
    def resolve(head, theirs):
        expect(head, f"{indent}54,")
        return head.replace(f"{indent}54,\n", f"{indent}54,\n{indent}55,\n", 1)

    return resolve


PLANS = {
    "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md": [matrix_row],
    "src/construction_pm/deployment/migrations.py": [migration_functions, migration_steps],
    "tests/test_migrations_admin_categories.py": [admin_categories_comment, tail_two],
    "tests/test_migrations_ai_action_idempotency.py": [
        ai_floor,
        ai_test_name,
        ai_pending_assert("    "),
        ai_pending_assert("        "),
    ],
    "tests/test_migrations_baseline_registers.py": [baseline_block],
    "tests/test_migrations_consent_notices.py": [consent_comment, tail_two],
    "tests/test_migrations_financial_periods.py": [financial_comment, tail_two],
    "tests/test_migrations_global_change_registers.py": [global_change_block],
    "tests/test_migrations_identity_account_columns.py": [
        identity_comment_list,
        lambda h, t: (expect(h, "            54,") or h.replace("            54,\n", "            54,\n            55,\n", 1)),
        name_union("            ", "Steps 53 (the external-application dictionary), 54 (the summarization-periods\n"
                   "            # cell) and 55 (the summary register) also follow."),
    ],
    "tests/test_migrations_oauth_authorization.py": [oauth_like_list],
    "tests/test_migrations_report_organizations.py": [report_org_comment, tail_two],
    "tests/test_migrations_tracking_registers.py": [oauth_like_list, name_union("        ",
        "Steps 53 (the external-application dictionary), 54 (the Admin Preferences summarization-periods\n"
        "        # cell) and 55 (the summary register) also follow.")],
}


def main() -> int:
    changed = 0
    for path, resolvers in PLANS.items():
        with open(path, encoding="utf-8", newline="") as handle:
            source = handle.read()
        eol = "\r\n" if "\r\n" in source else "\n"
        blocks = list(BLOCK_RE.finditer(source))
        if len(blocks) != len(resolvers):
            raise SystemExit(f"{path}: {len(blocks)} conflict blocks, plan has {len(resolvers)}")
        out = []
        last = 0
        for index, match in enumerate(blocks):
            out.append(source[last : match.start()])
            head = source[match.start(1) : match.end(1)].replace("\r\n", "\n")
            theirs = source[match.start(2) : match.end(2)].replace("\r\n", "\n")
            replacement = resolvers[index](head, theirs)
            if eol == "\r\n":
                replacement = replacement.replace("\n", "\r\n")
            out.append(replacement)
            last = match.end()
            changed += 1
        out.append(source[last:])
        resolved = "".join(out)
        if "<<<<<<<" in resolved or ">>>>>>>" in resolved or "\n=======\n" in resolved:
            raise SystemExit(f"{path}: markers survive")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(resolved)
        print(f"resolved {path} blocks={len(blocks)}")
    print(f"TOTAL_BLOCKS={changed}")
    return 0


if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    raise SystemExit(main())
