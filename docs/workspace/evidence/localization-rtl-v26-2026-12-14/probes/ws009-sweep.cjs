// Fresh md5 sweep over every archived image set in this evidence directory.
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const ED = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/evidence/localization-rtl-v26-2026-12-14";
const dirs = fs.readdirSync(ED).filter((d) => /^run\d/.test(d) && fs.statSync(path.join(ED, d)).isDirectory());
for (const d of dirs.sort()) {
  const files = fs.readdirSync(path.join(ED, d)).filter((f) => f.endsWith(".png"));
  const byHash = new Map();
  for (const f of files) {
    const h = crypto.createHash("md5").update(fs.readFileSync(path.join(ED, d, f))).digest("hex");
    if (!byHash.has(h)) byHash.set(h, []);
    byHash.get(h).push(f.replace(/\.png$/, ""));
  }
  const groups = [...byHash.entries()].filter(([, v]) => v.length > 1).map(([h, v]) => v.join(" == ") + " (" + h + ")");
  // does the beside-file list match?
  const listPath = path.join(ED, d + "-png-md5.txt");
  let listMatches = "no list";
  if (fs.existsSync(listPath)) {
    const txt = fs.readFileSync(listPath, "utf8").trim().split(/\r?\n/);
    const hashes = txt.map((l) => l.trim().slice(0, 32)).sort();
    const mine = files.map((f) => [...byHash.entries()].find(([, v]) => v.includes(f.replace(/\.png$/, "")))[0]).sort();
    listMatches = hashes.length === files.length && JSON.stringify(hashes) === JSON.stringify(mine) ? "list matches" : "LIST DIFFERS (" + hashes.length + " vs " + files.length + ")";
  }
  console.log(d.padEnd(12), "files", String(files.length).padStart(2), "distinct", String(byHash.size).padStart(2), listMatches, groups.length ? "| groups: " + groups.join("; ") : "| duplicate groups: none");
}
