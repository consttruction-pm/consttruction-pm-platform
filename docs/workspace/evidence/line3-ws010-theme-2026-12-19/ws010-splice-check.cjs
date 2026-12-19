// Executes the page-side expressions the witness splices into page.evaluate, against a fake DOM.
// node --check only proves the .mjs parses; this proves the injected strings parse AND return the
// shape the assertions compare against, including the red case when the rows are absent.
const fs = require("node:fs");
const W = "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-tools003/apps/web/e2e/workspace-master-order.mjs";
const src = fs.readFileSync(W, "utf8");

const pick = (re, what) => {
  const m = re.exec(src);
  if (!m) throw new Error("could not read " + what + " from the shipped witness");
  return m[1];
};
const ACTIVE = pick(/const ACTIVE_THEME_ROW =\s*`([^`]*)`;/, "ACTIVE_THEME_ROW");
const COUNT = pick(/const THEME_ROW_COUNT =\s*`([^`]*)`;/, "THEME_ROW_COUNT");
const LABEL = pick(/themeCheckedLabel: ([^\n]+),/, "themeCheckedLabel");

const CLASSIC_LABEL = "CUBI Classic — Version 26 Reference";
const SKINS = ["classic", "modern", "graphite", "arctic", "copper", "midnight"];

const fakeDocument = (activeSkin, rows = SKINS) => {
  const els = rows.map((s) => ({
    id: "view.theme-" + s,
    checked: s === activeSkin,
    label: s === "classic" ? CLASSIC_LABEL : "CUBI " + s,
    getAttribute: (a) => (a === "data-desktop-item" ? "view.theme-" + s : null),
    textContent: { trim: () => "CUBI " + s },
  }));
  // The classic row carries the catalogue label, so hand it a real trimmed string.
  for (const e of els) if (e.id === "view.theme-classic") e.textContent = { trim: () => CLASSIC_LABEL };
  const matches = (sel) => {
    if (sel !== "[data-desktop-item^='view.theme-']") throw new Error("harness unhandled selector " + sel);
    return els;
  };
  return {
    querySelector: (sel) => {
      if (sel === "[data-desktop-item^='view.theme-'][aria-checked='true']") {
        return els.find((e) => e.checked) ?? null;
      }
      throw new Error("harness unhandled selector " + sel);
    },
    querySelectorAll: (sel) => matches(sel),
  };
};

const body = `({ themeChecked: ${ACTIVE}, themeRows: ${COUNT}, themeCheckedLabel: ${LABEL} })`;
const run = (doc) => new Function("document", "return " + body)(doc);

const green = run(fakeDocument("classic"));
const checks = [
  [green.themeRows === 6, "six rows counted, got " + green.themeRows],
  [green.themeChecked === "view.theme-classic", "checked row id, got " + green.themeChecked],
  [green.themeCheckedLabel === CLASSIC_LABEL, "checked row label, got " + green.themeCheckedLabel],
];

const modern = run(fakeDocument("midnight"));
checks.push([modern.themeChecked === "view.theme-midnight", "midnight marks itself, got " + modern.themeChecked]);

// Red case the witness must be able to reach: a closed/unrendered popup yields 0 rows and null marks.
const empty = run({ querySelector: () => null, querySelectorAll: () => [] });
checks.push([
  empty.themeRows === 0 && empty.themeChecked === null && empty.themeCheckedLabel === null,
  "absent rows must read 0/null, got " + JSON.stringify(empty),
]);

const failed = checks.filter(([, , ok]) => false).length; // placeholder, real branch below
const bad = checks.filter(([ok]) => !ok).map(([, msg]) => msg);
console.log("spliced expressions:", JSON.stringify({ ACTIVE, COUNT, LABEL }, null, 0).slice(0, 400));
console.log("evaluated shape:", JSON.stringify(green));
if (bad.length) {
  console.log("FAIL:\n  " + bad.join("\n  "));
  process.exit(1);
}
void failed;
console.log("PASS: 4/4 spliced page expressions parse, return the asserted shape, and go red when the rows are gone");
