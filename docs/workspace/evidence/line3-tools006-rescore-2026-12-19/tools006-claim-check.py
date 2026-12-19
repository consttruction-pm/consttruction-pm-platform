"""TOOLS-006 re-score: verify every claim the ledger (help-topic-verdicts.tsv:59-62)
and my row text will make, against the checked-out tree at this head.

Two claim classes:
  TEST   - a test function name must exist in the named file (def <name>)
  COORD  - path:line must contain a needle substring (the construct the citation points at)
Nothing here is a run; the runs are tools006-pytest-legs.log / tools006-client-legs.log.
"""
import sys, io, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

TESTS = [
    ("tests/test_top_down_estimation.py", "test_helps_worked_example_is_the_arithmetic"),
    ("tests/test_top_down_estimation.py", "test_vaf_and_estimated_units_follow_the_printed_formulas"),
    ("tests/test_top_down_estimation.py", "test_weights_split_elements_then_activities"),
    ("tests/test_top_down_estimation.py", "test_weights_are_a_precondition_not_an_option"),
    ("tests/test_top_down_estimation.py", "test_an_activity_splits_across_assignments_by_remaining_units"),
    ("tests/test_top_down_estimation.py", "test_fourteen_characteristics_scored_zero_to_five"),
    ("tests/test_top_down_estimation.py", "test_the_catalogue_reports_its_own_basis_for_every_unprinted_number"),
    ("tests/test_top_down_estimation_routes.py", "test_the_row_answers_a_selected_wbs_and_resource"),
    ("tests/test_top_down_estimation_routes.py", "test_save_as_keeps_the_estimate_without_touching_an_activity"),
    ("tests/test_top_down_estimation_routes.py", "test_an_apply_writes_remaining_units_and_proves_nothing_else_moved"),
    ("tests/test_top_down_estimation_routes.py", "test_the_history_list_filters_pages_and_answers_newest_first"),
    ("tests/test_top_down_estimation_routes.py", "test_a_history_apply_replays_the_saved_numbers_against_live_data"),
    ("tests/test_top_down_estimation_routes.py", "test_an_apply_without_the_yes_click_is_refused"),
    ("tests/test_top_down_estimation_routes.py", "test_a_refused_write_leaves_no_history_row_and_no_moved_units"),
    ("tests/test_top_down_estimation_routes.py", "test_the_profile_matrix_decides_a_write_before_the_route_does"),
]
COORDS = [
    ("src/construction_pm/top_down_estimation.py", 686, "def distribute"),
    ("src/construction_pm/top_down_estimation.py", 153, "FUNCTION_POINT_WEIGHTS"),
    ("src/construction_pm/top_down_estimation.py", 160, "FUNCTION_POINT_WEIGHTS_BASIS"),
    ("src/construction_pm/top_down_estimation.py", 400, "class FunctionPointEstimation"),
    ("src/construction_pm/top_down_estimation.py", 351, "class SystemCharacteristics"),
    ("src/construction_pm/top_down_estimation_application.py", 115, "expense"),
    ("src/construction_pm/http/top_down_estimation_routes.py", 252, "history"),
    ("src/construction_pm/deployment/migrations.py", 1824, "top_down"),
    ("apps/web/src/workspace-desktop-shell.ts", 1720, "top-down"),
    ("apps/web/src/main.ts", 4171, "top-down"),
]
NEG = [
    # the Ch.14 contradiction the module docstring claims is "recorded in the acceptance matrix"
    ("docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
     "Adjusted Units = Units * Adjustment"),
]

def read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n").split("\n")

bad = 0
print("== TEST claims ==")
for path, name in TESTS:
    try:
        body = "\n".join(read(path))
    except OSError as e:
        print("MISSING FILE", path, e); bad += 1; continue
    hit = re.search(r"^def %s\b" % re.escape(name), body, re.M)
    print(("ok  " if hit else "RED ") + "%s :: %s" % (path, name),
          "(line %s)" % (body[:hit.start()].count("\n") + 1 if hit else "-"))
    if not hit:
        bad += 1

print("== COORD claims ==")
for path, line, needle in COORDS:
    ls = read(path)
    txt = ls[line - 1] if line - 1 < len(ls) else "<past eof>"
    ok = needle.lower() in txt.lower()
    print(("ok  " if ok else "RED ") + "%s:%d expected %r got %r" % (path, line, needle, txt.strip()[:90]))
    if not ok:
        bad += 1
        # report where it actually is, so the repair is measured not guessed
        for i, t in enumerate(ls, 1):
            if needle.lower() in t.lower():
                print("      first occurrence at %s:%d -> %r" % (path, i, t.strip()[:90]))
                break

print("== NEGATIVE claims (must be absent until this unit adds them) ==")
for path, needle in NEG:
    body = "\n".join(read(path))
    present = needle in body
    print(("RED " if present else "ok  ") + "%s present=%s expected=False" % (path, present))
    if present:
        bad += 1

print("VERDICT claims_red=%d" % bad)
sys.exit(1 if bad else 0)
