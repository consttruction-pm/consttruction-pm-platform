// Static pre-check for witness run 10: every data-attribute selector the driver queries must exist in the
// client source that produced the bundle on disk, and every API path it calls must appear in the python layer.
// Same purpose as run 09's preflight — an instrument that waits on a selector nobody renders burns a RAM window
// and reports a product red that is not a product red — with the merge-8 build leg as the digest source and one
// extra line: the bundle on disk must differ from what run 09 served, because that difference is the reason
// this run is owed at all.
import { readFileSync, readdirSync, statSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";

const ROOT = process.argv[2] || "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = `${ROOT}/docs/workspace/evidence/tools005-summary-periods-2026-12-16`;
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
const gateFile = `${BUNDLE}/gates/tools005-merge8-client-legs.txt`;
const gateText = existsSync(gateFile) ? readFileSync(gateFile, "utf8") : "";
const gate = (gateText.match(/merge8_build_sha256=([0-9a-f]{64})/) || [])[1] || "not_recorded";
const r9File = `${BUNDLE}/gates/tools005-run09-serving.txt`;
// Anchored: the transcript also carries a `styles_served_sha256=` line, which ends in the same substring and is the
// stylesheet digest, not the bundle's. An unanchored "last match" here once compared the bundle against CSS.
const r9 = (existsSync(r9File) ? readFileSync(r9File, "utf8").replace(/\r/g, "") : "").match(/(?:^| )served_sha256=([0-9a-f]{64})/)?.[1] || "not_recorded";

console.log(`driver_scenarios=${(driver.match(/\n    await scenario\("S/g) || []).length}`);
console.log(`client_sources=${sources.length} py_files=${pyFiles.length}`);
console.log(`attr_selectors=${attrSel.size} missing_in_client_source=${missingAttr.length}${missingAttr.length ? " [" + missingAttr.join(", ") + "]" : ""}`);
console.log(`id_selectors=${idSel.size} missing_in_client_source=${missingId.length}${missingId.length ? " [" + missingId.join(", ") + "]" : ""}`);
console.log(`api_routes=${routes.size} missing_in_python=${missingRoute.length}${missingRoute.length ? " [" + missingRoute.join(", ") + "]" : ""}`);
console.log(`bundle_disk_sha256=${disk.slice(0, 24)}… bundle_bytes=${existsSync(bundle) ? statSync(bundle).size : 0}`);
console.log(`gate_recorded_sha256=${gate.slice(0, 24)}… bundle_matches_gate_build=${disk === gate ? "yes" : "NO"}`);
console.log(`run09_served_sha256=${r9.slice(0, 24)}… differs_from_disk=${disk !== r9 ? "yes (run 10 is owed)" : "NO (run 09 would carry instead)"}`);
console.log(`preflight_verdict=${missingAttr.length || missingId.length || missingRoute.length || disk !== gate ? "REFUSE_RAM_WINDOW" : "clear"}`);
