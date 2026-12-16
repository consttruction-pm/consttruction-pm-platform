r"""SC-33: prove every injected probe body in projects-scenario-e2e.mjs still parses.

`node --check` proves the probe file parses; it says nothing about the strings handed to
`page.evaluate`, which are assembled from template literals. A dropped backslash there is a runtime
syntax error inside the browser, and the witness would report it as a dead page.

Two steps, because the first checker here was vacuous: the literal is first *resolved* (the outer
parser applies the file's own escape rules, so `\\/` becomes `\/` exactly as the page sees it) and
only then is the resulting text parsed as a function body. Parsing the source text with its
backticks and handing it to `new Function` proves nothing — to that parser the whole body is a
string literal, and it accepts anything.

The control is the same shape as the defect the check exists to catch: a real body is resolved, one
closing bracket is removed from the resolved text, and the checker must convict it while still
reporting every untouched body as clean.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def checkout_with_probe(start: Path):
    """The nearest directory above `start` that holds the probe, so the committed copy needs no argument."""
    for candidate in [start, *start.parents]:
        if (candidate / "apps" / "web" / "e2e" / "projects-scenario-e2e.mjs").is_file():
            return candidate
    return None


# No checkout is named here: the committed copy lives under docs/workspace/evidence/<unit>/scripts/, and walking up
# from it, or from the current directory, finds whichever tree this run is meant to prove.
base = checkout_with_probe(Path(__file__).resolve().parent) or checkout_with_probe(Path.cwd())
if base is None:
    raise SystemExit("ABORT no checkout holding the probe above this script or the current directory")
PROBE = Path(sys.argv[1]) if len(sys.argv) > 1 else base / "apps" / "web" / "e2e" / "projects-scenario-e2e.mjs"
if not PROBE.is_file():
    raise SystemExit("ABORT no probe at %s" % PROBE)

# Scratch goes to the system temp dir unless the lane points it elsewhere, so running the committed copy under
# docs/workspace/evidence never leaves an untracked file in a worktree.
TMP = Path(os.environ.get("CUBI_SCRATCH") or (Path(tempfile.gettempdir()) / "cubi-sc33-bodies"))
TMP.mkdir(parents=True, exist_ok=True)

text = PROBE.read_text(encoding="utf-8")
bodies = re.findall(r"\.evaluat\w*\(\s*(`(?:\\.|[^`\\])*`)", text)
waits = re.findall(r"\.waitFor\(\s*(`(?:\\.|[^`\\])*`)", text)
print("evaluate bodies %d, waitFor expressions %d" % (len(bodies), len(waits)))

holes = re.compile(r"\$\{[^{}]*(?:\{[^{}]*\}[^{}]*)?\}")
items = []
unresolved = []
for index, raw in enumerate(bodies + waits):
    filled = holes.sub('${"__HOLE__"}', raw)
    if "${" in re.sub(r'\$\{"__HOLE__"\}', "", filled):
        unresolved.append(index)
    items.append({"index": index, "literal": "return " + filled,
                  "head": re.sub(r"\s+", " ", filled)[:90]})
if unresolved:
    print("NESTED-HOLE BODIES (parsed by hand, not silently): %s" % unresolved)

DRIVER = r"""
const fs = require('fs');
const items = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
let execBad = 0, parseBad = 0, resolved = 0;
const texts = new Map();
for (const it of items) {
  let s;
  try {
    s = new Function(it.literal)();          // step 1: the file's own escapes, as the page sees them
  } catch (e) {
    execBad += 1;
    console.log('LITERAL-FAIL ' + it.index + ': ' + e.message + ' :: ' + it.head);
    continue;
  }
  texts.set(it.index, s);
  try {
    new Function(s);                          // step 2: the injected text is a program
    resolved += 1;
  } catch (e) {
    parseBad += 1;
    console.log('BAD ' + it.index + ': ' + e.message + ' :: ' + it.head);
  }
}
console.log('clean=' + resolved + ' parseBad=' + parseBad + ' literalBad=' + execBad);
process.exit(execBad || parseBad ? 1 : 0);
"""
js = TMP / "resolve-and-parse.js"
js.write_text(DRIVER, encoding="utf-8")
data = TMP / "bodies.json"
data.write_text(json.dumps(items), encoding="utf-8")

run = subprocess.run(["node", str(js), str(data)], capture_output=True, text=True,
                     encoding="utf-8", errors="replace")
print(run.stdout.strip()[:3000])
print(run.stderr.strip()[:400])
if run.returncode != 0:
    print("VERDICT: PROBE BODY SYNTAX ERROR")
    sys.exit(1)
real_totals = [line for line in run.stdout.splitlines() if line.startswith("clean=")][0]

# Control, and it has to be the defect this checker exists to catch: one backslash dropped from a
# `\\/` in a body's regex, which is what a template literal turns into a premature regex and a
# syntax error inside the page. A planted "))))" would only prove that Node parses, which is not the
# claim. The run that carries the broken body must convict it and leave every other body clean.
BS = chr(92)
victim = next((it for it in items if (BS * 2 + "/") in it["literal"] and "/.test(" in it["literal"]), None)
if not victim:
    print("VERDICT: NO CONTROL CANDIDATE — no body carries a `\\/` regex, so this class is unproved")
    sys.exit(1)
broken_items = [dict(it) for it in items]
for it in broken_items:
    if it["index"] == victim["index"]:
        it["literal"] = it["literal"].replace(BS * 2 + "/", BS + "/", 1)
control_data = TMP / "bodies-control.json"
control_data.write_text(json.dumps(broken_items), encoding="utf-8")
second = subprocess.run(["node", str(js), str(control_data)], capture_output=True, text=True,
                        encoding="utf-8", errors="replace")
convicted = ("BAD %d:" % victim["index"]) in second.stdout
control_totals = [line for line in second.stdout.splitlines() if line.startswith("clean=")]
one_short = control_totals and control_totals[0] == "clean=%d parseBad=1 literalBad=0" % (len(items) - 1)
print("control victim: body %d (%s)" % (victim["index"], victim["head"][:60]))
print("control output: %s" % (second.stdout.strip()[:400]))
print("real totals:    %s" % real_totals)
print("VERDICT: %s" % ("PROBE BODIES PARSE" if convicted and one_short
                       else "CONTROL REFUSED — the checker is not proving what it claims"))
sys.exit(0 if (convicted and one_short) else 1)

