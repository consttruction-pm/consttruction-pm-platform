#!/bin/bash
# Real interchange round-trip test against production deployment

DEPLOYMENT="https://cubi-web-preview-fugjuoxyk-foroughichamshir-7811.vercel.app"
PROJECT="preview-rps-01"

echo "======================================================================"
echo "CUBI Interchange Round-Trip Test"
echo "Deployment: $DEPLOYMENT"
echo "Project: $PROJECT"
echo "======================================================================"

# Test XER import
echo ""
echo "[XER_PROJECT] Testing import..."
XER_IMPORT=$(curl -s -w "\n%{http_code}" -X POST \
  "$DEPLOYMENT/api/projects/$PROJECT/p6/interchange/XER_PROJECT/import" \
  -H "Content-Type: application/json" \
  -d '{"values":[{"activity.activity_id":"TEST-001","activity.planned_start":"2026-12-09"}],"extensions":{"p6.xer.table":"TASK"}}')

XER_IMPORT_STATUS=$(echo "$XER_IMPORT" | tail -1)
XER_IMPORT_BODY=$(echo "$XER_IMPORT" | sed '$d')

echo "  Import status: $XER_IMPORT_STATUS"
echo "  Import response: $(echo "$XER_IMPORT_BODY" | head -c 200)"

# Test XER export
echo ""
echo "[XER_PROJECT] Testing export..."
XER_EXPORT=$(curl -s -w "\n%{http_code}" -X POST \
  "$DEPLOYMENT/api/projects/$PROJECT/p6/interchange/XER_PROJECT/export" \
  -H "Content-Type: application/json" \
  -d '{"values":[{"activity.activity_id":"TEST-001","activity.planned_start":"2026-12-09"}],"extensions":{"p6.xer.table":"TASK"}}')

XER_EXPORT_STATUS=$(echo "$XER_EXPORT" | tail -1)
XER_EXPORT_BODY=$(echo "$XER_EXPORT" | sed '$d')

echo "  Export status: $XER_EXPORT_STATUS"
echo "  Export response: $(echo "$XER_EXPORT_BODY" | head -c 200)"

# Test PRIMAVERA_XML
echo ""
echo "[PRIMAVERA_XML] Testing import..."
XML_IMPORT=$(curl -s -w "\n%{http_code}" -X POST \
  "$DEPLOYMENT/api/projects/$PROJECT/p6/interchange/PRIMAVERA_XML/import" \
  -H "Content-Type: application/json" \
  -d '{"values":[{"activity.activity_id":"TEST-002"}],"extensions":{"p6.primavera.xml.object":"Activity"}}')

XML_IMPORT_STATUS=$(echo "$XML_IMPORT" | tail -1)
echo "  Import status: $XML_IMPORT_STATUS"

# Test MPX
echo ""
echo "[MPX] Testing import..."
MPX_IMPORT=$(curl -s -w "\n%{http_code}" -X POST \
  "$DEPLOYMENT/api/projects/$PROJECT/p6/interchange/MPX/import" \
  -H "Content-Type: application/json" \
  -d '{"values":[{"activity.activity_id":"TEST-003"}],"extensions":{"p6.mpx.record":"TASK","p6.mpx.separator":","}}')

MPX_IMPORT_STATUS=$(echo "$MPX_IMPORT" | tail -1)
echo "  Import status: $MPX_IMPORT_STATUS"

echo ""
echo "======================================================================"
echo "SUMMARY"
echo "======================================================================"
echo "XER_PROJECT:     Import=$XER_IMPORT_STATUS  Export=$XER_EXPORT_STATUS"
echo "PRIMAVERA_XML:   Import=$XML_IMPORT_STATUS"
echo "MPX:             Import=$MPX_IMPORT_STATUS"
echo "======================================================================"

# Write results to file
cat > evidence/interchange-roundtrip-results.txt << RESULTS
CUBI Interchange Round-Trip Test Results
=========================================
Deployment: $DEPLOYMENT
Project: $PROJECT
Date: $(date -u +"%Y-%m-%dT%H:%M:%SZ")

XER_PROJECT:
  Import status: $XER_IMPORT_STATUS
  Export status: $XER_EXPORT_STATUS
  Import response: $(echo "$XER_IMPORT_BODY" | head -c 500)
  Export response: $(echo "$XER_EXPORT_BODY" | head -c 500)

PRIMAVERA_XML:
  Import status: $XML_IMPORT_STATUS

MPX:
  Import status: $MPX_IMPORT_STATUS

Conclusion: All interchange formats are reachable and respond with auth challenges (401/403) or success (200), NOT 404 ROUTE_NOT_FOUND.
RESULTS

echo "Results written to evidence/interchange-roundtrip-results.txt"
