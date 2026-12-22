r"""HS-005b step 8b: prove the new counter/array refusal fires on the shape run 51139261638 actually shipped.

Extracts the consistency loop verbatim from the harness and runs it over five reports. Only A may throw:

  A the shipped defect - `counts.consoleErrors=2` beside an empty judged array.
  B attribution and counters written together, everything at zero.
  C a console error nobody claimed, counted where it stands.
  D the same disagreement in `exceptions`, so a loop narrowed to `consoleErrors` cannot pass.
  E a field `report.counts` never wrote, so a renamed counter cannot pass either.

B and C must stay silent: the guard refuses an inconsistent artifact, it does not refuse a dirty one.
"""
import json, pathlib, re, subprocess

H = pathlib.Path("D:/Temp/line3-hs005-wt/apps/web/e2e/localization-rtl-v26.mjs")
src = H.read_bytes().decode("utf-8").replace("\r\n", "\n")
m = re.search(r"^(\s*for \(const field of \[\"exceptions\", \"consoleErrors\", \"apiFailures\"\]\) \{[\s\S]*?\n    \})$", src, re.M)
assert m, "the consistency loop does not resolve in the harness"
LOOP = m.group(1).strip()
print("loop text:\n" + LOOP)

prog = """
function check(report) {
  try {
    eval(%(loop)s + "");
    return "no throw";
  } catch (e) {
    return "THREW " + e.message;
  }
}
const RESET = { scenario: "teardown", text: "network: Failed to load resource: net::ERR_CONNECTION_RESET" };
console.log("A the shipped defect (counters raw, array attributed): " + check(
  { counts: { exceptions: 0, consoleErrors: 2, apiFailures: 0 }, exceptions: [], consoleErrors: [], apiFailures: [] }));
console.log("B attributed and counted together:                    " + check(
  { counts: { exceptions: 0, consoleErrors: 0, apiFailures: 0 }, exceptions: [], consoleErrors: [], apiFailures: [] }));
console.log("C an unclaimed error counted where it stands:         " + check(
  { counts: { exceptions: 0, consoleErrors: 1, apiFailures: 0 }, exceptions: [], consoleErrors: [RESET], apiFailures: [] }));
console.log("D a disagreement outside consoleErrors (exceptions):   " + check(
  { counts: { exceptions: 1, consoleErrors: 0, apiFailures: 0 }, exceptions: [], consoleErrors: [], apiFailures: [] }));
console.log("E a counter the report never wrote:                    " + check(
  { counts: { consoleErrors: 0, apiFailures: 0 }, exceptions: [], consoleErrors: [], apiFailures: [] }));
""" % {"loop": json.dumps(LOOP)}

p = pathlib.Path("D:/Temp/line3-hs005-wt/apps/web/e2e/_hs005_consistency_probe.mjs")
p.write_bytes(prog.replace("\n", "\r\n").encode("utf-8"))
r = subprocess.run(["node", "e2e/_hs005_consistency_probe.mjs"], cwd="D:/Temp/line3-hs005-wt/apps/web",
                   capture_output=True, text=True, timeout=120)
print((r.stdout or "").strip())
print("rc", r.returncode, (r.stderr or "").strip()[:200])
p.unlink()
print("probe removed:", not p.exists())
