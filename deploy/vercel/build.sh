#!/usr/bin/env bash
# A static copy of the site for Vercel's free Hobby plan, with no scanner behind it (the Cloud Run service was shut
# down on 14 Dec 2026): the landing page at /, the demo at /demo/ with only the bundled Venda Nova example. A new spot
# gets a notice that the live scan is off (window.RADAR_STATIC in demo/app.js). Output in dist/ (gitignored).
#
#   bash deploy/vercel/build.sh                      # URL=https://<name>.vercel.app sets the address in the pages
#   (cd dist && npx vercel deploy --prod --yes)       # dist/.vercel links it to the Vercel project radar-dengue
set -euo pipefail
cd "$(dirname "$0")/../.."
URL=${URL:-https://radar-dengue.vercel.app}
OUT=dist
# keep dist/.vercel, the link to the Vercel project; drop everything else
mkdir -p "$OUT" && find "$OUT" -mindepth 1 -maxdepth 1 ! -name .vercel -exec rm -rf {} +
mkdir -p "$OUT/landing" "$OUT/demo"

# The same kinds of file api/server.py serves from landing/ and demo/ (STATIC_EXT), plus the example's JSON
copy() {   # from, to
  (cd "$1" && find . -type f \( -name '*.html' -o -name '*.css' -o -name '*.js' -o -name '*.svg' -o -name '*.png' \
    -o -name '*.jpg' -o -name '*.jpeg' -o -name '*.webp' -o -name '*.ico' -o -name '*.glb' -o -name '*.woff2' \
    -o -path './shared/*.json' \) -print0) |
    while IFS= read -r -d '' f; do mkdir -p "$2/$(dirname "$f")"; cp "$1/$f" "$2/$f"; done
}
copy landing "$OUT/landing"
copy demo "$OUT/demo"
cp landing/index.html "$OUT/index.html"   # its <base href="/landing/"> keeps its files on /landing/
cp site/404.html site/robots.txt site/sitemap.xml site/llms.txt "$OUT/"

printf 'window.RADAR_STATIC = true;\n' > "$OUT/demo/static.js"
sed -i '' 's#<script src="shared/data.js"></script>#<script src="static.js"></script>\n<script src="shared/data.js"></script>#' \
  "$OUT/demo/index.html"
grep -q 'src="static.js"' "$OUT/demo/index.html"

# The pages name their own address (canonical, og:url, sitemap, and en.js so its keys still match); radardengue.web.app is gone
HOST=${URL#https://}
find "$OUT" -type f \( -name '*.html' -o -name '*.txt' -o -name '*.xml' -o -name 'en.js' \) -print0 |
  xargs -0 sed -i '' -e "s#https://radardengue.web.app#$URL#g" -e "s#radardengue.web.app#$HOST#g"

# trailingSlash: /demo goes to /demo/, so the demo's relative URLs (shared/data.js) resolve
cat > "$OUT/vercel.json" <<'EOF'
{
  "trailingSlash": true,
  "headers": [
    {"source": "/(.*)", "headers": [
      {"key": "X-Content-Type-Options", "value": "nosniff"},
      {"key": "Referrer-Policy", "value": "strict-origin-when-cross-origin"},
      {"key": "Permissions-Policy", "value": "geolocation=(), camera=(), microphone=()"}
    ]}
  ]
}
EOF
echo "built $OUT for $URL: $(du -sh "$OUT" | cut -f1)"
