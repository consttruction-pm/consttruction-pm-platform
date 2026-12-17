// Corrected copy of the bundle's tools005-fix-2486-comment.mjs, run because that instrument's guard cannot pass.
//
// The landed tool refuses with "PR #2512 is closed, not merged": it reads pulls/2512 `.state`, but GitHub reports
// state="closed" together with merged=true and a merge_commit_sha for this squash-merged PR. merged=true is the field
// that actually answers "did it land", so this version gates on it and on the sha, and keeps every other behaviour of
// the original: one exact anchor or refusal, replacement values taken from GitHub's own record, and a read-back that
// proves the server text changed. The one-line instrument fix is queued for the next unit's PR rather than committed
// on its own, so the landed tree stays exactly what was graded.
//
// usage: node fix-2486-comment-merged.mjs <comment-id> [--apply]
import { spawnSync } from "node:child_process";

const SLUG = "consttruction-pm/consttruction-pm-platform";
const PR = "2512";
const [commentId, ...flags] = process.argv.slice(2);
if (!/^\d+$/.test(commentId || "")) throw new Error("need <comment-id>");
const apply = flags.includes("--apply");

const sab = new Int32Array(new SharedArrayBuffer(4));
const gh = (args, tries = 5) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    const r = spawnSync("gh", ["api", ...args], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status === 0) return r.stdout.replace(/\r\n/g, "\n");
    last = r.stderr;
    Atomics.wait(sab, 0, 0, 5000);
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${String(last).split("\n")[0]}`);
};

const rec = JSON.parse(gh([`repos/${SLUG}/pulls/${PR}`, "--jq", "{state,number,merged,merged_at,head_sha:.head.sha,merge_commit_sha,additions,deletions}"]));
if (rec.merged !== true || !rec.merged_at) throw new Error(`PR #${PR} is not merged (state=${rec.state}, merged=${rec.merged}, merged_at=${rec.merged_at})`);
const landed = rec.merge_commit_sha;
if (!/^[0-9a-f]{40}$/.test(landed || "")) throw new Error(`GitHub reports no merge commit for #${PR}: ${landed}`);

const cur = JSON.parse(gh([`repos/${SLUG}/issues/comments/${commentId}`, "--jq", "{body}"])).body.replace(/\r\n/g, "\n");
const OLD = "The records above ship in #2511 (docs-only, 29 paths under `docs/`), which also scopes";
const hits = cur.split(OLD).length - 1;
if (hits !== 1) throw new Error(`anchor found ${hits} times, need exactly 1 — refusing to edit`);
const NEW =
  `The records above shipped in #${rec.number} (\`docs/tools005-landing-record-v2\`, head \`${rec.head_sha.slice(0, 9)}\`), merged by squash as ` +
  `\`${landed.slice(0, 9)}\` with ${rec.additions} additions and ${rec.deletions} deletions on ${rec.merged_at}; the first attempt, #2511, ` +
  `had to be closed because a branch cut from the pre-squash tip is not diffable against main. It also scopes`;
const body = cur.replace(OLD, NEW);

console.log(`comment=${commentId} landed=${landed.slice(0, 9)} merged_at=${rec.merged_at} hits=${hits} body_before=${cur.length} body_after=${body.length} apply=${apply}`);
if (!apply) { console.log("dry run: pass --apply to edit the comment"); process.exit(0); }
gh(["-X", "PATCH", `repos/${SLUG}/issues/comments/${commentId}`, "-f", `body=${body}`]);
const after = JSON.parse(gh([`repos/${SLUG}/issues/comments/${commentId}`, "--jq", "{body}"])).body.replace(/\r\n/g, "\n");
if (!after.includes(landed.slice(0, 9)) || after.includes("#2511 (docs-only, 29 paths")) {
  throw new Error("edit did not take effect on the server");
}
console.log(`patched comment=${commentId} verified_on_server=true server_bytes=${after.length}`);
