"""What store.iguanacomedy.com sells: prices, Printful variants and print files, in one table.

Costs are Printful's own prices, asked for on 2026-12-30: printed tee 11.92, 5.95 more with a printed back, 1.49 more
stitched, 2.00 more for each size from 2XL up; hat 18.25; stickers 2.34 to 2.74. `store.tests` fails if anything
would sell for less than its margin floor. The buyer pays shipping at Printful's price, except that stickers ride
free with a shirt or a hat.

Mexico pays in pesos, everybody else in US dollars. Print files come from scripts/store-art.py. Printful caches a file
by its address, so changed art gets a new name.
"""
from decimal import ROUND_CEILING, Decimal as D

MAX_QTY = 5
MAX_LINES = 10          # different items in one cart
MXN_PER_USD = D('20')   # the market rate was 19.92 on 2026-12-30; prices are then rounded up to 10 pesos

# Bella + Canvas 3001, Printful's own chart: (body chest from, to, shirt length) in inches.
TEE_SIZES = {'XS': (31, 34, 27), 'S': (34, 37, 28), 'M': (38, 41, 29), 'L': (42, 45, 30), 'XL': (46, 49, 31),
             '2XL': (50, 53, 32), '3XL': (54, 57, 33), '4XL': (58, 61, 34)}
_BLACK = {'XS': 9527, 'S': 4016, 'M': 4017, 'L': 4018, 'XL': 4019, '2XL': 4020, '3XL': 5295, '4XL': 5310}
_WHITE = {'XS': 9526, 'S': 4011, 'M': 4012, 'L': 4013, 'XL': 4014, '2XL': 4015, '3XL': 5294, '4XL': 5309}
_YELLOW = {'XS': 9560, 'S': 4181, 'M': 4182, 'L': 4183, 'XL': 4184, '2XL': 4185, '3XL': 5308, '4XL': 5323}
_BIG = {'2XL': D('2'), '3XL': D('4'), '4XL': D('6')}
_THREADS = ['#FFFFFF', '#000000', '#01784E', '#E25C27']


def _tee(slug, name, colour, variants, price, cost, spec, files, options=()):
    return {
        'slug': slug, 'kind': 'tee', 'name': name, 'colour': colour, 'price': D(price), 'extra': _BIG, 'chart': TEE_SIZES,
        'variants': variants, 'cost': {size: D(cost) + _BIG.get(size, D(0)) for size in variants}, 'floor': D('6'),
        'spec': [*spec, 'Soft cotton, regular unisex fit', 'Made to order'], 'files': files, 'options': list(options),
    }


def _laugh(colour_slug, colour, variants, front):
    return _tee(f'tee-laugh-{colour_slug}', 'I Guana Laugh Tee', colour, variants, '29', '17.87',
                [front, 'I Guana Laugh and iguanacomedy.com on the back'],
                [{'type': 'front', 'art': 'black-front-3' if colour_slug == 'black' else f'{colour_slug}-front-2'}, {'type': 'back', 'art': f'{colour_slug}-back-2'}])


def _stitched(colour_slug, colour, variants):
    return _tee(f'tee-stitched-{colour_slug}', 'Stitched Iguana Tee', colour, variants, '26', '13.41',
                ['A small iguana at the microphone embroidered on the chest, like a polo logo', 'Nothing on the back'],
                [{'type': 'embroidery_chest_left', 'art': f'chest-mic-on-{colour_slug}'}],
                [{'id': 'embroidery_type', 'value': 'flat'}, {'id': 'thread_colors_chest_left', 'value': [*_THREADS, '#7BA35A']}])


def _hat(slug, name, front, art, colour='Black / White'):
    return {
        'slug': f'hat-{slug}', 'kind': 'hat', 'name': name, 'colour': colour, 'price': D('32'), 'floor': D('6'),
        'variants': {'One size': 11420}, 'cost': {'One size': D('18.25')}, 'extra': {}, 'chart': None, 'not_to': ('UA',),
        'spec': [front, 'Richardson 112, the classic trucker', 'Adjustable snapback, one size fits most', 'Made to order'],
        'files': [{'type': 'embroidery_front_large', 'art': art}],
        'options': [{'id': 'embroidery_type', 'value': 'flat'},
                    {'id': 'thread_colors_front_large', 'value': [*_THREADS, '#7BA35A']}],
    }


def _name_hats(slug, name, front, white, green):
    return [_hat(slug, name, front, white, 'White letters'), _hat(f'{slug}-green', name, front, green, 'Green letters')]


def _sticker(slug, name, art=None):
    return {
        'slug': f'sticker-{slug}', 'kind': 'sticker', 'name': name, 'colour': '', 'price': D('5'), 'floor': D('1.50'),
        'variants': {'3 in': 10163, '4 in': 10164, '5.5 in': 10165},
        'cost': {'3 in': D('2.34'), '4 in': D('2.54'), '5.5 in': D('2.74')},
        'extra': {'4 in': D('1'), '5.5 in': D('2')}, 'chart': None,
        'spec': ['Vinyl, cut to shape with a white border', "The size is the sticker's longest side", 'Made to order'],
        'files': [{'type': 'default', 'art': art or f'sticker-{slug}'}], 'options': [],
    }


def _drink(kind, slug, name, spec, art):
    """A mug, a pint glass or a can cooler. Costs asked of Printful on 2026-12-30."""
    price, sizes, extra, floor, what = {
        'mug': ('15', {'11 oz': (1320, '6.07'), '15 oz': (4830, '8.11')}, {'15 oz': D('3')}, '5',
                'White ceramic, for the microwave and the dishwasher'),
        'pint': ('25', {'16 oz': (16359, '15.26')}, {}, '6', 'A 16 oz (473 ml) pint glass'),
        'cooler': ('9', {'12 oz can': (19461, '3.49')}, {}, '3', 'Keeps a regular 12 oz (355 ml) can cold'),
    }[kind]
    files = [{'type': 'default', 'art': f'{kind}-{art}'}]
    if kind == 'cooler':
        files = [{'type': 'default', 'art': 'cooler-front'}, {'type': 'back', 'art': 'cooler-back'}]
    return {
        'slug': f'{kind}-{slug}', 'kind': kind, 'name': name, 'colour': '', 'price': D(price), 'floor': D(floor),
        'variants': {size: v for size, (v, _) in sizes.items()}, 'cost': {size: D(c) for size, (_, c) in sizes.items()},
        'extra': extra, 'chart': None, 'spec': [spec, what, 'Made to order'], 'files': files, 'options': [],
    }


def _art_tee(slug, name, colour, spec):
    """A design from scripts/store-designs.py on the front of a shirt."""
    return _tee(f'tee-{slug}', name, colour, _BLACK if colour == 'Black' else _WHITE, '24', '11.92',
                [spec, 'Nothing on the back'], [{'type': 'front', 'art': f'{slug}-front'}])


PRODUCTS = {p['slug']: p for p in [
    _laugh('yellow', 'Yellow', _YELLOW, 'The iguana at the microphone on the front'),
    _laugh('black', 'Black', _BLACK, 'The iguana in a pocket, microphone in hand, on the front'),
    _laugh('white', 'White', _WHITE, 'The Iguana Comedy logo on the front'),
    _hat('guy', 'Iguana Hat', 'The iguana at the microphone embroidered on the front', 'hat-mic-2'),
    *_name_hats('line', 'Iguana Comedy Hat, one line', 'Iguana Comedy embroidered on the front in one line',
                'hat-line', 'hat-line-green'),
    *_name_hats('two-lines', 'Iguana Comedy Hat, two lines', 'Iguana Comedy embroidered on the front in two lines',
                'hat-two-lines-2', 'hat-two-lines-green'),
    _tee('tee-mic-yellow', 'Iguana Mic Tee', 'Yellow', _YELLOW, '24', '11.92',
         ['The iguana at the microphone on the front', 'Nothing on the back'],
         [{'type': 'front', 'art': 'yellow-front-2'}]),
    _tee('tee-pocket-black', 'Pocket Iguana Tee', 'Black', _BLACK, '24', '11.92',
         ['The iguana in a pocket, microphone in hand, on the front', 'Nothing on the back'],
         [{'type': 'front', 'art': 'black-front-3'}]),
    _tee('tee-logo-white', 'Iguana Logo Tee', 'White', _WHITE, '24', '11.92',
         ['The Iguana Comedy logo on the front', 'Nothing on the back'],
         [{'type': 'front', 'art': 'white-front-2'}]),
    _stitched('black', 'Black', _BLACK),
    _stitched('white', 'White', _WHITE),
    _sticker('pocket', 'Pocket Iguana Sticker', 'sticker-pocket-3'),
    _sticker('logo', 'Iguana Logo Sticker', 'sticker-logo-2'),
    _sticker('laugh', 'I Guana Laugh Sticker'),
    _art_tee('first-es', 'Mi primer open mic Tee', 'Black', 'Hice mi primer open mic y sobreviví, in Spanish'),
    _art_tee('first-en', 'My First Open Mic Tee', 'Black', 'I did my first open mic and I survived, in English'),
    _art_tee('sunset', 'Caribbean Sunset Tee', 'Black', 'The iguana on stage at sunset in Playa del Carmen'),
    _art_tee('loteria', 'Lotería Iguana Tee', 'White', 'La Iguana as a lotería card, number 80 for our 80 seats'),
    _art_tee('crossing', 'Iguana Crossing Tee', 'Black', 'A road sign for iguanas with a microphone'),
    _art_tee('cold', 'Cold-Blooded Comedy Tee', 'White', 'Cold-blooded comedy, with the iguana in the middle'),
    _art_tee('name-mic', 'Iguana Comedy Mic Tee', 'Black', 'The Iguana Comedy name and a microphone'),
    _drink('pint', 'laugh', 'I Guana Laugh Pint Glass', 'The iguana on one side, I Guana Laugh on the other', 'laugh-2'),
    _drink('pint', 'name', 'Iguana Comedy Pint Glass', 'The Iguana Comedy name and a microphone on both sides', 'name-2'),
    _drink('pint', 'first-es', 'Mi primer open mic Pint Glass', 'Hice mi primer open mic y sobreviví, in Spanish', 'first-es-2'),
    _drink('pint', 'first-en', 'My First Open Mic Pint Glass', 'I did my first open mic and I survived, in English', 'first-en-2'),
    _drink('cooler', 'crossing', 'Beer Crossing Can Cooler', 'Beer Crossing on one side, Iguana Comedy on the other', 'front'),
    _drink('mug', 'loteria', 'Lotería Iguana Mug', 'La Iguana as a lotería card, number 80 for our 80 seats', 'loteria'),
    _drink('mug', 'first-es', 'Mi primer open mic Mug', 'Hice mi primer open mic y sobreviví, in Spanish', 'first-es'),
    _drink('mug', 'first-en', 'My First Open Mic Mug', 'I did my first open mic and I survived, in English', 'first-en'),
    _sticker('crossing', 'Iguana Crossing Sticker'),
    _sticker('loteria', 'Lotería Iguana Sticker'),
    _sticker('first-es', 'Mi primer open mic Sticker'),
    _sticker('first-en', 'My First Open Mic Sticker'),
]}

SECTIONS = [('Shirts', ('tee',)), ('Hats', ('hat',)), ('Beer glasses and mugs', ('pint', 'cooler', 'mug')), ('Stickers', ('sticker',))]
GLASS = {v for p in PRODUCTS.values() if p['kind'] in ('pint', 'mug') for v in p['variants'].values()}

EU = frozenset('AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE'.split())
# Printful bills us VAT there, so every price is higher (measured for the Yout store on 2026-12-30).
_ADD = {'EU': {'tee': D('4'), 'hat': D('2'), 'sticker': D('1'), 'mug': D('3'), 'pint': D('5'), 'cooler': D('3')},
        'GB': {'tee': D('7'), 'hat': D('2'), 'sticker': D('1'), 'mug': D('3'), 'pint': D('5'), 'cooler': D('3')},
        'NO': {'tee': D('6'), 'hat': D('4'), 'sticker': D('1'), 'mug': D('4'), 'pint': D('7'), 'cooler': D('3')}}


# Outside the US a shirt is the Gildan 64000 (Printful product 12): made in the EU, UK, Canada, Australia, Japan and the US,
# and 2 to 5 dollars cheaper for us than the Bella + Canvas 3001, which the US keeps. Same print areas and art. Measured
# in 25 countries on 2026-12-31 (docs/store.md). It has no XS in yellow, so that one stays Bella + Canvas.
_SOFT = {
    'Black': {'XS': 53727, 'S': 474, 'M': 505, 'L': 536, 'XL': 567, '2XL': 598, '3XL': 629, '4XL': 46499},
    'White': {'XS': 53767, 'S': 473, 'M': 504, 'L': 535, 'XL': 566, '2XL': 597, '3XL': 628, '4XL': 53769},
    'Yellow': {'S': 22287, 'M': 22288, 'L': 22289, 'XL': 22290, '2XL': 22291, '3XL': 22292, '4XL': 53732},
}
# Made in the EU or Japan for these at the lowest price, and no tax added.
_NEAR = frozenset("""AD AE AL AM AO AR AW AZ BA BD BF BJ BN BV BW CD CF CG CH CI CL CN CR CV CW DO EG ET FJ FK FO GA GE GG GH GI
    GL GM GN GP GQ GS GT GY HK HN ID IL IN IO IS JE JO KH KZ LK MA MD ME MF MK ML MM MN MO MQ MR MU MV MW MY NA NC NE NG
    NI NP NR OM PE PH PM PN PY QA RE RS RW SA SB SC SH SJ SL SM SN SO SZ TH TJ TN TO TR TV TW TZ UA UG UZ VC VN VU
    WF YT ZM ZW""".split())
# What it saves us there goes to the buyer, in dollars. Australia and New Zealand keep their
# price: the dearer shirt left under 4 dollars there.
_SAVED = {'EU': D('5'), 'NO': D('5'), 'AU': D('0'), 'NZ': D('0'), 'GB': D('3'), 'JP': D('3'), 'CA': D('3')}


def local(product, country):
    """The product as this country gets it: which shirt, its price, its pictures."""
    if product['kind'] != 'tee' or country == 'US' or 'shirt' in product:
        return product
    saved = _SAVED.get('EU' if country in EU else country, D('4' if country in _NEAR else '2'))
    ids = _SOFT[product['colour']]
    return {
        **product, 'shirt': 'soft', 'price': product['price'] - saved, 'variants': {**product['variants'], **ids},
        'cost': {size: cost - D('1.60') if size in ids else cost for size, cost in product['cost'].items()},
        'chart': {**TEE_SIZES, 'XS': (30, 33, 27)} if 'XS' in ids else TEE_SIZES,
    }


def pictures(product):
    """static/store/img/<slug>.jpg is the front and <slug>-2.jpg the back (scripts/store-mockups.py). A printed back
    comes first: from the front those shirts look like the ones with nothing on the back. Glasses and mugs show both sides."""
    front = f'store/img/{"soft-" if "shirt" in product else ""}{product["slug"]}.jpg'
    back = front.replace('.jpg', '-2.jpg')
    if product['kind'] in ('pint', 'mug', 'cooler'):
        return [front, back]
    return [back, front] if len(product['files']) == 2 else [front]


def small(picture):
    """The 600 px copy the cards and the emails show; the product page has the full one."""
    return picture.replace('store/img/', 'store/img/small/')


def currency(country):
    return 'mxn' if country == 'MX' else 'usd'


def local_cents(usd, country, step=1):
    """A dollar amount as this country is charged: cents, or centavos rounded up to `step` pesos."""
    if currency(country) == 'usd':
        return int((D(usd) * 100).to_integral_value())
    return int((D(usd) * MXN_PER_USD / step).to_integral_value(ROUND_CEILING) * step) * 100


def price_cents(product, size, country='US'):
    product = local(product, country)
    add = _ADD.get('EU' if country in EU else country, {}).get(product['kind'], D(0))
    return local_cents(product['price'] + product['extra'].get(size, D(0)) + add, country, step=10)


def ships_to(product, country):
    return country not in product.get('not_to', ())


def get(slug, size):
    product = PRODUCTS.get(slug)
    return product if product and size in product['variants'] else None
