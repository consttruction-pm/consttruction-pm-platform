// Which archived run does each root-level flat PNG belong to? Decides whether they are duplicates.
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const ED = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/evidence/localization-rtl-v26-2026-12-14";
const md5 = (p) => crypto.createHash("md5").update(fs.readFileSync(p)).digest("hex");
const lists = {};
for (const f of fs.readdirSync(ED)) {
  const m = f.match(/^run(.+)-png-md5\.txt$/);
  if (!m) continue;
  lists[m[1]] = new Map(
    fs
      .readFileSync(path.join(ED, f), "utf8")
      .trim()
      .split(/\r?\n/)
      .filter(Boolean)
      .map((line) => {
        const [h, p] = line.trim().split(/\s+/);
        return [path.basename(p), h];
      })
  );
}
const runs = j => JSON.parse(fs.readFileSync(path.join(ED, "witness-report-run" + j + ".json"), "utf8"));
for (const f of fs.readdirSync(ED).filter((x) => x.endsWith(".png"))) {
  const h = md5(path.join(ED, f));
  const st = fs.statSync(path.join(ED, f));
  const where = Object.entries(lists)
    .filter(([, m]) => [...m.values()].includes(h))
    .map(([k, m]) => {
      const sameName = [...m.entries()].find(([, v]) => v === h);
      return k + (sameName && sameName[0] === f ? "(same name)" : "(as " + (sameName ? sameName[0] : "?") + ")");
    });
  console.log(f.padEnd(28), h.slice(0, 10), st.mtime.toISOString().slice(0, 16), "->", where.join(", ") || "NOT IN ANY ARCHIVE");
}
console.log("=== unsuffixed witness-report.json vs run36 ===");
const a = fs.readFileSync(path.join(ED, "witness-report.json"));
const b = fs.readFileSync(path.join(ED, "witness-report-run36.json"));
console.log("byte-identical:", a.equals(b), "sizes", a.length, b.length);
