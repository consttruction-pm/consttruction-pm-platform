// UTIL-002d evidence tool. Run from the repository root:
//   node docs/workspace/evidence/edit-find-v26-2026-12-11/tools-verify-summary-quotes.cjs \
//     docs/reference/help/engineering-v26/pages.txt \
//     docs/workspace/evidence/edit-find-v26-2026-12-11/summary-quotes-check.txt
//
// Every Help clause this unit quotes must be found on the page whose OWN footer names it. A page is the
// run of lines up to and including the next "Page N of M" footer, so a chunk that spans two printed
// pages cannot mis-attribute a Find row to the wrong one. The corpus is one of six files named
// pages.txt in this repository, which is why the path is an argument and never a default.
const fs = require("fs");

const corpusPath = process.argv[2];
const outPath = process.argv[3];
if (!corpusPath || !outPath) {
  console.error("usage: tools-verify-summary-quotes.cjs <pages.txt> <out.txt>");
  process.exit(2);
}

const raw = fs.readFileSync(corpusPath, "utf8");
const lines = raw.split("\n");
const pages = new Map();
let current = [];
for (const line of lines) {
  current.push(line);
  const found = line.match(/Page\s+(\d+)\s+of\s+(\d+)/);
  if (found) {
    pages.set(`${found[1]} of ${found[2]}`, current.join("\n").replace(/\s+/g, " ").trim());
    current = [];
  }
}

// Clause -> the printed page this unit cites for it. Line-anchored citations live in
// apps/web/src/workspace-find.test.ts; this table covers the prose of summary.md.
const wants = [
  ["Find opens the dialog", "30 of 93", "Opens the Find dialog box."],
  ["Find scope sentence", "30 of 93", "In this dialog box, you can search for a value you specify in the active window"],
  ["Find window column", "30 of 93", "All Find Toolbar"],
  ["Find Next sentence", "30 of 93", "Finds the next occurrence"],
  ["Find Next criteria clause", "30 of 93", "of the search criteria you previously entered in the Find dialog box"],
  ["multi-view Tip", "30 of 93", "you must select an object in the area of the window in which you want to conduct the search"],
  ["Replace sentence", "30 of 93", "Replaces text found in"],
  ["Replace clause", "30 of 93", "search results with new text you specify"],
  ["hot-key Find row", "63 of 93", "Opens the Find dialog box. Ctrl+F Edit > Find"],
  ["hot-key Find Next row", "63 of 93", "Finds the next occurrence F3 Edit > Find Next of the search criteria you previously entered in the Find dialog box"],
  ["hot-key Replace row", "63 of 93", "Replaces text found in Ctrl+R Edit > Replace"],
  ["Edit-menu Find chord", "14 of 93", "Alt-E, F Find"],
  ["Edit-menu Find Next chord", "14 of 93", "Alt-E, N Find Next"],
  ["Reflection Differences find pair", "113 of 187", "operations: copy, select all, find, find next, print preview. expand all, and collapse all."],
];

const results = [];
let failures = 0;
for (const [label, page, clause] of wants) {
  const text = pages.get(page) ?? "";
  const ok = text.includes(clause.replace(/\s+/g, " "));
  if (!ok) failures += 1;
  results.push(`${ok ? "OK  " : "MISS"}  p.${page}  ${label}  "${clause}"`);
}

// The claim the whole unit rests on: Help never calls this a global search.
const globalSearch = (raw.match(/global search/giu) ?? []).length;
results.push(`${globalSearch === 0 ? "OK  " : "MISS"}  "global search" occurrences in the corpus: ${globalSearch}`);
if (globalSearch !== 0) failures += 1;

// And the neighbouring corpora are not interchangeable: the same line number in another pages.txt says
// something else, which is why a citation must be grepped as text, never as a number.
const siblings = ["user-guide-v26", "administration-v26"].map((name) => {
  const path = `docs/reference/help/${name}/pages.txt`;
  if (!fs.existsSync(path)) return `n/a   ${path} absent`;
  const other = fs.readFileSync(path, "utf8").split("\n")[3010] ?? "";
  return `note  ${name} line 3011: "${other.trim().slice(0, 80)}"`;
});
results.push(...siblings);

const report = [
  `corpus: ${corpusPath}`,
  `pages found: ${pages.size}`,
  `clauses checked: ${wants.length + 1}, misses: ${failures}`,
  ...results,
  failures === 0 ? "SUMMARY-QUOTES-OK" : "SUMMARY-QUOTES-FAILED",
].join("\n");
fs.writeFileSync(outPath, `${report}\n`, "utf8");
console.log(report);
process.exit(failures === 0 ? 0 : 1);
