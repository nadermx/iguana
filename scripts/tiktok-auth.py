#!/usr/bin/env python3
"""Turn the TikTok advertiser authorization into a long-lived Marketing API token (docs/tiktok.md).

    scripts/tiktok-auth.py finish 'https://iguanacomedy.com/?auth_code=...&code=...'
    scripts/tiktok-auth.py status

Once TikTok approves the "Iguana Comedy Server" app, put its App ID and Secret in
~/.credentials/tiktok/iguanacomedy/app_id and app_secret (mode 600). Andrew opens the app's advertiser
authorization link, approves, and lands on https://iguanacomedy.com/?auth_code=...; he pastes that address into
/chat/ and `finish` exchanges it for an access token saved as `access_token` beside them. The Marketing API token
does not expire unless the advertiser revokes it. Stdlib only; the secret and the token are never printed.
"""

import json
import os
import pathlib
import sys
import urllib.parse
import urllib.request

DIR = pathlib.Path(os.environ.get('IGUANA_TIKTOK_CREDENTIALS', '~/.credentials/tiktok/iguanacomedy')).expanduser()
API = 'https://business-api.tiktok.com/open_api/v1.3'


def read(name):
    path = DIR / name
    return path.read_text().strip() if path.exists() else ''


def write(name, value):
    path = DIR / name
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as fh:
        fh.write(value + '\n')


def auth_code(pasted):
    text = pasted.strip().strip('<>"\'')
    query = urllib.parse.urlsplit(text).query if '://' in text else text.lstrip('?')
    params = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
    code = params.get('auth_code') or params.get('code')
    if not code:
        raise SystemExit('That address has no auth_code in it. Paste the whole address the approval landed on.')
    return code


def post(path, body, token=''):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Access-Token'] = token
    request = urllib.request.Request(f'{API}{path}', data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def cmd_finish(pasted):
    app_id, secret = read('app_id'), read('app_secret')
    if not app_id or not secret:
        raise SystemExit(f'Put the approved app\'s App ID and Secret in {DIR}/app_id and app_secret first.')
    answer = post('/oauth2/access_token/', {'app_id': app_id, 'secret': secret, 'auth_code': auth_code(pasted)})
    # TikTok answers HTTP 200 with a non-zero code when it refuses, so the code is what counts.
    if answer.get('code') != 0:
        raise SystemExit(f'TikTok refused the code: {answer.get("code")} {answer.get("message")}')
    data = answer.get('data') or {}
    write('access_token', data['access_token'])
    write('api_advertiser_ids', ','.join(str(a) for a in data.get('advertiser_ids', [])))
    print(f'saved an access token ({len(data["access_token"])} chars) to {DIR}/access_token')
    print('advertisers it reaches: ' + (', '.join(str(a) for a in data.get('advertiser_ids', [])) or 'none'))
    expected = read('advertiser_id')
    if expected and expected not in {str(a) for a in data.get('advertiser_ids', [])}:
        print(f'WARNING: the club\'s ad account {expected} is not among them; authorize it on the link again')


def cmd_status():
    token = read('access_token')
    if not token:
        print('no access token yet: the app is pending TikTok review, or `finish` has not been run')
        return
    query = urllib.parse.urlencode({'app_id': read('app_id'), 'secret': read('app_secret')})
    request = urllib.request.Request(f'{API}/oauth2/advertiser/get/?{query}', headers={'Access-Token': token})
    with urllib.request.urlopen(request, timeout=30) as response:
        answer = json.load(response)
    if answer.get('code') != 0:
        print(f'the token does not work: {answer.get("code")} {answer.get("message")}')
        return
    for row in (answer.get('data') or {}).get('list', []):
        print(f'{row.get("advertiser_id")}  {row.get("advertiser_name")}')


def main(argv):
    if not argv or argv[0] not in ('finish', 'status') or (argv[0] == 'finish' and len(argv) < 2):
        raise SystemExit(__doc__)
    cmd_finish(argv[1]) if argv[0] == 'finish' else cmd_status()


if __name__ == '__main__':
    main(sys.argv[1:])
