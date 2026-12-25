"""Part of questions.sh: questions.py CAR_LOG LIST FUNCTIONS NAMES
A short run of the emulator holds only a part, so what is in LIST already stays, if it is a value.
Left out: the controller and its buttons (e5), so that nothing looks like a second key press."""
import pathlib
import re
import sys

log, file, functions, names = map(pathlib.Path, sys.argv[1:])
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
wanted = set(file.read_text().split()) if file.exists() else set()
for line in log.read_text(encoding='utf-8').splitlines():
    match = re.match(r'[\d.]+ <- \w+ (\w\w)\.(\w\w)\.001\.0 01 \w\w \w\w ((?:\w\w ?)+)$', line)  # "tell me when these change"
    if match and match[1] != 'e5':
        data = match[3].replace(' ', '')
        wanted |= {f'{match[1]}.{match[2]}.{data[i + 1:i + 4]}' for i in range(0, len(data) - 3, 4)}
good = sorted(q for q in wanted if (q[:2], q[6:]) in values)
file.write_text('\n'.join(good) + '\n')
print(len(good), 'questions; left out, because BMW\'s code does not read them with Get:', *sorted(wanted - set(good)))
