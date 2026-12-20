// Assembles the PR #2600 landing comment: instrument output + addendum + the raw watcher transcript
// folded in a <details> block, so the local artifacts exist on GitHub rather than only on this host.
const fs = require("node:fs");
const T = process.env.TEMP || "/tmp";
const head = fs.readFileSync(`${T}/land-2600-comment.md`, "utf8").trimEnd();
const add = fs.readFileSync(`${T}/land-2600-addendum.md`, "utf8").trimEnd();
const watch = fs.readFileSync(`${T}/docs2600-head3-ci-watch.log`, "utf8").replace(/\r\n/g, "\n").trimEnd();
const fence = "```";
const out = [
  head,
  "",
  add,
  "",
  "## Raw watcher transcript for this head (unmodified, including the mis-counting field noted above)",
  "",
  "<details><summary>docs2600-head3-ci-watch.log, " + watch.split("\n").length + " lines</summary>",
  "",
  fence,
  watch,
  fence,
  "",
  "</details>",
  "",
].join("\n");
fs.writeFileSync(`${T}/land-2600-comment-final.md`, out);
console.log(`bytes=${Buffer.byteLength(out)} lines=${out.split("\n").length} watch_lines=${watch.split("\n").length}`);
console.log(`under_github_limit=${Buffer.byteLength(out) < 65536}`);
