#!/bin/bash
# Close the emulator like its window's X, so BMW's software can save a paired phone. Never kill the scripts themselves:
# that skips the saving.
L=/home/cpbuild/evo-root.lock; closed() { flock -n $L true; }
pgrep -x weston | xargs -r kill
for i in $(seq 45); do closed && break; sleep .4; done
closed && echo closed || { echo "still open"; exit 1; }
