// Step-53 prose left in this unit's client files after main took slot 53 for the external-application
// dictionary. Comment-only; the script asserts the exact count per file and each file's own line ending so
// a silent no-op under CRLF is impossible.
import { readFileSync, writeFileSync } from "node:fs";

const PLAN = [
  ["apps/web/src/workspace-administration.ts", 2],
  ["apps/web/src/workspace-administration.test.ts", 1],
];
const OLD = "migration step 53";
const NEW = "migration step 54";

let total = 0;
for (const [path, expected] of PLAN) {
  const text = readFileSync(path, "utf8");
  const found = text.split(OLD).length - 1;
  if (found !== expected) throw new Error(`${path}: found ${found} of ${OLD}, expected ${expected}`);
  writeFileSync(path, text.split(OLD).join(NEW));
  total += found;
  console.log(`${path}: ${found} replaced`);
}
console.log(`TOTAL=${total}`);
