# Decisions

Log of choices made while building. Newest section last.

## Split from Dengue Alert (16 Nov 2026)

- **Why a new repo.** The idea changed. Dengue Alert was a data story about Belo Horizonte's 2024 season with a
  frozen demo. Radar Dengue is a tool: share your location and see the possible breeding sites and area risk
  traits within 500 m. Keeping both in one repo mixed two products.
- **Name:** Radar Dengue (`radar-dengue`), chosen by the owner.
- **What came over:**
  - `scanner/`: `scan.py` and `context.py` from `analyses/foci-scan/`, with paths and the User-Agent updated.
    The Esri tile cache was copied locally (gitignored), so BH scans reuse tiles instead of downloading again.
  - `research/el-nino/`: the El Niño and dengue analysis (old analyses A and E), plus a new `build.py` that
    makes the season table and chart. This is the evidence for the why-now.
  - `research/satellite/`: the write-ups of the satellite studies (detector, foci vs cases, hotspot
    hypotheses, trees and streams, other cities), without scripts or data.
  - `docs/narrative.md`: the why-now (El Niño, Health Ministry projection and sources), the Ministry's
    verbatim guidance, the principles, and what the scan can and cannot claim.
- **What stayed behind** in dengue-alert (github.com/Matheus-F-Scatolin/dengue-alert, private): the website and
  demo frozen on BH week 9 of 2024, designs B and C, the snapshot data and number checker, and the BH analyses
  (season replay, where it starts, six epidemics, 2019 vs 2024, forecast backtest), plus all scripts and data of
  the satellite studies. Look there when a write-up mentions a file that is not here.
- **Landing page:** starts from zero. Nothing of the old site's code was copied; the old palette and principles
  are described in `docs/narrative.md` as an option.
- **Repository:** private for now, by the owner's decision. The Hack Brasil 2026 rules ask for a new public
  GitHub repository, so it has to be made public before 30 Nov 2026, 23:59 Brasília. That is the owner's call.
