# Going live with real money

Payments run in one of three modes, set by `SENDOH_MESOMB_MODE` on the backend:

| Mode | Money | Who can pay |
|---|---|---|
| `disabled` | none | nobody |
| `sandbox` | MeSomb test money | MeSomb's test numbers only |
| `live` | real money | any Cameroon MTN or Orange number |

Live mode turns on contributions, person payments and payouts together.
The server refuses to start if the settings don't add up, so it never runs half live.

## The switch, on Render (backend service → Environment)

0. Sign-in must be real first: `OTP_PROVIDER` = `camoo` (with its keys), and
   remove `SENDOH_SHOW_TEST_CODES` and `SENDOH_STAGING_PUSH_OTP`. With codes
   shown or logged, anyone could sign in as an organizer and redirect a payout,
   so the server refuses to start live without this.
1. Replace the MeSomb keys with the **live** application's keys:
   `MESOMB_APPLICATION_KEY`, `MESOMB_ACCESS_KEY`, `MESOMB_SECRET_KEY`, `MESOMB_WEBHOOK_SECRET`.
2. `SENDOH_MESOMB_MODE` = `live`
3. `SENDOH_LIVE_PAYMENTS_CONFIRMED` = `1` (says: these are live keys, real money moves)
4. On staging only, for a small real-money test: `SENDOH_ALLOW_LIVE_ON_STAGING` = `1`.
   Production needs no such line.
5. Save. Render restarts. Check `/health`: `payments_mode` reads `LIVE`.

To stop real money at once: set `SENDOH_MESOMB_MODE` to `disabled` and save.

## What changes when it's live

- Every new payment is recorded as `LIVE`. Test payments stay `SANDBOX`.
- Totals, payouts and the dashboard count only live money, so test payments
  made before never count toward a live collection.
- The "test money" notices and the test-number rules disappear.
- The dashboard's "Test money" badge disappears.

## Before the first real payment

- MeSomb's written confirmation of the collection rate (3% assumed).
- The MeSomb webhook address points at this backend.
- One real 100 FCFA contribution, then a real payout, end to end. Check the
  dashboard's Transactions and MeSomb's own dashboard agree to the franc.
