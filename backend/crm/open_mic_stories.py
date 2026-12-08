"""An Instagram and Facebook story on the day of every open mic (owner, 2026-12-08).

`manage.py post_open_mic_stories` runs at noon Playa time from cron. It finds tonight's open mic (by the `open-mic`
tag, any series, ACTIVE or SOLD_OUT; a DRAFT or CANCELLED night gets nothing), draws a 1080x1920 story from that
night's own poster with ffmpeg, and posts it to the Page's story and the Instagram story in the NIGHT's language.
Nothing about the night is invented: time, doors and seats come from the event and `sales.demand`, and a sold out
night says AGOTADO with the walk-in line, never a number (CLAUDE.md, open mics).

Stories take no clickable link through the API, so the address is written on the image. Each platform is posted
once per night: `/var/lib/iguana/open-mic-stories.json` remembers what went up, so a rerun only retries what failed.
"""

import json
import logging
import pathlib
import subprocess
import tempfile
import textwrap
import time as clock
import urllib.error
from datetime import datetime, time

from django.conf import settings
from django.utils import timezone

from api.templatetags.showtime import clock12
from catalog.models import Event
from crm.open_mic_ads import OPEN_MIC_TAG, _graph, _mail, refusal
from sales.demand import demand
from sales.i18n import normalize, tr
from sales.sharing import base_url

log = logging.getLogger(__name__)

PAGE_ID = '122106930026005410'          # Iguana Comedy Productions
INSTAGRAM_ID = '17841461594533193'      # @iguanacomedy
WIDTH, HEIGHT = 1080, 1920
POSTER_WIDTH, POSTER_TOP = 900, 210     # clear of the story's own header; the text sits above the reply bar
ASSETS = pathlib.Path(__file__).resolve().parent / 'assets'
DISPLAY_FONT = ASSETS / 'bebas-neue-latin-400.woff'
TEXT_FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
YELLOW = '#FACC15'


def _state_path():
    return pathlib.Path(getattr(settings, 'OPEN_MIC_STORIES_STATE', '/var/lib/iguana/open-mic-stories.json'))


def load_state():
    try:
        return json.loads(_state_path().read_text())
    except (OSError, ValueError):
        return {}


def save_state(state):
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, indent=1))
    tmp.replace(path)


def tonights_open_mics(now=None):
    """Open mics on today's Cancun calendar day that are still a show."""
    today = timezone.localdate(now or timezone.now())
    start = timezone.make_aware(datetime.combine(today, time.min))
    end = timezone.make_aware(datetime.combine(today, time.max))
    return [event for event in Event.objects.filter(date__range=(start, end),
                                                     status__in=(Event.ACTIVE, Event.SOLD_OUT)).order_by('date')
            if OPEN_MIC_TAG in (event.tags or [])]


def _hour(value, lang):
    """`21:00` -> `9 PM` / `9 p. m.`; keeps the minutes when there are any."""
    return clock12(value, lang).replace(':00 ', ' ')


def story_lines(event):
    """[(text, font, size, colour)] top to bottom, in the night's language."""
    lang = normalize(event.language)
    show = _hour(event.show_time, lang) if event.show_time else ''
    lines = [((tr(lang, 'TONIGHT') + (f' · {show}' if show else '')).upper(), 'display', 132, 'white')]
    if event.doors_open:
        lines.append((tr(lang, 'Doors {0}', _hour(event.doors_open, lang)), 'text', 38, 'white'))
    lines.append(('Calle 6 Nte 185, Playa del Carmen', 'text', 30, '#D4D4D4'))
    room = demand(event)
    if event.status == Event.SOLD_OUT or (room and room['left'] <= 0):
        lines.append((tr(lang, 'SOLD OUT'), 'display', 96, YELLOW))
        lines += [(part, 'text', 34, 'white') for part in
                  textwrap.wrap(tr(lang, 'Come when doors open: not everyone who reserves turns up.'), 44)]
    else:
        if room and room['left'] <= max(1, min(10, room['capacity'] // 5)):
            lines.append((tr(lang, 'Only {0} seats left', room['left']).upper(), 'display', 84, YELLOW))
        lines.append((tr(lang, 'Reserve your free seat at'), 'text', 40, 'white'))
        lines.append(('iguanacomedy.com/open-mic', 'text', 48, YELLOW))
    return lines


def poster_source(event):
    """A local file or URL ffmpeg can read: the night's mobile poster in its language, else the wide one."""
    lang = normalize(event.language)
    for field in (('image_url_mobile_es', 'image_url_mobile') if lang == 'es' else ('image_url_mobile',)) + (
            ('image_url_es', 'image_url') if lang == 'es' else ('image_url',)):
        value = (getattr(event, field, '') or '').strip()
        if not value:
            continue
        if value.startswith('/media/'):
            local = pathlib.Path(settings.MEDIA_ROOT) / value[len('/media/'):]
            if local.exists():
                return str(local)
        for prefix in [u.rstrip('/') + '/media/' for u in list(settings.SITE_URLS) + [settings.BACKEND_URL]]:
            if value.startswith(prefix):
                local = pathlib.Path(settings.MEDIA_ROOT) / value[len(prefix):]
                if local.exists():
                    return str(local)
        return value
    return None


def render(event, out_path):
    """Draw the story into `out_path` (JPEG). Raises CalledProcessError if ffmpeg refuses."""
    source = poster_source(event)
    if not source:
        raise ValueError(f'event {event.id} has no poster to draw a story from')
    lines = story_lines(event)
    with tempfile.TemporaryDirectory() as tmp:
        # Each line through a file: drawtext's own escaping of ':' ',' and quotes is how text silently breaks.
        draws, y = [], POSTER_TOP + int(POSTER_WIDTH * 5 / 4) + 40
        for index, (text, font, size, colour) in enumerate(lines):
            text_file = pathlib.Path(tmp) / f'{index}.txt'
            text_file.write_text(text)
            fontfile = DISPLAY_FONT if font == 'display' else TEXT_FONT
            draws.append(f"drawtext=fontfile='{fontfile}':textfile='{text_file}':expansion=none:fontsize={size}:"
                         f"fontcolor={colour}:x=(w-text_w)/2:y={y}")
            y += int(size * (1.02 if font == 'display' else 1.35))
        graph = (
            f'[0:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},'
            f'boxblur=40:2,eq=brightness=-0.32[bg];'
            f'[0:v]scale={POSTER_WIDTH}:-2[poster];'
            f'[bg][poster]overlay=(W-w)/2:{POSTER_TOP},' + ','.join(draws) + '[out]'
        )
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', source, '-filter_complex', graph, '-map', '[out]',
                        '-frames:v', '1', '-q:v', '3', str(out_path)], check=True, timeout=120)
    return lines


def _page_token():
    return _graph('GET', PAGE_ID, fields='access_token')['access_token']


def post_facebook(image_url):
    """Page story from a public JPEG: upload unpublished, then make it a story."""
    token = _page_token()
    photo = _graph('POST', f'{PAGE_ID}/photos', url=image_url, published='false', access_token_override=token)
    story = _graph('POST', f'{PAGE_ID}/photo_stories', photo_id=photo['id'], access_token_override=token)
    return story.get('post_id') or story.get('id') or photo['id']


def post_instagram(image_url):
    container = _graph('POST', f'{INSTAGRAM_ID}/media', image_url=image_url, media_type='STORIES')['id']
    for _ in range(20):
        status = _graph('GET', container, fields='status_code').get('status_code')
        if status == 'FINISHED':
            break
        if status in ('ERROR', 'EXPIRED'):
            raise RuntimeError(f'Instagram could not process the story image ({status})')
        clock.sleep(3)
    return _graph('POST', f'{INSTAGRAM_ID}/media_publish', creation_id=container)['id']


def run(post=False, platforms=('fb', 'ig'), now=None, event=None, out=print):
    """Draw and (with post=True) publish tonight's stories. Returns the number of failures."""
    events = [event] if event else tonights_open_mics(now)
    if not events:
        out('no open mic tonight: nothing to post')
        return 0
    state, failures = load_state(), 0
    media_dir = pathlib.Path(settings.MEDIA_ROOT) / 'stories'
    media_dir.mkdir(parents=True, exist_ok=True)
    for night in events:
        lang = normalize(night.language)
        day = timezone.localtime(night.date).date()
        name = f'open-mic-{lang}-{day:%Y-%m-%d}.jpg'
        lines = render(night, media_dir / name)
        image_url = f'{base_url()}/media/stories/{name}'
        out(f'{night.name} ({day}, {lang}): {media_dir / name}')
        for text, *_ in lines:
            out(f'    {text}')
        done = state.setdefault(str(night.id), {})
        for platform in platforms:
            if done.get(platform):
                out(f'  {platform}: already posted ({done[platform]})')
                continue
            if not post:
                out(f'  {platform}: would post {image_url} (dry run; --post to publish)')
                continue
            try:
                posted = post_facebook(image_url) if platform == 'fb' else post_instagram(image_url)
            except urllib.error.HTTPError as exc:
                failures += 1
                reason = refusal(exc)
            except Exception as exc:  # noqa: BLE001 - one platform failing must not stop the other
                failures += 1
                reason = str(exc)
            else:
                done[platform] = posted
                save_state(state)
                out(f'  {platform}: posted {posted}')
                continue
            log.warning('open mic story to %s failed for event %s: %s', platform, night.id, reason)
            out(f'  {platform}: FAILED {reason}')
            _mail(f'[iguana] open mic story not posted to {"Facebook" if platform == "fb" else "Instagram"}',
                  f'Tonight\'s story for {night.name} ({day}) did not go up on {platform}: {reason}\n\n'
                  f'The image: {image_url}\nThe cron retries at the next run; post it by hand from the image if it '
                  'is close to the show.')
    return failures
