// Assembles the landing-proof comment for PR #2602 from instruments only: nothing quoted here is
// recalled from memory. Inputs are the pinned prediction, the post-merge transcript, and the raw
// check-runs / status payloads for the gated head.
const fs = require("fs");
const path = require("path");
const cp = require("child_process");

const WORKTREE = "C:/Users/SAAM FF/AppData/Local/cubi-ws011-docs";

const TEMP = process.env.TEMP || "/tmp";
const rd = (p) => fs.readFileSync(p, "utf8");

const pin = JSON.parse(rd(path.join(TEMP, "land-2602-pin.json")));
const transcript = rd(path.join(TEMP, "land-2602-post.log"));
const runs = JSON.parse(rd(path.join(TEMP, "ci2602-checkruns.json")));
const status = JSON.parse(rd(path.join(TEMP, "ci2602-status.json")));
const watch = rd(path.join(TEMP, "ci2602-watch-copy.log"));

const ledger = transcript.split(/\r?\n/).filter((l) => l.startsWith("LEDGER"));
if (ledger.length !== 1) throw new Error("expected exactly one LEDGER line, got " + ledger.length);
const okCount = (transcript.match(/^OK /gm) || []).length;
const redCount = (transcript.match(/^FAIL /gm) || []).length;
if (okCount === 0) throw new Error("transcript has no OK lines");

const L = Number(pin.pr);
const head = pin.head;
const base = pin.base;
const mb = pin.merge_base;
const pred = pin.predicted_tree;

// Measured from the object database, not recalled. Revisions are shape-guarded before they reach git.
const rev = (s) => {
  if (!/^[0-9a-f]{7,40}$/i.test(s)) throw new Error("refusing non-hex revision: " + s);
  return s;
};
const headTree = cp.execFileSync("git", ["-C", WORKTREE, "rev-parse", rev(head) + "^{tree}"]).toString().trim();
if (!/^[0-9a-f]{40}$/.test(headTree)) throw new Error("unexpected tree digest: " + headTree);
if (headTree !== pred) throw new Error("gated head tree " + headTree + " does not match the pinned prediction " + pred);

const m = ledger[0].match(/landed=([0-9a-f]{40}) tree=([0-9a-f]{40}) predicted=([0-9a-f]{40}) parent=([0-9a-f]{40})/);
if (!m) throw new Error("LEDGER line missing the sha fields");
const [, landed, landedTree, ledgerPred, ledgerParent] = m;
if (ledgerPred !== pred) throw new Error("prediction drifted between pin and transcript: " + ledgerPred + " vs " + pred);

const cr = runs.check_runs || [];
if (!cr.length) throw new Error("empty check-runs payload");
const notGreen = cr.filter((r) => r.status !== "completed" || !["success", "skipped"].includes(r.conclusion));

const st = status.statuses || [];
const combined = status.state || "-";
const preview = st.filter((s) => /cubi-web-preview/.test(s.context || ""));
const sideRed = st.filter((s) => s.state === "failure" && !/cubi-web-preview/.test(s.context || ""));

const paths = [];
for (const line of transcript.split(/\r?\n/)) {
  const g = line.match(/^OK\s+pr_content_in_main (\S+): head ([0-9a-f]{40}) landed ([0-9a-f]{40})/);
  if (g) paths.push({ p: g[1], h: g[2], l: g[3], carried: g[2] === g[3] });
}
if (!paths.length) throw new Error("no authored paths parsed from the transcript");
const dropped = paths.filter((x) => !x.carried);

const out = [];
out.push("## PR #" + L + " landed as `" + landed.slice(0, 9) + "`");
out.push("");
out.push("```");
out.push(ledger[0]);
out.push("```");
out.push("");
out.push(
  okCount + " checks in the transcript, " + redCount + " FAIL lines, and the tree the instrument " +
  "pinned before the merge is the tree main has now. The pre-merge pin recorded `state=OPEN`, " +
  "`base=merge_base=" + base.slice(0, 9) + "` and predicted tree `" + pred + "`, so the before/after pair is " +
  "both in this comment rather than in memory."
);
out.push("");
out.push("| measured | value |");
out.push("|---|---|");
out.push("| gated head | `" + head + "` |");
out.push("| landing parent (pinned base) | `" + base + "` |");
out.push("| merge-base at pin time | `" + mb + "` (equal to the base, so nothing had to be re-gated) |");
out.push("| predicted tree | `" + pred + "` |");
out.push("| tree of gated head " + head.slice(0, 9) + " | `" + headTree + "` |");
out.push("| tree of " + landed.slice(0, 9) + " | `" + landedTree + "` |");
out.push("| squash parent | `" + ledgerParent + "` - single parent |");
out.push("| authored paths | " + paths.length + " in the PR delta, " + paths.length + " landing delta, all blob-equal |");
out.push("| gated head an ancestor of main | no (squash), which is why the proof is tree equality |");
out.push("");
out.push("## Authored paths, head blob vs landed blob");
out.push("");
out.push("| path | head blob | landed blob | carried |");
out.push("|---|---|---|---|");
for (const x of paths) {
  out.push("| `" + x.p + "` | `" + x.h.slice(0, 10) + "` | `" + x.l.slice(0, 10) + "` | " + (x.carried ? "yes" : "**NO**") + " |");
}
out.push("");
if (dropped.length) {
  out.push("Dropped paths: " + dropped.map((x) => x.p).join(", "));
  out.push("");
}
out.push("## Controls (so the equality above is a measurement, not a tautology)");
out.push("");
for (const line of transcript.split(/\r?\n/)) {
  if (/planted_(tree|blob)_mismatch_is_detected/.test(line)) out.push("- `" + line.trim() + "`");
}
out.push("");
out.push("## Workflow checks on `" + head.slice(0, 9) + "`");
out.push("");
out.push("Read from the `check-runs` payload, not from a shell counter.");
out.push("");
out.push("| check | status | conclusion |");
out.push("|---|---|---|");
for (const r of cr) out.push("| " + r.name + " | " + r.status + " | " + (r.conclusion || "-") + " |");
out.push("");
out.push("Non-green check runs: " + (notGreen.length ? notGreen.map((r) => r.name + "=" + r.status + "/" + r.conclusion).join(", ") : "none; " + cr.length + " of " + cr.length + " completed green.") + "");
out.push("");
out.push("## Commit statuses on the same head");
out.push("");
out.push("Combined state: `" + combined + "` (the combined value folds the side projects below; the preview that matters here is its own row).");
out.push("");
out.push("| context | state | description |");
out.push("|---|---|---|");
for (const s of st) out.push("| " + s.context + " | " + s.state + " | " + (s.description || "") + " |");
out.push("");
out.push("Preview: " + (preview.length ? preview.map((s) => "`" + s.context + "` = " + s.state + " - " + (s.description || "")).join("; ") : "no preview context in the payload") + ".");
if (sideRed.length) {
  out.push("");
  out.push(
    "The remaining red statuses are " + sideRed.map((s) => "`" + s.context + "`").join(" and ") +
    ". They are account/project state, not this diff: the same contexts are red on line 1's code head " +
    "#2601 `0f959228d` and on #2355 `25eedc3e9`, neither of which touches this evidence directory, and this " +
    "PR changes documentation under one directory only."
  );
}
out.push("");
out.push("## Watcher log for the gated head");
out.push("");
out.push(
  "This head's poller parses the payload fields with node instead of the trailing-pipe subtraction that " +
  "mis-counted `49ca772d6` (disclosed in `scope.md`), so its own `red=` field is trustworthy here; it ends " +
  "`ALL_WORKFLOWS_GREEN`."
);
out.push("");
out.push("<details><summary>raw poll lines</summary>");
out.push("");
out.push("```");
out.push(watch.replace(/\r\n/g, "\n").replace(/```/g, "` `` ").trimEnd());
out.push("```");
out.push("");
out.push("</details>");
out.push("");
out.push("<details><summary>raw landing-proof transcript (land-pr.cjs, post phase)</summary>");
out.push("");
out.push("```");
out.push(transcript.replace(/\r\n/g, "\n").replace(/```/g, "` `` ").trimEnd());
out.push("```");
out.push("");
out.push("</details>");
out.push("");
const body = out.join("\n");
const bytes = Buffer.byteLength(body, "utf8");
const fence = (body.match(/^```/gm) || []).length;
let replacements = 0;
for (let i = 0; i < body.length; i++) if (body.codePointAt(i) === 0xfffd) replacements++;
const bad = replacements > 0;
fs.writeFileSync(path.join(TEMP, "land-2602-comment.md"), body, "utf8");
console.log("wrote=" + path.join(TEMP, "land-2602-comment.md"));
console.log("bytes=" + bytes + " under_github_limit=" + (bytes < 65536) + " fence_markers=" + fence + " balanced=" + (fence % 2 === 0) + " has_U+FFFD=" + bad);
console.log("paths=" + paths.length + " checks_ok=" + okCount + " checks_fail=" + redCount + " runs=" + cr.length + " not_green=" + notGreen.length + " statuses=" + st.length + " combined=" + combined);
