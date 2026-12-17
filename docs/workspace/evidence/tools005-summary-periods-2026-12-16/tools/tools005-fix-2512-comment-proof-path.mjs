// Corrects one citation error in the landing-proof comment on PR #2512, found by the final cross-check.
//
// The comment's heading says "Landing proof (`land-proof.json` in this bundle)". That file IS on main, but it is the
// proof for #2486 (pr=2486, squash=10936dc0b, 736 paths) — the gates tabled in the comment came from the record this
// merge produced, land-proof-2512.json in this bundle, which cannot live inside the commit it proves. So the pointer is
// replaced with the true one and the record is pasted as JSON, the same way the Actions probe record is published.
// Anchors are exact-match and must appear once; the patched text is read back from the server and asserted.
//
// usage: node fix-2512-comment-proof-path.mjs <comment-id> [--apply]
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";

// The repository is this checkout, not one absolute path baked in at authoring time.
// git answers only when the caller is inside a working tree, so the module's own location is the fallback: this
// bundle sits five directories under the checkout root, which makes the tools runnable from anywhere.
const ROOT = (() => {
  try { return execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim(); }
  catch { return import.meta.filename.replace(/\\/g, "/").split("/").slice(0, -5).join("/"); }
})();
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const SQUASH = "92ad02a0358bb370a9e17a60aabdbd151691c526";
const [commentId, ...flags] = process.argv.slice(2);
if (!/^\d+$/.test(commentId || "")) throw new Error("need <comment-id>");
const apply = flags.includes("--apply");
const sab = new Int32Array(new SharedArrayBuffer(4));
const gh = (args, tries = 5) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    const r = spawnSync("gh", ["api", ...args], { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status === 0) return r.stdout.replace(/\r\n/g, "\n");
    last = r.stderr;
    Atomics.wait(sab, 0, 0, 5000);
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${String(last).split("\n")[0]}`);
};

// The wrong pointer is only wrong because of what the committed file actually contains — measured here, not assumed.
const committed = JSON.parse(
  execFileSync("git", ["-C", ROOT, "show", "origin/main:docs/workspace/evidence/tools005-summary-periods-2026-12-16/land-proof.json"], { encoding: "utf8", maxBuffer: 16 * 1024 * 1024 }),
);
if (committed.pr === 2512) throw new Error("the bundle record is already for #2512 — nothing to correct");
const proof = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/land-proof-2512.json`, "utf8"));
if (proof.squash_commit !== SQUASH) throw new Error(`land-proof-2512.json is for ${proof.squash_commit}, not the landed squash`);

const cur = JSON.parse(gh([`repos/${SLUG}/issues/comments/${commentId}`, "--jq", "{body}"])).body.replace(/\r\n/g, "\n");
const OLD = "### Landing proof (`land-proof.json` in this bundle, produced by `tools/tools005-land-proof-any.mjs`)";
const hits = cur.split(OLD).length - 1;
if (hits !== 1) throw new Error(`anchor found ${hits} times, need exactly 1 — refusing to edit`);
const NEW =
  "### Landing proof (produced by `tools/tools005-land-proof-any.mjs`, record `land-proof-2512.json`)\n\n" +
  `The bundle on main carries a \`land-proof.json\`, but that one is #${committed.pr}'s proof (squash \`${committed.squash_commit.slice(0, 9)}\`, ${committed.landed_delta_files} paths). ` +
  `The #2512 record cannot sit inside the commit it proves, so its gates are tabled here and the file is pasted in full at the end of this comment.`;
let body = cur.replace(OLD, NEW);

const tail = [
  "",
  "### Correction after the cross-check",
  "",
  `The heading above first named \`land-proof.json\`, which is #${committed.pr}'s record (\`pr=${committed.pr}\`, \`squash_commit=${committed.squash_commit.slice(0, 9)}\`, \`landed_delta_files=${committed.landed_delta_files}\`), not this merge's. ` +
  "That was a citation error in this comment, not a missing file, and it is fixed above. The record this table quotes:",
  "",
  "```json",
  JSON.stringify(proof, null, 1),
  "```",
  "",
].join("\n");
if (!body.includes("### Correction after the cross-check")) body = body.trimEnd() + "\n" + tail;

console.log(`comment=${commentId} hits=${hits} committed_proof_is_pr=${committed.pr} server_body_before=${cur.length} server_body_after=${body.length} apply=${apply}`);
if (!apply) { console.log("dry run: pass --apply to edit the comment"); process.exit(0); }
// The body goes to gh as a file, never through a shell string, so backticks and pipes in the markdown cannot be
// re-interpreted on the way and the argv length stays small.
const OUT = `${ROOT}/${BUNDLE}/published`;
mkdirSync(OUT, { recursive: true });
writeFileSync(`${OUT}/comment-2512-corrected.md`, body, "utf8");
gh(["-X", "PATCH", `repos/${SLUG}/issues/comments/${commentId}`, "-F", `body=@${OUT}/comment-2512-corrected.md`]);
const after = JSON.parse(gh([`repos/${SLUG}/issues/comments/${commentId}`, "--jq", "{body}"])).body.replace(/\r\n/g, "\n");
for (const needle of [SQUASH.slice(0, 9), proof.landed_tree_oid.slice(0, 12), "Correction after the cross-check", "land-proof-2512.json"]) {
  if (!after.includes(needle)) throw new Error(`server comment is missing "${needle}" after the patch`);
}
console.log(`patched comment=${commentId} verified_on_server=true server_bytes=${after.length}`);
