#!/bin/zsh
# stills.sh NAME T1 T2 ... : render review stills at 960x540 and tile them into video/work/review/NAME.jpg
name=$1; shift
d=video/work/review/stills; mkdir -p $d
files=()
for t in "$@"; do f=$d/t$(printf '%05.2f' $t).png; video/work/bin/film --still $t $f --spp ${SPP:-48} ${=EXTRA} 2>&1 | tail -1; files+=($f); done
video/work/.venv/bin/python - $name "${files[@]}" <<'P'
import sys
from PIL import Image, ImageDraw
name, files = sys.argv[1], sys.argv[2:]
cols = 2; w, h = 800, 450; rows = (len(files) + cols - 1) // cols
sheet = Image.new('RGB', (cols * w, rows * h))
for i, f in enumerate(files):
    im = Image.open(f).convert('RGB').resize((w, h), Image.LANCZOS); d = ImageDraw.Draw(im); d.text((8, 6), f.split('/')[-1][1:-4] + ' s', fill=(255, 255, 0))
    sheet.paste(im, ((i % cols) * w, (i // cols) * h))
sheet.save(f'video/work/review/{name}.jpg', quality=88)
P
