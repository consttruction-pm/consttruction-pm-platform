#!/bin/bash
# Wait until every CI check run attached to a SHA has completed, then print the rows.
# usage: SHA=<full sha> bash ws009-ci-wait2.sh
REPO=consttruction-pm/consttruction-pm-platform
SHA="${SHA:?set SHA}"
END=$(( $(date +%s) + ${MAXSECS:-2700} ))
while [ "$(date +%s)" -lt "$END" ]; do
  J="$(gh api "repos/$REPO/commits/$SHA/check-runs" 2>/dev/null)"
  [ -z "$J" ] && { echo "gh api returned nothing at $(date -u +%T)"; sleep 60; continue; }
  LEFT="$(printf '%s' "$J" | "C:/Program Files/nodejs/node.exe" -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{const j=JSON.parse(s);process.stdout.write(String((j.check_runs||[]).filter(c=>c.status!=="completed").length)+" "+String((j.check_runs||[]).length));})')"
  NLEFT="${LEFT% *}"
  echo "poll $(date -u +%H:%M:%S) incomplete=$LEFT"
  if [ "$NLEFT" = "0" ] && [ "${LEFT#* }" != "0" ]; then
    printf '%s' "$J" | "C:/Program Files/nodejs/node.exe" -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{const j=JSON.parse(s);for(const c of (j.check_runs||[]))console.log(c.name.padEnd(34),c.status,c.conclusion);})'
    echo "ALL-DONE $(date -u +%H:%M:%S)"
    exit 0
  fi
  sleep 60
done
echo "TIMEOUT waiting for CI on $SHA at $(date -u +%H:%M:%S)"
exit 1
