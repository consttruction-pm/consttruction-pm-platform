// CI rows for the WS-009 PR head. Writes a dated record beside the bundle evidence.
const { execFileSync } = require("child_process");
const fs = require("fs");
const REPO = "consttruction-pm/consttruction-pm-platform";
const BR = "ws/ws-009-rtl";
const gh = (args) => execFileSync("gh", args, { encoding: "utf8", maxBuffer: 64e6 });
const out = [];
out.push("WS-009 PR #2459 CI — branch " + BR + " — read " + new Date().toISOString());
// check runs attached to the PR head SHA
const head = gh(["api", `repos/${REPO}/commits/cd93c49fbebe8c6ea5d3419f3bcfd4ae83bd305b/check-runs`]);
const j = JSON.parse(head);
out.push("check-runs for cd93c49fb: total_count " + j.total_count);
for (const c of j.check_runs) {
  out.push(
    "  " +
      String(c.name).padEnd(34) +
      " " +
      String(c.status).padEnd(12) +
      " " +
      String(c.conclusion) +
      "  details_url=" +
      (c.details_url || c.html_url || "")
  );
}
const st = gh(["api", `repos/${REPO}/commits/cd93c49fbebe8c6ea5d3419f3bcfd4ae83bd305b/status`]);
const sj = JSON.parse(st);
const sts = sj.statuses || sj.contexts || [];
out.push("combined status state: " + sj.state + "  legacy statuses: " + sts.length);
for (const c of sts) out.push("  " + c.context + " -> " + c.state + " :: " + (c.description || ""));
const runs = JSON.parse(gh(["api", `repos/${REPO}/actions/runs`, "-X", "GET", "-f", "branch=" + BR])).workflow_runs;
out.push("actions runs on branch " + BR + ": " + runs.length);
for (const r of runs.slice(0, 6)) {
  out.push("  run " + r.id + " " + r.name + " | event " + r.event + " | head " + r.head_sha.slice(0, 9) + " | " + r.status + " / " + r.conclusion + " | " + r.created_at);
}
fs.writeFileSync("C:/Users/SAAM FF/AppData/Local/cubi-pro004/ws009-pr-ci.txt", out.join("\n") + "\n");
console.log(out.join("\n"));
