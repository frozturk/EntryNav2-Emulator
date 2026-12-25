"""Play a car's recording (tools/record_car.py) into the running emulator: temperatures, engine speed and road speed.
As root in WSL: python3 replay.py RECORDING [TIMES FASTER]. The conversions fit the recorded drive, but were not compared with the car's displays."""
import re
import socket
import sys
import time

keys, faster = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM), float(sys.argv[2]) if len(sys.argv) > 2 else 1
WORDS = {
    '05.00.cb8': lambda d: f'engine {d[0] - 48} {d[1] - 48}',
    '71.00.256': lambda d: f'outside {d[0] / 2 - 40}',
    '05.00.cd0': lambda d: f'revs {int.from_bytes(d[:2], "big") // 4}',
    '05.00.621': lambda d: f'speed {int.from_bytes(d[:2], "big") // 64}',
}
start = first = None
for line in open(sys.argv[1]):
    m = re.match(r'([\d.]+) -> (\S+)\.c ([0-9a-f ]+)$', line)
    if not m or m[2] not in WORDS:
        continue
    at = float(m[1]) / faster
    if start is None:
        start, first = time.monotonic(), at
    time.sleep(max(0, at - first - (time.monotonic() - start)))
    keys.sendto(WORDS[m[2]](bytes.fromhex(m[3])).encode(), '/home/cpbuild/evo-shots/keys')
