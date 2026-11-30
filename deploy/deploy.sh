#!/usr/bin/env bash
# Build the image on Cloud Build and deploy Radar Dengue to Cloud Run. Safe to run again: each step skips what
# already exists. Read deploy/README.md first.
# Run from the repo root: bash deploy/deploy.sh
set -euo pipefail

PROJECT=${PROJECT:-radar-dengue-515913}
REGION=${REGION:-southamerica-east1}          # São Paulo: closest to the people who use it
SERVICE=${SERVICE:-radar-dengue}
REPO=radar
BUCKET="$PROJECT-scan-cache"
SA="$SERVICE-run@$PROJECT.iam.gserviceaccount.com"
IMAGE="$REGION-docker.pkg.dev/$PROJECT/$REPO/$SERVICE:$(git rev-parse --short HEAD)$(git diff --quiet || echo -dirty)"
G="gcloud --project $PROJECT --quiet"

for f in checkpoint_best_total.pth detector_meta.json; do
  for r in pools028 tanks028; do
    [[ -f scanner/detector/runs/$r/$f ]] || { echo "missing scanner/detector/runs/$r/$f: run scanner/detector/get_weights.sh"; exit 1; }
  done
done
ls scanner/cache/places/*.csv.gz >/dev/null 2>&1 || { echo "missing scanner/cache/places/*.csv.gz (Overture and PBH extracts, see scanner/places.py)"; exit 1; }

$G services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com storage.googleapis.com iam.googleapis.com

$G artifacts repositories describe $REPO --location $REGION >/dev/null 2>&1 ||
  $G artifacts repositories create $REPO --repository-format docker --location $REGION

# Scan cache: demo.json, aerial.jpg, crops and overlays of each finished scan. Private; served only through the API.
$G storage buckets describe gs://$BUCKET >/dev/null 2>&1 ||
  $G storage buckets create gs://$BUCKET --location $REGION --uniform-bucket-level-access --public-access-prevention

$G iam service-accounts describe $SA >/dev/null 2>&1 ||
  $G iam service-accounts create $SERVICE-run --display-name "Radar Dengue on Cloud Run"
$G storage buckets add-iam-policy-binding gs://$BUCKET --member serviceAccount:$SA --role roles/storage.objectUser >/dev/null

$G builds submit --tag "$IMAGE" --machine-type e2-highcpu-8 --timeout 40m .

# Detectors on a Modal GPU (deploy/modal_detector.py), with this instance's CPU as the fallback. On when the
# Secret Manager secrets modal-token-id and modal-token-secret exist (MODAL=0 turns it off); see deploy/README.md.
ENV="RADAR_CACHE=/mnt/cache,OMP_NUM_THREADS=8"
SET=()
if [[ ${MODAL:-1} != 0 ]] && $G secrets describe modal-token-id >/dev/null 2>&1; then
  for s in modal-token-id modal-token-secret; do
    $G secrets add-iam-policy-binding $s --member serviceAccount:$SA --role roles/secretmanager.secretAccessor >/dev/null
  done
  ENV="$ENV,RADAR_MODAL_APP=radar-detector"
  SET+=(MODAL_TOKEN_ID=modal-token-id:latest MODAL_TOKEN_SECRET=modal-token-secret:latest)
fi
# Google Maps (street map, place names, addresses, search as you type) when the secret google-maps-api-key
# exists (GOOGLE=0 turns it off); without it everything runs on OpenStreetMap. See deploy/README.md.
if [[ ${GOOGLE:-1} != 0 ]] && $G secrets describe google-maps-api-key >/dev/null 2>&1; then
  $G secrets add-iam-policy-binding google-maps-api-key --member serviceAccount:$SA \
    --role roles/secretmanager.secretAccessor >/dev/null
  SET+=(GOOGLE_MAPS_API_KEY=google-maps-api-key:latest)
fi
if (( ${#SET[@]} )); then SECRETS=(--set-secrets "$(IFS=,; echo "${SET[*]}")"); else SECRETS=(--clear-secrets); fi
echo "detectors: $([[ $ENV == *RADAR_MODAL_APP* ]] && echo 'Modal GPU, CPU fallback' || echo 'CPU')"
echo "maps: $([[ ${SET[*]-} == *GOOGLE* ]] && echo 'Google, OpenStreetMap fallback' || echo 'OpenStreetMap')"

# CPU stays on between requests (--no-cpu-throttling): a scan runs in a background thread while the page polls.
# One instance at most: scan jobs live in memory and one scan runs at a time.
$G run deploy $SERVICE --image "$IMAGE" --region $REGION --service-account $SA \
  --execution-environment gen2 --cpu 8 --memory 8Gi --no-cpu-throttling \
  --min-instances ${MIN_INSTANCES:-0} --max-instances 1 --concurrency 80 --timeout 300 \
  --add-volume name=cache,type=cloud-storage,bucket=$BUCKET --add-volume-mount volume=cache,mount-path=/mnt/cache \
  --set-env-vars "$ENV" "${SECRETS[@]}" \
  --allow-unauthenticated

$G run services describe $SERVICE --region $REGION --format 'value(status.url)'
