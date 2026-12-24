"""Read BMW's iDrive program (bmw-files/HmiMain3D), on Windows; needs: pip install capstone
  hmi-code.py find TEXT          function names that contain TEXT
  hmi-code.py code NAME          the function's code, with names of what it calls and the texts it uses
  hmi-code.py callers NAME       who calls it (takes about half a minute)
NAME is the full name as "find" prints it, or a hex address. The lists hmi.nm, hmi.dem and hmi.rel were made in WSL with
  nm -D HmiMain3D > hmi.nm;  c++filt < hmi.nm > hmi.dem;  readelf -rW HmiMain3D > hmi.rel"""
import pathlib
import sys, struct, bisect, re, mmap
from capstone import *
from capstone.arm import *
S = str(pathlib.Path(__file__).resolve().parent.parent / 'bmw-files') + '/'
f = open(S + 'HmiMain3D', 'rb'); m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
phoff = struct.unpack_from('<I', m, 28)[0]; n = struct.unpack_from('<H', m, 44)[0]
segs = [struct.unpack_from('<8I', m, phoff + 32 * i) for i in range(n)]; segs = [(s[2], s[1], s[4]) for s in segs if s[0] == 1]
def off(va):
    for v, o, sz in segs:
        if v <= va < v + sz: return va - v + o
def u32(va):
    o = off(va); return struct.unpack_from('<I', m, o)[0] if o is not None else None
names, byname = {}, {}
for a, b in zip(open(S + 'hmi.nm'), open(S + 'hmi.dem', encoding='utf-8', errors='replace')):
    p = a.split()
    if len(p) == 3:
        va = int(p[0], 16); nm = b.rstrip('\n').split(' ', 2)[2]
        if p[1] in 'TtWwi': va &= ~1
        names.setdefault(va, nm); byname.setdefault(nm, va)
got = {}
for l in open(S + 'hmi.rel'):
    p = l.split()
    if len(p) >= 5 and re.fullmatch('[0-9a-f]{8}', p[0]): got[int(p[0], 16)] = p[4]
A = Cs(CS_ARCH_ARM, CS_MODE_ARM); T = Cs(CS_ARCH_ARM, CS_MODE_THUMB); T.detail = True
def plt(va):
    if not 0x23a3cf0 <= va < 0x23b511c: return None
    if u32(va) & 0xffff == 0x4778: va += 4
    w = [u32(va + 4 * i) for i in range(3)]
    ror = lambda x: ((x & 0xff) >> (2 * (x >> 8 & 15)) | (x & 0xff) << (32 - 2 * (x >> 8 & 15))) & 0xffffffff
    g = va + 8 + ror(w[0]) + ror(w[1]) + (w[2] & 0xfff)
    return 'PLT ' + got.get(g & 0xffffffff, '?%x' % g)
starts = sorted(names)
def text(va):
    o = off(va)
    if o is None: return ''
    b = m[o:o + 80].split(b'\0')[0]
    if len(b) >= 4 and all(32 <= c < 127 for c in b): return ' "%s"' % b.decode()
    w = m[o:o + 100]; s = ''
    for i in range(0, 100, 2):
        c = w[i] | w[i + 1] << 8
        if not 32 <= c < 127: break
        s += chr(c)
    return ' L"%s"' % s if len(s) >= 3 else ''
def lab(v):
    v2 = v & ~1
    return names.get(v) or names.get(v2) or plt(v2) or ''
def dis(name, limit=700):
    va = byname[name] if isinstance(name, str) else name
    i = bisect.bisect_right(starts, va); end = min(starts[i], va + limit)
    print('\n==', names.get(va, hex(va)), hex(va)); reg = {}
    for ins in T.disasm(m[off(va):off(va) + end - va], va):
        x = ''
        if ins.id in (ARM_INS_BL, ARM_INS_BLX, ARM_INS_B) and ins.operands[0].type == ARM_OP_IMM:
            x = lab(ins.operands[0].imm)
        elif ins.mnemonic.startswith('movw'): reg[ins.op_str.split(',')[0]] = ins.operands[1].imm
        elif ins.mnemonic.startswith('movt'):
            r = ins.op_str.split(',')[0]; v = reg.get(r, 0) & 0xffff | ins.operands[1].imm << 16; x = '%x %s%s' % (v, lab(v), text(v))
        elif ins.mnemonic.startswith('ldr') and '[pc' in ins.op_str:
            v = u32((ins.address + 4 & ~3) + ins.operands[1].mem.disp); x = '%x %s%s' % (v, lab(v), text(v))
        print('%x %-8s %-28s %s' % (ins.address, ins.mnemonic, ins.op_str, x[:150]))
def callers(target, base=0x23b5120, size=0x1200684):
    """Thumb BL/BLX instructions in the program's code section that go to target"""
    code = struct.unpack('<%dH' % (size // 2), m[off(base):off(base) + size]); found = {}
    for i, x in enumerate(code[:-1]):
        if x & 0xf800 != 0xf000: continue
        y = code[i + 1]; exchange = y & 0xd001 == 0xc000
        if y & 0xd000 != 0xd000 and not exchange and y & 0xd000 != 0x9000: continue
        s = x >> 10 & 1; i1 = 1 - ((y >> 13 & 1) ^ s); i2 = 1 - ((y >> 11 & 1) ^ s)
        jump = s << 24 | i1 << 23 | i2 << 22 | (x & 0x3ff) << 12 | (y & 0x7ff) << 1
        pc = base + 2 * i + 4
        if (pc & ~3 if exchange else pc) + jump - (s << 25) == target:
            found.setdefault(names[starts[bisect.bisect_right(starts, base + 2 * i) - 1]], []).append(hex(base + 2 * i))
    for k, v in sorted(found.items()): print(k[:150], v[:3])
    print(len(found), 'callers')
if __name__ == '__main__':
    if len(sys.argv) < 3 or sys.argv[1] not in ('find', 'code', 'callers'): sys.exit(__doc__)
    what, name = sys.argv[1], ' '.join(sys.argv[2:])
    if what == 'find':
        for n in sorted(byname):
            if name in n: print('%x %s' % (byname[n], n))
    else:
        where = byname[name] if name in byname else int(name, 16) if re.fullmatch('(0x)?[0-9a-f]+', name) else sys.exit('unknown name; try: find')
        dis(where, 4000) if what == 'code' else callers(where)
