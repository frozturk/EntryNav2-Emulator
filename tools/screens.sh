#!/bin/bash
# screens.sh STEP...: press keys in the running emulator, take a picture after each step, put them all on one sheet.
# A step is a group of words for press.py, or - for only a picture: screens.sh "button 4" "turn 2" push -
set -eu
H=$(cd "$(dirname "$0")" && pwd); G=/home/cpbuild/evo-shots; O=$G/steps; mkdir -p "$O"; rm -f "$O"/*.png; n=0
for k in "$@"; do
  n=$((n+1)); [ "$k" = - ] || python3 "$H/../standins/press.py" $k
  sleep 4.2; cp "$(ls -t $G/*.png | sed -n 2p)" "$O/f$n.png"   # the newest may still be half written
done
python3 -B "$H/sheet.py" "$O"
