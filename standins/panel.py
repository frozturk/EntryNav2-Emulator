"""A window with the car's buttons for the running emulator: serves panel.html to this PC only and passes presses on.
As root in WSL: python3 panel.py [PORT [ADDRESS]]. "Buttons.cmd" starts it and opens the window. In Docker the page also shows
iDrive's screen: emulator.sh."""
import json
import os
import re
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
ADDRESS = sys.argv[2] if len(sys.argv) > 2 else '127.0.0.1'
VIEWER = Path('/usr/share/novnc')
SHOTS = Path('/home/cpbuild/evo-shots')
# what may be passed on, to whom: car.py and fake-phone.py
ALLOWED = {
    'keys': re.compile(r'((hold |let )?(push|up|down|left|right|button [1-7])|turn -?[1-9]|gear [PRND]( speed \d{1,3})?|parking (on|off)|(behind|ahead) (\d{1,3}|off))'),
    'phone-keys': re.compile(r'pair|connect|leave|ring|answer|dial|hangup'),
}


def running(name):
    return subprocess.run(['pgrep', '-f', name], stdout=subprocess.DEVNULL).returncode == 0


class Panel(BaseHTTPRequestHandler):
    def answer(self, code, body=b'', kind='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def from_here(self):  # not from another web page that knows the address
        return self.headers.get('Host') in (f'localhost:{PORT}', f'127.0.0.1:{PORT}')

    def do_GET(self):
        if not self.from_here():
            self.answer(403)
        elif self.path == '/':
            self.answer(200, Path(__file__).with_name('panel.html').read_bytes(), 'text/html; charset=utf-8')
        elif self.path == '/state':
            phone = running(r'fake-phone\.py run')
            call = (SHOTS / 'call').read_text().strip() if phone and (SHOTS / 'call').exists() else ''
            self.answer(200, json.dumps({'idrive': running(r'HmiMain3D\.evo'), 'phone': phone, 'call': call,
                                          'screen': bool(os.environ.get('EVO_X'))}).encode())
        elif re.fullmatch(r'/(core|vendor)/[\w/-]+(\.[\w-]+)*\.js', self.path) and (VIEWER / self.path[1:]).is_file():
            self.answer(200, (VIEWER / self.path[1:]).read_bytes(), 'text/javascript')
        else:
            self.answer(404)

    def do_POST(self):
        name = self.path[1:]
        words = self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 100)).decode('ascii', 'replace')
        if not self.from_here() or self.headers.get('X-Panel') != '1':  # other pages can't send this header
            return self.answer(403)
        if name not in ALLOWED or not ALLOWED[name].fullmatch(words):
            return self.answer(400)
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
                s.sendto(words.encode(), str(SHOTS / name))
        except OSError:
            return self.answer(503)
        self.answer(200, b'{}')

    def log_message(self, *_):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


os.chdir('/')
try:
    server = Server((ADDRESS, PORT), Panel)
except OSError as e:
    sys.exit(f'port {PORT}: {e.strerror}. Is the button window already running?')
print(f'http://localhost:{PORT}', flush=True)
server.serve_forever()
