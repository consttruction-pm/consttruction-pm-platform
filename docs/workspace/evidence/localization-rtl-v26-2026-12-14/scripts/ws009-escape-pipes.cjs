const fs = require("fs");
const M = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
let src = fs.readFileSync(M, "utf8");
const before = src;
const subs = [
  ["`(margin|padding)-(left|right)`", "`(margin\\|padding)-(left\\|right)`"],
  ["`border-(start|end)-`", "`border-(start\\|end)-`"],
];
for (const [a, b] of subs) {
  const n = src.split(a).length - 1;
  if (n !== 1) throw new Error("anchor count " + n + " for " + a);
  src = src.replace(a, b);
}
if (src === before) throw new Error("nothing changed");
fs.writeFileSync(M, src, "utf8");
const lines = src.split("\n");
const i = lines.findIndex((l) => l.includes("WS-009 (RTL/LTR across windows"));
console.log("line", i + 1, "pipes", (lines[i].match(/\|/g) || []).length, "unescaped", (lines[i].match(/(?<!\\)\|/g) || []).length);
