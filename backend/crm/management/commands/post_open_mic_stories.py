"""Post tonight's open mic story to Facebook and Instagram (crm/open_mic_stories.py). Dry run without --post."""

from django.core.management.base import BaseCommand

from catalog.models import Event
from crm.open_mic_stories import run


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument('--post', action='store_true', help='publish (without it: draw the image and report)')
        parser.add_argument('--to', default='fb,ig', help='fb, ig or fb,ig (default both)')
        parser.add_argument('--force', action='store_true',
                            help='post even if a story already went up on Instagram today')
        parser.add_argument('--event', help="this event instead of tonight's open mics")

    def handle(self, *args, **options):
        event = Event.objects.get(pk=options['event']) if options['event'] else None
        platforms = tuple(p.strip() for p in options['to'].split(',') if p.strip() in ('fb', 'ig'))
        failures = run(post=options['post'], platforms=platforms, event=event, out=self.stdout.write,
                       force=options['force'])
        if failures:
            raise SystemExit(1)
