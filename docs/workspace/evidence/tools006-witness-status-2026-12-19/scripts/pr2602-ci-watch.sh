#!/bin/bash
# Watcher for PR #2602 head 53c7212ad56692ec86048ce9f4d5768fb0514427 (docs-only landing record).
# Counts by parsing fields with node instead of the trailing-pipe grep that mis-counted the last run.
R="consttruction-pm/consttruction-pm-platform"
SHA="53c7212ad56692ec86048ce9f4d5768fb0514427"
LOG="${TEMP:-/tmp}/pr2602-ci-watch.log"
: > "$LOG"
for i in $(seq 1 45); do
  SUM=$(gh api "repos/$R/commits/$SHA/check-runs" --paginate 2>/dev/null | node -e "
let b='';process.stdin.on('data',d=>b+=d).on('end',()=>{
  let j; try { j=JSON.parse(b); } catch(e) { console.log('API_FLAKY'); process.exit(0); }
  const rs=j.check_runs||[]; let done=0,pend=0,red=0,ok=0; const names=[];
  for(const r of rs){ if(r.status!=='completed'){pend++;continue;} done++;
    const c=r.conclusion||'-';
    if(c==='success'||c==='skipped'){ok++;} else {red++; names.push(r.name+'='+c);} }
  console.log('runs='+rs.length+' completed='+done+' pending='+pend+' green='+ok+' red='+red+(names.length?' reds='+names.join(','):''));
});")
  ST=$(gh api "repos/$R/commits/$SHA/status" 2>/dev/null | node -e "
let b='';process.stdin.on('data',d=>b+=d).on('end',()=>{
  let j; try { j=JSON.parse(b); } catch(e) { console.log('STATUS_FLAKY'); process.exit(0); }
  console.log('combined='+(j.state||'-')+' '+(j.statuses||[]).map(s=>s.context+'='+s.state+':'+(s.description||'')).join(' ; '));
});")
  echo "=== poll $i $(date -u +%H:%M:%S)Z $SUM | $ST" >> "$LOG"
  case "$SUM" in
    API_FLAKY) sleep 45; continue;;
  esac
  PEND=$(printf '%s' "$SUM" | sed -n 's/.*pending=\([0-9]*\).*/\1/p')
  RUNS=$(printf '%s' "$SUM" | sed -n 's/runs=\([0-9]*\).*/\1/p')
  RED=$(printf '%s' "$SUM" | sed -n 's/.*red=\([0-9]*\).*/\1/p')
  if [ "${PEND:-1}" -eq 0 ] && [ "${RUNS:-0}" -ge 7 ]; then
    if [ "${RED:-1}" -gt 0 ]; then echo "WORKFLOW_RED $SUM" >> "$LOG"; else echo "ALL_WORKFLOWS_GREEN $SUM" >> "$LOG"; fi
    break
  fi
  sleep 60
done
echo "PR2602_WATCHER_DONE $(date -u +%H:%M:%S)Z" >> "$LOG"
