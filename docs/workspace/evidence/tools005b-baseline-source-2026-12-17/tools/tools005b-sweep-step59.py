"""Append migration step 59 (the summary baseline register) to every claim that pinned step 58 as the tail.

Same shape as ``sweep-step58.py``: each rule names the file, the exact old text, the new text and the
number of times it must occur. A rule whose count is off refuses to write, so a claim that moved
somewhere else cannot be silently missed. Prose that states a count of pending steps is repaired
beside the list it describes, because the sentence is the part a reader trusts.
"""

import pathlib
import re
import sys

NEW = "summary-baseline-register"
PROSE_OLD = "then 57 (the summary register) and 58 (the baseline current-project source)"
PROSE_NEW = (
    "then 57 (the summary register), 58 (the baseline current-project source)"
    " and 59 (the summary baseline register)"
)

# (file, old, new, expected occurrences)
RULES = [
    # --- version lists that end at the previous tail -----------------------------
    ("tests/test_migrations_ai_action_idempotency.py", "[52, 53, 54, 55, 56, 57, 58]",
     "[52, 53, 54, 55, 56, 57, 58, 59]", 2),
    ("tests/test_migrations_coaching_sessions.py", "[54, 55, 56, 57, 58]",
     "[54, 55, 56, 57, 58, 59]", 1),
    ("tests/test_migrations_summarize_store.py", "[_STEP_VERSION, 56, 57, 58]",
     "[_STEP_VERSION, 56, 57, 58, 59]", 1),
    ("tests/test_migrations_summary_register.py", "[_STEP_VERSION, 58]",
     "[_STEP_VERSION, 58, 59]", 1),
    # --- name lists -------------------------------------------------------------
    ("tests/test_migrations_ai_action_idempotency.py",
     'PRODUCTION_STEPS[-1].name == "baseline-current-project-source"',
     'PRODUCTION_STEPS[-1].name == "summary-baseline-register"', 1),
    ("tests/test_migrations_summary_register.py",
     '== ["baseline-current-project-source"]',
     '== ["baseline-current-project-source", "summary-baseline-register"]', 1),
    ("tests/test_migrations_report_organizations.py",
     "assert len(PRODUCTION_STEPS) == 58", "assert len(PRODUCTION_STEPS) == 59", 1),
    # --- prose that counts the pending steps ------------------------------------
    ("tests/test_migrations_admin_categories.py",
     "converges on all twenty-seven.", "converges on all twenty-eight.", 1),
    ("tests/test_migrations_ai_action_idempotency.py",
     "# Steps 53 to 58 were appended after this one", "# Steps 53 to 59 were appended after this one", 1),
    ("tests/test_migrations_ai_action_idempotency.py",
     "# all seven in version order.", "# all eight in version order.", 1),
    ("tests/test_migrations_ai_action_idempotency.py",
     "applies all seven pending steps", "applies all eight pending steps", 1),
    ("tests/test_migrations_ai_action_idempotency.py",
     "then 57 the summary register and 58 the baseline current-project source; all six are pending",
     "then 57 the summary register, 58 the baseline current-project source and 59 the summary"
     " baseline register; all seven are pending", 1),
    ("tests/test_migrations_coaching_sessions.py",
     "# Steps 55 to 58 were appended behind this register",
     "# Steps 55 to 59 were appended behind this register", 1),
    ("tests/test_migrations_coaching_sessions.py",
     "# register and the four steps that follow it",
     "# register and the five steps that follow it", 1),
    ("tests/test_migrations_coaching_sessions.py",
     "# register), and 58 (the baseline current-project source) are pending on the same boot",
     "# register), and 58 (the baseline current-project source) and 59 (the summary baseline"
     " register) are pending on the same boot", 1),
    ("tests/test_migrations_identity_account_columns.py",
     "# Steps 48 to 58 (the global change", "# Steps 48 to 59 (the global change", 1),
    ("tests/test_migrations_report_organizations.py",
     "# Steps 48 to 58 (the global change", "# Steps 48 to 59 (the global change", 1),
    ("tests/test_migrations_financial_periods.py",
     "and step 58 (the baseline current-project source), so a boot recorded",
     "and step 58 (the baseline current-project source), and step 59 (the summary baseline"
     " register), so a boot recorded", 1),
    ("tests/test_migrations_summary_register.py",
     "# Step 58 (the baseline current-project source) is the only entry after this register,",
     "# Steps 58 (the baseline current-project source) and 59 (the summary baseline register)"
     " are what follows this register,", 1),
]

# The prose that lists the whole tail appears once or twice per file; one rule, measured counts.
PROSE_COUNTS = {
    "tests/test_migrations_admin_categories.py": 1,
    "tests/test_migrations_ai_action_idempotency.py": 2,
    "tests/test_migrations_baseline_registers.py": 1,
    "tests/test_migrations_coaching_sessions.py": 1,
    "tests/test_migrations_consent_notices.py": 1,
    "tests/test_migrations_global_change_registers.py": 1,
    "tests/test_migrations_identity_account_columns.py": 1,
    "tests/test_migrations_oauth_authorization.py": 1,
    "tests/test_migrations_summarize_store.py": 1,
    "tests/test_migrations_tracking_registers.py": 2,
}

# Multi-line "57, / 58," entries inside a bracketed list, and the indented step-name list entries.
VERSION_PAIR = re.compile(r"(?m)^(?P<i>[ ]+)57,$\r?\n^(?P=i)58,$(\r?\n)")
NAME_LINE = re.compile(r'(?m)^(?P<i>[ ]+)"baseline-current-project-source",$(\r?\n)')
LIST_COUNTS = {
    "tests/test_migrations_admin_categories.py": 1,
    "tests/test_migrations_baseline_registers.py": 1,
    "tests/test_migrations_consent_notices.py": 1,
    "tests/test_migrations_financial_periods.py": 1,
    "tests/test_migrations_global_change_registers.py": 1,
    "tests/test_migrations_identity_account_columns.py": 2,
    "tests/test_migrations_oauth_authorization.py": 1,
    "tests/test_migrations_report_organizations.py": 1,
    "tests/test_migrations_tracking_registers.py": 1,
}
NAME_COUNTS = {
    "tests/test_migrations_ai_action_idempotency.py": 1,
    "tests/test_migrations_coaching_sessions.py": 1,
    "tests/test_migrations_identity_account_columns.py": 1,
    "tests/test_migrations_summarize_store.py": 1,
    "tests/test_migrations_summary_register.py": 1,
    "tests/test_migrations_tracking_registers.py": 1,
}

failures: list[str] = []
touched: set[str] = set()


def load(rel: str) -> tuple[pathlib.Path, str, str]:
    path = pathlib.Path(rel)
    text = path.read_text(newline="")
    return path, text, "\r\n" if "\r\n" in text else "\n"


def adapt(fragment: str, nl: str) -> str:
    return fragment.replace("\r\n", "\n").replace("\n", nl)


for rel, old, new, expected in RULES:
    path, text, nl = load(rel)
    old_a, new_a = adapt(old, nl), adapt(new, nl)
    hits = text.count(old_a)
    if hits != expected:
        failures.append(f"{rel}: {old[:52]!r} found {hits}, expected {expected}")
        continue
    path.write_text(text.replace(old_a, new_a), newline="")
    touched.add(rel)
    print(f"ok  {rel}  x{hits}  {old[:52]}")

for rel, expected in PROSE_COUNTS.items():
    path, text, nl = load(rel)
    old_a, new_a = adapt(PROSE_OLD, nl), adapt(PROSE_NEW, nl)
    hits = text.count(old_a)
    if hits != expected:
        failures.append(f"{rel}: tail prose found {hits}, expected {expected}")
        continue
    path.write_text(text.replace(old_a, new_a), newline="")
    touched.add(rel)
    print(f"ok  {rel}  prose x{hits}")

for rel, expected in LIST_COUNTS.items():
    path, text, nl = load(rel)
    matches = list(VERSION_PAIR.finditer(text))
    if len(matches) != expected:
        failures.append(f"{rel}: 57/58 list sites found {len(matches)}, expected {expected}")
        continue
    text = VERSION_PAIR.sub(lambda m: f"{m.group('i')}57,{nl}{m.group('i')}58,{nl}{m.group('i')}59,{nl}", text)
    path.write_text(text, newline="")
    touched.add(rel)
    print(f"ok  {rel}  version-list x{expected}")

for rel, expected in NAME_COUNTS.items():
    path, text, nl = load(rel)
    matches = list(NAME_LINE.finditer(text))
    if len(matches) != expected:
        failures.append(f"{rel}: name-list sites found {len(matches)}, expected {expected}")
        continue
    text = NAME_LINE.sub(
        lambda m: f"{m.group('i')}\"baseline-current-project-source\",{nl}"
        f"{m.group('i')}\"{NEW}\",{nl}",
        text,
    )
    path.write_text(text, newline="")
    touched.add(rel)
    print(f"ok  {rel}  name-list x{expected}")

if failures:
    print("REFUSED for the rules below (other rules already applied):")
    for failure in failures:
        print("  ", failure)
    sys.exit(1)
print(f"OK  files touched: {len(touched)}")
