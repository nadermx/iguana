"""The club's booking alert, as one summary every four hours instead of one email per booking.

One alert per booking reached about 50 a day on open mic weeks, all forwarded from hello@ to the club's Gmail
inboxes. Gmail read that stream of near-identical, mostly unopened mail as unwanted, started rate limiting our
server (`421 4.7.28 unusual rate of unsolicited mail`, 2026-12-07) and pushed the real mail forwarded to hello@
into spam with it. The owner chose a summary every four hours (2026-12-07).

Each booking is stamped `staff_notified_at` when it is reported, so it appears in exactly one digest however
often the cron runs, and a window with no bookings sends nothing. Internal mail to the club, English only.
"""

from collections import OrderedDict

from django.conf import settings
from django.core.mail import send_mail
from django.utils import formats, timezone, translation

from .models import Order


def pending():
    """Our own completed bookings the club has not been told about yet, oldest first.

    Imported promoter lists (`source` set) were never alerted and are not news to the club.
    """
    return list(Order.objects.filter(status=Order.COMPLETED, staff_notified_at__isnull=True, source='')
                .select_related('event').prefetch_related('items__ticket_type').order_by('completed_at', 'created_at'))


def _seats(order):
    return sum(i.quantity for i in order.items.all() if not (i.ticket_type and i.ticket_type.is_addon))


def _night(order):
    if not order.event:
        return order.event_name or '(no show)'
    with translation.override('en'):
        when = formats.date_format(timezone.localtime(order.event.date), 'D j M')
    return f'{order.event_name} ({when})'


def build(orders):
    """(subject, body) for these bookings, grouped by night, soonest night first."""
    from .services import _seats_reserved, format_money, order_url

    nights = OrderedDict()
    for order in sorted(orders, key=lambda o: (o.event.date if o.event else timezone.now(), o.completed_at or o.created_at)):
        nights.setdefault(_night(order), []).append(order)

    seats = sum(_seats(o) for o in orders)
    head = ', '.join(f'{name} +{sum(_seats(o) for o in group)}' for name, group in nights.items())
    subject = f'{seats} seat{"s" if seats != 1 else ""} booked in {len(orders)} booking{"s" if len(orders) != 1 else ""}: {head}'
    if len(subject) > 180:
        subject = subject[:177] + '...'

    lines = []
    for name, group in nights.items():
        event = group[0].event
        added = sum(_seats(o) for o in group)
        total = f', {_seats_reserved(event)} reserved for the night now' if event else ''
        lines += [f'{name}: +{added} seat{"s" if added != 1 else ""}{total}', '']
        for order in group:
            paid = order.total_amount_cents - order.pay_at_door_cents
            extras = [f'{i.quantity} x {i.name}' for i in order.items.all() if i.ticket_type and i.ticket_type.is_addon]
            when = timezone.localtime(order.completed_at).strftime('%H:%M') if order.completed_at else ''
            lines.append(f'  {when}  {_seats(order)} seat(s)  {order.customer_name or "(no name)"} <{order.customer_email}>'
                         f'  phone {order.customer_phone or "-"}')
            lines.append(f'         paid online: {format_money(paid, order.currency) if paid else "nothing"}'
                         + (f'  also: {", ".join(extras)}' if extras else ''))
            lines.append(f'         {order_url(order)}')
        lines.append('')
    lines.append(f'Every booking, live: {str(settings.BACKEND_URL).rstrip("/")}/reservations/')
    return subject, '\n'.join(lines)


def send_digest(dry_run=False):
    """Send one summary of everything new, stamp it, and return (bookings, sent)."""
    orders = pending()
    if not orders or not settings.NOTIFY_EMAILS:
        return len(orders), 0
    subject, body = build(orders)
    if dry_run:
        return len(orders), 0
    sent = send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, list(settings.NOTIFY_EMAILS), fail_silently=True)
    if sent:
        # Stamped only on delivery to Postfix, so a failed send is retried by the next run rather than lost.
        Order.objects.filter(id__in=[o.id for o in orders]).update(staff_notified_at=timezone.now())
    return len(orders), sent
