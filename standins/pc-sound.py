"""Play the sound of the emulator's programs on this PC: python3 pc-sound.py SOCKET LOG
Each connection sends one line (rate, channels, latency in ms, name of the car's sound output), then 16-bit samples."""
import pathlib
import socket
import subprocess
import sys
import threading
import time

SPEAKERS = pathlib.Path('/mnt/wslg/PulseServer')
path, log = pathlib.Path(sys.argv[1]), open(sys.argv[2], 'w', buffering=1)


def play(connection):
    line = b''
    while not line.endswith(b'\n'):
        byte = connection.recv(1)
        if not byte:
            return
        line += byte
    rate, channels, latency, name = line.decode().split()
    print('playing', name, rate, 'Hz', channels, 'channels', file=log)
    if not SPEAKERS.exists():
        while data := connection.recv(4096):
            time.sleep(len(data) / (int(rate) * int(channels) * 2))
        print('stopped', name, 'no speakers here', file=log)
        return connection.close()
    code = subprocess.run(['pacat', f'--server=unix:{SPEAKERS}', '--raw', '--format=s16le', f'--rate={rate}',
                           f'--channels={channels}', f'--latency-msec={latency}', f'--stream-name={name}'],
                          stdin=connection, stderr=log).returncode
    print('stopped', name, code, file=log)
    connection.close()


path.unlink(missing_ok=True)
server = socket.socket(socket.AF_UNIX)
server.bind(str(path))
path.chmod(0o777)
server.listen()
while True:
    threading.Thread(target=play, args=(server.accept()[0],), daemon=True).start()
