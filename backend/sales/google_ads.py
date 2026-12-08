"""The Google Ads conversion the order page fires, built from the order (docs/google-ads.md).

Unlike Meta and TikTok, Google is told about a booking from the BROWSER: the order page loads the Google tag on
iguanacomedy.com, the same origin as the ad's landing page, so the tag finds its own click cookie (`_gcl_aw`,
written there from `gclid`/`gbraid`/`wbraid`) without our help. The checkout iframe on the API host could not.

A paid order is `Compra` with its value and the order id as `transaction_id`, which Google de-duplicates on. A free
one (an open mic seat, a free show) is `Reservar cita`. The page fires it once: only while the order is fresh, and
the browser remembers the order id, so a reload or the link in the confirmation email a week later is not a
second sale.
"""

import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .ad_reporting import is_probe
from .models import Order

# Long enough for a slow redirect or a phone that drops the page and comes back; short enough that opening the
# tickets from the email days later never counts again.
FRESH_FOR = timedelta(hours=6)


def e164(value):
    """`+` and digits, or nothing. A number stored without its country code is not guessed at (a 10-digit
    Mexican and US number look identical), the same rule as the Meta and TikTok senders."""
    raw = str(value or '').strip()
    digits = re.sub(r'\D', '', raw)
    if not raw.startswith('+') or not 8 <= len(digits) <= 15:
        return ''
    return '+' + digits


def conversion(order, now=None):
    """What the order page hands to gtag, or None when there is nothing to report."""
    tag = getattr(settings, 'GOOGLE_ADS_ID', '')
    if not tag or order.status != Order.COMPLETED or order.released_at or not order.completed_at:
        return None
    if is_probe(order):
        return None  # our own end-to-end bookings are not customers, here as for Meta
    if (now or timezone.now()) - order.completed_at > FRESH_FOR:
        return None
    # What reached us online, as Meta is told (sales/ad_reporting.py): a pay-at-the-door booking is a reservation.
    charged = max(order.total_amount_cents - order.pay_at_door_cents, 0)
    paid = charged > 0
    label = settings.GOOGLE_ADS_PURCHASE_LABEL if paid else settings.GOOGLE_ADS_RESERVATION_LABEL
    if not label:
        return None
    event = {'send_to': f'{tag}/{label}', 'transaction_id': order.id}
    if paid:
        event.update(value=round(charged / 100, 2), currency=(order.currency or 'mxn').upper())
    user = {'email': (order.customer_email or '').strip().lower(), 'phone_number': e164(order.customer_phone)}
    return {'key': f'gads-conv-{order.id}', 'event': event, 'user_data': {k: v for k, v in user.items() if v}}
