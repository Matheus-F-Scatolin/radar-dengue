#!/bin/zsh
# Rebuilds the film end to end: engine -> frames -> cards, map -> sound -> video/out/radar-dengue{_parte1,_parte2_final,,_720p}.mp4 -> QC,
# then the submission video (part 1 + the demo recording, tools/join.sh) when the demo recording is there.
# Run from the repository root:  video/render.sh            (resumes: finished 30-frame segments are kept)
#                                SPP=32 video/render.sh     (samples per pixel; every rendered frame is denoised; about 3.5 h on an Apple M5)
# Needs: macOS with Metal ray tracing, clang (Command Line Tools), ffmpeg, uv. Blender only if video/work/mosquito.bin is missing.
set -e
cd "$(dirname "$0")/.."
W=video/work; O=video/out; PY=$W/.venv/bin/python; FF="ffmpeg -hide_banner -loglevel error -y"
mkdir -p $W/seg $W/cards $W/review $O/stills

# 0. tools
if [ ! -x $PY ]; then uv venv --python 3.13 $W/.venv && uv pip install --python $PY numpy scipy pillow playwright && $PY -m playwright install chromium; fi
if [ ! -f $W/mosquito.bin ]; then  # one-off: the CT-scan mesh, split into body, wings and hind legs
  blender --background --python video/tools/convert_mosquito.py -- prototypes/7-tampa/mosquito.glb $W/mosquito.bin; fi
video/build.sh

# 1. picture: metering pass (the auto-exposure reads it), then 1920x1080 frames in segments of 30.
#    The engine draws frames 0..1259 and 1440..1949 and leaves the cards alone (segments 35 and 42..47).
$W/bin/film --meter
$W/bin/film --timeline $W/timeline.json
caffeinate -i $W/bin/film --size 1920 1080 --spp ${SPP:-32} --frames 0 1950

# 2. cards, the map and sound
#    title "Dias depois." = frames 1050..1079; the 2024 card, the 9-in-10 card and "Onde está nascendo a próxima?" = 285 frames from 42 s,
#    so from the second walk on the film runs 3.5 s behind the engine's frame clock;
#    the map = engine frames 1920..2231 (its first second is a crossfade from the engine's segment 64); the closing card = part 2
$PY video/tools/cards.py $W/cards
X264=(-vf scale=out_color_matrix=bt709:out_range=tv -c:v libx264 -preset medium -crf 10 -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv)
${=FF} -framerate 30 -i $W/cards/title_%04d.png $X264 $W/seg/seg_035.mp4
${=FF} -framerate 30 -i $W/cards/mid_%04d.png $X264 $W/seg/cards_mid.mp4
${=FF} -framerate 30 -i $W/cards/close_%04d.png $X264 $W/seg/close.mp4
mkdir -p $W/map/src; ${=FF} -i $W/seg/seg_064.mp4 -start_number 1920 $W/map/src/src_%04d.png
$PY -I video/tools/map.py $W/map/src $W/cards $W/map/out
${=FF} -framerate 30 -start_number 1920 -i $W/map/out/map_%04d.png $X264 $W/seg/map.mp4
$PY video/tools/audio.py $W/timeline.json $W/audio.wav

# 3. assemble: ffmpeg only joins, encodes and muxes. Part 1 ends on "Agora você pode!" over the map (77.9 s), part 2 is the closing
#    card (5.5 s). radar-dengue.mp4 is the two joined (83.4 s); the submission video uses part 1 and the demo instead (step 5).
: > $W/part1.txt
for i in $(seq 0 41) mid $(seq 48 63) map; do
  case $i in mid) f=cards_mid.mp4;; map) f=map.mp4;; *) f=$(printf 'seg_%03d.mp4' $i);; esac
  [ -f $W/seg/$f ] || { echo "missing $f"; exit 1; }; echo "file 'seg/$f'" >> $W/part1.txt; done
{ cat $W/part1.txt; echo "file 'seg/close.mp4'"; } > $W/concat.txt
ENC=(-c:v libx264 -preset slow -profile:v high -crf 15 -maxrate 30M -bufsize 60M -x264-params colorprim=bt709:transfer=bt709:colormatrix=bt709 -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv -r 30 -c:a aac -b:a 256k -ar 48000 -ac 2 -movflags +faststart)
${=FF} -f concat -safe 0 -i $W/part1.txt -t 77.9 -i $W/audio.wav -map 0:v -map 1:a $ENC -t 77.9 $O/radar-dengue_parte1.mp4
${=FF} -i $W/seg/close.mp4 -ss 77.9 -i $W/audio.wav -map 0:v -map 1:a $ENC -t 5.5 $O/radar-dengue_parte2_final.mp4
${=FF} -f concat -safe 0 -i $W/concat.txt -i $W/audio.wav -map 0:v -map 1:a $ENC -t 83.4 $O/radar-dengue.mp4
# the upload copy: 720p, two passes at a bitrate that lands under 30 MB
B=(-vf scale=1280:720:flags=lanczos -c:v libx264 -preset slow -profile:v high -b:v 2700k -maxrate 6M -bufsize 12M -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv)
${=FF} -i $O/radar-dengue.mp4 $B -pass 1 -passlogfile $W/p720 -an -f null /dev/null
${=FF} -i $O/radar-dengue.mp4 $B -pass 2 -passlogfile $W/p720 -c:a aac -b:a 160k -movflags +faststart $O/radar-dengue_720p.mp4

# 4. QC and review material
video/tools/qc.sh

# 5. the submission video: part 1, a 1.2 s dissolve, the demo recording (DEMO=path; see tools/join.sh)
if [ -f ${DEMO:-$W/demo/out2/radar-demo-voz.mp4} ]; then video/tools/join.sh; else echo "no demo recording: skipped the submission video"; fi
