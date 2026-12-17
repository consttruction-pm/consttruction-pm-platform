// Re-measures the run-07 / run-08 image overlap from the two md5 manifests and appends the result as a
// `corrected=` line. The driver's inline comparison builds its maps from every line of the manifest, so it
// counts the prose lines the earlier runs left behind (run 07 read as 40 entries instead of 9 images). Digests
// are the only lines that mean anything, so this filters to them and says which names match and which differ.
// Same reason the merge-3 record carries a corrected= line: a number that was computed wrong stays in the file,
// with the corrected figure beside it and the reason.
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
const a = read("run07-png-md5.txt");
const b = read("run08-png-md5.txt");
if (readFileSync(`${BUNDLE}/run08-png-md5.txt`, "utf8").includes("corrected_run07_run08=")) {
  console.log("already corrected, refusing to append a second verdict");
  process.exit(0);
}
const same = [], diff = [], only08 = [];
for (const [name, digest] of b) {
  if (!a.has(name)) { only08.push(name); continue; }
  (a.get(name) === digest ? same : diff).push(name);
}
const missing = [...a.keys()].filter((n) => !b.has(n));
const line =
  `corrected_run07_run08=png_run07=${a.size} png_run08=${b.size} identical=${same.length} differing=${diff.length} ` +
  `only_in_run08=${only08.length} only_in_run07=${missing.length}`;
const detail =
  `corrected_names: identical=[${same.join(" ")}] differing=[${diff.join(" ")}] ` +
  `only08=[${only08.join(" ")}] only07=[${missing.join(" ")}]`;
appendFileSync(`${BUNDLE}/run08-png-md5.txt`, line + "\n" + detail + "\n");
console.log(line);
console.log(detail);
