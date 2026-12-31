# Sendoh staging deployment

This repository is prepared for the following staging topology:

- Flutter Android/iOS client -> Render FastAPI service
- Vercel Next.js guest web -> Render FastAPI service
- Render FastAPI service -> Neon PostgreSQL

Current hosted staging endpoints:

- Backend: `https://sendoh.onrender.com`
- Guest web and public Sendoh page: `https://sendoh.vercel.app`

If either hostname changes, update `SendohConfig.apiBaseUrl`, Vercel's
`API_INTERNAL_URL`, Render's public URL variables, and the GitHub
`SENDOH_STAGING_API_URL` variable.

## 1. Put the repository on GitHub

Use a private repository. Never commit `.env`, provider credentials, APK signing
keys, Neon passwords, Infobip keys, or future CamPay credentials.

## 2. Create Neon PostgreSQL

Create a staging project and copy its pooled connection string. Keep the
`sslmode=require` and `channel_binding=require` query parameters. The backend
automatically selects the installed psycopg v3 SQLAlchemy driver.

## 3. Deploy the backend on Render

Create a Blueprint from the repository's `render.yaml`. Set the prompted values:

| Variable | Staging value |
| --- | --- |
| `DATABASE_URL` | Neon pooled connection string |
| `PUBLIC_WEB_URL` | `https://sendoh.vercel.app` |
| `CORS_ORIGINS` | `https://sendoh.vercel.app` |
| `ALLOWED_HOSTS` | `sendoh.onrender.com` |

The pre-deploy command applies Alembic migrations before the new service starts.
Confirm that `https://<render-host>/health` returns `status: ok`.

Staging initially uses `OTP_PROVIDER=log`. Request a code in the app, then find
the single `SENDOH_STAGING_OTP` entry in the Render service logs. This is only a
temporary bridge until Camoo SMS is switched on (section 6). Production startup refuses
this mode.

## 4. Deploy the guest web app on Vercel

Import the same GitHub repository and set **Root Directory** to
`apps/guest_web`. Add this environment variable to Preview and Production:

```text
API_INTERNAL_URL=https://sendoh.onrender.com
NEXT_PUBLIC_SITE_URL=https://sendoh.vercel.app
```

Leave `SENDOH_DESIGN_PREVIEW` unset. Redeploy after changing environment
variables. Then update `PUBLIC_WEB_URL` and `CORS_ORIGINS` on Render with the
actual Vercel URL.

## 5. Build the Android APK

The API endpoint is centralized in `apps/organizer_flutter/lib/config.dart`.
The GitHub Actions workflow builds and uploads `sendoh-android-staging` after
every successful push. Download `app-release.apk` from the workflow's Artifacts
section.

To build on Windows instead:

```powershell
cd C:\Users\IHIMBRU\Desktop\sendoh
.\scripts\build_android.ps1 -ApiUrl "https://sendoh.onrender.com"
```

The output is:

```text
apps\organizer_flutter\build\app\outputs\flutter-apk\app-release.apk
```

The generated Flutter project retains both Android and iOS platform support.
An installable iOS build requires macOS, Xcode, and an Apple signing identity.

## Local OTP versus hosted staging OTP

A local challenge and a Render challenge are stored in different places.

For a challenge requested from a locally running backend, use this from the
repository root:

```powershell
.\scripts\get_dev_otp.ps1 -ChallengeId "YOUR-CHALLENGE-ID"
```

For a challenge requested by a release APK connected to
`https://sendoh.onrender.com`, do not run `app.identity.dev_otp` locally. Open the Render
service logs and find the corresponding `SENDOH_STAGING_OTP` entry. The local
development controls are excluded from Flutter release builds.

## 6. Real SMS codes with Camoo

Codes go through Camoo (CAMOO SARL, Yaounde) on its premium route, so they arrive
from "Sendoh". One short message in French and English, never more than one SMS.
Infobip remains available as `OTP_PROVIDER=infobip` if ever needed.

1. In Camoo: create the account, get the API key and secret, request the sender
   name `Sendoh`, and top up a small amount by MTN MoMo or Orange Money.
2. In Camoo, set the delivery report address to
   `https://sendoh.onrender.com/api/v1/sms/reports/camoo?token=<SENDOH_SMS_REPORT_TOKEN>`.
3. Set these Render variables and redeploy:

```text
OTP_PROVIDER=camoo
SENDOH_SMS_API_KEY=<secret>
SENDOH_SMS_API_SECRET=<secret>
SENDOH_SMS_REPORT_TOKEN=<a long random string you make up>
# Optional (defaults shown):
SENDOH_SMS_SENDER=Sendoh
SENDOH_SMS_PER_NUMBER_DAILY=8
SENDOH_SMS_HOURLY_LIMIT=300
SENDOH_CODES_PER_IP_HOURLY=20
```

The website asks for codes from its own server, so set the same long random
`SENDOH_PROXY_KEY` (32+ characters) on Render and on Vercel. The website then
passes each visitor's address and every visitor gets their own 20 an hour;
without it, website visitors share their server's allowance.

4. Test run: send about 20 codes to MTN and Orange phones, then in the Render
   Shell run `python -m app.identity.sms_report 2` for how many arrived and how fast.
   Numbers are never printed. Remove `ALLOW_STAGING_LOG_OTP` and
   `SENDOH_SHOW_TEST_CODES` once delivery is good.

Each number gets 8 codes a day, and the service pauses new codes above 300 an
hour (it logs an error when that happens), so a misused form cannot run up the bill.

## Production gate

The step-by-step setup is in `PRODUCTION_SETUP.md`.

Before real users or money. The server enforces what it can (it refuses to
start live without real SMS, live keys and an explicit confirmation); the rest
is set up by hand.

- **Always-on server.** The free plan sleeps after 15 minutes: the first person
  waits up to a minute, link previews fail, and payment checks and alerts pause
  until someone wakes it. Use a paid, always-on instance for production.
- **Separate production database** (its own Neon project), with daily backups
  and one restore tried once, before launch. Never point production at staging data.
- **Real SMS** (section 6) tested on MTN and Orange, then remove
  `ALLOW_STAGING_LOG_OTP`, `SENDOH_SHOW_TEST_CODES` and `SENDOH_STAGING_PUSH_OTP`.
- **`SENDOH_PROXY_KEY`** on Render and Vercel (section 6).
- **Live payments** following `GOING_LIVE.md`, with MeSomb's written rates and
  the webhook address set in MeSomb.
- **Admin access:** `SENDOH_ADMIN_KEY` and `SENDOH_ADMIN_USERNAMES` set; alerts
  reach the admin's phone.
- **Custom domain** with HTTPS for the website, and `PUBLIC_WEB_URL`,
  `CORS_ORIGINS` and `ALLOWED_HOSTS` set to it.
- **Signing keys** for Android (and iOS) created, backed up offline, never in the repository.
