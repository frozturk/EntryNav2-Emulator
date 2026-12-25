Q=/qemu-arm; B="$Q /bin/busybox"; BUS=/tmp/session_bus_socket; SYSTEM=/var/run/dbus/system_bus_socket; MOST=/var/run/vmost_sockstream
wait_for() { n=0; until "$@" || [ $n -ge 80 ]; do $B usleep 50000; n=$((n+1)); done; "$@" || echo "waited in vain: $*"; }  # 4 seconds at most
sockets() { [ -S $BUS ] && [ -S $SYSTEM ] && [ -S $MOST ]; }
$B rm -f $SYSTEM $MOST
$B mkdir -p /tmp/sd_standby /mock /run/dbus /var/lib/dbus /var/local/data/HMI /Data/mnt-c /Data/mnt-wt /Data/mnt-backup; echo 0123456789abcdef0123456789abcdef > /var/lib/dbus/machine-id
$Q -E LD_PRELOAD=/gl/log.so /usr/local/bin/vmostd > /evo-vd.log 2>&1 &
$Q /bin/dbus-daemon --session --nofork --nopidfile --address=unix:path=/tmp/session_bus_socket > /tmp/d.log 2>&1 &
$Q /bin/dbus-daemon --system --nofork --nopidfile > /tmp/d2.log 2>&1 &
(LD_LIBRARY_PATH=/usr/local/lib $Q -E LD_PRELOAD=/gl/folders.so /usr/local/bin/sd-daemon > /evo-sd.log 2>&1; echo "service finder stopped: $?" >> /evo-sd.log) &
wait_for sockets; LD_LIBRARY_PATH=/usr/local/lib $Q -E LD_PRELOAD=/gl/folders.so /usr/local/bin/PersistencyManager 20480 1024 0 > /evo-pers.log 2>&1 &
# the settings are there when their service has offered its second block
P=$!; wait_for $B grep -q "RegFBlock(f6.81" /evo-vd.log; $B kill -0 $P && echo "settings service still running"; $B ls -la /dev/shm; $B find /Data/ | $B head -n 20
# Bluetooth: connections, phone, messages, contacts and music, if evo-run.sh has found an adapter
if [ -e /dev/ttyBT ]; then
  $B mkdir -p /sys/class/gpio/gpio219; echo 0 > /sys/class/gpio/gpio219/value; $B rm -f /var/tmp/alps_sock_serv
  for p in btmbt btmtel btmmo pimpim vmostAuxInBT; do ALSA_CONFIG_PATH=/gl/asound.conf LD_LIBRARY_PATH=/usr/local/lib:/usr/local/lib/alps/evolution:/usr/lib/gstreamer-0.10:/usr/local/lib/cinemo:/usr/local/lib/cinemo/cinemo CINEMO_PLUGIN_INIT=/usr/local/lib/cinemo/cinemo \
    $Q -E LD_PRELOAD=/gl/sound-limit.so:/gl/log-all.so:/gl/folders.so:/gl/settings.so /usr/local/bin/$p > /tmp/evo-$p.log 2>&1 & done # in /tmp, so names and numbers from a phone are gone afterwards
fi
G=/gfx/usr/lib/arm-linux-gnueabihf; export LIBGL_DRIVERS_PATH=$G/dri __EGL_VENDOR_LIBRARY_DIRS=/gfx/usr/share/glvnd/egl_vendor.d LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 MESA_SHADER_CACHE_DIR=/gl/shader-cache
$Q -E LD_PRELOAD=/gl/vehicle.so:/gl/capture.so:/gl/folders.so:/gl/shaders.so:/gl/log.so:/gl/settings.so:/gl/ilm.so:$G/libdrm.so.2:$G/libwayland-egl.so.1:$G/libEGL.so.1:$G/libGLESv2.so.2 -E LD_LIBRARY_PATH=$G:/gfx/lib/arm-linux-gnueabihf:/usr/local/lib:/opt/hmi/lib:/usr/lib:/lib /opt/hmi/bin/HmiMain3D.evo -ro=/opt/hmi/data/ro -rw=/var/local/data/HMI -ibabfroot=/opt/iba -resprof > /evo-out.log 2>&1 &
H=$!
n=0; while [ $n -lt "$EVO_SECONDS" ] && [ ! -e /run/screen-closed ] && $B kill -0 $H 2>/dev/null; do $B sleep 1; n=$((n+1)); done; echo "iDrive ran ${n}s"
# BMW's Bluetooth programs save paired phones only when the car switches off; evo-run.sh passes this on
[ ! -e /dev/ttyBT ] || { echo > /run/switch-off; $B sleep 4; }
$B kill -9 -1
