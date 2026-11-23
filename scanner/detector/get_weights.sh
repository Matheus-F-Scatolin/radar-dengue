#!/usr/bin/env bash
# Download the two detector models the scanner uses (pools028, tanks028) from the GitHub release.
# Needs the GitHub CLI signed in with access to the repo (gh auth login). About 255 MB.
# Run: bash scanner/detector/get_weights.sh
set -euo pipefail
TAG=detector-weights-v1
REPO=Matheus-F-Scatolin/radar-dengue
HERE="$(cd "$(dirname "$0")" && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

gh release download "$TAG" --repo "$REPO" --dir "$TMP"
(cd "$TMP" && shasum -a 256 -c SHA256SUMS)
for run in pools028 tanks028; do
  mkdir -p "$HERE/runs/$run"
  for f in checkpoint_best_total.pth detector_meta.json; do
    mv "$TMP/$run-$f" "$HERE/runs/$run/$f"
  done
done
echo "Detector weights in $HERE/runs/pools028 and $HERE/runs/tanks028"
