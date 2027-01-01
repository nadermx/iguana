# store.iguanacomedy.com (built 2026-12-30)

Shirts, hats, beer glasses, mugs and stickers, made to order by **Printful** and paid on **Stripe Checkout**, the same way as Yout's store
(`~/yout/docs/STORE.md`). App: `backend/store/`. Everything sold is in `backend/store/catalog.py`: prices, Printful
variants, print files. English and Spanish.

## State

**Open since 2026-12-31** (owner). Printful has the club's card (`~/.credentials/cards/iguanacomedy/`) and charges it for every
order. The switch is the token file `~/.credentials/printful/iguanacomedy/api_token`: take it away and deploy, and the store
closes ("opening soon", `noindex`, no merch in the emails). No sample has been ordered yet.

🚨 Do not put Yout's token there: every order would be charged to Yout LLC and could ship under Yout's name.

## How an order moves (`StoreOrder.status`)

`new` (Stripe page opened), `paid`, `sent` (at Printful), `shipped`; `refunded` when Stripe gave it all back.

- `orders.settle` marks it paid. The return page, the Stripe webhook the tickets already use (`payment_intent.succeeded` with
  `metadata.purpose = store`) and the cron all call it; repeating it is safe.
- Cron `store_orders`, every 10 minutes (`journalctl -t iguana-store`): settles lost webhooks, sends paid orders to Printful,
  picks up tracking. Printful is asked by `external_id` first, so a retry never makes a second item.
- An order with an error is mailed once to `STORE_ALERT_EMAILS` and retried every run. A total that differs from ours
  is never sent to Printful by itself.
- A payment refunded before it was sent is not made. After that, cancel it at Printful too while it is still pending there.
- Orders are in the admin under Store. They are not in `/revenue/` or `/stats/`, which count tickets.

## In the emails

`store/promo.py` puts a merch block (three pictures and a button) above the footer of every marketing mail, so the weekly
newsletter, a hand-written one and the morning-after note all carry it, a line in the booking confirmation and in the day-of
reminder, and a card on the order page. It appears by
itself when the store opens and never before. Links carry `ref=mail`, `booking`, `remind` or `thanks`, readable in the nginx log only.

## Prices

Costs asked of Printful on 2026-12-30 (USD): printed tee 11.92, printed back 5.95 more, stitched tee 13.41, 2.00 more per
size from 2XL; hat 18.25; stickers 2.34, 2.54, 2.74. Shipping one shirt: US 5.35, Mexico 12.49. Printful also bills US sales
tax (2.01 on a California shirt) until it holds a resale certificate, and that comes out of the margin.

| | USD | MXN |
| --- | --- | --- |
| I Guana Laugh tee, printed both sides | 29 | 580 |
| Stitched tee | 26 | 520 |
| Mic, Pocket and Logo tees, nothing on the back | 24 | 480 |
| Trucker hats: the iguana, the name on one line or two in white or green | 32 | 640 |
| Our own designs on a tee (open mic, sunset, lotería, crossing, cold-blooded, name and mic) | 24 | 480 |
| Pint glass, 16 oz (cost 15.26) | 25 | 500 |
| Mug, 11 / 15 oz (cost 6.07 / 8.11) | 15 / 18 | 300 / 360 |
| Can cooler (cost 3.49, made in the US only) | 9 | 180 |
| Stickers, 3 / 4 / 5.5 in | 5 / 6 / 7 | 100 / 120 / 140 |

Shipping one glass costs more than one shirt: Mexico 16.59 a pint, 12.49 a mug, 10.39 a cooler (USD).

Mexico is charged in pesos at a fixed 20 per dollar (`MXN_PER_USD`; the market was 19.92), everybody else in dollars. The EU, UK
and Norway pay more because Printful bills us VAT there. Brazil is left out: it needs the buyer's CPF.
`store.tests` fails if a size falls under its margin floor.

## Cheaper shirts outside the US (2026-12-31, the way Yout's store does it)

`catalog.local(product, country)` is the product as a country gets it. The US keeps the Bella + Canvas 3001; everywhere else a shirt
is the **Gildan 64000** (Printful product 12), same art and print area, made in the EU, UK, Canada, Australia, Japan or the US. What
Printful bills for one, in pesos before tax (`backend/store/tee_costs.json`; a test fails if a shirt leaves under 4 dollars):

| | 3001, front | 64000, front | Price change |
| --- | --- | --- | --- |
| Mexico, Colombia, Peru, Panama | 235 | 195 | 2 USD less (Mexico 480 to 440, 580 to 540, 520 to 480) |
| Argentina, Chile, Costa Rica, Guatemala and 110 more | 229 | 139 | 4 USD less |
| EU, Norway | 229 | 139 | 5 USD less |
| UK, Canada, Japan | 235, 235, 215 | 179, 175, 155 | 3 USD less |
| Australia, New Zealand | 315 | 239 | none: they left under 4 dollars before |

The saving goes to the buyer, so we keep about the same per shirt. There is no yellow XS, which stays a 3001. Pictures are
`img/soft-<slug>.jpg` (`scripts/store-mockups.py soft`). The product page reloads when the buyer switches to or from the US.
A new stitch design costs 130 pesos once. Mexico's own printer is next: `docs/store-mexico.md`.
Looked at and not used: Gelato (no shirt made in Mexico), Printify (its sign-up needs a person).

## Art

`scripts/store-art/` holds the club's shirt pages; `scripts/store-art.py` turns them into 300 dpi print files in
`backend/static/store/print/`. iguanacomedy.com is set from the lettering in the club's own handle. It goes on shirt BACKS
and on the I Guana Laugh sticker only (the pocket and logo ones already say Iguana Comedy): fronts, stitched shirts and hats do not carry it, and the stitched shirts have no words at all (owner,
2026-12-30).

- 🚨 The club's pages are drawn for the whole shirt (about 20 in wide), Printful's area is 12 x 16 in. Size art in inches from
  the club's shirt photos, never by fitting the page to the area: that made everything 40% too small. The larger front area
  (15 x 18 in) costs 5.95 more a shirt. A hat takes 5.9 x 2 in, no taller.
- `scripts/store-designs.py` draws the designs made for the store (owner asked for them, 2026-12-30). White or cream print
  vanishes on an empty glass, so words on a pint sit on a black plate. A can cooler loses its lower fifth to the fold.
- Changed art gets a NEW file name (`front`, then `front-2`): Printful caches a file by its address.
- The yellow page ran off the bottom of the shirt, where Printful cannot print. The iguana's legs and tail come from the same
  drawing on the white shirt, and the tail on the back rises from a line above the address.
- Thread colours are Printful's own (`threads`); at most six per design.
- Replaced a product picture? Raise the `?v=` after it in `templates/store/` (browsers keep pictures 7 days).
- `scripts/store-mockups.py [slug]` makes the product pictures with Printful's generator from the LIVE print files.
