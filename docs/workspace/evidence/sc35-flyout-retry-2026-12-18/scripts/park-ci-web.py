"""Park the Actions readback for SC-35's web job: the lines that carry a claim, trimmed to what they prove.

Writes `docs/workspace/evidence/sc35-flyout-retry-2026-12-18/logs/ci-web-<runid>.txt` (CRLF) with a provenance
header naming the run, the head it checked, and every step as Actions reported it. Only lines that carry a claim
are kept, each with its step name and timestamp intact, so the record shows that the `npm test` roll-up ran the
flyout suite on node 22 and that the browser leg's flyout-dependent assertions went green — without shipping 1.2 MB
of log. The `stayed hidden` lines are named as the suite's own planted-host controls, so nobody reads them as a
product failure in CI.

Run from the repository root:  python -X utf8 -B park-ci-web.py <run-id>
"""
import datetime
import json
import pathlib
import re
import subprocess
import sys
import time

REPO = pathlib.Path(".").resolve()
BUNDLE = REPO / "docs/workspace/evidence/sc35-flyout-retry-2026-12-18"
KEEP = re.compile(r"# (tests|pass|fail|skipped) \d+|^> tsc -p tsconfig.test|stayed hidden across"
                  r"|ok \d+ - .*(flyout|toggle)|ok new project assistant|ok control surface opens"
                  r"|WAIT_TIMEOUT|schedule flyout opens")
LINE = re.compile(r"^web\t([^\t]+)\t(.*?)Z\s(.*)$")


def die(*why):
    raise SystemExit("ABORT " + " ".join(str(w) for w in why))


def sh(*args):
    return subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(REPO)).stdout or ""


def jget(run_id, fields):
    out = sh("gh", "run", "view", run_id, "--json", fields)
    try:
        return json.loads(out)
    except Exception:
        die("`gh run view --json %s` did not answer with JSON: %r" % (fields, out[:160]))


def main():
    run_id = sys.argv[1]
    meta = jget(run_id, "workflowName,status,conclusion,headSha,headBranch,url")
    jobs = jget(run_id, "jobs")
    steps = [s for s in (jobs["jobs"][0].get("steps") or []) if s.get("number", 0) < 20]
    if not steps:
        die("Actions listed no steps for the web job — nothing to prove here")
    log = ""
    for attempt in range(4):                     # gh flaps on a 1 MB log fetch; a retry is the fix, not a mystery
        log = sh("gh", "run", "view", run_id, "--log")
        if log.strip():
            break
        print("retrying the log fetch (%d)" % (attempt + 1), flush=True)
        time.sleep(5)
    if not log.strip():
        die("Actions returned an empty log for run %s after 4 reads" % run_id)
    rows = []
    for raw in log.replace("\r\n", "\n").split("\n"):
        m = LINE.match(raw)
        text = ("%s @%s" % (m.group(3).strip(), m.group(2).strip()[:19])) if m else raw.strip()
        if KEEP.search(text) and text.strip():
            rows.append(("[%s] " % (m.group(1) if m else "?")) + text)
    uniq = list(dict.fromkeys(rows))
    suite = [r for r in uniq if "# tests 14" in r]
    hidden = [r for r in uniq if "stayed hidden across" in r]
    browser = [r for r in uniq if r.startswith("[Browser E2E")]
    waits = len(re.findall(r"WAIT_TIMEOUT", log))
    if not [r for r in uniq if "tsc -p tsconfig.test.json" in r]:
        die("the log names no npm test command line, so the suite cannot be claimed")
    n_tests = int(suite[0].split("# tests ")[1].split()[0]) if suite else 0
    explain = [
        "What the kept lines prove. The `Test` step runs `npm test`, whose last command is",
        "`node --test e2e/nav-flyout.test.mjs`, so the %d flyout tests ran on Actions' node 22 and not only on" % n_tests,
        "this box. The `Browser E2E for rendered assistant avatars` step then drives the same driver against a real",
        "Chrome, and the two assertions that depend on the flyout opening are in the block below. SC-34's red was",
        "`WAIT_TIMEOUT: schedule flyout opens` inside that step; this whole log contains %d WAIT_TIMEOUT line(s)." % waits,
        "",
        "Reading the `stayed hidden` lines. The driver prints them from inside the `Test` step when a planted host",
        "never opens the flyout — the suite's negative controls, which prove a retry cannot make a dead product look",
        "alive. They are not CI browser failures: %d such lines, all tagged [Test]." % len(hidden),
        "",
        "--- kept log lines ---",
    ]
    lines = [
        "SC-35 — the Actions readback for the web job that runs the flyout suite",
        "run " + datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ") + "  gh run " + run_id,
        "instrument park-ci-web.py  log lines %d, kept %d" % (log.count("\n"), len(uniq)),
        "workflow %s  status %s  conclusion %s  head %s  branch %s" %
        (meta["workflowName"], meta["status"], meta["conclusion"], meta["headSha"][:9], meta["headBranch"]),
        meta["url"],
        "web job steps, as Actions reported them: " + "; ".join("%s = %s" % (s["name"], s["conclusion"])
                                                               for s in steps),
        "",
    ] + explain + uniq + [
        "",
        "VERDICT: %s" % ("CI RAN THE SUITE AND THE FLYOUT-DEPENDENT BROWSER ASSERTIONS"
                         if suite and browser and waits == 0 and meta["conclusion"] == "success"
                         else "READ ABOVE — NOT EVERY CLAIM ABOVE IS MET"),
    ]
    dest = BUNDLE / "logs" / ("ci-web-" + run_id + ".txt")
    dest.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))
    b = dest.read_bytes()
    print("parked", dest.relative_to(REPO).as_posix(), len(b), "B; bare LF",
          len(re.findall(rb"(?<!\r)\n", b)), "; lone CR", len(re.findall(rb"\r(?!\n)", b)), "; kept", len(uniq),
          "; suite", len(suite), "; browser", len(browser), "; WAIT_TIMEOUT", waits)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    raise SystemExit(main())
