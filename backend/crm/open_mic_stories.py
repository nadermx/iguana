"""An Instagram and Facebook story on open mic days that nobody has posted one for (owner, 2026-12-08).

The club posts its own open mic stories by hand, shot in the room, and those come first. `manage.py
post_open_mic_stories` runs at 18:00 Playa time, two hours before doors: if a story already went up on
Instagram today it does nothing; otherwise it posts one for tonight's open mic (`open-mic` tag, ACTIVE or
SOLD_OUT; DRAFT and CANCELLED get nothing) to the Page and Instagram, in the NIGHT's language.

The story copies Andrew's hand-made one of 2026-12-08: two pictures of OUR room stacked (the site's full-house
photo, and a frame of a comedian on our stage from the club's own Reel of the first Spanish night, 2026-08-28),
with plain white condensed text: Hoy / Noche de Open Mic / Puertas / Inicio de show / No cover! Never a poster
or a picture from another venue: the open mic posters were shot elsewhere (owner, 2026-12-08). Seats come from
`sales.demand`; a sold out night says AGOTADO with the walk-in line, never a number (CLAUDE.md, open mics).

Stories take no clickable link through the API, so the address is written on the image. Each platform is posted
once per night: `/var/lib/iguana/open-mic-stories.json` remembers what went up.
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

from catalog.models import Event
from crm.open_mic_ads import OPEN_MIC_TAG, _graph, _mail, refusal
from sales.demand import demand
from sales.i18n import normalize, tr
from sales.sharing import base_url

log = logging.getLogger(__name__)

PAGE_ID = '122106930026005410'          # Iguana Comedy Productions
INSTAGRAM_ID = '17841461594533193'      # @iguanacomedy
WIDTH, HEIGHT = 1080, 1920
BAND = 880                              # two pictures of the room, 1080x880 each, then a dark foot
STAGE_PHOTO = pathlib.Path(__file__).resolve().parent / 'assets' / 'story' / 'stage.jpg'
ASSETS = pathlib.Path(__file__).resolve().parent / 'assets'
FONT = ASSETS / 'NotoSans-CondensedBold.ttf'   # Andrew's stories use a plain condensed sans, white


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


def _clock(value):
    """`21:00` -> `9:00 pm`, the way Andrew writes it on his stories, in both languages."""
    try:
        hours, minutes = (int(part) for part in str(value).split(':')[:2])
    except ValueError:
        return value
    return f'{hours % 12 or 12}:{minutes:02d} {"pm" if hours >= 12 else "am"}'


def story_lines(event):
    """[(text, size, align, y)] for the story, in the night's language. align: right, center."""
    lang = normalize(event.language)
    lines = [(tr(lang, 'Tonight'), 200, 'right', 150),
             (tr(lang, 'Open Mic Night'), 112, 'center', BAND - 150)]
    if event.doors_open:
        lines.append((tr(lang, 'Doors {0}', _clock(event.doors_open)), 68, 'right', BAND + 20))
    if event.show_time:
        lines.append((tr(lang, 'Show starts {0}', _clock(event.show_time)), 68, 'right', BAND + 105))
    room = demand(event)
    if event.status == Event.SOLD_OUT or (room and room['left'] <= 0):
        lines.append((tr(lang, 'SOLD OUT'), 150, 'center', 1390))
        for index, part in enumerate(textwrap.wrap(tr(lang, 'Come when doors open: not everyone who reserves turns up.'), 40)):
            lines.append((part, 44, 'center', 1580 + index * 58))
        return lines
    if room and room['left'] <= max(1, min(10, room['capacity'] // 5)):
        lines.append((tr(lang, 'Only {0} seats left', room['left']), 72, 'center', 1290))
    lines.append((tr(lang, 'No cover!'), 150, 'center', 1390))
    lines.append(('iguanacomedy.com/open-mic', 46, 'center', 1600))
    return lines


def club_photo():
    """The full-house photo of our room the site shows (`public/media/brand-moment.webp`), from the live build."""
    for root in (pathlib.Path(settings.BASE_DIR).parent / 'dist' / 'client' / 'media',
                 pathlib.Path(settings.BASE_DIR).parent / 'public' / 'media'):
        if (root / 'brand-moment.webp').exists():
            return root / 'brand-moment.webp'
    raise FileNotFoundError('brand-moment.webp is in neither dist/client/media nor public/media')


def render(event, out_path):
    """Draw the story into `out_path` (JPEG). Raises CalledProcessError if ffmpeg refuses."""
    lines = story_lines(event)
    with tempfile.TemporaryDirectory() as tmp:
        # Each line through a file: drawtext's own escaping of ':' ',' and quotes is how text silently breaks.
        draws = []
        for index, (text, size, align, y) in enumerate(lines):
            text_file = pathlib.Path(tmp) / f'{index}.txt'
            text_file.write_text(text)
            x = 'w-text_w-70' if align == 'right' else '(w-text_w)/2'
            draws.append(f"drawtext=fontfile='{FONT}':textfile='{text_file}':expansion=none:fontsize={size}:"
                         f"fontcolor=white:shadowcolor=black@0.85:shadowx=3:shadowy=3:x={x}:y={y}")
        graph = (
            f'color=c=black:s={WIDTH}x{HEIGHT}[base];'
            f'[0:v]scale={WIDTH}:{BAND}:force_original_aspect_ratio=increase,crop={WIDTH}:{BAND},eq=brightness=-0.08[room];'
            f'[1:v]scale={WIDTH}:{BAND}:force_original_aspect_ratio=increase,crop={WIDTH}:{BAND},eq=brightness=-0.12[stage];'
            f'[base][room]overlay=0:0[a];[a][stage]overlay=0:{BAND},' + ','.join(draws) + '[out]'
        )
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(club_photo()), '-i', str(STAGE_PHOTO),
                        '-filter_complex', graph, '-map', '[out]', '-frames:v', '1', '-q:v', '3', str(out_path)],
                       check=True, timeout=120)
    return lines


def story_posted_today(now=None, ours=()):
    """True when Instagram already carries a story from today (Cancun calendar) that we did not post."""
    today = timezone.localdate(now or timezone.now())
    for story in _graph('GET', f'{INSTAGRAM_ID}/stories', fields='id,timestamp', limit=50).get('data', []):
        when = datetime.strptime(story['timestamp'], '%Y-%m-%dT%H:%M:%S%z')
        if timezone.localtime(when).date() == today and story['id'] not in ours:
            return True
    return False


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


def run(post=False, platforms=('fb', 'ig'), now=None, event=None, out=print, force=False):
    """Draw and (with post=True) publish tonight's stories. Returns the number of failures."""
    events = [event] if event else tonights_open_mics(now)
    if not events:
        out('no open mic tonight: nothing to post')
        return 0
    state, failures = load_state(), 0
    if not force:
        ours = {value for night in state.values() for value in night.values()}
        try:
            if story_posted_today(now, ours):
                out('a story already went up on Instagram today: nothing to add')
                return 0
        except Exception as exc:  # noqa: BLE001 - when we cannot tell, do not post over the club's own
            out(f'could not read today\'s Instagram stories ({exc}): posting nothing')
            return 0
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
