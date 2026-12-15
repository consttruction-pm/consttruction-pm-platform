"""SC-30 — census of the working tree as it stands (post prose edit), and the fix-log's own contribution."""
import collections
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1])
spec = importlib.util.spec_from_file_location(
    "cks30w", os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py"))
mod = importlib.util.module_from_spec(spec)
sys.modules["cks30w"] = mod
spec.loader.exec_module(mod)
corpus = mod.Corpus(os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt"))
files, rows, skipped = mod.scan(corpus, ROOT, "v3")
c = collections.Counter(r["kind"] for r in rows)
blind = sum(v for k, v in c.items() if k in ("NO-QUOTE", "NOT-IN-CORPUS"))
print("working tree rows %d files %d %s blind %d" % (len(rows), len(files), dict(sorted(c.items())), blind))
fl = [r for r in rows if r["rel"] == "docs/audit/fix-log-scenario.md"]
fc = collections.Counter(r["kind"] for r in fl)
print("fix-log rows %d blind %d %s" % (len(fl), sum(v for k, v in fc.items() if k in ("NO-QUOTE", "NOT-IN-CORPUS")), dict(sorted(fc.items()))))
q = ["src/construction_pm/http/scenario_routes.py", "src/construction_pm/scenario_merge.py",
     "src/construction_pm/scenario_diff.py", "apps/web/src/scenario-api.ts", "apps/web/src/scenario-merge-dialog.ts",
     "apps/web/src/scenario-api.test.ts", "apps/web/src/scenario-difference-report.test.ts",
     "apps/web/e2e/projects-scenario-e2e.mjs", "apps/web/e2e/projects-scenario-menu-state-e2e.mjs",
     "tests/test_scenario_merge.py", "tests/test_scenario_diff.py", "tests/test_scenario_http_routes.py",
     "tests/test_scenario_service.py"]
qb = sum(1 for r in rows if r["rel"] in q and r["kind"] in ("NO-QUOTE", "NOT-IN-CORPUS"))
print("thirteen quoted files blind %d" % qb)
