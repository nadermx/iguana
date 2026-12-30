"""The designs drawn for the store itself, around the club's iguana: a road sign, a lotería card, a sunset and a slogan.

    backend/.venv/bin/python scripts/store-designs.py [name ...]

Shirt files are Printful's 12 x 16 in at 300 dpi, sticker files are square. The iguana comes from store-art.py; the
type is Bebas Neue, the face the store's pages use.
"""
import importlib.util
import math
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location('store_art', Path(__file__).parent / 'store-art.py')
art = importlib.util.module_from_spec(spec)
spec.loader.exec_module(art)

BLACK, WHITE, GREEN = art.BLACK, art.WHITE, art.GREEN
SIGN, CREAM, SEA, SAND, RED = (255, 205, 0), (253, 244, 220), (66, 173, 190), (240, 208, 142), (214, 69, 48)
FONT = ROOT / 'backend/static/fonts/bebas-neue-latin-400-normal.woff2'


def blank(w=art.W, h=art.H):
    return Image.new('RGBA', (round(w), round(h)), (0, 0, 0, 0))


def text(words, width, colour, space=0.02):
    """One line of type, `width` px wide."""
    font = ImageFont.truetype(str(FONT), 600)
    gap = 600 * space
    line = blank(sum(font.getlength(c) + gap for c in words) + 200, 900)
    draw, x = ImageDraw.Draw(line), 50
    for c in words:
        draw.text((x, 100), c, font=font, fill=(*colour, 255))
        x += font.getlength(c) + gap
    line = art.trim(line)
    return line.resize((round(width), round(line.height * width / line.width)), Image.LANCZOS)


@lru_cache
def iguana(height):
    whole = art.whole_iguana()
    return whole.resize((round(whole.width * height / whole.height), height), Image.LANCZOS)


def outlined(img, r, colour):
    room = blank(img.width + 4 * r, img.height + 4 * r)
    room.paste(img, (2 * r, 2 * r))
    back = art.tint(room, colour)
    back.putalpha(art.grow(room.getchannel('A'), r))
    back.alpha_composite(room)
    return art.trim(back)


def square(img, room=30):
    side = max(img.size) + 2 * room
    out = blank(side, side)
    out.alpha_composite(img, ((side - img.width) // 2, (side - img.height) // 2))
    return out


def crossing():
    """An iguana crossing sign, like the ones on the road through the jungle."""
    out, c = blank(3600, 4500), 1700
    # The pole also keeps the sticker in one piece: without it the sign and the plate are cut apart.
    ImageDraw.Draw(out).rectangle((1720, c, 1880, 3500), fill=(150, 153, 158, 255))
    side = 2360
    for inset, colour in ((0, BLACK), (34, SIGN), (110, BLACK), (165, SIGN)):
        tile = blank(side, side)
        ImageDraw.Draw(tile).rounded_rectangle((inset, inset, side - inset, side - inset), 190 - inset * 0.7, (*colour, 255))
        turned = tile.rotate(45, Image.BICUBIC, expand=True)
        out.alpha_composite(turned, (1800 - turned.width // 2, c - turned.height // 2))
    art.paste(out, art.tint(iguana(1740), BLACK), 1770, c - 890)
    draw = ImageDraw.Draw(out)
    top = 3400
    draw.rounded_rectangle((500, top, 3100, top + 960), 110, (*BLACK, 255))
    draw.rounded_rectangle((534, top + 34, 3066, top + 926), 80, (*SIGN, 255))
    draw.rounded_rectangle((575, top + 75, 3025, top + 885), 60, outline=(*BLACK, 255), width=26)
    art.paste(out, text('IGUANA CROSSING', 2180, BLACK), 1800, top + 165)
    art.paste(out, text('PLAYA DEL CARMEN, MÉXICO', 2180, BLACK, 0.05), 1800, top + 590)
    return art.trim(out)


def loteria():
    """A lotería card. The number is the club's 80 seats."""
    w, h = 2700, 4100
    out = blank(w, h)
    draw = ImageDraw.Draw(out)
    draw.rounded_rectangle((0, 0, w - 1, h - 1), 130, (*BLACK, 255))
    draw.rounded_rectangle((26, 26, w - 27, h - 27), 108, (*CREAM, 255))
    box = (170, 170, w - 170, 3420)
    draw.rectangle(box, fill=(*SEA, 255))
    scene = blank(box[2] - box[0], box[3] - box[1])
    pen, (sw, sh) = ImageDraw.Draw(scene), scene.size
    cx, cy = sw // 2, 1420
    for k in range(24):  # the sun's rays
        a = math.tau * k / 24
        pen.polygon([(cx, cy), (cx + 3600 * math.cos(a), cy + 3600 * math.sin(a)),
                     (cx + 3600 * math.cos(a + math.tau / 48), cy + 3600 * math.sin(a + math.tau / 48))], fill=(110, 197, 208, 255))
    pen.ellipse((cx - 1010, cy - 1010, cx + 1010, cy + 1010), fill=(*SIGN, 255))
    pen.rectangle((0, 2560, sw, sh), fill=(*SAND, 255))
    pen.ellipse((-300, 2380, sw + 300, 2980), fill=(*SAND, 255))
    out.alpha_composite(scene, box[:2])
    draw.rectangle(box, outline=(*BLACK, 255), width=22)
    art.paste(out, outlined(iguana(2500), 24, CREAM), w / 2 + 20, 610)
    number = text('80', 330, BLACK)
    draw.rectangle((170, 170, 170 + number.width + 130, 170 + number.height + 120), fill=(*CREAM, 255), outline=(*BLACK, 255), width=22)
    out.alpha_composite(number, (235, 230))
    art.paste(out, text('LA IGUANA', 1700, BLACK, 0.06), w / 2, 3500)
    return out


def sunset():
    """The iguana on stage in front of a Caribbean sunset, for a black shirt."""
    out, r, cx, cy = blank(3600, 4700), 1690, 1800, 1700
    stops = [(0, (255, 214, 92)), (0.4, (247, 148, 52)), (0.72, (222, 78, 62)), (1, (160, 44, 92))]
    sky = blank(3600, 2 * r)
    pen = ImageDraw.Draw(sky)
    for y in range(2 * r):
        t = y / (2 * r)
        (a, one), (b, two) = next((p, q) for p, q in zip(stops, stops[1:]) if t <= q[0])
        f = (t - a) / (b - a)
        pen.line((0, y, 3600, y), fill=(*(round(m + (n - m) * f) for m, n in zip(one, two)), 255))
    disc = Image.new('L', sky.size, 0)
    ImageDraw.Draw(disc).ellipse((cx - r, 0, cx + r, 2 * r), fill=255)
    cut = ImageDraw.Draw(disc)
    y, bar = 1.18 * r, 26
    while y < 2 * r:  # the slats grow toward the bottom
        cut.rectangle((0, round(y), 3600, round(y + bar)), fill=0)
        y, bar = y + 190, bar + 15
    sky.putalpha(disc)
    out.alpha_composite(sky, (0, cy - r))
    art.paste(out, outlined(iguana(2560), 30, CREAM), cx + 10, 620)
    art.paste(out, text('PLAYA DEL CARMEN', 3400, CREAM), cx, 3560)
    art.paste(out, text('IGUANA COMEDY  ·  STAND-UP CARIBEÑO', 3400, (247, 148, 52), 0.08), cx, 4190)
    return art.trim(out)


def cold():
    """Cold-blooded comedy, for a white shirt."""
    out, cx = blank(3600, 4750), 1800
    top = text('COLD-BLOODED', 3400, BLACK)
    out.alpha_composite(top, (100, 0))
    low = text('COMEDY', 3400, GREEN)
    y = top.height + 90
    r = 1130
    draw = ImageDraw.Draw(out)
    draw.ellipse((cx - r, y, cx + r, y + 2 * r), fill=(*SEA, 255))
    bust = art.load('yellow-front').crop((0, 800, 1000, 1645))
    bust = art.trim(bust)
    big = art.trim(art.enlarge(bust, 2140 / bust.height))
    layer = blank(3600, 4750)
    layer.alpha_composite(big, (cx - big.width // 2 - 30, y + 2 * r - big.height + 40))
    # Nothing below the middle of the circle leaves it, so the page's straight cut at the waist never shows.
    keep = Image.new('L', layer.size, 0)
    pen = ImageDraw.Draw(keep)
    pen.rectangle((0, 0, 3600, y + r), fill=255)
    pen.ellipse((cx - r, y, cx + r, y + 2 * r), fill=255)
    layer.putalpha(ImageChops.multiply(layer.getchannel('A'), keep))
    out.alpha_composite(layer)
    out.alpha_composite(low, (100, y + 2 * r + 90))
    return art.trim(out)


def microphone(height, colour):
    """A stage microphone on its stand, drawn upright. What is behind shows between its bars."""
    w, h = 620, 2000
    solid, holes = Image.new('L', (w, h), 0), Image.new('L', (w, h), 0)
    pen, cut = ImageDraw.Draw(solid), ImageDraw.Draw(holes)
    pen.rounded_rectangle((90, 0, 530, 900), 220, fill=255)          # the head
    pen.rounded_rectangle((60, 420, 560, 520), 30, fill=255)         # the band round it
    pen.polygon([(200, 880), (420, 880), (370, 1060), (250, 1060)], fill=255)
    pen.rectangle((275, 1040, 345, 1900), fill=255)                  # the stand
    pen.rounded_rectangle((60, 1880, 560, 2000), 60, fill=255)       # the foot
    for y in (110, 190, 270, 350):
        for x0, x1 in ((150, 285), (335, 470)):
            cut.rounded_rectangle((x0 + (30 if y == 110 else 0), y, x1 - (30 if y == 110 else 0), y + 36), 18, fill=255)
    for x in (150, 215, 280, 345, 410):
        cut.rounded_rectangle((x + 10, 575, x + 46, 800 - abs(x - 280) // 3), 18, fill=255)
    solid = ImageChops.subtract(solid, holes)
    out = blank(w, h)
    out.paste((*colour, 255), (0, 0), solid)
    return out.resize((round(w * height / h), height), Image.LANCZOS)


def logo(width, colour=None):
    """The club's name as the club letters it."""
    name = art.trim(art.load('yellow-front').crop((860, 235, 1140, 460)))
    if colour:  # its shadow goes, the letters take the colour
        name = art.trim(art.tint(art.only(name, [BLACK]), BLACK))
        return art.tint(art.enlarge(name, width / name.width, [BLACK]), colour)
    return art.enlarge(name, width / name.width)


AMBER = (247, 148, 52)
FIRST = {'en': ('I DID MY FIRST', 'AND I SURVIVED'), 'es': ('HICE MI PRIMER', 'Y SOBREVIVÍ')}


def first(lang, ink=CREAM):
    """My first open mic, with a microphone for the I of MIC. Everybody who gets on that stage earned one."""
    out, cx = blank(3600, 4700), 1800
    one, last = FIRST[lang]
    top = text(one, 3400, ink)
    art.paste(out, top, cx, 0)
    y = top.height + 130
    open_, m, c = text('OPEN', 1690, AMBER), text('M', 520, ink), text('C', 430, ink)
    tall = open_.height
    m, c = [i.resize((round(i.width * tall / i.height), tall), Image.LANCZOS) for i in (m, c)]
    mic = microphone(tall, AMBER)
    line = blank(open_.width + 190 + m.width + 55 + mic.width + 55 + c.width, tall)
    x = 0
    for part, gap in ((open_, 190), (m, 55), (mic, 55), (c, 0)):
        line.alpha_composite(part, (x, 0))
        x += part.width + gap
    line = line.resize((3400, round(tall * 3400 / line.width)), Image.LANCZOS)
    art.paste(out, line, cx, y)
    y += line.height + 130
    end = text(last, 3400, ink)
    art.paste(out, end, cx, y)
    y += end.height + 130
    small = text('IGUANA COMEDY  ·  PLAYA DEL CARMEN', 3400, AMBER, 0.08)
    art.paste(out, small, cx, y)
    return art.trim(out)


def name_mic(ink=CREAM):
    """Only the name and the microphone."""
    name = logo(2500, ink)
    mic = microphone(round(name.height * 1.25), AMBER)
    out = blank(mic.width + 130 + name.width, mic.height)
    out.alpha_composite(mic, (0, 0))
    out.alpha_composite(name, (mic.width + 130, (mic.height - name.height) // 2))
    return out


def laugh(width):
    """I Guana Laugh, from the back of the shirts."""
    words = art.trim(art.load('yellow-back').crop((0, 290, 1276, 760)))
    return art.enlarge(words, width / words.width)


def wrap(size, left, right, tall=0.86, wide=0.31, sides=(0.23, 0.77)):
    """Two drawings on the two sides of a mug or a glass, the handle (or the seam) between them."""
    w, h = size
    out = blank(w, h)
    for img, x in zip((left, right), sides):
        k = min(h * tall / img.height, w * wide / img.width)
        img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
        art.paste(out, img, w * x, (h - img.height) / 2)
    return out


MUG, PINT = (2700, 1050), (2874, 1512)


def glass(left, right):
    """A pint glass. White or cream print vanishes on an empty one, so words sit on a black plate."""
    return wrap(PINT, left, right, 0.72, 0.27, (0.25, 0.75))


def cooler():
    """One side of a can cooler: the colour runs to the edge."""
    out = Image.new('RGBA', (1260, 1528), (*SIGN, 255))
    # Below 1200 the sides are cut away for the fold under the can.
    img = art.tint(iguana(800), BLACK)
    art.paste(out, img, 625, 110)
    art.paste(out, text('BEER CROSSING', 860, BLACK), 630, 965)
    return out


def cooler_back():
    out = Image.new('RGBA', (1260, 1528), (*SIGN, 255))
    name = logo(900, BLACK)
    art.paste(out, name, 630, (1200 - name.height) / 2)
    return out


def shirt(design, inches, top):
    """The drawing `inches` wide, `top` inches down from the start of the print area."""
    img = design()
    img = img.resize((round(inches * art.IN), round(img.height * inches * art.IN / img.width)), Image.LANCZOS)
    out = art.page()
    if round(top * art.IN) + img.height > art.H:
        raise SystemExit(f'{design.__name__} does not fit the print area')
    art.paste(out, img, art.W / 2, round(top * art.IN))
    return out


def plate(img):
    """The drawing on a black tile with round corners, so a sticker has an edge to be cut along."""
    out = blank(img.width + 460, img.height + 460)
    ImageDraw.Draw(out).rounded_rectangle((0, 0, out.width - 1, out.height - 1), 260, fill=(*BLACK, 255))
    out.alpha_composite(img, (230, 230))
    return out


def sticker(design):
    img = design()
    return square(img.resize((round(img.width * 1800 / max(img.size)), round(img.height * 1800 / max(img.size))), Image.LANCZOS))


FILES = {
    'crossing-front': lambda: shirt(crossing, 10, 0.6),
    'loteria-front': lambda: shirt(loteria, 9, 0.6),
    'sunset-front': lambda: shirt(sunset, 11, 0.6),
    'cold-front': lambda: shirt(cold, 10.5, 0.6),
    'first-en-front': lambda: shirt(lambda: first('en'), 11, 1),
    'first-es-front': lambda: shirt(lambda: first('es'), 11, 1),
    'name-mic-front': lambda: shirt(name_mic, 10, 1.5),
    'mug-first-en': lambda: wrap(MUG, iguana(1400), first('en', BLACK)),
    'mug-first-es': lambda: wrap(MUG, iguana(1400), first('es', BLACK)),
    'mug-loteria': lambda: wrap(MUG, loteria(), loteria()),
    'pint-laugh-2': lambda: glass(outlined(iguana(1400), 14, WHITE), outlined(laugh(1000), 14, WHITE)),
    'pint-name-2': lambda: glass(plate(name_mic()), plate(name_mic())),
    'pint-first-en-2': lambda: glass(plate(first('en')), outlined(iguana(1400), 14, WHITE)),
    'pint-first-es-2': lambda: glass(plate(first('es')), outlined(iguana(1400), 14, WHITE)),
    'cooler-front': cooler,
    'cooler-back': cooler_back,
    'sticker-first-en': lambda: sticker(lambda: plate(first('en'))),
    'sticker-first-es': lambda: sticker(lambda: plate(first('es'))),
    'sticker-crossing': lambda: sticker(crossing),
    'sticker-loteria': lambda: sticker(loteria),
}

if __name__ == '__main__':
    for name in sys.argv[1:] or FILES:
        img = FILES[name]()
        img.save(art.OUT / f'{name}.png', optimize=True)
        print(name, img.size, (art.OUT / f'{name}.png').stat().st_size // 1024, 'KB', flush=True)
