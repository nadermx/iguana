"""The paid-show ad autopilot (crm/show_ads.py).

    manage.py show_ads            dry run: what it would do to each live paid-show ad set, and why
    manage.py show_ads --apply    do it (the cron, every 30 minutes)
"""

from django.core.management.base import BaseCommand

from crm.show_ads import sync


class Command(BaseCommand):
    help = 'Stop paid-show ads once sold out; raise a budget up to its cap when a show is behind pace'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Act (otherwise a dry run)')

    def handle(self, *args, **opts):
        for line in sync(apply=opts['apply']):
            self.stdout.write(line)
