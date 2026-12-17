// Appends the published-artefact index to summary.md, and proves the repository copy equals the server copy.
//
// For each file under the bundle's published/ directory it computes the sha256 of the bytes in the working tree,
// re-fetches the same artefact from GitHub, and refuses unless the two are byte-identical after newline
// normalisation. The section it writes quotes only what it measured, so the ledger's claim "the published prose is
// recorded here" is a check rather than an assertion. It refuses to duplicate the section.
//
// usage: node record-published-index.mjs [--apply]
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync, readdirSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";

// git answers only when the caller is inside a working tree, so the module's own location is the fallback: this
// bundle sits five directories under the checkout root, which makes the tools runnable from anywhere.
const ROOT = (() => {
  try { return execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim(); }
  catch { return import.meta.filename.replace(/\\/g, "/").split("/").slice(0, -5).join("/"); }
})();
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const DIR = `${ROOT}/${BUNDLE}/published`;
const SLUG = "consttruction-pm/consttruction-pm-platform";
const apply = process.argv.slice(2).includes("--apply");
const sha = (s) => createHash("sha256").update(s, "utf8").digest("hex");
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
if (!existsSync(DIR)) throw new Error(`no published/ directory — run tools005-record-published.mjs first`);
const sources = {
  "pr-2512-body.md": [`repos/${SLUG}/pulls/2512`, "--jq", ".body"],
  "pr-2512-landing-comment.md": [`repos/${SLUG}/issues/comments/7803479549`, "--jq", ".body"],
  "pr-2486-landing-comment.md": [`repos/${SLUG}/issues/comments/7799449196`, "--jq", ".body"],
};
const names = readdirSync(DIR).filter((n) => n.endsWith(".md")).sort();
if (!names.length) throw new Error("published/ has no records");
const rows = [];
for (const n of names) {
  const disk = readFileSync(`${DIR}/${n}`, "utf8").replace(/\r\n/g, "\n");
  const src = sources[n];
  if (!src) throw new Error(`${n} has no server source to compare against`);
  const server = gh(src).replace(/\r\n/g, "\n");
  if (sha(disk) !== sha(server)) throw new Error(`${n} differs from the server copy (disk=${sha(disk).slice(0, 12)} server=${sha(server).slice(0, 12)})`);
  rows.push(`| \`published/${n}\` | ${Buffer.byteLength(disk, "utf8")} bytes | \`${sha(disk).slice(0, 16)}\` | identical to the server copy at read time |`);
}
const heading = "### Published artefacts recorded in this bundle";
const target = `${ROOT}/${BUNDLE}/summary.md`;
const text = readFileSync(target, "utf8").replace(/\r\n/g, "\n");
if (text.includes(heading)) throw new Error("section already present — refusing to duplicate it");
const section = [
  "",
  heading,
  "",
  "| file | size | sha256 (16) | server equality |",
  "| --- | --- | --- | --- |",
  ...rows,
  "",
  `Each hash was recomputed here and compared against a fresh \`gh api\` fetch of the same artefact; the tool refuses if any byte differs, so this index is a check and not a transcription.`,
  "",
].join("\n");
console.log(`files=${rows.length} bytes=${section.length} apply=${apply}`);
if (!apply) { console.log("dry run: pass --apply to append to summary.md"); process.exit(0); }
writeFileSync(target, text.trimEnd() + "\n" + section, "utf8");
console.log(`appended=${BUNDLE}/summary.md`);
