// Run from the repository root:
//   node docs/workspace/evidence/activity-suspend-resume-v26-2026-12-12/tools-verify-summary-quotes.cjs \
//     docs/reference/help/engineering-v26/pages.txt \
//     docs/workspace/evidence/activity-suspend-resume-v26-2026-12-12/summary-quotes-check.txt
// Verifies every Help clause quoted in summary.md against the page whose OWN footer names it, and every clause
// the unit DERIVED against the whole corpus, so a derived rule can never be presented as a quotation.
// A page is the text up to and including the next "Page N of M" footer line, so a chunk that spans two printed
// pages cannot mis-attribute a rule to the wrong one. Corpus line numbers are printed beside each verdict
// because one pages.txt holds fifteen different page totals; the footer label alone is not a unique address.
const fs = require("fs");
const raw = fs.readFileSync(process.argv[2], "utf8");
const lines = raw.split("\n");
const pages = []; // { key, start, end, text }
let current = [];
let start = 1;
for (let i = 0; i < lines.length; i++) {
  current.push(lines[i]);
  const m = lines[i].match(/Page\s+(\d+)\s+of\s+(\d+)/);
  if (m) {
    pages.push({ key: `${m[1]} of ${m[2]}`, start, end: i + 1, text: current.join("\n").replace(/\s+/g, " ").trim() });
    current = [];
    start = i + 2;
  }
}
const norm = (s) => s.replace(/\s+/g, " ").trim();

// kind "quote": the clause must sit on the named page. kind "derive": the clause must appear NOWHERE in the corpus.
const wants = [
  ["quote", "procedure title", "16 of 61", "Suspend or resume an activity's progress", "15181"],
  ["quote", "Status tab is the surface", "16 of 61", "Indicate this interruption by specifying suspend and resume dates in the Status tab of Activity Details", "15183-15184"],
  ["quote", "the two entries", "16 of 61", "In the Status tab, enter a Suspend date. When the activity resumes, enter a Resume date", "15188"],
  ["quote", "actual start precondition (record)", "16 of 61", "The activity must have an actual start date before you can record a suspend date", "15192"],
  ["quote", "activity-type restriction", "16 of 61", "You can only enter suspend and resume dates on Task Dependent and Resource Dependent activities", "15193-15194"],
  ["quote", "beginning of the day", "16 of 61", "the activity is suspended or resumed at the beginning of the specified day", "15195-15196"],
  ["quote", "nonworktime basis", "16 of 61", "The amount of time an activity's progress is suspended is considered nonworktime based on activity and resource calendar definitions", "15197-15201"],
  ["quote", "no cost spread while suspended", "16 of 61", "Units and costs are not spread during the suspend period", "15200-15201"],
  ["quote", "bar necking tip", "16 of 61", "select the Activity nonwork intervals option to neck bars between suspend and resume dates", "15206-15209"],
  ["quote", "columns tip", "16 of 61", "You can show suspend and resume dates as columns", "15211"],
  ["quote", "Suspend Date field definition", "4 of 68", "Suspend Date The date on which an activity's progress was, or is planned to be, suspended", "10820-10821"],
  ["quote", "actual start precondition (enter)", "4 of 68", "The activity must have an actual start date before you can enter a suspend date", "10821-10822"],
  ["quote", "field-dictionary type restriction", "4 of 68", "You can only enter a suspend date on Task Dependent and Resource Dependent activities", "10825-10827"],
  ["quote", "Resume Date field definition", "4 of 68", "Resume Date The date on which an activity's progress was, or is planned to be, resumed", "10830-10831"],
  ["quote", "resume beginning of day", "4 of 68", "the activity is resumed at the beginning of the specified day", "10831-10832"],
  ["quote", "FAQ question", "45 of 68", "If an activity's progress is planned to be suspended, can I enter or edit values for the activity's assignments in future periods during which progress on the activity will be suspended?", "13069-13071"],
  ["quote", "bucket edit window", "45 of 68", "as long as the suspend time has not been scheduled", "13072-13074"],
  ["quote", "buckets locked after schedule", "45 of 68", "you can no longer enter or edit data in buckets which are scheduled to be suspended", "13075-13077"],
  ["quote", "work pushed to resume date", "45 of 68", "any work that is planned to occur during the suspend time is pushed out to the resume date", "13078-13080"],
  ["quote", "Status tab Suspend field", "64 of 79", "Suspend: Enter the date on which the activity's progress stopped", "42320"],
  ["quote", "Status tab Resume field", "64 of 79", "Resume: Enter the date on which the suspended activity's progress resumed", "42321"],
  ["derive", "resume-after-suspend ordering", null, "The resume date must be later than the suspend date", null],
  ["derive", "suspend-after-actual-start ordering", null, "The suspend date must be later than the actual start date", null],
  ["derive", "resume requires suspend", null, "Enter a suspend date before a resume date", null],
  ["derive", "nonworktime wording for dates", null, "suspended at the beginning of the specified calendar day", null],
];

const out = [];
let quotes = 0, derived = 0, bad = 0;
for (const [kind, label, key, needle, at] of wants) {
  const hit = pages.filter((p) => p.key === key && p.text.includes(norm(needle)));
  const anywhere = pages.filter((p) => p.text.includes(norm(needle)));
  if (kind === "quote") {
    if (hit.length) quotes += 1; else bad += 1;
    out.push(`${hit.length ? "OK  " : "BAD "} quote   ${String(key).padEnd(9)} ${label}: "${needle}"${at ? ` [corpus ${at}]` : ""}${hit.length ? ` [page lines ${hit[0].start}-${hit[0].end}]` : ` -> pages carrying it: ${[...new Set(anywhere.map((p) => p.key))].join(", ") || "none"}`}`);
  } else {
    if (!anywhere.length) derived += 1; else bad += 1;
    out.push(`${!anywhere.length ? "OK  " : "BAD "} derive ${needle ? `"${needle}"` : ""} is not a Help sentence anywhere in the corpus -> recorded as derived${anywhere.length ? `; actually present on ${[...new Set(anywhere.map((p) => p.key))].join(", ")}` : ""} [label: ${label}]`);
  }
}
out.push(`# ${quotes}/${wants.filter((w) => w[0] === "quote").length} quoted clauses sit on the page whose own footer names them;`);
out.push(`# ${derived}/${wants.filter((w) => w[0] === "derive").length} rules are confirmed absent from the corpus and are therefore documented as derived, not quoted.`);
out.push(`# Unverified: ${bad}`);
out.push(bad === 0 ? "SUMMARY-QUOTES-OK" : "SUMMARY-QUOTES-RED");
fs.writeFileSync(process.argv[3], out.join("\n") + "\n");
console.log(out.join("\n"));
