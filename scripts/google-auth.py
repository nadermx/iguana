#!/usr/bin/env python3
"""Get the one refresh token that lets this server use Google Ads, YouTube and the Business Profile (docs/google.md).

    scripts/google-auth.py link                       # prints the consent link to show the owner
    scripts/google-auth.py finish 'http://127.0.0.1:8765/?state=...&code=...'
    scripts/google-auth.py status                     # is there a token, and does it still work

The OAuth client is a Desktop client, so Google sends the browser to http://127.0.0.1:8765/ after consent. Nothing
listens there: the page fails to load, which is expected, and the owner pastes the address from the address bar
into /chat/. `finish` checks the `state` against the link that was handed out, exchanges the code (with the PKCE
verifier kept from `link`) and writes `refresh_token` into google.json.

An operator script rather than a manage.py command because google.json lives in /home/claude/.credentials (mode
600), which the app user cannot read. Stdlib only. The client secret and the tokens are never printed.
"""

import base64
import datetime as dt
import hashlib
import json
import os
import pathlib
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request

CREDENTIALS = pathlib.Path(os.environ.get('IGUANA_GOOGLE_CREDENTIALS',
                                          '~/.credentials/google/iguanacomedy/google.json')).expanduser()
PENDING = CREDENTIALS.with_name('.google-auth-pending.json')
REDIRECT_URI = 'http://127.0.0.1:8765/'
AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
SCOPES = [
    'https://www.googleapis.com/auth/adwords',
    'https://www.googleapis.com/auth/business.manage',
    'https://www.googleapis.com/auth/youtube',
]
# A link older than this is refused: the code it leads to is single use and short lived anyway.
LINK_TTL = dt.timedelta(hours=24)


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    """Atomic and 600 from the first byte, so a token is never briefly world readable."""
    tmp = path.with_name(path.name + '.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as fh:
        json.dump(data, fh, indent=2)
        fh.write('\n')
    os.replace(tmp, path)


def consent_link(creds, state, verifier):
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    params = {
        'client_id': creds['client_id'],
        'redirect_uri': REDIRECT_URI,
        'response_type': 'code',
        'scope': ' '.join(SCOPES),
        'access_type': 'offline',
        'prompt': 'consent',           # always hand back a refresh token, even on a second consent
        'include_granted_scopes': 'true',
        'login_hint': creds.get('google_account', 'hello@iguanacomedy.com'),
        'state': state,
        'code_challenge': challenge,
        'code_challenge_method': 'S256',
    }
    return f'{AUTH_URL}?{urllib.parse.urlencode(params)}'


def parse_return(pasted):
    """The code and state from what the owner pasted: the full address, or just its query string."""
    text = pasted.strip().strip('<>"\'')
    query = urllib.parse.urlsplit(text).query if '://' in text else text.lstrip('?')
    params = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
    if params.get('error'):
        raise SystemExit(f'Google answered with an error instead of a code: {params["error"]}')
    if not params.get('code') or not params.get('state'):
        raise SystemExit('That address has no code in it. Paste the whole address from the browser bar after consent.')
    return params['code'], params['state']


def exchange(creds, code, verifier):
    body = urllib.parse.urlencode({
        'client_id': creds['client_id'], 'client_secret': creds['client_secret'], 'code': code,
        'code_verifier': verifier, 'grant_type': 'authorization_code', 'redirect_uri': REDIRECT_URI,
    }).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body), timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        detail = json.loads(exc.read() or b'{}')
        raise SystemExit(f'Google refused the code: {detail.get("error")} {detail.get("error_description", "")}')


def access_token(creds):
    body = urllib.parse.urlencode({
        'client_id': creds['client_id'], 'client_secret': creds['client_secret'],
        'refresh_token': creds['refresh_token'], 'grant_type': 'refresh_token',
    }).encode()
    with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body), timeout=30) as response:
        return json.load(response)['access_token']


def cmd_link():
    creds = load(CREDENTIALS)
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    save(PENDING, {'state': state, 'verifier': verifier, 'created': dt.datetime.now(dt.UTC).isoformat()})
    print(consent_link(creds, state, verifier))


def cmd_finish(pasted):
    creds = load(CREDENTIALS)
    if not PENDING.exists():
        raise SystemExit('No link is waiting. Run `link` first and use the address that link leads to.')
    pending = load(PENDING)
    code, state = parse_return(pasted)
    if not secrets.compare_digest(state, pending['state']):
        raise SystemExit('That address came from a different link than the latest one. Use the newest link.')
    if dt.datetime.now(dt.UTC) - dt.datetime.fromisoformat(pending['created']) > LINK_TTL:
        raise SystemExit('That link is over a day old. Run `link` again for a fresh one.')
    token = exchange(creds, code, pending['verifier'])
    if not token.get('refresh_token'):
        raise SystemExit('Google gave no refresh token (was prompt=consent dropped?). Run `link` again.')
    granted = sorted(token.get('scope', '').split())
    creds.update(refresh_token=token['refresh_token'], refresh_token_scopes=granted,
                 refresh_token_obtained=dt.datetime.now(dt.UTC).isoformat(timespec='seconds'))
    save(CREDENTIALS, creds)
    PENDING.unlink(missing_ok=True)
    missing = [s for s in SCOPES if s not in granted]
    print(f'saved a refresh token ({len(token["refresh_token"])} chars) to {CREDENTIALS}')
    print('granted: ' + ', '.join(s.rsplit('/', 1)[-1] for s in granted))
    if missing:
        print('NOT granted (a box was left unticked on the consent screen): '
              + ', '.join(s.rsplit('/', 1)[-1] for s in missing))


def cmd_status():
    creds = load(CREDENTIALS)
    if not creds.get('refresh_token'):
        print('no refresh token yet: run `link`, show the owner the link, then `finish` with what they paste')
        return
    print(f'refresh token from {creds.get("refresh_token_obtained", "?")}, scopes '
          + ', '.join(s.rsplit('/', 1)[-1] for s in creds.get('refresh_token_scopes', [])))
    try:
        token = access_token(creds)
    except urllib.error.HTTPError as exc:
        print(f'the refresh token no longer works ({exc.code}): run `link` again')
        return
    request = urllib.request.Request('https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true',
                                     headers={'Authorization': f'Bearer {token}'})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            items = json.load(response).get('items', [])
        print('youtube: ' + (', '.join(f'{i["snippet"]["title"]} ({i["id"]})' for i in items) or 'no channel'))
    except urllib.error.HTTPError as exc:
        print(f'youtube: {exc.code}')


def main(argv):
    if not argv or argv[0] not in ('link', 'finish', 'status') or (argv[0] == 'finish' and len(argv) < 2):
        raise SystemExit(__doc__)
    {'link': cmd_link, 'status': cmd_status}.get(argv[0], lambda: cmd_finish(argv[1]))()


if __name__ == '__main__':
    main(sys.argv[1:])
