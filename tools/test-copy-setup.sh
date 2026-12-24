# Make a small pretend car in /home/cpbuild/fakecar for test-copy.py (as root in WSL)
set -e
command -v busybox >/dev/null || (apt-get install -y --no-install-recommends busybox-static >/dev/null 2>&1)
R=/home/cpbuild/fakecar; [ -e $R ] && { echo exists; exit 0; }
mkdir -p $R/{bin,sbin,proc,dev,tmp,var/local/data,root/.ssh,etc/ssh,etc/dropbear,lib,usr/lib,opt/hmi/lib,opt/app/navdata,"opt/hmi/data/with space"}
cp $(command -v busybox) $R/bin/; chroot $R /bin/busybox --install -s /bin
echo 202402191339 > $R/etc/version; echo secret > $R/etc/shadow; echo k > $R/etc/ssh/ssh_host_rsa_key; echo k > $R/etc/server.key
echo personal > $R/var/local/data/contacts.db; echo k > $R/root/.ssh/id_rsa
head -c 3000000 /dev/urandom > $R/opt/hmi/lib/libA.so.1; ln -s libA.so.1 $R/opt/hmi/lib/libA.so; ln $R/opt/hmi/lib/libA.so.1 $R/usr/lib/hard.so
echo x > "$R/opt/hmi/data/with space/ü file.txt"; echo m > $R/opt/app/navdata/a.nds; echo l > $R/opt/app/x.log; truncate -s 400M $R/opt/app/big.bin
