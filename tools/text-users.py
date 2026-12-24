"""text-users.py PROGRAM TEXT...: show the code that uses a text, in a BMW program without function names (as root in WSL).
For position-independent ARM programs such as vmostAuxInBT. BEFORE=20 AFTER=12 set how many lines are shown."""
import hashlib
import os
import pathlib
import re
import struct
import subprocess
import sys

program = pathlib.Path(sys.argv[1]); data = program.read_bytes()
cache = pathlib.Path('/home/cpbuild/evo-build') / ('%s-%s.dis' % (program.name, hashlib.md5(data).hexdigest()[:8]))
if not cache.exists():
    cache.write_bytes(subprocess.run(['arm-linux-gnueabihf-objdump', '-dC', '--no-show-raw-insn', str(program)], capture_output=True, check=True).stdout)
lines = cache.read_text(errors='replace').split('\n')
at, count = struct.unpack_from('<I', data, 28)[0], struct.unpack_from('<H', data, 44)[0]
parts = [(v, o, size) for kind, o, v, _, size, *_ in (struct.unpack_from('<8I', data, at + 32 * i) for i in range(count)) if kind == 1]


def in_file(address):
    return next((address - v + o for v, o, size in parts if v <= address < v + size), None)


def in_memory(offset):
    return next((offset - o + v for v, o, size in parts if o <= offset < o + size), None)


held, users = {}, {}
for i, line in enumerate(lines):
    m = re.match(r'\s*([0-9a-f]+):\s+(\S+)\s+(.*)', line)
    if not m:
        continue
    here, op, args = int(m[1], 16), m[2], m[3]
    x = re.match(r'(\w+), \[pc, #-?\d+\]\s*[@;] (?:0x)?([0-9a-f]+)', args)
    if op.startswith('ldr') and x:
        place = in_file(int(x[2], 16))
        if place is not None and place + 4 <= len(data):
            held[x[1]] = struct.unpack_from('<I', data, place)[0]; users.setdefault(held[x[1]], []).append(i)
        continue
    x = re.match(r'(\w+), pc, (\w+)|(\w+), (\w+), pc|(\w+), pc$', args)
    if op.startswith('add') and x:
        source = x[2] or x[4] or x[5]
        if source in held:
            for pc in (8, 4):  # ARM and Thumb code
                users.setdefault((held[source] + here + pc) & 0xffffffff, []).append(i)
before, after = int(os.environ.get('BEFORE', 20)), int(os.environ.get('AFTER', 12))
for text in sys.argv[2:]:
    offset = data.find(text.encode()); found = users.get(in_memory(offset), []) if offset >= 0 else []
    print('=====', text, 'not in this program' if offset < 0 else 'used in %d places' % len(found))
    for i in found[:3]:
        print('\n'.join(x[:104] for x in lines[max(0, i - before):i + after])); print('...')
