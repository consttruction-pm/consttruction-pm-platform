// Build line 5's CB-58 evidence bundle out of the downloaded CI witness artifacts.
//   node D:/Temp/cb58-bundle.mjs
// Copies only what the witness claim rests on - the CI-judged report the workflow publishes plus the harness run
// log teed beside it - with sha256 digests, so the bundle can be re-judged locally after the Actions artifact
// expires (30-day retention). Screenshots stay in the Actions artifact; nothing here invents a verdict.
import { copyFileSync, mkdirSync, readFileSync, readdirSync, existsSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import path from "node:path";

const OUT = "REPO_ROOT/docs/workspace/evidence/line5-cb58-ws002-006-ci-witness-2026-12-21";
// One entry per witnessed harness: where its artifact was extracted and the Actions run that produced it. The
// report file is named differently per harness (the CI path vs the durable evidence copy), so it is found, not pinned.
const WITNESSES = [
  ["workspace-window-tabs-v26", "50697601965", "D:/Temp/cb58-art-tabs"],
  ["activity-multi-select-v26", "50697601965", "D:/Temp/cb58-art-multi"],
  ["toolbars-v26", "50697644153", "D:/Temp/cb58-art-toolbars"],
  ["toolbar-rails-v26", "50698983191", "D:/Temp/cb58-art-rails"],
  ["context-menus-v26", "50698993038", "D:/Temp/cb58-art-menus"],
];
const REPORT_NAMES = ["report.json", "evidence.json"];

mkdirSync(path.join(OUT, "reports"), { recursive: true });
mkdirSync(path.join(OUT, "logs"), { recursive: true });
const digest = [];
let copied = 0;
for (const [name, run, root] of WITNESSES) {
  if (!existsSync(root)) { console.log("MISSING " + name + " - " + root + " is not downloaded yet"); continue; }
  const dir = path.join(root, "apps/web/e2e/artifacts");
  const leaf = path.join(dir, name);
  const candidates = [...REPORT_NAMES.map((f) => path.join(leaf, f)), path.join(leaf, name + ".json")];
  const src = candidates.find(existsSync) || readdirSync(leaf).filter((f) => f.endsWith(".json")).map((f) => path.join(leaf, f)).find(existsSync);
  if (!src) { console.log("MISSING report for " + name + " in run " + run); continue; }
  const dst = path.join(OUT, "reports", name + "-ci-" + run + ".json");
  copyFileSync(src, dst);
  const buf = readFileSync(dst);
  digest.push("report " + name + " run=" + run + " as=" + path.basename(src) + " sha256=" + createHash("sha256").update(buf).digest("hex") + " bytes=" + buf.length);
  copied++;
  for (const f of existsSync(dir) ? readdirSync(dir) : []) {
    if (f === name + ".mjs.log" || f === name + ".log") {
      const log = readFileSync(path.join(dir, f), "utf8");
      writeFileSync(path.join(OUT, "logs", name + "-ci-" + run + ".log.txt"), log);
      digest.push("log " + name + " run=" + run + " sha256=" + createHash("sha256").update(log).digest("hex") + " bytes=" + Buffer.byteLength(log));
      copied++;
    }
  }
}
writeFileSync(path.join(OUT, "digests.txt"), digest.join("\n") + "\n");
console.log("bundle entries=" + copied + " in " + OUT);
console.log(digest.join("\n"));
