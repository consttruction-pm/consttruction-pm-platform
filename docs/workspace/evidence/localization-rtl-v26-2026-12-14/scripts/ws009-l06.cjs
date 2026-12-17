// Hunt the pre-growth target boxes for L06/L07 in run 33's observations, plus L11 table widths.
const fs = require("fs");
const path = require("path");
const ED = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/evidence/localization-rtl-v26-2026-12-14";
const j = JSON.parse(fs.readFileSync(path.join(ED, "witness-report-run33.json"), "utf8"));
const raw = JSON.stringify(j);
// any object that mentions 348 and a small height
function walk(o, p) {
  if (o && typeof o === "object") {
    const w = o.width, h = o.height;
    if (typeof w === "number" && typeof h === "number" && Math.round(w) === 348) {
      console.log("348-wide at", p, "->", Math.round(w) + "x" + Math.round(h), "keys:", Object.keys(o).join(","));
    }
    for (const k of Object.keys(o)) walk(o[k], p + "." + k);
  }
}
walk(j, "$");
console.log("---- L11 fit/table figures ----");
for (const s of j.scenarios || []) {
  if (s.id === "L11") console.log(JSON.stringify(s, null, 1).slice(0, 1800));
}
