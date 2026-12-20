"""SC-37 — apply the eight recorded harness repairs to apps/web/e2e/projects-scenario-menu-state-e2e.mjs.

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
    # Run 50480460361 read P3 RED on the screen assertion while every service assertion above it passed:
    # the entry was clickable because the register paints from a cache and the right-click that fires the
    # refresh only makes the *next* menu current (workspace-view.ts:2583 -> main.ts:6374). The close/open
    # pair below was one open short of its own docstring, and its sleep could not know that.
    (
        "a counter for the menu answers the browser actually saw",
        "const apiFailures = [];" + NL + "const scenarios = [];",
        "const apiFailures = [];" + NL
        + "// Responses the browser saw on the route the menu cache is filled from. The refresh round below" + NL
        + "// waits on this instead of on a sleep, because a menu that is briefly stale is a timing question" + NL
        + "// and a menu that never refreshes is a product one, and only a count separates them." + NL
        + "let menuStateAnswers = 0;" + NL
        + "const scenarios = [];",
        1,
    ),
    (
        "the response listener counting menu-state answers",
        '    page.cdp.on("Network.responseReceived", (params) => {' + NL
        + '      const target = params.response?.url ?? "";' + NL
        + '      if (target.includes("/api/") && params.response.status >= 400) {',
        '    page.cdp.on("Network.responseReceived", (params) => {' + NL
        + '      const target = params.response?.url ?? "";' + NL
        + '      if (target.includes("/scenario/menu-state")) menuStateAnswers += 1;' + NL
        + '      if (target.includes("/api/") && params.response.status >= 400) {',
        1,
    ),
    (
        "menuAfterChange taking a real probe round",
        "/**" + NL
        + " * The menu item as the screen renders it. The register refreshes the cached answer when a" + NL
        + " * row is opened and when the register re-renders, so a state change that arrived outside" + NL
        + " * the page needs one close/open pair to land: the cache is the only thing the menu reads," + NL
        + " * and DEC-014 lets it be briefly stale but never wrong in the widening direction." + NL
        + " */" + NL
        + "async function menuAfterChange(page, projectId) {" + NL
        + "  await closeMenu(page);" + NL
        + "  await sleep(900);" + NL
        + "  return openRowMenu(page, projectId);" + NL
        + "}",
        "/**" + NL
        + " * The menu item as the screen renders it after a change the page did not make." + NL
        + " *" + NL
        + " * The register paints from a cache (workspace-view.ts:2471) and the right-click itself is" + NL
        + " * what asks the service for a fresh answer (workspace-view.ts:2583 -> main.ts:6374), so the" + NL
        + " * menu open at the moment of a change shows the answer the page already had and the next open" + NL
        + " * shows the answer the service just gave. That is the product's own stated contract, and" + NL
        + " * DEC-014 allows the cache to be briefly stale but never to invent an entry the service" + NL
        + " * refuses. So this takes one full probe round - open to fire the request, wait for its answer" + NL
        + " * to reach the browser, close, open - and the assertions in the scenario then read the menu" + NL
        + " * the refresh produced. Skipping the round would assert against a cache the harness knows is" + NL
        + " * old; asserting on the first open would demand the page discover an out-of-band write, which" + NL
        + " * no pp.24-25 clause asks of it and the synchronous menu was designed not to do." + NL
        + " */" + NL
        + "async function menuAfterChange(page, projectId) {" + NL
        + "  await closeMenu(page);" + NL
        + "  const asked = menuStateAnswers;" + NL
        + "  await openRowMenu(page, projectId);" + NL
        + "  await closeMenu(page);" + NL
        + "  const deadline = Date.now() + 8000;" + NL
        + "  while (menuStateAnswers === asked && Date.now() < deadline) await sleep(120);" + NL
        + "  assert(menuStateAnswers > asked," + NL
        + "    `right-clicking ${projectId} never asked the service for a menu answer, so nothing was refreshed`);" + NL
        + "  // The client stores the payload once the body parses; give that microtask its turn." + NL
        + "  await sleep(150);" + NL
        + "  return openRowMenu(page, projectId);" + NL
        + "}",
        1,
    ),
    # Scope defect 6: the two artifact folders were created at module load, so a run that died before
    # Chrome booted still left two directories behind - and an empty artifact directory is the shape the
    # CI gate refuses as no_evidence_json, the misleading verdict this unit exists to remove.
    (
        "the artifact folders leaving module load",
        "mkdirSync(outDir, { recursive: true });" + NL + "mkdirSync(evidenceDir, { recursive: true });",
        "// Both folders are created where they are written, in capture and in the report writer below." + NL
        + "// Created at module load they existed for a run that never wrote anything, and an empty" + NL
        + "// artifact directory is exactly the shape the CI gate refuses as no_evidence_json - the" + NL
        + "// verdict that hid this unit's real failure.",
        1,
    ),
    (
        "capture creating its folders at the point of use",
        "  const file = `projects-scenario-menu-state-e2e/${name}.png`;" + NL
        + "  await page.screenshot(file);" + NL
        + "  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));",
        "  const file = `projects-scenario-menu-state-e2e/${name}.png`;" + NL
        + "  // page.screenshot writes straight into join(artifactsDir, name) with no mkdir of its own" + NL
        + "  // (preview-e2e.mjs:2412), so the folder has to exist by the time the first one is taken." + NL
        + "  mkdirSync(outDir, { recursive: true });" + NL
        + "  await page.screenshot(file);" + NL
        + "  mkdirSync(evidenceDir, { recursive: true });" + NL
        + "  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));",
        1,
    ),
    (
        "the report writer creating its folders at the point of use",
        '      writeFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), JSON.stringify(report, null, 2));' + NL
        + '      copyFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), join(evidenceDir, "projects-scenario-menu-state-evidence.json"));',
        "      mkdirSync(outDir, { recursive: true });" + NL
        + '      writeFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), JSON.stringify(report, null, 2));' + NL
        + "      mkdirSync(evidenceDir, { recursive: true });" + NL
        + '      copyFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), join(evidenceDir, "projects-scenario-menu-state-evidence.json"));',
        1,
    ),
    (
        "header: the Usage prose stops naming a magic preview port",
        " *   node e2e/projects-scenario-menu-state-e2e.mjs            # starts its own runtime" + NL
        + " *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/projects-scenario-menu-state-e2e.mjs",
        " *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/projects-scenario-menu-state-e2e.mjs" + NL
        + " *" + NL
        + " *   Boots its own full-stack preview through e2e/witness-boot.mjs, which takes a free port and its own" + NL
        + " *   temp database and stops it in the teardown. The CI witness job builds and serves nothing itself by" + NL
        + " *   design, so a fixed address here would only tell the next reader to do the thing the runner cannot" + NL
        + " *   do. Set CUBI_PREVIEW_URL to attach to a preview you already serve; then nothing is booted and" + NL
        + " *   nothing is stopped.",
        1,
    ),
    (
        "main(): the attach target is trimmed on baseUrl itself and the local alias goes away",
        '  let url = baseUrl.replace(/\\/$/, "");',
        "  // One address, held in the module variable the boot guard reads. Trimming a local copy instead meant" + NL
        + "  // an untrimmed CUBI_PREVIEW_URL reached the runtime, and every request the harness then sent was" + NL
        + "  // built from a value the boot had not agreed to." + NL
        + '  baseUrl = baseUrl.replace(/\\/$/, "");',
        1,
    ),
    (
        "main(): the boot takes baseUrl and adopts the booted address into it, the shape the boot guard reads",
        "    witness = await ensurePreview(url, log);" + NL
        + "    url = witness.baseUrl;",
        "    witness = await ensurePreview(baseUrl, log);" + NL
        + "    baseUrl = witness.baseUrl;",
        1,
    ),
    (
        "the boot log line reads the module address",
        "    log(`Preview runtime: ${url}`);",
        "    log(`Preview runtime: ${baseUrl}`);",
        1,
    ),
    (
        "the health call is the guard's own shape: waitForHttp on ${baseUrl}",
        "    const health = await waitForHttp(`${url}/preview/health`, 30000);",
        "    const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);",
        1,
    ),
    (
        "the report stamps the module address, main-body shape",
        NL + "      baseUrl: url,",
        NL + "      baseUrl,",
        1,
    ),
    (
        "the report stamps the module address, harness-error shape",
        NL + "        baseUrl: url,",
        NL + "        baseUrl,",
        1,
    ),
    (
        "the login navigation is built from the module address",
        "    await page.navigate(`${url}/preview/login?next=%2Fapp%3Fview%3Dlive`, \"form\", \"login\");",
        "    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, \"form\", \"login\");",
        1,
    ),
    (
        "the register navigation is built from the module address",
        "      await page.navigate(`${url}/app?view=live`);",
        "      await page.navigate(`${baseUrl}/app?view=live`);",
        1,
    ),
    (
        "teardown: the runtime is released before the report is stamped and written",
        "  } finally {" + NL
        + "    if (report) {",
        "  } finally {" + NL
        + "    // The preview is this harness's own process and temp database, and CI will not clean them up, so" + NL
        + "    // they go first: the release precedes the stamp and the write, which is the teardown order" + NL
        + "    // apps/web/e2e/witness-boot.test.mjs reads on every converted harness. Everything the report" + NL
        + "    // carries was collected during the scenarios, so nothing here needs a live runtime." + NL
        + "    if (witness) await witness.stop();" + NL
        + "    if (page?.cdp) page.cdp.close();" + NL
        + "    if (chrome?.stop) await chrome.stop();" + NL
        + "    if (report) {",
        1,
    ),
    (
        "teardown: the old release tail, now redundant where it sat",
        NL + "    // The preview is this harness's own process and temp database, and CI will not clean them up. It is" + NL
        + "    // released first so a hung page cannot keep the booted server alive." + NL
        + "    if (witness) await witness.stop();" + NL
        + "    if (page?.cdp) page.cdp.close();" + NL
        + "    if (chrome?.stop) await chrome.stop();" + NL
        + "  }" + NL
        + "  if (threw) throw threw;",
        NL + "  }" + NL
        + "  if (threw) throw threw;",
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
    (r"(?m)^mkdirSync\(", "an artifact folder created at module load, before anything is written into it"),
    (r"127\.0\.0\.1:4\d{3}", "a magic preview port, in code or in the Usage prose: apps/web/e2e/witness-boot.test.mjs"
     " convicts every harness that imports the boot module of this shape, because the CI witness job serves nothing"
     " on a fixed port, so prose that names one instructs a reader to do what the runner cannot."),
    (r"\$\{url\}", "a request or log line built from a local copy of the preview address. The boot guard reads the "
     "health call through ${baseUrl}, and on CI a copy taken before the boot ran is the empty string, which is the "
     "\"Cannot navigate to invalid URL\" shape the guard exists for."),
    (r"baseUrl: url", "the report stamping the retired local copy instead of the module address"),
]

REQUIRED = [
    ('import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";', "the witness-boot import"),
    ("const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();", "the pinned tested sha"),
    ("...details, status });", "the recorder's status coming after the spread"),
    ('answerStatus: answer.status', "P5's renamed http status"),
    ("if (witness) await witness.stop();", "the teardown that releases the booted preview"),
    ("report.expectedApiFailures = expected;", "the tagged refusals moved to their own key at write time"),
    ("harnessError:", "the report written on a death before the report object"),
    ("const asked = menuStateAnswers;", "the probe round being taken before the menu is asserted on"),
    ('if (target.includes("/scenario/menu-state")) menuStateAnswers += 1;',
     "the answer the refresh round waits on actually being counted"),
    ("assert(menuStateAnswers > asked,",
     "the refresh round failing loudly when the right-click asked the service nothing"),
    ("  mkdirSync(outDir, { recursive: true });" + NL + "  await page.screenshot(file);",
     "the artifact folder being created at the point the first screenshot is written"),
    ("Boots its own full-stack preview through e2e/witness-boot.mjs",
     "the Usage header describing the boot the harness actually performs, rather than an attach address"),
    ("    witness = await ensurePreview(baseUrl, log);",
     "the boot being handed the module-scope attach target, which is the line apps/web/e2e/witness-boot.test.mjs matches"),
    ("    baseUrl = witness.baseUrl;",
     "the booted address adopted back into the module variable rather than into a local copy only"),
    ("const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);",
     "the first request that needs the runtime being made through the adopted module address, which is the line "
     "the boot guard measures the boot against"),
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
    "assert(preview.disabled === true,",
    "assert(!widened,",
)


# Ordering rules, by index of the first occurrence of each anchor. The boot guard on CI reads the teardown in
# this order too; holding it here means a reorder is caught by the instrument that makes the edit, not only by
# a test run hours later.
ORDERS = [
    ("if (witness) await witness.stop();", "stampWitnessReport(report, scenarios);",
     "the runtime is released before the report is stamped and written"),
]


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
    for first, second, why in ORDERS:
        a, b = work.find(first), work.find(second)
        if a < 0 or b < 0:
            problems.append("ordering rule unsatisfied because an anchor is absent: %s" % why)
        elif a > b:
            problems.append("ordering broken: %s" % why)
    return problems


# --- template extraction by scanner, not by pattern -----------------------------------------------------
#
# Two earlier drafts found the page-evaluation bodies with a regular expression over the whole file. The
# first stopped at the first inner backtick and truncated the nested ones; the second balanced the read by
# hand but still let a pattern choose where a body starts, so a comment containing "const x = ` plus a
# backtick invents a body and steals the real one's text. The scanner below walks the text the way the
# language does instead: line and block comments, single- and double-quoted strings, regex literals, and
# template literals whose ${...} regions are themselves code. Every template comes back with its exact span,
# and a construction that cannot close is reported as an error rather than silently read short.
#
# The src it emits is the template's own text with each ${...} region replaced by HOSTVAL and each escape
# pair replaced by one space, which is what lets a body be handed to `node --check` on its own.

TEMPLATE = "template"
INTERP = "interp"


def scan_templates(s):
    """Return (templates, errors) for JavaScript text s.

    templates is a list of dicts with start, end and src, in the order their closing backticks are reached.
    errors is empty for balanced text; a non-empty list means the extraction is not sound on this text, and
    no count taken from it may be quoted.
    """
    templates = []
    errors = []
    stack = [{"kind": "code", "braces": 0, "open": 0}]
    mode = None              # None | "line" | "block" | "'" | '"' | "regex" inside a code frame
    mode_open = 0            # where the carried-over mode opened, so its error can name a line
    in_class = False         # inside [...] of the current regex literal, where / is ordinary
    prev_sig = ""            # last significant code character, for the regex-vs-division question
    i = 0
    n = len(s)
    while i < n:
        top = stack[-1]
        c = s[i]
        if top["kind"] == TEMPLATE:
            if c == "\\":
                top["buf"].append(" ")
                i += 2
                continue
            if c == "`":
                templates.append({"start": top["start"], "end": i + 1, "src": "".join(top["buf"])})
                stack.pop()
                i += 1
                continue
            if c == "$" and i + 1 < n and s[i + 1] == "{":
                top["buf"].append("HOSTVAL")
                stack.append({"kind": INTERP, "braces": 0, "open": i})
                mode = None
                prev_sig = ""
                i += 2
                continue
            top["buf"].append(c)
            i += 1
            continue
        # A code frame: the carried-over modes first, then the characters that can open one.
        if mode == "line":
            while i < n and s[i] != NL:
                i += 1
            mode = None
            continue
        if mode == "block":
            j = s.find("*/", i)
            if j < 0:
                errors.append("unclosed block comment opened at line %d" % (s[:i].count(NL) + 1))
                return templates, errors
            i = j + 2
            mode = None
            continue
        if mode in ("'", '"'):
            if c == "\\":
                i += 2
                continue
            if c == mode:
                mode = None
                prev_sig = c
                i += 1
                continue
            if c == NL:
                errors.append("string opened at line %d is closed only by a newline"
                              % (s[:mode_open].count(NL) + 1))
                return templates, errors
            i += 1
            continue
        if mode == "regex":
            if c == "\\":
                i += 2
                continue
            if c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                mode = None
                i += 1
                while i < n and s[i].isalpha():
                    i += 1
                prev_sig = "/"
                continue
            elif c == NL:
                # A regex cannot span a newline. Reading it as division keeps a stray slash from
                # swallowing the rest of the file, which is the failure mode worth defending against.
                mode = None
                in_class = False
                continue
            i += 1
            continue
        if c == "/" and i + 1 < n and s[i + 1] == "/":
            mode, mode_open = "line", i
            i += 2
            continue
        if c == "/" and i + 1 < n and s[i + 1] == "*":
            mode, mode_open = "block", i
            i += 2
            continue
        if c == "/" and (prev_sig == "" or prev_sig in "(,=:[!&|?{};+-*%<>~^"):
            mode, mode_open = "regex", i
            in_class = False
            i += 1
            continue
        if c in ("'", '"'):
            mode, mode_open = c, i
            i += 1
            continue
        if c == "`":
            stack.append({"kind": TEMPLATE, "start": i, "buf": [], "braces": 0, "open": i})
            i += 1
            continue
        if c == "{":
            top["braces"] += 1
            prev_sig = c
            i += 1
            continue
        if c == "}":
            if top["kind"] == INTERP and top["braces"] == 0:
                stack.pop()
                prev_sig = c
                i += 1
                continue
            if top["braces"] > 0:
                top["braces"] -= 1
            prev_sig = c
            i += 1
            continue
        if not c.isspace():
            prev_sig = c
        i += 1
    for frame in stack:
        if frame["kind"] == TEMPLATE:
            errors.append("unclosed template literal opened at line %d"
                          % (s[:frame["start"]].count(NL) + 1))
        elif frame["kind"] == INTERP:
            errors.append("unclosed ${ opened at line %d" % (s[:frame["open"]].count(NL) + 1))
    return templates, errors


ASSIGN_BEFORE = re.compile(r"(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=\s*$")


def eval_bodies(work):
    """The harness's page-evaluation bodies, plus any scanner failure, as (bodies, scanner_errors).

    A template is a body when the code before it ends at `page.evaluate(` or `page.waitFor(` - the calls
    that hand the string to the browser - or when it is the value of a const/let and its text is an arrow
    function, which is the shape `registerState` and `projectMenu` above the boot have: assigned once,
    passed to page.evaluate by name later. Both shapes are read from the scanner's spans, so a backtick in
    a comment or a string cannot open one.
    """
    templates, errors = scan_templates(work)
    bodies = []
    for t in templates:
        stripped = work[:t["start"]].rstrip()
        line = work[:t["start"]].count(NL) + 1
        if stripped.endswith("page.evaluate(") or stripped.endswith("page.waitFor("):
            bodies.append((t["src"], line))
            continue
        m = ASSIGN_BEFORE.search(stripped)
        if m and "=>" in t["src"]:
            bodies.append((t["src"], line))
    return bodies, errors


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
    # The scanner judges planted text before it is allowed to count the harness's. Each control names the trap
    # it exists for, and the last column is what the pattern the scanner replaced would have counted on the
    # same text, so the record can say which controls the old discovery failed rather than assert that a
    # scanner is generally better than a regex.
    controls = [
        (
            "a comment that spells a template assignment",
            "// const bogus = ` this backtick is only prose" + NL
            + "page.evaluate(`(() => { return 1 })()`);" + NL,
            1, ["(() => { return 1 })()"], None,
        ),
        (
            "an apostrophe in a comment above a real body",
            "// don't stop the scan here" + NL + "const q = `(() => { return 6 })()`;" + NL,
            1, ["(() => { return 6 })()"], None,
        ),
        (
            "a backtick inside a double-quoted string",
            'const trap = "a = ` not a template, only a string";' + NL
            + "page.evaluate(`(() => { return 3 })()`);" + NL,
            1, ["(() => { return 3 })()"], None,
        ),
        (
            "a template nested inside an interpolation",
            "page.evaluate(`(() => { const t = ${ `inner ${1 + 2}` }; return t })()`);" + NL,
            2, ["(() => { const t = HOSTVAL; return t })()"], None,
        ),
        (
            "a regex literal beside a division inside one body",
            "page.evaluate(`(() => { const w = a.width / 2; const r = /[0-9]+$/; return w + String(r) })()`);" + NL,
            1, ["(() => { const w = a.width / 2; const r = /[0-9]+$/; return w + String(r) })()"], None,
        ),
        (
            "a template that never closes",
            "page.evaluate(`(() => { return 9 })()" + NL,
            0, [], "unclosed template literal",
        ),
    ]
    scanner_bad = 0
    for label, text, want_tpl, want_srcs, want_err in controls:
        tpl, errs = scan_templates(text)
        bodies, berrs = eval_bodies(text)
        pattern_starts = len(re.findall(r"(?:page\.evaluate\(\s*|(?:const|let)\s+\w+\s*=\s*)`", text))
        if want_err:
            ok = bool(errs) and any(want_err in e for e in errs) and not bodies
            verdict = "reported" if ok else "MISSED"
        else:
            ok = not errs and len(tpl) == want_tpl and [b[0] for b in bodies] == want_srcs
            verdict = "released" if ok else "WRONG"
        if not ok:
            scanner_bad += 1
        print("scanner [%s]: %s (%d templates, %d bodies, the replaced pattern saw %d starts)%s"
              % (label, verdict, len(tpl), len(bodies), pattern_starts,
                 "" if ok else " -> " + ((errs or ["shape mismatch"])[:1][0])[:70]))
    if scanner_bad:
        print("SELFTEST RED %d of %d scanner controls did not come out as intended" % (scanner_bad, len(controls)))
        return 1
    print("parse gate: %d bodies judged identically before and after the edits, all released; a planted stray "
          "parenthesis convicted, a brace inside an interpolation handled, %d scanner controls judged correctly "
          "and the never-closed template reported rather than read short" % (len(good_bodies), len(controls)))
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
            "    witness = await ensurePreview(baseUrl, log);",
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
        (
            "the probe round collapsed back to a fixed sleep",
            "  const asked = menuStateAnswers;",
            "  await sleep(900);",
            "required text missing: const asked = menuStateAnswers;",
            1,
        ),
        (
            "the refresh wait removed so a silent probe reads green",
            "  assert(menuStateAnswers > asked," + NL
            + "    `right-clicking ${projectId} never asked the service for a menu answer, so nothing was refreshed`);",
            "  void menuStateAnswers;",
            "required text missing: assert(menuStateAnswers > asked,",
            1,
        ),
        (
            "the menu-state response no longer counted",
            'if (target.includes("/scenario/menu-state")) menuStateAnswers += 1;',
            "if (false) menuStateAnswers += 1;",
            'required text missing: if (target.includes("/scenario/menu-state"))',
            1,
        ),
        (
            "the pp.25 screen assertion softened",
            "assert(preview.disabled === true,",
            "assert(preview.disabled !== false || true,",
            "must NOT touch is gone: assert(preview.disabled === true,",
            2,
        ),
        (
            "artifact folders moved back to module load",
            "// Both folders are created where they are written, in capture and in the report writer below.",
            "mkdirSync(outDir, { recursive: true });",
            "forbidden shape survived: (?m)^mkdirSync",
            1,
        ),
        (
            "the first screenshot taken into a folder that does not exist",
            "  mkdirSync(outDir, { recursive: true });" + NL + "  await page.screenshot(file);",
            "  await page.screenshot(file);",
            "required text missing:   mkdirSync(outDir, { recursive: true });",
            1,
        ),
        (
            "the Usage header restored to the magic port the boot guard convicts",
            " *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/projects-scenario-menu-state-e2e.mjs" + NL
            + " *" + NL
            + " *   Boots its own full-stack preview through e2e/witness-boot.mjs, which takes a free port and its own",
            " *   node e2e/projects-scenario-menu-state-e2e.mjs            # starts its own runtime" + NL
            + " *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/projects-scenario-menu-state-e2e.mjs",
            "forbidden shape survived: 127\\.0\\.0\\.1:4",
            1,
        ),
        (
            "the Usage header's boot description deleted, leaving the port prose-free but silent",
            "Boots its own full-stack preview through e2e/witness-boot.mjs",
            "Runs against whatever the shell had running",
            "required text missing: Boots its own full-stack preview",
            1,
        ),
        (
            "the boot handed a local copy instead of the module attach target",
            "    witness = await ensurePreview(baseUrl, log);" + NL
            + "    baseUrl = witness.baseUrl;",
            "    witness = await ensurePreview(url, log);" + NL
            + "    url = witness.baseUrl;",
            "required text missing:     witness = await ensurePreview(baseUrl, log);",
            1,
        ),
        (
            "the booted address adopted into a local copy only, leaving baseUrl empty on a boot",
            "    baseUrl = witness.baseUrl;",
            "    url = witness.baseUrl;",
            "required text missing:     baseUrl = witness.baseUrl;",
            1,
        ),
        (
            "the health call rebuilt from the retired local copy",
            "    const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);",
            "    const health = await waitForHttp(`${url}/preview/health`, 30000);",
            "forbidden shape survived: \\$\\{url\\}",
            1,
        ),
        (
            "the report stamped and the runtime released in the retired order",
            "    if (witness) await witness.stop();" + NL
            + "    if (page?.cdp) page.cdp.close();" + NL
            + "    if (chrome?.stop) await chrome.stop();" + NL
            + "    if (report) {",
            "    if (report) {" + NL
            + "      stampWitnessReport(report, scenarios);" + NL
            + "    }" + NL
            + "    if (witness) await witness.stop();" + NL
            + "    if (page?.cdp) page.cdp.close();" + NL
            + "    if (chrome?.stop) await chrome.stop();" + NL
            + "    if (report) {",
            "ordering broken: the runtime is released before the report is stamped",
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
