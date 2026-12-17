// Re-measures the run-08 / run-09 image overlap from the two md5 manifests and appends the result as a
// `corrected=` line, for the reason the run-07 and run-08 corrections exist: the driver's inline comparison
// reads every line of the manifest, so the prose lines earlier runs left behind inflate the count (run 07 read
// as 40 entries instead of 9 images). Only the digest lines mean anything.
import { appendFileSync, readFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = `${ROOT}/docs/workspace/evidence/tools005-summary-periods-2026-12-16`;
const DIGEST = /^([0-9a-f]{32})\s+\*?(\S+\.png)$/;
const read = (f) => {
  const m = new Map();
  for (const line of readFileSync(`${BUNDLE}/${f}`, "utf8").split(/\r?\n/)) {
    const hit = line.trim().match(DIGEST);
    if (hit) m.set(hit[2], hit[1]);
  }
  if (!m.size) throw new Error(`${f} has no digest lines — nothing to compare`);
  return m;
};
const a = read("run08-png-md5.txt");
const b = read("run09-png-md5.txt");
if (readFileSync(`${BUNDLE}/run09-png-md5.txt`, "utf8").includes("corrected_run08_run09=")) {
  console.log("already corrected, refusing to append a second verdict");
  process.exit(0);
}
const same = [], diff = [], only09 = [];
for (const [name, digest] of b) {
  if (!a.has(name)) { only09.push(name); continue; }
  (a.get(name) === digest ? same : diff).push(name);
}
const missing = [...a.keys()].filter((n) => !b.has(n));
const line =
  `corrected_run08_run09=png_run08=${a.size} png_run09=${b.size} identical=${same.length} differing=${diff.length} ` +
  `only_in_run09=${only09.length} only_in_run08=${missing.length}`;
const detail =
  `corrected_names: identical=[${same.join(" ")}] differing=[${diff.join(" ")}] ` +
  `only09=[${only09.join(" ")}] only08=[${missing.join(" ")}]`;
appendFileSync(`${BUNDLE}/run09-png-md5.txt`, line + "\n" + detail + "\n");
console.log(line);
console.log(detail);
