"""SC-33 — say what an S15 witness run actually proves, and never let an environment death masquerade as a product red.

The probe's own top-level handler prints one line for every failure it cannot handle:

    E2E FAILED: ${error?.message ?? error}

A page whose warning list is wrong and a browser that was killed by memory pressure therefore arrive in the same
shape, and the ledger's sentence — "N scenarios passed, the warning surface was witnessed" — is exactly where that
ambiguity would be invisible. So this classifier reads the three views of the same run (the e2e log, the queue log
that knows the RAM state, and the evidence JSON the browser wrote) and returns one of five verdicts with its reasons:

  PASS             the run reached `ALL SCENARIOS PASSED`, S15 is a passing record, and both screenshots are there
  PRODUCT RED      a scenario row failed on a rendered page — this unit's code is what the log is talking about
  ENVIRONMENT STOP the process died with a browser/protocol-level message and no scenario ever reported a failure
  INCOMPLETE       no verdict at all: the log stops mid-run, which is what a stopped background task looks like
  NOT RUN          there is no lane log, or the file is a preflight/guard reading rather than a browser run

The conservative direction is deliberate: a timeout waiting for a selector counts as PRODUCT RED, because the usual
reason a selector never appears is that the feature does not render it. Only a process-level death — closed target,
crashed page, protocol error, killed socket — is allowed to be blamed on the host, and even then the verdict says
"rerun", never "green".

Run: py classify-sc33-e2e.py            # reads today's artifacts
     py classify-sc33-e2e.py --selftest # plants every state, including the ones that must NOT be excused
     py classify-sc33-e2e.py --live <cubi-gates dir>     # a queue on another root (the staging tool uses this)
     py classify-sc33-e2e.py --bundle <unit evidence dir> # the committed logs/ folder, so a reviewer can re-judge
"""
import json
import pathlib
import re
import sys

G = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates")


def _paths():
    a = sys.argv
    if "--live" in a:
        d = pathlib.Path(a[a.index("--live") + 1]) / "sc33-witness-build"
        return d / "sc33-probe.log", d / "sc33-watch.log", d / "projects-scenario-evidence.json"
    if "--bundle" in a:
        d = pathlib.Path(a[a.index("--bundle") + 1]) / "logs"
        return (d / "e2e-sc33-run.log", d / "sc33-watch.log", d / "projects-scenario-evidence.json")
    return G / "sc33-witness-build" / "sc33-probe.log", G / "sc33-witness-build" / "sc33-watch.log", \
        G / "sc33-witness-build" / "projects-scenario-evidence.json"


E2E, WATCH, JSONF = _paths()

# Process-level death: nothing reached a page assertion. A selector timeout is NOT here, on purpose.
# Playwright's own words for a dead browser are "Target page, context or browser has been closed", so the phrase has to
# be matched as it ships: the first version of this pattern had only "target closed" and the planted death case was
# filed as a product red — the selftest caught it, which is the whole reason it exists.
INFRA = re.compile(r"(target( page, context or browser)? (has been )?closed|browser (has (been )?)?(disconnected|closed)|"
                   r"page crash|crashed|protocol error|session closed|ECONNRESET|EPIPE|ENOMEM|out of memory|"
                   r"array buffer|killed|spawn .* ENOENT|pipe is being closed)", re.I)
ROWS = re.compile(r"^\s+(PASS|FAIL|SKIP) (S\d+[a-z]?)\.", re.M)


def classify(e2e, watch, data):
    """Return (verdict, reasons, evidence). `e2e` is the run log, `watch` the queue log, `data` the parsed JSON or None."""
    reasons = []
    if e2e is None:
        return "NOT RUN", ["no e2e log at all — the witness has not been armed"], []
    if re.search(r"^NOTE\b.*preflight", e2e, re.M):
        return "NOT RUN", ["the file declares itself a preflight/guard reading, not a browser run"], \
               [l for l in e2e.splitlines() if l.startswith("NOTE")][:1]
    rows = ROWS.findall(e2e)
    passed = sorted({i for s, i in rows if s == "PASS"})
    failed = sorted({i for s, i in rows if s == "FAIL"})
    done = "ALL SCENARIOS PASSED" in e2e
    fail_line = [l for l in e2e.splitlines() if l.startswith("E2E FAILED:")]

    if failed:
        return "PRODUCT RED", ["scenario row(s) %s failed on a rendered page" % ",".join(failed),
                               "%d scenario rows passed before it" % len(passed)], \
               [l.strip()[:110] for l in e2e.splitlines() if re.match(r"^\s+FAIL ", l)][:3]
    if done:
        if data is None:
            return "INCOMPLETE", ["the log says the scenarios passed but the evidence JSON cannot be read, "
                                 "so the run has no second view"], []
        s15 = [s for s in data.get("scenarios", []) if s.get("id") == "S15"]
        shots = json.dumps(data.get("screenshots", []))
        want = [w for w in ("s15-warnings-in-english", "s15-warnings-in-persian") if w not in shots]
        if not s15 or s15[0].get("status") != "pass":
            return "INCOMPLETE", ["the log reached its end but the JSON carries no passing S15 record"], []
        if want:
            return "INCOMPLETE", ["S15 passed without screenshot(s): %s" % ",".join(want)], []
        return "PASS", ["%d scenario rows, all passing, both S15 screenshots recorded" % len(passed)], \
               ["gitHead %s" % (data.get("gitHead") or "")[:9]]
    if fail_line:
        msg = fail_line[-1]
        if INFRA.search(msg) or INFRA.search(e2e[-4000:]):
            ram = [l for l in (watch or "").splitlines() if "free=" in l]
            low = [l for l in ram[-15:] if re.search(r"free=([0-9.]+)GB", l) and float(re.search(r"free=([0-9.]+)GB", l).group(1)) < 2.66]
            return "ENVIRONMENT STOP", ["the failure line is process-level: %s" % msg[:120],
                                        "no scenario ever reported a failure",
                                        "queue log: %d/%d of its last fifteen reads were under the 2.66 GB floor"
                                        % (len(low), len(ram))], \
                                        [msg[:160], (ram[-1] if ram else "no queue reads recorded")]
        return "PRODUCT RED", ["the run failed on an assertion, not on the host: %s" % msg[:120],
                              "%d scenario rows passed and none failed before the message" % len(passed)], \
                              [msg[:160]]
    tail = [l for l in e2e.splitlines() if l.strip()][-1] if e2e.strip() else "(empty log)"
    return "INCOMPLETE", ["no chain verdict and no failure line: the run stopped mid-scenario"], \
           ["last line: %s" % tail[:120], "%d scenario rows recorded so far" % len(rows)]


def read():
    e2e = E2E.read_text(encoding="utf-8", errors="replace") if E2E.is_file() else None
    watch = WATCH.read_text(encoding="utf-8", errors="replace") if WATCH.is_file() else ""
    data = None
    if JSONF.is_file():
        try:
            data = json.loads(JSONF.read_text(encoding="utf-8"))
        except Exception:
            data = None
    return e2e, watch, data


def selftest():
    seven = "".join("  PASS S%d. ok\n" % i for i in range(1, 8))
    good_json = {"gitHead": "a" * 40, "scenarios": [{"id": "S15", "status": "pass"}],
                 "screenshots": ["s15-warnings-in-english", "s15-warnings-in-persian"]}
    low_watch = "".join("2026-12-16T07:%02d:00Z WAIT free=1.40GB load=80%% floor=2.66 streak=0\n" % i for i in range(15))
    cases = [
        # verdict, label, e2e, watch, json
        ("PASS", "clean run", seven + "  PASS S15. warnings witnessed\n\nALL SCENARIOS PASSED\n", "", good_json),
        ("PRODUCT RED", "a scenario row failed", seven + "  FAIL S15. expected 3 warnings, got 0\n"
         + "E2E FAILED: expected 3 warnings, got 0\n", "", None),
        # The trap this whole file exists for: a dead browser must not be filed as a product failure...
        ("ENVIRONMENT STOP", "browser died under pressure",
         "  PASS S1. ok\n  PASS S2. ok\n--- S15 open the preview\n"
         + "E2E FAILED: Target page, context or browser has been closed\n", low_watch, None),
        # ...but a selector that never appears IS the product's problem, even though it times out.
        ("PRODUCT RED", "selector timeout is not an excuse",
         "  PASS S1. ok\nE2E FAILED: Timeout 30000ms exceeded waiting for selector [data-scenario-warning]\n",
         low_watch, None),
        ("INCOMPLETE", "stopped mid-run", "  PASS S1. ok\n  PASS S2. ok\n--- S3 open the preview\n", "", None),
        ("INCOMPLETE", "passed but no screenshot", seven + "  PASS S15.\n\nALL SCENARIOS PASSED\n", "",
         {"gitHead": "b" * 40, "scenarios": [{"id": "S15", "status": "pass"}], "screenshots": []}),
        ("INCOMPLETE", "passed but no S15 record", seven + "\nALL SCENARIOS PASSED\n", "",
         {"gitHead": "c" * 40, "scenarios": [{"id": "S1", "status": "pass"}], "screenshots": ["x"]}),
        ("NOT RUN", "preflight declares itself",
         "2026-12-16T05:20Z PREFLIGHT ok\nNOTE 2026-12-16T05:26Z superseded: this file is a --preflight reading\n",
         "", None),
        ("NOT RUN", "no lane at all", None, "", None),
        # Both views disagreeing is not a pass: the JSON is the browser's own record.
        ("INCOMPLETE", "log passed, json unreadable", "  PASS S15.\nALL SCENARIOS PASSED\n", "", None),
        # Precedence control: a real assertion failure followed by a dead browser stays a product red. A classifier
        # that looked only at the last line would excuse the failure.
        ("PRODUCT RED", "assertion first, then the browser dies",
         "  FAIL S15. expected the Persian note to keep the count\n"
         + "E2E FAILED: Target page, context or browser has been closed\n", low_watch, None),
        # And the same infrastructure phrase inside an assertion's own text must not flip the verdict.
        ("PRODUCT RED", "the word closed inside a message",
         "  FAIL S9. the dialog was closed but the row stayed\n", low_watch, None),
    ]
    bad = 0
    for want, label, e2e, watch, data in cases:
        got, why, ev = classify(e2e, watch, data)
        ok = got == want
        bad += 0 if ok else 1
        print("%-16s want=%-16s got=%-16s %s | %s" % ("case", want, got, "OK" if ok else "WRONG", label))
        for r in why:
            print("       . %s" % r[:150])
        if not why:
            bad += 1
            print("       ! a verdict with no reason is not a verdict")
    print("CLASSIFY SELFTEST %s (%d states, %d wrong)" % ("PASS" if bad == 0 else "FAIL", len(cases), bad))
    # The exit code is the instrument's verdict for a shell. The first version of this line read `0 if bad else 1`,
    # which exited 0 on a FAIL and 1 on a PASS — exactly the inversion that makes a chained gate trust a red.
    return 0 if bad == 0 else 1


if "--selftest" in sys.argv:
    sys.exit(selftest())

e2e, watch, data = read()
verdict, why, ev = classify(e2e, watch, data)
print("reading: %s | %s | %s" % (E2E, WATCH.name, JSONF.name))
print("sources: e2e=%s (%d B) | watch=%s (%d B) | json=%s"
      % (E2E.name, E2E.stat().st_size if E2E.is_file() else -1,
         WATCH.name, WATCH.stat().st_size if WATCH.is_file() else -1,
         "parsed" if data else "absent"))
print("VERDICT: %s" % verdict)
for r in why:
    print("  - %s" % r)
for l in ev:
    print("  . %s" % l)
sys.exit(0 if verdict == "PASS" else 1)
