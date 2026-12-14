// Verifies the two clip figures quoted in the witness docstring against run 33's own record.
const fs = require("fs");
const path = require("path");
const ED = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/evidence/localization-rtl-v26-2026-12-14";
const j = JSON.parse(fs.readFileSync(path.join(ED, "witness-report-run33.json"), "utf8"));
const shots = j.shots || [];
function dim(o) {
  if (!o) return "-";
  if (o.width && o.height) return Math.round(o.width) + "x" + Math.round(o.height);
  return "-";
}
console.log("shot count:", shots.length);
for (const s of shots) {
  const tier = s.tier || s.mode || s.kind || s.basis || "?";
  console.log(
    String(s.name || s.file || "?").padEnd(26) +
      " tier=" + String(tier).padEnd(17) +
      " box=" + dim(s.box) + " target=" + dim(s.target || s.rect) +
      " keys=" + Object.keys(s).join(",")
  );
  break;
}
console.log("---- all shots, compact ----");
for (const s of shots) {
  console.log((s.name || s.file || "?") + " | " + JSON.stringify(s).slice(0, 220));
}
