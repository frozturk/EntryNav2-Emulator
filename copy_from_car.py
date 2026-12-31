"""Copy the head unit's programs to this PC for the emulator. Only reads from the car.

  python copy_from_car.py plan    show sizes and what would be skipped, copy nothing
  python copy_from_car.py copy    show the same, ask, then copy

Personal data lives in /var, /home, /root and /mnt. Those folders are never read. Keys and password
files elsewhere are skipped by name. The result can still hold the VIN: keep it private.
"""
import argparse
import collections
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = '169.254.1.0'
WINDOWS, MAC = os.name == 'nt', sys.platform == 'darwin'
SSH_DIR = 'C:\\Windows\\System32\\OpenSSH\\' if WINDOWS else ''
ENV_FILE = HERE.parent / '.env'
KNOWN = Path.home() / '.ssh' / 'known_hosts'
ROOTS = ['/bin', '/sbin', '/lib', '/usr', '/etc', '/opt']
MAX_FILE = 300 * 1024 * 1024
KEEP_FREE = 5 * 1024 ** 3

SECRET = re.compile(
    r'(?i)^/etc/(g?shadow|dropbear|ssh/ssh_host)|/\.ssh/|/id_(rsa|dsa|ecdsa|ed25519)|authorized_keys'
    r'|\.(key|p12|pfx|pk8|jks|keystore)$|/private/|wpa_supplicant.*\.conf$|/hostapd.*\.conf$')
PERSONAL = re.compile(r'(?i)phone_?book|/contacts?/|call_?(history|log)|/pairing|coredump|\.log(\.\d+)?$')
MAPS = re.compile(r'(?i)/(maps?|navdata|nds)/|\.(nds|cdf|psf)$')

# Reads file names and writes them as tar archives of 100 files each, one after another. BusyBox tar
# often cannot read a list itself. Lowest priority, if the car has nice, so iDrive stays responsive.
TAR = r'''cd / || exit 1
N=; if command -v nice >/dev/null; then N="nice -n 19"; fi
c=0; set --
while IFS= read -r f; do
  set -- "$@" "$f"; c=$((c+1))
  if [ $c -ge 100 ]; then $N tar -cf - "$@" </dev/null; c=0; set --; fi
done
if [ $c -gt 0 ]; then $N tar -cf - "$@" </dev/null; fi
'''

INFO = r'''
echo "## version"; cat /etc/version; uname -a
echo "## memory"; head -n 3 /proc/meminfo
echo "## mounts"; cat /proc/mounts; df -k
echo "## modules"; cat /proc/modules
echo "## devices"; ls -ln /dev /dev/dri /dev/shm 2>/dev/null
echo "## processes"; ps w 2>/dev/null || ps
echo "## services"; systemctl list-units --all --no-pager --no-legend 2>/dev/null
echo "## sockets"; cat /proc/net/unix
for c in /proc/[0-9]*/comm; do
  read n < $c || continue
  case $n in HmiMain*|LayerManager*|weston*|vmost*|ipcvmost*|dbus-daemon*)
    p=${c%/comm}; echo "## program $n"
    tr '\0' ' ' < $p/cmdline; echo; tr '\0' '\n' < $p/environ
    echo "-- open files"; ls -l $p/fd 2>/dev/null
    echo "-- libraries"; while read a t o d i f; do case $t:$f in *x*:/*) echo $f;; esac; done < $p/maps;;
  esac
done 2>/dev/null
true
'''


def login():
    """USERNAME and PASSWORD from the .env file, if there is one."""
    values = {}
    if ENV_FILE.is_file():
        for line in ENV_FILE.read_text(encoding='utf-8-sig').splitlines():
            name, found, value = line.partition('=')
            value = value.strip()
            if len(value) > 1 and value[0] == value[-1] and value[0] in '"\'':
                value = value[1:-1]
            if found:
                values[name.replace('export ', '').strip()] = value
    return values.get('USERNAME') or 'root', values.get('PASSWORD')


def cable():
    name = None
    for line in subprocess.run(['ifconfig'], capture_output=True, text=True).stdout.splitlines():
        if not line[:1].isspace():
            name = line.split(':')[0]
        elif line.split()[:1] == ['inet'] and line.split()[1].startswith('169.254.'):
            return name
    sys.exit('No connection over the cable. Check the cable and the ignition, then wait a few seconds.')


def is_known():
    return KNOWN.is_file() and b'SHA256:' in subprocess.run([SSH_DIR + 'ssh-keygen', '-F', HOST, '-f', str(KNOWN), '-l'],
                                                            capture_output=True).stdout


def meet(user, proxy):
    print('First connection to this car. Type yes to trust it. If it asks for the password, type that too.')
    KNOWN.parent.mkdir(mode=0o700, exist_ok=True)
    command = [SSH_DIR + 'ssh', '-T', '-F', 'NUL' if WINDOWS else '/dev/null', '-o', 'ConnectTimeout=10',
               '-o', 'UserKnownHostsFile=' + str(KNOWN), '-o', 'StrictHostKeyChecking=ask']
    for option in proxy:
        command += ['-o', option]
    subprocess.run(command + [user + '@' + HOST, 'true'])
    if not is_known():
        sys.exit('The car is not trusted yet, so nothing was copied. Check the cable and the ignition, then try again.')


def ssh_command():
    user, password = login()
    proxy = []
    if MAC:
        proxy = ['ProxyCommand=' + (os.environ.get('CAR_PROXY') or 'nc -G 10 -b %s %%h %%p' % cable())]
    if not is_known():
        meet(user, proxy)
    options = ['UserKnownHostsFile=' + str(KNOWN), 'StrictHostKeyChecking=yes', 'UpdateHostKeys=no', 'LogLevel=ERROR',
               'IdentitiesOnly=yes', 'IdentityFile=~/.ssh/bmw_entrynav2_ecdsa', 'ConnectTimeout=10',
               'ServerAliveInterval=10', 'ServerAliveCountMax=3', 'NumberOfPasswordPrompts=1',
               'PreferredAuthentications=publickey,password'] + proxy
    if password:
        # ssh runs askpass when it needs the password, so it is never part of a command line.
        os.environ.update(SSH_ASKPASS=str(HERE / ('askpass.cmd' if WINDOWS else 'askpass.sh')), SSH_ASKPASS_REQUIRE='force',
                          DISPLAY='none', COPY_PYTHON=sys.executable)
    else:
        options.append('BatchMode=yes')
    command = [SSH_DIR + 'ssh', '-T', '-F', 'NUL' if WINDOWS else '/dev/null']
    for option in options:
        command += ['-o', option]
    return command + [user + '@' + HOST]


def read_car(car, script):
    result = subprocess.run(car + [script], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    if result.returncode == 255:
        sys.exit('Could not log in to the car at %s. Check the cable, the ignition and the login in .env.' % HOST)
    if result.returncode:
        sys.exit('The car did not answer properly (code %d). Nothing was changed.' % result.returncode)
    return result.stdout.decode('utf-8', 'surrogateescape')


def redact(text):
    text = re.sub(r'(?i)\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b', '[device]', text)
    return re.sub(r'\bW[A-HJ-NPR-Z0-9]{16}\b', '[vehicle]', text)


def list_files(car, roots):
    """List one folder at a time, so progress is visible. A list from the last 12 hours is reused."""
    saved = HERE / 'listing.json'
    if saved.is_file() and time.time() - saved.stat().st_mtime < 12 * 3600:
        data = json.loads(saved.read_text(encoding='utf-8'))
        if data['roots'] == roots:
            print('Using the list made at %s. Delete listing.json to make a new one.'
                  % time.strftime('%H:%M', time.localtime(saved.stat().st_mtime)))
            return data['files'], data['odd']
    entry = re.compile(r'^([-l])\S+\s+\d+\s+\d+\s+\d+\s+(\d+)\s+\S+\s+\S+\s+\S+ (/.*)$')
    files, odd = {}, 0
    for root in roots:
        started, before = time.time(), len(files)
        script = ('P=";"; find /etc/version -exec ls -lnd {} + >/dev/null 2>&1 && P="+"; d=' + root +
                  '; if [ -L $d ]; then ls -lnd $d; elif [ -d $d ]; then '
                  'find $d \\( -type f -o -type l \\) -exec ls -lnd {} "$P" 2>/dev/null; fi; true')
        for line in read_car(car, script).split('\n'):
            match = entry.match(line)
            if not match:
                odd += bool(line.strip())
                continue
            kind, size, path = match.groups()
            if kind == 'l':
                path, size = path.split(' -> ')[0], 0
            files[path] = int(size)
        print('  %-6s %6d files, %3d s' % (root, len(files) - before, time.time() - started), flush=True)
    if files:
        saved.write_text(json.dumps({'roots': roots, 'odd': odd, 'files': files}), encoding='utf-8')
    return files, odd


def choose(files, skip):
    chosen, skipped = {}, collections.defaultdict(dict)
    for path, size in files.items():
        if SECRET.search(path):
            reason = 'keys and passwords'
        elif PERSONAL.search(path):
            reason = 'personal data and logs'
        elif MAPS.search(path):
            reason = 'map data'
        elif any(path == s or path.startswith(s.rstrip('/') + '/') for s in skip):
            reason = 'skipped by you'
        elif size > MAX_FILE:
            reason = 'files over 300 MB'
        else:
            chosen[path] = size
            continue
        skipped[reason][path] = size
    return chosen, skipped


def mb(size):
    return '%.1f MB' % (size / 1048576)


def show(chosen, skipped, odd):
    print('\nTo copy: %d files, %s' % (len(chosen), mb(sum(chosen.values()))))
    folders = collections.Counter()
    for path, size in chosen.items():
        folders['/'.join(path.split('/')[:-1][:4 if path.startswith('/opt/') else 3])] += size
    for folder, size in folders.most_common(20):
        print('  %10s  %s' % (mb(size), folder))
    print('\nSkipped:')
    for reason, items in skipped.items():
        print('  %-24s %5d files, %s' % (reason, len(items), mb(sum(items.values()))))
    if odd:
        print('  %d lines from the car could not be read as files' % odd)


def copy(car, chosen, dest):
    """Stream the files from the car. Returns the listed files that did not arrive complete.

    The result is several tar archives in one file: extract it with tar --ignore-zeros.
    """
    partial = dest / 'rootfs.tar.gz.partial'
    names = ''.join(path.lstrip('/') + '\n' for path in chosen).encode('utf-8', 'surrogateescape')
    names_file = dest / 'files.txt'
    names_file.write_bytes(names)
    total, done, shown = sum(chosen.values()), 0, 0
    with names_file.open('rb') as source, gzip.open(partial, 'wb', compresslevel=1) as out:
        process = subprocess.Popen(car + [TAR], stdin=source,
                                   stdout=subprocess.PIPE)
        while True:
            block = process.stdout.read(1 << 20)
            if not block:
                break
            out.write(block)
            done += len(block)
            if time.time() - shown > 2:
                shown = time.time()
                print('\r  %s of about %s ' % (mb(done), mb(total)), end='', flush=True)
        code = process.wait()
    print('\r  received %s            ' % mb(done))
    if code == 255:
        sys.exit('The connection was lost. Run it again. Incomplete file: %s' % partial)
    arrived = {}
    try:
        with tarfile.open(partial, 'r:gz', errors='surrogateescape', ignore_zeros=True) as tar:
            for member in tar:
                arrived['/' + member.name.lstrip('./')] = 0 if member.issym() or member.islnk() else member.size
                if member.islnk():
                    arrived['/' + member.name.lstrip('./')] = chosen.get('/' + member.name.lstrip('./'), 0)
    except (tarfile.TarError, EOFError, OSError) as error:
        sys.exit('The copy was cut off (%s). Run it again. Incomplete file: %s' % (error, partial))
    missing = [path for path, size in chosen.items() if arrived.get(path) != size]
    if code and not arrived:
        sys.exit("The car's tar did not accept the file list (code %d)." % code)
    partial.replace(dest / 'rootfs.tar.gz')
    return missing


def main(car=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=['plan', 'copy'])
    parser.add_argument('--skip', action='append', default=[], metavar='FOLDER', help='also leave out this folder')
    parser.add_argument('--roots', nargs='+', default=ROOTS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    for root in args.roots + args.skip:
        if not re.fullmatch(r'/[\w./+-]+', root):
            sys.exit('Not a plain folder path: ' + root)
    car = car or ssh_command()
    print('Listing files on the car. This only reads.')
    size = read_car(car, 'printf "etc/version\\n" | (\n' + TAR + '\n) 2>/dev/null | wc -c').strip()
    if not size.isdigit() or int(size) < 1024:
        sys.exit("The car has no working tar, so this script needs another method.")
    files, odd = list_files(car, args.roots)
    if not files:
        sys.exit('No files were listed.')
    chosen, skipped = choose(files, args.skip)
    show(chosen, skipped, odd)
    free = shutil.disk_usage(HERE).free
    print('\nFree space on this PC: %s' % mb(free))
    if sum(chosen.values()) + KEEP_FREE > free:
        sys.exit('Not enough space: 5 GB should stay free. Use --skip to leave out a large folder.')
    if args.mode == 'plan':
        return
    if input('\nCopy these files from the car to this PC? Type yes: ').strip().lower() != 'yes':
        sys.exit('Nothing was copied.')
    dest = HERE / ('car-' + time.strftime('%Y%m%d-%H%M%S'))
    dest.mkdir()
    (dest / 'system.txt').write_text(redact(read_car(car, INFO)), encoding='utf-8', errors='replace')
    (dest / 'skipped.json').write_text(json.dumps(skipped, indent=1), encoding='utf-8')
    missing = copy(car, chosen, dest)
    (dest / 'missing.txt').write_text('\n'.join(missing), encoding='utf-8', errors='replace')
    print('Saved in %s' % dest)
    print('Complete.' if not missing else '%d files are missing or changed size, see missing.txt.' % len(missing))


if __name__ == '__main__':
    main()
