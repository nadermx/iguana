# TikTok: Business Center, ad account and the Marketing API

Everything TikTok the club has, how this server will reach it, and what is pending. Written 2026-12-08 from Andrew's
setup. Conversion tracking on the site (pixel, Events API, `utm_source=tiktok`) is its own page:
`docs/tiktok-ads.md`. Same rule as Meta and Google: **no campaign and no spend without the owner asking for that
exact thing**, and no request path calls TikTok.

## Accounts and IDs (all owned by hello@iguanacomedy.com)

| What | ID |
| --- | --- |
| TikTok for Business login | `hello@iguanacomedy.com` (verification codes arrive at hello@: `sudo iguana-mail search tiktok`) |
| Business Center | "IGUANA COMEDY SA DE CV_bc_37w4ed", `7697049942782722069` |
| Ad account | "IGUANA COMEDY SA DE CV_adv", advertiser `7697050080028737556`, MXN, time zone Panama (UTC-5 all year, same as Playa) |
| Pixel | `DB8MPFRC77UAEK318EU0`, with an Events API token (`docs/tiktok-ads.md`) |
| Marketing API developer | hello@, registered as Direct Advertiser |
| API app | "Iguana Comedy Server", submitted 2026-12-07, **pending TikTok review** (usually 1 to 3 days) |
| App scopes | ad account, ads, audience, reporting, measurement, creative, pixel, automated rules, TikTok accounts, offline events, ad diagnosis, custom conversions |
| App redirect URLs | `https://iguanacomedy.com/` (both) |
| Organic profile | `@iguanacomedy`, **not linked yet**: Andrew still has to say which login it uses |

## Credentials

`/home/claude/.credentials/tiktok/iguanacomedy/` on the VPS (owner `claude`, every file mode 600), one value per
file: `ads_email`, `ads_password` (the hello@ TikTok login), `advertiser_id`, `pixel_id`, `events_api_token`; and,
once the app is approved, `app_id`, `app_secret`, `access_token`, `api_advertiser_ids`. Never print a secret or a
token, never copy them into the repo.

## Pending: the Marketing API token

1. **TikTok approves the app.** The approval mail goes to hello@. A transient timer (`iguana-tiktok-app-watch`,
   15:00 and 23:00 UTC, script `/usr/local/lib/iguana-reminders/tiktok-app-approved.sh`) searches hello@'s mail and
   emails Andrew once when it sees it; a reboot drops the timer, so also check by hand:
   `sudo iguana-mail search tiktok`.
2. Signed in as hello@ at https://business-api.tiktok.com/portal/apps, copy the app's **App ID** and **Secret** into
   `app_id` and `app_secret` in the credentials folder (Andrew can paste them into `/chat/`; the agent writes the
   files, mode 600, without echoing the secret).
3. The app's details page has the **advertiser authorization link**. Andrew opens it, approves the club's ad
   account, and lands on `https://iguanacomedy.com/?auth_code=...` (the site ignores the parameter). He pastes that
   whole address into `/chat/`.
4. `python3 scripts/tiktok-auth.py finish '<that address>'` exchanges it at `/open_api/v1.3/oauth2/access_token/`
   and saves the long-lived `access_token` (it lasts until the advertiser revokes it). It warns if the club's
   advertiser is not among the accounts the token reaches. `scripts/tiktok-auth.py status` lists them later.
   TikTok answers HTTP 200 with a non-zero `code` on refusal, so the script checks `code`.
   Tests: `scripts/tests/test_tiktok_auth.py`. The auth code expires within about an hour of the approval.

## What the API will be used for

- Spend snapshots into `/stats/` (today TikTok's cost shows "not connected"), a cron like `snapshot_ad_spend`.
- The paid-show autopilot (`crm/show_ads.py`) on TikTok as it runs on Meta.
- Campaigns for shows, only when the owner asks; ad links always carry `utm_source=tiktok`.
- The ad account had no payment method when it was made; check before planning any spend.

## Health check, 2026-12-08

What was checked, and how, so the next check can repeat it.

- **Browser.** On the live Cornfields page opened with `?ttclid=TESTCLICK123&utm_source=tiktok` (Playwright, every
  POST to analytics.tiktok.com answered locally so nothing reached TikTok), pixel `DB8MPFRC77UAEK318EU0` loaded and
  fired `LandingPageView`, `Pageview`, `ViewContent` (content id, name, value, currency) and `EngagedSession`, each
  carrying the ttclid, and set `_ttp` and `ttclid` cookies. Of the 95 orders in the 7 days before, 89 carried `_ttp`
  in `attribution` (k.js), so the browser id reaches the server. None carried a `ttclid`: no TikTok ads ran.
- **Token.** Proved without recording an event: `event/track` with `data: []` answers `40002` ("Number of events
  must be between 1 and 1000") for our token and `40105` ("Access token is incorrect or has been revoked") for a
  fake one, so TikTok accepts the token before it looks at the data. TikTok answered in 0.17 s from the VPS.
  `TIKTOK_TEST_EVENT_CODE` is not set; to send a real test event, take a code from Events Manager > the pixel >
  Test events, put it in config.py, and remove it after (while set, EVERY event goes to the test tab only).
- **Server events.** A paid order sends `CompletePayment` with `value` (what was charged online), `currency`
  (`MXN`) and `event_id` `purchase-<order id>`; checkout sends `InitiateCheckout` (`ic-<key>`) and `AddPaymentInfo`
  (`api-<order id>`). The browser pixel sends none of these, so there is no browser twin to deduplicate against:
  one sender per event, as with Meta. The event_id still makes a retried send safe.

Changed that day:
- **A free seat (open mic) is now `CompleteRegistration`** (`registration-<order id>`, no value), not a
  `CompletePayment` at 0: 90 of 95 completed orders that week were free, and a purchase-optimised TikTok ad set
  would have learned to find free-seat bookers (Meta's lesson, `docs/meta-ads.md`). Meta still gets `Purchase`
  for free seats, because the open mic ad sets optimise on it.
- **One retry** after 5 s on a timeout or a 5xx. Every failure in the logs (four timed-out handshakes or reads, one
  503) was transient; a refusal (non-zero `code`, 4xx) is not retried.
- **"accepted" is logged.** The root logger is WARNING, so the INFO line never showed; `crm.tiktok_events` and
  `crm.meta_capi` now log at INFO. Look in `/var/log/iguana/api.err.log` (gunicorn's stderr):
  `grep -c "TikTok Events API accepted" /var/log/iguana/api.err.log`.
Tests: `api.tests.TikTokEventsTests`.
