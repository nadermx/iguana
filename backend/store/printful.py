"""Printful API client: shipping prices, orders, tracking."""
import json
import unicodedata
from decimal import Decimal
from pathlib import Path

import requests
from django.conf import settings
from django.core.cache import cache

from . import catalog

BASE = 'https://api.printful.com/'
# Printful wants a state for these countries even for a rate. Its rates are flat per country, so one real address
# in each gives the right number.
_RATE_ADDRESS = {
    'US': {'state_code': 'CA', 'zip': '90001'}, 'CA': {'state_code': 'ON', 'zip': 'M5V2T6'},
    'AU': {'state_code': 'NSW', 'zip': '2000'}, 'JP': {'state_code': '13', 'zip': '1000001'},
}
# {country: {code: [names]}} where Printful insists on a state code.
STATES = json.loads((Path(__file__).parent / 'states.json').read_text())
# (first item, each more) in dollars, used while the API is down.
_FALLBACK = {'US': ('5.35', '2.40'), 'CA': ('8.59', '2.20'), 'GB': ('4.79', '1.70'), 'AU': ('8.19', '1.70'),
             'NZ': ('8.19', '1.70'), 'JP': ('5.32', '2.10')}


class PrintfulError(Exception):
    pass


def call(method, path, body=None, timeout=30):
    if not settings.PRINTFUL_API_TOKEN:
        raise PrintfulError('PRINTFUL_API_TOKEN is missing from config.py')
    try:
        # Printful answers 403 to a request with no User-Agent.
        response = requests.request(method, BASE + path, json=body, timeout=timeout, headers={
            'Authorization': 'Bearer ' + settings.PRINTFUL_API_TOKEN, 'User-Agent': 'iguana-store/1.0'})
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise PrintfulError(f'{type(exc).__name__} on {path}') from exc
    if response.status_code != 200:
        raise PrintfulError(f'{response.status_code} on {path}: {str(data.get("result"))[:300]}')
    return data['result']


def fallback_rate(country, items):
    first, more = _FALLBACK.get(country) or (('5.17', '1.70') if country in catalog.EU else ('12.56', '6.30'))
    glass = sum(q for v, q in items if v in catalog.GLASS)  # heavier, and packed one by one
    return Decimal(first) + Decimal(more) * (sum(q for _, q in items) - 1) + Decimal('5.60') * glass


def shipping_usd(country, items):
    """Printful's standard price in dollars for [(variant, quantity)] sent together, kept for 6 hours."""
    items = sorted(items)
    key = f'store_ship_{country}_' + '_'.join(f'{v}x{q}' for v, q in items)
    if hit := cache.get(key):
        return Decimal(hit)
    try:
        rates = call('POST', 'shipping/rates', {
            'recipient': {'country_code': country, **_RATE_ADDRESS.get(country, {})},
            'items': [{'variant_id': v, 'quantity': q} for v, q in items], 'currency': 'USD'}, timeout=8)
        rate = min(Decimal(str(r['rate'])) for r in rates if r['currency'] == 'USD')
    except (PrintfulError, ValueError, KeyError, TypeError):
        return fallback_rate(country, items)
    cache.set(key, str(rate), 6 * 3600)
    return rate


def _plain(value):
    folded = unicodedata.normalize('NFKD', str(value or '')).casefold()
    return ''.join(c for c in folded if c.isalnum())


def state_code(country, value):
    """Printful's code for a state typed as a code or a name, or ''."""
    wanted = _plain(value)
    return next((code for code, names in STATES.get(country, {}).items()
                 if wanted and wanted in [_plain(n) for n in (code, *names)]), '')


def order_body(order):
    state = state_code(order.country, order.state) or order.state
    recipient = {k: v for k, v in {
        'name': order.name, 'email': order.email, 'phone': order.phone, 'address1': order.address1,
        'address2': order.address2, 'city': order.city, 'zip': order.zip_code, 'country_code': order.country,
        ('state_code' if order.country in STATES else 'state_name'): state,
    }.items() if v}
    items = []
    for n, line in enumerate(order.lines):
        product = catalog.local(catalog.PRODUCTS[line['product']], order.country)
        items.append({
            'external_id': f'{order.number}-{n}', 'variant_id': product['variants'][line['size']],
            'quantity': line['quantity'], 'name': product['name'], 'options': product['options'],
            'files': [{'type': f['type'], 'url': f'{settings.STORE_URL}/static/store/print/{f["art"]}.png'}
                      for f in product['files']]})
    # Printful refuses a second order with the same external_id, so a retry after a lost reply never prints twice.
    return {'external_id': order.number, 'shipping': 'STANDARD', 'recipient': recipient, 'items': items}


def submit(order):
    """Create the order, or pick up the one an earlier attempt created, then confirm it."""
    try:
        remote = call('GET', 'orders/@' + order.number)
    except PrintfulError as exc:
        if not str(exc).startswith('404'):
            raise
        remote = call('POST', 'orders', order_body(order))
    if remote['status'] in ('draft', 'failed'):
        remote = call('POST', f'orders/{remote["id"]}/confirm', {}, timeout=60)
    return remote
