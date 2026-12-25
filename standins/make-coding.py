"""Write the coding for the emulator, using the feature table inside BMW's libhmicoding.so.

python3 make-coding.py LIBHMICODING OUTPUT_FOLDER [RECORDINGS]     EVO_SIZE=800x480: the small screen instead of the wide one
python3 make-coding.py LIBHMICODING --list WORD
With a real car's coding in RECORDINGS (tools/record_car.py coding; the newest counts) it uses that and changes only what FOR_THE_PC names.
Without one it starts from BMW's own defaults for older cars (opt/hmi/data/ro/Rueko) and also sets what F20 names.
"""
import collections
import os
import pathlib
import re
import struct
import sys

COUNT = 3751
BLOCKS = {0x3000: 'HMI', 0x3001: 'EXBOX', 0x3002: 'AUDIO_TUNER_TRAFFIC', 0x3003: 'TELEFON_TELEMATIK_ONLINE',
          0x3004: 'SYSTEM_EINSTELLUNGEN', 0x3005: 'DISPLAY_PIP_CONFIG', 0x3006: 'NAVIGATION', 0x3007: 'LANGUAGE',
          0x3008: 'FES', 0x3009: 'EFFICIENT_DYNAMICS', 0x300a: 'SARAH', 0x300b: 'TOUCH_COMMAND', 0x300c: 'HUD',
          0x300d: 'KOMBI', 0x300f: 'CAF_ID'}
DEFAULTS = {'EXBOX': 'ExBox', 'AUDIO_TUNER_TRAFFIC': 'Audio_System', 'SYSTEM_EINSTELLUNGEN': 'System_Adjustment',
            'TELEFON_TELEMATIK_ONLINE': 'Telefon_Telematik_Online'}
# English, and Bluetooth music from an iPhone: BMW's player refuses iPhones in a car without the Apple chip. With the
# chip, but without Apple's own link (iAP, which would really need it), it uses the usual Bluetooth way.
# No driver profiles: their names come from the car, and without them iDrive asks at every start who is driving.
SCREENS = {'1440x540': 'CID_DISPLAY_RES_1440_540 CID_DISPLAY_SIZE_10_25 DISPLAY_SIZE_RESOLUTION_10_25_1440x540 DISPLAY_VARIANTE_breites_display',
           '800x480': 'CID_DISPLAY_RES_800_480 CID_DISPLAY_SIZE_6_5 DISPLAY_SIZE_RESOLUTION_6_5_800x480 DISPLAY_VARIANTE_schmales_display'}
FOR_THE_PC = SCREENS[os.environ.get('EVO_SIZE') or '1440x540'].split() + """
LANGUAGE_ENGLISH_UK_master LANGUAGE_GERMAN_list API_APPLE_AUTH_CHIP_ON_OFF ENT_BTAS_IAP_nicht_aktiv PIA_MMI_kein_pia_menue""".split()
F20 = """BAUREIHE_F20 PRODUKTLINIE_lk HMI_BRAND_bmw HMI_VERSION_id5 HMI_ID_VERSION_id6_light KOMBI_CIC_kombi_high
TYP_LENKUNG_linkslenker RSE_kein_rse""".split()


def table(path):
    data = path.read_bytes()
    start, = struct.unpack_from('<I', data, 28)
    segments = [struct.unpack_from('<8I', data, start + 32 * i) for i in range(struct.unpack_from('<H', data, 44)[0])]

    def at(address):
        return next(s[1] + address - s[2] for s in segments if s[0] == 1 and s[2] <= address < s[2] + s[4])

    def text(address):
        return data[at(address):data.index(b'\0', at(address))].decode('latin1')
    first = at(0x5f79c)
    features = collections.OrderedDict()
    for i in range(1, COUNT - 1):
        _, _, block, first_byte, last_byte, extra, mask, value, _, _, name, _, _, _ = struct.unpack_from('<IIHHHHBBHIIIHH', data, first + 36 * i)
        features.setdefault((block, first_byte + extra, mask), []).append((value, text(name)[3:]))
    return features


def main():
    features = table(pathlib.Path(sys.argv[1]))
    if '--list' in sys.argv:
        for (block, byte, mask), values in features.items():
            if re.search(sys.argv[-1], str(values), re.I):
                print(BLOCKS.get(block, hex(block)), byte, hex(mask), values)
        return
    out, wanted = pathlib.Path(sys.argv[2]), set(FOR_THE_PC)
    recorded = sorted(pathlib.Path(sys.argv[3]).glob('coding-*')) if len(sys.argv) > 3 else []
    base = pathlib.Path(sys.argv[1]).parent.parent / 'data/ro/Rueko'
    blocks = {b: bytearray((base / DEFAULTS.get(n, n)).read_bytes()) for b, n in BLOCKS.items()}
    if recorded:
        # the car hands out 1024 bytes per block; only the first ones, as many as in BMW's defaults, belong to it
        blocks = {b: bytearray((recorded[-1] / ('coding_' + n)).read_bytes()[:len(blocks[b])]) for b, n in BLOCKS.items()}
    else:
        wanted |= set(F20)
    out.mkdir(parents=True, exist_ok=True)
    for (block, byte, mask), values in features.items():
        for value, name in values:
            if name in wanted:
                wanted.remove(name)
                blocks[block][byte] = blocks[block][byte] & ~mask | value << (mask & -mask).bit_length() - 1 & mask
    if wanted:
        sys.exit('no such value: ' + ' '.join(sorted(wanted)))
    print('coding:', 'of a real car, ' + recorded[-1].name if recorded else "BMW's samples")
    for block, name in BLOCKS.items():
        (out / ('coding_' + name)).write_bytes(blocks[block])


main()
