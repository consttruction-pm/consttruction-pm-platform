#!/usr/bin/env bash
# Stage 58 measurement: does the content GET carry X-Content-SHA256 over *real* HTTP?
# The in-process preview application already answers with the header; this rules out the
# wsgiref transport as the reason the browser reports DOCUMENT_CONTENT_HASH_MISSING.
set -u
# Was a hardcoded repo path under one Windows user's session-scratch directory, with HERE rebuilt from it. The
# tool directory is this file's own directory, so the pair is resolved from it and CUBI_REPO still wins.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${CUBI_REPO:-$(cd "$HERE/../../../.." && pwd)}"
PORT="${PORT:-4771}"
LOG="$HERE/logs/stage58-doc-http.log"
DB="$HERE/stage58-doc-http.sqlite3"
HDR="$HERE/logs/stage58-content-headers.txt"
export PYTHONPATH="$REPO/src"
: > "$LOG"

powershell -NoProfile -Command "
  Get-CimInstance Win32_Process | Where-Object {
    \$_.Name -eq 'python.exe' -and \$_.CommandLine -like '*construction_pm.preview*'
  } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }" >/dev/null 2>&1
sleep 1
rm -f "$DB" 2>/dev/null

cd "$REPO" && py -3 -m construction_pm.preview --web-root apps/web --database "$DB" --port "$PORT" --host 127.0.0.1 --reset >> "$LOG" 2>&1 &
SRV=$!

up=0
for _ in $(seq 1 90); do
  curl -s -o /dev/null "http://127.0.0.1:$PORT/preview/health" && { up=1; break; }
  sleep 1
done
if [ "$up" -ne 1 ]; then echo "BLOCKED: runtime did not start on $PORT" | tee -a "$LOG"; kill "$SRV" 2>/dev/null; exit 2; fi

JAR="$HERE/logs/stage58-cookies.txt"
rm -f "$JAR"
curl -s -c "$JAR" -o /dev/null -X POST "http://127.0.0.1:$PORT/preview/login" \
  --data "role=admin&next=%2Fapp%3Fview%3Dlive" -L >> "$LOG" 2>&1
echo "cookies:" >> "$LOG"; cat "$JAR" >> "$LOG"

PROJECT=$(curl -s -b "$JAR" "http://127.0.0.1:$PORT/api/projects" | tr -d '\n' | sed -n 's/.*"project_id": *"\([^"]*\)".*/\1/p')
[ -z "$PROJECT" ] && PROJECT="preview-rps-01"
echo "project=$PROJECT" >> "$LOG"

DOC="DOC-PROBE-HTTP-1"
PAYLOAD="CUBI stage58 http probe payload"
printf '%s' "$PAYLOAD" > "$HERE/logs/stage58-payload.txt"
SHA=sha256:$(py -3 -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$HERE/logs/stage58-payload.txt")
echo "expected=$SHA" >> "$LOG"

curl -s -b "$JAR" -X POST "http://127.0.0.1:$PORT/api/projects/$PROJECT/documents" \
  -H 'Content-Type: application/json' \
  -d "{\"document_id\":\"$DOC\",\"resource_type\":\"drawing\",\"title\":\"Stage58 HTTP probe\",\"status\":\"draft\",\"storage_ref\":\"object://documents/$DOC/probe\",\"content_hash\":\"$SHA\",\"linked_entity_refs\":[],\"idempotency_key\":\"create-$DOC\"}" >> "$LOG" 2>&1
echo "" >> "$LOG"
curl -s -b "$JAR" -X POST "http://127.0.0.1:$PORT/api/projects/$PROJECT/documents/$DOC/content" \
  -H 'Content-Type: text/plain' -H 'X-File-Name: probe.txt' -H 'Idempotency-Key: upload-stage58' \
  --data-binary "@$HERE/logs/stage58-payload.txt" >> "$LOG" 2>&1
echo "" >> "$LOG"

curl -s -i -b "$JAR" "http://127.0.0.1:$PORT/api/projects/$PROJECT/documents/$DOC/content/1" \
  -D "$HDR" -o "$HERE/logs/stage58-body.bin" >> "$LOG" 2>&1
echo "--- response headers (real HTTP) ---"
cat "$HDR"
echo "--- body ---"
cat "$HERE/logs/stage58-body.bin"; echo

kill "$SRV" 2>/dev/null
rm -f "$DB" 2>/dev/null
echo "stage58 done -> $LOG"
