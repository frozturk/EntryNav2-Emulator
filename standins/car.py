"""Pretend to be the rest of the car: takes the place of BMW's ipcvmost, which needs the car's second processor.
python3 car.py FOLDER_WITH_SOCKETS LOG KEYS    KEYS: a socket that takes the words of press.py

A message is: magic, 0x67 + length (3 bytes), kind, body. A MOST message (kind 2) has its data first, then
address (2 bytes), function block, instance, function (2 bytes), operation, 0."""
import json
import os
import pathlib
import selectors
import socket
import struct
import sys
import time

MAGIC, IDRIVE, CAR = bytes.fromhex('b6421d5d'), 0x100, 0x101
NETWORK_ON, MOST, REGISTER, DEREGISTER, SHADOW, CONFIGURED = 0, 2, 4, 5, 7, 9
GET, START_RESULT, START_RESULT_ACK, ERROR_ACK, STATUS, RESULT_ACK = 1, 2, 6, 9, 0x0c, 0x0d  # a method's result has STATUS' number
POWER = 0xf1  # the block where BMW's own programs hear about power; its message 1: switching off
# what the car says when iDrive asks, and once by itself: (block, instance, function) -> data
STATE = {
    (0xd1, 0x02, 0x430): b'\x03',  # power mode: full on, user on
    (0xd1, 0x02, 0x434): bytes([99]),  # power mode in detail: full on, user on
    (0xd1, 0x02, 0x432): b'\x01',  # early video: stopped
    (0x20, 0x00, 0xc08): bytes([0, 0, 33, 0, 100]),  # volume, its lowest and its highest value: a car says them to whoever asks
    (0x22, 0x02, 0x005): bytes(2),  # amplifier: the list of what is out of order, empty. Without it iDrive shows "No warning tones"
}
# sound: iDrive asks the connection master to connect a source to the speakers; that one tells the source's program to get a
# sound line, which it asks the stream manager for, and then to play
CONNECTIONS, BUILD, REMOVE, TABLE, HEARD, PLAYING = (0x03, 0x00), 0x053, 0x054, 0xc03, 0xc35, 2
KINDS = {0x081: 4, 0x082: 5, 0x093: 6, 0x317: 6, 0x318: 6, 0x319: 4, 0x31a: 3}
STREAMS, GET_LINE, GIVE_LINE_BACK = (0xf3, 0x08), 0x200, 0x201
ALLOCATE, DEALLOCATE, ACTIVITY, OFF, PAUSE, ON = 0x101, 0x102, 0x103, 0, 1, 2
SOURCES = {0x0c7: (0x24, 0x0e, 1)}  # connection -> block, instance, number of the source: Bluetooth music
# an add-on's own sources: EVO_SOURCES="315=24.70.1 317=50.04.1+" (hex); + lies over what plays, which is paused until it ends
OVER = {0x081, 0x082, 0x093}  # a phone rings: iDrive plays that itself
for word in os.environ.get('EVO_SOURCES', '').split():
    connection, source = word.rstrip('+').split('=')
    SOURCES[int(connection, 16)] = tuple(int(n, 16) for n in source.split('.'))
    if word.endswith('+'):
        OVER.add(int(connection, 16))
ADDED = {int(word.split('=')[0], 16) for word in os.environ.get('EVO_SOURCES', '').split()}
REFUSED = [int(word, 16) for word in os.environ.get('EVO_REFUSE', '').split()]  # EVO_REFUSE="318 319": each of these is refused once
# the iDrive controller: block, instance, functions
CONTROLLER, KNOB, BUTTONS = (0xe5, 0x03), 0xc46, 0xc47
TILTS = {'up': 1, 'right': 4, 'down': 7, 'left': 10}
RELEASE_AFTER = 0.15
WHEEL = {'tel': 0x400, 'voice': 0x512}
PHONE = {(0x54, 0x00), (0x50, 0x02)} if os.environ.get('EVO_BT', '0') == '0' else set()
# the car's own values for apps in iDrive's menu; vehicle.c passes them on. The gears, the speed and PDCStatus (1: park assist on, 2: off) are what a real car sends; the calls are not checked.
# The temperatures and the engine speed are written as other projects saw them in a car; ours has not confirmed them
GEARS = {'N': 1, 'R': 2, 'P': 3, 'D': 5}
VEHICLE = {'driving.gear': 3, 'driving.speedActual': 0, 'communication.callStatus0': 0, 'communication.callStatus1': 0, 'sensors.PDCStatus': 2,
           'engine.temperature': '{"temperature":{"engine":50,"oil":38}}', 'sensors.temperatureExterior': 7.0, 'engine.RPMSpeed': 0, 'engine.status': 0,
           'driving.keyPosition': ''}
KEY = {'on': ((9, 2, 13, 0), (10, 5, 13, 0)), 'start': ((12, 9, 13, 0), (13, 11, 13, 1), (12, 5, 13, 2), (10, 5, 13, 2), (10, 7, 13, 2)),
       'stop': ((9, 4, 13, 2), (8, 4, 13, 2), (8, 2, 13, 0)), 'off': ((7, 2, 13, 0), (7, 2, 12, 0), (6, 2, 12, 0))}
KEY_STEP, IDLE = 0.2, 800
# The same for iDrive itself: what a real car (1 series, F20) answers while it stands in P. Without the ignition key iDrive waits 5 seconds
# at its start. The chassis number and the mileage are made up; what has no name here is not known
OWN = (0x05, 0x00)
IGNITION, GEAR, SPEED, REVS, HEAT = 0x21f, 0x228, 0x621, 0xcd0, 0xcb8  # these follow VEHICLE
CAR_VALUES = {(*OWN, function): bytes.fromhex(data) for function, data in {
    0x224: '000000000300',  # ignition key
    0xc75: '30413030303030',  # chassis number, its last seven characters
    0xca0: '0000c350',  # mileage
    0xc01: 'ff00a0a0a0', 0xc02: '0016001700170017', 0xc09: '002e002e002f002d',  # tyres: monitoring is on, pressures, a value for each wheel
    0x22b: '00', 0x22c: '03', 0x800: '00', 0x900: '0ffe', 0x901: 'fc', 0xc0c: '80', 0xc14: '380202020202 00033fffffff',
    0xc16: '010201000204 0303030fffff', 0xc18: 'fe3f3f3f0303030303ffffff', 0xc1f: '020102010101010103010101', 0xc20: '0000030303030303',
    0xc31: '02', 0xc35: '0000020202140201', 0xc38: '000000020001030303ffffff', 0xc50: '07', 0xc7a: '030cffffffffffff', 0xc7b: '0000', 0xc7c: '00'}.items()}

# parking sensors, as the same car sent them: on in reverse and off from 15 km/h (here also in P). Distances from left to right in centimetres.
# The view's two bytes are not from a car but from what iDrive does with them: which view (1: only the sensors), show it (1) or not
PARKING, SENSORS, VIEW = (0xc0, 0x03), 0xc27, 0xc22
NOTHING, NO_SENSOR = 0xfd, 0xfe  # the corners' outer sensors are missing in this car
DISTANCES = {'ahead': 0xc25, 'behind': 0xc26}


def distance(value):
    """value: centimetres in the middle, 20 more at the corners, or 'off' when nothing is near"""
    middle, corner = (NOTHING, NOTHING) if value == 'off' else (min(int(value) + more, NOTHING) for more in (0, 20))
    return bytes([NO_SENSOR, corner, middle, middle, corner, NO_SENSOR])


CAR_VALUES.update({(*PARKING, SENSORS): b'\x20', (*PARKING, VIEW): bytes(2), **{(*PARKING, function): distance('off') for function in DISTANCES.values()}})

CLUSTER, CLOCK = (0xe0, 0x01), 0x515  # the instrument cluster has the clock. Its message is not from a car but from iDrive's code


def clock():
    """This PC's time: position, valid (1) and summer time (2), hour, minute, second, day, weekday (Monday: 1), month, year"""
    now = time.localtime(time.time())  # without the argument it can still be in the minute before
    return struct.pack('>HBBBBBBBH', 0, 3 if now.tm_isdst else 1, now.tm_hour, now.tm_min, now.tm_sec, now.tm_mday, now.tm_wday + 1, now.tm_mon, now.tm_year)


ignition = [10, 5, 13]
POWER_MODES = {'on': {(0xd1, 0x02, 0x430): b'\x03', (0xd1, 0x02, 0x434): bytes([99])}, 'off': {(0xd1, 0x02, 0x430): b'\x02', (0xd1, 0x02, 0x434): b'\x02'}}
if os.environ.get('EVO_IGNITION') == 'off':
    ignition[:] = KEY['off'][-1][:3]
    STATE.update(POWER_MODES['off'])


def follow_vehicle():
    """Put VEHICLE into the values for iDrive; returns those that have changed"""
    speed, revs = VEHICLE['driving.speedActual'], VEHICLE['engine.RPMSpeed']
    heat = json.loads(VEHICLE['engine.temperature'])['temperature']
    before = dict(CAR_VALUES)
    if ignition[0] == 10 and VEHICLE['engine.status'] in (0, 2):
        ignition[1] = 8 if speed else 7 if revs else 5  # ignition on; driving, engine running, engine off
    VEHICLE['driving.keyPosition'] = '{"keyPosition":{"terminalStatus":%d,"vehicleConditionStatus":%d,"terminalStatus30b":%d}}' % tuple(ignition)
    CAR_VALUES.update({(*OWN, function): data for function, data in {
        IGNITION: bytes(ignition),
        GEAR: bytes([VEHICLE['driving.gear']]), SPEED: struct.pack('>H', speed * 64), REVS: struct.pack('>H', revs * 4),
        HEAT: bytes([heat['engine'] + 48, heat['oil'] + 48])}.items()})
    if VEHICLE['driving.gear'] == GEARS['R']:
        CAR_VALUES[(*PARKING, SENSORS)], CAR_VALUES[(*PARKING, VIEW)] = b'\xa0', b'\1\1'
    elif speed >= 15 or VEHICLE['driving.gear'] == GEARS['P']:
        CAR_VALUES[(*PARKING, SENSORS)], CAR_VALUES[(*PARKING, VIEW)] = b'\x20', bytes(2)
    return [key for key, data in CAR_VALUES.items() if before.get(key) != data]


folder, log = pathlib.Path(sys.argv[1]), open(sys.argv[2], 'w', buffering=1)


def note(*words):
    print(f'{time.monotonic():.3f}', *words, file=log)


def tell_vehicle():
    new = folder / 'vehicle.new'
    new.write_text(''.join('%s %s\n' % (name, value if isinstance(value, str) else '{"%s":%s}' % ('state' if 'call' in name else name.split('.')[1], value))
                           for name, value in VEHICLE.items()))
    new.replace(folder / 'vehicle')


def pack(kind, body):
    return MAGIC + struct.pack('>II', 0x67000000 | len(body), kind) + body


def message(block, instance, function, operation, data):
    note('->', f'{block:02x}.{instance:02x}.{function:03x}.{operation:x}', data.hex(' '))
    address = CAR if operation == START_RESULT else IDRIVE  # an answer goes back to the address in the request
    return pack(MOST, data + struct.pack('>HBBHBB', address, block, instance, function, operation, 0))


def status(block, instance, function, data):
    return message(block, instance, function, STATUS, data)


class Car:
    def __init__(self, client):
        self.client, self.buffer, self.blocks = client, b'', {(b, i) for b, i, _ in STATE} | {CONTROLLER, OWN, PARKING, CLUSTER} | PHONE
        self.offered = set()  # what BMW's own programs here offer, such as Bluetooth
        self.sequence, self.position = 0, 0x4000
        self.playing, self.over = None, []  # the connection that plays, and those that lie over it; only the last one is heard
        self.asked = {}  # connection -> iDrive's requests for it, until its source plays
        self.untold = {}  # block of a program -> what its sources are told; the first is on its way
        self.held = set()  # push, tilts and buttons that are down
        self.knob(), self.buttons()
        client.sendall(pack(NETWORK_ON, struct.pack('>H', IDRIVE)) + pack(CONFIGURED, b'\x01'))

    def knob(self):
        self.sequence = self.sequence % 254 + 1
        push, tilt = int('push' in self.held), next((t for w, t in TILTS.items() if w in self.held), 0)
        STATE[(*CONTROLLER, KNOB)] = struct.pack('>BHBBBBB', self.sequence, self.position, push, tilt, 0, 0, 0)
        return status(*CONTROLLER, KNOB, STATE[(*CONTROLLER, KNOB)])

    def buttons(self):
        STATE[(*CONTROLLER, BUTTONS)] = bytes(int(n in self.held) for n in range(1, 8))
        return status(*CONTROLLER, BUTTONS, STATE[(*CONTROLLER, BUTTONS)])

    def tell_change(self):
        changed = follow_vehicle()
        tell_vehicle()
        self.client.sendall(b''.join(status(*name, CAR_VALUES[name]) for name in changed))

    def press(self, words):
        """turn N, push, up, down, left, right, button 1-7 (with hold or let before it: only down or up), off (the car switches off: programs save),
        gear P, R, N or D, speed KMH, engine COOLANT OIL, outside CELSIUS, revs N, call on, off or switch, parking on or off (park assist),
        behind or ahead CENTIMETRES or off (parking sensors), key stop, off, on or start (the engine and the ignition), tel or voice (the wheel's keys, hold or let before it),
        radio, othercall on or off, voicecontrol listens or speaks on or off (the car takes the sound), or say BLOCK INSTANCE FUNCTION DATA (hex)"""
        words = iter(words)
        for word in words:
            release, how = None, word if word in ('hold', 'let') else None
            if how:
                word = next(words)
            if word in ('gear', 'speed', 'call', 'parking', 'engine', 'outside', 'revs'):
                value = next(words)
                if word == 'gear':
                    VEHICLE['driving.gear'] = GEARS[value]
                elif word == 'speed':
                    VEHICLE['driving.speedActual'] = int(value)
                elif word == 'engine':
                    VEHICLE['engine.temperature'] = '{"temperature":{"engine":%d,"oil":%d}}' % (int(value), int(next(words)))
                elif word == 'outside':
                    VEHICLE['sensors.temperatureExterior'] = float(value)
                elif word == 'revs':
                    VEHICLE['engine.RPMSpeed'] = int(value)
                elif word == 'call':
                    VEHICLE['communication.callStatus0'] = {'on': 1, 'off': 0, 'switch': 1 - VEHICLE['communication.callStatus0']}[value]
                else:
                    VEHICLE['sensors.PDCStatus'] = {'on': 1, 'off': 2}[value]
                self.tell_change()
                continue
            if word == 'key':
                turned = next(words)
                STATE.update(POWER_MODES.get(turned, {}))
                self.client.sendall(b''.join(status(*key, STATE[key]) for key in POWER_MODES.get(turned, {})))
                for *ignition[:], VEHICLE['engine.status'] in KEY[turned]:
                    VEHICLE['engine.RPMSpeed'] = IDLE if ignition[1] == 7 else 0
                    self.tell_change()
                    time.sleep(KEY_STEP)
                continue
            if word in DISTANCES:
                key = (*PARKING, DISTANCES[word])
                CAR_VALUES[key] = distance(next(words))
                self.client.sendall(status(*key, CAR_VALUES[key]))
                continue
            if word == 'turn':
                self.position = (self.position + int(next(words))) % 0x10000
                answer = self.knob()
            elif word == 'off':
                answer = b''.join(status(*b, 1, b'') for b in sorted(self.blocks) if b[0] == POWER)
            elif word == 'radio':
                self.client.sendall(message(0x24, 0x70, 0xce5, START_RESULT_ACK, bytes.fromhex('a601a500000100')))
                self.stop(self.playing)
                self.playing = 1
                answer = self.table()
            elif word == 'othercall':
                if next(words) == 'on':
                    self.client.sendall(message(0x24, 0x70, 0xce5, START_RESULT_ACK, bytes.fromhex('a601a500009306')))
                    self.lie_over(0x093)
                else:
                    self.stop(0x093, there=False)
                answer = self.table()
            elif word == 'voicecontrol':
                kind, on = next(words), next(words) == 'on'
                conn = 0x081 if kind == 'listens' else 0x082
                if on:
                    self.client.sendall(message(0x24, 0x70, 0xce5, START_RESULT_ACK, bytes.fromhex('a601a50000%02x%02x' % (conn, 4 if kind == 'listens' else 5))))
                    self.lie_over(conn)
                else:
                    self.stop(conn, there=False)
                answer = self.table()
            elif word == 'say':
                answer = status(*(int(next(words), 16) for _ in range(3)), bytes.fromhex(next(words)))
            elif word in WHEEL:
                self.client.sendall(status(0x15, 0x02, WHEEL[word], bytes([how != 'let'])))
                if not how:
                    time.sleep(RELEASE_AFTER)
                    self.client.sendall(status(0x15, 0x02, WHEEL[word], b'\0'))
                continue
            else:
                what, state = (int(next(words)), self.buttons) if word == 'button' else (word, self.knob)
                if what not in TILTS and what != 'push' and what not in range(1, 8):
                    raise ValueError(word)
                (self.held.discard if how == 'let' else self.held.add)(what)
                answer = state()
                if not how:
                    release = state
            self.client.sendall(answer)
            if release:
                time.sleep(RELEASE_AFTER)
                self.held.discard(what)
                self.client.sendall(release())

    def registry(self):
        """The network master's list of who is there: iDrive's own services, and as part of the car everything else it wants."""
        entries = b''.join(struct.pack('>HBB', IDRIVE if b in self.offered else CAR, *b) for b in sorted(self.blocks | self.offered))
        return status(2, 0, 0xa00, b'\x01') + status(2, 0, 0xa01, entries)

    def announce(self):
        self.client.sendall(self.registry() + b''.join(status(*key, value) for key, value in STATE.items()))

    def table(self):
        STATE[(*CONNECTIONS, TABLE)] = bytes(2) + b''.join(struct.pack('>HB', c, PLAYING) for c in (self.playing, *self.over) if c)
        STATE[(*CONNECTIONS, HEARD)] = bytes(1) + bytes(KINDS.get(c, 0) for c in (self.playing, *self.over) if c)
        return status(*CONNECTIONS, TABLE, STATE[(*CONNECTIONS, TABLE)])

    def tell_source(self, connection, function, *activity):
        """One at a time for each program: the next goes out when the last is answered. So it is clear what an answer is about"""
        if connection in SOURCES:
            queue = self.untold.setdefault(SOURCES[connection][:2], [])
            queue.append((connection, function, activity, self.asked.get(connection)))
            if len(queue) == 1:
                self.send_first(queue)

    def send_first(self, queue):
        connection, function, activity, _ = queue[0]
        *source, number = SOURCES[connection]
        self.client.sendall(message(*source, function, START_RESULT, bytes([number, *activity])))

    def source_answers(self, block, function, operation, data):
        queue = self.untold.get(block)
        if not queue or queue[0][1] != function or operation == STATUS and data[:1] != bytes([SOURCES[queue[0][0]][2]]):
            return  # not an answer: news that nobody needs
        connection, _, _, requests = queue.pop(0)
        if queue:
            self.send_first(queue)
        if requests is None or self.asked.get(connection) is not requests:
            return  # it already plays, or was stopped meanwhile
        activity = ON if connection == self.heard() else PAUSE
        if operation != STATUS or function == ACTIVITY and data[1:2] not in (bytes([ON]), bytes([PAUSE])):
            self.stop(connection, there=function == ACTIVITY)
            self.client.sendall(self.table())
        elif function == ALLOCATE:
            self.tell_source(connection, ACTIVITY, activity)
        else:
            for request in self.asked.pop(connection):
                self.client.sendall(message(*CONNECTIONS, BUILD, RESULT_ACK, request))
            self.client.sendall(self.table())
            if data[1] != activity:  # something else has started or ended since it was told
                self.tell_source(connection, ACTIVITY, activity)

    def refuse(self, request):
        self.client.sendall(message(*CONNECTIONS, BUILD, ERROR_ACK, request[:2] + bytes([7, 1]) + request[2:4]))

    def heard(self):
        return self.over[-1] if self.over else self.playing

    def tell_heard(self, activity):
        if self.heard() not in self.asked:  # one that is still starting is told when it answers
            self.tell_source(self.heard(), ACTIVITY, activity)

    def lie_over(self, connection):
        if connection not in self.over:
            self.tell_heard(PAUSE)
            self.over.append(connection)
            for other in [c for c in self.over[:-1] if c in KINDS and KINDS[c] == KINDS.get(connection)]:
                self.stop(other, there=other in SOURCES)

    def stop(self, connection, there=True):
        """there: its program still runs and has to hear about it"""
        for request in self.asked.pop(connection, ()):
            self.refuse(request)
        if there:
            self.tell_source(connection, ACTIVITY, OFF)
            self.tell_source(connection, DEALLOCATE)
        if connection == self.playing:
            self.playing = None
        elif connection in self.over:
            was_heard = connection == self.heard()
            self.over.remove(connection)
            if was_heard:
                self.tell_heard(ON)

    def sound(self, block, instance, function, operation, data):
        """The parts of the car between iDrive, the program that plays, and the speakers. True: was meant for them"""
        if (block, instance) == CONNECTIONS and operation == START_RESULT_ACK and function in (BUILD, REMOVE):
            connection = int.from_bytes(data[2:4], 'big')
            if function == REMOVE:
                if connection == self.playing or connection in self.over:
                    self.stop(connection)
            elif connection in REFUSED:
                REFUSED.remove(connection)
                self.refuse(data)
                return True
            elif connection in SOURCES and SOURCES[connection][:2] in self.offered:
                if connection in self.asked:
                    self.asked[connection].append(data[:4])
                    return True
                if connection != self.playing and connection not in self.over:
                    if connection in OVER:
                        self.lie_over(connection)
                    else:
                        self.stop(self.playing)
                        self.playing = connection
                    self.asked[connection] = [data[:4]]
                    self.tell_source(connection, ALLOCATE)
                    return True  # iDrive gets its answer when the source plays
            elif connection in OVER and connection not in ADDED:
                self.lie_over(connection)
            elif connection in ADDED:
                self.refuse(data)
                return True
            else:
                self.stop(self.playing)
            self.client.sendall(message(block, instance, function, RESULT_ACK, data[:4]) + self.table())
        elif (block, instance) == STREAMS and operation == START_RESULT and function in (GET_LINE, GIVE_LINE_BACK):
            self.client.sendall(status(block, instance, function, data[:4] + bytes([0, 1, 2, 3]) if function == GET_LINE else data[:3]))
        elif (block, instance) in (source[:2] for source in SOURCES.values()) and function in (ALLOCATE, DEALLOCATE, ACTIVITY) and operation >= STATUS:
            self.source_answers((block, instance), function, operation, data)
        else:
            return False
        return True

    def receive(self, data):
        self.buffer += data
        while len(self.buffer) >= 12:
            length, kind = struct.unpack('>II', self.buffer[4:12])
            length &= 0xffffff
            if len(self.buffer) < 12 + length:
                return
            body, self.buffer = self.buffer[12:12 + length], self.buffer[12 + length:]
            self.handle(kind, body)

    def handle(self, kind, body):
        if kind != MOST or len(body) < 8:
            note({REGISTER: 'offers', DEREGISTER: 'withdraws', SHADOW: 'wants'}.get(kind, f'kind {kind}'), body.hex(' '))
            if kind == SHADOW:  # iDrive wants news from this block: say that it is there, and how things are
                if body[0] != 2:
                    self.blocks.add((body[0], body[1]))
                self.announce()
            elif kind in (REGISTER, DEREGISTER):
                (self.offered.add if kind == REGISTER else self.offered.discard)((body[0], body[1]))
                self.client.sendall(self.registry())
                self.untold.pop((body[0], body[1]), None)
                if kind == DEREGISTER:  # its program has ended: what it played is over
                    gone = [c for c in (self.playing, *self.over) if c in SOURCES and SOURCES[c][:2] == (body[0], body[1])]
                    for connection in gone:
                        self.stop(connection, there=False)
                    if gone:
                        self.client.sendall(self.table())
            return
        address, block, instance, function, operation, _ = struct.unpack('>HBBHBB', body[-8:])
        # news from BMW's own programs can hold names, numbers and messages from a phone: only their length goes into the log
        private = (block, instance) in self.offered and function > ACTIVITY
        note('<-', f'{address:04x} {block:02x}.{instance:02x}.{function:03x}.{operation:x}', f'({len(body) - 8} bytes)' if private else body[:-8].hex(' '))
        if self.sound(block, instance, function, operation, body[:-8]):
            return
        if (block, function) == (2, 0xa01):
            self.announce()
        elif function == 0x001:  # iDrive subscribes: control, its address, then the functions it wants to hear about
            for wanted, in struct.iter_unpack('>H', body[3:-8]):
                self.answer(block, instance, wanted)
        elif operation == GET:
            self.answer(block, instance, function)

    def answer(self, *key):
        if key == (*CLUSTER, CLOCK):
            self.client.sendall(status(*key, clock()))
        for values in (STATE, CAR_VALUES):
            if key in values:
                self.client.sendall(status(*key, values[key]))


folder.mkdir(parents=True, exist_ok=True)
follow_vehicle(), tell_vehicle()
poll = selectors.DefaultSelector()
for name in ('IMC_Vmost_socket', 'IMC_Vmost_socket_high'):
    path = folder / name
    path.unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    path.chmod(0o777)
    server.listen()
    poll.register(server, selectors.EVENT_READ, (name, None))
keys = pathlib.Path(sys.argv[3])
keys.unlink(missing_ok=True)
listener = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
listener.bind(str(keys))
poll.register(listener, selectors.EVENT_READ, ('keys', None))
current, minute = None, None
while True:
    events = poll.select(60 - time.time() % 60)
    if current and minute != time.time() // 60:
        minute = time.time() // 60
        current.answer(*CLUSTER, CLOCK)
    for key, _ in events:
        name, car = key.data
        if name == 'keys':
            words = listener.recv(4096).decode().split()
            note('keys', *words)
            try:
                current.press(words)
            except (AttributeError, KeyError, ValueError, StopIteration, OSError) as error:
                note('keys failed', repr(error))
            continue
        if key.fileobj.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN):
            client, _ = key.fileobj.accept()
            note(name, 'connected')
            car = None if 'high' in name else Car(client)
            current = car or current
            poll.register(client, selectors.EVENT_READ, (name, car))
            continue
        data = key.fileobj.recv(65536)
        if not data:
            note(name, 'closed')
            poll.unregister(key.fileobj)
            if car and car is current:
                current = None
        elif car:
            car.receive(data)
        else:
            note(name, data.hex(' '))
