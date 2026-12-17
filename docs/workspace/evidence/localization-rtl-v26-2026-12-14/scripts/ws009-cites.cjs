// Print the real line at every cited source position in the evidence README, on the landing head.
const fs = require("fs");
const { execFileSync } = require("child_process");
const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const cites = [
  ["apps/web/src/workspace-localization.ts", 16],
  ["apps/web/src/workspace-localization.ts", 25],
  ["apps/web/src/workspace-view.ts", 6286],
  ["apps/web/src/workspace-presentation-css.test.ts", 93],
  ["apps/web/src/workspace-permissions.ts", 25],
  ["apps/web/src/workspace-permissions.ts", 28],
  ["apps/web/styles.css", 6257],
  ["apps/web/styles.css", 6278],
  ["apps/web/styles.css", 3815],
  ["apps/web/styles.css", 11128],
  ["apps/web/styles.css", 3753],
  ["apps/web/styles.css", 3754],
  ["apps/web/styles.css", 3772],
  ["src/construction_pm/preview/server.py", 922],
  ["src/construction_pm/preview/server.py", 958],
  ["apps/web/src/main.ts", 5782],
];
for (const [f, n] of cites) {
  const abs = ROOT + "/" + f;
  if (!fs.existsSync(abs)) {
    console.log("MISSING FILE", f);
    continue;
  }
  const lines = fs.readFileSync(abs, "utf8").split(/\r?\n/);
  const t = (lines[n - 1] || "").trim();
  console.log((f + ":" + n).padEnd(52), t.slice(0, 110) || "(empty)");
}
console.log("=== witness file positions ===");
const w = fs.readFileSync(ROOT + "/apps/web/e2e/localization-rtl-v26.mjs", "utf8").split(/\r?\n/);
for (const n of [608, 609, 1103, 151]) console.log(("localization-rtl-v26.mjs:" + n).padEnd(52), (w[n - 1] || "").trim().slice(0, 110));
console.log("=== working tree vs HEAD (tracked) ===");
console.log(execFileSync("git", ["status", "--porcelain"], { cwd: ROOT, encoding: "utf8" }).trim() || "clean");
