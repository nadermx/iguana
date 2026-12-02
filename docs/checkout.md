# Checkout notes

History behind the checkout rules in CLAUDE.md.

## No membership

🚨 **There is no membership, and nothing may offer member pricing** (owner, 2026-09-24: "we don't have member
price bullshit anymore"). The plan is inactive, the one membership row ever created is cancelled and belonged
to a departed colleague, and `0009_alter_event_members_eligible` turned `members_eligible` off on all 51
events and defaulted it off for new ones. The admin no longer shows the checkbox, because a tick that promises
member pricing is a promise the checkout cannot keep, and the checkout's "Member pricing applied" note is
gone. The price path itself stays: removing it is surgery on the checkout for no gain while nobody holds a
membership, so `api.tests.CheckoutTests` still exercises it by opting a fixture in explicitly.
`api.tests.NoMembershipTests` pins the rest. What remains live is an `isMember: false` in the bootstrap and a
code comment; neither is visible to anyone.

## The reserved height

**The checkout's reserved height is MEASURED, so re-measure it whenever the form changes** (Stripe settings, a
field, the wallet row). `EventCheckoutWidget.astro` holds the with-wallet height per breakpoint; it was left at
the Link-era 1230px for two weeks and held 450px of empty box before snapping shut. `k.js` keeps the reserve
exactly until the checkout reports settled (card form AND wallet row drawn, 4s/10s fallbacks), never on a
momentary overshoot. The event hero's photo layer is pinned to its first painted height, because it is cropped
to cover the section the checkout sits in and every height change re-cropped it into a visible zoom.
