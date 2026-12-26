"""Resolve the two generated-JSON conflicts by union, then let their own tools re-measure.

Both files are machine output over docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv, so a hand-merge is only
allowed to be a *union of what each side legitimately observed*: the captured_at stamps are the sole conflict in
register-evidence-kinds.json, and register-run-claims.json has that plus one block where each side appended a
different CI run at the end of the map. Dropping either run would erase a booking another line already shipped,
so both entries stay, sorted by run id as the file already is, and the later captured_at wins because both sides
re-read the same register afterwards.

The script asserts the resolved text parses as JSON and that every run cited in the merged suite register is
present in the map - the same question register-run-claims.mjs --check asks - so a silent loss shows up here
instead of in a PR gate.
"""
import json
import pathlib
import re
import sys

AUD = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/qa/tools/v26-help-parity-audit")

kinds_path = AUD / "register-evidence-kinds.json"
s = kinds_path.read_bytes().decode("utf-8")
assert s.count("<<<<<<<") == 1, s.count("<<<<<<<")
# Keep the later stamp; both sides only re-measured the same register.
head = re.search(r"<<<<<<< HEAD\r\n(.*?)\r\n=======\r\n(.*?)\r\n>>>>>>> origin/main\r\n", s, re.S)
keep = max(head.group(1), head.group(2))
s = s[: head.start()] + keep + s[head.end():]
kinds_path.write_bytes(s.encode("utf-8"))
kd = json.loads(s)
print("kinds resolved:", kd["rows"], kd["kinds"], kd["captured_at"])

claims_path = AUD / "register-run-claims.json"
s = claims_path.read_bytes().decode("utf-8")
assert s.count("<<<<<<<") == 2, s.count("<<<<<<<")
blocks = re.findall(r"<<<<<<< HEAD\r\n(.*?)\r\n=======\r\n(.*?)\r\n>>>>>>> origin/main\r\n", s, re.S)
head_ts, main_ts = blocks[0]
run_head, run_main = blocks[1]
# The stamp: both sides re-fetched the same API, later wins.
s = s.replace("<<<<<<< HEAD\r\n" + head_ts + "\r\n=======\r\n" + main_ts + "\r\n>>>>>>> origin/main\r\n", head_ts + "\r\n")
# The two runs: the conflict swallowed one entry's closing brace, so the union closes main's entry and lets the
# shared tail close mine, which keeps the file's ascending run-id order (51871587624 before 51879998311).
merged = run_main.rstrip() + "\r\n    },\r\n" + run_head.strip()
s = s.replace("<<<<<<< HEAD\r\n" + run_head + "\r\n=======\r\n" + run_main + "\r\n>>>>>>> origin/main\r\n", merged)
assert "<<<<<<<" not in s and ">>>>>>>" not in s
claims_path.write_bytes(s.encode("utf-8"))
data = json.loads(s)
print("claims resolved:", len(data["runs"]), "runs,", data["captured_at"])

reg = (AUD.parent.parent / "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv").read_bytes().decode("utf-8")
cited = set(re.findall(r"github-actions run (\d+)", reg))
missing = sorted(r for r in cited if r not in data["runs"])
print("register rows:", len([l for l in reg.split("\r\n")[1:] if l]), "cited runs:", len(cited), "missing from map:", missing)
if missing:
    sys.exit("the union lost a cited run - re-run register-run-claims.mjs --fetch")
sys.exit(0)
