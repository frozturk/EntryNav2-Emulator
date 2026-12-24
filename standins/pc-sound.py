"""Play the sound of the emulator's programs on this PC: python3 pc-sound.py SOCKET LOG
Each connection sends one line (rate, channels, latency in ms, name of the car's sound output), then 16-bit samples."""
import pathlib
import socket
import subprocess
import sys
import threading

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
    code = subprocess.run(['pacat', '--server=unix:/mnt/wslg/PulseServer', '--raw', '--format=s16le', f'--rate={rate}',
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
