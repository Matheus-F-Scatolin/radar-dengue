#!/usr/bin/env bash
# Smoke check of the live service, run at the end of deploy/quick.sh and deploy/deploy.sh (or by hand:
# bash deploy/smoke.sh). It reads only what is already there and never starts a scan, so it loads neither GeoSampa
# nor Esri:
#   1. /health answers ok and its commit is this checkout's `git rev-parse --short HEAD` (retried for about a
#      minute while Cloud Run moves traffic to the new revision);
#   2. the bundled example (/demo/shared/data.js) and the app page (/demo/) load;
#   3. one cached scan answers: its files are checked under /scans/<key>/ first, and /scan is asked only when they
#      are there, so the answer comes from the cache. A scan cached by an older data version (api/server.py DATA_V)
#      would be scanned again: after bumping DATA_V, run with SMOKE_SCAN=0.
# BASE picks another address (default the public one); SMOKE_LAT, SMOKE_LON, SMOKE_R pick the cached point.
set -euo pipefail

BASE=${BASE:-https://radardengue.web.app}
LAT=${SMOKE_LAT:--19.817}
LON=${SMOKE_LON:--43.956}
R=${SMOKE_R:-580}
KEY="${LAT}_${LON}_${R}m"
fail() { echo "smoke: FAIL: $*" >&2; exit 1; }
json() { python3 -I -c "import sys, json; d = json.load(sys.stdin); print($1)"; }

want=$(git rev-parse --short HEAD)
got=""
for _ in $(seq 1 12); do
  got=$(curl -sf --max-time 15 "$BASE/health" | json 'd.get("commit", "") if d.get("ok") else ""' || true)
  [[ $got == "$want" || $got == "$want-dirty" ]] && break
  sleep 5
done
[[ $got == "$want" || $got == "$want-dirty" ]] || fail "/health commit is '${got:-no answer}', HEAD is $want"
[[ $got == "$want-dirty" ]] && echo "smoke: warning: deployed from a dirty tree ($got)"
echo "smoke: /health ok, commit $got"

code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$BASE/demo/")
[[ $code == 200 ]] || fail "/demo/ answered $code"
example=$(curl -sf --max-time 20 "$BASE/demo/shared/data.js" || true)
[[ $example == *$'\nwindow.DEMO = {'* ]] || fail "the bundled example did not load"
echo "smoke: /demo/ and the bundled example load"

if [[ ${SMOKE_SCAN:-1} == 0 ]]; then
  echo "smoke: cached scan skipped (SMOKE_SCAN=0)"
else
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 "$BASE/scans/$KEY/low.png")
  [[ $code == 200 ]] || fail "no cached scan at $KEY (/scans/$KEY/low.png answered $code); pick a cached point with SMOKE_LAT, SMOKE_LON, SMOKE_R"
  out=$(curl -s -w '\n%{http_code}' --max-time 60 "$BASE/scan?lat=$LAT&lon=$LON&radius=$R")
  code=${out##*$'\n'}
  [[ $code == 200 ]] || fail "/scan at the cached point answered $code (202 means it scanned again: was DATA_V bumped?)"
  n=$(printf '%s' "${out%$'\n'*}" | json 'len(d["sites"])')
  echo "smoke: cached /scan ok ($n places)"
fi
echo "smoke: all good"
