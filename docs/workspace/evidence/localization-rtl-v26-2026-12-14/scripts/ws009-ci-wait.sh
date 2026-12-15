#!/bin/bash
# Wait until every CI check run attached to the WS-009 PR head has completed, then print the rows.
REPO=consttruction-pm/consttruction-pm-platform
SHA=cd93c49fbebe8c6ea5d3419f3bcfd4ae83bd305b
END=$(( $(date +%s) + 3000 ))
while [ "$(date +%s)" -lt "$END" ]; do
  J="$(gh api "repos/$REPO/commits/$SHA/check-runs" 2>/dev/null)"
  [ -z "$J" ] && { echo "gh api returned nothing at $(date -u +%T)"; sleep 60; continue; }
  LEFT="$(printf '%s' "$J" | "C:/Program Files/nodejs/node.exe" -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{const j=JSON.parse(s);const ip=(j.check_runs||[]).filter(c=>c.status!=="completed");process.stdout.write(String(ip.length));})')"
  echo "poll $(date -u +%H:%M:%S) incomplete=$LEFT"
  if [ "$LEFT" = "0" ]; then
    printf '%s' "$J" | "C:/Program Files/nodejs/node.exe" -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{const j=JSON.parse(s);for(const c of (j.check_runs||[]))console.log(c.name.padEnd(34),c.status,c.conclusion);})'
    echo "ALL-DONE $(date -u +%H:%M:%S)"
    exit 0
  fi
  sleep 60
done
echo "TIMEOUT waiting for CI at $(date -u +%H:%M:%S)"
exit 1
