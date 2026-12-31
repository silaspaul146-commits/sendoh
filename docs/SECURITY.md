# Security controls

What protects Sendoh today, and the switches that change it.

## Payouts

- **A new receiving number waits 24 hours.** Payouts (collection settlements and
  person payments) to a number the person has never received on before start a day
  after the change. Switching back to a number used before is instant, so the real
  owner can undo a change made with a stolen SIM.
  - `SENDOH_PAYOUT_HOLD_SECONDS` (default `86400`) changes the wait. Use a short value
    on staging only when testing.
- **Every change is announced.** A `RECEIVING_CHANGED` notification goes to the inbox
  and to every signed-in device by push.
- A receiving number changed after money was collected stops the payout for review.

## Limits

Checked before any money moves, so a refused payment never starts and nothing has to
be returned. Each refusal is written to the audit log.

| Limit | Default | Setting |
|---|---|---|
| Sent per account in 24 hours (contributions + person payments, as charged) | 500,000 FCFA | `SENDOH_DAILY_LIMIT` |
| The same, during an account's first days | 100,000 FCFA | `SENDOH_NEW_ACCOUNT_DAILY_LIMIT` |
| How many days an account counts as new | 7 | `SENDOH_NEW_ACCOUNT_DAYS` |
| New people paid in one hour before the next is paused | 5 | `SENDOH_MAX_NEW_PEOPLE_PER_HOUR` |

Accounts from before this release count as established.

Rate limits (per account): contribution attempts 20/hour, person quotes 60/hour,
money requests 20/hour and 3/day to the same person, people lookups 60/hour,
invitations 20/minute, Near2Pay wrong codes (locked after a few), sign-in and
number codes 1/minute plus daily SMS caps.

Per connection: 20 sign-in codes an hour (`SENDOH_CODES_PER_IP_HOURLY`), so one
script can't run through many numbers, burn the SMS budget and hit the
service-wide hourly ceiling that would lock everyone out. The address is the one
Render's edge saw (forged earlier hops are ignored); website visitors are told
apart only through `SENDOH_PROXY_KEY`.

Live money needs real sign-in: the server won't start live payments while codes
are logged, pushed or shown on screen, since anyone could then sign in as an
organizer and redirect a payout. The interactive API map (`/docs`) exists in
development only.

## Audit log

`audit_events` records sensitive actions: sign-ins and sign-outs, signing phones
out, sign-in and Mobile Money number changes, receiving number changes, account
deletion, every contribution, person payment and settlement started, money
requests, cash records, and every limit or pause. Each entry holds who, what, on
which record, how much and when. Never phone numbers, codes, tokens or names.

- Written in the same transaction as the action: no action without its record.
- Append-only: on PostgreSQL a trigger refuses `UPDATE` and `DELETE`.
- Read it on Render (Shell): `python -m app.core.audit_report 24` (last 24 hours),
  `... 24 LIMIT_REACHED` (one action), `... 168 @username` (one person).

## Operator dashboard

`/admin` on the website shows money moved, Sendoh's revenue, Mobile Money's
confirmed cut, money still in collections, and what needs a look.

- Opened with the private admin key: `SENDOH_ADMIN_KEY` on Render, at least
  32 random characters. Typed once per device (phone password managers can
  save it); the website keeps it in an http-only, same-site cookie for 30
  days. Lock forgets it. After 10 wrong keys in an hour, every key is refused
  until the hour ends. Rotate it by changing the Render value: every device
  is locked out at once.
- Accounts named in `SENDOH_ADMIN_USERNAMES` can also read the API when
  signed in. Everyone else gets 404, as if it did not exist.
- Every view is written to the audit log as `DASHBOARD_VIEWED`.
- It shows amounts, counts and short references only: no names, no phone numbers.
- Search engines are told not to index it.

**Alerts.** Every 5 minutes the server checks for money that may be stuck: a
contribution pending for over an hour, a payout or person payment waiting for
review, a payout sending for over an hour. Each account named in
`SENDOH_ADMIN_USERNAMES` then gets a notification and a push, at most once
every 6 hours per problem. Tapping it opens `/admin`. The alert says only how
many, never who or how much, and reads "cleared" once the problem is gone. No
admin names set means no alerts.

Alerts also fire at once for a contribution the provider's record disagrees
with (a different amount, payer or network, a changed outcome, one provider
transaction claimed twice) and for a contribution reversed after the round's
money was sent. That last flag stays until a person deals with it and runs
`python -m app.payments.review <payment id> "what was done"` in the Render
Shell. It clears the flag only, never the payment or its history, and the
audit log keeps the note.

**Money history is append-only** in PostgreSQL: the audit log, every payment
state change, the provider-reference claims and the webhooks received. The
database refuses edits and deletes on them.

**Unexpected errors** return the usual error shape with a `request_id`; the log
line carries the same ID, the route, the error's type and where it happened,
never its message.

## The app

- **No screenshots or screen recording** on sign-in codes, Mobile Money numbers,
  checkout, person payments, money requests and settlement. This also blocks
  screen-sharing scams. Test builds can allow screenshots with
  `--dart-define=ALLOW_SCREENSHOTS=true`. Never use that flag for a store build.
- **Recent apps never show balances or codes.** Android 13+ hides the preview card,
  and a cover appears on every phone when Sendoh leaves the screen.
- **Unlock to pay.** Approving a contribution, paying a person and sending a
  collection's money ask for the phone's fingerprint, face or PIN first. On by
  default (Profile › Security). A phone with no screen lock has nothing to ask.
- **Lock when away.** With "Unlock to open Sendoh" on, the app locks after two
  minutes in the background. A quick switch to Mobile Money or the camera doesn't.
- **Signed-in phones.** Profile › Security lists every phone that can open the
  account, with its name and when it was last active. Any one, or all the others,
  can be signed out: its tokens stop working and its notifications stop.
- **New sign-in alert.** Signing in on a new phone while another is signed in
  notifies the phones already signed in (inbox and push), with the new phone's name.

## The website

- Security headers on every page: a strict Content-Security-Policy (only Sendoh's own
  scripts, fonts, images and video), no embedding in other sites, HTTPS only (HSTS),
  no camera, microphone or location access.

## The code

- CI looks for committed secrets (gitleaks) and checks the backend and website for
  libraries with known vulnerabilities (pip-audit, npm audit). A finding fails the build.
- Dependabot opens weekly update pull requests for pip, npm, pub and GitHub Actions.
- Profile photos: only the JPEG, PNG and WebP decoders ever run, files are capped at
  200 KB and 4 megapixels, and each photo is re-encoded so metadata is dropped.
- Ignored advisory: `GHSA-rr9w-vmjp-9cg9` (Pillow `ImageMath` on a crafted TIFF) has no
  fix yet and doesn't reach Sendoh's code. Remove the ignore in `ci.yml` once Pillow
  ships a fix.
