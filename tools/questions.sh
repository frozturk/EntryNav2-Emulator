#!/bin/bash
# questions.sh CAR_LOG LIST: add to LIST what iDrive wants to hear about from the car, for listen.c. As root in WSL.
# CAR_LOG is the emulator's car.log. questions.py adds values for gauges and the parking sensors. Only values that BMW's own code reads with Get come into the list, never actions, see values.c
set -eu
H=$(cd "$(dirname "$0")" && pwd); R=${EVO_ROOT:-/home/cpbuild/evo-root}; L=$R/opt/hmi/lib/libhmil6services.so; W=$(mktemp -d); trap 'rm -rf "$W" "$R/values"' EXIT
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -Wall -Wextra -rdynamic -o "$R/values" "$H/values.c" -ldl
nm -D --defined-only "$L" | awk '{print $3}' > "$W/names"
sed -nE 's/^_ZN([0-9]+CPxy[A-Za-z0-9_]*)4initEv$/\1/p' "$W/names" | sort -u |
  chroot "$R" /qemu-arm -E LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/lib:/opt/hmi/lib /values > "$W/functions"
python3 "$H/questions.py" "$1" "$2" "$W/functions" "$W/names"
