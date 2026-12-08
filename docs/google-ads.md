# Google Ads

Reference for Google Ads on the site, the twin of `meta-ads.md`. Set up 2026-12-07 at Andrew's request: tracking
only, no campaigns and no spend.

| Asset | ID |
| --- | --- |
| Google Ads account (owned by hello@iguanacomedy.com, billed in MXN) | `647-214-7650` |
| Google tag | `AW-18621389344` |
| Conversion `Compra` (ticket purchase) | label `aQ0mCKXjvscdEKC0r69F` |
| Conversion `Reservar cita` (open mic or other free reservation) | label `5DdDCKjjvscdEKC0r69F` |

⚠ The account's time zone is **Mexico City (GMT-6), one hour behind Cancún**, because Google offered no Cancún
option. A day in Google's reports runs 01:00 to 01:00 Playa time, so a report for "Friday" is not our Friday.

⚠ Which label belongs to which action was given by Andrew and has NOT been checked in Goals > Conversions from
here (no API access yet). If the counts in Ads look swapped (purchases showing under Reservar cita), swap the two
defaults in `backend/iguana/settings.py`. `config.py` can also override them: `GOOGLE_ADS_ID`,
`GOOGLE_ADS_PURCHASE_LABEL`, `GOOGLE_ADS_RESERVATION_LABEL`.

## How a booking reaches Google

Unlike Meta and TikTok (server-side, `crm/meta_capi.py`, `crm/tiktok_events.py`), Google is told **from the
browser**, on the order page:

1. `src/components/GoogleTag.astro`, in `Base.astro`, loads the Google tag on every page of the site. There is no
   consent banner on the site and the Meta and TikTok pixels load unconditionally, so this does too. On an ad click
   the tag writes its click cookie (`_gcl_aw`, or the gbraid/wbraid equivalents) on iguanacomedy.com.
   `PUBLIC_GOOGLE_ADS_ID` overrides the ID; `off` disables the tag.
2. Checkout runs in the iframe on `api.iguanacomedy.com`, which cannot see that cookie. It does not need to: on
   success `k.js` sends the browser to `/orders/<token>/`, which nginx serves on **iguanacomedy.com**, the same
   origin as the landing page.
3. `backend/templates/embed/order.html` loads the same tag and, when `sales/google_ads.py::conversion` says so,
   calls `gtag('set','user_data',{email, phone_number})` (enhanced conversions, phone only when stored in E.164
   with its country code; never guessed) and then `gtag('event','conversion',...)`:
   - paid (charged online above 0): `Compra`, `value` = what was charged online, `currency`, `transaction_id` = order id;
   - free: `Reservar cita`, with `transaction_id` too so Google can de-duplicate.
4. **Once per order.** The snippet renders only while the order is COMPLETED, not released, and under 6 hours old
   (`FRESH_FOR`), so opening the tickets from the email later never counts again; the browser stores
   `gads-conv-<order id>` in localStorage so a reload does not fire it twice; and Google de-duplicates purchases on
   `transaction_id` anyway.
5. Our own end-to-end bookings (`e2e-` emails, `sales.ad_reporting.is_probe`) render nothing, as for Meta.

Click ids surviving the redirects: `k.js` collects `gclid`, `gbraid` and `wbraid` into the order's `attribution`
(beside `fbclid`/`ttclid`), so every order records which Google click it came from. The bare-domain redirects in
`src/middleware.ts` (`/` and `/es`) keep the query string (they dropped it before 2026-12-07); nginx's www and
`.mx` 301s use `$request_uri`, which keeps it too.

Tests: `api.tests.GoogleAdsConversionTests`.

## Still to come

API access (Google Ads API and the Business Profile API, so campaigns and the Maps listing can be managed from
here) is being set up by Andrew; credentials will arrive through `/upload/`. When they do, read the labels from
Goals > Conversions and confirm the table above, and keep the rule from Meta: no request path calls Google.
