#!/usr/bin/env bash
# Watches the four workflow runs PR #2486 opened on b902e66d1f. The account's Actions refusal was still in
# force at the last census, but the runs measured at 08:48:33Z have real steps (max_steps 9/16/9/9) and are
# in_progress, so the landing gate has to be read from GitHub rather than assumed either way. Prints one
# line per poll and exits when every run for the head is completed; the tally of conclusions is the verdict.
set -u
SLUG="consttruction-pm/consttruction-pm-platform"
SHA=$(git -C "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c" rev-parse HEAD)
OUT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/e2e-tmp/ci-watch-b902e66d1.log"
for i in $(seq 1 240); do
  JSON=$(gh api "repos/$SLUG/actions/runs?head_sha=$SHA&per_page=20" 2>>"$OUT")
  if [ -z "${JSON:-}" ]; then
    echo "poll=$i api_error $(date -u +%FT%TZ)" >> "$OUT"
    sleep 20
    continue
  fi
  echo "$JSON" | node -e '
let s="";process.stdin.on("data",(d)=>s+=d).on("end",()=>{
  const r=JSON.parse(s).workflow_runs||[];
  const done=r.filter((x)=>x.status==="completed");
  console.log(`poll=${process.argv[1]} runs=${r.length} completed=${done.length} pending=${r.length-done.length} `+
    r.map((x)=>`${x.name.replace(/\s+/g,"_")}:${x.status}/${x.conclusion}`).join(" "));
});' "$i" >> "$OUT" 2>&1
  DONE=$(echo "$JSON" | node -e 'let s="";process.stdin.on("data",(d)=>s+=d).on("end",()=>{const r=JSON.parse(s).workflow_runs||[];console.log(r.length && r.every((x)=>x.status==="completed")?1:0);});')
  [ "$DONE" = "1" ] && { echo "ALL_COMPLETED $(date -u +%FT%TZ)" >> "$OUT"; break; }
  sleep 25
done
echo "watch_done $(date -u +%FT%TZ)" >> "$OUT"
