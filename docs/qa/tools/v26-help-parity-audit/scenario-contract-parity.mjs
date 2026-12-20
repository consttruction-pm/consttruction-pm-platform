// Assertion-parity gate for the CB-53 scenario conversion.
//
// Six register-cited harnesses (toolbars-v26, gantt-fit-v26, gantt-scroll-sync-v26, gantt-options-v26,
// activity-baseline-v26, activity-details-v26) were rewritten so their artifact carries recorded scenarios and
// so a red run still publishes something the CI verdict gate can read. CB-55 adds the last two line-5 harnesses
// (toolbar-rails-v26, context-menus-v26) to the same gate; the pair grades through check() calls and the shared
// stampWitnessReport instead of assert() and hand-written report fields, which is why both recorders are read.
// That is only a repair if nothing the old
// walk checked was dropped along the way - a scenario wrapper makes it easy to "simplify" a step by deleting its
// assertion. This instrument proves the opposite: it takes every assert(...) call out of the old blob and requires
// the same predicate to exist in the new one, and it compiles every in-page body so a template broken by the
// restructuring is named here rather than on a paid browser leg.
//
//   node scenario-contract-parity.mjs --old=origin/main     # the real gate
//   CB53_PARITY_CONTROL=1 node scenario-contract-parity.mjs --old=origin/main
//       # self-test: plants three defects in scratch copies of each harness - a deleted observation, the same
//       # observation with its comparison inverted, and a broken in-page body - and requires each to be named by
//       # its own finding. An always-green parity gate certifies nothing. The first two are planted only on an
//       # observation the old walk also made, because a predicate the conversion invented has nothing for an
//       # old->new comparison to notice. The inversion looks for its operator inside the condition and not the
//       # failure message, and moves on to the next mirrored observation when a condition holds no comparison at
//       # all - a harness like context-menus-v26, whose graded observations are template-shaped checks, then
//       # plants two mutants rather than three.
//
// The in-page bodies are compiled with new Function and never called: this file executes no page code and reads
// only source from the named refs. Portable: the repo root comes from this file's own location, CUBI_REPO points
// it at another clone, and no absolute path is embedded.
//
// Exit: 0 = no assertion lost and every in-page body compiles; 1 = at least one finding; 2 = an input is unusable.
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import path from "node:path";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const repo = process.env.CUBI_REPO ? path.resolve(process.env.CUBI_REPO) : path.resolve(HERE, "..", "..", "..", "..");
const OLD_REF = (process.argv.find((a) => a.startsWith("--old=")) || "").slice("--old=".length) || "origin/main";
const CONTROL = process.env.CB53_PARITY_CONTROL === "1";
// The two sides can live in different trees: the new blobs are staged in a scratch directory that is not a git
// checkout, while the old blobs must come from a real clone. Defaults to the same root either way.
const oldRepo = process.env.CUBI_OLD_REPO ? path.resolve(process.env.CUBI_OLD_REPO) : repo;

const HARNESS = [
  "toolbars-v26",
  "gantt-fit-v26",
  "gantt-scroll-sync-v26",
  "gantt-options-v26",
  "activity-baseline-v26",
  "activity-details-v26",
  // CB-55: the last two line-5 harnesses converted to the witness contract. They exist on the baseline too, so
  // their assertions and in-page bodies are comparable exactly like the six above; their recorder is a check()
  // helper rather than scenario(), which is why checkPair() reads both.
  "toolbar-rails-v26",
  "context-menus-v26",
  // CB-58: WS-004 and WS-006. `workspace-window-tabs-v26` moves onto the witness contract in this unit (it used
  // to boot unconditionally and publish only under docs/workspace/evidence); `activity-multi-select-v26` was
  // converted by CB-50 but never re-scored from CI, so its contract is compared like the rest.
  "workspace-window-tabs-v26",
  "activity-multi-select-v26",
];

function readTree(ref, name) {
  const rel = "apps/web/e2e/" + name + ".mjs";
  const r = spawnSync("git", ["-C", oldRepo, "show", ref + ":" + rel], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  return r.status === 0 ? r.stdout : null;
}

// Vacuity guard, learned the hard way: pointing CUBI_OLD_REPO at a directory that is not a git checkout makes
// every readTree fail, and a gate that only prints ABORT and continues then reports GREEN on an empty comparison
// - and, worse, "CONTROL PASS" on mutants that were never planted. Refuse to measure nothing.
{
  const r = spawnSync("git", ["-C", oldRepo, "rev-parse", "--verify", "--quiet", OLD_REF + "^{commit}"], { encoding: "utf8" });
  if (r.status !== 0) {
    console.log("PARITY ABORT: " + OLD_REF + " is not a commit in " + oldRepo + " (" + (String(r.stderr || r.stdout).trim() || "unusable").slice(0, 120) + "). Set CUBI_OLD_REPO to a real clone of the repository.");
    process.exit(2);
  }
}

function readWorktree(name) {
  const p = path.join(repo, "apps", "web", "e2e", name + ".mjs");
  return existsSync(p) ? readFileSync(p, "utf8") : null;
}

// Index just past a quoted run that starts at the opening delimiter.
function skipQuoted(text, from, quote) {
  let m = from;
  while (m < text.length) {
    if (text[m] === "\\") { m += 2; continue; }
    if (text[m] === quote) return m + 1;
    m++;
  }
  return text.length + 1;
}

// Index just past a template literal that starts at its backtick, honouring nested ${} runs.
function skipTemplate(text, from) {
  let m = from;
  let holes = 0;
  while (m < text.length) {
    if (text[m] === "\\") { m += 2; continue; }
    if (holes === 0 && text[m] === "`") return m + 1;
    if (text[m] === "$" && text[m + 1] === "{") { holes++; m += 2; continue; }
    if (text[m] === "}") { holes--; m++; continue; }
    if (text[m] === '"' || text[m] === "'") { m = skipQuoted(text, m + 1, text[m]); continue; }
    m++;
  }
  return text.length + 1;
}

// Same scan as callsOf, but with the source offsets, so a mutant can delete one real call site rather than
// whatever the first textual "assert(" happens to be (a comment, or the helper's own definition).
function callSites(source, fn) {
  const out = [];
  const needle = fn + "(";
  for (let i = source.indexOf(needle); i !== -1; i = source.indexOf(needle, i + 1)) {
    const before = source[i - 1];
    if (before && /[A-Za-z0-9_$.]/.test(before)) continue;
    let depth = 0;
    let j = i + needle.length - 1;
    for (; j < source.length; j++) {
      const c = source[j];
      if (c === '"' || c === "'") { j = skipQuoted(source, j + 1, c) - 1; continue; }
      if (c === "`") { j = skipTemplate(source, j + 1) - 1; continue; }
      if (c === "(") depth++;
      else if (c === ")") {
        depth--;
        if (depth === 0) break;
      }
    }
    if (j < source.length) out.push({ start: i, end: j, fn, args: source.slice(i + needle.length, j) });
  }
  return out;
}

// Collect the argument text of every top-level call to `fn` (balanced parens, quote- and template-aware).
function callsOf(source, fn) {
  return callSites(source, fn).map((s) => s.args);
}

// The predicate of assert(cond, "message") is everything before its first top-level comma.
function predicate(callText) {
  let depth = 0;
  for (let k = 0; k < callText.length; k++) {
    const c = callText[k];
    if (c === '"' || c === "'") { k = skipQuoted(callText, k + 1, c) - 1; continue; }
    if (c === "`") { k = skipTemplate(callText, k + 1) - 1; continue; }
    if (c === "(" || c === "[" || c === "{") depth++;
    else if (c === ")" || c === "]" || c === "}") depth--;
    else if (c === "," && depth === 0) return callText.slice(0, k);
  }
  return callText;
}

// The template-literal bodies handed to page.evaluate / page.waitFor, with their absolute source offsets. The
// offsets matter: a body is often a short expression that recurs elsewhere, so an indexOf-based edit would
// silently mutate the wrong place - which is exactly how a control can look like it failed.
function pageBodySites(source) {
  const out = [];
  for (const site of callSites(source, "page.evaluate").concat(callSites(source, "page.waitFor"))) {
    const argsStart = site.start + site.fn.length + 1;
    const head = source.slice(argsStart, site.end);
    // Bodies are written either as template literals (they interpolate) or as plain quoted strings (they do
    // not). Both are page code, so both have to be compiled - scanning only the backtick form left two of the
    // six harnesses with "0 bodies", which is a vacuous pass rather than a checked claim. Only the FIRST
    // argument counts: a call whose condition is a function reference has no page source here to compile.
    const lead = head.match(/^\s*(["'`])/);
    if (!lead) continue;
    const tick = lead[0].length - 1;
    const quote = lead[1];
    const open = argsStart + tick;
    const close = quote === "`" ? skipTemplate(source, open + 1) - 1 : skipQuoted(source, open + 1, quote) - 1;
    if (close <= open || close > site.end) continue;
    out.push({ start: open + 1, end: close, text: source.slice(open + 1, close) });
  }
  return out;
}

function pageBodies(source) {
  return pageBodySites(source).map((b) => b.text);
}

// A template body only compiles as JS once every hole carries something syntactically neutral.
function holeFilled(body) {
  let out = "";
  for (let k = 0; k < body.length; k++) {
    if (body[k] === "\\") { out += body[k] + (body[k + 1] ?? ""); k++; continue; }
    if (body[k] === "$" && body[k + 1] === "{") {
      let depth = 1;
      let m = k + 2;
      while (m < body.length && depth > 0) {
        if (body[m] === "{") depth++;
        else if (body[m] === "}") depth--;
        m++;
      }
      out += "HOLE";
      k = m - 1;
      continue;
    }
    out += body[k];
  }
  return out;
}

const norm = (s) => String(s).replace(/\s+/g, " ").trim();

// Compare one harness: every old assert predicate must survive, and every in-page body must compile.
function checkPair(oldSrc, newSrc) {
  const out = [];
  const newPredicates = new Set(callsOf(newSrc, "assert").map((c) => norm(predicate(c))));
  const newHaystack = norm(newSrc);
  // A block that hands its facts to a later step now reads them through one shared `ref` object instead of a
  // bare local, and a step that used `report.capture` may read the local it was assigned from. The comparison
  // itself is untouched in both cases, so the receiver name alone may differ; strict text is still the first
  // try, and every case that needs the relaxation is listed on the row for review.
  const dropReceiver = (s) => s.replace(/\b(?:report|ref)\./g, "");
  const relaxedNew = new Set([...newPredicates].map(dropReceiver));
  const relaxedHaystack = dropReceiver(newHaystack);
  const relaxed = [];
  for (const call of callsOf(oldSrc, "assert")) {
    const pred = norm(predicate(call));
    if (!pred) continue;
    if (newPredicates.has(pred) || newHaystack.includes(pred)) continue;
    const loose = dropReceiver(pred);
    if (relaxedNew.has(loose) || relaxedHaystack.includes(loose)) { relaxed.push(loose.slice(0, 60)); continue; }
    out.push("assertion predicate is gone: " + pred.slice(0, 110));
  }
  // check()-based harnesses (context-menus is one) grade with a helper rather than assert(), and the observation
  // is still a call: every old labeled check(...) argument list must survive into the new file. The definition is
  // skipped by the label test, because "function check(name, condition, …)" is not an observation.
  const newNorm = norm(newSrc);
  for (const site of callSites(oldSrc, "check")) {
    if (!/^\s*["'`]/.test(site.args)) continue;
    const args = norm(site.args);
    if (!newNorm.includes(args)) out.push("check observation is gone: " + args.slice(0, 110));
  }
  const oldBodies = pageBodies(oldSrc).length;
  const newBodies = pageBodies(newSrc).length;
  // A body whose surrounding call stops scanning as a call simply vanishes from the list, which would make the
  // compile check vacuous. Counting closes that hole: the conversion may add steps, it may not lose one.
  if (newBodies < oldBodies) out.push("in-page body count dropped " + oldBodies + " -> " + newBodies);
  for (const body of pageBodies(newSrc)) {
    const filled = holeFilled(body);
    // An in-page body is either an expression ("(() => …)()") or a statement script ("el.click(); …"). A strict
    // parse accepts one shape and rejects the other, so both are tried and only a double failure is a finding.
    let error = null;
    try {
      new Function(filled);
    } catch (statementError) {
      try {
        new Function("return (" + filled + ")");
      } catch (expressionError) {
        error = String(expressionError.message).slice(0, 70);
      }
    }
    if (error) out.push("in-page body does not compile: " + error + " | " + norm(filled).slice(0, 90));
  }
  return { findings: out, relaxed };
}

const scratch = mkdtempSync(path.join(tmpdir(), "cubi-scenario-parity-"));
const reds = [];
const lines = [];
let compared = 0;
let mutantsPlanted = 0;
try {
  for (const name of HARNESS) {
    const oldSrc = readTree(OLD_REF, name);
    const newSrc = readWorktree(name);
    if (!oldSrc) { console.log("ABORT " + name + ": " + OLD_REF + ":" + name + " is unreadable in " + oldRepo); reds.push(name + ": the " + OLD_REF + " blob could not be read, so nothing was compared"); continue; }
    if (!newSrc) { console.log("ABORT " + name + ": the working copy is missing"); reds.push(name + ": the working copy is missing, so nothing was compared"); continue; }
    compared++;

    if (CONTROL) {
      // Three planted defects, each aimed at one claim of the real run, and each needing its own finding: one
      // mutant that carries two defects reports one finding and looks like a pass for the other.
      //
      // Mutant A deletes an observation, mutant B keeps the call and inverts its comparison (the shape a
      // "simplified" step takes when the harness author flips a predicate and nobody reads the diff), mutant C
      // appends unbalanced tokens to the first in-page body, which is what a careless template edit looks like.
      //
      // A and B have to be planted on an observation the OLD walk also made. That distinction is what CB-58
      // learned the hard way: this gate compares old assertions into the new file, so deleting an assertion the
      // conversion invented — CB-58's new precondition scenario is exactly that — changes nothing the gate is
      // looking at, and the run reported the gate as vacuous when the mutant was simply unobservable. A harness
      // with no mirrored observation left to falsify is a refusal, not a pass.
      const assertSites = callSites(newSrc, "assert");
      const sites = assertSites.length ? assertSites : callSites(newSrc, "check").filter((s) => /^\s*["'`]/.test(s.args));
      const expectedKind = assertSites.length ? "assertion predicate is gone" : "check observation is gone";
      // What has to be unique is the text the gate keys on: an assert's predicate, or a check call's whole
      // argument list. Using the whole assert args here would pick a call whose *message* is unique while its
      // condition recurs elsewhere, and the deletion would then look like no loss at all.
      const siteKey = (s) => norm(assertSites.length ? predicate(s.args) : s.args);
      const oldHay = norm(oldSrc);
      const mirrored = sites.filter((s) => {
        const p = siteKey(s);
        return p.length >= 20 && newSrc.split(p).length - 1 === 1 && (oldHay.includes(p) || oldHay.includes(siteKey(s).replace(/\b(?:report|ref)\./g, "")));
      });
      const unique = mirrored[0] ?? null;
      const cases = [];
      if (unique) {
        const p = siteKey(unique);
        cases.push(["deleted_observation", newSrc.slice(0, unique.start) + "/* planted: observation deleted */" + newSrc.slice(unique.end + 1), expectedKind]);
        // B: a comparison reversed, on whichever mirrored observation actually has one. The gate keys on text, so
        // a flipped operator is a lost observation whatever else survived around it — provided the operator is in
        // the condition. Searching the whole argument list finds the ">" of an "=>" that sits in the failure
        // message, and mutating the message leaves the predicate untouched: the run then reports the gate as
        // vacuous for a defect that was never planted. predicate() stops at the first top-level comma for the
        // same reason. A site whose condition is a bare `a || b` has no comparison to flip, so the next mirrored
        // site is tried; a harness with none plants two mutants rather than three.
        const OPERATORS = ["!==", "===", ">=", "<=", "==", "!=", ">", "<"];
        const FLIP = { "!==": "===", "===": "!==", ">=": "<=", "<=": ">=", "==": "!=", "!=": "==", ">": "<=", "<": ">=" };
        for (const site of mirrored) {
          const pred = predicate(site.args);
          const found = [];
          for (const op of OPERATORS) {
            let i = pred.indexOf(op);
            while (i >= 0) {
              // ">" is also the tail of "=>" and of a generic "<T>"; only a comparison counts.
              if (op === ">" && /[=!<>]/.test(pred[i + 1] ?? "")) break;
              if (op === "<" && pred[i + 1] === "<") break;
              found.push({ op, i });
              i = pred.indexOf(op, i + 1);
            }
          }
          found.sort((x, y) => x.i - y.i || y.op.length - x.op.length);
          const at = found.find((c) => !/[=!<>+\-*/%&|^]/.test(pred[c.i - 1] ?? ""));
          if (!at) continue;
          const argsStart = site.start + site.fn.length + 1;
          const flipped = pred.slice(0, at.i) + FLIP[at.op] + pred.slice(at.i + at.op.length);
          cases.push(["inverted_operator", newSrc.slice(0, argsStart) + flipped + newSrc.slice(argsStart + site.args.length), expectedKind]);
          break;
        }
      }
      const bodySites = pageBodySites(newSrc);
      if (bodySites.length) {
        const victim = bodySites[0];
        cases.push(["broken_page_body", newSrc.slice(0, victim.end) + " )));; {{" + newSrc.slice(victim.end), "in-page body"]);
      }
      if (!unique || !cases.length) {
        reds.push("control: " + name + " has no observation the " + OLD_REF + " walk also made, so this gate cannot be falsified on it and certifies nothing there");
        lines.push("CONTROL " + name + " plantable=no mirrored=" + mirrored.length + " sites=" + sites.length + " bodies=" + bodySites.length);
        continue;
      }
      let escaped = 0;
      for (const [tag, mutant, expect] of cases) {
        mutantsPlanted += 1;
        writeFileSync(path.join(scratch, name + "." + tag + ".mjs"), mutant);
        const { findings: found } = checkPair(oldSrc, mutant);
        const caught = found.some((f) => f.startsWith(expect));
        if (!caught) escaped++;
        lines.push("CONTROL " + name + " " + tag + " caught=" + caught + " findings=" + found.length + " first=" + (found[0] || "none").slice(0, 80));
      }
      if (escaped) reds.push("control: " + name + " let " + escaped + " of " + cases.length + " planted mutants escape, so this gate cannot see the defect class it claims to catch");
      continue;
    }

    const { findings: found, relaxed } = checkPair(oldSrc, newSrc);
    for (const f of found) reds.push(name + ": " + f);
    const oldAsserts = callsOf(oldSrc, "assert").length;
    const newAsserts = callsOf(newSrc, "assert").length;
    const scenarioCount = callsOf(newSrc, "scenario").length;
    lines.push(
      name +
      " assert " + oldAsserts + "->" + newAsserts +
      " waitFor " + callsOf(oldSrc, "page.waitFor").length + "->" + callsOf(newSrc, "page.waitFor").length +
      " scenario() " + scenarioCount +
      " bodies " + pageBodies(newSrc).length +
      " findings " + found.length +
      " receiver_renames " + relaxed.length + (relaxed.length ? " [" + relaxed.join(" ;; ") + "]" : ""),
    );
    // Two authored shapes publish the same contract. The CB-53 batch wrote a local scenario() recorder, then
    // copied the list and a derived status onto the report. Harnesses converted through the shared boot (CB-50
    // onward) call stampWitnessReport instead, which writes those same fields from the same list. A gate that
    // only knows the first shape would refuse an artifact the CI gate reads fine, and "fixing" a harness to
    // satisfy the spelling would prove nothing about the artifact. So the requirement is stated once, on the
    // artifact: an array named scenarios, a recorder that pushes into it, and one of the two derivations.
    const manualStamp = /report\.scenarios = scenarios/.test(newSrc) && /report\.status = outcome/.test(newSrc);
    const sharedStamp = /stampWitnessReport\(\s*\w+\s*,\s*scenarios\s*\)/.test(newSrc);
    const pushes = (newSrc.match(/scenarios\.push\(/g) || []).length;
    if (!/const scenarios = \[\]/.test(newSrc) || (scenarioCount < 1 && pushes < 1)) {
      reds.push(name + ": no scenarios array with a recorder that pushes into it, so the contract is not actually authored");
    }
    if (!manualStamp && !sharedStamp) {
      reds.push(name + ": nothing derives the published report's status from the scenario list (neither the hand-written fields nor stampWitnessReport)");
    }
    if (newAsserts < oldAsserts) reds.push(name + ": fewer assert() calls than " + OLD_REF + " (" + newAsserts + " vs " + oldAsserts + ")");
  }

  for (const l of lines) console.log(l);
  for (const r of reds) console.log("RED " + r);
  if (compared !== HARNESS.length) {
    reds.push("coverage: " + compared + " of " + HARNESS.length + " harnesses were compared, so this run certifies less than its name claims");
  }
  if (CONTROL && mutantsPlanted < HARNESS.length * 2) {
    reds.push("control: only " + mutantsPlanted + " mutants were planted for " + HARNESS.length + " harnesses, so this control ran less than two defects per file and cannot call the gate non-vacuous");
  }
  console.log("old_ref=" + OLD_REF + " old_repo=" + oldRepo + " new_tree=" + repo + " compared=" + compared + "/" + HARNESS.length + (CONTROL ? " MODE=planted-mutant-control" : ""));
  if (CONTROL) {
    // Control mode answers a different question, so it must not print the shipping gate's verdict line: here a
    // green run means "every defect I planted was caught", never "the harnesses are fine".
    console.log(reds.length
      ? "CONTROL FAIL escaped=" + reds.length + " - the gate is vacuous for the class it claims to catch"
      : "CONTROL PASS: all " + mutantsPlanted + " planted mutants (deleted observation, inverted comparison, broken page body) were caught across " + HARNESS.length + " harnesses");
    process.exit(reds.length ? 1 : 0);
  }
  console.log(reds.length ? "PARITY FAIL red=" + reds.length : "GREEN: no assertion lost, every in-page body compiles, every harness carries the scenario contract");
  process.exit(reds.length ? 1 : 0);
} finally {
  rmSync(scratch, { recursive: true, force: true });
}
