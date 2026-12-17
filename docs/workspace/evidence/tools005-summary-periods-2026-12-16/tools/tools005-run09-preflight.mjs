// Static pre-check for witness run 09: every data-attribute selector the driver queries must exist in the
// client source that produced the bundle on disk, and every API path it calls must appear in the python layer.
// Cheap to run, and it protects the RAM window: an instrument that waits on a selector nobody renders burns
// twenty minutes and reports a product red that is not a product red. Node-only, no shell.
import { readFileSync, readdirSync, statSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";

const ROOT = process.argv[2] || "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const driverPath = `${ROOT}/apps/web/e2e/tools005-summary-periods-v26.mjs`;
const driver = readFileSync(driverPath, "utf8");

const literals = [...driver.matchAll(/["'`]([^"'`\n]*?)["'`]/g)].map((m) => m[1]);
const attrSel = new Set();
const idSel = new Set();
for (const s of literals) {
  for (const a of s.matchAll(/\[([A-Za-z][A-Za-z0-9-]*)(?=[=~\]])/g)) attrSel.add(a[1]);
  for (const i of s.matchAll(/(^|[\s,>])#([A-Za-z][\w-]*)/g)) idSel.add(i[2]);
}

const srcDir = `${ROOT}/apps/web/src`;
const sources = readdirSync(srcDir).filter((f) => f.endsWith(".ts") && !f.endsWith(".test.ts"));
const corpus = sources.map((f) => readFileSync(`${srcDir}/${f}`, "utf8")).join("\n");

const missingAttr = [...attrSel].filter((a) => !corpus.includes(a));
const missingId = [...idSel].filter((i) => !corpus.includes(`"${i}"`));

const pyFiles = [];
const walk = (dir) => {
  for (const e of readdirSync(dir)) {
    const p = `${dir}/${e}`;
    if (statSync(p).isDirectory()) { if (e !== "__pycache__") walk(p); }
    else if (e.endsWith(".py")) pyFiles.push(p);
  }
};
walk(`${ROOT}/src/construction_pm`);
const pyCorpus = pyFiles.map((p) => readFileSync(p, "utf8")).join("\n");
const routes = new Set([...driver.matchAll(/\/api\/[A-Za-z0-9_{}./-]+/g)].map((m) => m[0].replace(/[.,]$/, "")));
const missingRoute = [...routes].filter((r) => !pyCorpus.includes(r));

const bundle = `${ROOT}/apps/web/dist/web/src/main.bundle.js`;
const disk = existsSync(bundle)
  ? createHash("sha256").update(readFileSync(bundle)).digest("hex")
  : "absent";
const gateFile = `${ROOT}/docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-merge5-client-legs.txt`;
const gateText = existsSync(gateFile) ? readFileSync(gateFile, "utf8") : "";
const gate = (gateText.match(/([0-9a-f]{64})\s+\*?dist\/web\/src\/main\.bundle\.js/g) || []).pop()?.slice(0, 64) || "not_recorded";

console.log(`driver_scenarios=${(driver.match(/\n    await scenario\("S/g) || []).length}`);
console.log(`client_sources=${sources.length} py_files=${pyFiles.length}`);
console.log(`attr_selectors=${attrSel.size} missing_in_client_source=${missingAttr.length}${missingAttr.length ? " [" + missingAttr.join(", ") + "]" : ""}`);
console.log(`id_selectors=${idSel.size} missing_in_client_source=${missingId.length}${missingId.length ? " [" + missingId.join(", ") + "]" : ""}`);
console.log(`api_routes=${routes.size} missing_in_python=${missingRoute.length}${missingRoute.length ? " [" + missingRoute.join(", ") + "]" : ""}`);
console.log(`bundle_disk_sha256=${disk.slice(0, 24)}… bundle_bytes=${existsSync(bundle) ? statSync(bundle).size : 0}`);
console.log(`gate_recorded_sha256=${gate.slice(0, 24)}… bundle_matches_gate_build=${disk === gate ? "yes" : "NO"}`);
console.log(`preflight_verdict=${missingAttr.length || missingId.length || missingRoute.length || disk !== gate ? "REFUSE_RAM_WINDOW" : "clear"}`);
