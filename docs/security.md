# Security incidents

What strangers have done to the site, and the guards that came out of it. CLAUDE.md keeps the rules.

## Customer data in the repo (2026-09-25)

The repo is public. A docstring naming the one
subscriber address that had bounced twice was caught on the way out on 2026-09-25 and scrubbed with
`git filter-branch` while the commits were still local. The already-published history was audited at the same
time and is clean: the only addresses in it are a public mail-test service, placeholders, and the phishing
domain.
Since then: cite a measurement without the identifier, and grep the outgoing diff and the commit messages for
`@` before pushing.

## The checkout and sign-in probe (2026-10-23)

🚨 **An outside probe worked through checkout and sign-in on 2026-10-23** (one IP, `maxxspace.com` throwaway
inboxes, `pt<run>` addresses, names like `MassAssign`/`XSS`; the same IP hit best.free and youtgo that night). It
was NOT us. It held 39 free open mic seats and stored a dict as an email; nothing was taken over. Since then every
email in passes `sales.services.clean_email`, and sign-in emails (10/IP/hour), code guesses (10 across an address's
live codes) and free bookings (4 per IP per night, 12 per day) are capped (`api.tests.ProbeHardeningTests`). The IP
is denied in ufw. If `pentest`/`pt…@` bookings appear again, they are not a test of ours.

## The quoted User-Agent bot (from 18 Nov 2026)

🚨 **A bot posting through Tor with its User-Agent wrapped in literal quotes** (from 18 Nov 2026) sent our sign-in
and newsletter mail to strangers and filled the contact and /menu/ forms. `api.middleware.DropQuotedAgentPostsMiddleware`
answers its API posts with a plain success and does nothing. A sign-in LINK works for its whole 30 minutes however
often it is opened, because mail scanners open it seconds after delivery; the code stays single use.

The 2 Dec 2026 audit found only 1 of 16 sign-in tokens had ever been used: the rest were the bot's mail to
strangers, or links a mail scanner opened before the person did, which used to spend them. Tests:
`api.tests.FanAuthTests` (`test_a_quoted_user_agent_sends_no_mail`,
`test_a_link_a_mail_scanner_opened_first_still_signs_in`, `test_a_used_code_does_not_work_twice`).
