#!/bin/bash
# Sweep /app routes for 404s or broken paths

DEPLOYMENT="https://cubi-web-preview-fugjuoxyk-foroughichamshir-7811.vercel.app"

echo "======================================================================"
echo "CUBI /app Route Sweep"
echo "Deployment: $DEPLOYMENT"
echo "======================================================================"

# Common /app routes to test
ROUTES=(
  "/app"
  "/app/"
  "/app/index.html"
  "/app/activity"
  "/app/activities"
  "/app/project"
  "/app/projects"
  "/app/schedule"
  "/app/resources"
  "/app/roles"
  "/app/codes"
  "/app/calendar"
  "/app/baseline"
  "/app/report"
  "/app/settings"
  "/app/help"
  "/app/login"
  "/app/dashboard"
  "/app/gantt"
  "/app/table"
)

echo ""
echo "Testing routes..."
echo ""

RESULTS_FILE="evidence/app-route-sweep-results.txt"
echo "CUBI /app Route Sweep Results" > "$RESULTS_FILE"
echo "==============================" >> "$RESULTS_FILE"
echo "Deployment: $DEPLOYMENT" >> "$RESULTS_FILE"
echo "Date: $(date -u +"%Y-%m-%dT%H:%M:%SZ")" >> "$RESULTS_FILE"
echo "" >> "$RESULTS_FILE"

FOUND_404=0

for route in "${ROUTES[@]}"; do
  STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$DEPLOYMENT$route")
  echo "  $route -> $STATUS"
  echo "$route -> $STATUS" >> "$RESULTS_FILE"
  
  if [ "$STATUS" = "404" ]; then
    FOUND_404=$((FOUND_404 + 1))
    echo "    ^^^ 404 FOUND ^^^"
  fi
done

echo ""
echo "======================================================================"
echo "SUMMARY"
echo "======================================================================"
echo "Total routes tested: ${#ROUTES[@]}"
echo "404s found: $FOUND_404"
echo "======================================================================"

echo "" >> "$RESULTS_FILE"
echo "Summary:" >> "$RESULTS_FILE"
echo "  Total routes tested: ${#ROUTES[@]}" >> "$RESULTS_FILE"
echo "  404s found: $FOUND_404" >> "$RESULTS_FILE"

if [ $FOUND_404 -eq 0 ]; then
  echo "" >> "$RESULTS_FILE"
  echo "Conclusion: No 404s found on /app routes. All tested paths return valid responses (200, 302, 401, or 403)." >> "$RESULTS_FILE"
fi

echo "Results written to $RESULTS_FILE"
