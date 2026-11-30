"""Keep every Meta ad set that can spend on Facebook and Instagram only (no Audience Network).

    manage.py ad_placements            # say what it would fix
    manage.py ad_placements --apply    # fix it

Runs on a cron every ten minutes. Why, and what it leaves alone, is in crm/ad_placements.py.
"""

from django.core.management.base import BaseCommand

from crm.ad_placements import enforce


class Command(BaseCommand):
    help = 'Limit every Meta ad set that can spend to Facebook and Instagram placements'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Change the ad sets (default: dry run)')

    def handle(self, *args, **opts):
        for line in enforce(apply=opts['apply']):
            self.stdout.write(line)
