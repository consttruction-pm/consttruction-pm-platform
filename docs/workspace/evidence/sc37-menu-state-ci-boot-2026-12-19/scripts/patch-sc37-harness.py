"""SC-37 — apply the six recorded harness repairs to apps/web/e2e/projects-scenario-menu-state-e2e.mjs.

Every edit is an anchor with an expected hit-count. The script refuses (rc 1, file untouched) if any anchor
is missing, duplicated beyond its count, or if the finished text still carries one of the shapes the unit is
meant to have removed. It never rewrites a scenario body, an assertion, or the limitations note.

Run from anywhere, pointing at the checkout's file:
  py -3 -X utf8 -B patch-sc37-harness.py --file <path-to>/projects-scenario-menu-state-e2e.mjs --check
  py -3 -X utf8 -B patch-sc37-harness.py --file <path-to>/projects-scenario-menu-state-e2e.mjs
"""
import argparse
import pathlib
import re
import subprocess
import sys
import tempfile

NL = chr(10)

# (label, old, new, expected count)
EDITS = [
    (
        "import: witness-boot instead of a hand-rolled boot",
        'import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, startManagedRuntime } from "./preview-e2e.mjs";',
        'import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";' + NL
        + 'import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";',
        1,
    ),
    (
        "module top: attach-or-boot target, the pinned tested sha, the gate-visible artifact folder",
        'const baseUrl = process.env.CUBI_PREVIEW_URL || null;' + NL
        + 'const outDir = join(artifactsDir, "projects-scenario-menu-state");',
        'let baseUrl = process.env.CUBI_PREVIEW_URL || "";' + NL
        + "let witness = null;" + NL
        + "const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();" + NL
        + "// The CI gate reads apps/web/e2e/artifacts/<the harness file name>, so the artifact folder has to" + NL
        + "// carry the -e2e suffix this file has: run 50413514962 passed P1 and P2 and was still refused with" + NL
        + "// no_evidence_json because it wrote beside where the verdict looks." + NL
        + 'const outDir = join(artifactsDir, "projects-scenario-menu-state-e2e");',
        1,
    ),
    (
        "record(): the recorder's own status survives a scenario that returns a status of its own",
        "  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });",
        "  // `status` goes after the spread. A scenario body that returns its own `status` key - P5 reports the" + NL
        + "  // HTTP answer it asserted on - used to overwrite the verdict word here, and the CI gate counts rows" + NL
        + "  // whose status is exactly \"pass\", so a green browser leg would still have been refused." + NL
        + "  scenarios.push({ id, name, at: new Date().toISOString(), ...details, status });",
        1,
    ),
    (
        "capture(): screenshots follow the artifact folder",
        "  const file = `projects-scenario-menu-state/${name}.png`;",
        "  const file = `projects-scenario-menu-state-e2e/${name}.png`;",
        1,
    ),
    (
        "main(): the boot and the browser are the harness's own, opened through witness-boot",
        "async function main() {" + NL
        + "  let managed = null;" + NL
        + "  let url = baseUrl?.replace(/\\/$/, \"\") ?? null;" + NL
        + "  let threw = null;" + NL
        + "  let report = null;" + NL
        + "  try {" + NL
        + "    if (url) {" + NL
        + "      await waitForHttp(`${url}/preview/health`, 30000);" + NL
        + "    } else {" + NL
        + '      log("Starting an isolated preview runtime (temporary SQLite, random port)");' + NL
        + "      managed = await startManagedRuntime();" + NL
        + "      url = managed.baseUrl;" + NL
        + "    }" + NL
        + "    log(`Preview runtime: ${url}`);" + NL
        + "    const health = await waitForHttp(`${url}/preview/health`, 15000);" + NL
        + '    assert(health.status === "ok", "preview health status");',
        "async function main() {" + NL
        + "  let url = baseUrl.replace(/\\/$/, \"\");" + NL
        + "  let threw = null;" + NL
        + "  let report = null;" + NL
        + "  let chrome = null;" + NL
        + "  let page = null;" + NL
        + "  try {" + NL
        + "    // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness" + NL
        + "    // witnesses nothing at all. When the variable is set, ensurePreview attaches and stops nothing." + NL
        + "    witness = await ensurePreview(url, log);" + NL
        + "    url = witness.baseUrl;" + NL
        + "    log(`Preview runtime: ${url}`);" + NL
        + "    const health = await waitForHttp(`${url}/preview/health`, 30000);" + NL
        + '    assert(health.status === "ok", "preview health status");',
        1,
    ),
    (
        "main(): the chrome/page handles move out of the try so the finally can close them",
        "    const chrome = await launchChrome();" + NL
        + "    const page = new Page(chrome.cdp);",
        "    chrome = await launchChrome();" + NL
        + "    page = new Page(chrome.cdp);",
        1,
    ),
    (
        "report: the sha the CI gate pins its verdict to",
        "      gitHead: gitHead()," + NL
        + "      capturedAt: new Date().toISOString(),",
        "      gitHead: gitHead()," + NL
        + "      testedCodeSha," + NL
        + "      capturedAt: new Date().toISOString(),",
        1,
    ),
    (
        "P3: the projects list read - await the response before reading it",
        "      const rows = await page.evaluate(`(async () => (await fetch(\"/api/projects\")).then((r) => r.json()))()`, { awaitPromise: true });",
        "      const rows = await page.evaluate(`(async () => {" + NL
        + "        const response = await fetch(\"/api/projects\");" + NL
        + "        return await response.json();" + NL
        + "      })()`, { awaitPromise: true });",
        1,
    ),
    (
        "P3: the checkout and check-in posts carry their id encoded",
        '        const response = await fetch("/api/projects/${SOURCE}/checkout", {',
        '        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(SOURCE)}) + "/checkout", {',
        2,
    ),
    (
        "P3: the checkout revision goes through JSON.stringify, not raw interpolation",
        "          body: JSON.stringify({ checked_out: true, expected_revision: ${sourceRow.settings_revision} }),",
        "          body: JSON.stringify({ checked_out: true, expected_revision: ${JSON.stringify(sourceRow.settings_revision)} }),",
        1,
    ),
    (
        "P3: the merge-preview refusal post carries the reflection id encoded",
        '        const response = await fetch("/api/projects/${reflectionId}/scenario/merge/preview", {',
        '        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/scenario/merge/preview", {',
        1,
    ),
    (
        "P3: the check-in re-read - await the response, encode the id",
        "      const reRead = await page.evaluate(`(async () => (await fetch(\"/api/projects/${SOURCE}\")).then((r) => r.json()))()`, { awaitPromise: true });",
        "      const reRead = await page.evaluate(`(async () => {" + NL
        + "        const response = await fetch(\"/api/projects/\" + encodeURIComponent(${JSON.stringify(SOURCE)}));" + NL
        + "        return await response.json();" + NL
        + "      })()`, { awaitPromise: true });",
        1,
    ),
    (
        "P3: the check-in revision goes through JSON.stringify",
        "          body: JSON.stringify({ checked_out: false, expected_revision: ${revision} }),",
        "          body: JSON.stringify({ checked_out: false, expected_revision: ${JSON.stringify(revision)} }),",
        1,
    ),
    (
        "P4: the activity list read carries the reflection id encoded",
        '        const list = await fetch("/api/projects/${reflectionId}/p6/activities").then((r) => r.json());',
        '        const list = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/p6/activities").then((r) => r.json());',
        1,
    ),
    (
        "P4: the activity patch carries the reflection id encoded",
        '          "/api/projects/${reflectionId}/p6/activities/" + encodeURIComponent(activity.activity_id),',
        '          "/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/p6/activities/" + encodeURIComponent(activity.activity_id),',
        1,
    ),
    (
        "P4: the journal before/after reads carry both ids encoded",
        '        const history = await fetch("/api/projects/${reflectionId}/scenario/merge/history").then((r) => r.json());' + NL
        + '        const list = await fetch("/api/projects/${SOURCE}/p6/activities").then((r) => r.json());',
        '        const history = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/scenario/merge/history").then((r) => r.json());' + NL
        + '        const list = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(SOURCE)}) + "/p6/activities").then((r) => r.json());',
        2,
    ),
    (
        "P5: the staged database comes from the booted runtime, not a local handle",
        "      if (!managed?.database) {",
        "      if (!witness?.runtime?.database) {",
        1,
    ),
    (
        "P5: stageSharedReference reads the same handle",
        "      stageSharedReference(managed.database);",
        "      stageSharedReference(witness.runtime.database);",
        1,
    ),
    (
        "P5: the returned http status is renamed so it cannot read as the verdict word",
        "      return { status: answer.status, payload: answer.status === 200 ? answer.payload : answer.payload?.code, menuItems: menu.items };",
        "      return { answerStatus: answer.status, payload: answer.status === 200 ? answer.payload : answer.payload?.code, menuItems: menu.items };",
        1,
    ),
    (
        "finally: a report on every exit path, stamped with the gate's own counters, and a clean teardown",
        "  } catch (error) {" + NL
        + "    threw = error;" + NL
        + "    throw error;" + NL
        + "  } finally {" + NL
        + "    if (report) {" + NL
        + '      writeFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), JSON.stringify(report, null, 2));' + NL
        + '      copyFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), join(evidenceDir, "projects-scenario-menu-state-evidence.json"));' + NL
        + "      log(`\\nEvidence: ${evidenceDir}`);" + NL
        + "    }" + NL
        + "    if (managed) managed.stop();" + NL
        + "  }",
        "  } catch (error) {" + NL
        + "    threw = error;" + NL
        + "    if (!report) {" + NL
        + "      // A death before the report object exists still owes the gate an artifact. Without this the run" + NL
        + "      // leaves an empty folder and reads as no_evidence_json, which is the shape that hid this unit's" + NL
        + "      // real failure (a page evaluation that threw in P3) behind a harness verdict about missing files." + NL
        + "      report = {" + NL
        + '        contract: "cubi-scenario-register-menu-state.v1",' + NL
        + "        baseUrl: url," + NL
        + "        gitHead: gitHead()," + NL
        + "        testedCodeSha," + NL
        + "        capturedAt: new Date().toISOString()," + NL
        + '        harnessError: String(error?.stack ?? error?.message ?? error),' + NL
        + "      };" + NL
        + "    }" + NL
        + "    throw error;" + NL
        + "  } finally {" + NL
        + "    if (report) {" + NL
        + "      // The counters come from the shared stamp, the same rule the CI gate applies, so the bundle and" + NL
        + "      // the verdict cannot disagree about what passed." + NL
        + "      stampWitnessReport(report, scenarios);" + NL
        + '      report.skipped = scenarios.filter((entry) => entry.status === "skipped").length;' + NL
        + "      // This journey drives deliberate refusals and tags them - P3's refusal on the merge preview" + NL
        + "      // and P5's read-only answer on the shared row. The CI gate pushes a problem for every entry" + NL
        + "      // left in apiFailures, so the tagged rows move to their own key at write time, the split" + NL
        + "      // projects-scenario-e2e.mjs makes. An empty apiFailures then means nothing unexpected answered" + NL
        + "      // 4xx/5xx, and a green leg cannot read RED for correct behaviour." + NL
        + "      const expected = apiFailures.filter((entry) => entry.expected);" + NL
        + "      const unexpected = apiFailures.filter((entry) => !entry.expected);" + NL
        + "      report.expectedApiFailures = expected;" + NL
        + "      report.apiFailures = unexpected;" + NL
        + '      writeFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), JSON.stringify(report, null, 2));' + NL
        + '      copyFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), join(evidenceDir, "projects-scenario-menu-state-evidence.json"));' + NL
        + "      log(`\\nEvidence: ${evidenceDir}`);" + NL
        + "      log(`status ${report.status} pass ${report.passed} nonpass ${report.failed} `" + NL
        + "        + `skipped ${report.skipped} exceptions ${exceptions.length} `" + NL
        + "        + `consoleErrors ${consoleErrors.length} apiFailures ${unexpected.length} `" + NL
        + "        + `expected ${expected.length}`);" + NL
        + "    }" + NL
        + "    // The preview is this harness's own process and temp database, and CI will not clean them up. It is" + NL
        + "    // released first so a hung page cannot keep the booted server alive." + NL
        + "    if (witness) await witness.stop();" + NL
        + "    if (page?.cdp) page.cdp.close();" + NL
        + "    if (chrome?.stop) await chrome.stop();" + NL
        + "  }",
        1,
    ),
]

# Shapes that must not survive the patch, each with the reason it is checked.
FORBIDDEN = [
    (r"\(await fetch\([^)]*\)\)\.then\(", "an await-then-.then page evaluation, which is the TypeError this unit exists to remove"),
    (r"startManagedRuntime", "a direct runtime boot, which witness-boot.ensurePreview now owns"),
    (r'"/api/[^"\n]*\$\{', "a harness-built request path with a raw id interpolated into it. Line 328 and line 454"
     " keep theirs on purpose: one is an assertion message, the other matches a recorded URL, neither sends a request."),
    (r"expected_revision: \$\{(?!JSON\.stringify)", "an expected_revision interpolated raw into a request body"),
    (r'join\(artifactsDir, "projects-scenario-menu-state"\)', "an artifact folder the CI gate never reads"),
    (r"managed", "a leftover reference to the retired `managed` handle"),
]

REQUIRED = [
    ('import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";', "the witness-boot import"),
    ("const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();", "the pinned tested sha"),
    ("...details, status });", "the recorder's status coming after the spread"),
    ('answerStatus: answer.status', "P5's renamed http status"),
    ("if (witness) await witness.stop();", "the teardown that releases the booted preview"),
    ("report.expectedApiFailures = expected;", "the tagged refusals moved to their own key at write time"),
    ("harnessError:", "the report written on a death before the report object"),
]

# Text this unit has no business changing: the contract name, the pp.24-25 refusal assertions, the
# limitations note, and the evidence bundle SC-12's ledger row cites.
UNTOUCHABLE = (
    'contract: "cubi-scenario-register-menu-state.v1"',
    "limitations: {",
    "mergeFailureLogNotification:",
    "scenario-register-menu-state-2026-12-10",
    "const CHECKED_OUT_SENTENCE =",
    "const ALREADY_MERGED_SENTENCE =",
    'assert(merge.blockers[0]?.code === "SCENARIO_SOURCE_CHECKED_OUT"',
    'assert(preview.reason === ALREADY_MERGED_SENTENCE',
    "assert(!widened,",
)


def judge(work):
    """Return the reasons this text is not yet the harness SC-37 intends. Empty list means it is."""
    problems = []
    for pat, why in FORBIDDEN:
        hits = re.findall(pat, work)
        if hits:
            problems.append("forbidden shape survived: %s (%d) - %s" % (pat, len(hits), why))
    for needle, why in REQUIRED:
        if needle not in work:
            problems.append("required text missing: %s - %s" % (needle, why))
    for keep in UNTOUCHABLE:
        if keep not in work:
            problems.append("text the unit must NOT touch is gone: %s" % keep)
    return problems


BODY_START = re.compile(r"(?:page\.evaluate\(\s*|(?:const|let)\s+\w+\s*=\s*)`")


def read_template(s, i):
    """Read the template literal beginning at s[i] == '`'; return (source, index past the closing backtick).

    Each ${...} region is replaced by the identifier HOSTVAL, and a nested template inside such a region is
    skipped whole, because the point is to hand node a syntactically complete body rather than to reproduce
    the interpolation. An escape pair is dropped to one space so an escaped backtick or quote cannot unbalance
    the emitted code. A runaway scan raises - an extraction that cannot close is a splicer failure, never a
    reason to convict the harness.
    """
    if s[i] != "`":
        raise ValueError("splicer asked to read a template at a non-backtick")
    out = []
    i += 1
    while i < len(s):
        c = s[i]
        if c == "\\":
            out.append(" ")
            i += 2
            continue
        if c == "`":
            return "".join(out), i + 1
        if c == "$" and i + 1 < len(s) and s[i + 1] == "{":
            depth = 1
            j = i + 2
            closed = False
            while j < len(s):
                d = s[j]
                if d == "\\":
                    j += 2
                    continue
                if d == "`":
                    _, j = read_template(s, j)
                    continue
                if d == "{":
                    depth += 1
                elif d == "}":
                    depth -= 1
                    if depth == 0:
                        closed = True
                        break
                j += 1
            if not closed:
                raise ValueError("splicer hit an unclosed ${ at line %d" % (s[:i].count(NL) + 1))
            out.append("HOSTVAL")
            i = j + 1
            continue
        out.append(c)
        i += 1
    raise ValueError("splicer hit an unclosed template at line %d" % (s[:i].count(NL) + 1))


def eval_bodies(work):
    """Every page-evaluation body in the harness, plus any splicer failure, as (bodies, splicer_errors).

    A first draft found these with page\\.evaluate\\(`([^\\s\\S]*?)` and a non-greedy stop at the first inner
    backtick. Two of the pristine file's ten bodies contain nested templates, so the draft truncated them and
    reported a syntax error the file never had; the scan here is balanced instead.
    """
    bodies = []
    splicer = []
    for m in BODY_START.finditer(work):
        i = m.end() - 1
        line = work[:i].count(NL) + 1
        try:
            src, _ = read_template(work, i)
        except ValueError as exc:
            splicer.append("%s (line %d)" % (exc, line))
            continue
        if "=>" not in src:
            continue
        bodies.append((src, line))
    return bodies, splicer


def parse_bodies(bodies, tag):
    """node --check each extracted body. Returns one failure string per body node refuses."""
    fails = []
    for src, line in bodies:
        probe = pathlib.Path(tempfile.gettempdir()) / ("sc37-eval-%s-%d.mjs" % (tag, line))
        src = "const HOSTVAL = null;\n" + src
        probe.write_text(src, encoding="utf-8", newline="")
        chk = subprocess.run(["node", "--check", str(probe)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        probe.unlink(missing_ok=True)
        if chk.returncode != 0:
            head = (chk.stderr or chk.stdout).strip().splitlines()
            where = next((x for x in head if re.search(r":\d+$", x)), head[0] if head else "node --check refused")
            fails.append("body at harness line %d: %s" % (line, where.strip()[-90:]))
    return fails


def apply_edits(work):
    """Run every anchor; raise ValueError on a count that does not match, so no partial patch can ship."""
    for label, old, new, want in EDITS:
        got = work.count(old)
        if got != want:
            raise ValueError("anchor [%s] appears %d times, expected %d" % (label, got, want))
        work = work.replace(old, new)
    return work


def selftest(base):
    """Negative controls. Every mutant must be convicted by the guard meant to catch it, the patched text
    must be released, and the untouched harness must be convicted - otherwise the guards are decoration."""
    good = apply_edits(base)
    verdicts = judge(good)
    if verdicts:
        print("SELFTEST RED the fully patched text is convicted: %s" % verdicts[0])
        return 1
    if not judge(base):
        print("SELFTEST RED the untouched harness reads clean, so the guards are vacuous")
        return 1

    # The parse gate is a proof tool too, so it answers for itself here. Three things must hold: the patched
    # text is released by it, the splicer reports the same body count before and after the edits (a truncated
    # read moves that count, which is how the first draft silently judged two bodies wrongly), and a planted
    # stray parenthesis is convicted. The tricky text is the shape that broke that draft: a `}` inside a
    # ${...} ended its interpolation, so the body it handed node was cut in half.
    base_bodies, base_splicer = eval_bodies(base)
    good_bodies, good_splicer = eval_bodies(good)
    if base_splicer or good_splicer:
        print("SELFTEST RED the splicer cannot close a template: %s" % ((base_splicer + good_splicer)[:1]))
        return 1
    if len(base_bodies) != len(good_bodies) or len(good_bodies) < 8:
        print("SELFTEST RED the splicer judged %d bodies before the edits and %d after, floor 8"
              % (len(base_bodies), len(good_bodies)))
        return 1
    gate_fails = parse_bodies(good_bodies, "selftest-good")
    if gate_fails:
        print("SELFTEST RED the patched text is convicted by its own parse gate: %s" % gate_fails[0])
        return 1
    planted = [(good_bodies[0][0] + ")", good_bodies[0][1])]
    if not parse_bodies(planted, "selftest-planted"):
        print("SELFTEST RED a body with a planted stray parenthesis passed the parse gate")
        return 1
    tricky, tsplicer = eval_bodies("page.evaluate(`(() => { const o = { a: 1 }; "
                                   "return o.a + ${ JSON.stringify({ b: 2 }) }; })()`, { awaitPromise: true });")
    if tsplicer or len(tricky) != 1 or parse_bodies(tricky, "selftest-tricky"):
        print("SELFTEST RED the splicer mishandled a brace inside an interpolation: %s"
              % (tsplicer[:1] or ["%d bodies judged" % len(tricky)]))
        return 1
    print("parse gate: %d bodies judged identically before and after the edits, all released; a planted stray "
          "parenthesis convicted, a brace inside an interpolation handled" % len(good_bodies))
    mutants = [
        (
            "P3 projects read restored to await-then-.then",
            "      const rows = await page.evaluate(`(async () => {" + NL
            + "        const response = await fetch(\"/api/projects\");" + NL
            + "        return await response.json();" + NL
            + "      })()`, { awaitPromise: true });",
            "      const rows = await page.evaluate(`(async () => (await fetch(\"/api/projects\")).then((r) => r.json()))()`, { awaitPromise: true });",
            "forbidden shape survived: \\(await fetch",
            1,
        ),
        (
            "artifact folder restored to the name no gate reads",
            'const outDir = join(artifactsDir, "projects-scenario-menu-state-e2e");',
            'const outDir = join(artifactsDir, "projects-scenario-menu-state");',
            "forbidden shape survived: join\\(artifactsDir",
            1,
        ),
        (
            "recorder restored to details-over-status",
            "  scenarios.push({ id, name, at: new Date().toISOString(), ...details, status });",
            "  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });",
            "required text missing: ...details, status });",
            1,
        ),
        (
            "P5 handle restored to the retired managed",
            "      if (!witness?.runtime?.database) {",
            "      if (!managed?.database) {",
            "forbidden shape survived: managed",
            1,
        ),
        (
            "checkout post restored to a raw interpolated id",
            '        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(SOURCE)}) + "/checkout", {',
            '        const response = await fetch("/api/projects/${SOURCE}/checkout", {',
            "forbidden shape survived: \"/api/",
            2,
        ),
        (
            "pinned tested sha removed",
            "const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();",
            "",
            "required text missing: const testedCodeSha",
            1,
        ),
        (
            "boot moved back out of witness-boot",
            "    witness = await ensurePreview(url, log);",
            "    witness = await startManagedRuntime();",
            "forbidden shape survived: startManagedRuntime",
            1,
        ),
        (
            "preview teardown removed",
            "    if (witness) await witness.stop();",
            "",
            "required text missing: if (witness) await witness.stop();",
            1,
        ),
        (
            "tagged refusals left inside apiFailures",
            "      report.expectedApiFailures = expected;",
            "",
            "required text missing: report.expectedApiFailures",
            1,
        ),
        (
            "P5 status key restored to the verdict word",
            "answerStatus: answer.status",
            "status: answer.status",
            "required text missing: answerStatus: answer.status",
            1,
        ),
        (
            "limitations note dropped",
            "mergeFailureLogNotification:",
            "otherNote:",
            "must NOT touch is gone: mergeFailureLogNotification:",
            1,
        ),
        (
            "shared-row widening assertion relaxed",
            "assert(!widened,",
            "assert(true,",
            "must NOT touch is gone: assert(!widened,",
            1,
        ),
    ]
    bad = 0
    for label, needle, repl, expect, want in mutants:
        if good.count(needle) != want:
            print("SELFTEST RED mutant [%s] anchors %d copies, expected %d" % (label, good.count(needle), want))
            bad += 1
            continue
        verdicts = judge(good.replace(needle, repl))
        hit = next((v for v in verdicts if expect in v), None)
        if not hit:
            print("SELFTEST RED mutant [%s] escaped with %s" % (label, (verdicts[:1] or ["RELEASED"])))
            bad += 1
        else:
            print("mutant [%s] convicted by its own guard: %s" % (label, hit[:110]))
    if bad:
        print("SELFTEST %d of %d mutants escaped their guard" % (bad, len(mutants)))
        return 1
    print("selftest: %d mutants convicted by the intended guard, the patched text released, the untouched text convicted"
          % len(mutants))
    print("VERDICT: SC37 PATCH GUARDS SELFTEST PASS")
    return 0



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--check", action="store_true", help="verify anchors only, write nothing")
    ap.add_argument("--selftest", action="store_true", help="drive planted mutants past the guards, write nothing")
    ap.add_argument("--parse-only", action="store_true",
                    help="run the body splicer and the parse gate against the file as it sits, write nothing")
    a = ap.parse_args()
    path = pathlib.Path(a.file)
    if not path.is_file():
        print("ABORT no such file: %s" % path)
        return 1
    original = path.read_bytes()
    text = original.decode("utf-8")
    crlf = text.count(chr(13) + NL)
    bare = len(re.findall(r"(?<!\r)\n", text))
    if bare:
        print("ABORT the file holds %d bare LF; this patch assumes a CRLF harness" % bare)
        return 1
    work = text.replace(chr(13) + NL, NL)
    if a.selftest:
        return selftest(work)
    if a.parse_only:
        bodies, splicer = eval_bodies(work)
        fails = parse_bodies(bodies, "pristine")
        print("bodies judged: %d | splicer failures: %d | parse failures: %d"
              % (len(bodies), len(splicer), len(fails)))
        for s in splicer[:4]:
            print("  SPLICER %s" % s)
        for f in fails[:6]:
            print("  PARSE RED %s" % f)
        if splicer or fails:
            print("VERDICT: PARSE GATE NOT SOUND ON THIS TEXT")
            return 1
        print("VERDICT: PARSE GATE SOUND, EVERY BODY IN THIS TEXT PARSES")
        return 0

    try:
        work = apply_edits(work)
    except ValueError as exc:
        print("ABORT %s" % exc)
        return 1
    problems = judge(work)
    if problems:
        print("ABORT the patch left the file wrong:")
        for p in problems:
            print("  - %s" % p)
        return 1

    # The repairs are page-evaluation text, so a parse gate is the only local proof available: a broken
    # template string would otherwise cost a whole CI window to discover.
    if a.check:
        print("anchors: %d edits, every count as expected" % len(EDITS))
        print("VERDICT: CHECK ONLY, FILE UNTOUCHED")
        return 0

    out = work.replace(NL, chr(13) + NL).encode("utf-8")
    path.write_bytes(out)
    back = path.read_bytes()
    if back != out:
        path.write_bytes(original)
        print("ABORT the file on disk is not the bytes written; restored")
        return 1
    probe = pathlib.Path(str(path) + ".sc37-probe.mjs")
    probe.write_bytes(out)
    chk = subprocess.run(["node", "--check", str(probe)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if chk.returncode != 0:
        probe.unlink(missing_ok=True)
        path.write_bytes(original)
        print("ABORT node --check refused the patched harness; restored the original bytes")
        print((chk.stderr or chk.stdout).strip()[:900])
        return 1
    probe.unlink(missing_ok=True)
    # The bodies inside the template literals are parsed too: node --check only sees the harness source,
    # and every page-evaluation string here is the product of this unit's edits.
    bodies, splicer = eval_bodies(work)
    if splicer:
        path.write_bytes(original)
        print("ABORT the body splicer could not close a template, so the parse gate has no verdict:")
        for s in splicer[:4]:
            print("  %s" % s)
        print("  restored the original bytes - a splicer failure is never charged to the harness")
        return 1
    fails = parse_bodies(bodies, "applied")
    if fails:
        path.write_bytes(original)
        print("ABORT %d of %d page-evaluation bodies do not parse; restored the original bytes"
              % (len(fails), len(bodies)))
        for f in fails[:6]:
            print("  %s" % f)
        return 1
    print("applied %d edits | %d B -> %d B | CRLF %d | bare LF 0 | %d page-evaluation bodies parse"
          % (len(EDITS), len(original), len(out), out.count(b"\r\n"), len(bodies)))
    print("VERDICT: SC37 HARNESS PATCH APPLIED AND PARSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
