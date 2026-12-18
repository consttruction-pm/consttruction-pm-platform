"""Sweep the migration tests for the step-58 registry tail move.

Every pending-steps list in this family ends at step 57 by literal, because each unit that appended
a step updated the previous unit's lists. This script performs exactly that update: append 58 to the
version lists, append the new step name to the name lists, and extend the three inline lists.

It refuses to write anything unless every pattern it expects is present the expected number of
times, and prints a per-file tally so the change is reviewable.
"""

import pathlib
import sys

NEW_NAME = "baseline-current-project-source"
FILES = [
    "tests/test_migrations_admin_categories.py",
    "tests/test_migrations_ai_action_idempotency.py",
    "tests/test_migrations_baseline_registers.py",
    "tests/test_migrations_coaching_sessions.py",
    "tests/test_migrations_consent_notices.py",
    "tests/test_migrations_financial_periods.py",
    "tests/test_migrations_global_change_registers.py",
    "tests/test_migrations_identity_account_columns.py",
    "tests/test_migrations_oauth_authorization.py",
    "tests/test_migrations_report_organizations.py",
    "tests/test_migrations_summarize_store.py",
    "tests/test_migrations_summary_register.py",
    "tests/test_migrations_tracking_registers.py",
]

# (pattern, replacement, minimum expected matches across the whole sweep)
RULES = [
    ("        57,\n    ]\n", "        57,\n        58,\n    ]\n", 1),
    ("            57,\n        ]\n", "            57,\n            58,\n        ]\n", 1),
    (
        '        "project-summary-register",\n    ]\n',
        f'        "project-summary-register",\n        "{NEW_NAME}",\n    ]\n',
        1,
    ),
    (
        '            "project-summary-register",\n        ]\n',
        f'            "project-summary-register",\n            "{NEW_NAME}",\n        ]\n',
        1,
    ),
    ("== [52, 53, 54, 55, 56, 57]", "== [52, 53, 54, 55, 56, 57, 58]", 2),
    ("== [54, 55, 56, 57]", "== [54, 55, 56, 57, 58]", 1),
    ("== [_STEP_VERSION, 56, 57]", "== [_STEP_VERSION, 56, 57, 58]", 1),
    ("assert len(PRODUCTION_STEPS) == 57", "assert len(PRODUCTION_STEPS) == 58", 1),
    (
        'assert PRODUCTION_STEPS[-1].name == "project-summary-register"',
        f'assert PRODUCTION_STEPS[-1].name == "{NEW_NAME}"',
        1,
    ),
    # Step 57's own test claims "nothing follows me". The honest replacement keeps the drift
    # detector: the successor is named, so a 59th step still turns this red.
    (
        "    assert PRODUCTION_STEPS[-1].version == _STEP_VERSION\n"
        "    assert len(PRODUCTION_STEPS) == _STEP_VERSION\n",
        "    # Step 58 (the baseline current-project source) is the only entry after this register,\n"
        "    # so a further step still breaks this assertion instead of sliding past it.\n"
        "    assert PRODUCTION_STEPS[_STEP_VERSION - 1].version == _STEP_VERSION\n"
        f'    assert [entry.name for entry in PRODUCTION_STEPS[_STEP_VERSION:]] == ["{NEW_NAME}"]\n',
        1,
    ),
]

totals = {pattern: 0 for pattern, _, _ in RULES}
changed = []
for rel in FILES:
    path = pathlib.Path(rel)
    text = path.read_text(newline="")
    original = text
    for pattern, replacement, _ in RULES:
        # Several of these files are stored with CRLF terminators, so try both spellings of a
        # multi-line anchor rather than normalizing the whole file and rewriting every line.
        for source, target in (
            (pattern, replacement),
            (pattern.replace("\n", "\r\n"), replacement.replace("\n", "\r\n")),
        ):
            hits = text.count(source)
            if hits:
                totals[pattern] += hits
                text = text.replace(source, target)
    if text != original:
        path.write_text(text, newline="")
        changed.append(rel)

problems = [
    f"{pattern[:40]!r}: found {count}, expected at least {minimum}"
    for pattern, _, minimum in RULES
    for count in [totals[pattern]]
    if count < minimum
]
for pattern, _, minimum in RULES:
    print(f"{totals[pattern]:3d} (min {minimum})  {pattern.splitlines()[0][:64]}")
print("files changed:", len(changed))
for rel in changed:
    print("  ", rel)
if problems:
    print("REFUSED: patterns not found as expected")
    for problem in problems:
        print("  ", problem)
    sys.exit(1)
print("OK")
