#!/bin/bash
# WS-009 client gates on the RTL unit head (styles.css + e2e witness delta).
# Every stage is invoked through node directly: `npm run <stage>` exits 126 on this host
# ("/usr/bin/env: 'bash': Permission denied"), which would leave a vacuous rc=0 grep behind.
# The two test halves are counted separately and never summed.
set -u
REPO="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/apps/web"
OUT="${OUTDIR:-C:/Users/SAAM FF/AppData/Local/cubi-pro004/ws009-client}"
rm -rf "$OUT"; mkdir -p "$OUT"
ST="$OUT/status.txt"
cd "$REPO" || exit 2
NODE="C:/Program Files/nodejs/node.exe"
echo "HEAD $(git -C "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c" rev-parse HEAD) START $(date -u +%H:%M:%S)" > "$ST"

"$NODE" node_modules/typescript/bin/tsc --noEmit > "$OUT/typecheck.log" 2>&1
echo "TYPECHECK rc=$? $(grep -c "error TS" "$OUT/typecheck.log") ts-errors at $(date -u +%H:%M:%S)" >> "$ST"

"$NODE" node_modules/typescript/bin/tsc -p tsconfig.test.json > "$OUT/npmtest-tsc.log" 2>&1
echo "TESTTSC rc=$? $(grep -c "error TS" "$OUT/npmtest-tsc.log") ts-errors at $(date -u +%H:%M:%S)" >> "$ST"

"$NODE" node_modules/tsx/dist/cli.mjs --test src/*.test.ts > "$OUT/npmtest-src.log" 2>&1
echo "SRC-TESTS rc=$? at $(date -u +%H:%M:%S)" >> "$ST"
grep -E "^ℹ (tests|pass|fail|skipped)" "$OUT/npmtest-src.log" >> "$ST"

"$NODE" --test preview-server.test.mjs > "$OUT/npmtest-preview.log" 2>&1
echo "PREVIEW-TESTS rc=$? at $(date -u +%H:%M:%S)" >> "$ST"
grep -E "^ℹ (tests|pass|fail|skipped)" "$OUT/npmtest-preview.log" >> "$ST"

"$NODE" node_modules/typescript/bin/tsc -p tsconfig.build.json > "$OUT/build-tsc.log" 2>&1
echo "BUILD-TSC rc=$? $(grep -c "error TS" "$OUT/build-tsc.log") ts-errors at $(date -u +%H:%M:%S)" >> "$ST"

"$NODE" node_modules/esbuild/bin/esbuild src/main.ts src/landing-entry.ts src/global-assistant-launcher.ts src/enterprise-entry.ts src/ai-workbench-entry.ts --bundle --format=esm --target=es2022 --outdir=dist/web/src --entry-names=[name].bundle > "$OUT/build-esbuild.log" 2>&1
echo "BUILD-ESBUILD rc=$? at $(date -u +%H:%M:%S)" >> "$ST"
ls -l "$REPO/dist/web/src/main.bundle.js" >> "$OUT/bundle.txt" 2>&1
"$NODE" -e "const c=require('crypto'),f=require('fs');const b=f.readFileSync(process.argv[1]);console.log('BUNDLE',b.length,'bytes sha256',c.createHash('sha256').update(b).digest('hex'))" "$REPO/dist/web/src/main.bundle.js" >> "$OUT/bundle.txt" 2>&1
cat "$OUT/bundle.txt" >> "$ST"
echo "CLIENT-ALL-DONE $(date -u +%H:%M:%S)" >> "$ST"
