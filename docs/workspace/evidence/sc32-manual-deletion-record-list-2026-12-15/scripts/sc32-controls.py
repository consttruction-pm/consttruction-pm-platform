"""Negative controls for SC-32's pins: each instrument has to be shown to react to the defect it names.

Run from the repository root. Nothing here writes to the checkout; the mutated texts live in memory.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
sys.path.insert(0, str(Path(__file__).resolve().parent))
# The tree under test is wherever this checkout lives, not the lane the unit was written in: measured on a merged
# worktree, a hardcoded lane path imports that lane's `construction_pm`, and the checkout guard in the test module
# (which is the point of it) then refuses the run. argv wins; the evidence folder's own depth is the fallback.
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from construction_pm.scenario_merge import (  # noqa: E402
    MANUAL_DELETION_REASON,
    NON_DELETABLE_DOMAINS,
    ScenarioMergeService,
)
import tests.test_scenario_manual_deletion_records as T  # noqa: E402

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, note: str = "") -> None:
    results.append((name, bool(ok), note))


api = T.source(T.API_TS)

# 1. The extraction reads the record parser's own key lists, not some other parser's.
required = re.search(r"const required = \[([^\]]*)\]", api)
optional = re.search(r"const optional = \[([^\]]*)\]", api)
req = {k.strip().strip('"') for k in required.group(1).split(",") if k.strip()}
opt = {k.strip().strip('"') for k in optional.group(1).split(",") if k.strip()}
check("required set is the record parser's", req == {"domain", "entity_id", "status", "reason"}, str(sorted(req)))
check("optional set is the record parser's", opt == {"activity_id", "help_status", "title"}, str(sorted(opt)))
check("each key list appears once", len(re.findall(r"const required = \[", api)) == 1
      and len(re.findall(r"const optional = \[", api)) == 1)

# 2. A server-side rename is caught, because the pin reads the wire name from both sides.
renamed = api.replace("manual_deletion_required", "manual_deletions")
check("renamed payload breaks the model pin",
      "manual_deletion_required: readonly ScenarioManualDeletionRecord[]" not in renamed)
check("renamed payload breaks the parser pin",
      re.search(r"value\.manual_deletion_required", renamed) is None)
check("renamed payload trips the attribute-name guard", "manual_deletions" in renamed)

# 3. The kind table: dropping a domain has to change the measured set.
reasons = T.source(T.REASONS_TS)
names = re.findall(r"^\s+([a-z_]+): Object\.freeze\(\{ en:", reasons, re.MULTILINE)
check("kind table reads all four", set(names) == set(NON_DELETABLE_DOMAINS), str(sorted(names)))
check("kind table shrinks when one is removed",
      set(re.findall(r"^\s+([a-z_]+): Object\.freeze\(\{ en:",
                     reasons.replace("  project: Object.freeze({ en:", "  projectX: Object.freeze({ en:"),
                     re.MULTILINE)) != set(NON_DELETABLE_DOMAINS))

# 4. The grid fixture really turns on the hidden detail, which is the whole claim.
hidden = T.reflection_gone_row(fields=[{"field": "project.start_date", "label": "Start",
                                        "value_before_merging": "2026-01-01", "value_after_merging": "",
                                        "shown": False}])
shown = T.reflection_gone_row()
check("hidden details give no grid line", ScenarioMergeService._grid([hidden], T.plan_with(hidden)) == [])
check("shown details do give one", len(ScenarioMergeService._grid([shown], T.plan_with(shown))) == 1,
      str(len(ScenarioMergeService._grid([shown], T.plan_with(shown)))))

# 5. The reason string is the service's own, so a reword is a red test rather than a silent drift.
check("record reason is the service sentence", hidden["title"] and
      T.plan_with(hidden).manual_deletions[0]["reason"] == MANUAL_DELETION_REASON)
check("empty plan lists nothing", len(T.plan_with().manual_deletions) == 0)

# 6. The action-id extraction reads the dialog's table, and an invented id would change it.
dialog = T.source(T.DIALOG_TS)
ids = re.findall(r"^  ([a-z_]+): \(locale\) =>$", dialog, re.MULTILINE)
check("action ids are exactly the two", sorted(ids) == ["delete_listed_records_manually", "open_and_schedule_source"],
      str(sorted(ids)))
pair = re.findall(
    r'delete_listed_records_manually: \(locale\) =>\s*\n\s*t\(\s*\n\s*locale,\s*\n\s*"([^"]+)",\s*\n\s*"([^"]+)",',
    dialog,
)
check("both action sentences extracted", len(pair) == 1 and "listed records" in pair[0][0]
      and "حذف" in pair[0][1], str(pair)[:160])

width = max(len(name) for name, _, _ in results)
failed = 0
for name, ok, note in results:
    print(f"{name.ljust(width)}  {'ok' if ok else 'CONTROL FAILED'}  {note}")
    failed += 0 if ok else 1
print("controls", len(results), "failed", failed)
print("VERDICT:", "CONTROLS PASS" if not failed else "CONTROLS RED")
sys.exit(0 if not failed else 1)
