"""The HTML side of marketing mail: the club's look, the logo, and the posters and faces of who is on.

Every marketing mail still carries its plain-text body as the first part, so a client that shows text only (and
every spam filter, which reads both) gets the same words. This module builds the second part, the one people see:
the logo on top, one card per show with its poster, the comics' headshots under the title, a green button, and the
footer with the unsubscribe link.

Rules this keeps, because mail clients are not browsers:
- Tables and inline styles only. Gmail drops <style> in some views and Outlook ignores most CSS, so the only
  stylesheet is a small mobile tweak that degrades to the desktop layout.
- Images are JPG/PNG from iguanacomedy.com with a width, a height:auto and alt text, so a client that blocks
  images still reads as a complete mail, and nothing is wider than the 600px column.
- The footer is added by `page()`, called from `crm.mail.send_marketing`, never by a caller, so no HTML mail can
  leave without its unsubscribe link (the same guarantee `with_footer` gives the text part).
"""

import functools
import hashlib
import html
import logging
import re
import shutil
import subprocess

from django.conf import settings

from django.template.loader import render_to_string

from sales.i18n import normalize

BRAND = '#2e7b3f'          # --color-brand, oklch(0.52 0.12 148)
BRAND_DARK = '#2b5c2a'     # --color-brand-hover
BRAND_SOFT = '#e6f0e6'     # --color-brand-soft
INK = '#121715'
LOGO_PATH = '/media/logo-hero.png'   # the black wordmark the site header uses (476x120)
CLUB_PHOTO = '/media/og-default-{lang}.jpg'

FACE_DIR = 'email-faces'
FACE_SIZE = 120

logger = logging.getLogger(__name__)

_URL = re.compile(r'(https?://[^\s<>"\']+[^\s<>"\'.,;:!?)])')


def site_base():
    from sales.sharing import base_url

    return base_url()


def absolute(path):
    """Image fields hold absolute URLs or /media/... paths; a mail needs the former."""
    if not path:
        return ''
    return path if not path.startswith('/') else f'{site_base()}{path}'


def linkify(text):
    """Plain text to safe HTML: escaped, URLs made into links, line breaks kept."""
    escaped = html.escape(text or '')
    linked = _URL.sub(lambda m: f'<a href="{m.group(1)}" style="color:{BRAND};font-weight:600;'
                                f'word-break:break-all">{m.group(1)}</a>', escaped)
    return linked.replace('\n', '<br>')


def paragraphs(text):
    """Blank-line separated text to a list of safe HTML paragraphs."""
    return [linkify(p.strip('\n')) for p in re.split(r'\n\s*\n', (text or '').strip()) if p.strip()]


@functools.lru_cache(maxsize=256)
def face_thumb(image_url):
    """A square 120px JPG of a headshot, made once with ffmpeg and kept under media/email-faces/.

    Mail clients cannot crop (Gmail drops object-fit), so a portrait photo in a round frame comes out squashed
    unless the file itself is square. Only our own /media/ files are cropped; anything else, or any failure, is
    no face at all rather than a broken one.
    """
    if not image_url or not image_url.startswith('/media/') or '..' in image_url:
        return ''
    source = settings.MEDIA_ROOT / image_url[len('/media/'):]
    if not source.is_file():
        return ''
    name = hashlib.sha1(f'{image_url}:{source.stat().st_mtime_ns}'.encode()).hexdigest()[:20] + '.jpg'
    target = settings.MEDIA_ROOT / FACE_DIR / name
    if not target.exists():
        ffmpeg = shutil.which('ffmpeg')
        if not ffmpeg:
            return ''
        target.parent.mkdir(parents=True, exist_ok=True)
        # Square, centred across, a fifth of the way down: a headshot's face sits above the middle.
        crop = ("crop='min(iw,ih)':'min(iw,ih)':'(iw-min(iw,ih))/2':'(ih-min(iw,ih))/5',"
                f"scale={FACE_SIZE}:{FACE_SIZE}")
        partial = target.with_suffix('.part.jpg')
        try:
            subprocess.run([ffmpeg, '-nostdin', '-loglevel', 'error', '-y', '-i', str(source), '-vf', crop,
                            '-frames:v', '1', '-q:v', '3', str(partial)], check=True, timeout=30,
                           capture_output=True)
            partial.rename(target)
        except (OSError, subprocess.SubprocessError):
            logger.warning('could not make an email headshot from %s', image_url, exc_info=True)
            partial.unlink(missing_ok=True)
            return ''
    return absolute(f'/media/{FACE_DIR}/{name}')


def faces(event, limit=4):
    """[{'name', 'image'}] for the comics on the bill who have a photo, headliners first."""
    # .all() so a prefetch (week_events does one) is used; sorted here so it costs no query per reader.
    entries = sorted(event.lineup.all(), key=lambda e: (not e.headliner, e.sort_order, e.id))
    people = []
    for entry in entries:
        artist = entry.artist
        image = face_thumb(artist.image_url)
        if image:
            people.append({'name': artist.stage_name or artist.name, 'image': image})
        if len(people) >= limit:
            break
    return people


def poster_for(event, lang):
    """The picture a card leads with: its own card photo, else the wide poster in the reader's language."""
    return absolute(event.card_image_url or event.poster(lang) or event.image_url or event.poster_mobile(lang))


def page(content, lang, email, preheader=''):
    """Wrap a mail's HTML in the club's frame: logo on top, footer with the unsubscribe link underneath."""
    from store import promo

    from .unsubscribe import unsubscribe_url

    lang = normalize(lang)
    return render_to_string('email/base.html', {
        'lang': lang,
        'content': content,
        'merch': promo.block(lang),
        'preheader': preheader,
        'logo': absolute(LOGO_PATH),
        'home': f'{site_base()}/{lang}/',
        'unsubscribe': unsubscribe_url(email),
        'colors': {'brand': BRAND, 'brand_dark': BRAND_DARK, 'brand_soft': BRAND_SOFT, 'ink': INK},
    })


def from_text(body, lang):
    """A hand-written newsletter (send_newsletter) in the same frame, its URLs turned into links."""
    lang = normalize(lang)
    return render_to_string('email/text.html', {
        'lang': lang, 'paragraphs': paragraphs(body), 'photo': absolute(CLUB_PHOTO.format(lang=lang)),
        'colors': {'brand': BRAND, 'ink': INK},
    })


def preheader_from(text):
    """The first sentence of the text part, for the inbox preview line."""
    first = next((p.strip() for p in (text or '').split('\n') if p.strip() and not p.strip().endswith(',')
                  and not p.strip().endswith(':')), '')
    return first[:140]


__all__ = ['absolute', 'faces', 'from_text', 'linkify', 'page', 'paragraphs', 'poster_for', 'preheader_from']
