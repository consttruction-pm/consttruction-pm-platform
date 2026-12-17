// Measures the Vercel commit status for this PR's heads instead of remembering what it said last time.
//
// The bundle's earlier records (AUTH-001, TOOLS-003, and the first draft of this unit's PR body) state a
// quota refusal with no deployment attributed to any OID. That was measured, and it is no longer the state:
// the GitHub combined status now reports a completed deployment for the witnessed tree and for the docs
// head. The owner's rule is honesty rather than convenience, so the old row is superseded by this
// measurement, and nothing in the repo was changed to chase it.
//
// usage: node tools005-vercel-record.mjs <out-json> <sha> [<sha> ...]
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const SLUG = "consttruction-pm/consttruction-pm-platform";
const [out, ...shas] = process.argv.slice(2);
if (!out || shas.length === 0) throw new Error("need <out-json> <sha...>");

const rows = [];
for (const sha of shas) {
  const full = execFileSync("git", ["rev-parse", sha], { cwd: "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c", encoding: "utf8" }).trim();
  const payload = JSON.parse(
    execFileSync("gh", ["api", `repos/${SLUG}/commits/${full}/status`, "--jq", "."], { encoding: "utf8", maxBuffer: 16 * 1024 * 1024 })
  );
  const vercel = (payload.statuses || []).filter((s) => (s.context || "").startsWith("Vercel"));
  rows.push({
    sha: full,
    short: full.slice(0, 9),
    combined_state: payload.state,
    vercel_statuses: vercel.map((s) => ({
      context: s.context,
      state: s.state,
      description: s.description,
      created_at: s.created_at,
      updated_at: s.updated_at,
      target_url: s.target_url,
    })),
    // A combined status can go silent for a push (an unpushed commit never gets one), so "no row" is
    // recorded as such rather than read as a failure.
    observation: vercel.length === 0 ? "no Vercel status reported for this OID" : `deployment status ${vercel[0].state} at ${vercel[0].created_at}`,
  });
}

writeFileSync(
  out,
  JSON.stringify(
    {
      measured_utc: new Date().toISOString(),
      instrument: "tools/tools005-vercel-record.mjs over gh api commits/{sha}/status",
      note: "Vercel attaches its status to the commit that is a PR head or a push tip; fa9dfa12d is an intermediate commit of the same push, so no row there is expected and is not read as a red",
      heads: rows,
    },
    null,
    2,
  ) + "\n",
);
for (const r of rows) {
  console.log(`${r.short} combined=${r.combined_state} vercel=${r.vercel_statuses.length ? r.vercel_statuses[0].state + "@" + r.vercel_statuses[0].created_at : "none"}`);
}
