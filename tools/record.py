"""record.py FOLDER FILE.webp WIDTH: join record.sh's pictures (folders named by their time in ns) into one moving picture"""
import pathlib
import sys

from PIL import Image

shots = [(int(p.parent.name) // 1000000, p) for p in sorted(pathlib.Path(sys.argv[1]).glob('*/*.png'), key=lambda p: int(p.parent.name))]
width, frames, times = int(sys.argv[3]), [], []
for time, path in shots:
    try:
        picture = Image.open(path).convert('RGB')
    except OSError:
        continue  # the last one can be cut off
    picture = picture.resize((width, picture.height * width // picture.width), Image.LANCZOS)
    if frames and picture.tobytes() == frames[-1].tobytes():
        continue
    frames.append(picture)
    times.append(time)
if not frames:
    sys.exit('no pictures')
times.append(shots[-1][0] + 1000)
frames[0].save(sys.argv[2], save_all=True, append_images=frames[1:], duration=[max(20, b - a) for a, b in zip(times, times[1:])],
               loop=0, quality=82, method=4)
print('%d pictures taken, %d different, %.1f s, %d KB' % (len(shots), len(frames), (times[-1] - times[0]) / 1000, pathlib.Path(sys.argv[2]).stat().st_size // 1024))
