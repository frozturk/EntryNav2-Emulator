#!/bin/bash
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run this as root."; exit 1; }
grep -q '^VERSION_ID="24.04"' /etc/os-release || { echo "This needs Ubuntu 24.04."; exit 1; }
export DEBIAN_FRONTEND=noninteractive
KEYS=/usr/share/keyrings
HOME_DIR=/home/cpbuild
mkdir -p "$HOME_DIR"

unpack_debian() {
  local suite=$1 mirror=$2 keyring=$3 target=$4 packages=$5 temp deb
  temp=$(mktemp -d)
  debootstrap --foreign --arch=armhf --variant=minbase --keyring="$keyring" --include="$packages" "$suite" "$temp" "$mirror" > "$temp.log" 2>&1 ||
    { tail -5 "$temp.log"; echo "Downloading Debian $suite failed. Run this again."; exit 1; }
  rm -rf "$target.new"
  mkdir -p "$target.new"
  for deb in "$temp"/var/cache/apt/archives/*.deb; do dpkg-deb -x "$deb" "$target.new"; done
  mv "$target.new" "$target"
  rm -rf "$temp" "$temp.log"
}

echo "1/4 Ubuntu packages"
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  gcc g++ make pkg-config file iproute2 procps kmod busybox-static ca-certificates \
  weston libweston-13-dev libwayland-dev libpixman-1-dev virgl-server directx-headers-dev \
  qemu-user-static debootstrap debian-archive-keyring gdb-multiarch glslang-tools \
  python3 python3-venv python3-pil python3-capstone fonts-inter pulseaudio-utils bluez \
  libavcodec-dev libavutil-dev libswscale-dev libcairo2-dev \
  tigervnc-standalone-server novnc websockify > /dev/null

echo "2/4 ARM compiler (GCC 4.7, as old as the car's software)"
mkdir -p /opt/armtools/usr/bin
[ -e /opt/armtools/usr/bin/qemu-arm-static ] || ln -s /usr/bin/qemu-arm-static /opt/armtools/usr/bin/qemu-arm-static
if [ ! -x /opt/cp-tools/gcc-4.7 ]; then
  W=/opt/wheezy
  [ -d $W ] || unpack_debian wheezy http://archive.debian.org/debian $KEYS/debian-archive-removed-keys.gpg $W gcc-4.7,g++-4.7,binutils,libc6-dev
  find $W -type l -lname '/*' | while read -r link; do ln -sfn "$W$(readlink "$link")" "$link"; done
  mkdir -p /opt/cp-tools
  cd /opt/cp-tools
  QEMU="exec /opt/armtools/usr/bin/qemu-arm-static -L $W"
  for t in gcc-4.7 g++-4.7; do printf '#!/bin/sh\n%s %s/usr/bin/%s -B/opt/cp-tools/ --sysroot=%s "$@"\n' "$QEMU" $W $t $W > $t; done
  for t in as ld ar nm ranlib strip objcopy objdump readelf; do printf '#!/bin/sh\n%s %s/usr/bin/%s "$@"\n' "$QEMU" $W $t > $t; done
  for t in cc1 cc1plus collect2; do printf '#!/bin/sh\n%s %s/usr/lib/gcc/arm-linux-gnueabihf/4.7/%s "$@"\n' "$QEMU" $W $t > $t; done
  printf '#!/bin/sh\n%s "$@"\n' "$QEMU" > run-arm
  chmod 755 ./*
fi
/opt/cp-tools/gcc-4.7 --version | head -1

echo "3/4 ARM graphics libraries"
if [ ! -e $HOME_DIR/arm-gfx/x ]; then
  [ -d /opt/arm-gfx/x ] || { mkdir -p /opt/arm-gfx; unpack_debian bookworm http://deb.debian.org/debian $KEYS/debian-archive-keyring.gpg /opt/arm-gfx/x \
    libegl1,libgles2,libgl1-mesa-dri,libegl-mesa0,libgbm1,libwayland-client0,libwayland-egl1,libwayland-server0,libstdc++6; }
  ln -sfn /opt/arm-gfx $HOME_DIR/arm-gfx
fi

echo "4/4 Pretend phone"
if [ ! -x $HOME_DIR/bumble/bin/python ]; then
  python3 -m venv /opt/bumble
  /opt/bumble/bin/pip install -q bumble==0.0.236
  ln -sfn /opt/bumble $HOME_DIR/bumble
fi
echo "All tools are installed."
