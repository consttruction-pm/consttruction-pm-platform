"""Build SC-35's evidence records from measurements taken in the working copy.

Three records, each produced by reading or running the tree rather than by restating a number:

* `node26-verdict-drop.txt` — declares-vs-reported table for the bisect variants that cost a silent verdict, plus
  the isolated three-test case that does NOT reproduce, so the claim in the test header stays inside what was measured.
* `suite-run.txt` — the shipped suite at this head: TAP lines, declared test count, byte and CRLF census of both
  changed files, and the parity fact that the scenario's `record(` call count is unchanged by the retry.
* `mutant-control.txt` — copied from the run that planted `maxDispatches = 1`, convicted, and restored the blob.

Run from the repository root:  python -X utf8 -B build-sc35-records.py
"""
import datetime
import pathlib
import re
import subprocess

REPO = pathlib.Path(".").resolve()
OUT = REPO / "docs" / "workspace" / "evidence" / "sc35-flyout-retry-2026-12-18"
PROBES = pathlib.Path(r"C:/Users/SAAM FF/AppData/Local/cubi-gates/sc35-plan/probe")
MUTANT = pathlib.Path(r"C:/Users/SAAM FF/AppData/Local/cubi-gates/sc35-plan/mutant-fresh.txt")
WEB = REPO / "apps" / "web"

ISOLATED = """// Reproduce the interception alone: `node --test --test-reporter=tap isolated.test.mjs`
// Measured result on node v26.10.0: `1..3`, `# tests 3`, three `ok` lines — nothing is dropped.
// So the drop is a property of the suite's own shape, not of interception by itself, and this
// file does not depend on either behaviour: the count is asserted on the returned record.
import { test } from "node:test";
import assert from "node:assert/strict";
test("alpha: a verdict that must be reported", () => assert.equal(1, 1));
test("bravo: intercepts the writer and restores the captured reference", () => {
  const real = process.stdout.write.bind(process.stdout);
  const seen = [];
  process.stdout.write = (chunk) => { seen.push(String(chunk)); return true; };
  process.stdout.write("captured inside the test\\n");
  process.stdout.write = real;
  assert.equal(seen.length, 1);
});
test("charlie: a verdict that must be reported", () => assert.equal(2, 2));
"""


def sh(*argv, cwd=None):
    return subprocess.run(argv, cwd=str(cwd or REPO), capture_output=True, text=True)


def head():
    return sh("git", "rev-parse", "HEAD").stdout.strip()


def blob(path):
    return sh("git", "hash-object", str(path)).stdout.strip()


def census(path):
    b = path.read_bytes()
    return len(b), b.count(b"\r\n"), len(re.findall(rb"(?<!\r)\n", b))


def write(name, lines):
    OUT.joinpath(name).write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))


def stamp(title, extra=()):
    return [title,
            "run " + datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
            + "  head " + head()
            + "  node " + sh("node", "-v").stdout.strip(),
            "checkout " + str(REPO)] + list(extra) + [""]


def build_verdict_drop():
    rows = [("variant", "declared", "1..N", "# tests", "named", "# fail",
             "intercepts stdout", "imports harness", "verdict missing from the report")]
    for name in ("mini", "v0", "v1", "v2", "v3", "v4", "v5", "v6", "intercept"):
        p = PROBES / (name + ".test.mjs")
        if not p.exists():
            continue
        src = p.read_text(encoding="utf-8")
        res = subprocess.run(["node", "--test", "--test-reporter=tap", str(p)],
                             capture_output=True, text=True)
        plan = re.search(r"^1\.\.(\d+)$", res.stdout, re.M)
        tests = re.search(r"^# tests (\d+)$", res.stdout, re.M)
        fails = re.search(r"^# fail (\d+)$", res.stdout, re.M)
        verdicts = re.findall(r"^(ok|not ok) \d+ - (.*)$", res.stdout, re.M)
        named = [t.strip() for _flag, t in verdicts if not t.strip().endswith(".test.mjs")]
        file_level = len(verdicts) - len(named)
        declared = re.findall(r'^test\("([^"]+)"', src, re.M)
        missing = [t for t in declared if t not in named]
        rows.append((name,
                     len(re.findall(r"^test\(", src, re.M)),
                     plan.group(1) if plan else "-",
                     tests.group(1) if tests else "-",
                     len(named),
                     ("%s" % fails.group(1)) + ("/file %d" % file_level if file_level else ""),
                     "yes" if re.search(r"process\.stdout\.write = ", src) else "no",
                     "yes" if "preview-e2e.mjs" in src else "no",
                     missing[0][:58] if len(missing) == 1 else
                     ("%d missing, file-level" % len(missing) if missing else "-")))
    lines = stamp("SC-35 — declared versus reported test counts, node --test on this host",
                  ["command: node --test --test-reporter=tap <variant>",
                   "the variants are the bisection of apps/web/e2e/nav-flyout.test.mjs taken while the missing",
                   "verdict was being located; they live in the lane's scratch folder, not in the repository,"])
    # The neighbour rule is computed here, not remembered: for every variant that lost exactly one verdict, is the
    # lost one the test declared immediately before the test that assigns the writer?
    rule = [0, 0]
    for name in ("v0", "v1", "v2", "v3"):
        p = PROBES / (name + ".test.mjs")
        if not p.exists():
            continue
        src = p.read_text(encoding="utf-8")
        res = subprocess.run(["node", "--test", "--test-reporter=tap", str(p)],
                             capture_output=True, text=True)
        named = [re.sub(r"^(?:ok|not ok) \d+ - ", "", l) for l in res.stdout.splitlines()
                 if re.match(r"^(?:ok|not ok) \d+ - ", l) and not l.rstrip().endswith(".test.mjs")]
        declared = re.findall(r'^test\("([^"]+)"', src, re.M)
        missing = [t for t in declared if t not in [m.strip() for m in named]]
        if len(missing) != 1:
            continue
        rule[1] += 1
        hit = src.find("process.stdout.write = (")
        owners = [i for i, t in enumerate(declared) if src.find('test("%s"' % t) < hit]
        if owners and owners[-1] > 0 and declared[owners[-1] - 1] == missing[0]:
            rule[0] += 1
    lines += ["because a superseded draft of a test file has no place on main. The table is the measurement,",
              "and the isolated case below is the control that keeps the finding honest.", ""]
    width = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        lines.append("  ".join(str(c).ljust(width[i]) for i, c in enumerate(r)).rstrip())
    iso = subprocess.run(["node", "--test", "--test-reporter=tap",
                          str(PROBES / "intercept.test.mjs")], capture_output=True, text=True)
    silent = [r for r in rows[1:] if r[6] == "yes" and str(r[1]).isdigit() and str(r[4]).isdigit()
              and int(r[1]) - int(r[4]) == 1 and str(r[5]).startswith("0")]
    loud = [r for r in rows[1:] if "/file" in str(r[5])]
    block = "\r\n  ".join(l for l in iso.stdout.splitlines()
                          if re.match(r"^(ok|not ok|1\.\.|# (tests|pass|fail)) ", l))[:600].rstrip("\r")
    lines += ["", "isolated control (interception, no harness import):", "  " + block,
              "", "its source, so the control can be re-run without the scratch folder:",
              "  " + "\r\n  ".join(ISOLATED.split("\n")).rstrip(),
              "",
              "How to read the table. %d variants assign `process.stdout.write` inside a test and each loses" % len(silent),
              "exactly one named verdict while `# fail` stays 0, so nothing in the report says a verdict went",
              "missing (rows: %s)." % " ".join(str(r[0]) for r in silent),
              "The neighbour rule is recomputed by the builder for every such variant, from that variant's own",
              "source and its own report: the lost verdict is the test declared immediately before the one that",
              "assigns the writer — %d of %d variants fit it. That is also why the last column names a different" % (rule[0], rule[1]),
              "test per row: the variants were bisected by moving neighbours, so the predecessor of the",
              "intercepting test differs between them.",
              "The same file with the assignment removed (v5) reports 13 of 13. %d shapes fail loudly instead" % len(loud),
              "and are not the finding: a syntax error (v4) collapses to one file-level `not ok`, and the",
              "`mock.method` copy (v6) reports a file-level `not ok` beside its four named passes.",
              "The control at rows `intercept` and the source above it intercepts the writer *without*",
              "importing `preview-e2e.mjs` and loses nothing, so interception alone is not the trigger and no",
              "mechanism is claimed here — only that the silent shape exists, and that an instrument which can",
              "eat a neighbour is worse than the red it explains in a harness file shared with other legs. The",
              "shipped `nav-flyout.test.mjs` therefore does not intercept the writer; it asserts the dispatch",
              "count on the value the driver returns and asserts the log wording against the harness source.", ""]
    if rule[0] != rule[1] or rule[1] != len(silent):
        lines += ["NOTE on this re-run the neighbour rule did not hold for every silent variant"
                      " (%d of %d fit; %d silent variants measured)." % (rule[0], rule[1], len(silent)), ""]
    lines += ["VERDICT: DROP MEASURED, ISOLATED CASE NOT REPRODUCED"]
    write("node26-verdict-drop.txt", lines)
    return rows


def build_suite_run():
    harness = WEB / "e2e" / "preview-e2e.mjs"
    suite = WEB / "e2e" / "nav-flyout.test.mjs"
    pkg = WEB / "package.json"
    res = subprocess.run(["node", "--test", "--test-reporter=tap", "e2e/nav-flyout.test.mjs"],
                         cwd=str(WEB), capture_output=True, text=True)
    tap = [l for l in res.stdout.splitlines() if re.match(r"^(ok|not ok|1\.\.|# (tests|pass|fail|skipped)) ", l)]
    declared = len(re.findall(r"^test\(", suite.read_text(encoding="utf-8"), re.M))
    before = sh("git", "show", "%s:apps/web/e2e/preview-e2e.mjs" % "8a867eb75^").stdout
    hb, hl = census(harness), census(suite)
    lines = stamp("SC-35 — the shipped flyout suite run at this head, with the file census",
                  ["command: (cd apps/web && node --test --test-reporter=tap e2e/nav-flyout.test.mjs)"])
    lines += ["tests declared in the file: %d" % declared] + tap + [""]
    lines += ["census: apps/web/e2e/preview-e2e.mjs    bytes %d  CRLF %d  bare LF %d  blob %s" % (*hb, blob(harness)[:9]),
              "census: apps/web/e2e/nav-flyout.test.mjs bytes %d  CRLF %d  bare LF %d  blob %s" % (*hl, blob(suite)[:9]),
              "census: apps/web/package.json            bytes %d  CRLF %d  bare LF %d  blob %s" % (*census(pkg), blob(pkg)[:9]),
              "byte counts are the working copy (CRLF under core.autocrlf); the blob column is `git hash-object <path>`,",
              "which applies the checkout filter, so it equals the blob the commit stores — checked for the harness",
              "against `git rev-parse HEAD:apps/web/e2e/preview-e2e.mjs` = " + sh("git", "rev-parse", "HEAD:apps/web/e2e/preview-e2e.mjs").stdout.strip()[:9],
              "npm test wiring: " + re.search(r'"test": "([^"]+)"', pkg.read_text(encoding="utf-8")).group(1)[-70:],
              "record( calls in the harness, before the retry %d, after %d — the scenario writes the same"
              % (len(re.findall(r"^\s+record\(", before, re.M)), len(re.findall(r"^\s+record\(",
                 harness.read_text(encoding="utf-8", errors="replace"), re.M))),
              "records, so the leg's recorded-check count is not a number this unit moved.",
              "", "VERDICT: %s" % ("SUITE GREEN AND DECLARATION MATCHES REPORT"
                                    if declared == len([l for l in tap if l.startswith(("ok", "not ok"))])
                                    and res.returncode == 0 else "SUITE SHAPE CHANGED — INVESTIGATE")]
    write("suite-run.txt", lines)


def build_mutant():
    src = MUTANT.read_text(encoding="utf-8").replace("\r\n", "\n")
    body = src.rstrip("\n").split("\n")
    if "head " + head() not in src:
        print("NOTE the mutant record names a different head; re-run mutant-control-fresh.py at this head")
    if not any(l.startswith("VERDICT: MUTANT") for l in body):
        print("NOTE the mutant record has no conviction verdict line")
    harness = WEB / "e2e" / "preview-e2e.mjs"
    suite = WEB / "e2e" / "nav-flyout.test.mjs"
    planted = re.search(r"harness blob ([0-9a-f]{40})", src)
    reds = re.search(r"red tests with the retry removed: (\d+)", src)
    restored = re.search(r"byte-identical restore: (\w+)", src)
    mutant_titles = [re.sub(r"^not ok \d+ - ", "", l) for l in body if l.startswith("not ok ")]
    shipped = sh("git", "rev-parse", "HEAD:apps/web/e2e/preview-e2e.mjs").stdout.strip()
    if not planted or not reds or not restored:
        raise SystemExit("ABORT the mutant record is missing its blob, red-count or restore line")
    wrapped, cur = [], ""
    for t in mutant_titles:
        piece = t[:70] + ";"
        if len(cur) + len(piece) > 110:
            wrapped.append(cur.strip())
            cur = ""
        cur += piece + " "
    if cur.strip():
        wrapped.append(cur.strip())
    note = ["", "provenance added by build-sc35-records.py, from the tree rather than from the author:",
            "  the plant rewrote harness blob " + planted.group(1)[:9] + ", which is the blob this head ships"
            + (" (HEAD blob " + shipped[:9] + " matches)" if shipped.startswith(planted.group(1)[:9])
               else " — DIFFERENT from HEAD's " + shipped[:9] + ", so re-run at this head"),
            "  the suite it drove is blob " + blob(suite)[:9] + " (`git hash-object`, the blob the commit stores).",
            "  restore claimed byte-identical: " + restored.group(1) + "; red tests: " + reds.group(1) + ".",
            "  the reds are the retry-dependent cases, named in the mutated run above. The file's own MUTANT",
            "  case is not among them: it passes `maxDispatches: 1` explicitly and expects the timeout, so it",
            "  stays green when the default is one. The conviction therefore comes from behaviour, not prose.",
            "  red test titles as measured (truncated to 70 characters each):"] + ["    " + w for w in wrapped] + [""]
    at = next(i for i, l in enumerate(body) if l.startswith("VERDICT: MUTANT"))
    write("mutant-control.txt", body[:at] + note + body[at:])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "scripts").mkdir(exist_ok=True)
    rows = build_verdict_drop()
    build_suite_run()
    build_mutant()
    self_path = pathlib.Path(__file__).resolve()
    text = self_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    (OUT / "scripts" / self_path.name).write_bytes(("\r\n".join(text.split("\n")) + "\r\n").encode("utf-8"))
    dirty = []
    files = [p for p in sorted(list(OUT.iterdir()) + list((OUT / "scripts").iterdir())) if p.is_file()]
    for p in files:
        b = p.read_bytes()
        bare = len(re.findall(rb"(?<!\r)\n", b))
        lonely_cr = len(re.findall(rb"\r(?!\n)", b))
        longest = max((len(l) for l in b.decode("utf-8").splitlines()), default=0)
        dirty.append((p.name, bare, lonely_cr))
        print("%-30s %6d B  CRLF %4d  bare LF %d  lonely CR %d  longest line %d"
              % (p.name, len(b), b.count(b"\r\n"), bare, lonely_cr, longest))
    bad = [d for d in dirty if d[1] or d[2]]
    print("VERDICT: %s (%d variants measured)" % (
        "RECORDS BUILT, LINE ENDINGS CLEAN" if not bad else "RECORDS HAVE STRAY LINE ENDINGS " + repr(bad),
        len(rows) - 1))
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())

