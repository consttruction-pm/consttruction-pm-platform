// SC-32 static proof for the S12 additions, for a host with no room to run the browser probe.
// Leg 1: node --check the whole e2e module (catches the assertions added outside a template literal).
// Leg 2: every page.evaluate template body that SC-32 changed must parse on its own, because leg 1
//         never looks inside a template literal. ${...} holes are replaced by a literal before parse.
// Leg 3: the selectors those bodies query must exist in the client file that renders them.

const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

// Measure the checkout we are pointed at (argv[2]), else this file's own repo root: run from a merged scratch
// worktree, a hardcoded lane path would prove the assertions against the lane's client file, not this tree's.
const ROOT = process.argv[2] || path.resolve(__dirname, "..", "..", "..", "..", "..");
const E2E = path.join(ROOT, "apps/web/e2e/projects-scenario-e2e.mjs");
const DIALOG = path.join(ROOT, "apps/web/src/scenario-merge-dialog.ts");

const results = [];
let controlsExpected = 0;
const check = (name, ok, note = "") => results.push([name, Boolean(ok), note]);

// Leg 1.
const syntax = spawnSync(process.execPath, ["--check", E2E], { encoding: "utf8" });
check("e2e module parses", syntax.status === 0, (syntax.stderr || "").split("\n").slice(0, 6).join(" | "));

// Leg 2.
const text = fs.readFileSync(E2E, "utf8");
const bodies = [...text.matchAll(/page\.evaluate\(`([^`]*)`/g)].map((m) => m[1]);
check("evaluate bodies extracted", bodies.length > 20, `count ${bodies.length}`);

const markers = [
  ["data-scenario-manual-deletion-count", "heading selector"],
  ["data-scenario-manual-deletion-list] li[data-scenario-manual-deletion-record]", "record selector"],
  ["item.activity_id ?? \"\"", "record reference in the preview pick"],
];
for (const [needle, label] of markers) {
  const hits = bodies.filter((b) => b.includes(needle));
  check(`exactly one body carries the ${label}`, hits.length === 1, `hits ${hits.length}`);
  for (const body of hits) {
    const filled = body.replace(/\$\{[^}]*\}/g, "0");
    let ok = true;
    let note = "";
    try {
      new Function(`return (${filled});`);
    } catch (error) {
      ok = false;
      note = String(error.message).slice(0, 160);
    }
    check(`body parses: ${label}`, ok, note);
    // Negative control for the parser leg: the same wrapping must reject a broken body. Two
    // mutations, because a fixed token can be absent from a given body and a control that never
    // fires proves nothing.
    const mutations = [
      ["doubled arrow", (s) => s.replace("=>", "=> =>")],
      ["truncated optional chain", (s) => s.replace("?.textContent", "?.textContent(")],
    ];
    for (const [label, mutate] of mutations) {
      const broken = mutate(filled);
      if (broken === filled) continue;
      controlsExpected += 1;
      let caught = false;
      try {
        new Function(`return (${broken});`);
      } catch {
        caught = true;
      }
      check(`parser leg reacts (${label}): ${needle.slice(0, 34)}`, caught, "the mutation still parsed");
    }
  }
}

// Leg 3: the rendered attributes exist in the client source, spelled as the probe queries them.
const dialog = fs.readFileSync(DIALOG, "utf8");
for (const attr of [
  "data-scenario-manual-deletion",
  "data-scenario-manual-deletion-count",
  "data-scenario-manual-deletion-list",
  "data-scenario-manual-deletion-record",
]) {
  check(`dialog renders ${attr}`, dialog.includes(attr), "");
}
check("record lines are list items", /<li[^>]*data-scenario-manual-deletion-record/.test(dialog), "");
check("the count element is a paragraph", /<p[^>]*data-scenario-manual-deletion-count/.test(dialog), "");

let failed = 0;
const checkedBodies = markers.reduce((n, [needle]) => n + bodies.filter((b) => b.includes(needle)).length, 0);
const firedControls = results.filter(([n]) => n.startsWith("parser leg reacts")).length;
check("every parse leg had a firing negative control", firedControls === controlsExpected && firedControls >= checkedBodies,
  `controls ${firedControls}/${controlsExpected} parse legs ${checkedBodies}`);
const width = Math.max(...results.map(([n]) => n.length));
for (const [name, ok, note] of results) {
  console.log(`${name.padEnd(width)}  ${ok ? "ok" : "STATIC CHECK FAILED"}  ${note}`);
  failed += ok ? 0 : 1;
}
console.log("static", results.length, "failed", failed);
console.log("VERDICT:", failed ? "STATIC RED" : "STATIC PASS");
process.exit(failed ? 1 : 0);
