"""Print files for store.iguanacomedy.com, built from the club's shirt art in scripts/store-art/.

The art came as 1276 px wide pages, about 106 dpi on a 12 in print, and Printful wants 150 or more. It is flat colour, so
each edge pixel is split back into the two colours it blends, every colour's coverage is enlarged on its own and
the strongest one wins: edges stay clean and no new colour appears. The web address is set in the club's own lettering,
cut from the "iguanacomedy" handle on the back of the shirts.

    backend/.venv/bin/python scripts/store-art.py [name ...]     (needs Pillow and numpy)
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).parent / 'store-art'
OUT = Path(__file__).parent.parent / 'backend/static/store/print'
BLACK, WHITE, GREEN, LEAF, ORANGE = (13, 13, 13), (255, 255, 255), (45, 97, 52), (58, 149, 70), (208, 125, 39)
TEAL, GOLD, GREY, FACEBOOK = (42, 122, 115), (195, 166, 34), (216, 217, 221), (53, 85, 143)
FLAT = [BLACK, WHITE, GREEN, LEAF, ORANGE, TEAL, GOLD, GREY, FACEBOOK]


def load(name):
    a = np.asarray(Image.open(HERE / f'{name}.png').convert('RGBA')).copy()
    a[(a[..., :3] <= 13).all(2), :3] = 13  # the pages mix two blacks, (0,0,0) and (13,13,13)
    return Image.fromarray(a, 'RGBA')


def coverage(img, palette):
    """Per colour (transparent first), how much of each pixel it covers."""
    a = np.asarray(img).astype(float)
    pre = np.concatenate([a[..., :3] * a[..., 3:] / 255, a[..., 3:]], axis=2)
    table = np.array([(0, 0, 0, 0)] + [(*c, 255) for c in palette], float)
    n, (h, w) = len(table), pre.shape[:2]
    dist = ((pre[:, :, None] - table) ** 2).sum(3)
    pure = np.where(dist.min(2) < 60, dist.argmin(2), -1)
    cover = np.zeros((h, w, n))
    ys, xs = np.nonzero(pure >= 0)
    cover[ys, xs, pure[ys, xs]] = 1
    for y, x in zip(*np.nonzero(pure < 0)):
        near = pure[max(y - 2, 0):y + 3, max(x - 2, 0):x + 3]
        found = [int(k) for k in np.unique(near) if k >= 0] or list(range(n))
        best = (1e18, found[0], found[0], 1.0)
        for i, p in enumerate(found):
            for q in found[i + 1:] or [p]:
                d = table[p] - table[q]
                t = float(np.clip(((pre[y, x] - table[q]) @ d) / (d @ d), 0, 1)) if d @ d else 1.0
                e = float(((pre[y, x] - table[q] - t * d) ** 2).sum())
                if e < best[0]:
                    best = (e, p, q, t)
        cover[y, x, best[1]] += best[3]
        cover[y, x, best[2]] += 1 - best[3]
    return cover, [(0, 0, 0, 0)] + [(*c, 255) for c in palette]


def enlarge(img, scale, palette=FLAT, soft=1):
    """`img` at `scale` times its size with clean edges."""
    pad = 4
    room = Image.new('RGBA', (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    room.paste(img, (pad, pad))
    cover, colours = coverage(room, palette)
    for axis in (0, 1) * soft:  # a touch of smoothing, or a small letter keeps the wobble of its pixels
        cover = 0.7 * cover + 0.15 * (np.roll(cover, 1, axis) + np.roll(cover, -1, axis))
    size = (round(room.width * scale) * 2, round(room.height * scale) * 2)
    best, pick = None, None
    for k in range(len(colours)):
        if not cover[..., k].any():
            continue
        layer = Image.fromarray(cover[..., k].astype(np.float32)).resize(size, Image.BICUBIC)
        layer = np.asarray(layer)
        if best is None:
            best, pick = layer.copy(), np.full(layer.shape, k, np.uint8)
        else:
            win = layer > best
            best[win], pick[win] = layer[win], k
    out = np.array(colours, np.uint8)[pick]
    # Averaging 2x2 on premultiplied colour, so an edge against nothing keeps its own colour.
    p = out.astype(float)
    p[..., :3] *= p[..., 3:] / 255
    p = p.reshape(size[1] // 2, 2, size[0] // 2, 2, 4).mean((1, 3))
    alpha = np.maximum(p[..., 3:], 1e-6)
    p[..., :3] = np.where(p[..., 3:] > 0, p[..., :3] * 255 / alpha, 0)
    big = Image.fromarray(p.round().clip(0, 255).astype(np.uint8), 'RGBA')
    e = round(pad * scale)
    return big.crop((e, e, e + round(img.width * scale), e + round(img.height * scale)))


def tint(img, colour):
    flat = Image.new('RGBA', img.size, (*colour, 255))
    flat.putalpha(img.getchannel('A'))
    return flat


def trim(img):
    return img.crop(img.getchannel('A').point(lambda v: 255 if v > 8 else 0).getbbox())


def address(width, colour, thicker=0):
    """"iguanacomedy.com" in the club's lettering: the handle, a dot, and its own "com" again."""
    handle = trim(load('white-back').crop((570, 1405, 772, 1465)))
    # Where the "com" of "comedy" sits in the handle, from its first c to the end of the m.
    ink = np.asarray(handle.getchannel('A')) > 60
    com = handle.crop((COM[0], 0, COM[1], handle.height))
    com = drop_strays(com)
    dot = trim(handle.crop((0, 0, 7, 11)))
    base = int(np.nonzero(ink[:, :5].any(1))[0].max())  # the foot of the i
    gap = 2
    line = Image.new('RGBA', (handle.width + dot.width + com.width + 3 * gap, handle.height), (0, 0, 0, 0))
    line.alpha_composite(handle)
    x = handle.width - 3
    line.alpha_composite(dot, (x, base - dot.height + 1))
    line.alpha_composite(com, (x + dot.width + gap, 0))
    line = trim(tint(line, BLACK))
    big = enlarge(line, width / line.width, [BLACK])
    if thicker:
        room = Image.new('RGBA', (big.width + 4 * thicker, big.height + 4 * thicker), (0, 0, 0, 0))
        room.paste(big, (2 * thicker, 2 * thicker))
        room.putalpha(grow(room.getchannel('A'), thicker))
        big = trim(room)
    return tint(big, colour)


COM = (82, 140)  # x of its first c and of the end of its m, in the trimmed handle


def drop_strays(img):
    """Clear bits of the neighbouring letters caught at the left and right edges of a cut."""
    a = np.asarray(img).copy()
    on, seen = a[..., 3] > 0, np.zeros(a.shape[:2], int)
    n = 0
    for sy, sx in zip(*np.nonzero(on)):
        if seen[sy, sx]:
            continue
        n += 1
        stack, seen[sy, sx] = [(sy, sx)], n
        while stack:
            y, x = stack.pop()
            for v in range(max(y - 1, 0), min(y + 2, on.shape[0])):
                for u in range(max(x - 1, 0), min(x + 2, on.shape[1])):
                    if on[v, u] and not seen[v, u]:
                        seen[v, u] = n
                        stack.append((v, u))
    for k in range(1, n + 1):
        where = seen == k
        if where.sum() < 45:
            a[where] = 0
    return Image.fromarray(a, 'RGBA')


def grow(alpha, r):
    """A round outline `r` px wider."""
    return alpha.filter(ImageFilter.GaussianBlur(r)).point(lambda v: 255 if v > 14 else 0).filter(ImageFilter.GaussianBlur(1.2))


def paste(page, img, x, y):
    """Paste centred on x with the top at y."""
    page.alpha_composite(img, (round(x - img.width / 2), round(y)))


def only(img, colours):
    """Keep the pixels nearest to these colours and drop the rest."""
    a = np.asarray(img).copy()
    d = np.stack([((a[..., :3].astype(int) - c) ** 2).sum(2) for c in FLAT], 2)
    keep = np.isin(d.argmin(2), [FLAT.index(c) for c in colours])
    a[~keep] = 0
    return Image.fromarray(a, 'RGBA')


W, H = 3600, 4800  # Printful's 12 x 16 in print area at 300 dpi
S = W / 1276       # the designer's page, full width


def page():
    return Image.new('RGBA', (W, H), (0, 0, 0, 0))


def smooth_icons(name, box):
    """The Instagram mark is a gradient, so it is enlarged as a picture instead."""
    crop = load(name).crop(box)
    return crop.resize((round(crop.width * S), round(crop.height * S)), Image.LANCZOS)


def shirt_back(name, colour):
    art = load(name)
    box = (495, 1395, 570, 1465)
    cut = art.copy()
    cut.paste((0, 0, 0, 0), box)
    up = 290
    out = page()
    big = enlarge(cut.crop((0, up, 1276, 1550)), S)
    out.alpha_composite(big, (0, 0))
    out.alpha_composite(smooth_icons(name, box), (round(box[0] * S), round((box[1] - up) * S)))
    paste(out, address(1900, colour), 620 * S, (1575 - up) * S)
    return out


def yellow_back():
    art = load('yellow-back')
    up = 290
    out = page()
    out.alpha_composite(enlarge(art.crop((0, up, 1276, 1120)), S), (0, 0))
    # The page cut the tail straight across. A shirt has no page edge there, so it rises from a brush line.
    top = round((1165 - up) * S)
    tail = enlarge(art.crop((0, 1180, 1276, 1651)), 0.86 * S)
    foot = top + tail.height
    paste(out, tail, 633 * S - 20, top)
    line = Image.new('RGBA', (W, 60), (0, 0, 0, 0))
    ImageDraw.Draw(line).polygon([(1010, 16), (1500, 6), (2560, 2), (2578, 14), (2560, 28), (1700, 36), (1024, 44), (1004, 32)],
                                 fill=(*BLACK, 255))
    out.alpha_composite(line, (0, foot - 14))
    paste(out, address(1900, BLACK), 633 * S, foot + 60)
    return out


def yellow_front():
    """The page cropped the iguana at the waist. The same drawing is whole in the white shirt's art, so its legs,
    tail and microphone stand are added from there: Printful cannot print down to the hem as the page assumed."""
    art, small = load('yellow-front'), load('white-front')
    k, left, split = 339 / 73, 130, 1640
    whole = Image.new('RGBA', (round(1400 * S), round(1180 * S)), (0, 0, 0, 0))  # from y 800 of the page down
    # Glasses: x 42 to 381, top 844 on this page; x 412 to 485, top 395 on the small one.
    legs = only(small.crop((380, 560, 610, 640)), [BLACK, WHITE, GREEN, LEAF, ORANGE, TEAL])
    big = enlarge(legs, k * S, soft=3)
    x, y = (left + 42 + (380 - 412) * k) * S, (844 + (560 - 395) * k - 800) * S
    skip = round((split - 806) * S - y)  # six px under the page's own drawing, so no seam shows
    whole.alpha_composite(big.crop((0, skip, big.width, big.height)), (round(x), round(y) + skip))
    whole.alpha_composite(enlarge(art.crop((0, 800, 1276, split)), S), (round(left * S), 0))
    whole = trim(whole)
    whole = whole.resize((round(whole.width * 0.86), round(whole.height * 0.86)), Image.LANCZOS)
    out = page()
    logo = enlarge(art.crop((860, 235, 1140, 460)), S)
    out.alpha_composite(logo, (round(860 * S), 0))
    out.alpha_composite(whole, (60, H - whole.height - 120))
    return out


def head(width, outline=0):
    """The iguana from the neck up, for thread and for small things."""
    crop = only(load('yellow-front').crop((36, 820, 572, 1092)), [BLACK, GREEN, ORANGE, WHITE])
    crop.paste((0, 0, 0, 0), (450, 240, 536, 272))  # the shoulder and the last spike of the crest
    big = trim(enlarge(crop, width / 525))
    if not outline:
        return big
    room = Image.new('RGBA', (big.width + 4 * outline, big.height + 4 * outline), (0, 0, 0, 0))
    room.paste(big, (2 * outline, 2 * outline))
    back = tint(room, WHITE)
    back.putalpha(grow(room.getchannel('A'), outline))
    back.alpha_composite(room)
    return trim(back)


def threads(img):
    """Printful's own thread colours, hard edges."""
    a = np.asarray(img).copy()
    table = {BLACK: (0, 0, 0), WHITE: (255, 255, 255), GREEN: (1, 120, 78), ORANGE: (226, 92, 37)}
    keys = list(table)
    pick = np.stack([((a[..., :3].astype(int) - k) ** 2).sum(2) for k in keys], 2).argmin(2)
    pick = np.where(a[..., 3] > 127, pick, len(keys)).astype(np.uint8)
    # A pixel between green and white is nearest to orange: the vote of its neighbours removes those slivers.
    pick = np.asarray(Image.fromarray(pick).filter(ImageFilter.ModeFilter(9)))
    colours = np.array([(*table[k], 255) for k in keys] + [(0, 0, 0, 0)], np.uint8)
    return Image.fromarray(colours[pick], 'RGBA')


def chest(outline):
    """The iguana alone, 3 in wide, stitched on the chest of a shirt with no words on it (owner)."""
    out, art = Image.new('RGBA', (1200, 1200), (0, 0, 0, 0)), head(900, outline)
    paste(out, art, 600, (1200 - art.height) / 2)
    return threads(out)


def hat(kind):
    """5.9 x 2 in across the front of the cap: the iguana, or the club's name on one line or two. No address (owner)."""
    if kind == 'guy':
        art = head(960, 16)
    else:
        name = trim(tint(load('yellow-front').crop((860, 235, 1140, 460)), BLACK))
        if kind == 'line':
            ink = (np.asarray(name.getchannel('A')) > 60).sum(1)
            split = 40 + int(ink[40:-40].argmin())  # the emptiest row between the two words
            words = [trim(drop_strays(name.crop(box))) for box in (
                (0, 0, name.width, split), (0, split, name.width, name.height))]
            name = Image.new('RGBA', (words[0].width + 22 + words[1].width, max(w.height for w in words)), (0, 0, 0, 0))
            name.alpha_composite(words[0], (0, 0))
            name.alpha_composite(words[1], (words[0].width + 22, 0))
        scale = min(1700 / name.width, 560 / name.height)
        art = tint(enlarge(name, scale, [BLACK]), WHITE)
    out = Image.new('RGBA', (1770, 600), (0, 0, 0, 0))
    out.alpha_composite(art, ((1770 - art.width) // 2, (600 - art.height) // 2))
    return threads(out)


def sticker(art, scale, share=0.96, gap=40):
    big = trim(enlarge(trim(art), scale))
    text = address(round(big.width * share), BLACK)
    out = Image.new('RGBA', (big.width, big.height + gap + text.height), (0, 0, 0, 0))
    out.alpha_composite(big)
    paste(out, text, out.width / 2, big.height + gap)
    side = max(out.size)
    square = Image.new('RGBA', (side + 60, side + 60), (0, 0, 0, 0))
    square.alpha_composite(out, ((square.width - out.width) // 2, (square.height - out.height) // 2))
    return square


def white_front():
    front = page()
    front.alpha_composite(enlarge(load('white-front').crop((0, 235, 1276, 760)), S))
    return front


def black_front():
    front = page()
    front.alpha_composite(enlarge(load('black-front').crop((0, 235, 1276, 760)), S))
    return front


FILES = {
    'white-front': white_front,
    'black-front': black_front,
    'yellow-front': yellow_front,
    'white-back': lambda: shirt_back('white-back', BLACK),
    'black-back': lambda: shirt_back('black-back', WHITE),
    'yellow-back': yellow_back,
    'chest-on-white': lambda: chest(0),
    'chest-on-black': lambda: chest(14),
    'hat-line': lambda: hat('line'),
    'hat-guy': lambda: hat('guy'),
    'hat-two-lines': lambda: hat('two'),
    'sticker-pocket': lambda: sticker(load('black-front'), 5),
    'sticker-logo': lambda: sticker(load('white-front'), 4),
    'sticker-laugh': lambda: sticker(load('yellow-back').crop((0, 290, 1276, 760)), 2.6),
}


def write(name):
    img = FILES[name]()
    img.save(OUT / f'{name}.png', optimize=True)
    return f'{name} {img.size} {(OUT / f"{name}.png").stat().st_size // 1024} KB'


if __name__ == '__main__':
    NAMES = sys.argv[1:] or list(FILES)
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(2) as pool:
        print(*pool.map(write, NAMES), sep='\n')
