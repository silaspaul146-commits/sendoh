# Setting up production

A step-by-step guide to the real Sendoh server, kept apart from staging.
Staging stays as it is for testing; production holds real people and real money.

Do the steps in order. Each one ends with a check. Never paste a key or password
into chat, a document or the repository: they go only into the Render, Vercel
or Neon screens.

## What it costs (December 2026)

| What | Plan | About |
|---|---|---|
| Server (Render) | Starter, always on | $7 a month |
| Database (Neon) | Launch, 7-day restore | pay for use; a few dollars a month at launch size |
| Website (Vercel) | Hobby while testing; Pro once Sendoh earns money | $0 → $20 a month |
| SMS (Camoo) | prepaid | per code sent |
| Mobile Money (MeSomb) | per transaction | 3% on incoming, paid by the contributor |

Check render.com/pricing and neon.com/pricing for current prices before paying.

## 1. Production database (Neon)

1. In Neon, create a **new project** called `sendoh-production`. Do not reuse
   the staging project: production never touches test data.
2. Region: **Frankfurt (eu-central-1)**, the same as the Render server, so every
   request stays fast.
3. Move the project to the **Launch** plan and set the **restore window to 7 days**
   (Settings → Storage / History). That is the backup: the database can be put
   back to any minute in the last 7 days.
4. Copy the **pooled** connection string (Connection details → Pooled). Keep
   `sslmode=require` at the end.

Check: the project shows Launch, Frankfurt, a 7-day window.

## 2. Production server (Render)

1. Render → **New → Web Service** → the Sendoh repository.
2. Fill in:

| Field | Value |
|---|---|
| Name | `sendoh-api` |
| Region | Frankfurt |
| Branch | `main` |
| Root Directory | `services/backend` |
| Build Command | `pip install -r requirements.lock` |
| Start Command | `python -m alembic upgrade head && python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Instance type | **Starter** (never Free: it sleeps and payment checks stop) |
| Health Check Path | `/health` |

3. Environment, in three groups:

**New values for production**

| Name | Value |
|---|---|
| `SENDOH_ENV` | `production` |
| `PYTHON_VERSION` | `3.12.14` |
| `DATABASE_URL` | the Neon production connection string from step 1 |
| `PUBLIC_WEB_URL` | the website address, e.g. `https://sendoh.vercel.app` (later your own domain) |
| `CORS_ORIGINS` | the same website address |
| `ALLOWED_HOSTS` | the server's own host, e.g. `sendoh-api.onrender.com` |
| `OTP_PROVIDER` | `camoo` |

**Copy from staging** (same values)

`SENDOH_SMS_API_KEY`, `SENDOH_SMS_API_SECRET`, `SENDOH_SMS_SENDER`,
`FIREBASE_SERVICE_ACCOUNT_JSON`, `SENDOH_PUSH_ENABLED`,
`SENDOH_ADMIN_KEY`, `SENDOH_ADMIN_USERNAMES`, `SENDOH_PROXY_KEY`.

**Never set on production.** These are for testing only; the server refuses to
take live money with some of them:

`ALLOW_STAGING_LOG_OTP`, `SENDOH_SHOW_TEST_CODES`, `SENDOH_STAGING_PUSH_OTP`,
`SENDOH_ALLOW_LIVE_ON_STAGING`, `SENDOH_TEST_PAYMENTS`, `MESOMB_SANDBOX_CONFIRMED`,
`MESOMB_TEST_PHONES`, `SENDOH_SANDBOX_PERSON_PAYMENTS`,
`SENDOH_SANDBOX_PERSON_FEE_POLICY`, `SENDOH_SANDBOX_DIAGNOSTIC_TOKEN`.

4. Leave payments off for now: `SENDOH_MESOMB_MODE` = `disabled`.
5. Create the service. The first start builds the empty database by itself.

Check: open `https://sendoh-api.onrender.com/health`. It shows `status: ok`,
`stage: production`, `otp_provider: camoo`, `push_configured: true` and
`payments_mode: OFF`. If it doesn't start, the Render log names the
setting that is missing; the server refuses to start half set up.

## 3. Sign-in on production

1. Build an APK pointed at the production server (ask Claude: "build a production APK").
2. Sign in with your own number. The code must arrive **by SMS**, not on screen.
3. Sign in once with an MTN number and once with an Orange number.

Check: both codes arrived within a minute.

## 4. Live payments

Follow `GOING_LIVE.md` on the **production** service. In short:
1. The MeSomb **live** keys: `MESOMB_APPLICATION_KEY`, `MESOMB_ACCESS_KEY`,
   `MESOMB_SECRET_KEY`, `MESOMB_WEBHOOK_SECRET`.
2. `SENDOH_MESOMB_MODE` = `live` and `SENDOH_LIVE_PAYMENTS_CONFIRMED` = `1`.
3. In the MeSomb dashboard, set the webhook address to
   `https://sendoh-api.onrender.com/webhooks/mesomb`.

Check: `/health` shows `payments_mode: LIVE`.

## 5. The website

When production is ready for people, point the website at it. In Vercel →
the Sendoh project → Settings → Environment Variables:

| Name | Value |
|---|---|
| `API_INTERNAL_URL` | `https://sendoh-api.onrender.com` |
| `SENDOH_PROXY_KEY` | unchanged (same as on the server) |

Redeploy. From then on, every shared link opens production.

Check: open a collection link from the production app in a phone browser.

## 6. The first real money

1. Create a collection in the production app.
2. Contribute **100 FCFA** from a second phone.
3. Close it and send the payout.
4. The Sendoh dashboard and the MeSomb dashboard must agree to the franc.

Only then invite real people.

## 7. Try a restore once (before launch)

A backup you have never restored is a guess. Once, before launch:
1. In Neon → `sendoh-production` → Restore, create a **branch** from one hour ago
   (a copy, not a replacement).
2. Open its tables and check your test collection is there.
3. Delete the branch.

Check: you saw your data in the copy. Write down the date you did it.

## If something goes wrong

- **Stop real money at once:** Render → `sendoh-api` → Environment →
  `SENDOH_MESOMB_MODE` = `disabled` → Save. Nothing else stops; people can
  still sign in and see their collections.
- **Bad data or a mistake in the database:** Neon → Restore to a minute before
  the problem, as a branch first, then make it the main branch.
- **Server down:** Render → Events and Logs. Every error has a `request_id`
  that matches what the person saw.
