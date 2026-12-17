// Recomputes the run06-vs-run07 image comparison from the hash lines only.
//
// The comparison that run-07's own runner appended read every line of run06-png-md5.txt into a name→digest
// map, including the summary lines it had just appended. A line like `differing_names=*S3…, *S8…` reversed
// into an entry keyed by the last png name with the whole line as its "digest", so one of the nine names was
// compared against text instead of against a hash. This instrument filters to 32-hex lines before building
// the maps, which is what the runner should have done, and prints both figures so the drift is disclosed
// rather than quietly replaced.
import { readFileSync } from "node:fs";

const hashOnly = (f) =>
  readFileSync(f, "utf8")
    .split(/\r?\n/)
    .filter((l) => /^[0-9a-f]{32}\s+\*?\S+\.png$/.test(l.trim()))
    .map((l) => l.trim().split(/\s+/))
    .map(([d, n]) => [n.replace(/^\*/, ""), d]);

const a = new Map(hashOnly("run06-png-md5.txt"));
const b = new Map(hashOnly("run07-png-md5.txt"));
const same = [];
const diff = [];
for (const [name, digest] of b) {
  if (!a.has(name)) diff.push(`${name} (new)`);
  else (a.get(name) === digest ? same : diff).push(name);
}
console.log(`run06_images=${a.size} run07_images=${b.size} identical=${same.length} differing=${diff.length}`);
console.log(`identical_names=${same.join(", ")}`);
console.log(`differing_names=${diff.join(", ")}`);
console.log(`appended_comparison_line=${(readFileSync("run07-png-md5.txt", "utf8").match(/png_run06=\d+ png_run07=\d+ identical=\d+ differing=\d+/) || ["absent"])[0]}`);
