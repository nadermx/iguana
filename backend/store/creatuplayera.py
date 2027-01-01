"""Crea tu Playera (Celaya): prints the shirts that ship inside Mexico, so they arrive in days and pay no import tax.

Their guide: https://www.creatuplayera.mx/api/guias. An order cannot be changed or cancelled through the API.
They call us at each status; `status` asks too, in case a call was lost (GET order/<id>, not in their guide, seen working
2026-12-30). A repeated external_ref is refused with code 8001. Off until CTP_REF_ID and CTP_API_KEY are in config.py; then `can_make` decides per order. Prices: docs/store-mexico.md.
"""
import re
from decimal import Decimal as D

import requests
from django.conf import settings
from django.utils.crypto import constant_time_compare, salted_hmac

from . import catalog

URL = 'https://api-sl-2-2.custom-gateway.net/order'
SHIPPING_MXN = D('168')   # one parcel anywhere in Mexico, up to 5 kg
MAX_SHIRTS = 15           # 153 g each plus the bag, well inside the 5 kg
# Gildan 64000, the shirt Printful also uses for Mexico, so one size chart is right for both. They do not stock it in yellow.
COLOURS = {'Black': ('NEG', 'Negro'), 'White': ('BCO', 'Blanco')}
SIZES = {'S': ('10S', 'Chica'), 'M': ('20M', 'Mediana'), 'L': ('30L', 'Grande'), 'XL': ('31L', 'Extra Grande'),
         '2XL': ('32L', 'Doble Extragrande')}
AREAS = {'front': 'Frente', 'back': 'Espalda'}
SENT, HELD, CANCELLED = (8, 516), (32, 256), 128


class CtpError(Exception):
    pass


def enabled():
    return bool(settings.CTP_REF_ID and settings.CTP_API_KEY)


def can_make(lines, country):
    """Every line has to be a printed shirt they stock: one order is never split between two printers. They also take a SKU
    only once per order, so two designs on the same shirt and size go to Printful."""
    return (enabled() and country == 'MX' and sum(q for _, _, q in lines) <= MAX_SHIRTS
            and len({(p['colour'], size) for p, size, _ in lines}) == len(lines)
            and all(p['kind'] == 'tee' and p['colour'] in COLOURS and size in SIZES
                    and all(f['type'] in AREAS for f in p['files']) for p, size, _ in lines))


def callback_key(order):
    """Not the order token: the buyer has that one in the address of their order page."""
    return salted_hmac('store.ctp', order.token, algorithm='sha256').hexdigest()[:32]


def callback_ok(order, key):
    return constant_time_compare(callback_key(order), key)


def _street(text):
    """(first 50 characters, the rest), cut between words: they refuse a longer first line."""
    text = ' '.join(text.split())
    if len(text) <= 50:
        return text, ''
    cut = text.rfind(' ', 0, 51)
    cut = cut if cut > 0 else 50
    return text[:cut], text[cut:].strip()


def order_body(order):
    street, rest = _street(order.address1)
    items = {}
    for line in order.lines:
        product = catalog.PRODUCTS[line['product']]
        (code, colour), (end, size) = COLOURS[product['colour']], SIZES[line['size']]
        sku = f'000-S1-6400-{code}-{end}'
        n = len(items)
        items[n] = {
            'sku': sku, 'external_ref': f'{order.number}-{n}', 'quantity': str(line['quantity']),
            'description': 'C06400 Playera algodón peinado para hombre GILDAN', 'colour': colour, 'size': size, 'type': '5',
            'external_thumbnail_url': f'{settings.STORE_URL}/static/{catalog.pictures(catalog.local(product, "MX"))[0]}',
            'attributes': [{'name': AREAS[f['type']], 'value': f'{settings.STORE_URL}/static/store/print/ctp-{f["art"]}.png'}
                           for f in product['files']]}
    return {
        'company_ref_id': int(settings.CTP_REF_ID), 'external_ref': order.number,
        'sale_datetime': order.paid_at.strftime('%Y-%m-%d %H:%M:%S'),  # UTC, as they ask
        'customer_name': order.name, 'customer_email': order.email,
        'customer_telephone': re.sub(r'\D', '', order.phone)[-10:], 'shipping_company': '',
        'shipping_address_1': street, 'shipping_address_2': order.address2, 'shipping_address_3': rest,
        'shipping_address_4': order.city, 'shipping_address_5': order.state, 'shipping_postcode': order.zip_code,
        'shipping_country_code': 'MX',
        'status_callback_url': f'{settings.STORE_URL}/ctp/{order.token}/{callback_key(order)}/',
        'items': list(items.values())}


def _call(method, url, **kwargs):
    try:
        response = requests.request(method, url, timeout=60, headers={
            'Authorization': f'Basic {settings.CTP_REF_ID}:{settings.CTP_API_KEY}'}, **kwargs)
        return response, response.json()
    except (requests.RequestException, ValueError) as exc:
        raise CtpError(f'{type(exc).__name__} on {method}') from exc


def status(order):
    """The order as they have it now, in the same shape as their status calls."""
    response, data = _call('GET', f'{URL}/{order.printful_id}')
    if response.status_code != 200 or not isinstance(data, dict) or data.get('external_ref', order.number) != order.number:
        raise CtpError(f'{response.status_code} asking for order {order.printful_id}')
    return data


def submit(order):
    """Their id for the order, or '' when an earlier attempt got through and only its answer was lost."""
    response, data = _call('POST', URL, json=order_body(order))
    if isinstance(data, list) and data and data[0].get('id'):
        return str(data[0]['id'])
    error = data.get('error') if isinstance(data, dict) else None
    if isinstance(error, dict) and error.get('code') == 8001:
        return ''
    raise CtpError(f'{response.status_code}: {str(error or data)[:300]}')
