from decimal import Decimal as D
from pathlib import Path
from unittest.mock import Mock, patch

from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from . import catalog, creatuplayera, orders
from .models import StoreOrder

ON = override_settings(CTP_REF_ID='1', CTP_API_KEY='k', PRINTFUL_API_TOKEN='t', STRIPE_SECRET_KEY='sk', STRIPE_PUBLISHABLE_KEY='pk')
TEE, HAT, STITCHED, YELLOW, POCKET = (
    catalog.PRODUCTS[s] for s in ('tee-laugh-black', 'hat-guy', 'tee-stitched-black', 'tee-laugh-yellow', 'tee-pocket-black'))


@ON
class MexicoTests(TestCase):
    def setUp(self):
        cache.clear()
        for target, value in (('store.printful.shipping_usd', D('12.56')), ('store.orders.refunded', False)):
            p = patch(target, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def order(self, **changes):
        return StoreOrder.objects.create(**{
            'status': 'paid', 'supplier': 'ctp', 'country': 'MX', 'lang': 'es', 'currency': 'mxn', 'paid_at': timezone.now(),
            'email': 'ana@example.com', 'name': 'Ana Ruiz', 'phone': '+52 984 123 4567', 'city': 'Playa del Carmen',
            'state': 'Quintana Roo', 'zip_code': '77710', 'address1': 'Avenida Constituyentes entre 10 y 15 numero 106 departamento 4',
            'lines': [{'product': 'tee-laugh-black', 'size': 'M', 'quantity': 2, 'unit_cents': 54000}], **changes})

    def put(self, order, key=None, **data):
        return self.client.put(f'/store/ctp/{order.token}/{key or creatuplayera.callback_key(order)}/', data, content_type='application/json')

    def test_only_printed_shirts_to_mexico_go_there(self):
        self.assertTrue(creatuplayera.can_make([(TEE, 'M', 2)], 'MX'))
        for lines, country in (([(TEE, 'M', 1)], 'US'), ([(HAT, 'One size', 1)], 'MX'), ([(STITCHED, 'M', 1)], 'MX'),
                               ([(TEE, '4XL', 1)], 'MX'), ([(YELLOW, 'M', 1)], 'MX'), ([(TEE, 'M', 1), (POCKET, 'M', 1)], 'MX'), ([(TEE, 'M', 1), (HAT, 'One size', 1)], 'MX'), ([(TEE, 'M', 5)] * 4, 'MX')):
            self.assertFalse(creatuplayera.can_make(lines, country), (country, lines[0][0]['slug']))
        with override_settings(CTP_API_KEY=''):
            self.assertFalse(creatuplayera.can_make([(TEE, 'M', 1)], 'MX'))
            self.assertEqual(orders.priced([(TEE, 'M', 1)], 'MX')['supplier'], 'printful')

    def test_shipping_is_theirs(self):
        money = orders.priced([(TEE, 'M', 3)], 'MX')
        self.assertEqual((money['shipping'], money['supplier']), (16800, 'ctp'))
        self.assertEqual(orders.priced([(HAT, 'One size', 1)], 'MX')['supplier'], 'printful')

    def test_every_shirt_they_print_has_its_files_and_keeps_its_margin(self):
        for product in catalog.PRODUCTS.values():
            if not creatuplayera.can_make([(product, 'M', 1)], 'MX'):
                continue
            for f in product['files']:
                self.assertTrue((Path(settings.BASE_DIR) / f'static/store/print/ctp-{f["art"]}.png').is_file(), f['art'])
            price = D(catalog.price_cents(product, 'M', 'MX')) / 100
            cost = D('195.23') + D('125.28') * (len(product['files']) - 1)
            self.assertGreater(price - cost - (price * D('0.061') + 3) * D('1.16'), 120, product['slug'])

    def test_the_order_they_get(self):
        order = self.order()
        with patch('store.creatuplayera.requests.request', return_value=Mock(status_code=200, json=lambda: [{'id': 9}])) as post:
            self.assertTrue(orders.send_to_printful(order))
        body = post.call_args.kwargs['json']
        item = body['items'][0]
        self.assertEqual((item['sku'], item['quantity'], [a['name'] for a in item['attributes']]),
                         ('000-S1-6400-NEG-20M', '2', ['Frente', 'Espalda']))
        self.assertLessEqual(len(body['shipping_address_1']), 50)
        self.assertEqual(f'{body["shipping_address_1"]} {body["shipping_address_3"]}', order.address1)
        self.assertEqual(body['customer_telephone'], '9841234567')
        order.refresh_from_db()
        self.assertEqual((order.status, order.printful_id), ('sent', '9'))

    def test_a_retry_after_a_lost_answer_is_not_an_error_and_a_refusal_is(self):
        for code, status in ((8001, 'sent'), (8042, 'paid')):
            order = self.order()
            reply = Mock(status_code=400, json=lambda code=code: {'error': {'message': 'x', 'code': code}})
            with patch('store.creatuplayera.requests.request', return_value=reply):
                orders.send_to_printful(order)
            order.refresh_from_db()
            self.assertEqual((order.status, bool(order.error)), (status, status == 'paid'))

    def test_status_calls(self):
        order = self.order(status='sent')
        self.assertEqual(self.put(order, key='0' * 32, status=8).status_code, 404)
        self.put(order, status=32, status_name='Review')
        order.refresh_from_db()
        self.assertIn('32', order.error)
        for _ in range(2):
            self.assertEqual(self.put(order, status=8, shipping_tracking='EST1', shipping_tracking_url='https://t.example/EST1').status_code, 200)
        order.refresh_from_db()
        self.assertEqual((order.status, order.error, len(mail.outbox)), ('shipped', '', 1))
        self.assertIn('EST1', mail.outbox[0].body)

    def test_the_cron_finds_a_parcel_whose_call_was_lost(self):
        order = self.order(status='sent', printful_id='9')
        reply = {'external_ref': order.number, 'status': 516, 'shipping_tracking': 'EST2'}
        with patch('store.creatuplayera.requests.request', return_value=Mock(status_code=200, json=lambda: reply)):
            call_command('store_orders')
        order.refresh_from_db()
        self.assertEqual((order.status, order.tracking[0]['number'], len(mail.outbox)), ('shipped', 'EST2', 1))
