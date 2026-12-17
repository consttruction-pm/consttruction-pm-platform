#!/usr/bin/env bash
# Client unit suite on the merge-4 tree. Same instrument as the earlier legs (tsx --test over src/*.test.ts,
# each command invoked directly because `npm run` exits 126 on this host), pointed at a new transcript so the
# merge-4 count is measured rather than carried. main's coaching PR touched no apps/web path, so the number is
# expected to match merge 3's; the transcript decides what gets reported.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
OUT="$BUNDLE/gates/tools005-merge4-client-tests.txt"
cd "$ROOT/apps/web" || exit 70
: > "$OUT"
{
  echo "head=$(git -C "$ROOT" rev-parse HEAD)"
  echo "=== tsx --test src/*.test.ts on the merge-4 tree ==="
  node node_modules/tsx/dist/cli.mjs --test src/*.test.ts
  echo "CLIENT_SUITE_EXIT=$?"
} >> "$OUT" 2>&1
grep -E "^ℹ (tests|pass|fail|cancelled|skipped|todo|duration_ms)" "$OUT" | tail -10
echo "exit_line=$(grep -oE "CLIENT_SUITE_EXIT=[0-9]+" "$OUT")"
echo "subtests=$(grep -c "^# Subtest:" "$OUT")"
echo "suite_done=0" >> "$OUT"
echo done > "$BUNDLE/gates/tools005-merge4-client-tests.done"

