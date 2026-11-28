# Radar Dengue: the film

A 50 second film for the Hack Brasil 2026 submission. Every pixel and every sound is computed by code written for
it: a path tracer and a small simulation engine for the picture, numpy/scipy synthesis for the sound. No AI image,
video or audio models, no photographs, footage, HDRIs, texture images or recordings. The one asset is the CT-scan
mesh of a female *Aedes aegypti* already in the repo (`prototypes/7-tampa/mosquito.glb`: "Aedes aegypti - Adult
female - CT Scan", etainproject, CC BY 4.0), credited on the end card.

The brief is `BRIEF.md`. The running notes of the making are in `work/LOG.md` (not in git).

## Rebuild

```bash
video/render.sh            # from the repository root; resumes, finished 30-frame segments are kept
```

Needs macOS with Metal ray tracing (written on an Apple M5, 16 GB), the Command Line Tools, ffmpeg and `uv`.
Blender is needed only if `work/mosquito.bin` is missing (one-off mesh conversion). The end card loads three
Google Fonts (Fraunces, Inter, JetBrains Mono) at render time.

Outputs: `out/radar-dengue.mp4` (master), `out/radar-dengue_720p.mp4` (crf 24, made by hand from the master),
`out/radar-dengue_v1.mp4` (the first cut, kept), `out/contact_sheet.jpg`, `out/stills/`. Both `work/` and `out/` are gitignored.
The delivered cut of 28 Nov 2026 (`radar-dengue.mp4`, 162 MB, SHA-256 starting `248747276e11`) is kept in `video/out/` of the
main checkout, not in git.

## How it works

| File | What it is |
|---|---|
| `src/base.h`, `src/mesh.h` | Vector maths, springs, noise; a modelling kit (boxes, lathes, tubes, surface nets over signed distance fields) |
| `src/world.h` | The world, built in about a second: the quintal (grass blades, banana plants, trees, pots, washing line, walls, house with a blue water tank, the tyre and its water), the varanda with a lower leg and a chinelo, the hospital corridor |
| `src/sim.h` | The simulation at 480 Hz: cat head (gait bob, sprung gaze, eyelids), the mosquito's flight, the chase camera (sprung anchor behind her), the feeding pose, larvae, washing on the line, the gurney and its drip stand |
| `src/render.metal` | The path tracer, compiled at run time: hardware ray tracing, sun and sky, procedural materials, thin-lens depth of field, water with refraction, cheap subsurface light on skin |
| `src/main.mm` | Host: acceleration structures (one per mesh, one instance list rebuilt per frame), the camera body (auto-exposure with a lagging iris, bloom, chromatic aberration, vignette, tone curve, grain), segment encoding through an ffmpeg pipe |
| `tools/convert_mosquito.py` | One-off Blender script: splits the scan into body, wings and hind legs |
| `tools/cards.py` | "Dias depois." and the end card, as HTML photographed frame by frame with Playwright |
| `tools/audio.py` | All sound, placed from the simulation's exported timeline (steps, larvae dives, mosquito distance/pan/radial speed, wheel bumps) |
| `tools/stills.sh`, `tools/qc.sh` | Review stills; QC of the final file |

Things worth knowing:

- Motion blur is by time phases: 8 copies of the mosquito, each visible to rays of one phase through the instance
  mask. Metal honours only the low 8 mask bits, so 8 phases is the ceiling; fast moves strobe slightly.
- The shutter is 180 degrees: each frame integrates 8 of its 16 simulation steps. The hospital shot uses a full
  360 degree shutter plus a frame-persistence trail, a breathing softness and a little double vision.
- Frames 420 to 1049 (water macro, chase, bite) are denoised in the host (`--dn 0` turns it off): two half-sample
  traces give a variance estimate, 24-sample albedo and normal passes guide an albedo-demodulated a-trous filter
  (5 iterations) with a firefly clamp. The sensor grain is added after it, so the grain is the camera's, not the
  path tracer's.
- The corridor signs ("EMERGÊNCIA", "RAIO-X") are a stroke font built as geometry (`strokeText` in `world.h`).
- The drip stand rides with the gurney and needs the same 8 time phases as the mosquito, or it smears.
- The mosquito's Doppler shift is physically under 1% at her speeds; the sound exaggerates it 12 times.
- The red of the fed abdomen uses a forward-scatter term (it brightens when seen against the sun), not volume
  scattering.
- The film shows no human beyond a lower leg, an ankle and a foot.

## Claims

The one number on the end card ("9 em cada 10 fêmeas ... a até 500 m") carries its source next to it
(Maciel-de-Freitas & Lourenço-de-Oliveira, Rev Saúde Pública 2009, Rio de Janeiro). No risk percentages, no
forecasts; the tyre is "um lugar para checar". The story is a dramatisation: one bite does not imply one
hospital stay, and the film does not say so in words.

## What was checked, what was not, what still looks wrong

Render of 28 Nov 2026, second cut: 1920x1080, 30 fps, 50.0 s (1500 frames), H.264 High yuv420p BT.709 at
26 Mbps, AAC 48 kHz stereo, 162 MB; the 720p copy is 26 MB. The first cut took 3 h 35 min for 1260 frames at
48 samples per pixel. The polish round re-rendered frames 420 to 1049 (40 samples, denoised) and 1080 to 1259
(hospital, 40 samples) in 2 h 15 min of wall time, both jobs sharing the GPU (about 9 to 17 s a frame); frames
0 to 419 are still the first cut's 48-sample frames. `render.sh` from scratch renders everything at one sample
count (default 48) with the denoiser on for frames 420 to 1049.

Checked:
- Stills along the whole film at 960x540, three rounds, then a 480x270 animatic, then two director's reviews.
- After the polish round: the contact sheet of the final file, a 15-frame sheet of the hospital shot, four
  consecutive frames and a frame difference of the water macro (no boiling; only the mosquito changes), and
  full-size stills of the bite and the end card.
- `ffprobe`: streams, frame count, colour tags as above.
- Black frames: the eye-opening (0 to 0.43 s), the title second (35 to 36 s), the two blinks on the gurney and
  the end card's dark spans.
- Frozen frames: only inside the title and the end card.
- Loudness: -16.1 LUFS integrated, true peak -1.9 dBTP.

Not checked:
- Nobody has watched the final file at speed with sound; motion and sound sync were judged from stills, sheets,
  the timeline numbers and level measurements per second.
- The denoised chase and bite were not compared frame to frame for flicker, only the water macro.
- No second machine, no phone screen, no loudspeakers.
- The audio was not listened to by a person: the bem-te-vi, the dog, the cicadas, the PA chime and the door are
  built from descriptions.

Still looks wrong:
- The denoised water is slightly painterly up close, and a few red specks survive next to the wings in the bite.
- The corridor sign letters are stroke-built and a little rough; the troffers keep a faint yellow fringe.
- The drip bag stays in frame for the whole corridor shot; it reads, but it competes with the sign as it passes.
- The lift-off from the water strobes for a few frames (8 motion-blur phases).
- The fed abdomen is darker and blotchier now, but the pale bands are still very regular.
- The yard is tidy and a little saturated; the tyre lettering does not read.

`render.sh` writes the QC numbers of a new render to `work/qc.txt`.
