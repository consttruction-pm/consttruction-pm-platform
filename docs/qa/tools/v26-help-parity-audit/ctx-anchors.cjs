// Scratch locator: maps a Help phrase in pages.txt to its chapter-relative printed page.
const fs = require("fs");
const lines = fs.readFileSync("docs/reference/help/engineering-v26/pages.txt", "utf8").split(/\r?\n/);
const re = /Page\s+(\d+)\s+of\s+(\d+)/;
function ctx(ln) {
  for (let i = ln; i < Math.min(ln + 500, lines.length); i += 1) {
    const m = re.exec(lines[i]);
    if (m) {
      const after = [];
      for (let j = i + 1; j < i + 7 && j < lines.length; j += 1) { const t = lines[j].trim(); if (t) after.push(t); }
      return "printed p." + m[1] + " | " + after.slice(0, 2).join(" / ").slice(0, 64);
    }
  }
  return "?";
}
const phrases = [
  "right-click on an activity to access a shortcut menu",
  "shortcut menu that includes most",
  "Range Copy",
  "Create Reflection context menu",
  "white space in any window",
  "bottom layout of the active window",
  "Customize Resource Columns",
  "right-click anywhere in the toolbar area",
  "icon you want to customize",
  "command right-click menu",
  "Gantt Chart and select Timescale",
  "right-click on the report",
  "EPS hierarchy and choose Expand",
  "choosing Group and",
  "then choose Customize Expense Columns",
  "Customize Steps",
  "right-click anywhere in the Predecessors tab",
  "right-click anywhere in the Successors tab",
  "Role column is not displayed",
  "Resources by Role",
  "Assign Resources",
  "Bar Styles",
  "Delete Activity",
  "insert activity",
];
for (const p of phrases) {
  let found = 0;
  for (let i = 0; i < lines.length; i += 1) {
    if (lines[i].includes(p)) { found += 1; console.log("[" + p.slice(0, 34) + "] line " + (i + 1) + " -> " + ctx(i)); if (found >= 2) break; }
  }
  if (!found) console.log("[" + p.slice(0, 34) + "] NOT FOUND");
}
