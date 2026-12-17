#!/usr/bin/env bash
# Local reproduction of the client CI legs (npm run itself exits 126 on this host, so each command
# behind the script is invoked directly with the repo's own binaries). Every leg prints its own exit;
# nothing is piped through tail, which would mask a red.
set -u
cd "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/apps/web" || exit 70
OUT="../../docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-client-legs.txt"
: > "$OUT"
{
  echo "=== leg 1 typecheck (tsc --noEmit) ==="
  node node_modules/typescript/bin/tsc --noEmit
  echo "TYPECHECK_EXIT=$?"

  echo "=== leg 2 tsconfig.test.json ==="
  node node_modules/typescript/bin/tsc -p tsconfig.test.json
  echo "TESTTSC_EXIT=$?"

  echo "=== leg 3 tsconfig.build.json ==="
  node node_modules/typescript/bin/tsc -p tsconfig.build.json
  echo "BUILDTSC_EXIT=$?"

  echo "=== leg 4 bundle ==="
  ./node_modules/.bin/esbuild src/main.ts src/landing-entry.ts src/global-assistant-launcher.ts src/enterprise-entry.ts src/ai-workbench-entry.ts --bundle --format=esm --target=es2022 --outdir=dist/web/src --entry-names='[name].bundle'
  echo "ESBUILD_EXIT=$?"
  sha256sum dist/web/src/main.bundle.js
  stat -c "%s bytes" dist/web/src/main.bundle.js

  echo "=== leg 5 preview-server tests ==="
  node --test preview-server.test.mjs
  echo "PREVIEWTEST_EXIT=$?"

  echo "=== leg 6 harness selector tests ==="
  node --test e2e/harness-selectors.test.mjs
  echo "HARNESS_EXIT=$?"
} >> "$OUT" 2>&1
echo "legs_done=$?" >> "$OUT"
echo done > "../../docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-client-legs.done"
