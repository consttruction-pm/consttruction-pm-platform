#!/usr/bin/env bash
# Watches the Actions runs the LANDING head opens, pinned to refs at its own launch rather than to a head copied
# from an earlier watcher. It refuses to poll at all if the branch's remote tip is not this HEAD, because watching
# a head that was never pushed is how a green row gets attached to the wrong commit.
#
# usage: bash tools/tools005-ci-watch-final.sh   (run after the final docs commit is HEAD and pushed; the copy in
#        e2e-tmp/ is the same script, and e2e-tmp/ is parked outside the repo once the unit lands)
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
BRANCH="tools/tools-005-summary-service"
SHA=$(git -C "$ROOT" rev-parse HEAD)
SHORT=${SHA:0:9}
cd "$BUNDLE" || exit 70
REMOTE=$(git -C "$ROOT" rev-parse "origin/$BRANCH" 2>/dev/null)
if [ "$REMOTE" != "$SHA" ]; then
  echo "WATCH_REFUSED head=$SHORT origin/$BRANCH=${REMOTE:0:9} — push the landing head before its checks are watched"
  exit 65
fi
BAD=0
echo "watch_head=$SHORT remote_confirmed=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
for i in $(seq 1 50); do
  OUT="ci/actions-runs-$SHORT-probe.json"
  LINE=$(node tools/tools005-ci-record-any.mjs "$SHA" "$OUT" "$BRANCH" 2>&1 | tail -1)
  case "$LINE" in
    "head=$SHORT "*) ;;
    *)
      # gh flaps on this host; a poll that did not return this head's census is retried, not read as a colour.
      BAD=$((BAD + 1))
      echo "poll=$i $(date -u +%Y-%m-%dT%H:%M:%SZ) NOT_THIS_HEAD census_says=${LINE:0:60} bad_polls=$BAD"
      [ "$BAD" -ge 6 ] && { echo "WATCH_REFUSED six polls never returned the census for $SHORT"; exit 66; }
      sleep 100; continue ;;
  esac
  echo "poll=$i $(date -u +%Y-%m-%dT%H:%M:%SZ) $LINE"
  case "$LINE" in
    *all_completed=true*all_success=true*) echo "WATCH_DONE all_completed=true all_success=true head=$SHORT"; exit 0 ;;
    *all_completed=true*) echo "WATCH_DONE_COMPLETED_NOT_GREEN head=$SHORT ($LINE)"; exit 0 ;;
  esac
  sleep 100
done
echo "WATCH_DEADLINE head=$SHORT still-running after 50 polls"
exit 1
