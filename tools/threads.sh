#!/bin/bash
# threads.sh SECONDS: run iDrive without a window and list what each of its threads is doing after SECONDS (when it hangs).
# The full list is /home/cpbuild/evo-shots/threads.txt
set -eu
E=$(cd "$(dirname "$0")/.." && pwd); R=/home/cpbuild/evo-root; G=/home/cpbuild/arm-gfx/x; O=/home/cpbuild/evo-shots/threads.txt; S=$(mktemp)
trap 'rm -f "$S" "$R"/*.core' EXIT; ulimit -c unlimited
sed -e "s#^n=0; while .*EVO_SECONDS.*#\$B sleep $1; \$B kill -SEGV \$H; \$B sleep 5; \$B kill -9 -1#" -e '/HmiMain3D.evo/s#^\$Q -E LD_PRELOAD#ulimit -c unlimited; cd /; $Q -E LD_PRELOAD#' "$E/standins/start-idrive.sh" > "$S"
grep -q 'kill -SEGV' "$S" || { echo "start-idrive.sh has changed: the line that starts with n=0; while is gone"; exit 1; }
rm -f "$R"/*.core; EVO_MODULES=/home/cpbuild/evo-build/show-all.so EVO_SCREEN=ivi-shell.so bash "$E/evo-run.sh" $(($1 + 15)) "$S" > /home/cpbuild/evo-shots/threads-run.log 2>&1 || true
C=$(ls "$R"/*.core 2>/dev/null | head -1); [ -n "$C" ] || { echo "no memory picture; see /home/cpbuild/evo-shots/threads-run.log"; exit 1; }
timeout 60 gdb-multiarch -q -batch -ex "set auto-load off" -ex "set sysroot $R" -ex "set solib-search-path $R/gl:$G/usr/lib/arm-linux-gnueabihf:$G/lib/arm-linux-gnueabihf:$R/usr/local/lib:$R/opt/hmi/lib:$R/usr/lib:$R/lib" \
  -ex "file $R/opt/hmi/bin/HmiMain3D.evo" -ex "core-file $C" -ex 'thread apply all bt 24' 2>/dev/null | grep -E '^Thread|^#' > "$O" || true
python3 - "$O" <<'P'
import collections, re, sys
boring = ('??', 'libc.so', 'hreadProc', 'PluginManager', 'PluginProxy', 'MakeUsable'); seen = collections.Counter()
for t in open(sys.argv[1]).read().split('Thread ')[1:]:
    calls = [re.sub(r'^#\d+\s+(0x[0-9a-f]+ in )?', '', x) for x in t.strip().split('\n')[1:]]
    calls = [re.sub(r' \(.*', '', re.sub(r'\(.*\) \(\)', '()', x)) for x in calls if not any(b in x for b in boring)]
    seen[' < '.join(calls)[:900]] += 1
for calls, n in seen.most_common(): print(n, calls)
P
