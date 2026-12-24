#!/bin/bash
# record.sh SECONDS FILE.webp [WIDTH]: record the running emulator's screen as a moving picture, for a README
set -eu
H=$(cd "$(dirname "$0")" && pwd); D=/home/cpbuild/evo-shots/record; rm -rf "$D"; mkdir -p "$D"
export D END=$(($(date +%s) + $1)) XDG_RUNTIME_DIR=/home/cpbuild/evo-root/run/system/0 WAYLAND_DISPLAY=wayland-0
# the screen's socket is only visible from the emulator's own view of the folders; six at a time, because one picture takes a while
nsenter -m -t "$(pgrep -xo weston 2>/dev/null)" bash -c 'for i in 1 2 3 4 5 6; do (sleep 0.0$i; while [ $(date +%s) -lt $END ]; do
  d=$D/$(date +%s%N); mkdir $d; cd $d; weston-screenshooter > /dev/null 2>&1 || true; done) & done; wait'
python3 -B "$H/record.py" "$D" "$2" "${3:-1080}"
