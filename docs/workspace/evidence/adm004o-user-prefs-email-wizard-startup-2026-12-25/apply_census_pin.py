"""Pin ADM-004o's scenario count in the line-5 closure census.

Usage: py -3 -u apply_census_pin.py <run-id> <full-sha>
Inserts the pin after global-change-v26's, in that block's own comment dialect, and refuses
if the anchor is not exactly the shape this unit's booking left it in.
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"D:\CUBI\Documents\GitHub\cubi-line1-pub001\docs\qa\tools\v26-help-parity-audit\line5-closure-census.mjs"
run, head = sys.argv[1], sys.argv[2]
short = head[:9]

BLOCK = """      // ADM-004o books its own row the same way: the harness is new, so the ledger line arrived empty under
      // the WS-009/WS-010 rule and scenario-register-row-sync.mjs --apply wrote it from the downloaded artifact.
      // This is the scenario count that green CI artifact stamped - run RUN on SHORT, 6 pass / 0 fail,
      // 0 exceptions / consoleErrors / apiFailures, prefWrites 0, gitHead == testedCodeSha - and the walk got
      // there on a third dispatch: 51697010928 reddened on an invented payload count, 51710082632 on a window
      // tab the walk had never opened. A re-run that loses a leg turns this file red instead of leaving the
      // ledger's VERIFIED unguarded.
      "adm004o-user-prefs-email-wizard-startup-v26": "6",
""".replace("RUN", run).replace("SHORT", short)

ANCHOR = '      "global-change-v26": "15",\n'

raw = open(PATH, "rb").read().decode("utf-8")
crlf = "\r\n" in raw
text = raw.replace("\r\n", "\n")
if '"adm004o-user-prefs-email-wizard-startup-v26"' in text:
    raise SystemExit("the census already pins ADM-004o")
if text.count(ANCHOR) != 1:
    raise SystemExit("the global-change-v26 pin is not the single anchor this script reads")
out = text.replace(ANCHOR, ANCHOR + BLOCK.rstrip("\n") + "\n")
open(PATH, "wb").write((out.replace("\n", "\r\n") if crlf else out).encode("utf-8"))
print("patched census pin (run %s, head %s, crlf=%s)" % (run, short, crlf))
