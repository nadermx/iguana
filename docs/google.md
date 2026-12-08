# Google: Ads, YouTube and the Business Profile

Everything Google the club runs, how this server reaches it, and what is still pending. Set up 2026-12-07 by
Andrew (from his Mac) and the `/chat/` agent. Conversion tracking on the site is its own page:
`docs/google-ads.md`. The goal (Andrew): every Google task doable through the `/chat/` agent, so any Claude session
can ask it.

🚨 **Nothing here creates a campaign or spends money without the owner asking for that exact thing**, the same
rule as Meta. No request path may call Google (as with Meta: cron jobs and operator scripts only).

## Accounts and IDs (all owned by hello@iguanacomedy.com)

| What | ID |
| --- | --- |
| Google account | `hello@iguanacomedy.com` (created 2026-12-07) |
| Cloud project | `iguana-comedy-api`, number `740225365002` |
| APIs enabled | Google Ads API, YouTube Data API v3, My Business Business Information, Account Management, Performance |
| OAuth consent screen | "Iguana Comedy Server", External, **in production** (refresh tokens do not lapse after 7 days) |
| OAuth client | Desktop type; id and secret in the credentials file |
| Google Ads customer | `647-214-7650` (`6472147650`), time zone Mexico City (GMT-6, one hour behind Cancún), billing set up |
| Conversion tag and labels | `AW-18621389344`, Compra `aQ0mCKXjvscdEKC0r69F`, Reservar cita `5DdDCKjjvscdEKC0r69F` (confirmed in the account) |
| Business Profile (Maps) | `17112614494772678119`; hello@ is an owner, Andrew's personal Gmail is still primary owner until he transfers it |
| YouTube channel | "Iguana Comedy", `@iguanacomedyclub`, `UC-fp2zvIVVz6tF0hPYnj89w` (`@iguanacomedy` was taken, possibly an old channel of the club's) |

## Credentials

`/home/claude/.credentials/google/iguanacomedy/google.json` on the VPS, mode 600, owned by `claude` (the `/chat/`
agent). Keys: `client_id`, `client_secret`, `cloud_project`, `cloud_project_number`, `ads_customer_id`,
`ads_conversion_tag`, `ads_label_compra`, `ads_label_reservar`, `business_profile_id`, `youtube_channel_id`,
`youtube_handle`, `google_account`, and once consent is done `refresh_token`, `refresh_token_scopes`,
`refresh_token_obtained`. Later: `ads_developer_token`, `ads_login_customer_id` (the manager account).
Never print the secret or a token, never copy the file into the repo, and keep it out of `config.py` (the app does
not need it: nothing in a request path calls Google).

## Pending, and how to finish

### 1. Refresh token (the one consent that unlocks all three APIs)

Google refused the first consent on 2026-12-07 ("No pudimos verificar tu identidad") because hello@ was hours old.
Retry from 2026-12-09. A transient systemd timer (`iguana-google-auth-reminder`, Wed 9 Dec 11:00 Cancún) emails
Andrew a reminder unless a token exists by then; a reboot drops it, so do not rely on it.

```bash
python3 scripts/google-auth.py link        # prints the consent link: give it to the owner in /chat/
python3 scripts/google-auth.py finish '<the full http://127.0.0.1:8765/?state=...&code=... address they paste>'
python3 scripts/google-auth.py status      # token present? still valid? (lists the YouTube channel it reaches)
```

- Scopes: `adwords`, `business.manage`, `youtube`; `access_type=offline`, `prompt=consent`,
  `login_hint=hello@iguanacomedy.com`, PKCE, redirect `http://127.0.0.1:8765/`.
- The owner signs in as **hello@** (not their personal Gmail), ticks every box, and lands on a page that does not
  load. That is expected: they copy the address bar into the chat.
- `finish` refuses an address from any link but the latest, or a link over 24 hours old. It names any scope left
  unticked; run `link` again for those.
- An operator script, not `manage.py`, because the credentials are the `claude` user's and the app user cannot
  read them. Tests: `scripts/tests/test_google_auth.py`.

### 2. Google Ads API access (done 2026-12-07)

- Manager account **Iguana Comedy Manager, 358-252-6660** (hello@), created 2026-12-07; the club's ads account
  `647-214-7650` is linked under it (accepted the same night). Use `ads_login_customer_id = 3582526660`.
- Google moved API access out of the Ads "API Center" and into the Cloud project: the API Center form now only
  covers app conversion tracking. Access is granted to Cloud project `iguana-comedy-api` at
  console.cloud.google.com/google/ads-apis/overview ("Niveles de acceso"). **Explorer access was granted
  automatically on 2026-12-07**: real accounts, 2,880 operations a day, plenty for the autopilot. Basic (15,000 a
  day) needs brand verification of the Cloud project first; not needed yet.
- What remains is the refresh token (step 1).

On 2026-12-07 the consent was retried from a hello@ session on the dev box and Google answered with
`reauth_rejection`, sending the browser to myaccount.google.com/signinoptions/passkeys: it wants a **passkey on
hello@** before it trusts the consent. A passkey cannot be made on the Linux box. Make it on the iPhone that has
hello@ in Gmail (Google says a new passkey can take up to 7 days to count), then run the consent again.

### 3. Business Profile API quota

Google grants 0 requests per minute to the Business Profile APIs until its access form is approved:
https://developers.google.com/my-business/content/prereqs → "request access". Submit it **as hello@** with project
number `740225365002`, company Iguana Comedy, use "manage our own single location: hours, posts, photos, reviews".
It needs a normally signing-in account (same wait as item 1). Approval is by email to hello@, usually within days.
Check: Cloud console > APIs > My Business Business Information > Quotas shows a non-zero per-minute limit.

## What each API will be used for

- **Google Ads API**: reporting spend into `/stats/` (a `snapshot_ad_spend`-style cron, never a request path),
  and campaigns only when the owner asks. Conversions already flow from the site (`docs/google-ads.md`).
- **YouTube Data API**: uploading clips to `@iguanacomedyclub` (uploads cost 1,600 quota units each out of 10,000 a
  day), titles and descriptions in both languages, and video ads through Google Ads.
- **Business Profile APIs**: hours, holiday hours, posts for upcoming shows, photos, and replying to reviews on
  the Maps listing.
