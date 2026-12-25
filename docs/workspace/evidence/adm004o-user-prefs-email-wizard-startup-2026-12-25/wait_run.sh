#!/bin/bash
# Wait for a workflow run to leave queued/in_progress, then print its verdict once.
RUN="$1"
while true; do
  S=$(gh run view "$RUN" --json status,conclusion --jq '[.status,.conclusion]|join(" ")' 2>/dev/null)
  if [ -n "$S" ]; then
    case "$S" in
      queued*|in_progress*) : ;;
      *) echo "RUN $RUN => $S"; exit 0 ;;
    esac
  fi
  sleep 45
done
