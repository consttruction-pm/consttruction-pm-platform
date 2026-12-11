// Run from the repository root: node docs/workspace/evidence/util-002c-remote-exchange-2026-12-11/tools-citation-audit.mjs
// Third citation pass, regenerated. The needle list is derived from the shipped sources instead of
// typed by hand: every "p.N: "span"" the code carries is looked up on printed page N of Help v26 Ch.13,
// with "..." treated as an elision the corpus may fill. Then the invented wordings the tests pin as
// non-Help are re-checked, and the two fabricated attributions this pass replaced are shown absent.
import { readFileSync, writeFileSync } from "node:fs";

const REPO = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const EVIDENCE = `${REPO}/docs/workspace/evidence/util-002c-remote-exchange-2026-12-11/citation-audit.txt`;
const corpus = readFileSync(`${REPO}/docs/reference/help/engineering-v26/pages.txt`, "utf8");
const chunks = corpus.split("\f");
const norm = (s) => s.replace(/\s+/g, " ").trim();
// Ch.13 occupies printed p.1..18; the printed number comes from the chunk's own footer, re-derived here.
const CHAPTER_START = 503;
const footerPage = (chunk) => {
  const footers = chunk.match(/Page\s+(\d+)\s+of\s+(\d+)/g) ?? [];
  return footers.length ? Number(footers[footers.length - 1].match(/(\d+)\s+of/)[1]) : null;
};
const pages = chunks.map(footerPage);
const chapterPages = [];
for (let i = CHAPTER_START; i < CHAPTER_START + 18; i += 1) chapterPages.push(pages[i]);

const SOURCES = [
  "apps/web/src/workspace-remote-exchange.ts",
  "apps/web/src/remote-exchange-api.ts",
  "apps/web/e2e/remote-exchange-v26.mjs",
  "src/construction_pm/p6_remote_exchange.py",
  "src/construction_pm/http/project_remote_exchange_routes.py",
  "tests/test_p6_remote_exchange.py",
  "tests/test_remote_exchange_routes.py",
  "apps/web/src/workspace-remote-exchange.test.ts",
];

// Comment banners and docstring indents are line noise inside a wrapped quote; strip them per line and
// join, so a sentence split across three lines is one needle again.
const flatten = (src) =>
  norm(
    src
      .split(/\r?\n/)
      .map((line) => line.replace(/^\s*(?:\/\*+|\*+|#+|\/\/+)\s*:?\s?/, ""))
      .join(" ")
      .replace(/"""|'''/g, '"'),
  );

const derived = [];
for (const rel of SOURCES) {
  const flat = flatten(readFileSync(`${REPO}/${rel}`, "utf8"));
  for (const m of flat.matchAll(/p\.(\d+): ?"([^"]{12,})"/g)) {
    derived.push({ rel, printed: Number(m[1]), span: m[2].trim() });
  }
}

// "..." is the code eliding Help's own clause, so every fragment must appear, in order, on the page.
function locate(span) {
  const frags = norm(span).split(/\.\.\.|…/).map(norm).filter(Boolean);
  const hits = [];
  for (let i = 0; i < chunks.length; i += 1) {
    const hay = norm(chunks[i]);
    let at = 0;
    let ok = true;
    for (const frag of frags) {
      const found = hay.indexOf(frag, at);
      if (found < 0) {
        ok = false;
        break;
      }
      at = found + frag.length;
    }
    if (!ok) continue;
    hits.push(i >= CHAPTER_START && i < CHAPTER_START + 18
      ? `p.${pages[i] ?? "NO-FOOTER"}/18`
      : `p.outside-ch13(chunk ${i})`);
  }
  return hits;
}

const lines = [];
lines.push("# Third pass, regenerated after the currency leg. Derived from the shipped sources, not typed:");
lines.push(`# every 'p.N: "span"' the code carries (flattened across wrapped lines, "..." read as an elision)`);
lines.push(`# is looked up on printed page N. Chapter window: chunks ${CHAPTER_START}..${CHAPTER_START + 17}`);
lines.push(`# carry printed pages ${chapterPages.join(",") ?? "NONE"}; a null there means the rule is wrong.`);
let mismatched = 0;
for (const { rel, printed, span } of derived) {
  const hits = locate(span);
  const named = `p.${printed}/18`;
  const onNamedPage = hits.includes(named);
  if (!onNamedPage) mismatched += 1;
  lines.push(
    `${onNamedPage ? "OK     " : "WRONG  "}  ${named.padEnd(9)} seen ${hits.length ? [...new Set(hits)].join(", ") : "NOWHERE"}  ${rel}  ${JSON.stringify(span.length > 110 ? `${span.slice(0, 110)}...` : span)}`,
  );
}

// Sentences the currency leg quotes or the earlier passes flagged, checked as whole Help sentences.
const explicit = [
  [1, "While you have projects checked out, other users will be able to open the projects in the EPPM database but will not be able to modify them."],
  [3, "The Delete field applies only to relationships to external projects, thresholds, activities, activity relationships, and activity resource assignments."],
  [3, "Global data types are not affected by this setting."],
  [4, "Existing global data which is used in the project is not updated when you check in a project."],
  [3, "Changing the status of a project to Checked Out or Checked In, in the General tab, does not export project information or import updated project information."],
  [2, "Optionally, for each project you selected to export, click Select.. in the Baselines to Export column, then select which baselines to export with the project."],
  [4, "Optionally select the baselines to import with the checked in projects and click Next."],
  [2, "To check out a project, it must be open."],
  [4, "Enter the Login name and Password for the local database."],
  [3, "If you are connected to a P6 EPPM database, select the currency for the projects in the Currency Type dialog box."],
  [2, "Select Check out to XML."],
  [3, "Double click the Import Action field to select how the project data is checked in."],
];
lines.push("# Whole-sentence check for the prose the currency leg carries, plus the baselines step the earlier");
lines.push("# pass cited in a wording the corpus does not use. First number is the printed page the code names.");
let missing = 0;
for (const [printed, span] of explicit) {
  const hits = locate(span);
  const named = `p.${printed}/18`;
  if (!hits.includes(named)) missing += 1;
  lines.push(`${hits.includes(named) ? "FOUND  " : "MISSING"}  ${named.padEnd(9)} seen ${hits.length ? [...new Set(hits)].join(", ") : "NOWHERE"}  ${JSON.stringify(span)}`);
}

// Wordings this unit used to carry that appear nowhere in Help. Each must be absent from the corpus.
const invented = [
  "choose the currency to convert to",
  "does not exchange any data",
  "readable but not modifiable",
  "Its bytes are posted verbatim",
  "The Delete checkbox applies only",
  "Name the database you are checking in from",
];
for (const span of invented) {
  const hits = locate(span);
  lines.push(`${hits.length ? "STILL-PRESENT" : "ABSENT     "}  p.-  ${JSON.stringify(span)}`);
}
// Two attributions this unit carried that were not Help's casing or not Help at all. They are checked
// against the shipped module, not the corpus: Help does contain the sentence in its own casing.
const client = readFileSync(`${REPO}/apps/web/src/workspace-remote-exchange.ts`, "utf8");
for (const bad of [
  'p.3: double click the Import Action field',
  'p.2: this wizard checks out to the destination',
]) {
  lines.push(`${client.includes(bad) ? "STILL-IN-CODE" : "REMOVED    "}  module  ${JSON.stringify(bad)}`);
}
lines.push(
  `# ${derived.length - mismatched}/${derived.length} derived citations name a page that carries the span; ` +
    `${explicit.length - missing}/${explicit.length} whole sentences confirmed on the page the code cites.`,
);

// Drop the earlier hand-typed third pass (it cited a baselines sentence the corpus does not contain)
// and write the regenerated one in its place.
const kept = readFileSync(EVIDENCE, "utf8").split(/\r?\n/);
const cut = kept.findIndex((l) => l.startsWith("# Third pass"));
writeFileSync(EVIDENCE, `${kept.slice(0, cut < 0 ? kept.length : cut).join("\n")}${lines.join("\n")}\n`, "utf8");
console.log(lines.join("\n"));
