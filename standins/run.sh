#!/bin/bash
# Build the stand-ins and start iDrive from the copy. As root in WSL. By default an invisible screen for 45 seconds;
# EVO_WINDOW=1 opens a window on the PC, EVO_SECONDS sets how long, EVO_SIZE=800x480 the small screen.
# Results: /home/cpbuild/evo-root/evo-out.log and pictures in /home/cpbuild/evo-shots.
set -eu
H=$(cd "$(dirname "$0")" && pwd); R=/home/cpbuild/evo-root; W=/home/cpbuild/evo-build; G=/home/cpbuild/arm-gfx/x
[ -x /opt/cp-tools/gcc-4.7 ] || { echo "The tools are missing. Run Setup.cmd (Windows) or ./emulator.sh setup (Mac, Linux)."; exit 1; }
if [ ! -e "$R/opt/hmi/bin/HmiMain3D" ]; then
  [ ! -e "$R" ] || { echo "$R has no iDrive in it. Move it away first."; exit 1; }
  COPY=; for c in "$H"/../car-*; do if [ -s "$c/rootfs.tar.gz" ] && grep -qsx opt/hmi/bin/HmiMain3D "$c/files.txt"; then COPY=$c; fi; done
  [ -n "$COPY" ] || { echo 'There are no files from a car yet. Connect to the car and run "Copy from car.cmd" (Windows) or ./emulator.sh copy (Mac, Linux).'; exit 1; }
  echo "unpacking $(basename "$COPY"), once"
  rm -rf "$R.new"; mkdir -p "$R.new"; tar --ignore-zeros -xzf "$COPY/rootfs.tar.gz" -C "$R.new"
  mkdir -p "$R.new/var" "$R.new/etc/dbus-1/session.d"; ln -s ../run "$R.new/var/run"
  mv "$R.new" "$R"; rm -f "$W/built"
fi
mkdir -p "$W/wl" "$R/gl"; cd "$W"
if [ -e built ] && [ -z "$(find "$H" -name '*.c' -newer built -o -name 'make-*.py' -newer built -o -name '*.?pp' -newer built -o -name run.sh -newer built; find "$H/../recordings" -name 'coding_*' -newer built 2>/dev/null)" ]; then
  echo "stand-ins unchanged"
else
cp /usr/include/wayland-{client,client-core,client-protocol,util,version}.h wl/
gcc -D_GNU_SOURCE -shared -fPIC -Wall -Wextra -o show-all.so "$H/show-all.c" -I/usr/include/weston $(pkg-config --cflags libweston-13 wayland-server pixman-1)
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -fPIC -shared -Wall -Wextra -Iwl -o ilm.so "$H/ilm.c" -Wl,--allow-shlib-undefined -L"$R/usr/lib" -l:libivi-application.so.0.0.0 -l:libwayland-client.so.0.2.0
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -fPIC -shared -Wall -Wextra -o settings.so "$H/settings.c"
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -fPIC -shared -Wall -Wextra -Wno-format -o log.so "$H/log.c" -lrt
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -fPIC -shared -Wall -Wextra -Wno-format -DWHOLE_LOG -o log-all.so "$H/log.c" -lrt
gcc -O2 -Wall -Wextra -o bridge "$H/bluetooth/bridge.c"
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -fPIC -shared -Wall -Wextra -o "$R/gl/sound-limit.so" "$H/bluetooth/sound-limit.c" -ldl -L"$R/usr/lib" -l:libasound.so.2 -Wl,--allow-shlib-undefined
gcc -O2 -Wall -Wextra -static -o to-speakers "$H/bluetooth/to-speakers.c"; cp to-speakers "$H/bluetooth/asound.conf" "$R/gl/"
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -fPIC -shared -Wall -Wextra -o shaders.so "$H/shaders.c" -ldl -Wl,--allow-shlib-undefined
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -fPIC -shared -Wall -Wextra -o folders.so "$H/folders.c"
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -fPIC -shared -Wall -Wextra -o vehicle.so "$H/vehicle.c" -ldl
/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -fPIC -shared -Wall -Wextra -o capture.so "$H/capture.c" -Wl,--allow-shlib-undefined -ldl
mkdir -p gpu; rm -f gpu/pipelines; [ ! -d /usr/include/wsl/stubs ] || g++ -std=c++17 -O2 -fPIC -shared -Wall -Wextra -I/usr/include/wsl/stubs -o gpu/libd3d12.so "$H/pipelines.cpp" -ldl -Wl,-z,defs
python3 "$H/make-shaders.py" "$R/opt/hmi/data/ro" "$R/mock/shaders"
cp capture.so folders.so ilm.so settings.so log.so log-all.so shaders.so vehicle.so "$R/gl/"; cp -L "$G/lib/arm-linux-gnueabihf/ld-linux-armhf.so.3" "$R/gl/ld.so"
[ -e "$R/opt/hmi/bin/HmiMain3D.evo" ] || { python3 "$H/use-new-loader.py" "$R/opt/hmi/bin/HmiMain3D" "$R/opt/hmi/bin/HmiMain3D.evo"; chmod 755 "$R/opt/hmi/bin/HmiMain3D.evo"; }
# BMW's programs start shell commands themselves, which needs a shell for this PC; the network check always says "up"
[ -e "$R/bin/busybox.pc" ] || {
  cp /bin/busybox "$R/bin/busybox.pc"
  for d in bin sbin usr/bin usr/sbin; do find "$R/$d" -maxdepth 1 -type l -lname '*busybox*' ! -name 'busybox*'; done | while read -r f; do ln -sfn /bin/busybox.pc "$f"; done
  rm -f "$R/bin/sh"; ln -s /bin/busybox.pc "$R/bin/sh"
}
[ -e "$R/usr/local/bin/SomeIP-SD.sh.bmw" ] || mv "$R/usr/local/bin/SomeIP-SD.sh" "$R/usr/local/bin/SomeIP-SD.sh.bmw"
printf '#!/bin/sh\nexit 11\n' > "$R/usr/local/bin/SomeIP-SD.sh"; chmod 755 "$R/usr/local/bin/SomeIP-SD.sh"
gcc -O2 -Wall -Wextra -static -o window-control "$H/window-control.c"
[ -e "$R/usr/bin/LayerManagerControl.bmw" ] || mv "$R/usr/bin/LayerManagerControl" "$R/usr/bin/LayerManagerControl.bmw"; cp window-control "$R/usr/bin/LayerManagerControl"
touch built
fi
python3 "$H/make-coding.py" "$R/opt/hmi/lib/libhmicoding.so" "$R/mock" "$H/../recordings"
# add-ons: folders named in addons.txt, one per line, from here. Each may have a prepare.sh (runs now) and a start.sh (evo-run.sh
# runs it once the screen is there). EVO_ADDONS=0: without them
L=$H/../addons.txt; [ "${EVO_ADDONS:-}" != 0 ] || L=/dev/null
ADDONS=; while read -r a; do case $a in ''|'#'*) continue;; esac
  a=$(cd "$H/.." && cd "$a" && pwd) || { echo "add-on not found, left out"; continue; }; ADDONS="$ADDONS$a:"
  [ ! -e "$a/prepare.sh" ] || EVO_ROOT=$R EVO_BUILD=$W bash "$a/prepare.sh" < /dev/null
done < <(tr -d '\r' < "$L" 2>/dev/null)
# Bluetooth: BMW's program btmbt starts two others by name and looks for them by name, so each gets its own copy of the ARM
# starter; the chip is number 7, the one without commands of its own, on the port that evo-run.sh makes
B=$R/opt/app/usr/BTMedia/evolution; mkdir -p "$R/gl/bluetooth" "$B/app/arm"
for f in evo_genivi_bt evo_hli_socket; do
  if [ "$(head -c 4 "$B/app/$f" | tail -c 3)" = ELF ]; then mv "$B/app/$f" "$B/app/arm/$f"; fi
  cp -u /opt/armtools/usr/bin/qemu-arm-static "$R/gl/bluetooth/$f"
  printf '#!/bin/sh\ncd /home; exec /gl/bluetooth/%s -E LD_PRELOAD=/gl/log-all.so -E LD_LIBRARY_PATH=/usr/local/lib:/usr/local/lib/alps/evolution /opt/alps/evolution/arm/%s > /tmp/evo-%s.log 2>&1\n' $f $f $f > "$B/app/$f"; chmod 755 "$B/app/$f"
done
# btmbt starts them with nohup, which this PC's busybox doesn't have
rm -f "$R/usr/bin/nohup"; printf '#!/bin/sh\nexec "$@"\n' > "$R/usr/bin/nohup"; chmod 755 "$R/usr/bin/nohup"
for f in base full; do [ -e "$B/stack/etc/evo.cfg.$f.bmw" ] || cp -p "$B/stack/etc/evo.cfg.$f" "$B/stack/etc/evo.cfg.$f.bmw"
  sed -e 's#^uart *=.*#uart = /dev/ttyBT#; s#^chip *=.*#chip = 7#' "$B/stack/etc/evo.cfg.$f.bmw" > "$B/stack/etc/evo.cfg.$f"; done
mkdir -p "$R/var/local/data/BTMedia" "$R/var/local/data/PIM" "$R/var/tmp"; chmod 1777 "$R/var/tmp"
# right after WSL has started, Windows can't show windows yet, and one opened too early never appears
[ -z "${EVO_WINDOW:-}" ] || { for _ in $(seq 30); do grep -q 'Client AppList' /mnt/wslg/weston.log 2>/dev/null && break; sleep 0.5; done; sleep 1; }
EVO_ADDONS=$ADDONS EVO_BUILD=$W EVO_MODULES=$W/show-all.so EVO_SCREEN=ivi-shell.so bash "$H/../evo-run.sh" $((${EVO_SECONDS:-45} + 20)) "$H/start-idrive.sh"
