"""Every 10 minutes: settle payments whose webhook was lost, send paid orders to Printful, pick up tracking, and mail
the club once about any order a person has to look at."""
from datetime import timedelta

import stripe
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from store import creatuplayera, orders, printful
from store.models import StoreOrder


class Command(BaseCommand):
    help = 'Send paid store orders to Printful and pick up tracking numbers'

    def handle(self, *args, **options):
        if not orders.is_open() and not StoreOrder.objects.exists():
            return
        now = timezone.now()
        for order in StoreOrder.objects.filter(status=StoreOrder.NEW, created_at__gte=now - timedelta(days=2),
                                               created_at__lte=now - timedelta(minutes=10)):
            try:
                orders.settle(order)
            except stripe.StripeError as exc:
                self.stderr.write(f'stripe {order.number}: {exc}')
        sent = sum(orders.send_to_printful(order) for order in StoreOrder.objects.filter(status=StoreOrder.PAID))
        for order in StoreOrder.objects.filter(status=StoreOrder.SENT):
            try:
                orders.refresh(order)
            except (printful.PrintfulError, creatuplayera.CtpError) as exc:
                self.stderr.write(f'tracking {order.number}: {exc}')
        stuck = list(StoreOrder.objects.filter(alerted=False, status__in=(StoreOrder.PAID, StoreOrder.SENT)).exclude(error=''))
        if stuck and settings.STORE_ALERT_EMAILS:
            body = '\n\n'.join(f'{o.number} ({o.get_status_display()}): {o.error}' for o in stuck)
            body += f'\n\n{settings.BACKEND_URL}/admin/store/storeorder/'
            if send_mail(f'Store: {len(stuck)} order(s) need a look', body, settings.DEFAULT_FROM_EMAIL,
                         settings.STORE_ALERT_EMAILS, fail_silently=True):
                StoreOrder.objects.filter(pk__in=[o.pk for o in stuck]).update(alerted=True)
        if sent:
            self.stdout.write(f'sent={sent}')
