#!/usr/bin/env bash
# Client unit suite on the combined tree. main's merge added four client test files, so the pre-merge
# count of 2,284 is expected to move; the transcript, not the expectation, is the number reported.
set -u
cd "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/apps/web" || exit 70
OUT="../../docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-postmerge-client-tests.txt"
: > "$OUT"
{
  echo "=== tsx --test src/*.test.ts on the merged tree ==="
  node node_modules/tsx/dist/cli.mjs --test src/*.test.ts
  echo "CLIENT_SUITE_EXIT=$?"
} >> "$OUT" 2>&1
echo "suite_done=$?" >> "$OUT"
echo done > "../../docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-postmerge-client-tests.done"
