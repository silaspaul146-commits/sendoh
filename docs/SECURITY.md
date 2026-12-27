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

## The app

- **No screenshots or screen recording** on sign-in codes, Mobile Money numbers,
  checkout, person payments, money requests and settlement. This also blocks
  screen-sharing scams. Test builds can allow screenshots with
  `--dart-define=ALLOW_SCREENSHOTS=true`. Never use that flag for a store build.
- **Recent apps never show balances or codes.** Android 13+ hides the preview card,
  and a cover appears on every phone when Sendoh leaves the screen.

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
