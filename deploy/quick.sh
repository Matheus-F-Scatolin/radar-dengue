#!/usr/bin/env bash
# Fast deploy for a code-only change, about a minute instead of six to eight. Needs a service already set up
# by deploy/deploy.sh: it changes only the image and keeps every other setting (env, secrets, volumes, limits).
# Run from the repo root: bash deploy/quick.sh          (HOSTING=0 skips emptying the Firebase CDN)
#
# 1. The base image (Dockerfile, stage "base") is tagged with a hash of what goes into it. It is built on Cloud
#    Build only when that tag is missing: after a change to the Dockerfile, requirements.txt, weights or extracts.
# 2. deploy/push_app.py puts the code on top as one layer, straight in Artifact Registry (about 25 MB sent).
# 3. Cloud Run gets the new image; then a new Firebase Hosting release empties its CDN, so the change shows at once.
# 4. deploy/smoke.sh checks the live service: /health reports this commit, the example and a cached scan load.
set -euo pipefail

PROJECT=${PROJECT:-radar-dengue-515913}
REGION=${REGION:-southamerica-east1}
SERVICE=${SERVICE:-radar-dengue}
REG="$REGION-docker.pkg.dev/$PROJECT/radar"
G="gcloud --project $PROJECT --quiet"
t0=$SECONDS

W=scanner/detector/runs
for f in $W/{pools028,tanks028}/{checkpoint_best_total.pth,detector_meta.json}; do
  [[ -f $f ]] || { echo "missing $f: run scanner/detector/get_weights.sh"; exit 1; }
done
ls scanner/cache/places/*.csv.gz >/dev/null 2>&1 || { echo "missing scanner/cache/places/*.csv.gz"; exit 1; }

HASH=$( { sed '/^FROM base$/,$d' Dockerfile; cat requirements.txt .dockerignore \
          $W/{pools028,tanks028}/{checkpoint_best_total.pth,detector_meta.json} scanner/cache/places/*; } |
        shasum -a 256 | cut -c1-12)
BASE="$REG/$SERVICE:base-$HASH"
if ! $G artifacts docker images describe "$BASE" >/dev/null 2>&1; then
  echo "base image $HASH missing: building it on Cloud Build (about 5 min, only when its inputs change)"
  $G builds submit --config deploy/cloudbuild-base.yaml --substitutions "_IMAGE=$BASE" .
fi

# Same commit label as deploy.sh: the image tag and RADAR_COMMIT, which /health shows.
COMMIT="$(git rev-parse --short HEAD)$(git diff --quiet HEAD -- 2>/dev/null || echo -dirty)"
IMAGE=$(python3 -I deploy/push_app.py "$BASE" "$REG/$SERVICE:$COMMIT" "RADAR_COMMIT=$COMMIT")
echo "image: $IMAGE"

$G run services update $SERVICE --region $REGION --image "$IMAGE"

if [[ ${HOSTING:-1} != 0 ]]; then
  T=$(gcloud auth print-access-token); S=https://firebasehosting.googleapis.com/v1beta1/sites/radardengue
  H=(-H "Authorization: Bearer $T" -H "x-goog-user-project: $PROJECT" -H "Content-Type: application/json")
  V=$(curl -sf -X POST "${H[@]}" "$S/versions" \
    -d "{\"config\":{\"rewrites\":[{\"glob\":\"**\",\"run\":{\"serviceId\":\"$SERVICE\",\"region\":\"$REGION\"}}]}}" |
    python3 -c 'import sys,json;print(json.load(sys.stdin)["name"])')
  curl -sf -X PATCH "${H[@]}" -d '{"status":"FINALIZED"}' \
    "https://firebasehosting.googleapis.com/v1beta1/$V?update_mask=status" >/dev/null
  curl -sf -X POST "${H[@]}" "$S/releases?versionName=$V" >/dev/null
  echo "Firebase Hosting: new release, CDN emptied"
fi
bash deploy/smoke.sh   # reads /health, the example and one cached scan; starts no scan
echo "done in $((SECONDS - t0)) s"
