# -*- coding: utf-8 -*-
"""Smoke the re-wired fixture before writing claims against it: does the composed app still answer GET,
and does the baseline half appear? Imports the test module directly so one app build is enough."""

import importlib.util
import json
import sys

sys.path.insert(0, "src")
sys.path.insert(0, "tests")
spec = importlib.util.spec_from_file_location("test_summarize", "tests/test_summarize.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["test_summarize"] = mod
spec.loader.exec_module(mod)

plain = mod._fixture()
status, cat = mod._call(plain["app"], "GET", mod.SUMMARIZE)
print("plain GET:", status, json.dumps(cat["project_baseline"], sort_keys=True), cat["baseline_rollup"])

wired = mod._fixture(baseline=True)
status, cat = mod._call(wired["app"], "GET", mod.SUMMARIZE)
print("wired GET:", status, json.dumps(cat["project_baseline"], sort_keys=True))

status, res = mod._call(wired["app"], "POST", mod.SUMMARIZE, body={})
print("wired POST:", status, {k: res[k] for k in ("baseline_read", "baseline_notes", "baseline_rows_written", "rows_written", "baseline_source_kinds") if k in res}, res.get("errors"))
