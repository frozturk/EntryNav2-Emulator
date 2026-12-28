#!/bin/bash
# Run a program from the copy of the car's software: evo-run.sh SECONDS SCRIPT
# SCRIPT is a shell script for the car's own shell; $Q starts an ARM program. As root in WSL.
# No network, own processes and own /tmp, /run, /dev: nothing outlives it except files in the copy.
set -u
R=${EVO_ROOT:-/home/cpbuild/evo-root}; T=$1; S=$2
[ -x "$R/bin/busybox" ] || { echo "no copy in $R"; exit 1; }
cp -u /opt/armtools/usr/bin/qemu-arm-static "$R/qemu-arm"
cp "$S" "$R/evo-script"
mkdir -p /home/cpbuild/evo-shots
exec 9> "$R.lock"; flock -n 9 || { echo "the emulator is already running"; exit 1; }
rm -f /home/cpbuild/evo-shots/call # a pretend call of an earlier run
# Bluetooth, if an adapter is lent to WSL (EVO_BT=0: none): a pretend serial port for BMW's Bluetooth program. Adapters exist
# only outside the emulator's own network, so this part stays outside; it ends with the emulator
# EVO_BT=fake: a pretend phone instead of an adapter, see standins/bluetooth/fake-phone.py
PORT=; BRIDGE=/home/cpbuild/evo-build/bridge; FAKE=
if [ "${EVO_BT:-1}" = fake ]; then
  FAKE=/home/cpbuild/evo-fake-phone; mkdir -p $FAKE/mock $FAKE/PIM; rm -f /run/evo-bt-port
  setpriv --pdeathsig KILL /home/cpbuild/bumble/bin/python "$(dirname "$0")/standins/bluetooth/fake-phone.py" run /run/evo-bt-port /home/cpbuild/evo-shots/fake-phone.log 2> /home/cpbuild/evo-shots/bluetooth.err 9>&- &
  for i in $(seq 100); do [ -s /run/evo-bt-port ] && break; sleep 0.1; done; PORT=$(cat /run/evo-bt-port 2>/dev/null); echo "pretend phone on ${PORT:-failed}"
elif [ "${EVO_BT:-1}" != 0 ] && [ -x $BRIDGE ] && [ -e /sys/class/bluetooth/hci0 ]; then
  hciconfig hci0 down; rm -f /run/evo-bt-port; setpriv --pdeathsig KILL $BRIDGE 0 /run/evo-bt-port /home/cpbuild/evo-shots/bluetooth.log 2> /home/cpbuild/evo-shots/bluetooth.err 9>&- &
  for i in $(seq 20); do [ -s /run/evo-bt-port ] && break; sleep 0.1; done; PORT=$(cat /run/evo-bt-port 2>/dev/null); echo "Bluetooth port ${PORT:-failed}"
fi
export PORT FAKE
exec timeout -k 5 "$T" unshare --mount --net --ipc --uts --pid --fork --kill-child bash -c '
R=$1
mount --make-rprivate /
for d in proc sys dev tmp run media var/volatile var/cache var/lib home/root; do mkdir -p "$R/$d"; done
mount -t proc proc "$R/proc"
mount -t tmpfs tmpfs "$R/sys"; mkdir -p "$R/sys/class/net/vbr0/bridge"; echo 1 > "$R/sys/class/net/vbr0/bridge/multicast_snooping" # pretend, not this PC
for d in tmp run media var/volatile var/cache var/lib home/root dev; do mount -t tmpfs tmpfs "$R/$d"; done
mkdir -p "$R/var/volatile/tmp" "$R/dev/shm" "$R/dev/mqueue" "$R/dev/pts" "$R/run/system/0" "$R/var/volatile/tmp" "$R/var/volatile/log" "$R/tmp/dltpipes"
chmod 1777 "$R/tmp" "$R/dev/shm"; mount -t tmpfs tmpfs "$R/dev/shm"; mount -t mqueue mqueue "$R/dev/mqueue"
for n in null zero full random urandom tty; do touch "$R/dev/$n"; mount --bind "/dev/$n" "$R/dev/$n"; done
[ -z "$PORT" ] || { touch "$R/dev/ttyBT"; mount --bind "$PORT" "$R/dev/ttyBT"; }
# paired phones and contacts of real phones stay out of it: BMW'"'"'s programs see other folders in their place
[ -z "$FAKE" ] || { for f in "$R"/mock/*; do case $f in */BT_DEVICE_LIST|*/TEL_VOLUME_LIST) ;; *) cp -au "$f" "$FAKE/mock/";; esac; done
  mount --bind "$FAKE/mock" "$R/mock"; mount --bind "$FAKE/PIM" "$R/var/local/data/PIM"; }
touch "$R/dev/kmsg"; ln -s /proc/self/fd "$R/dev/fd"
ip link set lo up
# a pretend car network (names and addresses from net-init.sh); nothing is connected to its other end
for n in 73 77; do ip link add vbr0.$n type veth peer name car$n; ip link set car$n up; ip link set vbr0.$n up; done
ip addr add 160.48.199.119/25 dev vbr0.73; ip addr add 160.48.199.225/29 dev vbr0.77; ip route add 224.0.0.0/4 dev vbr0.73
python3 "$2/standins/car.py" "$R/var/run" /home/cpbuild/evo-shots/car.log /home/cpbuild/evo-shots/keys 2> /home/cpbuild/evo-shots/car.err &
(while [ ! -e "$R/run/switch-off" ]; do sleep 0.5; done; python3 "$2/standins/press.py" off) &
mkdir -p "$R/gfx"; mount --bind /home/cpbuild/arm-gfx/x "$R/gfx"
if [ -n "${EVO_SCREEN:-}" ]; then
  SIZE=${EVO_SIZE:-1440x540}
  chmod 700 "$R/run/system/0"
  printf "[core]\nidle-time=0\nmodules=%s\n" "${EVO_MODULES:-}" > "$R/run/weston.ini"
  # EVO_WINDOW=1: a window on the PC (through WSLg) instead of an invisible screen; closing it ends the run
  if [ -n "${EVO_WINDOW:-}" ]; then SCREEN="--backend=wayland --display=/mnt/wslg/runtime-dir/wayland-0"
  elif [ -n "${EVO_X:-}" ]; then
    SCREEN=--backend=x11; export DISPLAY=:5; rm -f /home/cpbuild/evo-shots/vnc
    Xvnc :5 -geometry $SIZE -depth 24 -rfbport -1 -rfbunixpath /home/cpbuild/evo-shots/vnc -SecurityTypes None -AlwaysShared > /tmp/xvnc.log 2>&1 &
    sleep 1
  else SCREEN=--backend=headless; fi
  (EVO_KEYS=/home/cpbuild/evo-shots/keys EVO_WINDOWS="$R/run/windows" XDG_RUNTIME_DIR="$R/run/system/0" weston --config="$R/run/weston.ini" $SCREEN --renderer=pixman \
    --width=${SIZE%x*} --height=${SIZE#*x} --socket=wayland-0 --debug --shell="$EVO_SCREEN" > "$R/run/weston.log" 2>&1; touch "$R/run/screen-closed") &
  for i in 1 2 3 4 5 6 7 8 9 10; do [ -S "$R/run/system/0/wayland-0" ] && break; sleep 0.3; done
  # sound, and the start.sh of each add-on
  python3 "$2/standins/pc-sound.py" "$R/run/pc-sound" /home/cpbuild/evo-shots/sound.log 2> /home/cpbuild/evo-shots/sound.err &
  IFS=:; for a in ${EVO_ADDONS:-}; do [ ! -e "$a/start.sh" ] || EVO_ROOT=$R EVO_SHOTS_DIR=/home/cpbuild/evo-shots XDG_RUNTIME_DIR="$R/run/system/0" WAYLAND_DISPLAY=wayland-0 bash "$a/start.sh"; done; unset IFS
  # a picture every few seconds, kept after the run together with the screen log
  mkdir -p /home/cpbuild/evo-shots; rm -f /home/cpbuild/evo-shots/*.png
  (cd /home/cpbuild/evo-shots; while sleep ${EVO_SHOTS:-4}; do XDG_RUNTIME_DIR="$R/run/system/0" WAYLAND_DISPLAY=wayland-0 weston-screenshooter >/dev/null 2>&1; cp "$R/run/weston.log" .; ls -t *.png 2>/dev/null | tail -n +40 | xargs -r rm; done) &
fi
# the PC graphics card: ARM programs have no driver for it, so they send their drawing commands to a helper on the PC side.
# EVO_GPU=0 draws with the processor instead, which is much slower
DRAW=llvmpipe
if [ "${EVO_GPU:-1}" != 0 ] && command -v virgl_test_server > /dev/null; then
  if [ -e /dev/dxg ]; then
    export LD_LIBRARY_PATH=/usr/lib/wsl/lib; CARD=; GPU=/home/cpbuild/evo-build/gpu # shaders prepared for the card are kept there, see pipelines.cpp
    [ -x /usr/lib/wsl/lib/nvidia-smi ] && /usr/lib/wsl/lib/nvidia-smi -L > /dev/null 2>&1 && CARD=NVIDIA
    LD_LIBRARY_PATH=$GPU:$LD_LIBRARY_PATH EVO_PIPELINES=$GPU/pipelines GALLIUM_DRIVER=d3d12 MESA_D3D12_DEFAULT_ADAPTER_NAME=$CARD virgl_test_server --use-egl-surfaceless --use-gles --socket-path "$R/tmp/.virgl_test" > /home/cpbuild/evo-shots/gpu.log 2>&1 &
  else
    GALLIUM_DRIVER=llvmpipe LIBGL_ALWAYS_SOFTWARE=1 virgl_test_server --use-egl-surfaceless --use-gles --socket-path "$R/tmp/.virgl_test" > /home/cpbuild/evo-shots/gpu.log 2>&1 &
  fi
  for i in 1 2 3 4 5 6 7 8 9 10; do [ -S "$R/tmp/.virgl_test" ] && DRAW=virpipe && break; sleep 0.2; done; unset LD_LIBRARY_PATH
fi
echo "drawing with $DRAW"
exec env -i GALLIUM_DRIVER=$DRAW EVO_SECONDS="${EVO_SECONDS:-45}" PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LD_LIBRARY_PATH=/usr/local/lib:/opt/hmi/lib \
  XDG_RUNTIME_DIR=/run/system/0 DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/session_bus_socket Q=/qemu-arm QEMU_CPU=${EVO_CPU:-cortex-a15} HOME=/home/root \
  chroot "$R" /qemu-arm /bin/busybox sh /evo-script
' _ "$R" "$(cd "$(dirname "$0")" && pwd)"
