// WS-009: copy the CI witness artifact into this bundle with sha256 digests, so the register claim survives the
// 30-day Actions retention and can be re-judged from the committed bytes (see INDEX.md).
//
//   node ws009-bundle.mjs <extracted-artifact-root> <run-id>
//
// Screenshots stay in the Actions artifact; nothing here invents a verdict, and nothing here edits the register —
// that is scenario-register-row-sync.mjs reading the same directory.
import { createHash } from "node:crypto";
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import path from "node:path";

const [root, run] = process.argv.slice(2);
if (!root || !run) {
  console.log("usage: node ws009-bundle.mjs <extracted-artifact-root> <run-id>");
  process.exit(2);
}
const HARNESS = "command-surface-locale-v26";
const bundle = path.resolve(import.meta.dirname, "..");
const leaf = path.join(root, "apps/web/e2e/artifacts", HARNESS);
if (!existsSync(leaf)) die("no artifact directory " + leaf);

const src = ["report.json", "evidence.json", HARNESS + ".json"].map((f) => path.join(leaf, f)).find(existsSync)
  ?? readdirSync(leaf).filter((f) => f.endsWith(".json")).map((f) => path.join(leaf, f)).find((f) => {
    try { return (JSON.parse(readFileSync(f, "utf8")).scenarios || []).length > 0; } catch { return false; }
  });
if (!src) die("no scenario-bearing report under " + leaf);

mkdirSync(path.join(bundle, "reports"), { recursive: true });
mkdirSync(path.join(bundle, "logs"), { recursive: true });
const digest = [];
const buf = readFileSync(src);
const reportDst = path.join(bundle, "reports", HARNESS + "-ci-" + run + ".json");
copyFileSync(src, reportDst);
digest.push("report " + HARNESS + " run=" + run + " as=" + path.basename(src) + " sha256=" +
  createHash("sha256").update(buf).digest("hex") + " bytes=" + buf.length);

const artDir = path.dirname(leaf);
const log = ["command-surface-locale-v26.mjs.log", HARNESS + ".mjs.log", HARNESS + ".log"]
  .map((f) => path.join(artDir, f)).find(existsSync);
if (log) {
  const text = readFileSync(log, "utf8");
  writeFileSync(path.join(bundle, "logs", HARNESS + "-ci-" + run + ".log.txt"), text);
  digest.push("log " + HARNESS + " run=" + run + " sha256=" +
    createHash("sha256").update(text).digest("hex") + " bytes=" + Buffer.byteLength(text));
} else {
  console.log("NOTE no harness log beside the artifact (the workflow tees stdout only when the harness prints one)");
}

const existing = existsSync(path.join(bundle, "digests.txt")) ? readFileSync(path.join(bundle, "digests.txt"), "utf8") : "";
writeFileSync(path.join(bundle, "digests.txt"), existing + digest.join("\n") + "\n");
console.log(digest.join("\n"));
console.log("bundle written to " + bundle);

function die(message) {
  console.log("BUNDLE REFUSED: " + message);
  process.exit(1);
}
