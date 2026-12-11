// Run from the repository root:
//   node docs/workspace/evidence/util-002c-remote-exchange-2026-12-11/tools-verify-summary-quotes.cjs \
//     docs/reference/help/engineering-v26/pages.txt summary-quotes-check.txt
// Verifies each Help clause quoted in summary.md against the page whose OWN footer names it.
// A page is the text up to and including the next "Page N of M" footer line, so a chunk that
// spans two printed pages cannot mis-attribute a row to the wrong one.
const fs = require("fs");
const raw = fs.readFileSync(process.argv[2], "utf8");
const lines = raw.split("\n");
const pages = []; // { key, text }
let current = [];
for (let i = 0; i < lines.length; i++) {
  current.push(lines[i]);
  const m = lines[i].match(/Page\s+(\d+)\s+of\s+(\d+)/);
  if (m) {
    pages.push({ key: `${m[1]} of ${m[2]}`, text: current.join("\n").replace(/\s+/g, " ").trim() });
    current = [];
  }
}
const norm = (s) => s.replace(/\s+/g, " ").trim();
const wants = [
  ["Ch.13 central lease sentence", "1 of 18", "Once a project is checked out, it can no longer be modified until it has been checked in"],
  ["Ch.13 other-users warning", "1 of 18", "While you have projects checked out, other users will be able to open the projects in the EPPM database but will not be able to modify them."],
  ["Ch.13 all-or-nothing import", "1 of 18", "If errors occur during the process of checking in from a local database, no data will be imported."],
  ["File > Check Out step", "2 of 18", "Choose File, Check Out"],
  ["open project requirement", "2 of 18", "To check out a project, it must be open."],
  ["XML destination", "2 of 18", "Select Check out to XML."],
  ["SQLite destination", "2 of 18", "Select Check out to P6 Pro Local Database (SQLite)."],
  ["password confirmation", "2 of 18", "Enter a password in the Enter new password and Confirm new password boxes"],
  ["baselines to export", "2 of 18", "Optionally, for each project you selected to export, click Select.. in the Baselines to Export column"],
  ["Prev/Next on check out", "2 of 18", "To move between different wizard windows, click Prev or Next"],
  ["Import Action window", "3 of 18", "Double click the Import Action field to select how the project data is checked in."],
  ["Currency Type window", "3 of 18", "If you are connected to a P6 EPPM database, select the currency for the projects in the Currency Type dialog box."],
  ["Delete field scope", "3 of 18", "The Delete field applies only to relationships to external projects, thresholds, activities, activity relationships, and activity resource assignments."],
  ["global data excluded", "3 of 18", "Global data types are not affected by this setting."],
  ["blank checkout fields", "3 of 18", "The Checked Out By and Date Checked Out fields are blank when the Check Out Status is Checked In"],
  ["File > Check In step", "4 of 18", "Choose File, Check In"],
  ["local database login", "4 of 18", "Enter the Login name and Password for the local database."],
  ["baselines to import", "4 of 18", "Optionally select the baselines to import with the checked in projects and click Next."],
  ["global data not updated", "4 of 18", "Existing global data which is used in the project is not updated when you check in a project."],
  ["Update Existing rules", "4 of 18", "the check in process uses Update Existing rules at the project level"],
  ["Prev/Next on check in", "4 of 18", "To move between different wizard windows, click Prev or Next"],
  ["Check Out toolbar tip", "28 of 93", "Starts the Check Out"],
  ["Check Out toolbar tip body", "28 of 93", "wizard. Use the Check Out"],
  ["Check In toolbar tip", "27 of 93", "Starts the Check In wizard."],
  ["chord Alt-F, H", "13 of 93", "Alt-F, H"],
  ["chord Alt-F, K", "14 of 93", "Alt-F, K"],
  ["Action toolbar placement", "46 of 93", "Use the Action toolbar to perform actions such as import, export, check in, and check out."],
  ["Check Out menu path", "46 of 93", "Starts the Check Out wizard. Use the"],
  ["Check In menu path", "46 of 93", "Starts the Check In wizard. Use the"],
  ["privilege bullet", "87 of 93", "You must have the Check In/Check Out Projects and Open Projects"],
  ["privilege bullet full", "87 of 93", "You must have the Check In/Check Out Projects and Open Projects Exclusively project privilege to open projects using Exclusive mode."],
];
let ok = 0;
const out = [];
for (const [label, key, needle] of wants) {
  const hit = pages.filter((p) => p.key === key && p.text.includes(norm(needle)));
  if (hit.length) ok += 1;
  const elsewhere = [...new Set(pages.filter((p) => p.text.includes(norm(needle))).map((p) => p.key))].slice(0, 6);
  out.push(`${hit.length ? "FOUND " : "ABSENT"} ${key.padEnd(9)} ${label}: "${needle}"${hit.length ? "" : ` -> other pages carrying it: ${elsewhere.join(", ") || "none"}`}`);
}
out.push(`# ${ok}/${wants.length} summary quotations sit on the page whose own footer names them.`);
fs.writeFileSync(process.argv[3], out.join("\n") + "\n");
console.log(`ok=${ok}/${wants.length}`);
