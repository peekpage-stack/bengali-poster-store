#!/usr/bin/env bash
# PeekPage — Production Health Check Helper
set -Eeuo pipefail

API_URL="${1:-http://127.0.0.1:8000}"
CURL_HDR=(-H "X-Forwarded-Proto: https")

echo "Checking liveness: $API_URL/health/live/"
curl -fsS --max-time 5 "${CURL_HDR[@]}" "$API_URL/health/live/"
echo ""

echo "Checking readiness (PostgreSQL, MongoDB, Cache): $API_URL/health/ready/"
curl -fsS --max-time 8 "${CURL_HDR[@]}" "$API_URL/health/ready/"
echo ""

for d in "/srv/peekpage/customer-frontend/dist/index.html" "/srv/peekpage/admin-panel/dist/index.html"; do
  if [[ -f "$d" ]]; then
    echo "OK: Found $d"
  else
    echo "WARN: Missing $d"
  fi
done
