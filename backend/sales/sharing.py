"""The link somebody sends a friend after reserving, and the message that goes with it.

A person who has just booked is the cheapest audience there is: they have already decided, they are about to
tell somebody anyway, and the seat they are recommending is free. This is the one moment where asking costs
nothing and the ask is easy to say yes to.

The link goes to the open mic lander pinned to the night they just booked, not to a generic page, so a friend
lands on one show with one form. It carries `ref=share` so the difference between shared traffic and bought
traffic is measurable rather than assumed.

WhatsApp first, because this is Playa del Carmen and that is where a plan between friends actually happens.
"""

from urllib.parse import quote
from zoneinfo import ZoneInfo

from django.conf import settings

from sales.i18n import normalize, tr

# Mirrors src/i18n/routes.ts, the same table crm/whats_on.py keeps. api.tests.WeeklyEmailTests holds it honest.
OPEN_MIC_PATH = {'en': '/en/open-mic/', 'es': '/es/open-mic/'}
CANCUN = ZoneInfo('America/Cancun')
EVENT_PATH = {'en': '/en/events/{slug}/', 'es': '/es/eventos/{slug}/'}
EVENTS_PATH = {'en': '/en/events/', 'es': '/es/eventos/'}


def is_open_mic(event):
    return bool(event and 'open-mic' in (event.tags or []))


def show_up_line(lang, event):
    """Why to turn up at doors (owner, 2026-11-30), the same words as the site's `showUpLine`: reservations run
    past the room because not everyone comes, so the seats go to whoever checks in first."""
    from api.templatetags.showtime import clock12

    if event and event.doors_open:
        return tr(lang, 'Be here when doors open at {0} and check in at the door. We sometimes book more people than we have seats, because not everyone comes, so seats go to whoever checks in first.',  # noqa: E501
                  clock12(event.doors_open, lang))
    return tr(lang, 'Be here when doors open and check in at the door. We sometimes book more people than we have seats, because not everyone comes, so seats go to whoever checks in first.')  # noqa: E501


def cancel_line(lang):
    """Ask an open mic booker who cannot come to cancel (owner, 2026-11-30). The day-of reminder carries the link."""
    return tr(lang, 'Plans changed? Please cancel. On the day of the show we email you a link to give your seat back, so somebody else can come in.')


def base_url():
    return (settings.SITE_URLS[0] if settings.SITE_URLS else settings.BACKEND_URL).rstrip('/')


def is_past(event):
    """Past means the night is OVER, judged by the Cancun calendar day.

    Comparing the stored timestamp against now made every show past from midnight, so the share block vanished
    on the morning of the show: the one day people are actually telling their friends about it.
    """
    from django.utils import timezone

    if not event or not event.date:
        return False
    return event.date.astimezone(CANCUN).date() < timezone.now().astimezone(CANCUN).date()


def share_url(order):
    """The page a friend should land on: this night, already chosen, nothing else to decide.

    A paid show shares its own page rather than the open mic lander, because that is where the friend can buy
    the thing being recommended. Somebody who has just spent 600 pesos on two tickets is at least as willing to
    tell people as somebody who reserved a free seat, and until now we asked only the free one.
    """
    event = order.event
    if not event or is_past(event):
        return ''
    if not is_open_mic(event):
        return f'{base_url()}{EVENT_PATH[normalize(order.locale)].format(slug=event.slug)}?ref=share' if event.slug else ''
    base = base_url()
    lang = normalize(order.locale)
    # `night` is the show's own language, `date` the exact night; the path prefix follows the SHARER's language,
    # since they are the one writing the message around it.
    night = normalize(getattr(event, 'language', '') or lang)
    day = event.date.astimezone().date().isoformat() if event.date else ''
    query = f'night={night}&ref=share' + (f'&date={day}' if day else '')
    return f'{base}{OPEN_MIC_PATH[lang]}?{query}'


def share_is_free(order):
    """Whether what they are passing on is a free seat. The copy promises different things either way."""
    return is_open_mic(order.event)


def share_message(order, lang=None):
    """What they send. Written to be sent as-is, because a message somebody has to compose does not get sent."""
    lang = normalize(lang or order.locale)
    url = share_url(order)
    if not url:
        return ''
    if is_open_mic(order.event):
        return tr(lang, 'I am going to the open mic at Iguana Comedy. Entry is free, reserve a seat here: {0}', url)
    return tr(lang, 'I am going to see {0} at Iguana Comedy. Tickets here: {1}', order.event_name, url)


def whatsapp_url(order, lang=None):
    url = share_url(order)
    return f'https://wa.me/?text={quote(share_message(order, lang))}' if url else ''


# ---------------------------------------------------------------- the paid shows offered after a booking
#
# Somebody who has just booked has shown they will come to the club for comedy. The paid shows coming up in
# the language of the night they picked are the obvious next step (owner, 2026-10-09; widened to every booking
# and every touchpoint, up to three shows, 2026-12-07, because shows are often added late and a single "next
# headliner" line hid the second one). Computed when the page or the email is built, never stored, so a show
# added after somebody booked still reaches them in the day-of reminder and the morning-after note.
#
# The `ref` says where the click came from: `om-*` from an open mic booking, `show-*` from a paid one, then the
# touchpoint (thanks = order page, email = confirmation, remind = day-of reminder, after = morning after). k.js
# saves it on any order made from that page, and /stats/ counts the clicks and the paid orders per ref.
TOUCHPOINTS = ('thanks', 'email', 'remind', 'after')
CROSS_SELL_REFS = tuple(f'{kind}-{t}' for kind in ('om', 'show') for t in TOUCHPOINTS)
OFFER_LIMIT = 3
# No year: it is always within weeks. (sales.services.DATE_FORMATS cannot be imported here, it imports this.)
SHORT_DATES = {'en': 'l j F', 'es': r'l j \d\e F'}


def paid_shows(language, limit=OFFER_LIMIT, exclude_id=None):
    """The next public, priced, not-full shows in this language, soonest first. Open mics never count."""
    from datetime import timedelta

    from django.utils import timezone

    from catalog.models import Event
    from sales.demand import demand_for

    candidates = [
        e for e in (Event.objects.filter(status=Event.ACTIVE, ticketing_type='INTERNAL',
                                         date__gte=timezone.now() - timedelta(days=1))
                    .order_by('date').prefetch_related('ticket_types')[:40])
        if e.id != exclude_id and not is_open_mic(e) and e.is_public and not is_past(e) and e.slug
        and normalize(e.language) == normalize(language)
        and any(t.price_cents and t.active and not t.is_addon and not t.pay_at_door for t in e.ticket_types.all())
    ]
    room = demand_for(candidates)
    return [e for e in candidates if room.get(e.id, {}).get('left', 1) > 0][:limit]


def next_paid_show(language):
    """The next public, priced, not-full show in this language, or None."""
    shows = paid_shows(language, limit=1)
    return shows[0] if shows else None


def paid_show_offers(order, touchpoint, limit=OFFER_LIMIT, lang=None):
    """[{'event', 'name', 'when', 'price', 'url'}, ...] to offer this booking, possibly empty.

    The shows are chosen by the language of the NIGHT they booked (what they want to laugh in), never the one
    they booked; the page and the words follow the language they booked IN. A seat given back gets nothing.
    """
    from django.utils import formats, translation

    from crm.whats_on import price_from

    event = order.event
    if not event or order.released_at or touchpoint not in TOUCHPOINTS:
        return []
    ref = f'{"om" if is_open_mic(event) else "show"}-{touchpoint}'
    lang = normalize(lang or order.locale)
    offers = []
    for show in paid_shows(getattr(event, 'language', '') or order.locale, limit, exclude_id=event.id):
        with translation.override(lang):
            when = formats.date_format(show.date.astimezone(CANCUN), SHORT_DATES[lang])
        offers.append({
            'event': show,
            'name': show.label(lang),
            'when': when,
            'price': price_from(show) or '',
            'url': f'{base_url()}{EVENT_PATH[lang].format(slug=show.slug)}?ref={ref}',
        })
    return offers


def offer_heading(order, offers, lang=None):
    """After an open mic, 'Our next headliner(s):'; after a paid show, 'Also coming up:'."""
    lang = normalize(lang or order.locale)
    if len(offers) == 1:
        return tr(lang, 'Our next headliner:') if is_open_mic(order.event) else tr(lang, 'Also coming up:')
    return tr(lang, 'Our next headliners:') if is_open_mic(order.event) else tr(lang, 'Also coming up:')


def offer_lines(order, offers, lang=None):
    """The plain-text block the emails carry: a heading, then one line and one link per show."""
    if not offers:
        return []
    lang = normalize(lang or order.locale)
    lines = ['', offer_heading(order, offers, lang)]
    for o in offers:
        lines.append(f'{o["name"]}, {o["when"]}' + (' · ' + tr(lang, 'Tickets {0}', o['price']) if o['price'] else ''))
        lines.append(o['url'])
    return lines


# ---------------------------------------------------------------- the open mic, offered after a PAID booking
#
# The other direction (owner, 2026-12-13): somebody who has just paid for a headliner has shown they will come
# out for comedy, and most of them have never heard that there is a free night every week. The order page, the
# confirmation and the day-of reminder name the next open mic (the morning-after note already points there).
# Refs are `mic-` + touchpoint; /stats/ counts the clicks and the open mic reservations they made.
MIC_TOUCHPOINTS = ('thanks', 'email', 'remind')
MIC_REFS = tuple(f'mic-{t}' for t in MIC_TOUCHPOINTS)


def next_open_mic(language):
    """The next public open mic with room, in this language when there is one coming, else the soonest."""
    from datetime import timedelta

    from django.utils import timezone

    from catalog.models import Event
    from sales.demand import demand_for

    # Tags are a JSONField, filtered in Python: `tags__contains` is Postgres-only and every test runs on SQLite.
    mics = [e for e in Event.objects.filter(status=Event.ACTIVE, date__gte=timezone.now() - timedelta(days=1))
            .order_by('date')[:60] if is_open_mic(e) and e.is_public and not is_past(e)]
    room = demand_for(mics)
    mics = [e for e in mics if room.get(e.id, {}).get('left', 1) > 0]
    same = [e for e in mics if normalize(e.language) == normalize(language)]
    return (same or mics or [None])[0]


def open_mic_offer(order, touchpoint, lang=None):
    """{'text', 'url', 'event'} naming the next open mic, for a paid booking only; None otherwise."""
    from django.utils import formats, translation

    from api.templatetags.showtime import clock12

    event = order.event
    if not event or is_open_mic(event) or order.released_at or touchpoint not in MIC_TOUCHPOINTS:
        return None
    mic = next_open_mic(getattr(event, 'language', '') or order.locale)
    if not mic:
        return None
    lang = normalize(lang or order.locale)
    night = normalize(mic.language or lang)
    local = mic.date.astimezone(CANCUN)
    with translation.override(lang):
        when = formats.date_format(local, SHORT_DATES[lang])
    # One whole sentence per case, so the Spanish is a sentence and not fragments around a slot.
    if mic.doors_open:
        doors = clock12(mic.doors_open, lang)
        text = (tr(lang, 'We also run a free open mic every week. The next one in Spanish is {0}, doors at {1}.', when, doors)
                if night == 'es' else
                tr(lang, 'We also run a free open mic every week. The next one in English is {0}, doors at {1}.', when, doors))
    else:
        text = (tr(lang, 'We also run a free open mic every week. The next one in Spanish is {0}.', when)
                if night == 'es' else
                tr(lang, 'We also run a free open mic every week. The next one in English is {0}.', when))
    if text.endswith('..'):  # the Spanish clock ends in "p. m." and the sentence brings its own full stop
        text = text[:-1]
    url = f'{base_url()}{OPEN_MIC_PATH[lang]}?night={night}&date={local.date().isoformat()}&ref=mic-{touchpoint}'
    return {'text': text, 'url': url, 'event': mic}


def open_mic_lines(order, touchpoint, lang=None):
    """The plain-text block for the emails: the sentence, the ask, the link."""
    offer = open_mic_offer(order, touchpoint, lang)
    if not offer:
        return []
    lang = normalize(lang or order.locale)
    return ['', offer['text'], tr(lang, 'Reserve a free seat: {0}', offer['url'])]


def tonight_has_room(order):
    """Whether a friend could still get in: no invite for a full night."""
    from sales.demand import demand_for

    if not order.event:
        return False
    return demand_for([order.event]).get(order.event.id, {}).get('left', 1) > 0
