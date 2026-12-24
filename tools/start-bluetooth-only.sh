# Only BMW's two Bluetooth programs, without iDrive. Lend the adapter first (standins/bluetooth/lend.ps1 lend).
#   bash ../evo-run.sh 60 start-bluetooth-only.sh     logs: evo-hli.log and evo-bt.log in /home/cpbuild/evo-root
Q=/qemu-arm; B="$Q /bin/busybox"
$B mkdir -p /var/tmp /run/dbus /var/lib/dbus /var/local/data/BTMedia /tmp/logdata; $B chmod 1777 /var/tmp; echo 0123456789abcdef0123456789abcdef > /var/lib/dbus/machine-id
$B sed -e 's#^uart *=.*#uart = /dev/ttyBT#; s#^chip *=.*#chip = 7#' /etc/alps/evolution/evo.cfg.full > /var/local/data/BTMedia/evo.cfg
$Q -E LD_PRELOAD=/gl/log.so /usr/local/bin/vmostd > /evo-vd.log 2>&1 &
$Q /bin/dbus-daemon --system --nofork --nopidfile > /evo-dbus.log 2>&1 &
$Q /bin/dbus-daemon --session --nofork --nopidfile --address=unix:path=/tmp/session_bus_socket > /tmp/d.log 2>&1 &
$B rm -f /var/tmp/alps_sock_serv; $B sleep 1; cd /home; export LD_LIBRARY_PATH=/usr/local/lib:/usr/local/lib/alps/evolution
$Q -E LD_PRELOAD=/gl/log-all.so /opt/alps/evolution/evo_hli_socket > /evo-hli.log 2>&1 &
while [ ! -S /var/tmp/alps_sock_serv ]; do $B sleep 0.2; done; $B sleep 1; $Q -E LD_PRELOAD=/gl/log-all.so /opt/alps/evolution/evo_genivi_bt > /evo-bt.log 2>&1 &
while :; do $B sleep 5; done
