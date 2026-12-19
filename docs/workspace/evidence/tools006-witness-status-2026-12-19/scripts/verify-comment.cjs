const fs = require("node:fs");
const T = process.env.TEMP || "/tmp";
const s = fs.readFileSync(`${T}/land-2600-comment-final.md`, "utf8");
let fffd = 0;
for (let i = 0; i < s.length; i++) if (s.codePointAt(i) === 0xfffd) fffd++;
const fences = (s.match(/```/g) || []).length;
console.log("bytes=" + Buffer.byteLength(s) + " lines=" + s.split("\n").length);
console.log("h2_sections=" + (s.match(/^## /gm) || []).length + " fence_markers=" + fences + " fences_even=" + fences % 2 === 0);
console.log("fences_even=" + (fences % 2 === 0));
console.log("U+FFFD=" + fffd);
for (const probe of [
  "0d38616371342322ff495fbbd4e36b4b0d90a22c",
  "49ca772d64fe36cbe9965fb02a1b62057219cf5b",
  "eba7f9cbcd157f2480aa9dd295ff09919991a4d0",
  "LEDGER GREEN pr=2600 checks=88 red=0",
  "WITNESS_ACCEPTABLE",
  "50542556982",
  "50542563934",
  "Deployment has completed",
  "docs2600-head3-ci-watch.log",
]) {
  console.log((s.includes(probe) ? "present  " : "MISSING  ") + probe);
}
