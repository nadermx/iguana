"""The club's booking summary, every four hours, in place of one email per booking.

    manage.py send_booking_digest            dry run: prints what would be sent
    manage.py send_booking_digest --send     send it to NOTIFY_EMAILS and stamp the bookings

A window with no new bookings sends nothing. Detail: `sales/booking_digest.py`.
"""

from django.core.management.base import BaseCommand

from sales.booking_digest import build, pending, send_digest


class Command(BaseCommand):
    help = 'Email the club one summary of the bookings since the last one'

    def add_arguments(self, parser):
        parser.add_argument('--send', action='store_true', help='Actually deliver (otherwise it is a dry run)')

    def handle(self, *args, **opts):
        if not opts['send']:
            orders = pending()
            if not orders:
                self.stdout.write('no new bookings')
                return
            subject, body = build(orders)
            self.stdout.write(f'Subject: {subject}\n\n{body}')
            self.stdout.write(self.style.WARNING('Dry run. Pass --send to deliver.'))
            return
        count, sent = send_digest()
        self.stdout.write(f'{count} new booking(s), {"sent" if sent else "nothing sent"}')
