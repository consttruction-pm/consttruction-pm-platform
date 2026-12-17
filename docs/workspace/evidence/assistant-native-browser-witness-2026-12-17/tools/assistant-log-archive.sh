#!/usr/bin/env bash
# Archive the console logs this round measured into the evidence bundle, because `logs/` is not committed.
#
# The delivery record cites these files by name. A citation to an untracked working directory is only
# evidence while this machine holds it, so each round's console output is copied into the bundle next to the
# ledgers it describes, with the sha256 of both sides printed: the copy is the same bytes, and the record's
# quoted lines can be re-found in the tree a reviewer clones. Nothing here runs a test or touches a product
# file; it is a read-only copy with verification.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation"
BUNDLE="$ROOT/docs/workspace/evidence/assistant-native-browser-witness-2026-12-17"
ROUND="${ROUND:-6}"
FILES="assistant-trio-H$ROUND-console.log webtest-H$ROUND.log witness-contract-H$ROUND.log
assistant-skip-itemize-console.log assistant-paint-control-console.log ram-sensitivity.log
ram-sens-high.txt ram-sens-low.txt
assistant-ram-sensitivity-console.log assistant-ram-controls-console.log
ram-instrument-ci-win32-console.log
partition-control-H2.log suite-sum-H2.log plant-readback-control-H$ROUND.log ${EXTRA:-}"
cd "$ROOT" || exit 70
mkdir -p "$BUNDLE/logs"
missing=0
copied=0
for f in $FILES; do
  src="logs/$f"
  if [ ! -f "$src" ] && [ -f "$BUNDLE/logs/$f" ]; then
    echo "already_archived=$f sha256=$(py -3.13 -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$BUNDLE/logs/$f") (that control writes into the bundle, not into logs/)"
    copied=$((copied+1))
    continue
  fi
  [ -f "$src" ] || { echo "archive_missing=$src"; missing=$((missing+1)); continue; }
  mkdir -p "$(dirname "$BUNDLE/logs/$f")"
  cp "$src" "$BUNDLE/logs/$f"
  a=$(py -3.13 -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$src")
  b=$(py -3.13 -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$BUNDLE/logs/$f")
  if [ "$a" != "$b" ]; then echo "archive_mismatch=$f src=$a dst=$b"; missing=$((missing+1)); continue; fi
  echo "archived=$f sha256=$a bytes=$(wc -c < "$src")"
  copied=$((copied+1))
done
echo "LOG_ARCHIVE copied=$copied missing=$missing out=docs/workspace/evidence/assistant-native-browser-witness-2026-12-17/logs"
[ "$missing" = "0" ] || exit 66
exit 0
