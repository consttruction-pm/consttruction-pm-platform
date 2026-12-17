// Records the published artefacts as the server holds them, so the landing's prose exists as bytes in the repository
// and not only on the local disk. Fetches three things from GitHub — PR #2512's body, its landing-proof comment, and
// the corrected landing comment on PR #2486 — writes each verbatim under the bundle's published/ directory, and
// prints a sha256 and byte count for each so a later reader can prove the copy matches the server.
//
// usage: node record-published.mjs
import { execFileSync, spawnSync } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";
import { createHash } from "node:crypto";

// git answers only when the caller is inside a working tree, so the module's own location is the fallback: this
// bundle sits five directories under the checkout root, which makes the tools runnable from anywhere.
const ROOT = (() => {
  try { return execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim(); }
  catch { return import.meta.filename.replace(/\\/g, "/").split("/").slice(0, -5).join("/"); }
})();
const OUT = `${ROOT}/docs/workspace/evidence/tools005-summary-periods-2026-12-16/published`;
const SLUG = "consttruction-pm/consttruction-pm-platform";
const sab = new Int32Array(new SharedArrayBuffer(4));
const gh = (args, tries = 5) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    const r = spawnSync("gh", ["api", ...args], { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status === 0) return r.stdout.replace(/\r\n/g, "\n");
    last = r.stderr;
    Atomics.wait(sab, 0, 0, 5000);
  }
  throw new Error(`gh api ${args.slice(0, 2).join(" ")} failed: ${String(last).split("\n")[0]}`);
};
mkdirSync(OUT, { recursive: true });

const targets = [
  ["pr-2512-body.md", [`repos/${SLUG}/pulls/2512`, "--jq", ".body"]],
  ["pr-2512-landing-comment.md", [`repos/${SLUG}/issues/comments/7803479549`, "--jq", ".body"]],
  ["pr-2486-landing-comment.md", [`repos/${SLUG}/issues/comments/7799449196`, "--jq", ".body"]],
];
const rows = [];
for (const [name, args] of targets) {
  const body = gh(args);
  if (body.length < 200) throw new Error(`${name}: server returned only ${body.length} bytes`);
  writeFileSync(`${OUT}/${name}`, body, "utf8");
  rows.push(`${name} bytes=${Buffer.byteLength(body, "utf8")} sha256=${createHash("sha256").update(body, "utf8").digest("hex").slice(0, 16)}`);
}
// Each artefact must actually say what landed, or the record is decoration.
const squash = "92ad02a03";
for (const [name, args] of targets) {
  const body = gh(args);
  if (!body.includes(squash)) throw new Error(`${name} does not name the landed squash ${squash}`);
}
console.log(`fetched_utc=${new Date().toISOString()}`);
for (const r of rows) console.log(r);
console.log("PUBLISHED_RECORDS_OK all_three_name_the_landed_squash");
