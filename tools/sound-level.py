"""Record what the PC's speakers play for 15 seconds (as root in WSL) and say how loud it is and where it breaks off"""
import array
import math
import subprocess
import time

SERVER = '--server=unix:/mnt/wslg/PulseServer'
PIECE = 44100 * 4 // 50  # 20 ms
recorder = subprocess.Popen(['parec', SERVER, '--device=RDPSink.monitor', '--raw', '--format=s16le', '--rate=44100', '--channels=2'],
                            stdout=subprocess.PIPE)
start, levels, gaps = time.time(), [], []
while len(levels) < 50 * 15 and time.time() - start < 25:
    piece = recorder.stdout.read(PIECE)
    if len(piece) < PIECE:
        break
    samples = array.array('h', piece)
    levels.append(math.sqrt(sum(x * x for x in samples) / len(samples)))
recorder.kill()
for i, level in enumerate(levels):
    if level < 3:
        if gaps and i == gaps[-1][1] + 1:
            gaps[-1][1] = i
        else:
            gaps.append([i, i])
print('%.1f s recorded, average level %.0f, loudest %.0f, silent pieces: %d' % (len(levels) / 50, sum(levels) / max(1, len(levels)), max(levels or [0]), len(gaps)))
for a, b in gaps[:12]:
    print('  silent at %.2f s for %d ms' % (a / 50, (b - a + 1) * 20))
