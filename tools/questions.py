"""Part of questions.sh: questions.py CAR_LOG LIST FUNCTIONS NAMES
A short run of the emulator holds only a part, so what is in LIST already stays, if it is a value.
Left out: the controller and its buttons (e5), so that nothing looks like a second key press."""
import pathlib
import re
import sys

log, file, functions, names = map(pathlib.Path, sys.argv[1:])
# Values for gauges. iDrive's data service (libhmiremoting.so) reads them with Get for an app, but iDrive's own pages do not follow
# them, so listen.c asks again and again.
GAUGES = {'05.00.cb8': 'coolant and oil temperature', '05.00.cd0': 'engine speed', '05.00.cd1': 'torque', '05.00.cd9': 'battery',
          '71.00.255': 'inside temperature', '71.00.256': 'outside temperature'}
SECONDS = 5
# Distances of the parking sensors: asked once iDrive reads their block.
PARKING = {'c0.03.c25', 'c0.03.c26', 'c0.03.c27', 'c0.03.cba', 'c0.03.cbb'}
methods = {}  # class -> what BMW's code can do with it
for name in names.read_text().split():
    parts, rest = [], name.removeprefix('_ZN')  # each part has its length in front
    while match := re.match(r'\d+', rest):
        end = match.end() + int(match[0])
        parts.append(rest[match.end():end])
        rest = rest[end:]
    if len(parts) == 3 and re.fullmatch('get|start.*|abort.*', parts[2]):
        methods.setdefault(tuple(parts[:2]), set()).add(parts[2])
values = set()
for block, function, name in re.findall(r'^(\w\w) (\w{3}) _ZTVN(\w+)E$', functions.read_text(), re.M):  # BMW's library prints lines too
    can = next((c for (a, b), c in methods.items() if name == f'{len(a)}{a}{len(b)}{b}'), set())
    if can == {'get'}:
        values.add((block, function))
wanted = {line.split()[0] for line in file.read_text().splitlines() if line} if file.exists() else set()
wanted |= PARKING | set(GAUGES)
for line in log.read_text(encoding='utf-8').splitlines():
    match = re.match(r'[\d.]+ <- \w+ (\w\w)\.(\w\w)\.001\.0 01 \w\w \w\w ((?:\w\w ?)+)$', line)  # "tell me when these change"
    if match and match[1] != 'e5':
        data = match[3].replace(' ', '')
        wanted |= {f'{match[1]}.{match[2]}.{data[i + 1:i + 4]}' for i in range(0, len(data) - 3, 4)}
good = sorted(q for q in wanted if (q[:2], q[6:]) in values)
file.write_text(''.join(q + (f' every {SECONDS}' if q in GAUGES else '') + '\n' for q in good))
print(len(good), 'questions; left out, because BMW\'s code does not read them with Get:', *sorted(wanted - set(good)))
