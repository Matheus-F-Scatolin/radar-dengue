#!/bin/zsh
# Rebuilds the film end to end: engine -> frames -> cards -> sound -> video/out/radar-dengue.mp4 -> QC.
# Run from the repository root:  video/render.sh            (resumes: finished 30-frame segments are kept)
#                                SPP=48 video/render.sh     (samples per pixel; 48 took about 3.6 h on an Apple M5; frames 420-1049 are denoised)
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

# 1. picture: metering pass (the auto-exposure reads it), then 1920x1080 frames 0..1259 in segments of 30
$W/bin/film --meter
$W/bin/film --timeline $W/timeline.json
caffeinate -i $W/bin/film --size 1920 1080 --spp ${SPP:-48} --frames 0 1260

# 2. cards (title "Dias depois." = frames 1050..1079, end card = frames 1260..1499) and sound
$PY video/tools/cards.py $W/cards
X264=(-vf scale=out_color_matrix=bt709:out_range=tv -c:v libx264 -preset medium -crf 10 -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv)
${=FF} -framerate 30 -i $W/cards/title_%04d.png $X264 $W/seg/seg_035.mp4
${=FF} -framerate 30 -i $W/cards/end_%04d.png $X264 $W/seg/seg_042.mp4
$PY video/tools/audio.py $W/timeline.json $W/audio.wav

# 3. assemble: ffmpeg only joins, encodes and muxes
: > $W/concat.txt; for i in $(seq 0 42); do f=$(printf 'seg_%03d.mp4' $i); [ -f $W/seg/$f ] || { echo "missing $f"; exit 1; }; echo "file 'seg/$f'" >> $W/concat.txt; done
${=FF} -f concat -safe 0 -i $W/concat.txt -i $W/audio.wav -map 0:v -map 1:a -c:v libx264 -preset slow -profile:v high -crf 15 -maxrate 30M -bufsize 60M -x264-params colorprim=bt709:transfer=bt709:colormatrix=bt709 \
  -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv -r 30 -c:a aac -b:a 256k -ar 48000 -ac 2 -movflags +faststart -t 50 $O/radar-dengue.mp4

# 4. QC and review material
video/tools/qc.sh
