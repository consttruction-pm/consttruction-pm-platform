// Static pre-flight for a witness harness (`apps/web/e2e/*-v26.mjs`).
//
// A browser witness costs a RAM window: build, preview boot, Chrome, several minutes of chords. If one
// selector or command id inside it was renamed by a merge, that whole window is spent discovering a
// scenario failure. This script reads only text, so it runs for free, and answers the one question worth
// asking before the window: does every DOM hook, command id and API route the harness asserts still exist
// in the merged sources?
//
// It cannot answer whether the product behaves as the row claims. A hook can resolve and the scenario can
// still fail; this only removes "the harness is stale" from the list of reasons.
//
// Usage:  node preflight-witness-hooks.mjs <harness.mjs> [apps/web/src dir]
// Exit:   0 all references resolve   1 at least one stale reference (nothing was run in a browser)
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const harness = process.argv[2];
if (!harness || !fs.existsSync(harness)) {
  console.error("usage: node preflight-witness-hooks.mjs <harness.mjs> [apps/web/src dir]");
  if (harness) console.error(`harness not found: ${harness}`);
  process.exit(2);
}
// <repo>/docs/qa/tools/v26-help-parity-audit -> up four is the checkout root; apps/web/src and
// src/construction_pm are both measured from there.
const repoRoot = path.resolve(path.join(here, "..", "..", "..", ".."));
// Cross-tree trap, measured 2026-12-17: running this copy against another checkout
// harness silently scanned THIS tree's sources and printed 7 stale references for a harness whose own tree
// resolves 32/32. The verdict was an artifact of the wrong corpus, so a harness outside this checkout is now a
// refusal. Passing the src dir explicitly still runs, but says which python root it is reading.
const harnessAbs = path.resolve(harness);
if (!harnessAbs.startsWith(repoRoot + path.sep) && !process.argv[3]) {
  console.error(`PREFLIGHT UNUSABLE: ${harnessAbs} is not inside the checkout this copy lives in (${repoRoot}) - run the preflight committed in the harness's own tree, or pass its apps/web/src dir as the second argument`);
  process.exit(2);
}
const webSrc = path.resolve(process.argv[3] ?? path.join(repoRoot, "apps", "web", "src"));
const pyRoot = path.join(repoRoot, "src", "construction_pm");
const pyRootNote = () => pyRoot;
if (!path.resolve(webSrc).startsWith(repoRoot + path.sep)) console.log(`note: web sources come from another tree (${webSrc}); python routes are still read from ${pyRoot}`);
// An unreadable corpus would report every reference as stale, which reads like a renamed product rather
// than a wrong path; say which side is missing and stop.
for (const [label, dir] of [["apps/web/src", webSrc], ["src/construction_pm", pyRoot]]) {
  if (!fs.existsSync(dir)) {
    console.error(`PREFLIGHT UNUSABLE: ${label} not found at ${dir} - pass the src dir as the second argument`);
    process.exit(2);
  }
}

const raw = fs.readFileSync(harness, "utf8");
// Comments and import lines are not assertions; dropping them stops prose such as "see /reports/groups"
// inside a note from becoming a phantom reference.
const text = raw
  .split(/\r?\n/)
  .filter((line) => !/^\s*(\/\/|\*|\/\*)/.test(line) && !/^\s*import\s/.test(line))
  .join("\n");

// Recursive: apps/web/src also holds enterprise/ and workbench/, and a hook defined there is as real as
// one at the top level. Skipping those directories would report a working harness as stale.
const readTs = (dir) =>
  fs
    .readdirSync(dir, { withFileTypes: true })
    .flatMap((entry) => {
      const p = path.join(dir, entry.name);
      if (entry.isDirectory()) return readTs(p);
      return entry.name.endsWith(".ts") && !entry.name.endsWith(".test.ts") ? [fs.readFileSync(p, "utf8")] : [];
    })
    .join("\n");
const corpus = readTs(webSrc);
// Routes are dispatched on path segments inside the lifecycle router (`parts == ["groups"]`), so a literal
// "/reports/groups" never appears in Python; the segment check below is what makes that case resolvable.
const serverCorpus = [
  ...fs
    .readdirSync(path.join(pyRoot, "http"))
    .filter((n) => n.endsWith(".py"))
    .map((n) => path.join(pyRoot, "http", n)),
  path.join(pyRoot, "preview", "server.py"),
]
  .filter((p) => fs.existsSync(p))
  .map((p) => fs.readFileSync(p, "utf8"))
  .join("\n");

const uniq = (xs) => [...new Set(xs)].sort();
// Template placeholders and concatenation fragments are the harness's own variables, not product strings.
const concrete = (s) => !/[$'"+{}|\\]/.test(s) && s.length > 1;

const attrNames = uniq([...text.matchAll(/\[([a-z-]+)(?=["\]\s.:])/g)].map((m) => m[1])).filter(
  (n) => n.startsWith("data-") || n === "name" || n === "type"
);
const attrValues = uniq([...text.matchAll(/\[([a-z-]+)="([^"]+)"\]/g)].map((m) => `${m[1]}="${m[2]}"`)).filter((s) =>
  concrete(s.split(/="|"/g).join(""))
);
// Map to the captured string *before* uniq: a Set of match arrays dedupes nothing, and the same command
// id appearing four times reads as four references that all resolved.
const commands = uniq([
  ...text.matchAll(/"((?:dialog|tools|project|admin|window|file|view|edit)\.[a-z-]+)"/g),
].map((m) => m[1]));
const apiRoutes = uniq(
  [...text.matchAll(/["'`](\/(?:api|p6|reports|session|projects|preview)[a-z0-9/_-]*)/g)].map((m) => m[1])
).filter((r) => concrete(r.replace(/\//g, "")) && !r.includes("${"));

// An attribute the sources emit with interpolation (`data-desktop-menu="${menu.id}"`) can never match a
// literal here, so a literal miss is not a stale hook. Classify instead of crying wolf: an interpolated
// attribute only has to prove its value token exists.
//
// Selector arguments are quoted with ' or " and contain the other quote freely, so one character class
// cannot read them; match up to the closing quote of the same kind.
const quotedSelectors = [...text.matchAll(/querySelector(?:All)?\(\s*'([^']+)'|querySelector(?:All)?\(\s*"([^"]+)"/g)].map(
  (m) => m[1] ?? m[2]
);
const valueTokenExists = (v) => corpus.includes(`"${v}"`) || corpus.includes(`'${v}'`);
// The same two shapes exist on the Python side, and one harness family depends on them: the persona login
// page is served markup, not a TypeScript component. `preview/server.py:988-993` emits
// `<button type="submit" name="role" value="{role}">` from a f-string, so no literal `value="admin"` exists
// in apps/web/src, and the pre-flight called a working login leg stale. Mirror the interpolated-attribute
// rule over the Python corpus: the attribute has to be emitted interpolated there AND the value token has to
// exist as a quoted literal there, so a renamed role still reads stale rather than matching prose.
// Built by concatenation, not a template literal: `${` inside a template is an interpolation, which is the
// exact defect PWRC-21 landed a guard against (D-734) and this rule would have repeated.
const pyInterpolated = (n) => serverCorpus.includes(n + '="{') || serverCorpus.includes(n + "='${");
const pyValueTokenExists = (v) => serverCorpus.includes(`"${v}"`) || serverCorpus.includes(`'${v}'`);
// A source paints a hook in two shapes: a literal attribute inside markup, or a dataset assignment -
// `body.dataset.applyActualsHost = ""` renders as `[data-apply-actuals-host]`, and no literal of that name exists
// anywhere in the tree. Measured on the CB-41 head: 190 attributes are painted only through `.dataset.`, so a name
// lookup that ignores that form reports a working harness as stale (which is what happened to
// `data-apply-actuals-host`). Only assignments count; a read of the same property proves nothing about the DOM.
const datasetPainted = new Set([
  ...[...corpus.matchAll(/\.dataset\.([A-Za-z][A-Za-z0-9]*)\s*(?:=[^=]|\?\?=|\+=)/g)].map(
    (m) => "data-" + m[1].replace(/[A-Z]/g, (c) => "-" + c.toLowerCase())
  ),
  ...[...corpus.matchAll(/\.dataset\[["']([a-z0-9-]+)["']\]\s*(?:=[^=]|\?\?=|\+=)/g)].map((m) => m[1]),
]);
const nameResolved = (n) => corpus.includes(n) || datasetPainted.has(n);
const classifyPair = (pair) => {
  if (corpus.includes(pair)) return null;
  const cut = pair.indexOf('="');
  const name = pair.slice(0, cut);
  const value = pair.slice(cut + 2, -1);
  if (name.startsWith("data-") && corpus.includes(`${name}="\${`) && valueTokenExists(value)) return null;
  if (serverCorpus.includes(pair)) return null;
  if (pyInterpolated(name) && pyValueTokenExists(value)) return null;
  // Inside an OR selector ("[a], [b]") one branch that resolves is enough to keep the step alive; the
  // never-matching siblings are dead fallbacks worth reporting, but they cannot fail a scenario.
  const covered = quotedSelectors.some((sel) => {
    const alts = sel.split(",").map((s) => s.trim());
    return (
      alts.length > 1 &&
      alts.some((a) => a.includes(pair) && !corpus.includes(a)) &&
      alts.some((a) => !a.includes(pair) && corpus.includes(a))
    );
  });
  return covered ? "fallback" : "stale";
};

const stale = [];
const report = (label, items, missing) => {
  console.log(`${label}: ${items.length - missing.length}/${items.length} resolved${missing.length ? " | STALE: " + missing.join(", ") : ""}`);
  stale.push(...missing.map((x) => `${label}: ${x}`));
};

console.log("harness:", path.relative(process.cwd(), harness) || harness);
console.log("web sources:", webSrc);
console.log(`attributes painted through .dataset assignments: ${datasetPainted.size}`);
if (process.env.HOOK_CONTROL === "1") {
  // A rule that accepts a name because it "might be dataset-painted" is only useful if the set is real and narrow.
  // Take one member, confirm a fabricated sibling still reads stale, and exit on that alone.
  const sample = [...datasetPainted].sort()[0] || "";
  const fake = sample ? `${sample}-not-a-hook` : "data-not-a-hook";
  const verdict = Boolean(sample) && datasetPainted.has(sample) && !nameResolved(fake);
  console.log(`control: ${sample} in set=${datasetPainted.has(sample)} | fabricated ${fake} resolves=${nameResolved(fake) ? "YES - TOO LOOSE" : "no"}`);
  // The Python-served markup rule has the same shape and needs the same proof: the persona value the
  // harness asserts has to resolve, and a role the server never issues must not.
  const pyHeld = classifyPair('value="admin"') === null;
  const pyRefused = classifyPair('value="admin-not-a-role"');
  console.log(`control: value="admin" resolves=${pyHeld ? "yes" : "NO - TOO TIGHT"} | fabricated value="admin-not-a-role" resolves=${pyRefused === "stale" ? "NO (correct)" : "YES - TOO LOOSE"}`);
  const ok = verdict && pyHeld && pyRefused === "stale";
  console.log(ok ? "HOOK-CONTROL ok" : "HOOK-CONTROL RED");
  process.exit(ok ? 0 : 1);
}
report("attr names", attrNames, attrNames.filter((n) => !nameResolved(n)));
const pairClasses = attrValues.map((p) => [p, classifyPair(p)]);
report(
  "attr=value pairs",
  attrValues,
  pairClasses.filter(([, k]) => k === "stale").map(([p]) => p)
);
const fallbacks = pairClasses.filter(([, k]) => k === "fallback").map(([p]) => p);
if (fallbacks.length) console.log(`  never-match fallbacks inside a resolved OR selector (harmless): ${fallbacks.join(", ")}`);
report("command ids", commands, commands.filter((c) => !corpus.includes(c)));
const routeMisses = apiRoutes.filter((r) => {
  const segments = r.split("/").filter((s) => s && !["api", "projects", "preview"].includes(s) && !s.includes("${"));
  return !segments.every((seg) => serverCorpus.includes(seg) || corpus.includes(seg));
});
report("api routes", apiRoutes, routeMisses);

console.log(
  stale.length
    ? `PREFLIGHT RED: ${stale.length} stale reference(s) - fix the harness or say so in the PR, do not spend the window`
    : "PREFLIGHT GREEN: every asserted hook, command id and route resolves in the merged sources"
);
process.exit(stale.length ? 1 : 0);
