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


IN = 300  # px per inch


def piece(name, box, k):
    return trim(enlarge(trim(load(name).crop(box)), k))  # trimmed first: the margins cost gigabytes


def stack(parts, top=0):
    """Centre the parts one under another: [(picture, gap below in inches)]."""
    out, y = page(), top
    for art, gap in parts:
        paste(out, art, W / 2, y)
        y += art.height + round(gap * IN)
    if y > H:
        raise SystemExit(f'the back is {y - H} px too tall for the print area')
    return out


def shirt_back(name, colour):
    """Sized as on the club's photos, where the words run about 11 in across the back."""
    k, icon = 4.8, (495, 1395, 570, 1465)
    art = load(name)
    handles = art.crop((390, 1395, 870, 1550))
    handles.paste((0, 0, 0, 0), (icon[0] - 390, 0, icon[2] - 390, icon[3] - icon[1]))
    big = enlarge(handles, k)
    # The Instagram mark is a gradient, so it is enlarged as a picture instead.
    mark = art.crop(icon)
    big.alpha_composite(mark.resize((round(mark.width * k), round(mark.height * k)), Image.LANCZOS),
                        (round((icon[0] - 390) * k), 0))
    return stack([(piece(name, (0, 290, 1276, 760), k), 0.9), (piece(name, (0, 1150, 1276, 1330), k), 0.5),
                  (trim(big), 0.4), (address(2500, colour), 0)])


def yellow_back():
    """The page cut the tail straight across. A shirt has no page edge there, so it rises from a brush line."""
    k = 4.2
    tail = piece('yellow-back', (0, 1180, 1276, 1651), 2.4)
    line = Image.new('RGBA', (1600, 46), (0, 0, 0, 0))
    ImageDraw.Draw(line).polygon([(10, 16), (500, 6), (1560, 2), (1578, 14), (1560, 28), (700, 36), (24, 44), (4, 32)],
                                 fill=(*BLACK, 255))
    foot = Image.new('RGBA', (1600, tail.height + 32), (0, 0, 0, 0))
    paste(foot, tail, 780, 0)
    foot.alpha_composite(line, (0, tail.height - 14))
    return stack([(piece('yellow-back', (0, 290, 1276, 760), k), 0.4), (piece('yellow-back', (0, 840, 1276, 1030), k), 0.25),
                  (piece('yellow-back', (0, 1040, 1276, 1115), k), 0.35), (foot, 0.15), (address(2300, BLACK), 0)])


def smooth(img, colours, radius):
    """Round off the steps left by a big enlargement: each pixel takes the colour its neighbourhood has most of."""
    a = np.asarray(img)
    near = np.stack([((a[..., :3].astype(int) - c) ** 2).sum(2) for c in colours], 2).argmin(2)
    near[a[..., 3] < 128] = len(colours)
    best = np.zeros(near.shape, np.uint8)
    pick = np.full(near.shape, len(colours), np.uint8)
    for n in range(len(colours) + 1):
        share = np.asarray(Image.fromarray(((near == n) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius)))
        win = share > best
        best[win], pick[win] = share[win], n
    return Image.fromarray(np.array([(*c, 255) for c in colours] + [(0, 0, 0, 0)], np.uint8)[pick], 'RGBA')


def whole_iguana():
    """The page cropped the iguana at the waist. The same drawing is whole in the white shirt's art, so its legs,
    tail and microphone stand are added from there: Printful cannot print down to the hem as the page assumed."""
    art, small = load('yellow-front'), load('white-front')
    k, left, split = 339 / 73, 130, 1640
    whole = Image.new('RGBA', (round(1400 * S), round(1180 * S)), (0, 0, 0, 0))  # from y 800 of the page down
    # Glasses: x 42 to 381, top 844 on this page; x 412 to 485, top 395 on the small one.
    legs = only(small.crop((380, 560, 610, 640)), [BLACK, WHITE, GREEN, LEAF, ORANGE, TEAL])
    big = smooth(enlarge(legs, k * S, soft=3), [BLACK, WHITE, GREEN, LEAF, ORANGE, TEAL], 16)
    x, y = (left + 42 + (380 - 412) * k) * S, (844 + (560 - 395) * k - 800) * S
    skip = round((split - 806) * S - y)  # six px under the page's own drawing, so no seam shows
    whole.alpha_composite(big.crop((0, skip, big.width, big.height)), (round(x), round(y) + skip))
    whole.alpha_composite(enlarge(art.crop((0, 800, 1276, split)), S), (round(left * S), 0))
    whole = trim(whole)
    return whole


def yellow_front():
    whole = whole_iguana()
    k = 12 * IN / whole.height  # 12 in tall, centred, its feet at the bottom of the print area
    whole = whole.resize((round(whole.width * k), 12 * IN), Image.LANCZOS)
    out = page()
    logo = piece('yellow-front', (860, 235, 1140, 460), 3.8 * IN / 243)
    out.alpha_composite(logo, (W - logo.width, round(0.4 * IN)))
    paste(out, whole, W / 2, H - whole.height)
    return out


def outlined(big, outline):
    room = Image.new('RGBA', (big.width + 4 * outline, big.height + 4 * outline), (0, 0, 0, 0))
    room.paste(big, (2 * outline, 2 * outline))
    back = tint(room, WHITE)
    back.putalpha(grow(room.getchannel('A'), outline))
    back.alpha_composite(room)
    return trim(back)


def threads(img):
    """Printful's own thread colours, hard edges."""
    a = np.asarray(img).copy()
    light = (123, 163, 90)  # the arms and the tail's bands
    table = {BLACK: (0, 0, 0), WHITE: (255, 255, 255), GREEN: (1, 120, 78), ORANGE: (226, 92, 37), LEAF: light, TEAL: light}
    keys = list(table)
    pick = np.stack([((a[..., :3].astype(int) - k) ** 2).sum(2) for k in keys], 2).argmin(2)
    pick = np.where(a[..., 3] > 127, pick, len(keys)).astype(np.uint8)
    # A pixel between green and white is nearest to orange: the vote of its neighbours removes those slivers.
    pick = np.asarray(Image.fromarray(pick).filter(ImageFilter.ModeFilter(9)))
    colours = np.array([(*table[k], 255) for k in keys] + [(0, 0, 0, 0)], np.uint8)
    return Image.fromarray(colours[pick], 'RGBA')


def chest(outline):
    """The iguana at the microphone, 3.6 in tall, stitched on the chest of a shirt with no words on it (owner)."""
    out, art = Image.new('RGBA', (1200, 1200), (0, 0, 0, 0)), whole_iguana()
    art = art.resize((round(art.width * 1080 / art.height), 1080), Image.LANCZOS)
    art = outlined(art, outline) if outline else art
    paste(out, art, 600, (1200 - art.height) / 2)
    return threads(out)


def nested(one, two, gap):
    """The second word pushed up under the first, at the sideways shift where it fits closest."""
    def edge(img, last):
        on = np.asarray(img.getchannel('A')) > 60
        if last:
            return np.where(on.any(0), on.shape[0] - on[::-1].argmax(0), -9999)
        return np.where(on.any(0), on.argmax(0), 9999)

    foot, top, best = edge(one, True), edge(two, False), None
    for shift in range(-150, 260, 10):
        a, b = max(shift, 0), min(one.width, two.width + shift)
        down = int((foot[a:b] - top[a - shift:b - shift]).max()) + gap
        if best is None or down < best[0]:
            best = down, shift
    down, shift = best
    out = Image.new('RGBA', (3000, 3000), (0, 0, 0, 0))
    out.alpha_composite(one, (300, 0))
    out.alpha_composite(two, (300 + shift, down))
    return trim(out)


def hat(kind, colour=WHITE):
    """5.9 x 2 in across the front of the cap: the iguana, or the club's name on one line or two. No address (owner)."""
    if kind == 'guy':
        # From the waist up: 2 in is all the height a cap has, and the whole iguana came out too small in it (owner).
        art = load('yellow-front').crop((0, 800, 1000, 1505))
        keep = Image.new('L', art.size, 0)
        ImageDraw.Draw(keep).ellipse((-900, -1800, 1760, art.height), fill=255)
        art.putalpha(ImageChops.multiply(art.getchannel('A'), keep))
        art = trim(art)
        art = outlined(trim(enlarge(art, 566 / art.height)), 11)
    else:
        name = trim(tint(load('yellow-front').crop((860, 235, 1140, 460)), BLACK))
        ink = (np.asarray(name.getchannel('A')) > 60).sum(1)
        split = 40 + int(ink[40:-40].argmin())  # the emptiest row between the two words
        one, two = [trim(enlarge(trim(drop_strays(name.crop(box))), 6, [BLACK])) for box in (
            (0, 0, name.width, split), (0, split, name.width, name.height))]
        if kind == 'line':
            name = Image.new('RGBA', (one.width + 130 + two.width, max(one.height, two.height)), (0, 0, 0, 0))
            name.alpha_composite(one, (0, 0))
            name.alpha_composite(two, (one.width + 130, 0))
            art = name.resize((1700, round(name.height * 1700 / name.width)), Image.LANCZOS)
        else:
            name = nested(one, two, 40)
            # 2 in is all the height there is, so the letters grow sideways too.
            art = name.resize((round(name.width * 590 / name.height * 1.3), 590), Image.LANCZOS)
        art = tint(art, colour)
    out = Image.new('RGBA', (1770, 600), (0, 0, 0, 0))
    out.alpha_composite(art, ((1770 - art.width) // 2, (600 - art.height) // 2))
    return threads(out)


def sticker(art, scale, share=0.96, gap=40, url=True):
    big = trim(art if scale == 1 else enlarge(trim(art), scale))
    out = big
    if url:
        text = address(round(big.width * share), BLACK)
        out = Image.new('RGBA', (big.width, big.height + gap + text.height), (0, 0, 0, 0))
        out.alpha_composite(big)
        paste(out, text, out.width / 2, big.height + gap)
    side = max(out.size)
    square = Image.new('RGBA', (side + 60, side + 60), (0, 0, 0, 0))
    square.alpha_composite(out, ((square.width - out.width) // 2, (square.height - out.height) // 2))
    return square


def pocket(k):
    """The iguana in the pocket at `k` times its size, with a microphone in the hand it holds up (owner, 2026-12-30)."""
    page_art = load('black-front')
    left, top = page_art.crop((0, 235, 1276, 760)).getbbox()[:2]
    top += 235
    big = enlarge(trim(page_art), k)

    def at(x, y):  # a point of the page, in the enlarged picture
        return (x - left) * k, (y - top) * k

    # Drawn level at 20 px per page px, then turned and set down with its head at the mouth.
    u = 20
    mic, mid = Image.new('RGBA', (80 * u, 40 * u), (0, 0, 0, 0)), 20 * u
    pen = ImageDraw.Draw(mic)
    pen.polygon([(4 * u, mid - 3.6 * u), (52 * u, mid - 6 * u), (52 * u, mid + 6 * u), (4 * u, mid + 3.6 * u)], fill=(*BLACK, 255))
    pen.rounded_rectangle((2 * u, mid - 3.6 * u, 8 * u, mid + 3.6 * u), 2 * u, fill=(*BLACK, 255))
    pen.ellipse((49 * u, mid - 12 * u, 73 * u, mid + 12 * u), fill=(*GREY, 255))
    mesh = Image.new('L', mic.size, 0)
    lines = ImageDraw.Draw(mesh)
    for d in range(-60, 140, 4):
        lines.line((d * u, 0, (d + 40) * u, 40 * u), fill=255, width=round(0.8 * u))
        lines.line((d * u, 40 * u, (d + 40) * u, 0), fill=255, width=round(0.8 * u))
    ball = Image.new('L', mic.size, 0)
    ImageDraw.Draw(ball).ellipse((49 * u, mid - 12 * u, 73 * u, mid + 12 * u), fill=255)
    mic.paste((*BLACK, 255), (0, 0), ImageChops.multiply(mesh, ball))
    pen.ellipse((49 * u, mid - 12 * u, 73 * u, mid + 12 * u), outline=(*BLACK, 255), width=round(1.2 * u))
    pen.rounded_rectangle((48.5 * u, mid - 10 * u, 53 * u, mid + 10 * u), u, fill=(*BLACK, 255))
    mic = mic.resize((round(80 * k), round(40 * k)), Image.LANCZOS).rotate(-9, Image.BICUBIC, expand=True)
    layer = Image.new('RGBA', big.size, (0, 0, 0, 0))
    x, y = at(216, 364.5)
    layer.alpha_composite(mic, (max(round(x - mic.width / 2), 0), round(y - mic.height / 2)))
    # The hand closes over the handle: its own green goes back on top.
    hand = Image.new('L', big.size, 0)
    ImageDraw.Draw(hand).polygon([at(*q) for q in ((186, 336), (206, 341), (222, 343), (230.5, 360), (230.5, 377), (190, 377), (186, 360))], fill=255)
    a = np.asarray(big).astype(int)
    green = ((a[..., :3] - GREEN) ** 2).sum(2) < 1500
    hand = ImageChops.multiply(hand, Image.fromarray((green * 255).astype(np.uint8)))
    out = tint(layer, WHITE)
    out.putalpha(grow(layer.getchannel('A'), 4 * k))
    out.alpha_composite(big)
    out.alpha_composite(layer)
    out.paste(big, (0, 0), hand)
    return out


def chest_print(name, inches, top):
    """On the wearer's right, as on the club's photos; Printful cannot print further out than the edge of its area."""
    art = load(name).crop((0, 235, 1276, 760))
    out = page()
    k = inches * IN / trim(art).width
    out.alpha_composite(pocket(k) if name == 'black-front' else piece(name, (0, 235, 1276, 760), k), (0, round(top * IN)))
    return out


FILES = {
    'white-front-2': lambda: chest_print('white-front', 6.5, 2.2),
    'black-front-3': lambda: chest_print('black-front', 4.2, 2),
    'yellow-front-2': yellow_front,
    'white-back-2': lambda: shirt_back('white-back', BLACK),
    'black-back-2': lambda: shirt_back('black-back', WHITE),
    'yellow-back-2': yellow_back,
    'chest-mic-on-white': lambda: chest(0),
    'chest-mic-on-black': lambda: chest(14),
    'hat-line': lambda: hat('line'),
    'hat-mic-2': lambda: hat('guy'),
    'hat-two-lines-2': lambda: hat('two'),
    'hat-line-green': lambda: hat('line', GREEN),
    'hat-two-lines-green': lambda: hat('two', GREEN),
    'sticker-pocket-3': lambda: sticker(pocket(5), 1, url=False),
    'sticker-logo-2': lambda: sticker(load('white-front'), 4, url=False),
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
