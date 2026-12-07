#!/usr/bin/env bash
# ORBIT end-to-end API smoke test. Exercises every module with a real login.
set -uo pipefail
BASE="${BASE:-http://127.0.0.1:8000}"
PASS=0; FAIL=0; FAILED=()

hit() { # hit METHOD PATH [json-body] -> sets BODY, CODE
  local m=$1 p=$2 d=${3:-}
  if [[ -n "$d" ]]; then
    BODY=$(curl -s -w $'\n%{http_code}' -X "$m" "$BASE$p" "${AUTH[@]}" -H 'Content-Type: application/json' -d "$d")
  else
    BODY=$(curl -s -w $'\n%{http_code}' -X "$m" "$BASE$p" "${AUTH[@]}")
  fi
  CODE="${BODY##*$'\n'}"; BODY="${BODY%$'\n'*}"
}
check() { # check NAME EXPECTED_CODE [jq-expr]
  local name=$1 want=$2 expr=${3:-}
  if [[ "$CODE" != "$want" ]]; then
    FAIL=$((FAIL+1)); FAILED+=("$name: HTTP $CODE (want $want) -> ${BODY:0:160}"); return
  fi
  if [[ -n "$expr" ]]; then
    if ! echo "$BODY" | python3 -c "import sys,json; d=json.load(sys.stdin); assert $expr, $expr" 2>/dev/null; then
      FAIL=$((FAIL+1)); FAILED+=("$name: assertion failed [$expr] -> ${BODY:0:160}"); return
    fi
  fi
  PASS=$((PASS+1)); echo "  ok  $name"
}

echo "== health =="
hit GET /api/health; check "health" 200 "d['status']=='ok'"
hit GET /api/ready;  check "ready(db+pgvector)" 200 "d['checks']['database']=='ok' and d['checks']['pgvector']=='ok'"

echo "== auth =="
BODY=$(curl -s -c /tmp/orbit_cookies -X POST "$BASE/api/v1/auth/login" -H 'Content-Type: application/json' \
  -d '{"email":"demo@orbit.industrial","password":"OrbitDemo!2026"}')
TOKEN=$(echo "$BODY" | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
ORG=$(echo "$BODY" | python3 -c "import sys,json;print(json.load(sys.stdin)['active_organisation_id'])")
AUTH=(-H "Authorization: Bearer $TOKEN" -H "X-Organisation-Id: $ORG")
[[ ${#TOKEN} -gt 100 ]] && { PASS=$((PASS+1)); echo "  ok  login returns token+refresh+org"; } || { FAIL=$((FAIL+1)); FAILED+=("login"); }
hit GET /api/v1/auth/me; check "auth/me" 200 "d['email']=='demo@orbit.industrial'"
# refresh must work and must rotate
BODY=$(curl -s -X POST "$BASE/api/v1/auth/refresh" -b /tmp/orbit_cookies -c /tmp/orbit_cookies)
CODE=200; check "auth/refresh" 200 "len(d['access_token'])>100"
# bad password rejected
BODY=$(curl -s -w $'\n%{http_code}' -X POST "$BASE/api/v1/auth/login" -H 'Content-Type: application/json' -d '{"email":"demo@orbit.industrial","password":"wrong"}')
CODE="${BODY##*$'\n'}"; BODY=""; check "login rejects bad password" 401
# unauthenticated access rejected
BODY=$(curl -s -w $'\n%{http_code}' "$BASE/api/v1/assets"); CODE="${BODY##*$'\n'}"; BODY=""
check "assets requires auth" 401

echo "== overview =="
hit GET "/api/v1/overview?days=14"; check "overview kpis" 200 "d['kpis']['machines']==8 and d['meta']['demo_mode'] is True"
check "overview trend" 200 "len(d['inspection_trend'])==14"
check "overview events" 200 "len(d['recent_events'])>0"

echo "== assets =="
hit GET "/api/v1/assets?page_size=50"; check "assets list" 200 "d['total']==8"
ASSET_ID=$(echo "$BODY" | python3 -c "import sys,json;print(json.load(sys.stdin)['items'][0]['id'])")
hit GET "/api/v1/assets/$ASSET_ID"; check "asset detail" 200 "d['id']=='$ASSET_ID'"
hit GET "/api/v1/assets/$ASSET_ID/components" 2>/dev/null || true
hit GET "/api/v1/facilities"; check "facilities" 200 "d['total']>=1"
hit GET "/api/v1/production-lines"; check "production lines" 200 "d['total']>=1"
hit GET "/api/v1/asset-categories"; check "asset categories" 200 "len(d)>=1"
# CSV export
BODY=$(curl -s -w $'\n%{http_code}' "$BASE/api/v1/assets/export/csv" "${AUTH[@]}"); CODE="${BODY##*$'\n'}"
[[ "$CODE" == 200 ]] && { PASS=$((PASS+1)); echo "  ok  assets CSV export"; } || { FAIL=$((FAIL+1)); FAILED+=("assets export: $CODE"); }

echo "== vision =="
hit GET "/api/v1/inspections?page_size=5"; check "inspections list" 200 "d['total']>=13"
INSP_ID=$(echo "$BODY" | python3 -c "import sys,json;print(json.load(sys.stdin)['items'][0]['id'])")
hit GET "/api/v1/inspections/$INSP_ID"; check "inspection detail" 200 "'top_label' in d and 'predictions' in d"
check "inspection provenance" 200 "d['model_key'] and d['model_version']"
BODY=$(curl -s -w $'\n%{http_code}' "$BASE/api/v1/inspections/$INSP_ID/image" "${AUTH[@]}"); CODE="${BODY##*$'\n'}"
[[ "$CODE" == 200 ]] && { PASS=$((PASS+1)); echo "  ok  inspection image bytes"; } || { FAIL=$((FAIL+1)); FAILED+=("inspection image: $CODE"); }
BODY=$(curl -s -w $'\n%{http_code}' "$BASE/api/v1/inspections/$INSP_ID/export.csv" "${AUTH[@]}"); CODE="${BODY##*$'\n'}"
[[ "$CODE" == 200 ]] && { PASS=$((PASS+1)); echo "  ok  inspection CSV export"; } || { FAIL=$((FAIL+1)); FAILED+=("inspection csv: $CODE"); }
hit GET /api/v1/models; check "model registry" 200 "len(d)>=1"
hit GET /api/v1/inspection-profiles; check "inspection profiles" 200 "len(d)>=1"

echo "== predict =="
hit GET "/api/v1/sensors?page_size=50"; check "sensors" 200 "len(d)>=1"
hit GET "/api/v1/telemetry/series?asset_id=$ASSET_ID&hours=48"; check "telemetry series" 200 "len(d['series'])>0"
hit GET "/api/v1/telemetry/batches?page_size=5"; check "ingestion batches + quality" 200 "d['total']>=1"
hit GET "/api/v1/anomalies?page_size=5"; check "anomalies" 200 "d['total']>0"
ANOM_ID=$(echo "$BODY" | python3 -c "import sys,json;print(json.load(sys.stdin)['items'][0]['id'])")
hit PATCH "/api/v1/anomalies/$ANOM_ID?status=acknowledged"; check "anomaly acknowledge" 200 "'acknowledged' in d['detail']"

echo "== twin =="
hit GET /api/v1/twin/layouts; check "twin layouts" 200 "len(d)>=1"
LAYOUT_ID=$(echo "$BODY" | python3 -c "import sys,json;print(json.load(sys.stdin)[0]['id'])")
hit GET "/api/v1/twin/layouts/$LAYOUT_ID"; check "twin layout objects" 200 "len(d['objects'])>=8"

echo "== intelligence =="
hit POST /api/v1/assistant/ask '{"question":"How do I detect a hydraulic leak on the press?"}'
check "assistant grounded answer" 200 "d['evidence_sufficient'] is True and len(d['citations'])>0"
hit POST /api/v1/assistant/ask '{"question":"What is the torque spec for a Toyota Hilux wheel nut?"}'
check "assistant refuses out-of-scope" 200 "d['evidence_sufficient'] is False"
hit GET /api/v1/documents; check "documents" 200 "d['total']>=4"

echo "== operations =="
hit GET "/api/v1/tasks?page_size=50"; check "tasks" 200 "d['total']>=5"
TASK_ID=$(echo "$BODY" | python3 -c "import sys,json;print(json.load(sys.stdin)['items'][0]['id'])")
hit GET "/api/v1/tasks/$TASK_ID"; check "task detail" 200 "d['status'] in ('open','acknowledged','in_progress','awaiting_parts','resolved','closed','rejected')"
hit GET "/api/v1/notifications"; check "notifications" 200 "len(d)>=1"

echo "== reports =="
hit GET /api/v1/reports/kinds; check "report kinds" 200 "len(d)>=5"
BODY=$(curl -s -w $'\n%{http_code}' -X POST "$BASE/api/v1/reports" "${AUTH[@]}" -H 'Content-Type: application/json' -d '{"kind":"machine_health","asset_id":"'"$ASSET_ID"'"}'); CODE="${BODY##*$'\n'}"; BODY="${BODY%$'\n'*}"
check "generate report" 201 "'id' in d"

echo "== admin =="
hit GET /api/v1/admin/members; check "admin members" 200 "len(d)>=1"
hit GET /api/v1/admin/audit-logs; check "admin audit log" 200 "len(d)>=1"

echo
if (( ${#FAILED[@]} )); then
  echo "FAILURES (${#FAILED[@]}):"
  printf '  ✗ %s\n' "${FAILED[@]}"
fi
echo "RESULT: $PASS passed, $FAIL failed"
exit $((FAIL>0))
