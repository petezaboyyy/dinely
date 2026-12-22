#!/usr/bin/env bash
# Smoke test against a locally running backend (uvicorn main:app --port 56733).
# Logs in as an existing admin. Usage:
#   BASE=http://localhost:56733 SMOKE_USER=admin SMOKE_PASS=... [SMOKE_STORE_ID=1] bash fastapi/scripts/smoke.sh
set -euo pipefail
BASE=${BASE:-http://localhost:56733}
: "${SMOKE_USER:?set SMOKE_USER}" "${SMOKE_PASS:?set SMOKE_PASS}"
JAR=$(mktemp)

echo "== login as $SMOKE_USER =="
BODY=$(SMOKE_USER="$SMOKE_USER" SMOKE_PASS="$SMOKE_PASS" SMOKE_STORE_ID="${SMOKE_STORE_ID:-}" python3 -c '
import json, os
b = {"username": os.environ["SMOKE_USER"], "password": os.environ["SMOKE_PASS"]}
if os.environ["SMOKE_STORE_ID"]: b["store_id"] = int(os.environ["SMOKE_STORE_ID"])
print(json.dumps(b))')
curl -sf -c "$JAR" -H 'Content-Type: application/json' -X POST "$BASE/api/login/local" -d "$BODY" -o /dev/null -w 'login -> %{http_code}\n'
CSRF=$(awk '$6 == "csrf_token" {print $7}' "$JAR")
echo "csrf: $CSRF"

echo "== reads =="
for path in category/all menu_item/all table/all staff/all cart_item/all order/all order_item/all \
            restaurant_setting/all customer/all daily_business_stats/all daily_item_performance/all; do
  code=$(curl -s -o /dev/null -w '%{http_code}' -b "$JAR" "$BASE/api/$path")
  echo "GET /api/$path -> $code"
done

echo "== write (create + delete a category) =="
CAT_ID=$(curl -sf -b "$JAR" -H "X-CSRF-Token: $CSRF" -H 'Content-Type: application/json' \
  -X POST "$BASE/api/category/create" -d '{"name":"__smoke__"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
echo "created category $CAT_ID"
curl -sf -b "$JAR" -H "X-CSRF-Token: $CSRF" -X DELETE "$BASE/api/category/$CAT_ID" -o /dev/null -w 'delete -> %{http_code}\n'

rm -f "$JAR"
echo "SMOKE OK"
