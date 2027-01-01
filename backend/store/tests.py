import json
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings

from sales.i18n import ES

from . import catalog, orders, printful
from .models import StoreOrder

OPEN = override_settings(PRINTFUL_API_TOKEN='t', STRIPE_SECRET_KEY='sk', STRIPE_PUBLISHABLE_KEY='pk')
STATIC = Path(settings.BASE_DIR) / 'static'


class Session(dict):
    id, url = 'cs_1', 'https://checkout.stripe.com/c/pay/cs_1'

    def to_dict(self):
        return dict(self)


def paid(order, **changes):
    return Session({'payment_status': 'paid', 'amount_total': order.total_cents, 'currency': order.currency, 'payment_intent': 'pi_1',
                    'customer_details': {'email': 'ana@example.com', 'phone': '+529841234567', 'name': 'Ana Ruiz'},
                    'collected_information': {'shipping_details': {'name': 'Ana Ruiz', 'address': {
                        'line1': 'Calle 10', 'city': 'Playa del Carmen', 'state': 'Quintana Roo', 'postal_code': '77710',
                        'country': 'MX'}}}, **changes})


class CatalogTests(TestCase):
    def test_every_size_keeps_its_margin_after_card_fees(self):
        # Stripe Mexico: 3.6% plus 3 pesos, 16% VAT on the fee, and up to 2.5% more for a foreign card or currency.
        for product in catalog.PRODUCTS.values():
            for size, cost in product['cost'].items():
                for country in ('US', 'MX'):
                    cents = catalog.price_cents(product, size, country)
                    usd = D(cents) / 100 / (catalog.MXN_PER_USD if country == 'MX' else 1)
                    left = usd - cost - (usd * D('0.061') + D('0.15')) * D('1.16')
                    self.assertGreaterEqual(left, product['floor'], (product['slug'], size, country))

    def test_every_size_has_a_cost_and_every_product_its_files(self):
        for product in catalog.PRODUCTS.values():
            self.assertEqual(set(product['variants']), set(product['cost']))
            for f in product['files']:
                self.assertTrue((STATIC / f'store/print/{f["art"]}.png').is_file(), f['art'])
            for picture in catalog.pictures(product):
                self.assertTrue((STATIC / picture).is_file(), picture)
                self.assertTrue((STATIC / catalog.small(picture)).is_file(), 'run scripts/store-mockups.py small')

    def test_everything_shown_has_spanish(self):
        words = {w for p in catalog.PRODUCTS.values() for w in (p['name'], p['colour'], *p['spec']) if w}
        words |= {size for p in catalog.PRODUCTS.values() for size in p['variants'] if ' ' in size}
        self.assertEqual(sorted(words - set(ES)), [])

    def test_the_home_page_has_a_section_for_every_kind(self):
        kinds = [k for _, group in catalog.SECTIONS for k in group]
        self.assertEqual(sorted(kinds), sorted({p['kind'] for p in catalog.PRODUCTS.values()}))
        self.assertContains(self.client.get('/store/?lang=es'), 'class="card"', count=len(catalog.PRODUCTS))

    def test_glass_ships_for_more_when_printful_is_down(self):
        tee, pint = catalog.PRODUCTS['tee-first-es']['variants']['M'], catalog.PRODUCTS['pint-first-es']['variants']['16 oz']
        self.assertEqual(printful.fallback_rate('MX', [(tee, 1)]), D('12.56'))
        self.assertGreater(printful.fallback_rate('MX', [(pint, 1)]), D('16.59'))

    def test_mexico_pays_round_pesos(self):
        tee = catalog.PRODUCTS['tee-laugh-yellow']
        self.assertEqual((catalog.price_cents(tee, 'M'), catalog.price_cents(tee, '2XL'), catalog.price_cents(tee, 'M', 'MX')),
                         (2900, 3100, 54000))


class RegionalShirtTests(TestCase):
    # Pesos Printful bills for one Gildan 64000: [shirt, shipping, tax] by country and kind, asked of it on 2026-12-31.
    BILLED = json.loads((Path(__file__).parent / 'tee_costs.json').read_text())
    TEES = [p for p in catalog.PRODUCTS.values() if p['kind'] == 'tee']

    def test_leaves_money_in_every_country_measured(self):
        self.assertGreater(len(self.BILLED), 20)
        for country, kinds in self.BILLED.items():
            if country == 'US':
                continue
            for slug, kind in (('tee-loteria', 'front'), ('tee-laugh-black', 'both'), ('tee-laugh-yellow', 'yel-both'), ('tee-stitched-white', 'stitch')):
                if kind not in kinds:
                    continue
                shirt, shipping, tax = (D(str(v)) / catalog.MXN_PER_USD for v in kinds[kind])
                usd = D(catalog.price_cents(catalog.PRODUCTS[slug], 'M', country)) / 100 / (catalog.MXN_PER_USD if country == 'MX' else 1)
                left = usd - shirt - tax - ((usd + shipping) * D('0.061') + D('0.15')) * D('1.16')
                self.assertGreater(left, 4, (country, slug))

    def test_cheaper_outside_the_us_with_every_size_and_its_own_pictures(self):
        for tee in self.TEES:
            self.assertIs(catalog.local(tee, 'US'), tee)
            for country in ('MX', 'DE', 'GB', 'CA', 'AR', 'KE'):
                soft = catalog.local(tee, country)
                self.assertIs(catalog.local(soft, country), soft)
                self.assertLess(soft['price'], tee['price'])
                self.assertEqual(list(soft['variants']), list(tee['variants']))
                same = {size for size in tee['variants'] if soft['variants'][size] == tee['variants'][size]}
                self.assertEqual(same, {'XS'} if tee['colour'] == 'Yellow' else set())
            shown = [(STATIC / picture).read_bytes() for picture in catalog.pictures(soft)]
            self.assertEqual(len(set(shown)), len(shown), f'{tee["slug"]} shows one picture twice')
            for picture in catalog.pictures(soft):
                self.assertTrue((STATIC / picture).is_file() and (STATIC / catalog.small(picture)).is_file(), picture)

    def test_page_and_order_use_the_shirt_of_the_country(self):
        for country, picture, variant in (('MX', 'img/soft-tee-loteria.jpg', 504), ('US', 'img/tee-loteria.jpg', 4012)):
            html = self.client.get(f'/store/p/tee-loteria/?country={country}').content.decode()
            self.assertIn(picture, html)
            self.assertIn(f'data-shirt="{country}"', html)
            order = StoreOrder(country=country, lines=[{'product': 'tee-loteria', 'size': 'M', 'quantity': 1, 'unit_cents': 1}])
            self.assertEqual(printful.order_body(order)['items'][0]['variant_id'], variant)
            self.assertEqual(orders.shipping_items([(catalog.PRODUCTS['tee-loteria'], 'M', 1)], country), [(variant, 1)])


class PromoTests(TestCase):
    def mail(self, lang):
        from crm.mail import html_part, with_footer
        contact = type('Contact', (), {'email': 'ana@example.com', 'pk': 1, 'id': 'x'})()
        return with_footer('Hola', contact.email, lang), html_part('Hola', None, lang, contact)

    @OPEN
    def test_every_marketing_mail_links_to_the_open_store(self):
        for lang, button in (('en', 'Shop the merch'), ('es', 'Ver la tienda')):
            text, rich = self.mail(lang)
            self.assertIn(f'{settings.STORE_URL}/?lang={lang}', text)
            self.assertLess(text.index(settings.STORE_URL), text.index('-- '))
            self.assertIn(button, rich)
            self.assertIn(f'/p/tee-first-{lang}/', rich)

    def booking(self):
        from datetime import timedelta
        from django.utils import timezone
        from catalog.models import Event
        from sales.models import Order
        event = Event.objects.create(name='Show', slug='show', date=timezone.now() + timedelta(hours=3), status=Event.ACTIVE)
        return Order.objects.create(event=event, event_name='Show', customer_email='ana@example.com', locale='es',
                                    status=Order.COMPLETED)

    def everywhere(self, order):
        from sales.reminders import message_for
        from sales.services import send_order_confirmation
        send_order_confirmation(order)
        page = self.client.get(f'/orders/{order.public_view_token}/')
        self.assertEqual(page.status_code, 200)
        return mail.outbox[-1].body, message_for(order)[1], page.content.decode()

    @OPEN
    def test_a_booking_hears_about_the_store_before_and_after(self):
        for text, ref in zip(self.everywhere(self.booking()), ('booking', 'remind', 'thanks')):
            self.assertIn(f'{settings.STORE_URL}/?lang=es&ref={ref}', text.replace('&amp;', '&'))

    def test_a_booking_hears_nothing_while_the_store_is_closed(self):
        for text in self.everywhere(self.booking()):
            self.assertNotIn(settings.STORE_URL, text)

    def test_a_closed_store_is_not_advertised(self):
        text, rich = self.mail('en')
        self.assertTrue(rich)
        self.assertNotIn(settings.STORE_URL, text + rich)


class PageTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_pages_answer_in_both_languages_while_closed(self):
        for path in ('/store/', '/store/help/', '/store/cart/', *(f'/store/p/{slug}/' for slug in catalog.PRODUCTS)):
            for lang in ('en', 'es'):
                response = self.client.get(path, {'lang': lang})
                self.assertContains(response, f'<html lang="{lang}">')
                self.assertContains(response, 'content="noindex"')
        self.assertContains(self.client.get('/store/p/hat-guy/?lang=es'), 'Muy pronto')
        self.assertEqual(self.client.get('/store/p/nope/').status_code, 404)

    def test_a_closed_store_sells_nothing(self):
        with patch('store.orders.open_checkout') as checkout:
            response = self.client.post('/store/buy/', {'product': 'hat-guy', 'size': 'One size', 'country': 'US'})
        self.assertIn('error=1', response['Location'])
        checkout.assert_not_called()

    @OPEN
    def test_an_open_store_is_indexable(self):
        self.assertNotContains(self.client.get('/store/p/hat-guy/?lang=en'), 'noindex')
        self.assertContains(self.client.get('/store/sitemap.xml'), '/p/hat-guy/?lang=es')

    def test_store_host_drops_the_prefix(self):
        with override_settings(ALLOWED_HOSTS=['*']):
            page = self.client.get('/store/', {'lang': 'en'}, headers={'host': 'store.iguanacomedy.com'}).content.decode()
        self.assertIn('href="/p/hat-guy/?lang=en"', page)
        self.assertNotIn('href="/store/', page)

    def test_quote_and_cart(self):
        quote = self.client.get('/store/quote/', {'product': 'hat-guy', 'size': 'One size', 'quantity': 1, 'country': 'MX'}).json()
        self.assertEqual((quote['price'], quote['shipping']), ('640 MXN', '252 MXN'))
        for bad in ({'product': 'hat-guy', 'size': 'XL', 'country': 'US'}, {'product': 'hat-guy', 'size': 'One size', 'country': 'BR'},
                    {'product': 'hat-guy', 'size': 'One size', 'country': 'US', 'quantity': '99'}):
            self.assertEqual(self.client.get('/store/quote/', bad).status_code, 400)
        self.client.post('/store/cart/change/', {'product': 'sticker-logo', 'size': '4 in', 'quantity': 2})
        self.client.post('/store/cart/change/', {'product': 'tee-laugh-black', 'size': '2XL'})
        self.assertContains(self.client.get('/store/cart/?lang=en'), '(3)')
        both = self.client.get('/store/quote/', {'cart': 1, 'country': 'US'}).json()
        self.assertEqual((both['price'], both['shipping'], both['total']), ('43 USD', '5.35 USD', '48.35 USD'))
        self.client.post('/store/cart/change/', {'product': 'sticker-logo', 'size': '4 in', 'quantity': 0, 'set': 1})
        self.assertContains(self.client.get('/store/cart/?lang=en'), '(1)')


@OPEN
class OrderTests(TestCase):
    def setUp(self):
        cache.clear()
        rate = patch('store.printful.shipping_usd', return_value=D('12.49'))
        rate.start()
        self.addCleanup(rate.stop)
        self.stripe = patch('store.orders.stripe_client').start()
        self.addCleanup(patch.stopall)
        self.stripe().checkout.Session.create.return_value = Session()
        self.stripe().PaymentIntent.retrieve.return_value = Session({'latest_charge': {'refunded': False}})

    def bought(self):
        response = self.client.post('/store/buy/?lang=es', {'product': 'tee-laugh-yellow', 'size': 'M', 'quantity': 2, 'country': 'MX'})
        self.assertEqual(response['Location'], Session.url)
        order = StoreOrder.objects.get()
        self.stripe().checkout.Session.retrieve.return_value = paid(order)
        return order

    def test_paid_sent_shipped(self):
        order = self.bought()
        asked = self.stripe().checkout.Session.create.call_args.kwargs
        self.assertEqual((order.total_cents, order.currency), (108000 + 25000, 'mxn'))
        self.assertEqual(asked['payment_intent_data']['metadata'], {'purpose': 'store', 'order': order.token})
        self.assertEqual(asked['line_items'][0]['price_data']['unit_amount'], 54000)

        self.assertContains(self.client.get(f'/store/order/{order.token}/?lang=es'), 'recibimos tu pedido')
        orders.settle(StoreOrder.objects.get())  # the webhook arriving after the page must not mail twice
        order.refresh_from_db()
        self.assertEqual((order.status, order.city, len(mail.outbox)), ('paid', 'Playa del Carmen', 1))
        self.assertIn('Amarilla', mail.outbox[0].body)

        remote = {'id': 77, 'status': 'draft', 'costs': {'total': '48.23'}}
        with patch('store.printful.call', side_effect=[printful.PrintfulError('404 on orders'), remote,
                                                       {**remote, 'status': 'pending'}]) as call:
            self.assertTrue(orders.send_to_printful(order))
        body = call.call_args_list[1].args[2]
        self.assertEqual((body['items'][0]['variant_id'], len(body['items'][0]['files']), body['recipient']['country_code']),
                         (22288, 2, 'MX'))
        shipped = {'id': 77, 'status': 'fulfilled', 'shipments': [{'id': 5, 'tracking_number': 'GM1', 'tracking_url': 'https://t.example/GM1'}]}
        with patch('store.printful.call', return_value=shipped):
            orders.refresh(order)
            orders.refresh(order)
        self.assertEqual((StoreOrder.objects.get().status, len(mail.outbox)), ('shipped', 2))
        self.assertIn('GM1', mail.outbox[1].body)

    def test_unpaid_wrong_total_and_refunded_are_never_made(self):
        order = self.bought()
        self.stripe().checkout.Session.retrieve.return_value = paid(order, payment_status='unpaid')
        self.assertEqual(orders.settle(order).status, 'new')
        self.stripe().checkout.Session.retrieve.return_value = paid(order, amount_total=1)
        order = orders.settle(order)
        with patch('store.printful.call') as call:
            self.assertFalse(orders.send_to_printful(order))
            StoreOrder.objects.update(error='')
            order.refresh_from_db()
            self.stripe().PaymentIntent.retrieve.return_value = Session({'latest_charge': {'refunded': True}})
            self.assertFalse(orders.send_to_printful(order))
            call.assert_not_called()
        self.assertEqual(StoreOrder.objects.get().status, 'refunded')

    @override_settings(STORE_ALERT_EMAILS=['ops@example.com'])
    def test_a_stuck_order_is_reported_once_and_retried(self):
        orders.settle(self.bought())
        mail.outbox.clear()
        with patch('store.printful.call', side_effect=printful.PrintfulError('500 on orders')) as call:
            call_command('store_orders')
            call_command('store_orders')
        self.assertEqual((len(mail.outbox), call.call_count, StoreOrder.objects.get().status), (1, 2, 'paid'))

    def test_the_shared_stripe_webhook_settles_it(self):
        order = self.bought()
        event = {'type': 'payment_intent.succeeded', 'data': {'object': {'metadata': {'purpose': 'store', 'order': order.token}}}}
        with patch('api.embed_views.stripe.Webhook.construct_event', return_value=event):
            self.assertEqual(self.client.post('/api/stripe/webhook', '{}', content_type='application/json').status_code, 200)
        self.assertEqual(StoreOrder.objects.get().status, 'paid')
