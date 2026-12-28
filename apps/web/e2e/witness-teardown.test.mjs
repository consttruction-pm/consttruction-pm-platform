/**
 * WT — unit checks for e2e/witness-teardown.mjs and for the two harnesses it repairs.
 *
 * Measured on the development host on 2026-12-24: `D:\Temp` held 154 `cubi-preview-chrome-*` and
 * `cubi-preview-e2e-*` directories, all created that same day, 2 294 133 499 bytes of dead Chrome user-data
 * and preview-runtime scratch. Two harnesses cause it: `preview-e2e.mjs` retires its Chrome profile but not
 * the managed runtime directory, and `vercel-preview-workspace.mjs` SIGTERMs the parent Chrome and never
 * touches the profile at all. This unit adds the teardown; these tests are what stops the teardown from
 * rotting back out, and — equally — what stops it from reaching anywhere it should not.
 *
 * Two halves, because the failure has two halves. Behavioural tests drive the real functions against real
 * temp directories, including the negative controls: a path outside the two families, and a directory that
 * cannot be claimed, must both survive untouched. Static tests read the two harnesses and pin the shapes the
 * browser runs depend on, because a witness leg that is killed mid-flight cannot demonstrate its own
 * teardown, and a leaked profile is only visible days later as a full disk.
 *
 * Nothing here touches the evidence contract. The report key lists of both harnesses, the stdout witness
 * lines, and the `stop()` semantics that other lines' harnesses read `runtime.database` through are all
 * asserted to be exactly what they were before — that is what "without changing the witness contract" means
 * as a test rather than as a promise.
 *
 * Usage: node --test e2e/witness-teardown.test.mjs
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import {
  DEFAULT_MAX_AGE_MS,
  KEEP_TMP_ENV,
  RECLAIM_PREFIXES,
  clearReadOnlyTree,
  isReclaimableScratch,
  keepTempRequested,
  newestMtimeMs,
  reclaimStaleTempProfiles,
  removeTempProfile,
  stopChromeTree,
} from "./witness-teardown.mjs";

const here = dirname(fileURLToPath(import.meta.url));
/**
 * Sources are read with platform line endings normalised to \n, as witness-boot.test.mjs does.
 *
 * Every rule below is an anchored line regex or a line window from split("\n"); a carriage return at the end
 * of a line defeats both, and Git yields CRLF working files on this host. Without this the guard is red on a
 * checkout that carries the teardown, which is worse than having no guard.
 */
const normalise = (text) => text.replace(/\r\n?/g, "\n");
const read = (name) => normalise(readFileSync(join(here, name), "utf8"));

const HOUR = 60 * 60 * 1000;

/**
 * A fixture that is indistinguishable from a leaked profile: same parent, same family prefix, a `Default/`
 * tree inside. Removal goes through the module under test, so a bug in `removeTempProfile` also breaks the
 * cleanup of these fixtures rather than quietly leaving scratch behind on the runner.
 */
function makeProfile(prefix = "cubi-preview-chrome-", { readOnlyFile = false } = {}) {
  const path = mkdtempSync(join(tmpdir(), prefix));
  const inner = join(path, "Default");
  mkdirSync(inner);
  const preferences = join(inner, "Preferences");
  writeFileSync(preferences, "{}");
  if (readOnlyFile) chmodSync(preferences, 0o444);
  return { path, name: basename(path) };
}

function disposeProfile(path) {
  try {
    clearReadOnlyTree(path);
    rmSync(path, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  } catch {
    // A fixture that survives a failed assertion is a temp-dir note, not a second failure.
  }
}

function ageMs(path, ms) {
  const when = new Date(Date.now() - ms);
  utimesSync(path, when, when);
}

/**
 * A real foreign handle on the tree, not a synthetic claim collision.
 *
 * Measured on the Windows development host on 2026-12-24: with a second node process holding one file open
 * inside an aged profile, the claim rename answers EPERM and the directory is left exactly where it was; once
 * that process exits, the same directory is removed. POSIX gives a rename no such veto, so the platform that
 * this host is on is what the hard assertion is for, and every platform gets the honesty check that the
 * reported outcome matches whether the bytes are really gone.
 *
 * Re-measured on the same host on 2026-12-28 at `f8b044d77`, because this leg had gone red: the child's
 * `openSync` became visible 1,232-1,820 ms after spawn across 5 trials (`D:/Temp/row103/measure-holder-readiness.mjs`,
 * a marker file written by the child after the open returns), while this leg waited a flat 1,200 ms. Every one
 * of those 5 trials then answered `removed`, and the same 5 answered `held_EPERM` once the marker was waited for.
 * So the reclaim path was never wrong here; the leg was grading a window in which nothing was yet holding
 * anything. The wait is now on the child's own readiness marker, and the assertions are unchanged.
 */
test("a profile another process is holding open is not reported as removed", async (t) => {
  const mine = makeProfile();
  for (const part of [join(mine.path, "Default", "Preferences"), join(mine.path, "Default"), mine.path]) {
    ageMs(part, DEFAULT_MAX_AGE_MS + HOUR);
  }
  const leaf = join(mine.path, "Default", "Preferences");
  // Deliberately outside both reclaim families: a marker the sweep could mistake for a profile would make this
  // leg's own fixture a leak candidate.
  const marker = join(dirname(mine.path), `cubi-witness-holder-${mine.name}.ready`);
  rmSync(marker, { force: true });
  const holder = spawn(
    process.execPath,
    ["-e", `const fs = require("node:fs");`
      + `fs.openSync(${JSON.stringify(leaf)}, "r");`
      + `fs.writeFileSync(${JSON.stringify(marker)}, String(process.pid));`
      + `setTimeout(() => {}, 30000);`],
    { stdio: "ignore" },
  );
  t.after(() => {
    try {
      holder.kill("SIGKILL");
    } catch {
      // gone
    }
    rmSync(marker, { force: true });
    disposeProfile(mine.path);
  });
  // The budget is named, not implied: cold `node -e` on this host reached its open in 1,232-1,820 ms measured,
  // so a wait tuned to any number below that is a race that quietly grades the wrong window.
  const READY_BUDGET_MS = 20_000;
  const readyBy = Date.now() + READY_BUDGET_MS;
  while (!existsSync(marker) && Date.now() < readyBy) {
    await new Promise((done) => setTimeout(done, 50));
  }
  assert.ok(existsSync(marker),
    `the holder never reported its open within ${READY_BUDGET_MS} ms, so nothing was holding the profile`);
  assert.equal(holder.exitCode, null, "the holder process died before the probe ran");

  const result = removeTempProfile(mine.path, { log: () => {} });
  assert.equal(result.removed, existsSync(mine.path) === false, "the report disagrees with the directory on disk");
  if (process.platform === "win32") {
    assert.match(result.reason, /^held_/, "a held profile must not be counted as reclaimed on Windows");
    assert.ok(existsSync(leaf), "the refusal has to leave the profile intact");
  }
  holder.kill("SIGKILL");
  await new Promise((done) => holder.once("exit", done));
  const after = removeTempProfile(mine.path, { log: () => {} });
  assert.equal(after.removed, true, `once the handle is gone the same profile must empty: ${after.reason}`);
});

test("only the two documented families are reclaimable, and the refusal is not a formality", (t) => {
  const mine = makeProfile();
  const other = makeProfile("cubi-form-e2e-"); // written by form-builder-e2e.mjs, deliberately out of scope
  const file = join(resolve(tmpdir()), "cubi-preview-e2e-not-a-directory");
  writeFileSync(file, "");
  const inRepo = join(here, "cubi-preview-e2e-repo-fixture");
  mkdirSync(inRepo);
  t.after(() => {
    disposeProfile(mine.path);
    disposeProfile(other.path);
    rmSync(file, { force: true });
    rmSync(inRepo, { recursive: true, force: true });
  });

  assert.equal(isReclaimableScratch(mine.path), true, "a profile the harnesses make must be reclaimable");
  assert.equal(isReclaimableScratch(other.path), false, "another harness's family is not this unit's to delete");
  assert.equal(isReclaimableScratch(file), false, "a file with a harness name is not a scratch directory");
  assert.equal(isReclaimableScratch(join(mine.path, "Default")), false, "a child of a profile is not a profile");
  assert.equal(existsSync(inRepo), true);
  assert.equal(isReclaimableScratch(inRepo), false, "a real directory with a harness name inside the repo must never qualify");
  assert.equal(isReclaimableScratch(missingUnderTmp()), false, "an absent path cannot be classified as scratch");
  assert.equal(isReclaimableScratch(null), false);
  assert.equal(isReclaimableScratch(""), false);

  // And the refusals actually protect the directories, rather than only reporting on them.
  const otherResult = removeTempProfile(other.path, { log: () => {} });
  assert.equal(otherResult.removed, false);
  assert.equal(otherResult.reason, "not_harness_scratch");
  assert.ok(existsSync(other.path), "a refused directory must still be on disk");
  const insideResult = removeTempProfile(join(mine.path, "Default"), { log: () => {} });
  assert.equal(insideResult.reason, "not_harness_scratch");
  assert.ok(existsSync(join(mine.path, "Default")), "the sweep may never delete through a profile into its contents");
  assert.equal(removeTempProfile(inRepo, { log: () => {} }).reason, "not_harness_scratch");
  assert.ok(existsSync(inRepo), "the guard is the only thing between a harness bug and the working tree");
});

function missingUnderTmp() {
  const path = join(resolve(tmpdir()), "cubi-preview-chrome-does-not-exist");
  rmSync(path, { recursive: true, force: true });
  return path;
}

test("a profile is retired through a claim rename, read-only contents included, and never by path alone", (t) => {
  const plain = makeProfile();
  const locked = makeProfile("cubi-preview-e2e-", { readOnlyFile: true });
  t.after(() => {
    disposeProfile(plain.path);
    disposeProfile(locked.path);
  });

  const first = removeTempProfile(plain.path, { log: () => {} });
  assert.equal(first.reason, "removed", `${first.reason}: a plain profile has to empty`);
  assert.equal(first.removed, true);
  assert.equal(existsSync(plain.path), false);
  assert.equal(existsSync(`${plain.path}.del-${process.pid}`), false, "the claim name must not survive the run either");

  // The read-only fixture is the shape the manual cleanup pass of 2026-12-24 needed an onerror chmod for.
  const second = removeTempProfile(locked.path, { log: () => {} });
  assert.equal(second.removed, true, `read-only profile survived: ${second.reason}`);
  assert.equal(existsSync(locked.path), false);

  // An absent path is done, not a leak: main() can reach its teardown twice across a restart proof.
  const gone = removeTempProfile(plain.path, { log: () => {} });
  assert.deepEqual(gone, { removed: true, reason: "already_absent" });
});

test("a directory that cannot be claimed is left exactly where it was", (t) => {
  const mine = makeProfile();
  // The claim name is the one removeTempProfile will ask for, and a non-empty directory in its place makes
  // the rename fail the same way a live handle does. This is the negative control for the claim being the
  // liveness proof: without it, a removeTempProfile that simply deleted first would pass every test above.
  const claim = join(resolve(tmpdir()), `${mine.name}.del-${process.pid}`);
  mkdirSync(claim);
  writeFileSync(join(claim, "holder"), "x");
  t.after(() => {
    disposeProfile(mine.path);
    disposeProfile(claim);
  });

  const lines = [];
  const result = removeTempProfile(mine.path, { log: (line) => lines.push(line) });
  assert.equal(result.removed, false, "a profile whose claim rename was refused cannot be reported as removed");
  assert.match(result.reason, /^held_/);
  assert.ok(existsSync(mine.path), "the refused profile must be untouched at its original path");
  assert.equal(existsSync(join(mine.path, "Default", "Preferences")), true);
  assert.ok(lines.some((line) => line.includes("still held open")), `the refusal must be logged, saw: ${lines.join(" | ")}`);
});

test("staleness is the newest mtime anywhere inside, not the directory entry", (t) => {
  const agedEntry = makeProfile();
  const trulyCold = makeProfile("cubi-preview-e2e-");
  t.after(() => {
    disposeProfile(agedEntry.path);
    disposeProfile(trulyCold.path);
  });

  // Chrome writes into Default/ long after the profile root stops changing, so the entry alone lies.
  ageMs(agedEntry.path, DEFAULT_MAX_AGE_MS + 10 * 60 * 1000);
  assert.ok(newestMtimeMs(agedEntry.path) > Date.now() - HOUR / 2, "a fresh file inside must still read as fresh");
  for (const part of [join(trulyCold.path, "Default", "Preferences"), join(trulyCold.path, "Default"), trulyCold.path]) {
    ageMs(part, DEFAULT_MAX_AGE_MS + HOUR);
  }
  assert.ok(newestMtimeMs(trulyCold.path) < Date.now() - DEFAULT_MAX_AGE_MS, "the cold fixture is not cold inside");

  const outcome = reclaimStaleTempProfiles({ log: () => {} });
  t.after(() => disposeProfile(trulyCold.path));
  assert.ok(outcome.removed.includes(trulyCold.name), "a cold profile of a documented family must be reclaimed");
  assert.equal(existsSync(trulyCold.path), false);
  assert.equal(outcome.removed.includes(agedEntry.name), false, "the sweep reached a profile whose contents are fresh");
  assert.ok(existsSync(agedEntry.path), "the same");
  assert.ok(outcome.kept_fresh > 0);
  assert.equal(outcome.refused, 0, "the sweep counted a name it could not classify; families and temp root disagree");
});

test("a sweep that cannot rename a live profile leaves it alone", (t) => {
  const mine = makeProfile();
  for (const part of [join(mine.path, "Default", "Preferences"), join(mine.path, "Default"), mine.path]) {
    ageMs(part, DEFAULT_MAX_AGE_MS + HOUR);
  }
  const claim = join(resolve(tmpdir()), `${mine.name}.del-${process.pid}`);
  mkdirSync(claim);
  writeFileSync(join(claim, "holder"), "x");
  t.after(() => {
    disposeProfile(mine.path);
    disposeProfile(claim);
  });

  const outcome = reclaimStaleTempProfiles({ log: () => {} });
  assert.ok(outcome.kept_held >= 1, "a held profile has to be counted, not silently dropped");
  assert.equal(outcome.removed.includes(mine.name), false);
  assert.ok(existsSync(mine.path), "a live profile must survive the sweep in its own location");
});

test(`${KEEP_TMP_ENV}=1 keeps every profile for a debugging run`, (t) => {
  const previous = process.env[KEEP_TMP_ENV];
  process.env[KEEP_TMP_ENV] = "1";
  t.after(() => {
    if (previous === undefined) delete process.env[KEEP_TMP_ENV];
    else process.env[KEEP_TMP_ENV] = previous;
  });
  assert.equal(keepTempRequested(), true);
  assert.equal(keepTempRequested({}), false, "the flag has to be readable from an injected environment too");

  const mine = makeProfile();
  ageMs(mine.path, DEFAULT_MAX_AGE_MS + HOUR);
  t.after(() => disposeProfile(mine.path));
  const removed = removeTempProfile(mine.path, { log: () => {} });
  assert.deepEqual(removed, { removed: false, reason: "kept_by_env" });
  const swept = reclaimStaleTempProfiles({ log: () => {} });
  assert.deepEqual(swept, { removed: [], kept_fresh: 0, kept_held: 0, refused: 0 });
  assert.ok(existsSync(mine.path), "the keep flag must not delete anything");
});

test("the sweep only ever names what it was authorised to name", () => {
  assert.deepEqual([...RECLAIM_PREFIXES].sort(), ["cubi-preview-chrome-", "cubi-preview-e2e-"]);
  assert.ok(Object.isFrozen(RECLAIM_PREFIXES), "the authorised families are a contract, not a working list");
  assert.equal(DEFAULT_MAX_AGE_MS, 6 * HOUR, "the quiet window the owner was told about");
  // The census, both directions: every temp family the two repaired harnesses create is covered, and the two
  // this unit deliberately leaves alone stay outside it. A fifth family appearing in either file is a change
  // of scope, which is what this assertion is for.
  const created = new Set();
  for (const file of ["preview-e2e.mjs", "vercel-preview-workspace.mjs"]) {
    for (const m of read(file).matchAll(/mkdtempSync\(join\(tmpdir\(\), "([^"]+)"\)\)/g)) created.add(m[1]);
  }
  assert.deepEqual([...created].sort(), [...RECLAIM_PREFIXES].sort(), `the repaired harnesses create ${[...created].join(", ")}`);
  for (const foreign of ["cubi-form-e2e-", "cubi-prod-e2e-"]) {
    assert.equal(RECLAIM_PREFIXES.includes(foreign), false, `${foreign} belongs to another harness and must stay unlisted`);
  }
});

test("stopping a browser means the whole tree, and a dead child is not an error", async (t) => {
  assert.equal(await stopChromeTree(null), true, "a launch that never spawned must still be stoppable");
  const child = spawn(process.execPath, ["-e", "setTimeout(() => {}, 60000)"], { stdio: "ignore" });
  t.after(() => {
    try {
      child.kill("SIGKILL");
    } catch {
      // gone
    }
  });
  assert.equal(await stopChromeTree(child, { timeoutMs: 15000 }), true, "the child was not seen to exit");
  assert.ok(child.exitCode !== null || child.signalCode !== null, "stopChromeTree reported success on a live child");
  assert.equal(await stopChromeTree(child), true, "stopping an already-stopped child must be a no-op, not a throw");
});

/**
 * The teardown shape of `vercel-preview-workspace.mjs`, as findings rather than inline assertions, so the same
 * rules can be pointed at planted regressions (see the falsification test) and not only at the file.
 */
function functionBlock(src, header) {
  const at = src.indexOf(header);
  if (at < 0) return null;
  // Counting from the first brace would stop at a destructured parameter default: `function f({ a = 1 } = {})`
  // closes its depth inside the parameter list and hands back a block with no body in it at all. The walk
  // starts after the parameter list closes, which is where a body brace counter is meaningful.
  const paramsEnd = src.indexOf(")", at);
  const body = paramsEnd < 0 ? at : src.indexOf("{", paramsEnd);
  if (body < 0) return null;
  let depth = 0;
  for (let i = body; i < src.length; i += 1) {
    if (src[i] === "{") depth += 1;
    else if (src[i] === "}") {
      depth -= 1;
      if (depth === 0) return src.slice(at, i + 1);
    }
  }
  return null;
}

/** Code lines of a block: a comment that quotes the old defect must not read as the defect being back. */
function codeOnly(block) {
  return block.split("\n").filter((line) => !/^\s*(?:\/\/|\*)/.test(line)).join("\n");
}

/**
 * Every two-space `} finally {` block in a file, closed at the matching two-space `}`.
 *
 * The teardown rules are read from these rather than from a brace walk of main(), because both harnesses
 * carry page.evaluate snippets inside template literals whose braces a naive counter cannot tell from code.
 * A harness with no teardown at all simply yields no blocks, which is what the rules below report.
 */
function finallyBlocks(src) {
  const out = [];
  const opener = /\n  \} finally \{/g;
  let match;
  while ((match = opener.exec(src))) {
    const end = src.indexOf("\n  }", match.index + 5);
    if (end < 0) continue;
    out.push(src.slice(match.index, end + 4));
  }
  return out;
}

function vercelTeardownFindings(src) {
  const findings = [];
  if (!src.includes('from "./witness-teardown.mjs"')) return ["vercel-preview-workspace.mjs no longer imports ./witness-teardown.mjs"];

  const launch = functionBlock(src, "async function launchChrome()");
  if (!launch) return ["launchChrome() is gone from vercel-preview-workspace.mjs"];
  if (!/mkdtempSync\(join\(tmpdir\(\), "cubi-preview-e2e-"\)\)/.test(launch)) findings.push("launchChrome no longer makes its profile in the family this unit reclaims");
  if (!/return await bootChrome\(userDataDir, started\);/.test(launch)) findings.push("the profile path no longer reaches a scope that can delete it on a failed boot");
  if (!/await stopChromeTree\(started\.child\);/.test(launch)) findings.push("a failed boot leaves the spawned browser holding the profile open");
  if (!/removeTempProfile\(userDataDir/.test(launch)) findings.push("a failed boot leaves the profile directory behind");
  const boot = functionBlock(src, "async function bootChrome(");
  if (!boot) findings.push("bootChrome() is gone, so nothing between mkdtemp and the CDP target is bounded");
  else {
    if (!/started\.child = child;/.test(boot)) findings.push("bootChrome never hands the child back to the failure path");
    if (!/return \{ child, userDataDir, cdp: await Cdp\.connect\(/.test(boot)) findings.push("bootChrome does not return userDataDir, so main()'s teardown has no path to remove");
  }

  const main = src.slice(src.indexOf("async function main()"));
  if (!main.startsWith("async function main()")) return findings.concat("main() is gone from vercel-preview-workspace.mjs");
  if (!/reclaimStaleTempProfiles\(\{ log: \(line\) => process\.stderr\.write/.test(main)) findings.push("main() does not sweep the scratch its interrupted predecessors left behind");
  if (!/const chrome = await launchChrome\(\);/.test(main)) findings.push("main() no longer boots Chrome where this rule can find it; re-read the shape");
  const fin = finallyBlocks(src).find((block) => block.includes("chrome.child") || block.includes("chrome.cdp"));
  const finCode = fin ? codeOnly(fin) : "";
  if (!fin) findings.push("main() has no finally that retires the browser it launched");
  else {
    if (/chrome\.child\.kill\(/.test(finCode)) findings.push("the finally is back to killing only the parent Chrome process");
    if (!/await stopChromeTree\(chrome\.child\);/.test(finCode)) findings.push("the finally does not tree-kill the browser it started");
    if (!/removeTempProfile\(chrome\.userDataDir/.test(finCode)) findings.push("the finally does not retire the profile directory");
    if (!/chrome\.cdp\?\.socket\?\.close\(\);/.test(finCode)) findings.push("the finally leaves the CDP socket open past the run");
  }

  // The evidence contract, pinned rather than paraphrased: this unit may add a teardown and nothing else.
  assert.match(
    src,
    /const report = \{\n    contract: "cubi-vercel-preview-workspace\.v1",\n    base_url: baseUrl,\n    project,\n    checks: CHECKS,\n    screenshots: SCREENSHOTS,\n    errors: ERRORS,\n    console: \[\],\n    finished_at: new Date\(\)\.toISOString\(\),\n  \};\n  writeFileSync\(join\(artifactsDir, "vercel-preview-workspace\.json"\)/,
    "the witness report shape changed — this unit is not allowed to touch it",
  );

  // stdout is the witness protocol: `ok - <name>` plus one summary line, and nothing else. Teardown noise has
  // to go to stderr or a reader that counts checks would start counting file names.
  const stdoutLines = src.split("\n").filter((line) => !/^\s*(?:\/\/|\*)/.test(line) && line.includes("process.stdout.write"));
  const unexpected = stdoutLines.filter((line) => !/ok - \$\{name\}|checks passed, \$\{ERRORS\.length\} errors/.test(line));
  if (unexpected.length) findings.push(`writes to stdout outside the witness protocol: ${unexpected.map((l) => l.trim().slice(0, 50)).join(" | ")}`);
  return findings;
}

test("vercel-preview-workspace retires its browser and its profile on every exit path", () => {
  const findings = vercelTeardownFindings(read("vercel-preview-workspace.mjs"));
  assert.deepEqual(findings, [], `${findings.length} leak shape(s): ${findings.join("; ")}`);
});

/**
 * The teardown shape of `preview-e2e.mjs`, plus the parts of it another line depends on.
 *
 * This file is imported by every full-stack witness on the line, 27 of them through `startManagedRuntime`,
 * and those callers read `runtime.database` after their own boot. So the rule is two-sided: the runtime
 * directory has to be retired at the end of a run, and the surface that hands it out must not change shape.
 */
function previewE2eFindings(src) {
  const findings = [];
  const imported = src.match(/^import \{([^}]*)\} from "\.\/witness-teardown\.mjs";$/m);
  if (!imported) return ["preview-e2e.mjs no longer imports ./witness-teardown.mjs"];
  const names = imported[1].split(",").map((part) => part.trim()).filter(Boolean);
  for (const part of names) assert.match(part, /^[A-Za-z_$][\w$]*$/, `import ${part} is aliased; the rules below read the exported names`);
  for (const needed of ["reclaimStaleTempProfiles", "removeTempProfile"]) {
    if (!names.includes(needed)) findings.push(`the teardown import is missing ${needed} (${names.join(", ") || "empty"})`);
  }

  // A sweep at module scope would run for all 164 importers of this file, on their import, and could reach a
  // profile a sibling harness is driving right now. It belongs to a direct run and nowhere else.
  const sweepAt = src.split("\n").findIndex((line) => /^\s*reclaimStaleTempProfiles\(/.test(line));
  const directAt = src.split("\n").findIndex((line) => /^if \(isDirectInvocation\) \{$/.test(line));
  if (sweepAt < 0) findings.push("no stale-scratch sweep runs on a direct invocation");
  else if (directAt < 0 || sweepAt < directAt) findings.push(`the sweep sits at line ${sweepAt + 1}, ahead of the direct-invocation guard at ${directAt + 1}, so importing harnesses would sweep on import`);

  const runtime = functionBlock(src, "async function startManagedRuntime(");
  if (!runtime) return findings.concat("startManagedRuntime() is gone; the runtime teardown rule needs re-reading");
  if (!/return \{\s*baseUrl,\s*health,\s*logFile,\s*runtimeDir,\s*database,\s*stop: \(\) => stopProcessTree\(child\),?\s*\};/.test(runtime)) {
    findings.push("startManagedRuntime no longer returns { baseUrl, health, logFile, runtimeDir, database, stop } — 27 importers read runtime.database off that shape");
  }
  if (!/if \(!existingDatabase\) removeTempProfile\(runtimeDir, \{ log \}\);/.test(runtime)) {
    findings.push("a runtime that never reaches health still leaks its directory");
  }

  const fin = finallyBlocks(src).find((block) => block.includes("removeChromeProfile(chrome.userDataDir"));
  const finCode = fin ? codeOnly(fin) : "";
  if (!fin) findings.push("no finally retires the isolated Chrome profile any more");
  else {
    const stopAt = finCode.indexOf("if (managed) await managed.stop();");
    const retireAt = finCode.indexOf("removeTempProfile(managed.runtimeDir");
    if (stopAt < 0) findings.push("the managed runtime is no longer stopped in the finally");
    if (retireAt < 0) findings.push("the managed runtime directory is never retired, which is the leak this unit exists for");
    else if (stopAt >= 0 && retireAt < stopAt) findings.push("the runtime directory is removed while the server still holds its sqlite open");
  }
  // The retry policy that already worked is not this unit's to retune.
  const remover = functionBlock(src, "async function removeChromeProfile(");
  if (!remover) findings.push("removeChromeProfile() is gone; the retry policy below cannot be compared");
  else if (!/for \(let attempt = 0; attempt < 60; attempt \+= 1\)/.test(remover) || !/sleep\(150\)/.test(remover)) {
    findings.push("removeChromeProfile's 60x150ms retry was retuned, which is outside this unit");
  }
  return findings;
}

test("preview-e2e retires its runtime directory without changing what importers read", () => {
  const findings = previewE2eFindings(read("preview-e2e.mjs"));
  assert.deepEqual(findings, [], `${findings.length} shape problem(s): ${findings.join("; ")}`);
});

/**
 * The static rules are only trusted because they still fire on the regression each was written for. Every
 * plant is the file's own text edited back to its pre-unit shape; a plant that stops matching is reported
 * rather than passing vacuously, the way the CB-50 bail rule does.
 */
test("the teardown rules still fire on the leaks they exist to catch", () => {
  const vercel = read("vercel-preview-workspace.mjs");
  const vercelPlants = [
    ["parent-only kill back in the finally", (s) => replaceOnce(s, "    await stopChromeTree(chrome.child);", "    chrome.child.kill(\"SIGTERM\");")],
    ["the profile path stops reaching main()", (s) => replaceOnce(s, "return { child, userDataDir, cdp: await Cdp.connect(", "return { child, cdp: await Cdp.connect(")],
    ["a failed boot leaks the browser", (s) => replaceOnce(s, "    await stopChromeTree(started.child);\n", "")],
    ["a failed boot leaks the profile", (s) => replaceOnce(s, "removeTempProfile(userDataDir", "void (userDataDir")],
    ["no sweep at all", (s) => replaceOnce(s, "reclaimStaleTempProfiles({ log: (line) => process.stderr.write(`${line}\\n`) });\n  ", "")],
    ["teardown noise onto the witness stdout", (s) => replaceOnce(s, "removeTempProfile(chrome.userDataDir, { log: (line) => process.stderr.write", "removeTempProfile(chrome.userDataDir, { log: (line) => process.stdout.write")],
    ["a report field renamed", (s) => replaceOnce(s, 'contract: "cubi-vercel-preview-workspace.v1"', 'contract: "cubi-vercel-preview-workspace.v2"')],
  ];
  const caughtVercel = [];
  for (const [tag, mutate] of vercelPlants) {
    const mutated = mutate(vercel);
    if (mutated === vercel) throw new Error(`the vercel plant no longer matches the file; the rule is untested: ${tag}`);
    if (tag === "a report field renamed") {
      // The contract pin is an assert, not a finding — prove it holds.
      assert.throws(() => vercelTeardownFindings(mutated), /witness report shape changed/, `the report contract no longer pins itself: ${tag}`);
      caughtVercel.push(tag);
      continue;
    }
    const findings = vercelTeardownFindings(mutated);
    assert.ok(findings.length, `the rule missed the planted regression: ${tag}`);
    caughtVercel.push(tag);
  }
  assert.equal(caughtVercel.length, vercelPlants.length);
  assert.deepEqual(vercelTeardownFindings(vercel), [], "the repaired harness must read clean");

  const preview = read("preview-e2e.mjs");
  const previewPlants = [
    ["the runtime directory left behind", (s) => replaceOnce(s, "      const result = removeTempProfile(managed.runtimeDir, { log });\n", "")],
    ["the sweep moved to module scope", (s) => replaceOnce(s, "if (isDirectInvocation) {", "reclaimStaleTempProfiles({ log });\nif (isDirectInvocation) {")],
    ["stop() loses runtimeDir for the importers", (s) => replaceOnce(s, "    runtimeDir,\n    database,", "    database,")],
    ["a boot that never reaches health keeps its directory", (s) => replaceOnce(s, "    if (!existingDatabase) removeTempProfile(runtimeDir, { log });\n", "")],
    ["the Chrome profile teardown dropped", (s) => replaceOnce(s, "      if (chrome) await removeChromeProfile(chrome.userDataDir);", "      if (chrome) void chrome.userDataDir;")],
    ["someone retuned the working retry", (s) => replaceOnce(s, "for (let attempt = 0; attempt < 60; attempt += 1)", "for (let attempt = 0; attempt < 3; attempt += 1)")],
  ];
  for (const [tag, mutate] of previewPlants) {
    const mutated = mutate(preview);
    if (mutated === preview) throw new Error(`the preview plant no longer matches the file; the rule is untested: ${tag}`);
    assert.ok(previewE2eFindings(mutated).length, `the rule missed the planted regression: ${tag}`);
  }
  assert.deepEqual(previewE2eFindings(preview), [], "the repaired harness must read clean");
});

function replaceOnce(source, from, to) {
  const at = source.indexOf(from);
  if (at < 0) return source;
  return `${source.slice(0, at)}${to}${source.slice(at + from.length)}`;
}

test("the module keeps its own promises: no side effects on import, and a direct run reports counts", () => {
  const src = read("witness-teardown.mjs");
  // 164 harnesses import preview-e2e.mjs, which imports this module. A sweep at module scope would delete
  // another line's scratch the moment a witness file was loaded, so the sweep has to sit behind the guard.
  assert.match(src, /^const isDirectInvocation =$/m, "the direct-invocation guard is gone from witness-teardown.mjs");
  const guardAt = src.indexOf("if (isDirectInvocation) {");
  const sweepAt = src.indexOf("reclaimStaleTempProfiles({ log: (line) => process.stdout.write");
  assert.ok(guardAt >= 0 && sweepAt > guardAt, "the CLI sweep must only run when the file is executed directly");
  assert.equal(src.includes("process.exit("), false, "the teardown module must not end the witness process");
  assert.equal(/artifacts|evidence\.json|screenshots/.test(src.split("export function")[0].replace(/^\/\*[\s\S]*?\*\//, "")), false, "code paths outside os.tmpdir() are not this module's to delete");
  for (const fn of ["isReclaimableScratch", "newestMtimeMs", "removeTempProfile", "reclaimStaleTempProfiles", "stopChromeTree", "clearReadOnlyTree"]) {
    assert.match(src, new RegExp(`^export (?:async )?function ${fn}\\(`, "m"), `${fn} is no longer exported`);
  }
});

test("clearReadOnlyTree reaches a read-only leaf that rmSync refuses", (t) => {
  const mine = makeProfile("cubi-preview-e2e-", { readOnlyFile: true });
  t.after(() => disposeProfile(mine.path));
  const leaf = join(mine.path, "Default", "Preferences");
  assert.equal((statSync(leaf).mode & 0o200) === 0 || process.platform === "win32", true, "the fixture lost its read-only bit");
  const cleared = clearReadOnlyTree(mine.path);
  assert.ok(cleared >= 1, "the walk cleared nothing, so it proves nothing");
  assert.notEqual(statSync(leaf).mode & 0o200, 0, "the leaf is still read-only after the walk");
  assert.equal(readdirSync(join(mine.path, "Default")).length, 1);
});
