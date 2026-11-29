# Radar Dengue: the film

An 83.4 second film in two parts for the Hack Brasil 2026 submission. The submission video is part 1 of the film followed
by the demo screen recording (`tools/join.sh`, below); the film's closing card is not in it. The videos are not in git: the
submission video, its 720p copy and the demo recording are assets of the GitHub release [`film-v1`](https://github.com/Matheus-F-Scatolin/radar-dengue/releases/tag/film-v1). The picture comes from a path tracer and a small simulation engine written for it, the sound from numpy/scipy
synthesis. No AI image, video or audio models, no footage, HDRIs, texture images or recordings. Two things are not
computed here:

- The CT-scan mesh of a female *Aedes aegypti* already in the repo (`prototypes/7-tampa/mosquito.glb`: "Aedes
  aegypti - Adult female - CT Scan", etainproject, CC BY 4.0).
- The aerial image at the end (67.5 to 77.9 s): Esri World Imagery. The files committed in `demo/shared/` (`aerial.jpg`,
  `crops/18.jpg`, positions from `data.js`) and, around that square, 150 zoom-18 tiles committed in
  `video/assets/esri18/` (3.5 MB; owner, 29 Nov 2026), so the real map fills the frame through the whole turn. 119 of the tiles were
  already cached by earlier scans; the other 31 were fetched once for this (owner, round 8), about a tenth of one scan.
  This is the film's one exception to "no photographs" (owner, round 4). `tools/map.py` fetches nothing. While the image is on
  screen a small "Imagem: Esri World Imagery" sits in its corner, as in the demo; that is a term of use.

The film carries no credit lines (owner, 28 Nov 2026). The credits (mosquito CC BY 4.0, Esri World Imagery) live in
the submission text, not in the film; the Esri attribution over the map is the only one on screen.

The brief is `BRIEF.md`. The running notes of the making are in `work/LOG.md` (not in git).

## Rebuild

```bash
video/render.sh            # from the repository root; resumes, finished 30-frame segments are kept
```

Needs macOS with Metal ray tracing (written on an Apple M5, 16 GB), the Command Line Tools, ffmpeg and `uv`.
Blender is needed only if `work/mosquito.bin` is missing (one-off mesh conversion). The cards load three
Google Fonts (Fraunces, Inter, JetBrains Mono) at render time. Run the engine from the repository root.

Outputs in `out/` (gitignored, as is `work/`):

| File | What |
|---|---|
| `radar-dengue_submissao.mp4` | **The submission video** (the final cut, owner, 29 Nov 2026): part 1, a 1.2 s dissolve, the whole demo (`work/demo/out2/radar-demo-voz.mp4`, with its own end card); one loudnorm over the joined sound, -16 LUFS. Built by `tools/join.sh` (step 5 of `render.sh`) |
| `radar-dengue_submissao_720p.mp4` | Its upload copy, two-pass at 2.7 Mbps |
| `radar-dengue_parte1.mp4` | Start through the question and the answer over the map, 77.9 s |
| `radar-dengue_parte2_final.mp4` | The closing card, 5.5 s; starts from black |
| `radar-dengue.mp4` | The two parts joined without the demo, 83.4 s |
| `radar-dengue_720p.mp4` | Upload copy of the joined film, two-pass at 2.7 Mbps, 28 MB |
| `radar-dengue_v1.mp4`, `_v2.mp4`, `_v3.mp4`, `_v4.mp4`, `_v4_parte1.mp4` | Earlier cuts, kept (v3 = round 3, 50.0 s, old ending; v4 = the new ending before its polish) |
| `contact_sheet.jpg`, `stills/` | Review material |

Timeline (30 fps): cat 0-20 s, chase 20-29, bite 29-35, "Dias depois." 35-36, hospital 36-42, cards 42-51.5 (the
2024 numbers, then the 9-in-10 number, each with its source, then "Onde está nascendo a próxima?"), the cat again and
the pool 51.5-64.5, lift-off 64.5-68.5, real aerial image 67.5-77.9 (crossfade 67.7-68.3; the ring closes at 71.6 s, then
the outside goes dark and out of focus; the question from 72.7 s, "Agora você pode!" from 75.3 s), closing card 77.9-83.4.
In the submission video the demo dissolves in at 76.7-77.9 s instead of the closing card; the demo's own times then
run 76.7 s later.

The engine's clock does not know about the 2024 card (round 7): from the second walk on, the film runs 3.5 s behind it.
Times inside `sim.h`, `main.mm`, `timeline.json` and `stills.sh` are engine times (the second walk starts at 48 s there);
`tools/audio.py` adds the 3.5 s (`GAP`) to everything it places from the second walk on.

## How it works

| File | What it is |
|---|---|
| `src/base.h`, `src/mesh.h` | Vector maths, springs, noise; a modelling kit (boxes, lathes, tubes, surface nets over signed distance fields) |
| `src/world.h` | The world, built in about a second: the quintal (grass blades, banana plants, trees, pots, washing line, walls, house with a blue water tank, the tyre and its water), the varanda with a lower leg and a chinelo, the hospital corridor |
| `src/sim.h` | The simulation at 480 Hz: cat head (gait bob, sprung gaze, eyelids), the mosquito's flight, the chase camera (sprung anchor behind her), the feeding pose, larvae, washing on the line, the gurney and its drip stand |
| `src/render.metal` | The path tracer, compiled at run time: hardware ray tracing, sun and sky, procedural materials, thin-lens depth of field, water with refraction, cheap subsurface light on skin |
| `src/main.mm` | Host: acceleration structures (one per mesh, one instance list rebuilt per frame), the camera body (auto-exposure with a lagging iris, bloom, chromatic aberration, vignette, tone curve, grain), segment encoding through an ffmpeg pipe |
| `tools/convert_mosquito.py` | One-off Blender script: splits the scan into body, wings and hind legs |
| `tools/cards.py` | "Dias depois.", the two middle cards, the closing card, and two transparent overlays (the question, the Esri attribution), as HTML photographed frame by frame with Playwright |
| `tools/map.py` | The real aerial image, 67.5 to 77.9 s: crossfade from the render, zoom out to 2 km of frame width over real imagery to the frame's edges, the 500 m ring and the pool pins drawn the way the demo draws them, the question and the answer |
| `tools/join.sh` | The submission video: part 1 (0 to 77.9 s), a 1.2 s dissolve, the demo recording (`DEMO=path`, default `work/demo/out2/radar-demo-voz.mp4`, also in the release); one two-pass loudnorm over the joined sound; QC in `work/join/qc.txt` |
| `tools/audio.py` | All sound, placed from the simulation's exported timeline (steps, larvae dives, mosquito distance/pan/radial speed, wheel bumps) |
| `tools/stills.sh`, `tools/qc.sh` | Review stills; QC of the final file |

Things worth knowing:

- Motion blur is by time phases: 8 copies of the mosquito, each visible to rays of one phase through the instance
  mask. Metal honours only the low 8 mask bits, so 8 phases is the ceiling; fast moves strobe slightly.
- The shutter is 180 degrees: each frame integrates 8 of its 16 simulation steps. The hospital shot uses a full
  360 degree shutter plus a frame-persistence trail, a breathing softness and a little double vision.
- Every rendered frame is denoised in the host (`--dn 0` turns it off): two half-sample traces give a variance
  estimate, 24-sample albedo and normal passes guide an albedo-demodulated a-trous filter (5 iterations) with a
  firefly clamp. The sensor grain is added after it, at half the strength of the second cut and almost luma only.
- The ending returns to the same quintal with a small masonry pool that the first shots do not have: instances
  carry a `when` flag (early-only, late-only) and the hidden ones are moved out of the world. The murky water is
  absorption plus a constant in-scatter, keyed on position so the tyre water keeps its own look.
- The pool macro (about 56 to 61 s) looks along the surface from 2 cm up, so the top of the frame mirrors the sky
  and the bottom looks into the water. As the camera leans in (one blend value, `mac` in `main.mm`) the murk gets
  richer and fades with depth (closed-form integral in `render.metal`), the ripples get livelier and the larvae
  pick up a little skylight; the wide and top-down views keep the look they were rendered with. A row of nine
  larvae hangs across the plane of focus, each with a meniscus dimple where its siphon holds the surface.
- Clay roofs get tile rows, a deeper red and slope shading only as the camera rises above 1.5 m (the lift-off);
  from the cat's height they are as before.
- The square aerial image (zoom 19, 1.1 km) sits on a wider mosaic of zoom-18 tiles of the same capture, its edge
  feathered over 48 px; the frame never leaves real imagery (round 8; before, a blurred copy filled the corners and the
  square read as a loose tile turning). `map.py` places the tiles from the demo's own geometry (`aerial_square` in
  `api/server.py`): aerial pixel a sits at zoom-18 pixel (L19 + a * K19) / 2. Behind the question and the answer a soft
  dark plate fades the map, the ring and the pins, so nothing sits under the letters. The question fades out before the
  answer fades in; the two never overlap.
- The lift-off and the map are one move. The camera backs away from the larvae along its line of sight while it tilts
  down and turns, so the picture only ever shrinks. The log of the frame width follows one gamma-shaped rate from 4.7 cm
  to 1990 m (`mapLnW` in `sim.h`, `ln_w` in `tools/map.py`): it starts from rest, peaks near 2 s, keeps going through the
  crossfade and slows to a stop at 8.5 s. The camera's 138 degree turn to north-up runs over 7 s; the render does the
  first part and `map.py` turns the image for the rest. The pool's place on screen only moves outwards, to where it ends
  (431 px below the centre), so the house never leaves the frame.
- Once the 500 m ring is drawn, everything outside it darkens and goes out of focus, the way a scan reads; for the question the inside dims a
  little too.
- The match to the real image: the pool is modelled on pool 18 of the demo's example, a backyard pool beside a
  red-roofed house. Ours is 3.4 x 2.0 m, the real one about 4.35 x 2.7 m, so the map is drawn 1.279 times larger
  than true scale at the crossfade (a cheat nobody can see once the ring appears: ring and pins are placed in the
  image's own metres). The constants of `mapLnW`, `mapTurn` and the turn angle (`dA` in `simUp`, -2.41719 rad) are
  repeated in `tools/map.py`; the two must keep the same numbers.
- The real pool gets a pin and nothing else: no larvae, no label. The film's larvae are in the rendered pool.
- The cat's paw was tried and dropped (it filled the 3.7 cm wide macro frame and the fur read as a brush). What
  is left is the disturbance: ripples from just outside the frame, the larvae diving, a plop.
- The corridor signs ("EMERGÊNCIA", "RAIO-X") are a stroke font built as geometry (`strokeText` in `world.h`).
- The drip stand rides with the gurney and needs the same 8 time phases as the mosquito, or it smears.
- The mosquito's Doppler shift is physically under 1% at her speeds; the sound exaggerates it 12 times.
- The red of the fed abdomen uses a forward-scatter term (it brightens when seen against the sun), not volume
  scattering.
- The film shows no human beyond a lower leg, an ankle and a foot.

## Claims

Every number in the film carries its source under it:
- "2024, o pior ano de dengue já registrado no Brasil: mais de 6 milhões de casos prováveis, mais de 160 mil
  internações no SUS." Cases: 6,484,890 probable cases in 2024, the record of the national series (Health Ministry,
  Painel de Monitoramento das Arboviroses, data to 28 Dec 2024; see `docs/narrative.md`). Hospitalisations: 167,098
  SUS admissions for dengue (ICD-10 A90 and A91) with care in 2024, by place of residence (SIH/SUS, DATASUS TABNET,
  queried 29 Nov 2026 over the files Jan 2015 to Sep 2026). The previous high in that series was 72,146 (2015). It counts
  admissions, not people, and only the SUS; the card says "internações no SUS" for that reason.
- "9 em cada 10 fêmeas ... a até 500 m" (Maciel-de-Freitas & Lourenço-de-Oliveira, Rev Saúde Pública 2009, Rio de
  Janeiro). No risk percentages, no
forecasts; the pins are places to check and the word "foco" appears nowhere. The story is a dramatisation: one
bite does not imply one hospital stay, and the film does not say so in words.

## What was checked, what was not, what still looks wrong

Cut of 28 Nov 2026 (fourth): 1920x1080, 30 fps, 77.5 s (2325 frames), H.264 High yuv420p BT.709 at 24 Mbps, AAC
48 kHz stereo, 234 MB; the 720p copy is 27 MB. Render times on the M5, both jobs sharing the GPU for most of the
time: frames 0 to 1259 again at 32 samples with the denoiser, 3 h 21 min; frames 1440 to 1949 (the new ending)
at 32 samples, 1 h 46 min, about 13 s a frame. The map's 240 frames take a few minutes in Python. The polish of
the ending (round 5) re-rendered frames 1650 to 1949 in about 30 min, two jobs side by side.

Checked:
- Round 3: 640x360 crops at 100% before and after at 3, 8.5, 12.5, 16, 22, 33 and 39 s (`work/review/r3/`), and
  a 4 fps strip of 26 to 30.5 s before and after (the approach to the ankle and the cut to the bite).
- Round 4: stills of the pool (wide, macro, ripples, top-down), the paw tests, six frames across the crossfade,
  the render against the real crop at the same 40 m width, the last frame of part 1, the contact sheet
  (`work/review/r4/`, `out/contact_sheet.jpg`).
- Round 7 (the 2024 card): the card frames; the joined film against the round 6 cut (frames after the cards
  identical 3.5 s later; sound envelope of the second half correlates at r = 0.99 with a lag of exactly 3.5 s, the
  first half at r = 1.00 with no lag); QC as below, 2430 frames, 81.0 s, -16.8 LUFS, -3.0 dBTP.
- Round 8 (the answer, the wide map, the join with the demo): map frames across the turn and at the end, checked for
  a seam where the zoom-19 square meets the zoom-18 tiles (none seen at full size); stills across the dissolve. The
  submission video: 1920x1080, 30 fps, 5378 frames, 179.27 s, H.264 High yuv420p BT.709 at 13 Mbps, AAC 48 kHz stereo,
  300 MB; -16.0 LUFS integrated, -1.5 dBTP, LRA 8.3; black spans only where the film has them (none at the join); the
  sound runs on through the dissolve with no dip (-44 dB air, then the demo's music). The 720p copy is 63 MB. The film
  alone (83.4 s, 2502 frames): -16.8 LUFS, -2.8 dBTP. Previous outputs are in `work/out_r7/`.
- Round 5: the pool macro at 58.3 s before and after, full frame and 100% crop, the map's last frame and a new
  crossfade sheet (`work/review/r5/`).
- `ffprobe`: streams, frame counts (2160 + 165 = 2325; 2265 + 165 = 2430 since round 7), colour tags.
- Black spans: the eye-opening, the title second, around the middle cards, 0.2 s at the start of part 2.
- Frozen spans: only inside the cards.
- Loudness: -16.7 LUFS integrated, true peak -3.0 dBTP; the map (65 to 71.5 s, 68.5 to 75 s since round 7) sits near -45 dB RMS; silence on both
  sides of the 72.0 s join (75.5 s since round 7).

Not checked:
- Nobody has watched the file at speed with sound. Motion, flicker and sync were judged from stills, strips,
  the timeline numbers and level measurements.
- The denoised grass and washing line were compared in single crops, not frame to frame over a whole shot.
- No second machine, no phone screen, no loudspeakers. The sound was never heard by a person.

Still looks wrong:
- The pool macro is low in contrast, and the larvae are simple banded tubes: no head capsule, no bristles.
  Two small leaves and the thicker larvae appear at frame 1650, in the middle of the cat's walk (the frames
  before it were not rendered again); at that distance they are a few pixels.
- The crossfade: pool position, size and angle match and the red roof now sits close to the real one; the lawn
  is brighter than the real garden, the grey slabs with blue tanks have no counterpart, and the real image is
  soft for its first second (the source is about 0.55 m a pixel).
- The tile rows are regular, closer to corrugated sheet than to old clay tiles.
- The paw's shadow hardly shows: the pool lies in tree shade.
- From before: the denoised tyre water is slightly painterly, the corridor sign letters are rough, the lift-off
  from the water strobes for a few frames, the abdomen bands are very regular, the yard is tidy.

`render.sh` writes the QC numbers of a new render to `work/qc.txt`.
