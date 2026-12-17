// Re-measures the run-09 / run-10 image overlap from the two md5 manifests and appends the result as a
// `corrected=` line, for the reason the run-07, run-08 and run-09 corrections exist: the driver's inline
// comparison reads every line of the manifest, so prose lines earlier runs left behind inflate the count. Only
// the digest lines mean anything. Screenshots that match across two runs are not suspicious in themselves — the
// scenarios are deterministic and most of the shell is unchanged — but a set that is byte-identical *in full*
// while the bundle moved would mean the capture never rendered the new bytes, so the digest side is what this
// line exists to make checkable.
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
const a = read("run09-png-md5.txt");
const b = read("run10-png-md5.txt");
if (readFileSync(`${BUNDLE}/run10-png-md5.txt`, "utf8").includes("corrected_run09_run10=")) {
  console.log("already corrected, refusing to append a second verdict");
  process.exit(0);
}
const same = [], diff = [], only10 = [];
for (const [name, digest] of b) {
  if (!a.has(name)) { only10.push(name); continue; }
  (a.get(name) === digest ? same : diff).push(name);
}
const missing = [...a.keys()].filter((n) => !b.has(n));
const line =
  `corrected_run09_run10=png_run09=${a.size} png_run10=${b.size} identical=${same.length} differing=${diff.length} ` +
  `only_in_run10=${only10.length} only_in_run09=${missing.length}`;
const detail =
  `corrected_names: identical=[${same.join(" ")}] differing=[${diff.join(" ")}] ` +
  `only10=[${only10.join(" ")}] only09=[${missing.join(" ")}]`;
appendFileSync(`${BUNDLE}/run10-png-md5.txt`, line + "\n" + detail + "\n");
console.log(line);
console.log(detail);
if (same.length === b.size && !diff.length && !only10.length && !missing.length) {
  console.log("png_caution=the whole set matches run 09 although the bundle moved (2d67edba… vs adc18fe2…); the record must say which painted rects were asserted, not just that pixels repeated");
}
