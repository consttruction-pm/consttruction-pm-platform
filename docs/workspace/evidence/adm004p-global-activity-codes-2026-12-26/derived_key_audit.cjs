// Which keys does the harness read off each derived object, and does the object publish them?
// Run 51877846260 died on SERVER_CONSTANTS.globalScopeKind while the derivation returned `scopeKind`:
// `undefined === "GLOBAL"` reddens the walk for a typo and says nothing about the product, so every
// derived name has to be checked against its source before the next dispatch.
const fs = require("fs");
const path = "D:/CUBI/Documents/GitHub/cubi-line1-pub001/apps/web/e2e/adm004p-global-activity-codes-v26.mjs";
const src = fs.readFileSync(path, "utf8");
const objects = ["SERVER_CONSTANTS", "RAIL_FIRST_RUN", "WINDOW_WORDS"];
for (const obj of objects) {
  const used = new Set();
  const re = new RegExp("\\b" + obj + "\\.([A-Za-z_][A-Za-z0-9_]*)", "g");
  let m;
  while ((m = re.exec(src))) used.add(m[1]);
  // What the IIFE returns, read out of the same file.
  const start = src.indexOf("const " + obj + " = (() => {");
  const end = src.indexOf("})();", start);
  const body = start < 0 || end < 0 ? "" : src.slice(start, end);
  const keys = new Set();
  for (const k of used) if (new RegExp("[{,]\\s*" + k + "\\s*:|\\." + k + "\\s*=|return\\s*\\{[^}]*\\b" + k + "\\b").test(body)) keys.add(k);
  // Also catch shorthand and Object.assign style names.
  const returned = /return\s*\{([^}]*)\}/s.exec(body);
  const listed = returned ? returned[1].split(",").map((part) => part.split(":")[0].trim()).filter(Boolean) : [];
  console.log(obj, "used:", [...used].sort().join(", "));
  console.log("   returned literal:", listed.join(", ") || "(no plain return object)");
  const missing = [...used].filter((k) => !listed.includes(k) && !keys.has(k));
  console.log("   SUSPECT:", missing.join(", ") || "none");
}
