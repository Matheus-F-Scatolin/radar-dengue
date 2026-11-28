#!/bin/zsh
# build.sh: compile the film engine (the default SDK does not link here; the 26.5 one does)
cd "$(dirname "$0")/.." && mkdir -p video/work/bin && clang++ -std=c++17 -O2 -fobjc-arc -Wno-deprecated-declarations -isysroot /Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk video/src/main.mm -framework Metal -framework Foundation -framework CoreGraphics -framework ImageIO -o video/work/bin/film
