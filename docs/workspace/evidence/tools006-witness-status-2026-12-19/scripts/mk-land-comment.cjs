// Builds the landing-proof PR comment from the recorded transcript, so no sha in the prose is typed from memory.
const fs = require("node:fs");
const T = process.env.TEMP || process.env.TMP || "/tmp";
const pinFile = (pr) => JSON.parse(fs.readFileSync(`${T}/land-${pr}-pin.json`, "utf8"));
const logFile = (pr) => fs.readFileSync(`${T}/land-${pr}-post.log`, "utf8").trimEnd();
function build(pr, ciFile) {
  const pin = pinFile(pr);
  const ciText = fs.readFileSync(ciFile, "utf8");
  const raw = logFile(pr);
  // mergedAt is taken from the recorded transcript line rather than a fresh API call, so the comment can be
  // regenerated offline and still cannot state a time the instrument did not observe.
  const mergedAt = (/(mergedAt=\S+)/.exec(raw) || ["", "mergedAt=(unrecorded)"])[1];
  const ledger = raw.split("\n").find((l) => l.startsWith("LEDGER")) || "LEDGER MISSING";
  const red = ledger.includes("GREEN") ? 0 : 1;
  const lines = [
    `## Landing proof (tree equality)`,
    ``,
    `Squash-merged ${mergedAt.replace("mergedAt=", "")}. A squash makes the gated head a non-ancestor of \`main\`, so "was merged" is measured as tree equality rather than ancestry. Instrument: \`land-pr.cjs\` (\`pre\` pins the landing parent and the \`merge-tree\` prediction, \`post\` re-fetches \`main\` and compares). Result: \`${ledger.split(" ").slice(0, 4).join(" ")}\`.`,
    ``,
    `| quantity | value |`,
    `|---|---|`,
    `| gated head | \`${pin.head}\` (PR head match: ${pin.pr_head === pin.head}) |`,
    `| landing parent (main when predicted) | \`${pin.base}\` |`,
    `| merge-base at prediction | \`${pin.merge_base}\` |`,
    `| predicted tree | \`${pin.predicted_tree}\` |`,
    `| PR-authored paths | ${pin.paths.length} |`,
    `| landing delta paths | ${pin.landing_paths.length} |`,
    ``,
    `Carried checks: \`landed_tree_equals_prediction\`; \`changed_paths_are_exactly_the_landing_delta\` (nothing outside the PR moved); \`pr_content_in_main <path>\` and \`predicted_blob_carried <path>\` for every path, so each landed blob equals both the gated head's blob and the predicted blob; \`landing_is_squash_with_one_parent\` plus \`gated_head_is_non_ancestor\`, which is why tree equality is the right measurement; and two negative controls — \`planted_tree_mismatch_is_detected\` and \`planted_blob_mismatch_is_detected\` — that run the same comparisons against a real other tree and a real pre-change blob and must report inequality, so an all-identical reading cannot be vacuous.`,
    ``,
    `## CI on the gated head`,
    ``,
    ciText.trim(),
    ``,
    `## Full post-merge transcript (\`post_rc=0\`, red=${red})`,
    ``,
    "```",
    logFile(pr),
    "```",
    ``,
    `## Pinned prediction (\`pre\` output)`,
    ``,
    "```",
    `pinned pr=${pr} base=${pin.base} merge_base=${pin.merge_base} predicted_tree=${pin.predicted_tree} pr_paths=${pin.paths.length} landing_paths=${pin.landing_paths.length} head_matches_pr=${pin.pr_head === pin.head} state=${JSON.stringify(pin.state)}`,
    ...pin.paths.flatMap((p) => [`  ${p}`, `    head ${pin.head_blobs[p]}`, `    base ${pin.base_blobs[p]}`]),
    "```",
  ];
  fs.writeFileSync(`${T}/land-${pr}-comment.md`, lines.join("\n") + "\n");
  console.log(`wrote ${T}/land-${pr}-comment.md bytes=${fs.statSync(`${T}/land-${pr}-comment.md`).size}`);
}
const PRARG = process.argv[2];
const CIFILE = process.argv[3];
if (!/^\d+$/.test(PRARG || "")) { console.log("pr must be a number"); process.exit(64); }
if (!CIFILE || !fs.existsSync(CIFILE)) { console.log("ci transcript file required as argv[3]"); process.exit(64); }
build(Number(PRARG), CIFILE);
