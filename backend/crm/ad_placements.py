"""Keep every Meta ad set that can spend on Facebook and Instagram only.

Why (2026-11-30): the open mic reservation ad sets were on automatic placements and optimised on
InitiateCheckout. From 22 Nov Meta moved 86% of their spend into Audience Network (95% on the 30th), whose in-app
and rewarded-video taps fire InitiateCheckout cheaply and almost never book: English spent 3,827 MXN there in two
weeks for 2 purchases against 36 from about 2,700 on Facebook and Instagram, and the weekly seats fell from about
70 to 41 and 28. The Zach McGovern show had found the same on 19 Nov. The builders now set the placements, but an
ad set made or edited in Ads Manager can still come back on automatic, so the server checks every ten minutes
(owner: "have the server itself cron/check/update that change").

What it does: reads the account's ad sets once, and for every one that can deliver (not paused, schedule not
ended) whose placements include anything but Facebook and Instagram, rewrites its targeting with
`publisher_platforms: ['facebook', 'instagram']`, keeping everything else (geo, ages, interests, and any
Facebook/Instagram positions already chosen). Targeting stays editable after an ad set is published, unlike its
optimisation event. Each fix and each refusal mails NOTIFY_EMAILS once (state in a small file); the cron's log
is `journalctl -t iguana-ad-placements`.
"""

import json
import logging
import pathlib
import urllib.error
from datetime import datetime

from django.conf import settings
from django.utils import timezone

from crm.open_mic_ads import ADS_MANAGER, _graph, _mail, refusal

log = logging.getLogger(__name__)

ALLOWED = ['facebook', 'instagram']
# Position keys that belong to a platform we drop. Meta refuses a targeting that names positions for a platform
# that is not in publisher_platforms.
DROPPED_POSITIONS = ('audience_network_positions', 'messenger_positions', 'threads_positions')
CAN_SPEND = {'ACTIVE', 'IN_PROCESS', 'WITH_ISSUES', 'PENDING_REVIEW', 'PREAPPROVED', 'PENDING_BILLING_INFO'}


def _state_path():
    return pathlib.Path(getattr(settings, 'AD_PLACEMENTS_STATE', '/var/lib/iguana/ad-placements-alert.json'))


def needs_fix(targeting):
    platforms = (targeting or {}).get('publisher_platforms')
    # No publisher_platforms at all means automatic placements, Audience Network included.
    return not platforms or not set(platforms) <= set(ALLOWED)


def fixed_targeting(targeting):
    spec = dict(targeting or {})
    spec['publisher_platforms'] = list(ALLOWED)
    spec.setdefault('device_platforms', ['mobile', 'desktop'])
    for key in DROPPED_POSITIONS:
        spec.pop(key, None)
    return spec


def _adsets():
    found, after = [], None
    while True:
        params = {'fields': 'id,name,effective_status,end_time,targeting,campaign{name}', 'limit': 100}
        if after:
            params['after'] = after
        page = _graph('GET', f'{settings.META_AD_ACCOUNT}/adsets', **params)
        found += page.get('data', [])
        paging = page.get('paging') or {}
        after = paging.get('cursors', {}).get('after') if paging.get('next') else None
        if not after:
            return found


def _can_spend(adset, now):
    if adset.get('effective_status') not in CAN_SPEND:
        return False
    end = adset.get('end_time')
    if end:
        try:
            if datetime.strptime(end, '%Y-%m-%dT%H:%M:%S%z') <= now:
                return False
        except ValueError:
            pass
    return True


def enforce(apply=False, now=None):
    """Fix the placements of every ad set that can spend. Returns one line per ad set touched, for the log."""
    if not settings.META_ADS_TOKEN:
        return ['no META_ADS_TOKEN, nothing done']
    now = now or timezone.now()
    try:
        state = json.loads(_state_path().read_text())
    except (OSError, ValueError):
        state = {}
    lines, changed = [], False
    for adset in _adsets():
        if not _can_spend(adset, now) or not needs_fix(adset.get('targeting')):
            continue
        was = '+'.join((adset.get('targeting') or {}).get('publisher_platforms') or ['automatic'])
        label = f'{adset["id"]} {(adset.get("campaign") or {}).get("name", "?")} / {adset["name"]}'
        if not apply:
            lines.append(f'would fix {label}: {was} -> facebook+instagram (dry run)')
            continue
        try:
            _graph('POST', adset['id'], targeting=json.dumps(fixed_targeting(adset.get('targeting'))))
        except urllib.error.HTTPError as exc:
            why = refusal(exc)
            log.error('Meta refused the placement fix on %s: %s', label, why)
            lines.append(f'REFUSED {label}: {why}')
            if state.get(adset['id']) != why and _mail(
                    f'Meta ads: could not take "{adset["name"]}" off Audience Network',
                    f'The ad set "{adset["name"]}" is on {was} placements and Meta refused to limit it to '
                    f'Facebook and Instagram.\n\nMeta says: {why}\n\nAudience Network has spent ad money here for '
                    f'almost no bookings, so please set Placements to Facebook and Instagram by hand:\n'
                    f'{ADS_MANAGER}\n\nIguana Comedy'):
                state[adset['id']] = why
                changed = True
            continue
        log.warning('ad set %s was on %s placements, limited to facebook+instagram', label, was)
        lines.append(f'fixed {label}: {was} -> facebook+instagram')
        _mail(f'Meta ads: "{adset["name"]}" taken off Audience Network',
              f'The ad set "{adset["name"]}" was running on {was} placements, which lets Audience Network take the '
              f'budget for almost no bookings. The server limited it to Facebook and Instagram at '
              f'{timezone.localtime(now):%a %d %b %H:%M} (Playa time). Nothing else was changed.\n\n'
              f'{ADS_MANAGER}\n\nIguana Comedy')
        if state.pop(adset['id'], None) is not None:
            changed = True
    if changed:
        try:
            _state_path().write_text(json.dumps(state))
        except OSError:
            log.exception('could not save the ad placements state')
    return lines or ['every ad set that can spend is on facebook+instagram']
