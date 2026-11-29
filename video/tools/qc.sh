#!/bin/zsh
# QC of video/out/radar-dengue.mp4: stream facts, black and frozen spans, loudness, contact sheet, stills. Writes video/work/qc.txt.
cd "$(dirname "$0")/../.."
F=video/out/radar-dengue.mp4; Q=video/work/qc.txt
{ echo "== ffprobe"; ffprobe -v error -show_entries stream=codec_name,profile,width,height,pix_fmt,r_frame_rate,nb_frames,bit_rate,color_space,color_transfer,color_primaries,sample_rate,channels:format=duration,size,bit_rate -of default=nw=1 $F
  echo "== black spans (expected: the first frames, about 35.0-36.0 around the title, around the cards at 42-51.5, the join at 77.9)"; ffmpeg -hide_banner -i $F -vf blackdetect=d=0.2:pix_th=0.06 -an -f null - 2>&1 | grep blackdetect | sed 's/.*black_start/black_start/'
  echo "== frozen spans (expected: only inside the cards)"; ffmpeg -hide_banner -i $F -vf freezedetect=n=0.001:d=0.4 -an -f null - 2>&1 | grep -o "freeze_[a-z]*: [0-9.]*" | paste - - -
  echo "== loudness"; ffmpeg -hide_banner -i $F -vn -af loudnorm=print_format=summary -f null - 2>&1 | grep -E "Input (Integrated|True Peak|LRA)"; } > $Q 2>&1
ffmpeg -hide_banner -loglevel error -y -i $F -vf "fps=1,scale=384:216,tile=10x8" -frames:v 1 -q:v 3 video/out/contact_sheet.jpg
for t in 3.0 8.5 12.5 16.3 19.2 22.0 27.0 34.3 39.0 43.5 47.0 59.1 61.8 67.1 70.0 75.0 78.5; do ffmpeg -hide_banner -loglevel error -y -ss $t -i $F -frames:v 1 -q:v 2 video/out/stills/t$(printf '%04.1f' $t).jpg; done
for p in radar-dengue_parte1 radar-dengue_parte2_final radar-dengue_720p; do echo "== $p: $(ffprobe -v error -show_entries format=duration,size -of csv=p=0 video/out/$p.mp4)" >> $Q; done
cat $Q
