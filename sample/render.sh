#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
g++ -std=c++17 -fopenmp -Ofast -o "$tmp/dusk" sample/dusk.cpp
OMP_NUM_THREADS=3 "$tmp/dusk" | ffmpeg -v error -f rawvideo -s 1280x720 -pix_fmt rgb24 -r 24 -i - -f lavfi -i 'aevalsrc=0.07*sin(2*PI*110*t)+0.06*sin(2*PI*164.81*t+0.6*sin(3*t))+0.032*cos(1.4*t)*sin(2*PI*220*t)+0.03*sin(2*PI*277.18*t)*sin(1.7*t)+0.02*sin(2*PI*329.63*t)*cos(1.2*t):d=8:s=48000' -af afade=t=in:d=1,afade=t=out:st=6:d=2 -c:a aac -b:a 96k -c:v libx264 -pix_fmt yuv420p -threads 2 -crf 16 -movflags +faststart -y static/orbit.mp4
