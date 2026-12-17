#!/usr/bin/env python3
"""TOOLS-003 step-53 sweep over the sibling migration registry pins.

TOOLS-003 appends ``MigrationStep(53, "external-application-dictionary", 1, ...)`` to
``PRODUCTION_STEPS``. Eleven ``tests/test_migrations_*.py`` sites hard-pin the registry tail at 52,
so twelve tests fail on the merged tree. Commit ``c467eb919`` (step 52) is the house template: the
same sweep over the same files, extending every pending-version list, recounting the prose, and
turning the previous tail's ``PRODUCTION_STEPS[-1].version == step.version`` into ``>``.

Every replacement below is anchored on exact committed text and asserted to occur exactly once, so a
drifted anchor fails loudly instead of silently patching the wrong region.

Usage: py -3 tools003-step53-sweep.py [--repo <path>] [--check]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

T = "tests"
STEP = "external-application-dictionary"

EDITS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        f"{T}/test_migrations_admin_categories.py",
        [
            (
                "    # register), 50 (the leveling-log register), 51 (the OAuth authorization server) and 52\n"
                "    # (the proposals idempotency column) are pending too, and the registry runs the steps\n"
                "    # in version order, so a boot past step 31 converges on all twenty-one.\n",
                "    # register), 50 (the leveling-log register), 51 (the OAuth authorization server), 52\n"
                f"    # (the proposals idempotency column) and 53 (the {STEP}) are\n"
                "    # pending too, and the registry runs the steps in version order, so a boot past step\n"
                "    # 31 converges on all twenty-two.\n",
            ),
            ("        52,\n    ]", "        52,\n        53,\n    ]"),
        ],
    ),
    (
        f"{T}/test_migrations_consent_notices.py",
        [
            (
                "    # register), 50 (the leveling-log register), 51 (the OAuth authorization server) and 52\n"
                "    # (the proposals idempotency column) follow the consent register, so a database\n"
                "    # recorded through step 35 now applies all seventeen of them.\n",
                "    # register), 50 (the leveling-log register), 51 (the OAuth authorization server), 52\n"
                f"    # (the proposals idempotency column) and 53 (the {STEP}) follow the consent\n"
                "    # register, so a database recorded through step 35 now applies all eighteen of them.\n",
            ),
            ("        52,\n    ]", "        52,\n        53,\n    ]"),
        ],
    ),
    (
        f"{T}/test_migrations_financial_periods.py",
        [
            (
                "    # tracking-layout register), step 50 (the leveling-log register), step 51 (the\n"
                "    # OAuth authorization server) and step 52 (the proposals idempotency column), so a\n"
                "    # boot recorded through the currency step converges on the whole tail.\n",
                "    # tracking-layout register), step 50 (the leveling-log register), step 51 (the\n"
                "    # OAuth authorization server), step 52 (the proposals idempotency column) and step 53\n"
                f"    # (the {STEP}), so a boot recorded through the currency step converges on\n"
                "    # the whole tail.\n",
            ),
            ("        52,\n    ]", "        52,\n        53,\n    ]"),
        ],
    ),
    (
        f"{T}/test_migrations_report_organizations.py",
        [
            (
                "    # Steps 48 to 52 (the global change, tracking-layout, leveling-log, OAuth\n"
                "    # authorization server and proposals-idempotency registers) now close the registry.\n"
                "    assert len(PRODUCTION_STEPS) == 52\n",
                "    # Steps 48 to 53 (the global change, tracking-layout, leveling-log, OAuth\n"
                "    # authorization server, proposals-idempotency and external-application registers)\n"
                "    # now close the registry.\n"
                "    assert len(PRODUCTION_STEPS) == 53\n",
            ),
            ("        52,\n    ]", "        52,\n        53,\n    ]"),
        ],
    ),
    (
        f"{T}/test_migrations_baseline_registers.py",
        [
            (
                "    # Steps 49 (the tracking-layout register), 50 (the leveling-log register) and\n"
                "    # 51 (the OAuth authorization server) and 52 (the proposals idempotency column) were\n"
                "    # appended after the global change registers,\n"
                "    # and the registry runs in version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [46, 47, 48, 49, 50, 51, 52]\n",
                "    # Steps 49 (the tracking-layout register), 50 (the leveling-log register),\n"
                "    # 51 (the OAuth authorization server), 52 (the proposals idempotency column) and 53\n"
                f"    # (the {STEP}) were appended after the global change registers, and the\n"
                "    # registry runs in version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [\n"
                "        46, 47, 48, 49, 50, 51, 52, 53\n"
                "    ]\n",
            )
        ],
    ),
    (
        f"{T}/test_migrations_global_change_registers.py",
        [
            (
                "    # Steps 49 (the tracking-layout register), 50 (the leveling-log register) and\n"
                "    # 51 (the OAuth authorization server) and 52 (the proposals idempotency column) land\n"
                "    # on the same boot, in version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [48, 49, 50, 51, 52]\n",
                "    # Steps 49 (the tracking-layout register), 50 (the leveling-log register),\n"
                "    # 51 (the OAuth authorization server), 52 (the proposals idempotency column) and 53\n"
                f"    # (the {STEP}) land on the same boot, in version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [48, 49, 50, 51, 52, 53]\n",
            )
        ],
    ),
    (
        f"{T}/test_migrations_identity_account_columns.py",
        [
            (
                "    # Steps 48 to 52 (the global change, tracking-layout, leveling-log, OAuth\n"
                "    # authorization server and proposals-idempotency registers) are pending on the same\n"
                "    # boot, and the registry runs in version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [47, 48, 49, 50, 51, 52]\n",
                "    # Steps 48 to 53 (the global change, tracking-layout, leveling-log, OAuth\n"
                "    # authorization server, proposals-idempotency and external-application registers) are\n"
                "    # pending on the same boot, and the registry runs in version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [47, 48, 49, 50, 51, 52, 53]\n",
            ),
            (
                "        assert [step[\"version\"] for step in report.applied] == [47, 48, 49, 50, 51, 52]\n"
                "        assert [step[\"name\"] for step in report.applied] == [\n"
                "            _STEP_NAME,\n"
                "            \"global-change-registers\",\n"
                "            \"tracking-layout-register\",\n"
                "            \"leveling-log-register\",\n"
                "            \"oauth-authorization-server\",\n"
                "            \"ai-action-idempotency-column\",\n"
                "        ]\n",
                "        assert [step[\"version\"] for step in report.applied] == [\n"
                "            47, 48, 49, 50, 51, 52, 53\n"
                "        ]\n"
                "        assert [step[\"name\"] for step in report.applied] == [\n"
                "            _STEP_NAME,\n"
                "            \"global-change-registers\",\n"
                "            \"tracking-layout-register\",\n"
                "            \"leveling-log-register\",\n"
                "            \"oauth-authorization-server\",\n"
                "            \"ai-action-idempotency-column\",\n"
                f"            \"{STEP}\",\n"
                "        ]\n",
            ),
        ],
    ),
    (
        f"{T}/test_migrations_oauth_authorization.py",
        [
            (
                "    # Steps 49 (the tracking-layout register) and 50 (the leveling-log register)\n"
                "    # precede this one and 52 (the proposals idempotency column) follows it, so the\n"
                "    # claim here is that this register holds its own slot, not that it is the last\n"
                "    # entry.\n",
                "    # Steps 49 (the tracking-layout register) and 50 (the leveling-log register) precede\n"
                "    # this one, and 52 (the proposals idempotency column) and 53 (the external\n"
                "    # application dictionary) follow it, so the claim here is that this register holds its\n"
                "    # own slot, not that it is the last entry.\n",
            ),
            (
                "    # Steps 49 (the tracking-layout register), 50 (the leveling-log register) and\n"
                "    # 51 (the OAuth authorization server) and 52 (the proposals idempotency column)\n"
                "    # all follow the global change step, and the registry runs in version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [49, 50, 51, 52]\n",
                "    # Steps 49 (the tracking-layout register), 50 (the leveling-log register),\n"
                "    # 51 (the OAuth authorization server), 52 (the proposals idempotency column) and 53\n"
                f"    # (the {STEP}) all follow the global change step, and the registry runs in\n"
                "    # version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [49, 50, 51, 52, 53]\n",
            ),
        ],
    ),
    (
        f"{T}/test_migrations_tracking_registers.py",
        [
            (
                "    # Steps 49 (the tracking-layout register), 50 (the leveling-log register) and\n"
                "    # 51 (the OAuth authorization server) and 52 (the proposals idempotency column)\n"
                "    # all follow the global change step, and the registry runs in version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [49, 50, 51, 52]\n"
                "    assert [step[\"name\"] for step in report.applied] == [\n"
                "        \"tracking-layout-register\",\n"
                "        \"leveling-log-register\",\n"
                "        \"oauth-authorization-server\",\n"
                "        \"ai-action-idempotency-column\",\n"
                "    ]\n",
                "    # Steps 49 (the tracking-layout register), 50 (the leveling-log register),\n"
                "    # 51 (the OAuth authorization server), 52 (the proposals idempotency column) and 53\n"
                f"    # (the {STEP}) all follow the global change step, and the registry runs in\n"
                "    # version order.\n"
                "    assert [step[\"version\"] for step in report.applied] == [49, 50, 51, 52, 53]\n"
                "    assert [step[\"name\"] for step in report.applied] == [\n"
                "        \"tracking-layout-register\",\n"
                "        \"leveling-log-register\",\n"
                "        \"oauth-authorization-server\",\n"
                "        \"ai-action-idempotency-column\",\n"
                f"        \"{STEP}\",\n"
                "    ]\n",
            )
        ],
    ),
    (
        f"{T}/test_migrations_ai_action_idempotency.py",
        [
            (
                "    assert step.revision == 1\n"
                "    assert PRODUCTION_STEPS[-1].version == step.version\n",
                "    assert step.revision == 1\n"
                "    # Step 53 (the external-application dictionary) was appended after this one, so the\n"
                "    # claim here is that this register holds its own slot, not that it is the last entry.\n"
                "    assert PRODUCTION_STEPS[-1].version > step.version\n",
            ),
            (
                "def test_a_database_recorded_through_step_51_applies_only_the_new_step() -> None:\n"
                "    # This is the deployed ledger: fifty-one recorded steps, nothing else pending.\n",
                "def test_a_database_recorded_through_step_51_applies_the_steps_after_it() -> None:\n"
                "    # This is the deployed ledger: fifty-one recorded steps, so both the proposals\n"
                "    # idempotency column and the external-application dictionary are still pending.\n",
            ),
            (
                "    assert [step[\"version\"] for step in report.applied] == [52]\n"
                "    assert [step[\"name\"] for step in report.applied] == [_STEP_NAME]\n"
                "    assert not report.failed\n"
                "    assert report.drift is None, report.drift\n"
                "    assert sorted(report.already_applied) == list(range(1, 52))\n",
                "    assert [step[\"version\"] for step in report.applied] == [52, 53]\n"
                "    assert [step[\"name\"] for step in report.applied] == [\n"
                "        _STEP_NAME,\n"
                f"        \"{STEP}\",\n"
                "    ]\n"
                "    assert not report.failed\n"
                "    assert report.drift is None, report.drift\n"
                "    assert sorted(report.already_applied) == list(range(1, 52))\n",
            ),
            (
                "        assert [step[\"version\"] for step in report.applied] == [52]\n"
                "        assert [step[\"name\"] for step in report.applied] == [_STEP_NAME]\n",
                "        assert [step[\"version\"] for step in report.applied] == [52, 53]\n"
                "        assert [step[\"name\"] for step in report.applied] == [\n"
                "            _STEP_NAME,\n"
                f"            \"{STEP}\",\n"
                "        ]\n",
            ),
        ],
    ),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[0]))
    parser.add_argument("--check", action="store_true", help="only verify every anchor matches once")
    args = parser.parse_args()
    repo = Path(args.repo)
    problems = 0
    touched = 0
    for rel, edits in EDITS:
        path = repo / rel
        text = path.read_text(encoding="utf-8")
        updated = text
        for index, (old, new) in enumerate(edits, start=1):
            hits = updated.count(old)
            if hits != 1:
                print(f"ANCHOR_MISMATCH {rel} edit={index} occurrences={hits}")
                print("  anchor begins: " + old.splitlines()[0][:100])
                problems += 1
                continue
            updated = updated.replace(old, new, 1)
        if updated == text:
            print(f"{rel}: NO CHANGE (already swept?)")
            continue
        if args.check:
            print(f"{rel}: anchors ok ({len(edits)} edits)")
            continue
        path.write_text(updated, encoding="utf-8")
        touched += 1
        print(f"{rel}: rewrote {len(text)} -> {len(updated)} bytes")
    print(f"STEP53_SWEEP files={len(EDITS)} rewritten={touched} anchor_problems={problems}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
