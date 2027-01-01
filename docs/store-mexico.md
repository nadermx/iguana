# Shirts to Mexico: Crea tu Playera (built 2026-12-30, off)

Printed shirts shipped inside Mexico can be made in Celaya by Crea tu Playera instead of Printful. Everything else (hats,
stitched and yellow shirts, stickers, sizes XS, 3XL and 4XL, any mixed cart, two designs on the same shirt and size, any other country) stays with Printful: one order is never
split. Code: `backend/store/creatuplayera.py`. Their guide: https://www.creatuplayera.mx/api/guias

## Why (one shirt to Mexico, MXN, 2026-12-30)

| | Printful | Crea tu Playera |
| --- | --- | --- |
| Front print | 195 | 195.23 |
| Front and back | 314 | 320.51 |
| Shipping, paid by the buyer | about 250 | 168 a parcel, up to 5 kg |
| Arrives | 1 to 4 weeks, import tax possible | 2 to 5 business days |

Both print the **Gildan 64000**, so the size chart and pictures on the page are right whoever makes it. They have it in black and
white, not yellow. The saving is the buyer's: shipping and days. Their price is for 1 to 499 orders a month, VAT included; 2XL can cost
more. They also sell the Yazbek C0200 at 169.36, yellow included, but publish no measurements for it: worth a second look if they send them.
Their dropshipping page advertises 97 for shipping, the API page says 168, which is what the code charges.

## To switch it on

1. They confirm our test orders arrived right (their rule before giving an account).
2. A person registers a card on their Stripe page. They charge it for every order.
3. Save what they send as `~/.credentials/creatuplayera/iguanacomedy/ref_id` and `api_key` (mode 600), then deploy.
   Those two files are the switch, as with Printful's token. The store also needs to be open.
4. Order one of each colour first and look at the print height and the size.

## Still wrong until fixed

- The help page says 1 to 4 weeks for Mexico and mentions import tax.

## Facts

- `scripts/store-art-mx.py` puts the Printful art on their 40 x 50 cm canvas as `ctp-*.png`. They print a file exactly as it is,
  unchecked. The drop from the collar (4 cm more on the front, 3 on the back) is our estimate: judge it on the sample.
- An order cannot be changed or cancelled by API. For a refund after it was sent, write to them at once.
- Their status calls go to `/ctp/<token>/<key>/`; the cron also asks. 32 and 256 are holds and 128 cancelled: those alert us.
- A repeated `external_ref` is refused with 8001, so a retry never prints twice.
- Test order `IGUANA-PRUEBA-1` went in with their public test credentials on 2026-12-30: accepted, id 92700452.
