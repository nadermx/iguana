"""Crea tu Playera's print files, from the Printful ones: the same art at the same size on their 40 x 50 cm canvas.

Their canvas starts 1 cm under the collar on the front and 3 cm under it on the back. The 12 x 16 in page goes in
the middle of it, DROP cm down. Names come from store/catalog.py: run it again whenever the art there changes.
They have no yellow in the shirt we use, so those stay with Printful.

    backend/.venv/bin/python scripts/store-art-mx.py
"""
import sys
from pathlib import Path

from PIL import Image

PRINT = Path(__file__).parent.parent / 'backend/static/store/print'
DPI = 300
CANVAS = (round(40 / 2.54 * DPI), round(50 / 2.54 * DPI))
DROP = {'front': 4, 'back': 3}

sys.path.insert(0, str(Path(__file__).parent.parent / 'backend'))
from store import catalog  # noqa: E402

sides = {f['art']: f['type'] for p in catalog.PRODUCTS.values() if p['kind'] == 'tee' and p['colour'] != 'Yellow' for f in p['files'] if f['type'] in DROP}
for name, side in sides.items():
    art = Image.open(PRINT / f'{name}.png').convert('RGBA')
    canvas = Image.new('RGBA', CANVAS, (0, 0, 0, 0))
    canvas.alpha_composite(art, ((CANVAS[0] - art.width) // 2, round(DROP[side] / 2.54 * DPI)))
    canvas.save(PRINT / f'ctp-{name}.png', dpi=(DPI, DPI), optimize=True)
    print(f'ctp-{name}.png', canvas.size)
