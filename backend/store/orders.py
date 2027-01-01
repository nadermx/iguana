"""What happens to a store order: paid, sent to Printful, shipped."""
import logging
from decimal import Decimal

import stripe
from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils import timezone

from sales.i18n import tr
from sales.services import format_money, stripe_client, stripe_enabled

from . import catalog, creatuplayera, printful
from .models import StoreOrder

log = logging.getLogger(__name__)
PURPOSE = 'store'  # metadata.purpose, beside 'tickets' and 'pos' on the same Stripe account


def is_open():
    """Nothing is sold until there is a Printful account to make it and Stripe to charge for it."""
    return bool(settings.PRINTFUL_API_TOKEN and stripe_enabled())


def shipping_items(lines, country):
    """[(variant, quantity)] the buyer pays shipping for: stickers ride free with a shirt or a hat."""
    heavy = [line for line in lines if line[0]['kind'] != 'sticker']
    return [(catalog.local(product, country)['variants'][size], quantity) for product, size, quantity in heavy or lines]


def priced(lines, country, live=True):
    """{'lines': [cents per line], 'price', 'shipping', 'total', 'currency'} for [(product, size, quantity)]."""
    local = creatuplayera.can_make(lines, country)
    items = shipping_items(lines, country)
    if local:
        usd = creatuplayera.SHIPPING_MXN / catalog.MXN_PER_USD
    else:
        usd = printful.shipping_usd(country, items) if live else printful.fallback_rate(country, items)
    each = [catalog.price_cents(product, size, country) * quantity for product, size, quantity in lines]
    shipping = catalog.local_cents(usd, country)
    return {'lines': each, 'price': sum(each), 'shipping': shipping, 'total': sum(each) + shipping,
            'currency': catalog.currency(country), 'supplier': StoreOrder.CTP if local else StoreOrder.PRINTFUL}


def open_checkout(lines, country, lang, root, cancel):
    """Create the order and its Stripe Checkout page; returns the address to send the buyer to."""
    money = priced(lines, country)
    order = StoreOrder(
        supplier=money['supplier'], country=country, lang=lang, currency=money['currency'], shipping_cents=money['shipping'], total_cents=money['total'],
        lines=[{'product': p['slug'], 'size': size, 'quantity': q, 'unit_cents': catalog.price_cents(p, size, country)}
               for p, size, q in lines])
    meta = {'purpose': PURPOSE, 'order': order.token}
    session = stripe_client().checkout.Session.create(
        mode='payment', payment_method_types=['card'],  # cards, Apple Pay and Google Pay: paid at once or not at all
        success_url=f'{root}/order/{order.token}/?lang={lang}', cancel_url=cancel, locale='es-419' if lang == 'es' else 'en',
        client_reference_id=order.token, metadata=meta,
        payment_intent_data={'metadata': meta, 'description': f'Iguana Comedy store {order.number}'},
        shipping_address_collection={'allowed_countries': [country]},
        shipping_options=[{'shipping_rate_data': {
            'type': 'fixed_amount', 'display_name': tr(lang, 'Shipping'),
            'fixed_amount': {'amount': order.shipping_cents, 'currency': order.currency}}}],
        phone_number_collection={'enabled': True},
        adaptive_pricing={'enabled': False},  # charge the total the page showed, not a converted one
        line_items=[{'quantity': q, 'price_data': {
            'currency': order.currency, 'unit_amount': catalog.price_cents(p, size, country),
            'product_data': {'name': ', '.join(tr(lang, part) for part in (p['name'], p['colour'], size) if part),
                             'images': [f'{settings.STORE_URL}/static/{catalog.pictures(catalog.local(p, country))[0]}']}}} for p, size, q in lines],
        idempotency_key=order.token)
    order.stripe_session = session.id
    order.save()
    return session.url


def settle(order):
    """Ask Stripe whether this order was paid and, if so, record who gets it. Safe to call again and again: the
    return page, the webhook and the cron all do."""
    if order.status != StoreOrder.NEW or not order.stripe_session:
        return order
    session = stripe_client().checkout.Session.retrieve(order.stripe_session).to_dict()
    if session.get('payment_status') != 'paid':
        return order
    with transaction.atomic():
        order = StoreOrder.objects.select_for_update().get(pk=order.pk)
        if order.status != StoreOrder.NEW:
            return order
        customer = session.get('customer_details') or {}
        ship = (session.get('collected_information') or {}).get('shipping_details') or session.get('shipping_details') or {}
        address = ship.get('address') or customer.get('address') or {}
        order.email = (customer.get('email') or '')[:254]
        order.phone = (customer.get('phone') or '')[:40]
        order.name = (ship.get('name') or customer.get('name') or '')[:120]
        order.address1, order.address2 = (address.get('line1') or '')[:200], (address.get('line2') or '')[:200]
        order.city, order.state = (address.get('city') or '')[:100], (address.get('state') or '')[:100]
        order.zip_code = (address.get('postal_code') or '')[:20]
        order.stripe_payment_intent = str(session.get('payment_intent') or '')
        order.status, order.paid_at = StoreOrder.PAID, timezone.now()
        if session.get('amount_total') != order.total_cents or session.get('currency') != order.currency:
            order.error = f'Stripe took {session.get("amount_total")} {session.get("currency")}, not our total'
        order.save()
    mail(order, 'Thanks, your order is in',
         'We are making it now, which takes 2 to 5 business days. We will email you when it ships.')
    return order


def described(order):
    return [{**line, 'item': catalog.PRODUCTS.get(line['product']) or {'name': line['product'], 'colour': '', 'slug': ''},
             'cents': line['unit_cents'] * line['quantity']} for line in order.lines]


def mail(order, subject, body, extra=()):
    """To the buyer. A mail failure must never undo or repeat an order."""
    lang = order.lang
    rows = [f'{line["quantity"]} x ' + ', '.join(tr(lang, part) for part in (
        line['item']['name'], line['item']['colour'], line['size']) if part) for line in described(order)]
    where = ', '.join(part for part in (order.address1, order.address2, order.city, order.state, order.zip_code, order.country) if part)
    text = '\n'.join([
        tr(lang, 'Hi {0},', order.name.split(' ')[0]) if order.name else '', '', tr(lang, body), *extra, '', *rows,
        f'{tr(lang, "Shipping")}: {format_money(order.shipping_cents, order.currency)}',
        f'{tr(lang, "Total")}: {format_money(order.total_cents, order.currency)}', '',
        f'{tr(lang, "Delivery address")}: {where}', f'{tr(lang, "Order number")}: {order.number}', '',
        tr(lang, 'See your order: {0}', f'{settings.STORE_URL}/order/{order.token}/?lang={lang}'),
        tr(lang, 'Something wrong? Reply to this email with your order number.'), '', 'Iguana Comedy']).strip()
    try:
        EmailMessage(f'Iguana Comedy: {tr(lang, subject)}', text, settings.DEFAULT_FROM_EMAIL, [order.email],
                     reply_to=[settings.STORE_REPLY_TO]).send()
    except Exception:  # noqa: BLE001
        log.exception('store mail failed for %s', order.number)


def refunded(order):
    """True once Stripe has given the whole payment back, so nothing is made or chased for it."""
    if not order.stripe_payment_intent:
        return False
    intent = stripe_client().PaymentIntent.retrieve(order.stripe_payment_intent, expand=['latest_charge']).to_dict()
    if not (intent.get('latest_charge') or {}).get('refunded'):
        return False
    order.status = StoreOrder.REFUNDED
    order.save(update_fields=['status', 'updated_at'])
    return True


def send_to_printful(order):
    """PAID to SENT. On an error it stays PAID and the next run tries again."""
    if order.error.startswith('Stripe took'):
        return False  # a person looks at a total that does not match before anything is made
    try:
        if refunded(order):
            return False
        if order.supplier == StoreOrder.CTP:
            remote = {'id': creatuplayera.submit(order)}
        else:
            remote = printful.submit(order)
    except (printful.PrintfulError, creatuplayera.CtpError, stripe.StripeError, KeyError) as exc:
        order.error = f'{type(exc).__name__}: {exc}'[:500]
        order.save(update_fields=['error', 'updated_at'])
        return False
    order.printful_id = str(remote['id'])
    if order.supplier == StoreOrder.PRINTFUL:
        order.printful_cost = Decimal(str((remote.get('costs') or {}).get('total') or 0))
    order.status, order.error, order.alerted = StoreOrder.SENT, '', False
    order.save()
    return True


def refresh(order):
    """Pick up parcels. A shirt and a hat can leave from different places, so each new parcel is one email."""
    if order.supplier == StoreOrder.CTP:
        if order.printful_id:  # unknown after a lost answer, until their first status call brings it
            ctp_update(order, creatuplayera.status(order))
        return
    remote = printful.call('GET', f'orders/{order.printful_id}')
    known = {parcel['id'] for parcel in order.tracking}
    fresh = [{'id': p['id'], 'number': str(p.get('tracking_number') or '')[:80], 'url': str(p.get('tracking_url') or '')[:300]}
             for p in remote.get('shipments') or []
             if p['id'] not in known and (p.get('tracking_number') or p.get('status') == 'shipped')]
    if fresh:
        order.tracking = [*order.tracking, *fresh]
    if remote['status'] == 'fulfilled':
        order.status, order.error = StoreOrder.SHIPPED, ''
    elif remote['status'] in ('failed', 'onhold', 'canceled'):
        order.error = f'Printful says {remote["status"]}: {str(remote.get("error") or "")[:300]}'
    order.save()
    if fresh:
        links = [' '.join(part for part in (p['number'], p['url']) if part) for p in fresh]
        mail(order, 'Your order has shipped', 'A parcel from your order is on its way.',
             [f'{tr(order.lang, "Tracking")}: {link}' for link in links if link])


def ctp_update(order, data):
    """A status Crea tu Playera sent us. They repeat calls, so the same one twice changes nothing and mails nothing."""
    try:
        status = int(data.get('status'))
    except (TypeError, ValueError):
        return
    with transaction.atomic():
        order = StoreOrder.objects.select_for_update().get(pk=order.pk)
        if order.status not in (StoreOrder.PAID, StoreOrder.SENT):
            return
        order.status = StoreOrder.SENT  # they have it, even if their answer to our order was lost
        order.printful_id = order.printful_id or str(data.get('id') or '')[:30]
        order.error = ''
        shipped = status in creatuplayera.SENT
        if shipped:
            link = str(data.get('shipping_tracking_url') or '')
            order.tracking = [{'id': 'ctp', 'number': str(data.get('shipping_tracking') or '')[:80],
                               'url': link[:300] if link.startswith('https://') else ''}]
            order.status = StoreOrder.SHIPPED
        elif status in creatuplayera.HELD or status == creatuplayera.CANCELLED:
            order.error = f'Crea tu Playera says {status}: {str(data.get("status_name") or data.get("error_message") or "")[:300]}'
        order.save()
    if shipped:
        parcel = order.tracking[0]
        link = ' '.join(part for part in (parcel['number'], parcel['url']) if part)
        mail(order, 'Your order has shipped', 'A parcel from your order is on its way.',
             [f'{tr(order.lang, "Tracking")}: {link}'] if link else [])
