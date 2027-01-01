"""store.iguanacomedy.com. nginx puts /store/ in front of every path on that host; the same pages answer at /store/
locally, so links are built from `base`."""
import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote as url_quote
from urllib.parse import unquote, urlencode, urlsplit

import stripe
from django.conf import settings
from django.core.cache import cache
from django.http import Http404, HttpResponse, HttpResponseNotFound, JsonResponse
from django.shortcuts import redirect, render
from django.utils.safestring import mark_safe
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from crm.geo import client_ip, locate
from sales.i18n import lang_from_request, normalize, tr
from sales.services import format_money

from . import catalog, creatuplayera, orders
from .models import StoreOrder

log = logging.getLogger(__name__)
HOST = urlsplit(settings.STORE_URL).hostname
CM = 2.54


@lru_cache(maxsize=2)
def countries(lang):
    """[(code, name)] in the visitor's language (Unicode CLDR): only countries Printful delivers to."""
    return json.loads((Path(__file__).parent / 'countries' / f'{lang}.json').read_text())


CODES = {code for code, _ in countries('en')}


def language(request):
    asked = request.GET.get('lang')
    return normalize(asked) if asked else lang_from_request(request)


def visitor_country(request):
    asked = request.GET.get('country') or request.COOKIES.get('country')
    code = asked if asked in CODES else locate(client_ip(request)).get('country', '')
    return code if code in CODES else 'MX' if language(request) == 'es' else 'US'


def on_store_host(request):
    return request.get_host().split(':')[0] == HOST


def base(request):
    return '' if on_store_host(request) else '/store'


def root(request):
    return settings.STORE_URL if on_store_host(request) else f'{request.scheme}://{request.get_host()}/store'


def card(product, country, size=None):
    product = catalog.local(product, country)
    size = size or next(iter(product['variants']))
    pictures = catalog.pictures(product)
    return {**product, 'pictures': pictures, 'small': [catalog.small(p) for p in pictures], 'cents': catalog.price_cents(product, size, country)}


def page(request, template, **context):
    lang, path = language(request), request.path[len('/store'):]
    country = visitor_country(request)
    return render(request, f'store/{template}.html', {
        'lang': lang, 'other': 'en' if lang == 'es' else 'es', 'base': base(request), 'path': path, 'qs': f'?lang={lang}',
        'store_url': settings.STORE_URL, 'site_url': settings.SITE_URLS[0], 'country': country,
        'currency': catalog.currency(country), 'open': orders.is_open(),
        'noindex': not orders.is_open() or context.pop('private', False),
        'cart_count': sum(q for _, _, q in cart_lines(request)), 'reply_to': settings.STORE_REPLY_TO, **context})


def cart_lines(request):
    """[(product, size, quantity)] from the cart cookie; anything that is not ours is dropped."""
    lines = []
    for part in request.COOKIES.get('cart', '')[:1500].split('|')[:catalog.MAX_LINES]:
        slug, _, rest = part.partition('~')
        size, _, quantity = unquote(rest).partition('~')
        product = catalog.get(slug, size)
        if product and re.fullmatch(r'[1-9]', quantity) and int(quantity) <= catalog.MAX_QTY:
            lines.append((product, size, int(quantity)))
    return lines


def with_cart(response, lines):
    value = '|'.join(f'{p["slug"]}~{url_quote(size)}~{q}' for p, size, q in lines)
    if value:
        response.set_cookie('cart', value, max_age=30 * 86400, secure=not settings.DEBUG, httponly=True, samesite='Lax')
    else:
        response.delete_cookie('cart', samesite='Lax')
    return response


@require_GET
def home(request):
    country = visitor_country(request)
    return page(request, 'home', sections=[
        (kinds[0], title, [card(p, country) for p in catalog.PRODUCTS.values() if p['kind'] in kinds])
        for title, kinds in catalog.SECTIONS])


def product_schema(product, country, lang):
    """schema.org Product, from the same prices the page shows."""
    sizes = [catalog.price_cents(product, size, country) for size in product['variants']]
    data = {
        '@context': 'https://schema.org', '@type': 'Product', 'name': tr(lang, product['name']), 'sku': product['slug'],
        'image': [f'{settings.STORE_URL}/static/{p}' for p in catalog.pictures(product)],
        'description': '. '.join(tr(lang, line) for line in product['spec']) + '.',
        'brand': {'@type': 'Brand', 'name': 'Iguana Comedy'},
        'offers': {'@type': 'AggregateOffer', 'priceCurrency': catalog.currency(country).upper(), 'offerCount': len(sizes),
                   'lowPrice': f'{min(sizes) / 100:.2f}', 'highPrice': f'{max(sizes) / 100:.2f}',
                   'availability': 'https://schema.org/InStock'},
    }
    return mark_safe(json.dumps(data, ensure_ascii=False).replace('<', '\\u003c'))


@require_GET
def product(request, slug):
    item = catalog.PRODUCTS.get(slug)
    if not item:
        return HttpResponseNotFound(page(request, 'missing', private=True).content)
    country, lang = visitor_country(request), language(request)
    item = catalog.local(item, country)
    sizes = [{'size': size, 'cents': catalog.price_cents(item, size, country)} for size in item['variants']]
    asked = request.GET.get('size')
    start = asked if asked in item['variants'] else 'M' if 'M' in item['variants'] else sizes[0]['size']
    chart = [{'size': size, 'chest': f'{lo}-{hi}', 'chest_cm': f'{lo * CM:.0f}-{hi * CM:.0f}',
              'length': length, 'length_cm': f'{length * CM:.0f}'} for size, (lo, hi, length) in (item['chart'] or {}).items()]
    return page(request, 'product', product=card(item, country, start), sizes=sizes, start=start, chart=chart,
                countries=[c for c in countries(lang) if catalog.ships_to(item, c[0])],
                quantities=range(1, catalog.MAX_QTY + 1), error=request.GET.get('error'),
                schema=product_schema(item, country, lang) if orders.is_open() else '')


@require_GET
def help_page(request):
    return page(request, 'help')


@require_GET
def cart(request):
    lines, country, lang = cart_lines(request), visitor_country(request), language(request)
    have = {p['slug'] for p, _, _ in lines}
    return page(
        request, 'cart', private=True, error=request.GET.get('error'), quantities=range(1, catalog.MAX_QTY + 1),
        lines=[{'product': card(p, country), 'size': size, 'quantity': q, 'cents': catalog.price_cents(p, size, country) * q}
               for p, size, q in lines],
        more=[card(p, country) for slug, p in catalog.PRODUCTS.items() if slug not in have][:4],
        countries=[c for c in countries(lang) if all(catalog.ships_to(p, c[0]) for p, _, _ in lines)])


@require_POST
def cart_change(request):
    """Add to the cart, or with `set` give a line this quantity (0 removes it)."""
    slug, size, asked = request.POST.get('product'), request.POST.get('size'), request.POST.get('quantity') or '1'
    item, lines = catalog.get(slug, size), cart_lines(request)
    if item and re.fullmatch(r'[0-9]', asked):
        at = next((n for n, line in enumerate(lines) if line[:2] == (item, size)), None)
        want = int(asked) + (lines[at][2] if at is not None and 'set' not in request.POST else 0)
        new = [(item, size, min(want, catalog.MAX_QTY))] if want else []
        lines = lines[:at] + new + lines[at + 1:] if at is not None else (lines + new)[:catalog.MAX_LINES]
    response = redirect(f'{base(request)}/cart/?lang={language(request)}')
    if request.POST.get('country') in CODES:
        response.set_cookie('country', request.POST['country'], max_age=30 * 86400, secure=not settings.DEBUG, samesite='Lax')
    return with_cart(response, lines)


def parse(request, data):
    """([(product, size, quantity)], country) for one product, or for the cart with cart=1; None if any is not ours."""
    country = data.get('country')
    if data.get('cart'):
        lines = cart_lines(request)
    else:
        item, quantity = catalog.get(data.get('product'), data.get('size')), data.get('quantity') or '1'
        if not item or not re.fullmatch(r'[1-9]', quantity) or int(quantity) > catalog.MAX_QTY:
            return None
        lines = [(item, data['size'], int(quantity))]
    if not lines or country not in CODES or not all(catalog.ships_to(p, country) for p, _, _ in lines):
        return None
    return lines, country


def limited(request, name, limit):
    """More than `limit` calls an hour from one address (per worker, which is close enough here)."""
    key = f'store_{name}_{client_ip(request)}'
    cache.add(key, 0, timeout=3600)
    try:
        return cache.incr(key) > limit
    except ValueError:
        return False


@require_GET
def quote(request):
    chosen = parse(request, request.GET)
    if not chosen:
        return JsonResponse({'ok': False}, status=400)
    money = orders.priced(*chosen, live=not limited(request, 'quote', 200))
    show = lambda cents: format_money(cents, money['currency'])  # noqa: E731
    return JsonResponse({'ok': True, 'lines': [show(c) for c in money['lines']],
                         **{key: show(money[key]) for key in ('price', 'shipping', 'total')}})


@require_POST
def buy(request):
    lang, chosen = language(request), parse(request, request.POST)
    came_from = '/cart/' if request.POST.get('cart') else f'/p/{chosen[0][0][0]["slug"]}/' if chosen else '/'
    back = f'{root(request)}{came_from}?' + urlencode({'lang': lang})
    if not chosen or not orders.is_open() or limited(request, 'buy', 30):
        return redirect(back + '&error=1')
    lines, country = chosen
    try:
        return redirect(orders.open_checkout(lines, country, lang, root(request), back))
    except stripe.StripeError:
        log.exception('store checkout did not open')
        return redirect(back + '&error=1')


@require_GET
def order_status(request, token):
    order = StoreOrder.objects.filter(token=token).first()
    if not order:
        raise Http404
    try:
        order = orders.settle(order)  # the buyer can get back here before Stripe's webhook does
    except stripe.StripeError:
        log.warning('could not ask Stripe about %s', order.number)
    lines = orders.described(order)
    response = page(request, 'order', private=True, order=order, lines=lines)
    bought = [(line['product'], line['size'], line['quantity']) for line in order.lines]
    if order.status != StoreOrder.NEW and bought == [(p['slug'], size, q) for p, size, q in cart_lines(request)]:
        with_cart(response, [])
    return response


@csrf_exempt
@require_http_methods(['PUT', 'POST'])
def ctp_status(request, token, key):
    """Crea tu Playera reports progress here. The key is only in the order we sent them."""
    order = StoreOrder.objects.filter(token=token, supplier=StoreOrder.CTP).first()
    if not order or not creatuplayera.callback_ok(order, key):
        raise Http404
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'ok': False}, status=400)
    data = data[0] if isinstance(data, list) and data else data
    if isinstance(data, dict):
        log.info('ctp status %s: %s fields=%s', order.number, data.get('status'), sorted(data))  # names only, no buyer data
        orders.ctp_update(order, data)
    return JsonResponse({'ok': True})


@require_GET
def sitemap(request):
    paths = ['/', *(f'/p/{slug}/' for slug in catalog.PRODUCTS), '/help/'] if orders.is_open() else []
    urls = ''.join(f'<url><loc>{settings.STORE_URL}{path}?lang={lang}</loc></url>' for path in paths for lang in ('en', 'es'))
    return HttpResponse(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}'
                        '</urlset>', content_type='application/xml')


@require_GET
def robots(request):
    return HttpResponse(f'User-agent: *\nDisallow: /order/\nDisallow: /cart/\nSitemap: {settings.STORE_URL}/sitemap.xml\n',
                        content_type='text/plain')
