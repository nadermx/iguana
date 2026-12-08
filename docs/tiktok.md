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
