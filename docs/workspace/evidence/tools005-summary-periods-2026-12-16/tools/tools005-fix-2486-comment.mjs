// Fixes the one stale sentence in the landing-proof comment posted on PR #2486: it pointed at #2511, which had to be
// closed when the squash made that branch undiffable, and the records actually shipped through #2512. The
// replacement values come from GitHub's own PR record, and the tool refuses if the old sentence is missing or
// appears more than once, so it cannot silently rewrite the wrong text.
//
// usage: node tools005-fix-2486-comment.mjs <comment-id> [--apply]
import { spawnSync } from "node:child_process";

const SLUG = "consttruction-pm/consttruction-pm-platform";
const [commentId, ...flags] = process.argv.slice(2);
if (!/^\d+$/.test(commentId || "")) throw new Error("need <comment-id>");
const apply = flags.includes("--apply");

const sab = new Int32Array(new SharedArrayBuffer(4));
const gh = (args, tries = 4) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    const r = spawnSync("gh", ["api", ...args], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status === 0) return r.stdout.replace(/\r\n/g, "\n");
    last = r.stderr;
    Atomics.wait(sab, 0, 0, 5000);
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${String(last).split("\n")[0]}`);
};

const rec = JSON.parse(gh([`repos/${SLUG}/pulls/2512`, "--jq", "{state,number,merged,merged_at,head_sha:.head.sha,merge_commit_sha,additions,deletions}"]));
// GitHub reports a squash-merged PR as state="closed" with merged=true; gating on .state=="merged" refuses a landing
// that has actually happened (observed on #2512: state=closed, merged=true, merge_commit_sha=92ad02a03…). The merged
// flag plus merged_at plus the merge commit are what answer "did it land".
if (rec.merged !== true || !rec.merged_at) throw new Error(`PR #2512 is not merged (state=${rec.state}, merged=${rec.merged}, merged_at=${rec.merged_at})`);
const landed = rec.merge_commit_sha;
if (!/^[0-9a-f]{40}$/.test(landed || "")) throw new Error("GitHub reports no merge commit for #2512");

const cur = JSON.parse(gh([`repos/${SLUG}/issues/comments/${commentId}`, "--jq", "{body}"])).body.replace(/\r\n/g, "\n");
const OLD = "The records above ship in #2511 (docs-only, 29 paths under `docs/`), which also scopes";
const hits = cur.split(OLD).length - 1;
if (hits !== 1) throw new Error(`anchor found ${hits} times, need exactly 1 — refusing to edit`);
const NEW =
  `The records above shipped in #${rec.number} (\`docs/tools005-landing-record-v2\`), merged by squash as ` +
  `\`${landed.slice(0, 9)}\` with ${rec.additions} additions and ${rec.deletions} deletions; the first attempt, #2511, ` +
  `had to be closed because a branch cut from the pre-squash tip is not diffable against main. It also scopes`;
const body = cur.replace(OLD, NEW);

console.log(`comment=${commentId} landed=${landed} hits=${hits} body_before=${cur.length} body_after=${body.length} apply=${apply}`);
if (!apply) { console.log("dry run: pass --apply to edit the comment"); process.exit(0); }
gh(["-X", "PATCH", `repos/${SLUG}/issues/comments/${commentId}`, "-f", `body=${body}`]);
const after = JSON.parse(gh([`repos/${SLUG}/issues/comments/${commentId}`, "--jq", "{body}"])).body.replace(/\r\n/g, "\n");
if (!after.includes(landed.slice(0, 9)) || after.includes("#2511 (docs-only, 29 paths")) {
  throw new Error("edit did not take effect on the server");
}
console.log(`patched comment=${commentId} verified_on_server=true`);
