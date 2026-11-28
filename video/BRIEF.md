# Radar Dengue film: brief

A 45 to 50 second film for the Hack Brasil 2026 submission of Radar Dengue (track Saúde & bem-estar). It must
look like real footage and be computed by code, in the manner of BubbleBrain's "Cat Garden"
(github.com/BubbleBrainBB/awesome-fable-5.2/tree/main/cat-garden) and Moritz Kremb's robovac-pov: a path tracer
written for this film, simulated camera and motion, synthesised sound. The aim is a film that a hackathon jury
watches twice.

Read `../README.md` and `../docs/narrative.md` first for what Radar Dengue is and what it may claim.

## Story

A quintal (back yard) in a Brazilian city, a hot summer afternoon, the sun about 30 degrees up. The camera is
first a cat's eyes, then it follows the mosquito.

| Time (about) | Shot | What happens |
|---|---|---|
| 0–14 s | Cat POV, one continuous shot | Opens on the cat's eyes opening from black (curved eyelid masks, as in Cat Garden). The cat walks through the long grass of the yard (eye height 18–22 cm, gait bob, gaze springs). Things a real quintal has: a cracked concrete path edge, a painted wall, banana leaves and a few potted plants, a washing line, a blue fibreglass water tank on the slab roof in the distance. Half sunk in the grass is an old car tyre holding rain water. The cat slows, stalks, and leans in over the tyre's rim. |
| 14–20 s | Same shot, macro | In the dark water: larvae (wrigglers) hanging from the surface and jerking down. On the surface, an adult female *Aedes aegypti* that has just emerged: black, the white lyre on the thorax, white bands on the legs. The focus pulls in to 6–8 cm. The cat sniffs. The mosquito lifts off with its whine; the cat's head follows it up into the bright sky, auto-exposure blows out. |
| 20–29 s | Cut. Chase camera | A camera a few centimetres behind and beside the mosquito (like an FPV drone) flies with her: low over the grass, past the potted plants, under the washing line, towards the shaded varanda where someone sits. Only a lower leg, a bare ankle and a chinelo on the tiled floor are seen. Never a face or a whole body. |
| 29–35 s | Macro, the bite | Skin fills the frame (pores, fine hairs, soft subsurface light). She lands, legs spread, the hind pair raised the way *Aedes* holds them, the proboscis goes in, the translucent abdomen swells and turns red. The whine stops. Silence, then a heartbeat. |
| 35–36 s | Black | Title, small: "Dias depois." |
| 36–42 s | Patient POV | Lying on a hospital gurney pushed down a corridor: ceiling tiles and fluorescent lights pass overhead, motion blur, a feverish slow focus breathing in and out, the edge of a drip bag at the side of the frame. Heart monitor beeps. |
| 42–50 s | End card | Cut to black on a monitor beep. Copy below. |

Cuts are allowed (the story has four places); within each shot the camera is continuous. Fades only at the very
start and into the end card.

## End card (Brazilian Portuguese, exact meaning; wording may be tightened)

1. "Ela nasceu a poucos metros daqui."
2. "9 em cada 10 fêmeas de *Aedes aegypti* ficaram a até 500 m de onde foram soltas." with the source in small
   type underneath: "Maciel-de-Freitas & Lourenço-de-Oliveira, Rev Saúde Pública 2009 (Rio de Janeiro)".
3. "RADAR DENGUE" and "Veja os lugares para checar nos seus 500 m."
4. Credit line, small: the mosquito model credit (below), and "Imagem e som gerados por código."

Rules for the copy (from `../AGENTS.md`): no risk percentages, no forecasts, every number names its source, a
detected place is "um lugar para checar", never "um foco". Brand: background #0A0908, ink #F3EFE8, heat orange
#E8501F / #FF8A3D, water teal #3FC1C9; type Fraunces (serif titles), Inter (sans), JetBrains Mono (labels), as in
`../prototypes/7-tampa/style.css`. Rendering the end card in HTML with Playwright's Chromium (installed) and
those Google Fonts is fine.

## Assets and rules

- No AI image, video or audio models. No photos, footage, HDRIs, texture images or sound recordings.
- Everything in the scene is procedural code, with one allowed exception: the mosquito. A real micro-CT scan of
  a female *Aedes aegypti* is already in the repo as `../prototypes/7-tampa/mosquito.glb` (Draco-compressed,
  about 430 kB, 1 unit = head to abdomen tip, head towards +X). Objects: MosqBody, WingL, WingR, LegHindL,
  LegHindR; vertex attribute `_mark` is a signed distance to the white scale pattern (0.5 is the edge; threshold
  it per hit for crisp bands and the lyre). See `../prototypes/7-tampa/build_mosquito.py` and how
  `../prototypes/7-tampa/app.js` shades it. You may use Blender 5.2 headless
  (`/Applications/Blender.app/Contents/MacOS/Blender -b`) once to convert it to an uncompressed format your
  engine reads. Credit on the end card: "Mosquito: 'Aedes aegypti - Adult female - CT Scan', etainproject,
  CC BY 4.0". Use it, or build a better one procedurally if you can; the macro shots must hold up at 1080p.
- No other Blender, game engine or 3D software. ffmpeg only encodes and muxes.
- Cat Garden and robovac-pov have no licence: read them for method, write all code new.
- Output: 1920x1080, 30 fps, H.264 High yuv420p (BT.709) + AAC 48 kHz stereo, around 20–30 Mbps.

## Sound (all synthesised)

A Brazilian summer afternoon: cicadas (cigarras) in waves, a bem-te-vi calling, a distant dog, faint street
sound; the cat's footsteps in grass; water lapping in the tyre. The female *Aedes* whine (wingbeat about
450–600 Hz with harmonics) with Doppler and panning from the simulation, loud and close in the chase. A sharp
cut to silence at the bite, then a heartbeat; hospital ambience, wheels on the floor, the monitor beep carrying
into the end card. No music, no voice.

## Machine and budget

Apple M5, 16 GB unified memory, macOS SDK 26.5, clang, ffmpeg, Python 3.13 via `uv`, Playwright Chromium. The
GPU is shared with nothing else at the moment. Keep the full render under about 3 hours. Watch memory: 16 GB,
not the 36–64 GB of the reference machines.

## References

- Cat Garden, the film this one is modelled on (the X post by @BubbleBrain is this film):
  github.com/BubbleBrainBB/awesome-fable-5.2/tree/main/cat-garden (read, do not copy).
- robovac-pov, a second film made the same way, with hardware ray tracing and a filtered bounce-light grid:
  github.com/moritzkremb/robovac-pov; its PROMPT.md is the distilled method.

## How to work (from what made the reference films good)

- Light and camera behaviour decide "real" long before object detail: sun with soft shadows, sky, bounce light,
  leaves that transmit light, a physical lens (wide stereographic, depth of field, 180° shutter), lagging
  auto-exposure from a metering pre-pass, glare, slight chromatic aberration, vignette, grain worse in the dark.
- Motion is simulated (springs, gait phase, acceleration limits), not keyframes with sine waves.
- Stills first, along the whole film, looked at by you; then a low-resolution animatic; then the full render in
  resumable segments. Debug views when something looks wrong.
- QC: contact sheet, ffprobe, black and frozen frame detection, loudness.

## Where things go

- Source in `video/` (this folder). One script rebuilds everything.
- Large and intermediate outputs in `video/work/` and `video/out/`, both gitignored. Do not commit.
- Deliver `video/out/radar-dengue.mp4`, a contact sheet, 6–10 stills, and `video/README.md`: how it works, what
  you checked, what you did not, what still looks wrong.
