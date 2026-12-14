#!/bin/bash
# WS-009 matched pair on the final code head 57948727d with the tiered clip helper:
#   run 33 = AFTER (block in place)   -- already needed to see L05 keep its own box
#   run 34 = BEFORE (block parked)    -- same head, same witness code, only the CSS differs
set -u
SC="C:/Users/SAAM FF/AppData/Local/cubi-pro004"
REPO="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
HEAD_SHA=$(cd "$REPO" && git rev-parse HEAD)
echo "PAIR START $(date -u +%H:%M:%S) head=$HEAD_SHA"
RUN=33 bash "$SC/run-ws009-witness.sh" | tail -3
cd "$REPO" || exit 2
md5sum apps/web/styles.css apps/web/public/styles.css > "$SC/ws009-pair-before.md5"
git checkout origin/main -- apps/web/styles.css apps/web/public/styles.css
echo "parked md5: $(md5sum apps/web/styles.css | cut -d' ' -f1) markers=$(grep -c WS-009 apps/web/styles.css || true)"
RUN=34 bash "$SC/run-ws009-witness.sh" | tail -3
git checkout "$HEAD_SHA" -- apps/web/styles.css apps/web/public/styles.css
md5sum -c "$SC/ws009-pair-before.md5"
git status --porcelain | grep -v "^??" || echo "WORK-TREE clean after restore"
echo "PAIR DONE $(date -u +%H:%M:%S)"
