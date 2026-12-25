"""Get from a real car what the emulator needs to behave like it: its coding, BMW's call processing, and a recording of what the rest
of the car tells iDrive.
Car parked, cable connected, ignition on.

  python -B record_car.py build          after a run of the emulator: compile the programs, list the questions. Needs no car
  python -B record_car.py coding         read the coding (which equipment the car has) into recordings/. Takes a few seconds
  python -B record_car.py calls          show and, after a yes, copy BMW's call processing (/opt/isp/speech without voices, about 27 MB)
  python -B record_car.py start [MIN]    start recording; it ends itself after MIN (20) minutes
  python -B record_car.py status
  python -B record_car.py stop           end it, copy the recording to recordings/, delete everything in the car

The programs run from the car's memory (/tmp): nothing is installed, and a restart of the car removes them too. listen.c and
read-coding.c say what they do. They only read, and calls only copies files. A recording can hold the VIN, places and song titles:
keep it private (git ignores the folder).
With "emulator" as the last word, all but build work on the running emulator instead of the car."""
import datetime
import hashlib
import io
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / 'recordings'
sys.path.insert(0, str(HERE.parent))
import copy_from_car as car_login  # noqa: E402

WSL = ['wsl.exe', '-d', 'EntryNav2-Build', '-u', 'root', '--cd', str(HERE), '--exec']
BUILD = ('/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -Wall -Wextra -o ../recordings/listen listen.c -ldl -lrt && '
         '/opt/cp-tools/gcc-4.7 -std=gnu99 -O2 -Wall -Wextra -o ../recordings/read-coding read-coding.c -ldl && '
         'bash questions.sh /home/cpbuild/evo-shots/car.log ../recordings/questions.txt')
T, SPEECH = '/tmp/car-recorder', '/opt/isp/speech'
# The car's systemd ends what is left of a connection, and if that takes too long BMW's reset manager restarts the whole car system
# minutes later. So the recorder leaves the connection's group before it starts, or does not start.
START = ('T=%s; G=/sys/fs/cgroup/systemd/tasks; [ ! -e $T ] || { echo It is there already: use status or stop; exit 3; }; mkdir -m 700 $T && tar -xf - -C $T && chmod 700 $T/listen || exit 4; '
         "T=$T G=$G LD_LIBRARY_PATH=/usr/local/lib sh -c 'echo $$ > $T/pid; [ ! -e $G ] || echo $$ > $G || exit 5; "
         "exec RUN $T/listen $T/recording.txt SECONDS 20 $T/questions.txt' </dev/null >$T/messages.txt 2>&1 & sleep 5; "
         '! grep -q sshd /proc/$(cat $T/pid)/cgroup 2>/dev/null || { echo still part of the connection, ending it; kill $(cat $T/pid); sleep 2; }; ' % T)
RUNNING = 'grep -q car-recorder/listen /proc/$(cat pid 2>/dev/null || echo none)/cmdline 2>/dev/null'  # the number alone could be another program's by now
STATUS = ('cd %s 2>/dev/null || { echo not there; exit 0; }; cat messages.txt; if %s; then echo running; else echo ended; fi; '
          'wc -c recording.txt; grep -c asked recording.txt; tail -n 1 recording.txt | cut -c1-60; exit 0' % (T, RUNNING))
STOP = ('cd %s 2>/dev/null || exit 3; if %s; then kill -TERM $(cat pid); fi; n=0; while %s && [ $n -lt 10 ]; do sleep 1; n=$((n+1)); done; '
        'if %s; then echo it does not end >&2; exit 4; fi; [ -s recording.txt ] || { cat messages.txt >&2; exit 5; }; md5sum recording.txt; cat recording.txt' % (T, RUNNING, RUNNING, RUNNING))
CLEAN = 'rm -f %s/listen %s/questions.txt %s/recording.txt %s/messages.txt %s/pid; rmdir %s && echo removed from the car' % ((T,) * 6)

CODING = ('T=/tmp/car-coding; rm -f $T/read-coding; rmdir $T 2>/dev/null; mkdir -m 700 $T && cat > $T/read-coding && chmod 700 $T/read-coding || exit 4; '
          'LD_LIBRARY_PATH=/usr/local/lib:/usr/lib RUN $T/read-coding; code=$?; rm -f $T/read-coding; rmdir $T; exit $code')


def emulator():
    pid = subprocess.run(WSL + ['sh', '-c', "pgrep -f '[H]miMain3D.evo' | tail -n 1"], stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout.strip()
    if not pid:
        sys.exit('the emulator is not running')
    return WSL + ['nsenter', '-t', pid, '-m', '-p', '-n', '-i', '-r/proc/%s/root' % pid, '-w/', '/bin/sh', '-c'], '/qemu-arm -E LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/lib'


def main():
    words = sys.argv[1:]
    here = words[-1:] == ['emulator']
    what, *rest = words[:-1] if here else words or ['']
    if what not in ('build', 'coding', 'calls', 'start', 'status', 'stop') or len(rest) > (what == 'start') or not all(w.isdigit() for w in rest):
        sys.exit(__doc__)
    OUT.mkdir(exist_ok=True)
    if what == 'build':
        sys.exit(subprocess.run(WSL + ['sh', '-c', BUILD], stdin=subprocess.DEVNULL).returncode)
    car, run = emulator() if here else (car_login.ssh_command(), '')
    if what == 'coding':
        result = subprocess.run(car + [CODING.replace('RUN', run)], input=(OUT / 'read-coding').read_bytes(), stdout=subprocess.PIPE)
        *lines, last = result.stdout.decode().split('\n')[:-1] or ['']
        if last != 'end' or not lines:
            sys.exit('Not read, or the connection was lost. Nothing was saved, try again.')
        blocks = dict(line.split() for line in lines)
        folder = OUT / datetime.datetime.now().strftime('coding-%Y%m%d-%H%M%S')
        folder.mkdir()
        for name, data in blocks.items():
            (folder / ('coding_' + name)).write_bytes(bytes.fromhex(data))
        print(folder, len(blocks), 'blocks' + (', the ones named above are missing' if result.returncode else ''))
    elif what == 'calls':
        (HERE.parent / 'listing.json').unlink(missing_ok=True)  # an earlier list can be from the emulator
        sys.argv = ['copy_from_car.py', 'copy', '--roots', SPEECH] + [w for folder in ('tts', 'grammar', 'navprompts') for w in ('--skip', SPEECH + '/data/' + folder)]
        car_login.main(car)
    elif what == 'start':
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w') as tar:
            for name in ('listen', 'questions.txt'):
                tar.add(OUT / name, name)
        script = START.replace('RUN', run).replace('SECONDS', str(60 * int(rest[0] if rest else 20)))
        if subprocess.run(car + [script + STATUS], input=data.getvalue()).returncode:
            sys.exit('not started')
    elif what == 'status':
        print(car_login.read_car(car, STATUS))
    else:
        result = subprocess.run(car + [STOP], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        if result.returncode == 3:
            sys.exit('not there')
        if result.returncode == 5:
            print('It never started recording.', car_login.read_car(car, CLEAN))
            return
        first, _, recording = result.stdout.partition(b'\n')
        if result.returncode or hashlib.md5(recording).hexdigest().encode() != first.split()[0]:
            sys.exit('The copy is not complete, nothing was deleted. Try stop again.')
        file = OUT / datetime.datetime.now().strftime('car-%Y%m%d-%H%M%S.txt')
        file.write_bytes(recording)
        print(file, len(recording), 'bytes')
        print(car_login.read_car(car, CLEAN))


main()
