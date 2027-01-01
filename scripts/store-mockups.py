"""Product pictures for the store: Printful draws our print files on its own photos, and we keep the ones we show.

    python3 scripts/store-mockups.py small       (only the 600 px copies in img/small, needs Pillow)
    python3 scripts/store-mockups.py [slug ...]        (print files must already be live on store.iguanacomedy.com)
    python3 scripts/store-mockups.py soft [slug ...]   (the shirts as sold outside the US, soft-<slug>.jpg)

Reads the variants and files from backend/store/catalog.py. The token only draws mockups here; nothing is ordered.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
from store import catalog  # noqa: E402

TOKENS = [Path.home() / '.credentials/printful' / name / 'api_token' for name in ('iguanacomedy', 'yout')]
ART = 'https://store.iguanacomedy.com/static/store/print/'
OUT = ROOT / 'backend/static/store/img'
PRODUCT = {'tee': 71, 'hat': 422, 'sticker': 358, 'mug': 19, 'pint': 653, 'cooler': 764}
SOFT = 12  # the Gildan 64000
# Which of Printful's photos: (groups, views).
VIEWS = {'mug': (['Default'], ['Handle on Left', 'Handle on Right']), 'pint': (['Flat'], ['Left', 'Right']),
         'cooler': (['Flat'], ['Front', 'Back'])}
# Print areas in the units Printful's generator uses for each placement.
AREA = {'front': (1800, 2400), 'back': (1800, 2400), 'embroidery_chest_left': (1200, 1200), 'default': (900, 900),
        'embroidery_front_large': (1770, 600), 'mug': (2700, 1050), 'pint': (2874, 1512), 'cooler': (1260, 1528)}


def call(path, body=None):
    token = next(t for t in TOKENS if t.is_file()).read_text().strip()
    request = urllib.request.Request('https://api.printful.com/' + path, json.dumps(body).encode() if body else None, {
        'Authorization': 'Bearer ' + token, 'User-Agent': 'iguana-store/1.0', 'Content-Type': 'application/json'})
    for _ in range(8):
        try:
            return json.load(urllib.request.urlopen(request, timeout=60))['result']
        except urllib.error.HTTPError as exc:
            text = exc.read().decode()[:400]
            if exc.code != 429:
                raise SystemExit(f'{exc.code} on {path}: {text}')
            time.sleep(20)  # a handful of mockup tasks a minute is all it allows
    raise SystemExit('still rate limited')


def start(product):
    size = 'M' if 'M' in product['variants'] else list(product['variants'])[-1]
    files = []
    for f in product['files']:
        w, h = AREA.get(product['kind']) or AREA[f['type']]
        place = 'front' if product['kind'] == 'cooler' and f['type'] == 'default' else f['type']
        files.append({'placement': place, 'image_url': f'{ART}{f["art"]}.png?t={int(time.time())}',
                      'position': {'area_width': w, 'area_height': h, 'width': w, 'height': h, 'top': 0, 'left': 0}})
    groups, views = VIEWS.get(product['kind'], (['Flat', 'Default'], ['Front', 'Back', 'Default']))
    return call(f'mockup-generator/create-task/{SOFT if "shirt" in product else PRODUCT[product["kind"]]}', {
        'variant_ids': [product['variants'][size]], 'format': 'jpg', 'width': 1200, 'files': files,
        'product_options': {o['id']: o['value'] for o in product['options']},
        'option_groups': groups, 'options': views})['task_key']


def save(product, key):
    slug = product['slug']
    for _ in range(30):
        task = call(f'mockup-generator/task?task_key={key}')
        if task['status'] != 'pending':
            break
        time.sleep(4)
    if task['status'] != 'completed':
        raise SystemExit(f'{slug}: {task}')
    found = [(m['placement'], m['mockup_url']) for m in task['mockups']]
    for m in task['mockups']:
        found += [(m['placement'] + ' / ' + e.get('title', ''), e['url']) for e in m.get('extra') or []]
    # The Gildan in yellow lists its front under both placements, and the back only as an extra.
    found = [f for n, f in enumerate(found) if f[1] not in [url for _, url in found[:n]]]
    for n, (placement, url) in enumerate(found[:len(catalog.pictures(product))]):
        path = OUT / f'{"soft-" if "shirt" in product else ""}{slug}{"" if n == 0 else f"-{n + 1}"}.jpg'
        urllib.request.urlretrieve(url, path)
        print(path.name, placement)


def shrink():
    from PIL import Image

    (OUT / 'small').mkdir(exist_ok=True)
    for path in OUT.glob('*.jpg'):
        Image.open(path).convert('RGB').resize((600, 600), Image.LANCZOS).save(
            OUT / 'small' / path.name, quality=80, optimize=True, progressive=True)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ['small']:
        sys.exit(shrink())
    soft, slugs = sys.argv[1:2] == ['soft'], sys.argv[1:]
    products = [catalog.PRODUCTS[slug] for slug in slugs[soft:] or catalog.PRODUCTS]
    for product in [catalog.local(p, 'MX') for p in products if p['kind'] == 'tee'] if soft else products:
        save(product, start(product))
    shrink()
