#!/bin/bash
# WS-009 on the fourth merged head (cd93c49fb): client gates, then the AFTER witness 35, then the
# BEFORE witness 36 with the WS-009 CSS block parked, then a byte-exact restore. Same mechanism as
# runs 31/32 and 33/34, repeated here so the matched pair sits on the head that actually lands.
# The witness archive for each run is purged of leftover PNGs from earlier runs first, so an
# unregistered frame cannot leak into a later image set (the run 25 frame that leaked into 30-34).
set -u
SC="C:/Users/SAAM FF/AppData/Local/cubi-pro004"
REPO="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
ART="$REPO/apps/web/e2e/artifacts/localization-rtl-v26"
HEAD_SHA=$(cd "$REPO" && git rev-parse HEAD)
echo "MERGED14 START $(date -u +%H:%M:%S) head=$HEAD_SHA"
OUTDIR="$SC/ws009-client-m14" bash "$SC/run-ws009-client.sh"
echo "=== gates status ==="
cat "$SC/ws009-client-m14/status.txt"
if ! grep -q "BUILD-ESBUILD rc=0" "$SC/ws009-client-m14/status.txt"; then
  echo "GATE-RED: bundle not rebuilt, witnesses 35/36 not started"
  echo "MERGED14 DONE(RED) $(date -u +%H:%M:%S)"
  exit 1
fi
echo "=== AFTER witness 35 on the merged head ==="
rm -f "$ART"/*.png
RUN=35 bash "$SC/run-ws009-witness.sh" | tail -3
cd "$REPO" || exit 2
md5sum apps/web/styles.css apps/web/public/styles.css > "$SC/ws009-pair14-before.md5"
git checkout origin/main -- apps/web/styles.css apps/web/public/styles.css
echo "parked md5: $(md5sum apps/web/styles.css | cut -d' ' -f1) markers=$(grep -c WS-009 apps/web/styles.css || true)"
rm -f "$ART"/*.png
RUN=36 bash "$SC/run-ws009-witness.sh" | tail -3
git checkout "$HEAD_SHA" -- apps/web/styles.css apps/web/public/styles.css
md5sum -c "$SC/ws009-pair14-before.md5"
git status --porcelain | grep -v "^??" || echo "WORK-TREE clean after restore"
echo "MERGED14 DONE $(date -u +%H:%M:%S)"
