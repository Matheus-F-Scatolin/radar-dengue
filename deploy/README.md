# deploy: Radar Dengue on Google Cloud

One Cloud Run service runs everything `api/server.py` runs locally: the landing page (`/`, also at
`/landing/`), the app (`/demo/`) and the API with the
scanner and its two detectors. Project `radar-dengue-515913`, region `southamerica-east1` (São Paulo).
Public address since 30 Nov 2026: <https://radardengue.web.app/>, a Firebase Hosting site that sends every request
to this service. The service's own address, <https://radar-dengue-118125344609.southamerica-east1.run.app/>, still
works (live since 26 Nov 2026).

```bash
gcloud auth login
bash deploy/deploy.sh                 # MIN_INSTANCES=1 bash deploy/deploy.sh keeps one instance warm
```

The script enables the APIs, creates what is missing (Artifact Registry repo `radar`, bucket
`radar-dengue-515913-scan-cache`, service account `radar-dengue-run`), builds the image on Cloud Build and
deploys. It prints the service URL at the end. It takes 6 to 8 minutes: the whole image is built from scratch.

## Now: a static copy on Vercel (since 14 Dec 2026)

After the hackathon every Google Cloud resource above was deleted and the project's billing unlinked, so
radardengue.web.app is gone. A static copy runs on Vercel's free Hobby plan at <https://radar-dengue.vercel.app/>:
the landing page and the demo with only the bundled Venda Nova example, its street route and health units read from
`demo/shared/route.json` and `demo/shared/care.json` (saved from a local `api/server.py`). A new spot (location,
address, a tap on the map) opens a notice that the live scan is off. `deploy/vercel/build.sh` builds it in `dist/`;
the rest of this file describes the old Cloud Run setup, kept to bring it back.

```bash
bash deploy/vercel/build.sh && (cd dist && npx vercel deploy --prod --yes)
```

## Quick deploy, for code-only changes

```bash
bash deploy/quick.sh                  # HOSTING=0 skips emptying the Firebase CDN
```

About a minute. The Dockerfile has a `base` stage with everything that changes rarely (packages, numba cache,
detector weights, place extracts). `quick.sh` tags it `base-<hash of those inputs>` and builds it on Cloud Build
only when that tag is missing (`deploy/cloudbuild-base.yaml`, about 5 minutes). Then `deploy/push_app.py` puts the
code on top as one layer straight in Artifact Registry, with no Docker build: the same files the Dockerfile's last
stage copies, about 20 MB. `gcloud run services update --image` changes only the image and keeps every other
setting, so the service must have been set up once by `deploy.sh`; run `deploy.sh` again after changing a setting
in it. Last, a new Firebase Hosting release empties the CDN, so the change shows at once.

## Smoke check after a deploy

```bash
bash deploy/smoke.sh                  # BASE=<url> checks another address; SMOKE_SCAN=0 skips the cached scan
```

`quick.sh` and `deploy.sh` run it last. It fails when `/health` does not report this checkout's
`git rev-parse --short HEAD` (retried for about a minute), when `/demo/` or the bundled example does not load, or
when the cached scan at -19.817, -43.956 (580 m) does not answer 200 from the cache. It never starts a scan: `/scan`
is asked only after that point's files answer under `/scans/<key>/`. After bumping `DATA_V` in `api/server.py`
every cached scan is scanned again on request, so run it with `SMOKE_SCAN=0` that time.

## Before a deploy

The image needs two things that are not in git:

- the detector weights, `scanner/detector/runs/{pools028,tanks028}/{checkpoint_best_total.pth,detector_meta.json}`
  (`bash scanner/detector/get_weights.sh`);
- the place-register extracts, `scanner/cache/places/*.csv.gz` (Overture and the BH business register, built by
  `scanner/places.py`).

`.dockerignore` and `.gcloudignore` let exactly these through and keep the rest of `scanner/cache/` out.

## Detectors on a Modal GPU (optional)

The two detectors can run on a Modal GPU instead of the instance's CPU: about 15 to 20 s for a cold container
plus about 1.3 s of inference, against 60 to 120 s on the CPU. The scan falls back to the CPU on any Modal
failure (no token, app missing, no GPU within `RADAR_MODAL_TIMEOUT`, default 60 s), so the service works the same
without it. Details and the bench: `docs/decisions.md`, "The detectors on a Modal GPU".

```bash
modal deploy deploy/modal_detector.py          # MODAL_TOKEN_ID / MODAL_TOKEN_SECRET in the environment
printf %s "$MODAL_TOKEN_ID"     | gcloud secrets create modal-token-id     --data-file=- --project radar-dengue-515913
printf %s "$MODAL_TOKEN_SECRET" | gcloud secrets create modal-token-secret --data-file=- --project radar-dengue-515913
bash deploy/deploy.sh                           # sees the secrets, sets RADAR_MODAL_APP=radar-detector
```

- Use a Modal service-user token for Cloud Run, not a person's own token. Secret Manager must be enabled
  (`gcloud services enable secretmanager.googleapis.com`); `deploy.sh` grants the service account read access to
  the two secrets. `MODAL=0 bash deploy/deploy.sh` deploys without Modal and clears the secrets from the service.
- Redeploy the Modal app after changing `scanner/detector/infer.py`, the tile maths in `scanner/scan.py` or the
  weights: its image carries copies of them.
- Cost: about US$0.01 per scan on an A10G (a cold start, the call, then the container stops at once). The Modal
  workspace is paid; there is no free credit.
- The server log shows where the detectors ran, e.g. `detector: ... 6.4 s (modal NVIDIA A10)` or
  `(here (modal failed))`.

## Choices

- **One service, one instance at most** (`--max-instances 1`). Scan jobs and their live progress live in memory,
  and the server runs one scan at a time, so the page's polls must reach the instance that runs the scan.
- **CPU always on** (`--no-cpu-throttling`). A scan runs in a background thread between the page's polls; with
  request-based billing Cloud Run would starve it.
- **8 vCPU, 8 GiB, CPU only.** The detectors run on PyTorch's CPU build (the image skips CUDA). `OMP_NUM_THREADS=8`
  matches the vCPUs. Tested in the container on 26 Nov 2026 with 4 CPUs: the Venda Nova example took 295 s, 145 s
  of it in the detectors (about 110 s on a Mac with its GPU); peak memory 1.5 GB. On Cloud Run (8 vCPU, first deploy)
  the same scan took 381 s, 120 s of it in the detectors; the rest is imagery and open-data downloads. A GPU (Cloud Run L4) would cut the detectors to a few seconds but is not offered in São Paulo. On 27 Nov 2026 a GPU image (PyTorch cu132) was built for us-east4, but the project has no L4 quota there, and a request for one L4 without zonal redundancy was denied, so the service stays on CPU in São Paulo. Modal (above) is the GPU route instead.
- **Scan cache in Cloud Storage.** `RADAR_CACHE=/mnt/cache` is the bucket, mounted with Cloud Storage FUSE, so a
  finished scan survives restarts and new deploys. The bucket is private; its files reach people only through
  `/scans/...`, as locally.
- **Esri tiles stay in the container.** `scanner/cache/` is the instance's own disk (memory-backed on Cloud Run)
  and goes when the instance stops. Tiles never reach the bucket, the image or git.
- **Cold start.** With `--min-instances 0` the first visit after about 15 idle minutes waits for the container
  (the image is a few GB) and the landing page waits with it. Keep one instance warm while judges may look.

## The address: Firebase Hosting in front

Cloud Run cannot map a custom domain in `southamerica-east1`, so the short address is the Firebase Hosting site
`radardengue` in the same project, with one rewrite: every path goes to the Cloud Run service `radar-dengue`. It
was set up on 30 Nov 2026 with the Hosting REST API (no files uploaded); to set it again:

```bash
T=$(gcloud auth print-access-token); S=https://firebasehosting.googleapis.com/v1beta1/sites/radardengue
H=(-H "Authorization: Bearer $T" -H "x-goog-user-project: radar-dengue-515913" -H "Content-Type: application/json")
V=$(curl -s -X POST "${H[@]}" "$S/versions" \
  -d '{"config":{"rewrites":[{"glob":"**","run":{"serviceId":"radar-dengue","region":"southamerica-east1"}}]}}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["name"])')
curl -s -X PATCH "${H[@]}" -d '{"status":"FINALIZED"}' "https://firebasehosting.googleapis.com/v1beta1/$V?update_mask=status"
curl -s -X POST "${H[@]}" "$S/releases?versionName=$V"
```

`firebase.json` and `.firebaserc` at the repo root declare the same site, project and rewrite, so
`firebase deploy --only hosting` (Firebase CLI) sets the same thing; either way works. Its `public` folder,
`deploy/firebase-public/`, holds only a `.gitkeep` (ignored), so no files are uploaded, as with the REST setup.

- A new Cloud Run deploy needs nothing here: the rewrite follows the service.
- Firebase Hosting cuts a request at 60 s. No request waits that long: a scan and `/care` answer `202` at once and
  the page polls.
- Its CDN caches what the service marks cacheable (`static_cache` in `api/server.py`). The landing page and the
  demo's pages and code are `public`: pages and the demo's scripts and styles for 10 minutes at the CDN (5 in the
  browser), the landing's scripts, models and texture and the icons for an hour. The files are not fingerprinted,
  so after a deploy that changes them the old copies can show for up to that long; a new Hosting release (the
  commands above) empties the CDN at once. The bundled example in `demo/shared/` is `private, no-cache`, JSON
  `no-store`, tiles and scan images `private`, so no Esri pixel sits in a shared cache.
- The service gzips text files (pages, scripts, styles, JSON, the landing's models) for browsers that accept it;
  Firebase Hosting keys its cache on `Accept-Encoding` (its `Vary` header), so each kind is kept apart.
- A custom domain (e.g. a `.com.br`) can be added to the same site in the Firebase console.

## Cost (rough, Nov 2026 list prices)

Instance-based billing: under US$1 an hour while an instance is up (8 vCPU + 8 GiB in São Paulo; check the
pricing calculator). With `--min-instances 0` that is only while people use it, plus about 15 idle minutes after
the last visit; one warm instance all month is several hundred dollars, so keep it warm only around judging. Cloud Build,
Artifact Registry and the bucket are cents.

## Google Maps (optional)

With the Secret Manager secret `google-maps-api-key`, `deploy.sh` passes it as `GOOGLE_MAPS_API_KEY` and the
street map, place names, address search, addresses per place and search as you type come from Google, each
falling back to OpenStreetMap when Google fails. The key needs the Map Tiles API, Geocoding API and Places API
(New). `GOOGLE=0 bash deploy/deploy.sh` deploys without it.

```bash
grep -m1 '^GOOGLE_MAPS_API_KEY=' ~/.config/radar-dengue/.env | cut -d= -f2- | tr -d '\n' |
  gcloud secrets create google-maps-api-key --data-file=- --project radar-dengue-515913
bash deploy/deploy.sh                           # sees the secret and passes it to the service
```

## Daily caps on the Google APIs

Each Google API the key calls has a daily cap per project, so a leaked key or traffic that gets past the abuse
limits (`api/README.md`) stops at a known number of billed calls a day. Set on 12 Dec 2026 for
`radar-dengue-515913`; the per-minute defaults are unchanged. Above a cap Google refuses the call until its quota
day ends (midnight Pacific time): place names and address search fall back to OpenStreetMap (Nominatim, Photon),
a place's card keeps the nearest street instead of an address, and the Google street map shows no new tiles.

| API | Metric, daily limit (`1/d/{project}`) | Cap | Google's default | What one use costs |
|---|---|---|---|---|
| Map Tiles API | `tile.googleapis.com/twodtiles` | 25,000 | 100,000 | One map view asks 20 to 40 tiles through `/gmap/`, panning and zooming more; the browser keeps each for an hour. A visit that opens a few scans takes a few hundred to about a thousand. |
| Geocoding API | `geocoding-backend.googleapis.com/billable_default` | 5,000 | unlimited | One per new point named (`/place`, cached per rounded point), one per address search fallback (`/geocode`, cached), one per place whose card shows (`/address`, stored with the scan). The 11 scans cached locally on 12 Dec 2026 list 16 to 148 places, about 40 in the middle. |
| Places API (New), Autocomplete | `places.googleapis.com/AutocompletePlacesRequest` | 5,000 | unlimited | The page asks `/suggest` 250 ms after the last key, so a typed address takes about 5 to 15. |
| Places API (New), Place Details | `places.googleapis.com/GetPlaceRequest` | 1,000 | unlimited | One per picked suggestion (`/pick`), cached per place id. |

So a day holds about 25 visits that pan the street map, 30 scans with every card opened, and a few hundred
searches: more than judging needs, and far below what the abuse limits alone would let through (`/gmap/` allows
1,500 tiles a minute in all). Raise a cap the same way if a day of real use hits it.

The Cloud Quotas API (`gcloud beta quotas preferences`) is not enabled in the project, so the caps were set as
Service Usage consumer overrides, which needs only the Service Usage API. Google refuses a cut of more than 10%
unless that one check is skipped (`forceOnly=LIMIT_DECREASE_PERCENTAGE_TOO_HIGH`); the check against cutting below
current use still runs.

```bash
T=$(gcloud auth print-access-token); P=projects/radar-dengue-515913
H=(-H "Authorization: Bearer $T" -H "x-goog-user-project: radar-dengue-515913" -H "Content-Type: application/json")
cap() {   # service, metric, daily value
  curl -s -X POST "${H[@]}" -d "{\"overrideValue\":\"$3\"}" \
    "https://serviceusage.googleapis.com/v1beta1/$P/services/$1/consumerQuotaMetrics/${2//\//%2F}/limits/%2Fd%2Fproject/consumerOverrides?forceOnly=LIMIT_DECREASE_PERCENTAGE_TOO_HIGH"
}
cap tile.googleapis.com              tile.googleapis.com/twodtiles                      25000
cap geocoding-backend.googleapis.com geocoding-backend.googleapis.com/billable_default  5000
cap places.googleapis.com            places.googleapis.com/AutocompletePlacesRequest    5000
cap places.googleapis.com            places.googleapis.com/GetPlaceRequest              1000
# check: effective daily limits and overrides
curl -s "${H[@]}" "https://serviceusage.googleapis.com/v1beta1/$P/services/places.googleapis.com/consumerQuotaMetrics?view=FULL"
```

A cap that already exists is changed with `PATCH` on its `.../consumerOverrides/<id>` (the id is in the check's
output) and removed with `DELETE`. With the gcloud alpha component installed, the same is
`gcloud alpha services quota update --consumer=projects/radar-dengue-515913 --service=tile.googleapis.com
--metric=tile.googleapis.com/twodtiles --unit='1/d/{project}' --value=25000 --force`. In the console:
APIs & Services, the API (Map Tiles API, Geocoding API, Places API (New)), Quotas & System Limits, filter by
"per day", then edit the row and enter the cap.

## Limits

- Esri World Imagery is for the prototype (`AGENTS.md`). A public URL lets anyone start scans; scans run one at a
  time, which keeps tile requests to one small area at once, but a product needs licensed imagery.
- The public OSRM, Nominatim, Photon and Overpass servers are for light use.
- Abuse limits (`api/README.md`, "Abuse limits") are per instance and in memory, which `--max-instances 1` makes
  exact. Which `X-Forwarded-For` entry is the client behind Firebase Hosting is not documented by Google; after a
  deploy, `curl -s https://radardengue.web.app/health` should say `"client": "cdn"` and a direct
  `curl -s <run.app URL>/health` `"client": "direct"`. If the public address says `direct`, every visitor would
  share one key: set `RADAR_CLIENT_HOPS=1` on the service (`gcloud run services update radar-dengue --region
  southamerica-east1 --update-env-vars RADAR_CLIENT_HOPS=1`). A custom domain needs its origin in `RADAR_ORIGINS`.
- The privacy rules in `api/README.md` hold on Cloud Run: the server logs paths only, never query strings.
  Cloud Run's own request log does record full URLs, which carry the rounded point (3 decimals, about 110 m).
