"""sheet.py FOLDER: put the folder's pictures (f1.png ... or step-001.ppm ...) on sheet.png, two in a row"""
import pathlib
import re
import sys

from PIL import Image, ImageDraw

folder = pathlib.Path(sys.argv[1])
files = [p for p in folder.iterdir() if re.fullmatch(r'(f|step-)\d+\.(png|ppm)', p.name)]
files.sort(key=lambda p: int(re.search(r'\d+', p.name)[0]))
if not files:
    sys.exit('no pictures in %s' % folder)
w, h = 720, 270
sheet = Image.new('RGB', (w * 2, (h + 4) * ((len(files) + 1) // 2)), 'white')
for i, p in enumerate(files):
    picture = Image.open(p).convert('RGB').resize((w - 4, h))
    ImageDraw.Draw(picture).text((640, 250), p.stem, fill='yellow')
    sheet.paste(picture, (i % 2 * w, i // 2 * (h + 4)))
sheet.save(folder / 'sheet.png')
print(folder / 'sheet.png')
