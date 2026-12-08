"""The paid-show autopilot: sell the room out, and stop paying for ads the room no longer needs.

The owner's brief (2026-12-07): automate the paid-show ad spend to sell out while saving on ad buys, across
Meta, TikTok and Google. Meta is the only platform with API access today, so this runs Meta; TikTok and Google
plug in here once their API access exists (docs/meta-ads.md, "Paid-show autopilot").

Every half hour, for each upcoming paid show with a live Meta ad set (built by scripts/meta-show-campaign.py,
matched by the show's page link inside its ads), it decides one of:

  stop     seats left <= STOP_AT_SEATS_LEFT, or the show is marked sold out: pause the ad set. Saving money is
           the whole point of this branch: every peso after the room is full buys nothing.
  raise    the show is behind pace (fewer seats sold than the share of the run already gone) AND the budget
           left will run out before the ads end at the current spend rate: raise the lifetime budget to what
           the rest of the run needs, never above the show's cap.
  hold     everything else.

What it never does: resume an ad set somebody paused (a pause is a decision; the open mic autopilot is the
opposite on purpose), lower a budget, touch an open mic campaign, or spend over the cap. The cap is
SHOW_AD_CAP_CENTS (default 2,000 MXN, what every show has run on) or SHOW_AD_CAPS[slug] in config.py.
Every action mails NOTIFY_EMAILS once. No request path calls this.

Seats are OUR count (sales.demand, promoter seats included), never Meta's purchase count.
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from catalog.models import Event
from sales.demand import demand_for

log = logging.getLogger(__name__)

GRAPH = 'https://graph.facebook.com/v21.0'
TIMEOUT = 30
OPEN_MIC_TAG = 'open-mic'
CAMPAIGN_SUFFIX = ' · boletos'      # scripts/meta-show-campaign.py: f'{SHOW["name"]} · boletos'
STOP_AT_SEATS_LEFT = 0              # pause when nothing is left to sell
DEFAULT_CAP_CENTS = 200000
# Headroom on the projected need, so a raise does not land exactly on empty again a day later.
RAISE_MARGIN = 1.15
# A raise is not worth a mail and a Meta re-pace for less than this.
MIN_RAISE_CENTS = 10000


def cap_for(event):
    caps = getattr(settings, 'SHOW_AD_CAPS', {}) or {}
    return int(caps.get(event.slug, getattr(settings, 'SHOW_AD_CAP_CENTS', DEFAULT_CAP_CENTS)))


def _graph(method, path, **params):
    params['access_token'] = settings.META_ADS_TOKEN
    data = urllib.parse.urlencode(params)
    if method == 'GET':
        req = urllib.request.Request(f'{GRAPH}/{path}?{data}')
    else:
        req = urllib.request.Request(f'{GRAPH}/{path}', data=data.encode(), method='POST')
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read())


def upcoming_paid_shows(now=None):
    now = now or timezone.now()
    events = (Event.objects.filter(status__in=(Event.ACTIVE, Event.SOLD_OUT), date__gte=now - timedelta(days=1),
                                   date__lte=now + timedelta(days=45))
              .prefetch_related('ticket_types'))
    return [e for e in events if OPEN_MIC_TAG not in (e.tags or []) and e.slug
            and any(t.price_cents and t.active and not t.is_addon for t in e.ticket_types.all())]


def live_adsets(now=None):
    """Meta ad sets in show campaigns whose schedule has not ended, with their ads' creative as text."""
    now = now or timezone.now()
    fields = ('id,name,status,effective_status,lifetime_budget,budget_remaining,start_time,end_time,'
              'campaign{name},ads.limit(20){creative{object_story_spec,asset_feed_spec,object_url,link_url}}')
    out, after = [], None
    while True:
        params = {'fields': fields, 'limit': 50}
        if after:
            params['after'] = after
        page = _graph('GET', f'{settings.META_AD_ACCOUNT}/adsets', **params)
        for adset in page.get('data', []):
            if not (adset.get('campaign') or {}).get('name', '').endswith(CAMPAIGN_SUFFIX):
                continue
            end = adset.get('end_time')
            if not end or _when(end) <= now:
                continue
            adset['creative_text'] = json.dumps(adset.get('ads', {}))
            out.append(adset)
        after = (page.get('paging') or {}).get('cursors', {}).get('after') if page.get('paging', {}).get('next') else None
        if not after:
            return out


def _when(value):
    from datetime import datetime

    return datetime.strptime(value, '%Y-%m-%dT%H:%M:%S%z')


def spent_cents(adset_id):
    rows = _graph('GET', f'{adset_id}/insights', fields='spend', date_preset='maximum').get('data', [])
    return sum(round(float(r.get('spend', 0)) * 100) for r in rows)


def decide(event, room, adset, spent, now=None):
    """('stop'|'raise'|'hold', new_budget_cents_or_None, reason). Pure, so the rules are testable."""
    now = now or timezone.now()
    left = (room or {}).get('left')
    capacity = (room or {}).get('capacity') or 0
    taken = (room or {}).get('taken') or 0
    active = adset.get('status') == 'ACTIVE'
    if not active:
        return 'hold', None, 'paused by hand or by Meta; a pause is left alone'
    if event.status == Event.SOLD_OUT or (left is not None and left <= STOP_AT_SEATS_LEFT):
        return 'stop', None, f'sold out ({taken} of {capacity}); every peso from here buys nothing'

    start, end = _when(adset['start_time']), _when(adset['end_time'])
    run, gone = (end - start).total_seconds(), (now - start).total_seconds()
    if run <= 0 or gone <= 3600:
        return 'hold', None, 'too early in the run to judge pace'
    elapsed = min(1.0, gone / run)
    sold_share = taken / capacity if capacity else 1.0
    budget = int(adset.get('lifetime_budget') or 0)
    remaining = max(0, budget - spent)
    rate = spent / gone                                   # centavos per second so far
    needed = rate * max(0.0, (end - now).total_seconds())
    if sold_share >= elapsed:
        return 'hold', None, f'on pace: {taken} of {capacity} sold with {elapsed:.0%} of the run gone'
    if remaining >= needed:
        return 'hold', None, f'behind pace ({taken} of {capacity}, {elapsed:.0%} gone) but the budget lasts the run'
    cap = cap_for(event)
    target = min(cap, int(spent + needed * RAISE_MARGIN))
    if target - budget < MIN_RAISE_CENTS:
        return 'hold', None, (f'behind pace and short of budget, but at the cap ({cap / 100:,.0f} MXN)'
                              if budget >= cap else 'behind pace; the raise needed is too small to make')
    return 'raise', target, (f'behind pace ({taken} of {capacity} sold, {elapsed:.0%} of the run gone) and the '
                             f'{remaining / 100:,.0f} MXN left runs out before the ads end')


def sync(apply=False, now=None):
    """Decide every live show and, with apply, act. Returns lines for the log."""
    now = now or timezone.now()
    if not settings.META_ADS_TOKEN:
        return ['no META_ADS_TOKEN, nothing done']
    shows = upcoming_paid_shows(now)
    rooms = demand_for(shows)
    adsets = live_adsets(now)
    lines, actions = [], []
    for event in shows:
        marks = (f'/eventos/{event.slug}/', f'/events/{event.slug}/')
        mine = [a for a in adsets if any(m in a['creative_text'] for m in marks)]
        if not mine:
            continue
        room = rooms.get(event.id)
        for adset in mine:
            spent = spent_cents(adset['id'])
            action, budget, reason = decide(event, room, adset, spent, now)
            line = f'{event.slug}: {adset["name"]}: {action} ({reason}); spent {spent / 100:,.0f} MXN'
            if action == 'raise':
                line += f', budget {int(adset["lifetime_budget"]) / 100:,.0f} -> {budget / 100:,.0f} MXN'
            if apply and action != 'hold':
                try:
                    if action == 'stop':
                        _graph('POST', adset['id'], status='PAUSED')
                    else:
                        _graph('POST', adset['id'], lifetime_budget=budget)
                    actions.append(line)
                except (urllib.error.URLError, OSError, ValueError) as exc:
                    line += f' FAILED: {exc}'
                    log.warning('show ads %s failed on %s', action, adset['id'], exc_info=True)
            lines.append(line)
    if actions:
        _mail(actions)
    return lines or ['no live paid-show ad sets']


def _mail(actions):
    recipients = list(getattr(settings, 'NOTIFY_EMAILS', []) or [])
    if not recipients:
        return
    body = '\n\n'.join(actions + ['Rules and caps: docs/meta-ads.md, "Paid-show autopilot". '
                                  'Stop it with show_ads_autopilot: false in group_vars, then deploy.'])
    send_mail(f'[iguana] paid-show ads: {len(actions)} change(s)', body, settings.DEFAULT_FROM_EMAIL, recipients,
              fail_silently=True)
