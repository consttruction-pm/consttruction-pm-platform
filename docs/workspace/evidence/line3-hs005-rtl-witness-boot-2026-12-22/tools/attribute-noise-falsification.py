r"""HS-005b step 8: falsify the teardown claim against the shape the file actually ships.

The claim object lives inline in the harness's finally, so it cannot be imported. This reads it back out of the
shipped source - the exact `attributeWitnessNoise(...)` call text - and runs it against synthetic reports, which is
what makes the claim's three bounds verifiable rather than asserted in prose:

  A  two resets tagged `teardown` (what CI run 51136112597 recorded) -> judged field empty, both published as claimed
  B  a console error raised during a real scenario                  -> stays unclaimed, the walk still goes red
  C  seven teardown resets against a capacity of six                -> the seventh stays unclaimed
  D  a non-reset console error tagged `teardown`                    -> stays unclaimed (the token binds the claim)
  E  an apiFailure-shaped entry                                    -> untouched; the claim names consoleErrors only
"""
import json, pathlib, re, subprocess

H = pathlib.Path("D:/Temp/line3-hs005-wt/apps/web/e2e/localization-rtl-v26.mjs")
src = H.read_bytes().decode("utf-8").replace("\r\n", "\n")
m = re.search(r"^\s*(attributeWitnessNoise\(report, \"consoleErrors\", \[[\s\S]*?\]\);)$", src, re.M)
assert m, "the attribution call does not resolve in the harness"
CALL = m.group(1)
cap = re.search(r"const TEARDOWN_RESET_CAPACITY = (\d+);", src)
assert cap, "the capacity constant moved"
print("claim text:\n" + CALL)

prog = r"""
import { attributeWitnessNoise } from %(boot)s;
const TEARDOWN_RESET_CAPACITY = %(cap)s;
const CALL = %(call)s;
const RESET = "network: Failed to load resource: net::ERR_CONNECTION_RESET";
function run(label, entries, extra) {
  const report = { consoleErrors: entries.slice(), scenarios: [], exceptions: [], apiFailures: [] };
  const out = eval("(report) => { " + CALL + " return report; }")(report);
  const judged = out.consoleErrors.length;
  const published = { raw: (out.rawConsoleErrors || []).length, claimed: (out.claimedConsoleErrors || []).length };
  console.log([label, "judged=" + judged, "raw=" + published.raw, "claimed=" + published.claimed,
              "clean=" + (judged === 0), "untouched_other_fields=" + JSON.stringify([out.exceptions, out.apiFailures]),
              extra || ""].join(" | "));
}
run("A two teardown resets", [{ scenario: "teardown", text: RESET }, { scenario: "teardown", text: RESET }]);
run("B a real scenario error", [{ scenario: "L03", text: RESET }]);
run("C seven resets, capacity six", Array.from({ length: 7 }, () => ({ scenario: "teardown", text: RESET })));
run("D teardown but not a reset", [{ scenario: "teardown", text: "network: Failed to load resource: net::ERR_INCOMPLETE_CHUNKED_ENCODING" }]);
run("E a live page error beside one reset", [
  { scenario: "teardown", text: RESET },
  { scenario: "L12", text: "rendering: Uncaught (in promise) TypeError: cannot read dir" },
]);
""" % {"boot": json.dumps("./witness-boot.mjs"), "cap": cap.group(1), "call": json.dumps(CALL.replace("attributeWitnessNoise(", "(attributeWitnessNoise)("))}

p = pathlib.Path("D:/Temp/line3-hs005-wt/apps/web/e2e/_hs005_falsify_probe.mjs")
p.write_bytes(prog.replace("\n", "\r\n").encode("utf-8"))
r = subprocess.run(["node", "e2e/_hs005_falsify_probe.mjs"], cwd="D:/Temp/line3-hs005-wt/apps/web",
                   capture_output=True, text=True, timeout=120)
print((r.stdout or "").strip())
print("rc", r.returncode, (r.stderr or "").strip()[:400])
p.unlink()
print("probe removed:", not p.exists())
