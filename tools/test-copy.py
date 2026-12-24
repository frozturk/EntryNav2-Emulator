"""Test copy_from_car.py without the car. First, as root in WSL: bash test-copy-setup.sh (makes a small pretend car).
  python -B test-copy.py OUTPUT_FOLDER full|cut plan|copy      cut: the connection breaks off halfway"""
import base64, sys
from pathlib import Path
sys.dont_write_bytecode = True
if len(sys.argv) < 4:
    sys.exit(__doc__)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); out = Path(sys.argv.pop(1)).resolve(); cut = sys.argv.pop(1) == 'cut'
import copy_from_car as c
import subprocess
out.mkdir(exist_ok=True); c.HERE = out
real_run, real_popen = subprocess.run, subprocess.Popen
def wrap(cmd):
    if cmd[0] != 'FAKE': return cmd
    s = '(' + cmd[1] + '\n) | head -c 1000000' if cut and cmd[1] == c.TAR else cmd[1]
    b = base64.b64encode(s.encode()).decode()
    return ['wsl.exe', '-d', 'EntryNav2-Build', '--exec', '/usr/sbin/chroot', '/home/cpbuild/fakecar', '/bin/sh', '-c', 'eval "$(echo %s | base64 -d)"' % b]
class Popen(real_popen):
    def __init__(self, cmd, *a, **k): super().__init__(wrap(cmd), *a, **k)
subprocess.Popen = Popen
c.main(['FAKE'])
