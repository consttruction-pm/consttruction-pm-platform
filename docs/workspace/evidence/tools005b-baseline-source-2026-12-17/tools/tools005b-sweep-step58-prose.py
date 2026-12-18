"""Second pass of the step-58 sweep: the prose that still calls step 57 the tail of the registry.

Every one of these comments is a claim about the ledger, so each has to name the new step or the
count of pending steps changes under it. The script asserts the expected hit count per rule and
refuses to write if any of them is off.
"""

import pathlib
import sys

FRAGMENT = (
    "and 57 (the summary register)",
    "then 57 (the summary register) and 58 (the baseline current-project source)",
)

RULES = [
    ("tests/test_migrations_admin_categories.py", FRAGMENT, 1),
    ("tests/test_migrations_admin_categories.py",
     ("converges on all twenty-six.", "converges on all twenty-seven."), 1),
    ("tests/test_migrations_ai_action_idempotency.py", FRAGMENT, 2),
    ("tests/test_migrations_ai_action_idempotency.py",
     ("# Steps 53 to 57 were appended after this one", "# Steps 53 to 58 were appended after this one"), 1),
    ("tests/test_migrations_ai_action_idempotency.py",
     ("# all six in version order.", "# all seven in version order."), 1),
    ("tests/test_migrations_ai_action_idempotency.py",
     ("applies all six pending steps", "applies all seven pending steps"), 1),
    ("tests/test_migrations_ai_action_idempotency.py",
     ("and 57 the summary register; all five are pending",
      "then 57 the summary register and 58 the baseline current-project source; all six are pending"), 1),
    ("tests/test_migrations_baseline_registers.py", FRAGMENT, 1),
    ("tests/test_migrations_coaching_sessions.py", FRAGMENT, 1),
    ("tests/test_migrations_coaching_sessions.py",
     ("# Steps 55, 56 and 57 were appended behind this register",
      "# Steps 55 to 58 were appended behind this register"), 1),
    ("tests/test_migrations_coaching_sessions.py",
     ("# register and the three steps that follow it",
      "# register and the four steps that follow it"), 1),
    ("tests/test_migrations_coaching_sessions.py",
     ("# register) are pending on the same boot",
      "# register), and 58 (the baseline current-project source) are pending on the same boot"), 1),
    ("tests/test_migrations_consent_notices.py", FRAGMENT, 1),
    ("tests/test_migrations_financial_periods.py",
     ("# summary register), so a boot recorded through the currency step converges on the whole tail.",
      "# summary register) and step 58 (the baseline current-project source), so a boot recorded\n"
      "    # through the currency step converges on the whole tail."), 1),
    ("tests/test_migrations_global_change_registers.py", FRAGMENT, 1),
    ("tests/test_migrations_identity_account_columns.py", FRAGMENT, 1),
    ("tests/test_migrations_identity_account_columns.py",
     ("# Steps 48 to 57 (the global change", "# Steps 48 to 58 (the global change"), 1),
    ("tests/test_migrations_oauth_authorization.py", FRAGMENT, 1),
    ("tests/test_migrations_report_organizations.py",
     ("# Steps 48 to 57 (the global change", "# Steps 48 to 58 (the global change"), 1),
    ("tests/test_migrations_summarize_store.py", FRAGMENT, 1),
    ("tests/test_migrations_summary_register.py",
     ("portable to psycopg, ordered last, idempotent,",
      "portable to psycopg, ordered after the periods cell, idempotent,"), 1),
    ("tests/test_migrations_tracking_registers.py", FRAGMENT, 1),
]

failures = []
per_file = {}
for rel, (old, new), expected in RULES:
    path = pathlib.Path(rel)
    text = path.read_text(newline="")
    nl = "\r\n" if "\r\n" in text else "\n"
    old = old.replace("\n", nl)
    new = new.replace("\n", nl)
    hits = text.count(old)
    if hits != expected:
        failures.append(f"{rel}: {old[:48]!r} found {hits}, expected {expected}")
        continue
    per_file[rel] = per_file.get(rel, (path, text))
    path.write_text(text.replace(old, new), newline="")
    print(f"ok  {rel}  x{hits}  {old[:44]}")

# The financial-periods comment is a two-line sentence; check it separately so the anchor is exact.
fp = pathlib.Path("tests/test_migrations_financial_periods.py")
print("financial_periods tail line:", [
    line for line in fp.read_text(newline="").splitlines() if "step 58" in line
])

if failures:
    print("REFUSED for the rules below (other rules already applied):")
    for failure in failures:
        print("  ", failure)
    sys.exit(1)
print("OK")
