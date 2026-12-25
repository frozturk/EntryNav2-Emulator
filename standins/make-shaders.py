"""Translate iDrive's shaders from the car's graphics chip (PowerVR SGX) to the PC: python3 make-shaders.py DATA_RO OUTPUT

A .shd file holds the instructions, which registers get which inputs, and the names of the inputs. The instruction
set is the one Vita3K documents (vita3k/shader); its patterns are read from there, the folder vita3k. Registers hold 32 bits: one float, two halves, four bytes, or a
part of four 10-bit colours; here each keeps the values it was last written with, and is repacked only when read as
something else. Results go through GLSL variables written once, so the PC's compiler can drop what isn't used."""
import pathlib
import re
import struct
import sys

TYPES = {2: 'float', 3: 'vec2', 4: 'vec3', 5: 'vec4', 6: 'bool', 7: 'bvec2', 10: 'int', 18: 'mat3', 22: 'mat4', 24: 'sampler2D', 26: 'samplerCube', 30: 'sampler2D'}
SIZE = {'float': 1, 'vec2': 2, 'vec3': 3, 'vec4': 4, 'bool': 1, 'bvec2': 2, 'int': 1, 'mat3': 9, 'mat4': 16}
SYMBOL = re.compile(rb'([A-Za-z_][A-Za-z0-9_]*)\0\0([\0\1])(.)([\3-\7])([\0-\3])\0\0(.)\0[\0\2](.)(..)(.)(..)', re.S)  # \2: an array
UNIFORM, ATTRIBUTE, OUT, IN = 3, 4, 5, 6

# Which bits of an instruction mean what. Vita3K's file is under the GPL, so it isn't part of this repository
SOURCE = pathlib.Path(__file__).resolve().parent.parent / 'vita3k/vita3k/shader/src/usse_translator_entry.cpp'
if not SOURCE.is_file():
    sys.exit('The folder vita3k is empty. Run: git submodule update --init')
FOUND = {name: text for name, text in re.findall(r'INST\(&V::(\w+), "[^"]*", "([^"]{64})"\)', SOURCE.read_text())}
PATTERNS = {name: FOUND[{'vnmad32': 'v32nmad', 'vnmad16': 'v16nmad'}.get(name, name)] for name in
            'vmad2 vnmad32 vnmad16 vmad vdp vdual vcomp vmov vpck vtst vtstmsk vbw sop2 sop2m sop3 i16mad smp smlsi limm'.split()}
FIELDS = {}
for _name, _text in PATTERNS.items():
    _fields = {}
    for _at, _c in enumerate(_text):
        if _c not in '01-':
            _fields.setdefault(_c, []).append(63 - _at)
    FIELDS[_name] = (sum((_c in '01') << 63 - i for i, _c in enumerate(_text)), sum((_c == '1') << 63 - i for i, _c in enumerate(_text)), _fields)

# the chip's built-in constants: first and second 32 bits of each
CONSTANTS = [[0, 0, 0x3F800000, 0x3F800000, 0x40000000] + [0x41000000 + (i << 24) for i in range(7)] + [0x3F000000 - (i << 24) for i in range(8)]
             + [0x402DF854, 0x3FB504F3, 0x40490FDB, 0x3F490FDB, 0x40C90FDB, 0x41C90FDB, 0x37800000, 0x37800080, 0x35D00D01, 0x39888889, 0x3CAAAAAB, 0x3F000000, 0, 0,
                0x3C003C00, 0x44004000, 0x54005000, 0x64006000, 0x74007000, 0x34003800, 0x24002800, 0x14001800, 0x04000800, 0x35E2416F, 0x39A83DA8, 0x3E484248, 0x4A484648],
             [0, 0x3F800000, 0, 0x3F800000] + [0x40800000 + (i << 24) for i in range(8)] + [0x3E800000 - (i << 24) for i in range(8)]
             + [0x3EBC5AB2, 0x3F3504F3, 0x3FC90FDB, 0x3EC90FDB, 0x41490FDB, 0, 0x38000000, 0x38000100, 0x37B60B61, 0x3B2AAAAB, 0x3E000000, 0x3F800000, 0x3C000000, 0,
                0x3C003C00, 0x4C004800, 0x5C005800, 0x6C006800, 0x00007800, 0x2C003000, 0x1C002000, 0x0C001000, 0, 0, 0, 0x36483A48, 0x00004E48]]
CONSTANTS[0] += [0, 0, 0x30002555] + [0] * 6 + [0xFFFFFFFF] * 4 + [0x7FFF7FFF] * 4
CONSTANTS[1] += [0, 0x19550C44, 0x3C003800] + [0] * 14


def swizzles(text):
    return [['xyzw01h2'.index(c) for c in word.ljust(4, 'x')] for word in text.split()]


V4 = swizzles('xxxx yyyy zzzz wwww xyzw yzww xyzz xxyz xyxy xywz zxyw zwzw yzxz xxyy xzww xyz1')
V4X = swizzles('yzxw zwxy xzwy yyww wyzw wzwz xyzx zzww xwzx yyyx yyyz xzyw xxxy zyxw yyzz zzzy')
V3 = swizzles('xxx yyy zzz www xyz yzw xxy xyx yyx yyz zxy xzy yzx zyx zzy xy1')
V3X = swizzles('xyy yxy xxz yxx xy0 x10 000 111 hhh 222 x00')
DUAL4 = V4[:12] + swizzles('0000 hhhh 1111 2222')
DUAL4X = V4X[:11] + swizzles('zwzw yzxz xxyy xzww xyz1')
DUAL3 = V3[:12] + swizzles('000 hhh 111 222')
DUAL3X = swizzles('xyy yxy xxz yxx xy0 x10 xzy yzx zyx zzy xy1')
MAD_0 = swizzles('xxxx yyyy zzzz wwww xyzw yzxw xyww zwxy')
MAD_1 = swizzles('xxxx yyyy zzzz wwww xyzw xyyz yyww wyzw')
MAD_2 = swizzles('xxxx yyyy zzzz wwww xyzw xzww xxyz xyzz')
PLAIN = [0, 1, 2, 3]


RESERVED = {'active': 'active_word'}  # not allowed as a name on the PC; shaders.c translates it back


class Unknown(Exception):
    pass


def read_program(data):
    """The register tables and code blocks of the first program (a second one is for antialiasing)."""
    starts = [m.start() for m in re.finditer(b' PSU', data)]
    if not starts:
        raise Unknown('no program')
    size = struct.unpack_from('<I', data, starts[0] + 8)[0]
    u = struct.unpack_from(f'<{size // 2 + 1}H', data, starts[0] + 12)
    end = starts[-1] + 12 + struct.unpack_from('<I', data, starts[-1] + 8)[0]
    count = struct.unpack_from('>H', data, end)[0]
    p = {'vertex': u[2] == 1, 'numbers': struct.unpack_from(f'>{count}f', data, end + 2), 'base': u[24], 'inputs': [], 'constants': [], 'blocks': []}
    at = u.index(0xfffc)
    p['result'] = u[at + 1:at + 5]
    inputs, constants = u[at - 11], u[at - 10]
    at = next((i for i in range(at + 5, len(u) - 9) if u[i + 3:i + 6] == (0xffff,) * 3 and u[i + 8] == 0x80), None)
    if at is None:
        raise Unknown('register table')
    textures = u[at + 9]
    at += 12
    for _ in range(inputs):
        p['inputs'].append(u[at:at + 6])
        at += 6
    for _ in range(constants):
        n = 5 if u[at] in (3, 5) else 4
        p['constants'].append(u[at:at + n])
        at += n
    at += 2 if p['vertex'] else 0
    if u[at:at + 4] != (0xffff,) * 4:
        raise Unknown('constant table')
    at += 8 + 2 * textures
    while True:
        tag, at = u[at] | u[at + 1] << 16, at + 2
        if tag == 8:
            return p
        if tag == 2:
            n, at = u[at], at + 10 + u[at]
            p['blocks'].append(('code', struct.unpack(f'<{n}Q', struct.pack(f'<{4 * n}H', *u[at:at + 4 * n]))))
            at += 4 * n
        elif tag in (3, 4, 5, 6):
            n = {3: 5, 4: 1, 5: 28, 6: 37}[tag]
            p['blocks'].append(({3: 'branch', 4: 'label', 5: 'sample', 6: 'unpack'}[tag], u[at:at + n]))
            at += n
        else:
            raise Unknown(f'block {tag}')


def number(value):
    if value != value or value in (float('inf'), float('-inf')):
        return f'uintBitsToFloat({struct.unpack("<I", struct.pack("<f", value))[0]}u)'
    text = repr(float(f'{value:.9g}'))
    return text if value >= 0 else f'({text})'


class Operand:
    def __init__(self, bank, num, swizzle=PLAIN, neg=0, absolute=0):
        self.bank, self.num, self.swizzle, self.neg, self.absolute = bank, num, swizzle, neg, absolute


class Translator:
    def __init__(self, program, symbols):
        self.program, self.symbols, self.lines, self.count = program, symbols, [], 0
        self.registers, self.internal, self.predicates = {}, {i: ['0.0'] * 4 for i in range(4)}, {}
        self.guards, self.samples, self.steps, self.once = {}, {}, None, False
        self.index = {}  # index registers: where in an array to read

    # ---- values
    def let(self, kind, expression):
        if re.fullmatch(r't\d+_|[0-9.]+', expression) and kind == 'float':
            return expression
        self.count += 1
        self.lines.append(f'{kind} t{self.count}_ = {expression};')
        return f't{self.count}_'

    def bits(self, bank, num):
        kind, value = self.registers.get((bank, num), ('f32', ['0.0']))
        if kind == 'f32':
            return self.let('uint', f'floatBitsToUint({value[0]})')
        if kind == 'f16':
            return self.let('uint', f'packHalf2x16(vec2({value[0]}, {value[1]}))')
        if kind == 'u8':
            return self.let('uint', 'uint({} * 255.0 + 0.5) | uint({} * 255.0 + 0.5) << 8u | uint({} * 255.0 + 0.5) << 16u | uint({} * 255.0 + 0.5) << 24u'.format(*(f'clamp({v}, 0.0, 1.0)' for v in value)))
        if kind == 'u32':
            return value[0]
        raise Unknown('10-bit colours read as something else')

    def view(self, bank, num, kind):
        """What a register holds, as this kind."""
        have, value = self.registers.get((bank, num), ('f32', ['0.0']))
        if have == kind:
            return value
        if have == 'f32' and value == ['0.0']:
            return ['0.0'] * {'f32': 1, 'f16': 2, 'u8': 4, 'c10': 4}.get(kind, 0) or ['0u']
        if kind == 'c10':
            raise Unknown('something else read as 10-bit colours')
        raw = self.bits(bank, num)
        if kind == 'u32':
            return [raw]
        if kind == 'f32':
            return [self.let('float', f'uintBitsToFloat({raw})')]
        if kind == 'f16':
            pair = self.let('vec2', f'unpackHalf2x16({raw})')
            return [pair + '.x', pair + '.y']
        return [self.let('float', f'float({raw} >> {8 * i}u & 255u) / 255.0') for i in range(4)]

    @staticmethod
    def place(kind, num, channel):
        """Register and part of it that hold a channel."""
        return {'f32': (num + channel, 0), 'f16': (num + channel // 2, channel % 2), 'u8': (num + channel // 4, channel % 4), 'c10': (num, channel), 'u32': (num + channel, 0)}[kind]

    def load(self, op, kind, channels):
        result = []
        for c in channels:
            s = op.swizzle[c]
            if s > 3:
                value = ['0.0', '1.0', '0.5', '2.0'][s - 4]
            elif op.bank == 'i':
                value = self.internal[op.num][s]
            elif op.bank == 'const':
                table = [t[op.num] if op.num < len(t) else 0 for t in CONSTANTS]
                if kind in ('u8', 'c10'):
                    value = number((table[0] >> 8 * s & 255) / 255)
                elif kind == 'f16':
                    value = number(struct.unpack('<e', struct.pack('<H', table[s // 2] >> 16 * (s % 2) & 0xffff))[0])
                else:
                    value = number(struct.unpack('<f', struct.pack('<I', table[s == 1]))[0])
            elif op.bank == 'imm':
                if op.num:
                    raise Unknown('number in the instruction read as a colour or float')
                value = '0.0'
            elif op.bank in ('indexed1', 'indexed2'):
                value = self.let('float', self.indexed(op, kind, s))
            else:
                num, part = self.place(kind, op.num, s)
                value = self.view(op.bank, num, kind)[part]
            if op.absolute:
                value = f'abs({value})'
            result.append(f'(-{value})' if op.neg else value)
        return result

    def indexed(self, op, kind, channel):
        """One element of an array in registers. The index counts pairs of registers"""
        index, bank, start = self.index.get(op.bank), 'rops'[op.num >> 5 & 3], op.num & 31
        if index is None or kind != 'f32':
            raise Unknown('indexed register')
        value, n = '0.0', start + channel
        while (bank, n) in self.registers:
            n += 2
        for at in range(n - 2, start + channel - 1, -2):
            value = f'{index} == {(at - start - channel) // 2} ? {self.view(bank, at, kind)[0]} : {value}'
        return value

    def store(self, op, kind, values, when=None):
        """values: {channel: expression}. All expressions were made before, so the order doesn't matter."""
        when = self.condition(when)
        for c, value in values.items():
            value = self.let('uint' if kind == 'u32' else 'float', value)
            if op.bank == 'i':
                self.internal[op.num] = list(self.internal[op.num])
                self.internal[op.num][c] = self.let('float', f'{when} ? {value} : {self.internal[op.num][c]}') if when else value
                continue
            if op.bank not in 'rosp':
                raise Unknown('indexed register')
            num, part = self.place(kind, op.num, c)
            size = {'f32': 1, 'u32': 1, 'f16': 2}.get(kind, 4)
            if (kind == 'c10') != (self.registers.get((op.bank, num), ('',))[0] == 'c10'):  # nothing left of it is used
                old = ['0.0'] * 4
            else:
                old = list(self.view(op.bank, num, kind)) if when or size > 1 else [None]
            old[part] = self.let('uint' if kind == 'u32' else 'float', f'{when} ? {value} : {old[part]}') if when else value
            self.registers[op.bank, num] = (kind, old)

    # ---- conditions
    def condition(self, pred):
        parts = [g for g in self.guards.values()]
        if pred:
            name = self.predicates.get(pred[0], 'false')
            parts.append(f'!{name}' if pred[1] else name)
        return ' && '.join(parts)

    @staticmethod
    def pred(n, form='long'):
        table = {'long': [None, (0, 0), (1, 0), (2, 0), (3, 0), (0, 1), (1, 1)], 'vector': [None, (0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1)], 'short': [None, (0, 0), (1, 0), (0, 1)]}[form]
        if n >= len(table):
            raise Unknown('condition per channel')
        return table[n]

    # ---- operands
    def finish(self, bank, num, double, bits):
        if bank == 'special':
            if num & 0x40:
                raise Unknown('system register')
            return Operand('const', num)
        if double and bank != 'imm':
            num = num << 1 & 0xff
        limit = (1 << bits) - (8 if double else 4)
        if bank == 'r' and num >= limit:
            return Operand('i', num - limit >> (1 if double else 0))
        return Operand('s' if self.once and bank in 'rop' else bank, num)

    def dest(self, bank, extended, num, double, bits):
        name = (['s', 'special', 'index', 'indexed'] if extended else ['r', 'o', 'p', 'indexed'])[bank]
        return self.finish(name, num, double, bits)

    def source(self, bank, extended, num, double, bits, swizzle=PLAIN, neg=0, absolute=0):
        name = (['indexed1', 'special', 'imm', 'indexed2'] if extended else ['r', 'o', 'p', 's'])[bank]
        op = self.finish(name, num, double, bits)
        op.swizzle, op.neg, op.absolute = swizzle, neg, absolute
        return op

    @staticmethod
    def channels(mask):
        return [c for c in range(4) if mask >> c & 1]

    # ---- instructions
    def run(self, word):
        for name, (care, want, places) in FIELDS.items():
            if word & care == want:
                f = {k: sum((word >> b & 1) << len(at) - 1 - i for i, b in enumerate(at)) for k, at in places.items()}
                return getattr(self, name, self.missing)(f)
        self.missing(None)

    def missing(self, f):
        raise Unknown('instruction')

    def smlsi(self, f):
        self.steps = [[n >> 2 * i & 3 for i in range(4)] if listed else [i * (n - 256 if n > 127 else n) for i in range(16)]
                      for n, listed in ((f['e'], f['d']), (f['a'], f['r']), (f['b'], f['c']), (f['f'], f['i']))]

    @staticmethod
    def half_mask(op, mask, kind):
        if op.bank == 'i':
            return mask
        return (3 if mask & 1 else 0) | (12 if mask & 4 else 0) if kind == 'f16' else mask & 3

    def vmad2(self, f):
        kind = 'f16' if f['d'] else 'f32'
        dest = self.dest(f['t'], 0, f['h'], True, 7)
        a = self.finish('rp'[f['k']], f['l'], True, 7)
        a.swizzle, a.absolute = MAD_0[f['j'] | f['r'] << 2], f['c']
        b = self.source(f['f'], f['b'], f['q'], True, 7, MAD_1[f['z'] | f['i'] << 2], f['m'] & 1, f['m'] >> 1)
        c = self.source(f['g'], f['a'], f['u'], True, 7, MAD_2[f['w']], f['o'] & 1, f['o'] >> 1)
        channels = self.channels(self.half_mask(dest, f['e'], kind))
        x, y, z = (self.load(op, kind, channels) for op in (a, b, c))
        self.store(dest, kind, {n: self.let('float', f'{x[i]} * {y[i]} + {z[i]}') for i, n in enumerate(channels)}, self.pred(f['p'], 'short'))

    @staticmethod
    def alu(op, x, y):
        return {'mul': f'{x} * {y}', 'add': f'{x} + {y}', 'sub': f'{x} - {y}', 'frc': f'{x} - floor({y})', 'min': f'min({x}, {y})', 'max': f'max({x}, {y})', 'dsx': f'dFdx({x})', 'dsy': f'dFdy({x})',
                'rcp': f'1.0 / {x}', 'rsq': f'inversesqrt({x})', 'log': f'log2({x})', 'exp': f'exp2({x})'}[op]

    def vnmad32(self, f, kind='f32'):
        op = ['mul', 'add', 'frc', 'dsx', 'dsy', 'min', 'max', 'dot'][f['g']]
        code = f['z'] | f['i'] << 7 | f['c'] << 9 | f['r'] << 10
        dest = self.dest(f['t'], f['d'], f['f'], True, 7)
        a = self.source(f['k'], f['b'], f['h'], True, 7, [self.free(code >> 3 * i & 7) for i in range(4)], f['m'] & 1, f['m'] >> 1)
        b = self.source(f['l'], f['a'], f['j'], True, 7, V4[f['w']], 0, f['o'])
        channels, used = self.channels(f['e']), PLAIN if op == 'dot' else self.channels(f['e'])
        x, y = self.load(a, kind, used), self.load(b, kind, used)
        if op == 'dot':
            total = self.let('float', ' + '.join(f'{p} * {q}' for p, q in zip(x, y)))
            values = {c: total for c in channels}
        else:
            values = {c: self.let('float', self.alu(op, x[i], y[i])) for i, c in enumerate(channels)}
        self.store(dest, kind, values, self.pred(f['p'], 'vector'))

    @staticmethod
    def free(n):  # x y z w 0 1 2 half, as my x y z w 0 1 half 2
        return {6: 7, 7: 6}.get(n, n)

    def vnmad16(self, f):
        self.vnmad32(f, 'f16')

    def repeat(self, count, *ops):
        """The operands of each round of a repeated instruction, from (operand, width of a register)."""
        for turn in range(count + 1):
            result = []
            for index, (op, width) in enumerate(ops):
                step = self.steps[index][turn] if self.steps else turn
                step *= 0 if op.bank in ('const', 'imm') else 1 if op.bank == 'i' else width
                result.append(Operand(op.bank, op.num + step, op.swizzle, op.neg, op.absolute))
            yield result

    def vmad(self, f):
        table, more = (V4, V4X) if f['o'] else (V3, V3X)
        pick = lambda n, extended: (more if extended else table)[n]
        dest = self.dest(f['k'], f['d'], f['m'], True, 7)
        a = Operand('i', f['l'], pick(f['q'], f['z']), f['x'], f['i'])
        b = self.source(f['j'], f['r'], f['B'], True, 7, pick(f['A'], f['y']), f['c'], f['b'])
        c = Operand('i', f['v'], pick(f['u'], f['g']), f['f'], f['h'])
        channels = self.channels(f['w'])
        outside, inside = [(4, 0), (0, 1), (4, 1), (0, 0)][f['a']]  # what a repeat moves on: b and the result, or a and c
        for turn in range(f['t'] + 1):
            x, y, z = (self.load(op, 'f32', channels) for op in (a, b, c))
            self.store(dest, 'f32', {n: self.let('float', f'{x[i]} * {y[i]} + {z[i]}') for i, n in enumerate(channels)}, self.pred(f['p'], 'vector'))
            a.num, c.num = a.num + inside, c.num + inside
            b.num += 0 if b.bank in ('const', 'imm') else inside if b.bank == 'i' else outside
            dest.num += 1 if dest.bank == 'i' else outside

    def vdp(self, f):
        dest = self.dest(f['k'], f['d'], f['j'], True, 7)
        a = self.source(f['h'], f['r'], f['u'], True, 7, [self.free(f[k]) for k in 'xyqm'], f['b'], f['f'])
        b = Operand('i', f['i'], (V4 if f['o'] else V3)[f['z']], 0, f['g'])
        used = PLAIN if f['o'] else PLAIN[:3]
        for turn in range(f['t'] + 1):  # each round writes the next channel
            total = self.let('float', ' + '.join(f'{p} * {q}' for p, q in zip(self.load(a, 'f32', used), self.load(b, 'f32', used))))
            self.store(dest, 'f32', {(c + turn) % 4: total for c in self.channels(f['w'])}, self.pred(f['p'], 'vector'))
            a.num += {0: 4, 2: 4}.get(f['a'], 0) if a.bank != 'i' else 1
            b.num += 1 if f['a'] in (1, 2) else 0

    COUNTS = {'mad': 3, 'dot': 2, 'ssq': 1, 'mul': 2, 'add': 2, 'mov': 1, 'rsq': 1, 'rcp': 1, 'fmad': 3, 'fadd': 2, 'fmul': 2, 'frc': 2, 'exp': 1, 'log': 1}
    VECTOR = ('mad', 'dot', 'ssq', 'mul', 'add', 'mov')

    def vdual(self, f):
        names = ['mad', 'dot', 'ssq', 'mul', 'add', 'mov', 'rsq', 'rcp', 'fmad', 'fadd', 'fmul', 'frc', 'exp', 'log', None, None]
        four, kind = f['c'], 'f16' if f['t'] else 'f32'
        first, second = names[(not four and f['d']) << 3 | f['a']], names[f['l'] << 3 | f['o']]
        if not first or not second or second == 'mad':
            raise Unknown('pair of instructions')
        n1, n2, config = self.COUNTS[first], self.COUNTS[second], f['h']
        sources1 = {1: ['u', '0', '1', '2'], 2: ['u1', '0u', '01', ''], 3: ['u12', '0u2', '01u', '012']}[n1][config]
        sources2 = {(1, 1): ['0', 'u', 'u', 'u'], (1, 2): ['01', 'u1', '0u', '1u'], (1, 3): ['012', 'u12', '0u2', '0u1'], (2, 1): ['0', '1', 'u', ''], (2, 2): ['02', '12', '2u', ''], (3, 1): ['0', '1', '2', 'u']}.get((n1, n2), [''] * 4)[config]
        if not sources1 or not sources2:
            raise Unknown('pair of instructions')
        table = lambda n, extended: ((DUAL4X if extended else DUAL4) if four else (DUAL3X if extended else DUAL3))[n]

        def operand(name, vector):
            if name == 'u':
                return self.source(f['f'], 0, f['z'], vector, 8 if vector else 7, table(f['u'], n1 < 2 and f['j']), f['n'], n1 < 2 and f['q'])
            if name == '0':
                return Operand('i', f['x'], table(f['i'], 0))
            if name == '1':
                return Operand('i', f['v'], table(f['w'], f['p']), f['g'])
            return Operand('i', f['j'] << 1 | f['q'] if n1 >= 2 else 2)
        outer = first if f['r'] else second
        unified = self.dest(f['m'], 0, f['b'], outer in ('mad', 'mul', 'add', 'mov'), 8 if outer in ('mad', 'mul', 'add', 'mov') else 7)
        inner = Operand('i', f['e'])
        written = f['y'] | (four and f['d']) << 3

        def mask(name, op):
            if op.bank == 'i':
                return 15 if four else 7
            return (15 if f['t'] else 3) if name in ('mad', 'mul', 'add', 'mov') else (3 if f['t'] else 1)
        results = []
        for name, sources, op, is_outer in ((first, sources1, unified if f['r'] else inner, f['r']), (second, sources2, inner if f['r'] else unified, not f['r'])):
            channels = self.channels(mask(name, op) if is_outer else written)
            used = PLAIN[:3 + four] if name in ('dot', 'ssq') else channels if name in self.VECTOR else [0]
            v = [self.load(operand(s, name in self.VECTOR), kind, used) for s in sources]
            if name in ('dot', 'ssq'):
                values = [' + '.join(f'{p} * {q}' for p, q in zip(v[0], v[-1]))]
            elif name in ('mad', 'fmad'):
                values = [f'{x} * {y} + {z}' for x, y, z in zip(*v)]
            elif name == 'mov':
                values = v[0]
            else:
                values = [self.alu(name.lstrip('f') if name != 'frc' else name, x, y) for x, y in zip(v[0], v[-1])]
            values = [self.let('float', value) for value in values]
            results.append((op, {c: values[i if len(values) > 1 else 0] for i, c in enumerate(channels)}))
        for op, values in results:
            self.store(op, kind, values, self.pred(f['s'], 'short'))

    def vcomp(self, f):
        kinds = ['f32', 'f16', 'c10', None]
        dest = self.dest(f['t'], f['e'], f['g'], True, 8)
        a = self.source(f['k'], f['r'], f['h'], True, 8, PLAIN, f['m'] & 1, f['m'] >> 1)
        if f['a']:
            raise Unknown('repeated function')
        value = self.let('float', self.alu(['rcp', 'rsq', 'log', 'exp'][f['b']], self.load(a, kinds[f['c']], [f['f']])[0], ''))
        self.store(dest, kinds[f['d']], {c: value for c in self.channels(f['w'])}, self.pred(f['p']))

    def vmov(self, f):
        kind = [None, None, 'u32', 'c10', 'f16', 'f32', None, None][f['o']]
        if not kind or f['m'] == 3:
            raise Unknown('move')
        double, bits = kind != 'u32', 7 if kind != 'u32' else 6
        swizzle = V4[f['w']] if double else PLAIN
        dest = self.dest(f['l'], f['d'], f['j'], double, bits)
        a = self.source(f['f'], f['c'], f['u'], double, bits, swizzle)
        b = self.source(f['g'], f['b'], f['v'], double, bits, swizzle)
        mask = self.half_mask(dest, f['h'], kind) if kind in ('f16', 'f32') else f['h'] if double else 1
        channels = self.channels(mask)
        test = self.finish(('os' if f['e'] else 'rp')[f['k']], f['q'], double, bits)
        test.swizzle = swizzle if f['r'] else PLAIN
        width = 2 if double else 1
        for d, t, x, y in self.repeat(f['a'], (dest, width), (test, width), (a, width), (b, width)):
            if not f['m'] and kind == 'f32' and 'i' not in (d.bank, x.bank) and x.bank != 'const' and not self.condition(self.pred(f['p'])) and x.bank != 'imm':
                moved = {c: self.registers.get((x.bank, x.num + x.swizzle[c])) for c in channels if x.swizzle[c] < 4}  # whatever they hold
                if len(moved) == len(channels) and all(v and v[0] != 'c10' for v in moved.values()):
                    for c, value in moved.items():
                        self.registers[d.bank, d.num + c] = value
                    continue
            values = self.load(x, kind, channels) if kind != 'u32' else [self.whole(x)]
            if f['m']:
                other = self.load(y, kind, channels) if kind != 'u32' else [self.whole(y)]
                tested = self.load(t, 'u8' if f['m'] == 2 else kind, channels) if kind != 'u32' else [f'int({self.whole(t)})']
                sign = ['==', '!=', '<', '<='][f['t'] << 1 | f['i']]
                zero = '0' if kind == 'u32' else '0.0'
                values = [self.let('uint' if kind == 'u32' else 'float', f'{t} {sign} {zero} ? {x} : {y}') for t, x, y in zip(tested, values, other)]
            self.store(d, kind, dict(zip(channels, values)), self.pred(f['p']))

    def vpck(self, f):
        kinds = ['u8', None, None, 'u16', 'i16', 'f16', 'f32', 'c10']
        have, want = kinds[f['f']], kinds[f['t']]
        if (have, want, f['h'], f['a'], f['m']) == ('f32', 'i16', 0, 0, 1):  # a whole number, only seen as an index
            value = self.load(self.source(f['k'], f['r'], f['q'], True, 7), have, [f['x'] | f['v'] << 1])[0]
            self.store(self.dest(f['b'], f['d'], f['g'], False, 7), 'u32', {0: f'uint(int({value})) & 0xffffu'}, self.pred(f['p']))
            return
        if None in (have, want) or 'i16' in (have, want) or 'u16' in (have, want) or f['a']:
            raise Unknown('conversion')
        dest = self.dest(f['b'], f['d'], f['g'], False, 7)
        if want == 'c10' and dest.bank != 'i':
            dest.num &= 0x3f
        select = [f['x'] | (f['v'] if have == 'f32' else f['w'] & 1) << 1, f['i'], f['j'], f['o']]
        channels = self.channels(f['m'])
        if not f['h'] and 'u8' in (have, want) and not (have != 'u8' and want != 'u8'):
            order = [select[i % 2] for i in range(4)] if f['m'] == 15 else select
            for i, c in enumerate(channels):
                select[c] = order[i]
            if have != want:
                raise Unknown('conversion without scale')
        if have == 'u8':
            a = self.source(f['k'], f['r'], f['v'] | f['q'] << 1, False, 7, select)
            values = self.load(a, 'u8', channels)
        elif have == 'f32':
            pair = [self.source(f['k'], f['r'], f['q'], True, 7), self.source(f['l'], f['c'], f['w'], True, 7)]
            if pair[1].bank == 'imm':  # all four from the first
                pair[0].swizzle = select
                values = self.load(pair[0], 'f32', channels)
            else:
                values = [self.load(pair[select[c] // 2], 'f32', [select[c] % 2])[0] for c in channels]
        else:
            values = self.load(self.source(f['k'], f['r'], f['q'], True, 7, select), have, channels)
        if want == 'u8' and have != 'u8':
            values = [f'clamp({v}, 0.0, 1.0)' for v in values]
        self.store(dest, want, dict(zip(channels, values)), self.pred(f['p']))

    def i16mad(self, f):
        dest = self.dest(f['i'], f['d'], f['u'], False, 7)
        if dest.bank != 'index' or dest.num not in (1, 2) or f['m'] != 2 or any(f[k] for k in 'pareltgh') or f['f'] > 1 or f['o'] > 1:
            raise Unknown('16-bit operation')
        a = self.whole(self.finish('r', f['v'], False, 7))
        b, c = self.source(f['j'], f['c'], f['w'], False, 7), self.source(f['q'], f['k'], f['x'], False, 7)
        if (b.bank, c.bank) != ('imm', 'imm'):
            raise Unknown('16-bit operation')
        self.index[f'indexed{dest.num}'] = self.let('int', f'(int({a} << 16u) >> 16) * {b.num} + {c.num}')

    def compare(self, f, op_name, channels, a, b):
        """One true/false per channel."""
        kind = 'f32'
        if f['kind'] == 0:
            names = {2: 'add', 3: 'frc', 4: 'rcp', 5: 'rsq', 6: 'log', 7: 'exp', 8: 'dot', 9: 'min', 10: 'max', 11: 'dsx', 12: 'dsy', 13: 'mul', 14: 'sub'}
            kind = 'f32' if f['full'] else 'f16'
            name = names.get(op_name)
            if not name:
                raise Unknown('test')
            used = PLAIN if name == 'dot' else channels
            x, y = self.load(a, kind, used), self.load(b, kind, used)
            if name == 'dot':
                values = [self.let('float', ' + '.join(f'{p} * {q}' for p, q in zip(x, y)))] * len(channels)
            else:
                values = [self.let('float', self.alu(name, p, q)) for p, q in zip(x, y)]
            zero = '0.0'
        elif f['kind'] == 3 and op_name in (0, 1, 2):
            values, zero = [self.let('int', f'int({self.whole(a)} {"&|^"[op_name]} {self.whole(b)})')], '0'
        else:
            raise Unknown('test')
        if f['zero'] == 0 or f['sign'] == 3:
            if f['all'] and f['sign'] in (1, 2):
                sign = '<' if f['sign'] == 1 else '>='
            else:
                raise Unknown('test')
        else:
            sign = {(2, 0): '!=', (2, 1): '<', (2, 2): '>', (1, 0): '==', (1, 1): '<=', (1, 2): '>='}.get((f['zero'], f['sign']))
            if not sign:
                raise Unknown('test')
        return [f'{v} {sign} {zero}' for v in values]

    def vtst(self, f):
        if f['h'] > 3 or f['t']:
            raise Unknown('test of several channels')
        double = f['l'] == 0
        a = self.source(f['k'], f['c'], f['j'], double, 8 if double else 7, PLAIN, f['r'])
        b = self.source(f['f'], f['e'], f['q'], double, 8 if double else 7, [0] * 4 if f['v'] and double else PLAIN)
        result = self.compare({'kind': f['l'], 'full': f['a'], 'zero': f['z'], 'sign': f['i'], 'all': f['m']}, f['u'], [f['h']], a, b)[0]
        when = self.condition(self.pred(f['p']))
        self.predicates[f['n']] = self.let('bool', f'{when} ? {result} : {self.predicates.get(f["n"], "false")}' if when else result)

    def vtstmsk(self, f):
        double = f['l'] == 0
        if not double or not f['w'] or f['a'] == 3:
            raise Unknown('test into a register')
        a = self.source(f['n'], f['r'], f['h'], double, 8, PLAIN, f['t'])
        b = self.source(f['k'], f['c'], f['j'], double, 8, [0] * 4 if f['v'] else PLAIN)
        dest, kind = self.dest(f['b'], f['d'], f['f'], double, 8), 'f32' if f['e'] else 'f16'
        channels = PLAIN if f['a'] != 1 or kind == 'f16' else PLAIN[:2]
        if f['a'] == 2 and dest.bank != 'i' and kind == 'f32':
            channels = PLAIN[:2]
        tests = self.compare({'kind': 0, 'full': f['e'], 'zero': f['z'], 'sign': f['i'], 'all': f['m']}, f['g'], channels, a, b)
        if f['a'] == 0:  # one byte per channel
            kind = 'u8'
        self.store(dest, kind, {c: self.let('float', f'{t} ? 1.0 : 0.0') for c, t in zip(channels, tests)}, self.pred(f['p']))

    def whole(self, op):
        """All 32 bits of a register, or a number in the instruction."""
        if op.bank == 'imm':
            return f'{op.num}u'
        if op.bank == 'const':
            return f'{CONSTANTS[0][op.num]}u'
        if op.bank == 'i':
            return self.let('uint', f'floatBitsToUint({self.internal[op.num][0]})')
        return self.view(op.bank, op.num, 'u32')[0]

    def vbw(self, f):
        dest = self.dest(f['k'], f['d'], f['j'], False, 7)
        a, b = self.source(f['f'], f['c'], f['m'], False, 7), self.source(f['g'], f['x'], f['q'], False, 7)
        if f['w']:
            raise Unknown('16-bit operation')
        for op1, _, op2, op3 in self.repeat(f['a'], (dest, 1), (a, 1), (a, 1), (b, 1)):
            self.bitwise(f, op1, op2, op3)

    def bitwise(self, f, dest, a, b):
        name = {(2, 0): '&', (2, 1): '|', (3, 0): '^', (3, 1): '^', (4, 0): '<<', (5, 0): '>>'}.get((f['o'], f['b']))
        if not name:
            raise Unknown('shift')
        if b.bank == 'imm':
            value = f['q'] | f['l'] << 7 | f['h'] << 14
            value = (value << f['t'] | value >> 32 - f['t']) & 0xffffffff
            value ^= 0xffffffff if f['i'] else 0
            if (name in '|^' and value == 0 or name == '&' and value == 0xffffffff) and dest.bank != 'i' and a.bank in 'rosp' and not self.condition(self.pred(f['p'])):
                if (a.bank, a.num) in self.registers:  # a plain copy
                    self.registers[dest.bank, dest.num] = self.registers[a.bank, a.num]
                return
            y = f'{value}u'
        else:
            y = self.whole(b)
            if f['t']:
                y = self.let('uint', f'{y} << {f["t"]}u | {y} >> {32 - f["t"]}u')
            y = f'~{y}' if f['i'] else y
        result = self.let('uint', f'{self.whole(a)} {name} {y}')
        if dest.bank == 'i':
            self.store(dest, 'f32', {0: f'uintBitsToFloat({result})'}, self.pred(f['p']))
        else:
            self.store(dest, 'u32', {0: result}, self.pred(f['p']))

    def limm(self, f):
        value = f['v'] | f['m'] << 21 | f['i'] << 26
        dest = self.dest(f['t'], f['d'], f['u'], False, 7)
        self.store(dest, 'f32', {0: number(struct.unpack('<f', struct.pack('<I', value))[0])}, self.pred(f['p']))

    # ---- colour blending, on bytes or 10-bit colours (register numbers from 64)
    def colour(self, op):
        ten = op.bank in 'rosp' and op.num & 0x40
        if ten:
            op.num &= 0x3f
        return op, 'c10' if ten else 'u8'

    def blend(self, dest, mask, values, when):
        dest, kind = self.colour(dest)
        low, high = ('-2.0', '2.0') if kind == 'c10' or dest.bank == 'i' else ('0.0', '1.0')
        self.store(dest, kind, {c: self.let('float', f'clamp({values[c]}, {low}, {high})') for c in self.channels(mask)}, when)

    @staticmethod
    def join(op, x, y):
        return [f'{x} + {y}', f'{x} - {y}', f'min({x}, {y})', f'max({x}, {y})'][op]

    @staticmethod
    def factor(value, complement):
        return {'0.0': '1.0', '1.0': '0.0'}.get(value, f'(1.0 - {value})') if complement else value

    def sop2(self, f):
        if f['o'] or f['x'] or f['y']:
            raise Unknown('colour blend')
        a, b = (self.load(*self.colour(op), PLAIN) for op in (self.source(f['k'], f['r'], f['z'], False, 7), self.source(f['j'], f['b'], f['A'], False, 7)))
        a = [self.factor(v, f['u']) for v in a]
        colour = lambda n, c: {0: '0.0', 1: a[c], 2: b[c], 3: a[3], 4: b[3]}[n]
        alpha = lambda n: {0: '0.0', 1: a[3], 2: b[3]}[n]
        try:
            values = [self.join(f['v'], f'{a[c]} * {self.factor(colour(f["g"], c), f["c"])}', f'{b[c]} * {self.factor(colour(f["h"], c), f["m"])}') for c in range(3)]
            values.append(self.join(f['w'], f'{a[3]} * {self.factor(alpha(f["a"]), f["f"])}', f'{b[3]} * {self.factor(alpha(f["l"]), f["i"])}'))
        except KeyError:
            raise Unknown('colour blend') from None
        self.blend(self.dest(f['t'], f['d'], f['q'], False, 7), 15, values, self.pred(f['p'], 'short'))

    def sop2m(self, f):
        a, b = (self.load(*self.colour(op), PLAIN) for op in (self.source(f['k'], f['r'], f['h'], False, 7), self.source(f['g'], f['b'], f['i'], False, 7)))
        pick = lambda n, c: {0: '0.0', 2: a[c], 3: a[3], 6: b[c], 7: b[3]}[n]
        try:
            values = [self.join(f['a'] if c == 3 else f['c'], f'{a[c]} * {self.factor(pick(f["l"], c), f["m"])}', f'{b[c]} * {self.factor(pick(f["f"], c), f["o"])}') for c in range(4)]
        except KeyError:
            raise Unknown('colour blend') from None
        self.blend(self.dest(f['t'], f['d'], f['u'], False, 7), f['w'] >> 1 | (f['w'] & 1) << 3, values, self.pred(f['p'], 'short'))

    # ---- textures
    def sample(self, block):
        unit = block[13]
        sampler = next((n for n, s in self.symbols.items() if s['type'].startswith('sampler') and s['offset'] == unit), None)
        if not sampler:
            raise Unknown('texture')
        size = 3 if self.symbols[sampler]['type'] == 'samplerCube' else 2
        extra = ''
        if block[27] >> 11 == 0b11100:  # coordinates from registers
            word = sum(v << 16 * i for i, v in enumerate(block[24:28]))
            f = {k: sum((word >> b & 1) << len(at) - 1 - i for i, b in enumerate(at)) for k, at in FIELDS['smp'][2].items()}
            kind = ('f32', 'f16', 'c10')[f['g']]
            where = self.finish(('os' if f['r'] else 'rp')[f['k']], f['q'], True, 8)
            coords = self.load(where, kind, range(size))
            if f['l']:
                if f['l'] == 3:
                    raise Unknown('texture with gradients')
                more = self.source(f['j'], f['e'], f['v'], True, 8)
                extra = ', ' + self.load(more, kind, [0])[0]
        else:
            coords = [self.varying(4 * (block[24] - 1) + c) for c in range(size)] if block[24] < 15 else None
            if not coords:
                raise Unknown('texture coordinate')
        call = 'textureLod' if extra and f['l'] == 2 else 'texture'
        self.samples[block[10]] = self.let('vec4', f'{call}({sampler}, vec{size}({", ".join(coords)}){extra})')

    def unpack(self, block):
        texel = self.samples[block[9]]
        for c in self.channels(block[12]):
            bank, num, form, part = (block[at + c] for at in (14, 18, 22, 26))
            op = Operand({1: 'r', 3: 'p'}[bank], num)
            kind = {0: 'f32', 1: 'f32', 2: 'f16', 3: 'c10', 4: 'u8'}[form]
            self.store(op, kind, {part // 2 if kind == 'f16' else part: f'{texel}.{"xyzw"[c]}'})

    # ---- names
    def varying(self, offset):
        kind = OUT if self.program['vertex'] else IN
        for name, s in self.symbols.items():
            if s['kind'] == kind and not name.startswith('gl_') and s['offset'] <= offset < s['offset'] + 4 * max(1, s['count']):
                row, c = divmod(offset - s['offset'], 4)
                if c >= SIZE[s['type']]:
                    return '0.0'
                return name + (f'[{row}]' if s['count'] > 1 else '') + ('' if s['type'] == 'float' else '.' + 'xyzw'[c])
        return None

    def constant(self, index):
        for name, s in self.symbols.items():
            if s['kind'] != UNIFORM or s['type'].startswith('sampler'):
                continue
            kind = s['type']
            stride = {'mat4': 16, 'mat3': 12}.get(kind, 4)
            element, rest = divmod(index - s['offset'], stride)
            if index < s['offset'] or element >= max(1, s['count']):
                continue
            row, c = divmod(rest, 4)
            if not kind.startswith('mat') and c >= SIZE[kind] or kind == 'mat3' and c > 2:
                continue
            item = name + (f'[{element}]' if s['count'] > 1 else '')
            if kind.startswith('mat'):
                return f'{item}[{row}][{c}]'
            value = item if SIZE[kind] == 1 else f'{item}.{"xyzw"[c]}'
            return f'float({value})' if kind in ('bool', 'bvec2', 'int') else value
        return number(self.program['numbers'][index]) if index < len(self.program['numbers']) else '0.0'

    @staticmethod
    def without_calls(blocks):
        """Puts the code of a subroutine wherever it is called"""
        ends = [i for i, (kind, block) in enumerate(blocks) if kind == 'branch' and block[2] & 0xc0 == 0x80]
        if not ends:
            return blocks
        called = {block[4] for kind, block in blocks if kind == 'branch' and block[2] & 0x200}
        start = next(i for i, (kind, block) in enumerate(blocks) if kind == 'label' and block[0] in called)
        routine = blocks[start + 1:ends[0]]
        if len(ends) > 1 or len(called) > 1 or any(kind != 'code' for kind, _ in routine) or any(block[3] >> 8 & 7 for kind, block in blocks if kind == 'branch' and block[2] & 0x280):
            raise Unknown('subroutine')
        result = []
        for kind, block in blocks[:start] + blocks[ends[0] + 1:]:
            result += routine if kind == 'branch' and block[2] & 0x200 else [(kind, block)]
        return result

    def body(self):
        p, base = self.program, self.program['base']
        for kind, *rest in p['constants']:
            if kind == 5:
                low, high, num, _ = rest  # 32 bits: white, a number, or something packed, which would be lost as a number
                value = low | high << 16
                if value == 0xffffffff:
                    self.registers['s', base + num] = ('u8', ['1.0'] * 4)
                elif value and not value >> 23 & 0xff:
                    self.registers['s', base + num] = ('u32', [f'{value}u'])
                else:
                    self.registers['s', base + num] = ('f32', [number(struct.unpack('<f', struct.pack('<I', value))[0])])
            elif kind == 3:
                index, skip, num, shift = rest
                if not skip:
                    self.store(Operand('s', base + num), 'c10', {shift // 10: self.constant(index)})
            elif kind == 2:
                self.store(Operand('s', base + rest[1]), 'f16', {rest[2] // 16: self.constant(rest[0])})
            elif kind == 1:
                self.store(Operand('s', base + rest[1]), 'f32', {0: self.constant(rest[0])})
            else:
                raise Unknown('constant')
        if p['vertex']:
            for name, s in self.symbols.items():
                if s['kind'] == ATTRIBUTE:
                    for c in range(4):
                        have = SIZE[s['type']]
                        value = (name if have == 1 else f'{name}.{"xyzw"[c]}') if c < have else '1.0' if c == 3 else '0.0'
                        self.registers['p', s['offset'] + c] = ('f32', [value])
        num = 0
        for source, unit, slot, size, form, width in p['inputs']:
            kind = {0: 'u8', 1: 'f32', 2: 'f16', 3: 'c10', 4: 'u8'}[form]
            if source == 4:
                values = [self.varying(4 * (slot - 1) + c) or '0.0' for c in range(size)]
                self.store(Operand('p', num), kind, dict(enumerate(values)))
            elif source not in (0, 12):  # 12 only keeps a register free for the result
                raise Unknown(f'input {source}')
            num += width
        for kind, block in self.without_calls(p['blocks']):
            if kind == 'label':
                self.once = block[0] == p['blocks'][0][1][0]  # code that runs once on the constants, before all vertices or pixels
                self.guards.pop(block[0], None)
            elif kind == 'branch':
                pred = self.pred(block[3] >> 8 & 7)
                old = self.guards.get(block[4])
                name = 'true' if not pred else ('!' if pred[1] else '') + self.predicates.get(pred[0], 'false')
                here = ' && '.join(g for g in self.guards.values()) or 'true'
                self.guards[block[4]] = self.let('bool', f'!({here} && {name})' + (f' && {old}' if old else ''))
            elif kind == 'code':
                for word in block:
                    self.run(word)
            else:
                getattr(self, kind)(block)
        if p['vertex']:
            get = lambda n: self.view('o', n, 'f32')[0]
            position = 'gl_Position = vec4({});'.format(', '.join(get(c) for c in range(4)))
            outputs = {s['offset'] // 4 + i: (name, s, i) for name, s in self.symbols.items() if s['kind'] == OUT and not name.startswith('gl_') for i in range(s['count'])}
            at = 4  # they follow the position without gaps; a single float takes two registers, one without a name four
            for slot in range(max(outputs, default=-1) + 1):
                if slot not in outputs:
                    at += 4
                else:
                    name, s, i = outputs[slot]
                    parts = [get(at + c) for c in range(SIZE[s['type']])]
                    at += max(2, SIZE[s['type']])
                    self.lines.append(f'{name}{f"[{i}]" if s["count"] > 1 else ""} = {s["type"]}({", ".join(parts)});')
            self.lines.append(position)
        else:
            bank, num = {0: 'r', 1: 'r', 3: 'p'}[p['result'][0]], p['result'][1]
            self.lines.append('fragment_ = vec4({});'.format(', '.join(self.view(bank, num, 'u8'))))
        return self.lines


def read_symbols(data):
    found = {}
    for m in SYMBOL.finditer(data):
        if m[3][0] in TYPES:
            name = m[1].decode()
            found[RESERVED.get(name, name)] = {'type': TYPES[m[3][0]], 'kind': m[4][0], 'count': m[6][0], 'offset': struct.unpack('>H', m[8])[0]}
    return found


def fnv(data):
    value = 0x811c9dc5
    for byte in data:
        value = (value ^ byte) * 0x01000193 & 0xffffffff
    return value


def used(name, kind):
    first = {'float': name, 'bool': f'float({name})', 'int': f'float({name})', 'mat3': name + '[0][0]', 'mat4': name + '[0][0]',
             'sampler2D': f'texture({name}, vec2(0.5)).x', 'samplerCube': f'texture({name}, vec3(1.0)).x', 'bvec2': f'float({name}.x)'}
    return first.get(kind, name + '.x')


def write(data, file):
    symbols = read_symbols(data)
    fragment = data[0x23] == 1
    problem = ''
    try:
        body = Translator(read_program(data), symbols).body()
    except Unknown as error:
        problem = str(error)
        body = ['fragment_ = vec4(0.0);' if fragment else 'gl_Position = vec4(0.0);']
        body += [f'{n}{f"[{i}]" if s["count"] > 1 else ""} = {s["type"]}(0.0);' for n, s in symbols.items() if s['kind'] == OUT and not n.startswith('gl_') and s['count'] for i in range(s['count'])]
    words = {UNIFORM: 'uniform', ATTRIBUTE: 'in', OUT: 'out', IN: 'in'}
    names = [(n, s) for n, s in symbols.items() if s['kind'] in words and s['count'] and not n.startswith('gl_')]
    lines = ['#version 300 es', f'// {file}', 'precision highp float;', 'precision highp int;', 'precision highp samplerCube;'] + ['out vec4 fragment_;'] * fragment
    lines += [f'{words[s["kind"]]} {s["type"]} {n}{f"[{s["count"]}]" if s["count"] > 1 else ""};' for n, s in names]
    # iDrive looks every input up by name, so the PC's compiler must not drop the ones that aren't used
    text = '\n'.join(body)
    target = 'fragment_' if fragment else 'gl_Position'
    body += [f'if ({used(n + ("[0]" if s["count"] > 1 else ""), s["type"])} > 1.0e30) {target}.x += 1.0;' for n, s in names if s['kind'] != OUT and not re.search(rf'\b{n}\b', text)]
    return '\n'.join(lines + ['void main() {'] + ['  ' + b for b in body] + ['}', '']), problem


def main():
    source, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    done, problems = {}, {}
    for file in sorted(source.rglob('*.shd')):
        data = file.read_bytes()
        key = f'{fnv(data):08x}'
        if key not in done:
            done[key] = data
            text, problem = write(data, str(file.relative_to(source)))
            (out / (key + '.glsl')).write_text(text)
            if problem:
                problems.setdefault(problem, []).append(str(file.relative_to(source)))
        elif done[key] != data:
            sys.exit(f'same number for two different shaders: {file}')
    print(len(done), 'shaders,', sum(map(len, problems.values())), 'not translated (they draw nothing):')
    for problem, files in sorted(problems.items(), key=lambda p: -len(p[1])):
        print(f'  {len(files)} {problem}: {files[0]}')


if __name__ == '__main__':
    main()
