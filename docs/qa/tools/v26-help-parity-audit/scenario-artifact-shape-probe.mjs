// CB-53 witness-artifact shape probe.
//
// A line-5 register row that says "Browser witness: 10 pass / 0 fail" is only as good as the CI gate's ability
// to read the artifact it comes from. docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs refuses a
// report that carries no scenarios (scenarios_missing_or_not_array; status_absent), and six harnesses whose rows
// are nonetheless marked VERIFIED produced exactly that - so their rows described runs the gate cannot certify.
//
// This instrument proves the fix without a browser and without a product claim. It runs each harness twice against
// a stubbed apps/web/e2e/preview-e2e.mjs whose every page call throws: once with CUBI_PREVIEW_URL set, which is a
// local attach, and once without it, which is the shape .github/workflows/line5-browser-witness.yml actually
// hands a harness. The stub records whether the harness started and later stopped a managed runtime, so the boot
// branch is measured rather than assumed - a harness that takes neither branch reaches no preview in CI, and every
// scenario fails on a precondition instead of witnessing anything.
// what matters is what the harness writes on the way out. A converted harness publishes a report with a
// recorded scenario, matching counters and an honest "failed" status, which the verdict gate then JUDGES (a
// named red). An unconverted one publishes nothing readable, which the gate REFUSES. Those two outputs are the
// whole difference between an attestable row and a decorative one, and this file measures it.
//
//   node scenario-artifact-shape-probe.mjs                     # probe the checkout this file lives in
//   node scenario-artifact-shape-probe.mjs <ref>               # probe the harnesses of a tree, without checkout
//   node scenario-artifact-shape-probe.mjs <ref> --baseline=<ref>
//       # also run the same probe on an earlier tree and require the shapes to be distinguishable there - the
//       # baseline either refuses the artifact outright or records a different scenario set than the head's,
//       # which is what stops an always-green probe. Pick the ref before the conversion under test; a ref that
//       # already carries it proves nothing either way.
//
// Exit: 0 = every harness publishes a judged, scenario-bearing artifact (and, with --baseline, the old shape is
// still refused); 1 = at least one harness fails the contract; 2 = an input is unusable.
import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, existsSync, rmSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import path from "node:path";

const HERE = path.dirname(fileURLToPath(import.meta.url));
// Portable: four up from docs/qa/tools/v26-help-parity-audit is the repo root; CUBI_REPO names another checkout.
const repo = process.env.CUBI_REPO ? path.resolve(process.env.CUBI_REPO) : path.resolve(HERE, "..", "..", "..", "..");
const args = process.argv.slice(2).filter((a) => !a.startsWith("--"));
const REF = args[0] || null;
const BASELINE = (process.argv.find((a) => a.startsWith("--baseline=")) || "").slice("--baseline=".length) || null;
const GATE = path.join(HERE, "ci-witness-verdict.mjs");
if (!existsSync(GATE)) {
  console.log("SHAPE ABORT: the verdict gate " + GATE + " is not where this probe expects it");
  process.exit(2);
}
if (!REF && !existsSync(path.join(repo, "apps/web/package.json"))) {
  console.log("SHAPE ABORT: repo root " + repo + " is not the checkout (set CUBI_REPO or pass a ref)");
  process.exit(2);
}

// The class this unit closes: harnesses whose committed artifact the gate refused outright. Anything else that
// gains scenarios later is welcome here, but these six are the ones the register already cites.
const HARNESSES = [
  "toolbars-v26",
  "gantt-fit-v26",
  "gantt-scroll-sync-v26",
  "gantt-options-v26",
  "activity-baseline-v26",
  "activity-details-v26",
  // CB-55: the two line-5 harnesses that were still scored from hand-written logs. They boot through the shared
  // module, so the probe stages witness-boot.mjs next to them (see probe()) - a scratch tree without it would
  // measure an import failure instead of the artifact shape.
  "toolbar-rails-v26",
  "context-menus-v26",
  // CB-58: the two harnesses WS-004 and WS-006 are witnessed by. The tabs one is converted in this unit, so the
  // probe is what shows the old shape (artifact only under docs/workspace/evidence, invisible to the CI verdict
  // step) and the new one; the multi-select harness was CB-50's, and this proves it is still CI-shaped rather
  // than merely register-cited.
  "workspace-window-tabs-v26",
  "activity-multi-select-v26",
];

// A sha that cannot be mistaken for a witness: gitHead comes from the stub, testedCodeSha from this env value,
// so the gate's own equality check runs and passes on a run that never opened a browser.
const PROBE_SHA = "0000000000000000000000000000000000000000";

// Debug affordance only: iterate on one harness without paying for six stub spawns. The committed default
// (unset) probes all six, and the exit code is computed from what was actually probed.
const ONLY = (process.env.CB53_PROBE_ONLY || "").split(",").map((s) => s.trim()).filter(Boolean);

const stubSource = `
// Stub written by docs/qa/tools/v26-help-parity-audit/scenario-artifact-shape-probe.mjs. No browser, no
// preview, no product claim: every page call fails on purpose so the harness publishes whatever it publishes
// on the way out.
export const ARTIFACTS = "ARTDIR";
export class Page {
  constructor(cdp) { this.cdp = cdp; }
  async initialize() {}
  async navigate() { throw new Error("STUB_NO_DOM: navigate"); }
  async evaluate() { throw new Error("STUB_NO_DOM: evaluate"); }
  async waitForSelector() { throw new Error("STUB_NO_DOM: waitForSelector"); }
  async waitFor() { throw new Error("STUB_NO_DOM: waitFor"); }
  async click() { throw new Error("STUB_NO_DOM: click"); }
  async reload() { throw new Error("STUB_NO_DOM: reload"); }
  async screenshot() { throw new Error("STUB_NO_DOM: screenshot"); }
}
export async function launchChrome() {
  return {
    cdp: { on() {}, async send() { throw new Error("STUB_NO_DOM: cdp.send"); }, close() {} },
    stop: async () => {},
    child: null,
  };
}
export async function waitForHttp() { return { status: "ok" }; }
export function gitHead() { return ${JSON.stringify(PROBE_SHA)}; }
export async function pinWorkspaceLanguage() { throw new Error("STUB_NO_DOM: pinWorkspaceLanguage"); }
// CB-53 boot branch: line5-browser-witness.yml exports neither CUBI_PREVIEW_URL nor a server, so a harness that
// wants a preview has to start one. The probe runs every harness twice — once with the URL set (attach) and once
// without it (boot) — and this stub records whether the harness took the boot branch and whether it released the
// runtime it booted. No python, no port, no database: only the call sequence is observed.
export async function startManagedRuntime() {
  mark("booted");
  return { baseUrl: "http://127.0.0.1:59999", health: { status: "ok" }, stop: async () => mark("stopped") };
}
function mark(what) {
  const file = "BOOTMARK";
  let state = {};
  try { state = JSON.parse(readFileSync(file, "utf8")); } catch { state = {}; }
  state[what] = (state[what] ?? 0) + 1;
  writeFileSync(file, JSON.stringify(state));
}
import { readFileSync, writeFileSync } from "node:fs";
export const artifactsDir = ARTIFACTS;
`;

function harnessSource(name, ref) {
  const rel = "apps/web/e2e/" + name + ".mjs";
  if (ref) {
    const r = spawnSync("git", ["-C", repo, "show", ref + ":" + rel], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status !== 0) return null;
    return r.stdout;
  }
  const p = path.join(repo, rel);
  return existsSync(p) ? readFileSync(p, "utf8") : null;
}

// A ref that git cannot resolve and a file that is genuinely absent from a ref both surface as a non-zero
// `git show`, so a probe pointed at a directory that is not a repository reported every harness as "absent from
// origin/main" and still exited 0. Resolve the ref once, up front, and refuse instead of measuring nothing.
const refCache = new Map();
function refUsable(ref) {
  if (!refCache.has(ref)) {
    const r = spawnSync("git", ["-C", repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}"], { encoding: "utf8" });
    refCache.set(ref, r.status === 0 ? null : (String(r.stderr || r.stdout).trim() || "unusable ref"));
  }
  return refCache.get(ref);
}
for (const ref of [REF, BASELINE]) {
  if (!ref) continue;
  const problem = refUsable(ref);
  if (problem) {
    console.log("SHAPE ABORT: " + ref + " is not a commit in " + repo + " (" + problem.slice(0, 120) + "), so this probe would measure nothing");
    process.exit(2);
  }
}

function findJson(dir) {
  const out = [];
  if (!existsSync(dir)) return out;
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...findJson(p));
    else if (entry.isFile() && entry.name.endsWith(".json")) out.push(p);
  }
  return out;
}

function probe(tree, name, workRoot, mode = "attach") {
  const src = harnessSource(name, tree);
  if (src === null) return { name, tree, mode, error: tree ? "absent from " + tree : "unreadable in the checkout" };
  const dir = path.join(workRoot, name, "p", "q", "r", "e2e");
  mkdirSync(dir, { recursive: true });
  // Four ".." hops from the artifacts dir must stay inside this scratch tree, so the harness's own
  // docs/workspace/evidence path is rooted here rather than in the caller's directory.
  const artDir = path.join(workRoot, name, "p", "q", "r", "artifacts");
  mkdirSync(artDir, { recursive: true });
  const bootMark = path.join(workRoot, name, "stub-boot.json");
  writeFileSync(path.join(dir, name + ".mjs"), src);
  // Harnesses converted after CB-50 import the shared boot module by relative path. The stub replaces
  // preview-e2e.mjs, but without witness-boot.mjs in this directory the child dies at import time and the probe
  // would report "no artifact" for a harness whose artifact shape it never reached. The module travels with the
  // tree being probed (ref or checkout), so a baseline without the module still shows the old shape honestly.
  const bootSrc = harnessSource("witness-boot", tree);
  if (bootSrc !== null) writeFileSync(path.join(dir, "witness-boot.mjs"), bootSrc);
  writeFileSync(
    path.join(dir, "preview-e2e.mjs"),
    stubSource
      .replace("ARTDIR", artDir.split(path.sep).join("/"))
      .replace("BOOTMARK", bootMark.split(path.sep).join("/")),
  );
  const childEnv = {
    ...process.env,
    CUBI_PREVIEW_URL: "http://127.0.0.1:59999",
    CUBI_TESTED_CODE_SHA: PROBE_SHA,
    CUBI_SCROLL_EVIDENCE_DIR: path.join(workRoot, name, "evidence-scroll"),
    CUBI_GANTT_EVIDENCE_DIR: path.join(workRoot, name, "evidence-gantt"),
  };
  // "boot" is what Actions actually does: the witness workflow exports no CUBI_PREVIEW_URL and starts no
  // server, so a harness that cannot boot its own runtime has no preview to walk.
  if (mode === "boot") delete childEnv.CUBI_PREVIEW_URL;
  const run = spawnSync(process.execPath, [path.join(dir, name + ".mjs")], {
    encoding: "utf8",
    timeout: 120000,
    maxBuffer: 32 * 1024 * 1024,
    env: childEnv,
  });
  let boot = {};
  try { boot = JSON.parse(readFileSync(bootMark, "utf8")); } catch { boot = {}; }
  // .github/workflows/line5-browser-witness.yml judges "apps/web/e2e/artifacts/<harness-without-.mjs>". The probe
  // hands the gate that same shape, so a report the CI verdict step cannot even see is caught here rather than
  // discovered on a runner after a paid browser leg.
  const ciDir = path.join(artDir, name);
  const jsons = findJson(path.join(workRoot, name));
  const gate = spawnSync(process.execPath, [GATE, ciDir, "--expect=" + PROBE_SHA], { encoding: "utf8" });
  const text = (gate.stdout || "") + (gate.stderr || "");
  const stray = jsons.filter((p) => path.dirname(p) !== ciDir && !path.dirname(p).startsWith(ciDir + path.sep));
  if (process.env.CB53_PROBE_VERBOSE) {
    console.log("---- gate output for " + name + " ----\n" + text.trimEnd());
    console.log("---- ciDir " + ciDir);
    for (const p of jsons) console.log("---- found " + p);
  }
  // The refusal class this unit exists to clear. A report that is merely RED has been read.
  const refused = /scenarios_missing_or_not_array|status_absent|no_evidence_json|no_witness_report/.test(text);
  const counterMismatch = /counter_mismatch|gitHead_not_testedCodeSha/.test(text);
  const judged = /verdict=(GREEN|RED)/.test(text);
  const scenarioLine = (text.match(/FILE \S+ verdict=\S+ status=\S+ scenarios=\d+ pass=\d+ fail=\d+/) || [null])[0];
  const ciJson = jsons.length - stray.length;
  const scenarioCount = Number((scenarioLine || "").match(/scenarios=(\d+)/)?.[1] ?? -1);
  // Against a stub whose every DOM call throws, a step that still reports "pass" touches no product state. That
  // is not automatically wrong (a counter reset is legitimately browser-free), but it must be nameable, so the
  // row carries the ids instead of only a number.
  const reportFile = jsons.find((p) => path.dirname(p) === ciDir);
  let passing = [];
  let ids = [];
  if (reportFile) {
    try {
      const r = JSON.parse(readFileSync(reportFile, "utf8"));
      ids = (r.scenarios ?? []).map((s) => s.id);
      passing = (r.scenarios ?? []).filter((s) => s.status === "pass").map((s) => s.id);
    } catch { /* the gate reports unparseable_json */ }
  }
  return {
    name,
    mode,
    boot,
    tree: tree || "checkout",
    exit: run.status,
    artifact: jsons.length,
    ciJson,
    scenarioCount,
    ids,
    passing,
    refused,
    counterMismatch,
    judged,
    scenarioLine,
    stderrTail: String(run.stderr || "").split("\n").filter(Boolean).slice(-1)[0] || "",
  };
}

const workRoot = path.join(tmpdir(), "cubi-scenario-shape-probe-" + process.pid);
rmSync(workRoot, { recursive: true, force: true });
const reds = [];
const rows = [];
const probeTargets = ONLY.length ? HARNESSES.filter((n) => ONLY.includes(n)) : HARNESSES;
// Each harness is probed in both shapes a witness run can present. "attach" is what a local operator does with a
// preview already up; "boot" is what Actions does, because line5-browser-witness.yml exports neither
// CUBI_PREVIEW_URL nor a server. A harness that only works in one of the two is not CI-witnessable.
const MODES = ["attach", "boot"];
try {
  for (const name of probeTargets) {
    for (const mode of MODES) {
      const row = probe(REF, name, path.join(workRoot, "head", mode), mode);
      rows.push(row);
      const tag = "HEAD " + mode + " " + name + ":";
      if (row.error) {
        console.log("SHAPE ABORT: " + name + " cannot be read from " + (REF || "the checkout") + " (" + row.error + "), so the contract is unmeasured");
        reds.push(tag + " unreadable: " + row.error);
        continue;
      }
      if (!row.judged) reds.push(tag + " the verdict gate never read an artifact (artifacts=" + row.artifact + ")");
      if (row.refused) reds.push(tag + " still refused for the scenario shape this unit closes");
      if (row.counterMismatch) reds.push(tag + " the gate found a counter or sha mismatch in its own report");
      if (row.exit === 0) reds.push(tag + " exited 0 with no browser, so a stub failure was swallowed");
      if (!row.ciJson) reds.push(tag + " no JSON under apps/web/e2e/artifacts/" + name + ", which is the only path the CI verdict step judges (durable copies do not count)");
      if (row.scenarioCount < 1) reds.push(tag + " the stub run recorded " + row.scenarioCount + " scenarios, so a throw before the first step still leaves an artifact that names no failure");
      if (new Set(row.ids).size !== row.ids.length) reds.push(tag + " two steps share a scenario id, so a red run cannot name which one failed");
      // The boot branch, measured by the stub rather than by reading the source: a harness whose report happens to
      // look fine while never starting a server would pass every other check here and still be unwitnessable.
      if (mode === "boot" && !row.boot.booted) {
        reds.push(tag + " booted no managed runtime with CUBI_PREVIEW_URL absent, so a CI witness run has no preview to walk and every scenario fails on a precondition");
      }
      if (mode === "boot" && (row.boot.booted ?? 0) !== (row.boot.stopped ?? 0)) {
        reds.push(tag + " booted " + row.boot.booted + " managed runtime(s) and released " + (row.boot.stopped ?? 0) + ", so the job keeps a server it never stops");
      }
      if (mode === "attach" && row.boot.booted) {
        reds.push(tag + " booted a runtime even with CUBI_PREVIEW_URL set, so it ignores the preview the caller started");
      }
      console.log(
        "HEAD " + (REF || "checkout") + " " + mode + " " + name +
        " exit=" + row.exit +
        " json=" + row.artifact +
        " ciJson=" + row.ciJson +
        " scenarios=" + row.scenarioCount +
        " refused=" + row.refused +
        " judged=" + row.judged +
        " boot=" + (row.boot.booted ?? 0) + "/" + (row.boot.stopped ?? 0) +
        (row.scenarioLine ? " | " + row.scenarioLine : "") +
        " ids=" + row.ids.join(",") +
        (row.passing.length ? " passing_against_stub=" + row.passing.join(",") : "") +
        (row.stderrTail ? " | last=" + row.stderrTail.slice(0, 60) : "")
      );
    }
  }

  if (BASELINE) {
    for (const name of probeTargets) {
      for (const mode of MODES) {
        const row = probe(BASELINE, name, path.join(workRoot, "baseline", mode), mode);
        const tag = "BASELINE " + mode + " " + name;
        if (row.error) {
          console.log("ABORT " + tag + ": " + row.error);
          reds.push("control: " + tag + " cannot show the old shape because the harness is absent from " + BASELINE);
          continue;
        }
        // The old premise was that a baseline ref holds the pre-conversion shape. That stopped being true as the
        // conversions merged: origin/main now carries the new shape, and a ref picked by date can hold a
        // half-converted harness (toolbar-rails already mapped its check log to all-pass scenarios before
        // CB-55). What the control must prove is that this probe can TELL the two shapes apart - so either the
        // baseline artifact is refused outright, or it differs from the head's in the thing this unit closes:
        // the scenario records the gate counts.
        const head = rows.find((r) => r.name === name && r.mode === mode);
        const differs = !head || head.refused !== row.refused || head.scenarioCount !== row.scenarioCount;
        const ok = row.refused || row.exit === null || differs;
        console.log("BASELINE " + mode + " " + name + " " + BASELINE.slice(0, 9) + " refused=" + row.refused + " judged=" + row.judged + " differs_from_head=" + differs + " boot=" + (row.boot.booted ?? 0) + (row.scenarioLine ? " | " + row.scenarioLine : ""));
        if (!ok) reds.push("control: " + tag + " published the same readable artifact on " + BASELINE + " and on the head, so this probe cannot tell the two shapes apart");
      }
    }
  }
} finally {
  rmSync(workRoot, { recursive: true, force: true });
}

console.log("probe runs: " + rows.length + " (" + probeTargets.length + " harnesses x " + MODES.length + " preview shapes), with no browser, no real preview and no product claim");
for (const r of reds) console.log("RED " + r);
console.log(reds.length ? "SHAPE FAIL red=" + reds.length : "GREEN: every harness publishes an artifact the CI verdict gate reads, with counters that agree");
process.exit(reds.length ? 1 : 0);
