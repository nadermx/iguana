"""The merch line in the club's emails (owner, 2026-12-30): every marketing mail, through `crm.mail`, the booking
confirmation, the day-of reminder and the order page. It shows only while the store is open, so nobody is sent to a page that cannot sell."""
from django.conf import settings

from sales.i18n import normalize, tr

from . import catalog, orders


def store_link(lang, ref):
    return f'{settings.STORE_URL}/?lang={normalize(lang)}&ref={ref}'


def lines(lang, ref='mail'):
    """The plain-text version, or [] while the store is closed."""
    if not orders.is_open():
        return []
    return [tr(lang, 'Wear the iguana: shirts, hats, beer glasses and mugs from the club, shipped to you:'), store_link(lang, ref)]


def block(lang, ref='mail'):
    """What templates/email/base.html needs for the pictures and the button, or None while the store is closed."""
    if not orders.is_open():
        return None
    lang = normalize(lang)
    items = []
    for slug in (f'tee-first-{lang}', 'tee-loteria', f'pint-first-{lang}'):
        product = catalog.PRODUCTS[slug]
        items.append({'name': tr(lang, product['name']),
                      'image': f'{settings.STORE_URL}/static/{catalog.small(catalog.pictures(product)[0])}?v=5',
                      'url': f'{settings.STORE_URL}/p/{slug}/?lang={lang}&ref={ref}'})
    return {'url': store_link(lang, ref), 'items': items}
