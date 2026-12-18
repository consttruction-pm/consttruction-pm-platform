"""Second half of the step-59 sweep: the bracketed list entries the first pass's regex missed.

``sweep-step59.py`` applied every text rule but its two regex passes found zero sites, because in a
CRLF file ``$`` does not sit between ``58,`` and the ``\\r``. Those patterns are re-expressed here with
an explicit ``\\r?\\n``, with the same per-file counts, plus the two prose lines that need rewrapping
now that the tail names three steps instead of one.
"""

import pathlib
import re
import sys

failures: list[str] = []
touched: set[str] = []

VERSION_PAIR = re.compile(r"(?m)^(?P<i>[ ]+)57,\r?\n^(?P=i)58,\r?\n")
NAME_LINE = re.compile(r'(?m)^(?P<i>[ ]+)"baseline-current-project-source",\r?\n')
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

# Prose rewritten by hand, with the same exact-match guard as the passes above.
RULES = [
    ("tests/test_migrations_summary_register.py",
     "    # Steps 58 (the baseline current-project source) and 59 (the summary baseline register)"
     " are what follows this register,\n"
     "    # so a further step still breaks this assertion instead of sliding past it.",
     "    # Steps 58 (the baseline current-project source) and 59 (the summary baseline register)"
     " are what\n    # follows this register, so a further step still breaks this assertion instead"
     " of sliding past it.", 1),
    ("tests/test_migrations_summary_register.py",
     "    # Step 58 (the baseline current-project source) now follows this register, so a boot"
     " recorded\n"
     "    # through the periods cell applies both; the claim here stays specific about which is"
     " which.",
     "    # Steps 58 (the baseline current-project source) and 59 (the summary baseline register)"
     " now follow\n"
     "    # this register, so a boot recorded through the periods cell applies all three; the claim"
     " here stays\n"
     "    # specific about which is which.", 1),
    ("tests/test_migrations_coaching_sessions.py",
     "# register), and 58 (the baseline current-project source) and 59 (the summary baseline"
     " register) are pending on the same boot",
     "# register), and 58 (the baseline current-project source), and 59 (the summary baseline"
     " register) are pending on the same boot", 1),
]


def load(rel: str) -> tuple[pathlib.Path, str, str]:
    path = pathlib.Path(rel)
    text = path.read_text(newline="")
    return path, text, "\r\n" if "\r\n" in text else "\n"


for rel, expected in LIST_COUNTS.items():
    path, text, nl = load(rel)
    matches = list(VERSION_PAIR.finditer(text))
    if len(matches) != expected:
        failures.append(f"{rel}: 57/58 list sites found {len(matches)}, expected {expected}")
        continue
    text = VERSION_PAIR.sub(
        lambda m: f"{m.group('i')}57,{nl}{m.group('i')}58,{nl}{m.group('i')}59,{nl}", text
    )
    path.write_text(text, newline="")
    touched.append(rel)
    print(f"ok  {rel}  version-list x{expected}")

for rel, expected in NAME_COUNTS.items():
    path, text, nl = load(rel)
    matches = list(NAME_LINE.finditer(text))
    if len(matches) != expected:
        failures.append(f"{rel}: name-list sites found {len(matches)}, expected {expected}")
        continue
    text = NAME_LINE.sub(
        lambda m: f"{m.group('i')}\"baseline-current-project-source\",{nl}"
        f"{m.group('i')}\"summary-baseline-register\",{nl}",
        text,
    )
    path.write_text(text, newline="")
    touched.append(rel)
    print(f"ok  {rel}  name-list x{expected}")

for rel, old, new, expected in RULES:
    path, text, nl = load(rel)
    old_a = old.replace("\n", nl)
    new_a = new.replace("\n", nl)
    hits = text.count(old_a)
    if hits != expected:
        failures.append(f"{rel}: prose {old[:48]!r} found {hits}, expected {expected}")
        continue
    path.write_text(text.replace(old_a, new_a), newline="")
    touched.append(rel)
    print(f"ok  {rel}  prose x{hits}  {old[:44]}")

if failures:
    print("REFUSED for the rules below (other rules already applied):")
    for failure in failures:
        print("  ", failure)
    sys.exit(1)
print(f"OK  files touched: {len(set(touched))}")
