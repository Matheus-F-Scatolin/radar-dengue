#!/bin/zsh
# The submission video, video/out/radar-dengue_submissao{,_720p}.mp4: part 1 of the film (0 .. 77.9 s, ends on
# "Agora você pode!"), a 1.2 s dissolve, then the whole demo recording with its own end card. The film's closing card is not used.
# Sound: the two tracks crossfade over the same 1.2 s, then one two-pass loudnorm over the joined track (-16 LUFS, -1.5 dBTP).
# Needs video/render.sh to have run (seg/, part1.txt, audio.wav) and the demo recording: DEMO=path, default
# video/work/demo/out2/radar-demo-voz.mp4 (also an asset of the GitHub release film-v1). Writes video/work/join/qc.txt.
set -e; cd "$(dirname "$0")/../.."
W=video/work; O=video/out; J=$W/join; FF="ffmpeg -hide_banner -loglevel error -y"
D=${DEMO:-$W/demo/out2/radar-demo-voz.mp4}; P1=77.9; XF=1.2; OFF=$(echo "$P1 - $XF" | bc)
[ -f $D ] || { echo "missing the demo recording: $D"; exit 1; }
mkdir -p $J
${=FF} -i $W/audio.wav -i $D -filter_complex "[0:a]atrim=0:${P1},asetpts=PTS-STARTPTS,aresample=48000[a];[1:a]aresample=48000,asetpts=PTS-STARTPTS[b];[a][b]acrossfade=d=${XF}[o]" -map "[o]" -c:a pcm_s24le $J/mix_pre.wav
L=$(ffmpeg -hide_banner -i $J/mix_pre.wav -af loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json -f null - 2>&1 | sed -n '/^{/,/^}/p')
g() { echo "$L" | python3 -c "import sys,json;print(json.load(sys.stdin)['$1'])"; }
${=FF} -i $J/mix_pre.wav -af "loudnorm=I=-16:TP=-1.5:LRA=11:measured_I=$(g input_i):measured_TP=$(g input_tp):measured_LRA=$(g input_lra):measured_thresh=$(g input_thresh):offset=$(g target_offset):linear=true,aresample=48000" -c:a pcm_s24le $J/mix.wav
ENC=(-c:v libx264 -preset slow -profile:v high -crf 15 -maxrate 30M -bufsize 60M -x264-params colorprim=bt709:transfer=bt709:colormatrix=bt709 -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv -r 30 -c:a aac -b:a 256k -ar 48000 -ac 2 -movflags +faststart)
${=FF} -f concat -safe 0 -i $W/part1.txt -i $D -i $J/mix.wav -filter_complex \
  "[0:v]trim=0:${P1},fps=30,settb=1/30,setpts=PTS-STARTPTS[a];[1:v]fps=30,settb=1/30,setpts=PTS-STARTPTS[b];[a][b]xfade=transition=fade:duration=${XF}:offset=${OFF}[v]" \
  -map "[v]" -map 2:a $ENC -shortest $O/radar-dengue_submissao.mp4
B=(-vf scale=1280:720:flags=lanczos -c:v libx264 -preset slow -profile:v high -b:v 2700k -maxrate 6M -bufsize 12M -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv)
${=FF} -i $O/radar-dengue_submissao.mp4 $B -pass 1 -passlogfile $J/p720 -an -f null /dev/null
${=FF} -i $O/radar-dengue_submissao.mp4 $B -pass 2 -passlogfile $J/p720 -c:a aac -b:a 160k -movflags +faststart $O/radar-dengue_submissao_720p.mp4
# QC
F=$O/radar-dengue_submissao.mp4; Q=$J/qc.txt
{ echo "== ffprobe"; ffprobe -v error -show_entries stream=codec_name,profile,width,height,pix_fmt,r_frame_rate,nb_frames,bit_rate,color_space,color_transfer,color_primaries,sample_rate,channels:format=duration,size,bit_rate -of default=nw=1 $F
  echo "== black spans"; ffmpeg -hide_banner -i $F -vf blackdetect=d=0.2:pix_th=0.06 -an -f null - 2>&1 | grep blackdetect | sed 's/.*black_start/black_start/'
  echo "== loudness"; ffmpeg -hide_banner -i $F -vn -af loudnorm=print_format=summary -f null - 2>&1 | grep -E "Input (Integrated|True Peak|LRA)"
  echo "== 720p: $(ffprobe -v error -show_entries format=duration,size -of csv=p=0 $O/radar-dengue_submissao_720p.mp4)"; } > $Q 2>&1
cat $Q
