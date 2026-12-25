#!/bin/bash
# frame.sh SKIP KEYS...: press keys and record one frame drawing step by drawing step, SKIP frames later (for wrong shaders).
# Result in /home/cpbuild/evo-shots/frame: frame.txt (shaders, values, textures of each step) and sheet.png
set -eu
H=$(cd "$(dirname "$0")" && pwd); P=$(pgrep -f '[H]miMain3D.evo' | tail -n 1); O=/home/cpbuild/evo-shots/frame; skip=$1; shift
[ -n "$P" ] || { echo "the emulator is not running"; exit 1; }; M=/proc/$P/root/mock # as the running iDrive sees it
rm -rf "$M/frame" "$M"/capture* "$O"; echo "$skip" > "$M/capture"; python3 "$H/../standins/press.py" "$@"
for i in $(seq 20); do sleep .5; [ -e "$M/frame/frame.txt" ] && break; done
[ -e "$M/frame/frame.txt" ] || { rm -f "$M"/capture*; echo "nothing recorded: fewer than $skip frames were drawn"; exit 1; }
cp -r "$M/frame" "$O"; echo "$(grep -c '^step' "$O/frame.txt") steps"; python3 -B "$H/sheet.py" "$O"
