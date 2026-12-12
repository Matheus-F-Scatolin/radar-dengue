#!/usr/bin/env bash
# Download the two detector models the scanner uses (pools028, tanks028) from the GitHub release. About 255 MB.
# Uses the GitHub CLI when it is installed and signed in (gh auth login); otherwise plain curl, since the
# release is public.
# Run: bash scanner/detector/get_weights.sh
set -euo pipefail
TAG=detector-weights-v1
REPO=Matheus-F-Scatolin/radar-dengue
RUNS=(pools028 tanks028)
FILES=(checkpoint_best_total.pth detector_meta.json)
HERE="$(cd "$(dirname "$0")" && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  gh release download "$TAG" --repo "$REPO" --dir "$TMP"
else
  echo "gh missing or not signed in: downloading with curl"
  URL="https://github.com/$REPO/releases/download/$TAG"
  curl -fsSL -o "$TMP/SHA256SUMS" "$URL/SHA256SUMS"
  for run in "${RUNS[@]}"; do
    for f in "${FILES[@]}"; do
      curl -fL --retry 3 -o "$TMP/$run-$f" "$URL/$run-$f"
    done
  done
fi

if command -v shasum >/dev/null 2>&1; then
  (cd "$TMP" && shasum -a 256 -c SHA256SUMS)
else
  (cd "$TMP" && sha256sum -c SHA256SUMS)
fi
for run in "${RUNS[@]}"; do
  mkdir -p "$HERE/runs/$run"
  for f in "${FILES[@]}"; do
    mv "$TMP/$run-$f" "$HERE/runs/$run/$f"
  done
done
echo "Detector weights in $HERE/runs/pools028 and $HERE/runs/tanks028"
