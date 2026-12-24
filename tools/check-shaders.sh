#!/bin/bash
# After a change to make-shaders.py: translate all shaders into a temporary folder and let a GLSL compiler check them
set -eu
H=$(cd "$(dirname "$0")" && pwd); D=$(mktemp -d); trap 'rm -rf "$D"' EXIT; mkdir "$D/named"
command -v glslangValidator > /dev/null || { echo "missing: apt-get install glslang-tools"; exit 1; }
python3 -B "$H/../standins/make-shaders.py" /home/cpbuild/evo-root/opt/hmi/data/ro "$D/out" | tail -5
for f in "$D"/out/*.glsl; do if grep -q '^out vec4 fragment_' "$f"; then e=frag; else e=vert; fi; ln -s "$f" "$D/named/$(basename "$f" .glsl).$e"; done
cd "$D/named"; echo "$(ls | wc -l) shaders"; (ls | xargs -P 6 -n 40 glslangValidator || true) > "$D/log" 2>&1
grep -E '^ERROR' "$D/log" | grep -v 'compilation terminated' | sed -E 's/[0-9]+:[0-9]+: //; s/t[0-9]+_/tN/g' | sort | uniq -c | sort -rn | head -12 || true
bad=$(grep -c 'compilation errors' "$D/log" || true); echo "with errors: $bad"; [ "$bad" = 0 ]
