# How the code is organised

Each part of Sendoh is grouped the same way: shared foundations first, then one folder per journey. To change a journey, look in its folder; to change something every screen uses, look in the shared folders.

## API: `services/backend/app`

| Package | What it owns |
|---|---|
| `core/` | Database models (`models.py`), request schemas, configuration, request limits, local seed data |
| `identity/` | Sign-in codes (`auth.py`, `otp.py`), SMS through Camoo (`sms.py`), profiles and @usernames (`people.py`), Mobile Money numbers, account deletion |
| `collections/` | Creating collections (`service.py`), invitations, each member's position (`contribution_state.py`), reminders, the Home summary, closing and settlement |
| `payments/` | Everything MeSomb touches: contributions (`mesomb_payments.py`), Request and Pay and direct payments (`person_orders.py`, `person_execution.py`), Near2Pay codes (`near.py`), fee quotes, receiving details, and the MeSomb client in `providers/mesomb.py` |
| `notifications/` | The in-app inbox (`inbox.py`) and push delivery (`push.py`) |

`main.py` assembles the routers. Database changes are Alembic migrations in `services/backend/migrations/versions`; never edit an applied migration.

**Money rules every payment path follows:** a payment record is saved before MeSomb is called; an uncertain result is looked up, never sent again; a payment counts only after MeSomb confirms it; a payout is "delivered" only when MeSomb's evidence matches the amount, operator and receiver.

## App: `apps/organizer_flutter/lib`

| Folder | What it holds |
|---|---|
| `main.dart` | Start-up, the signed-in shell (Home, Collections, Activity, Profile) and the collection detail screen |
| `core/` | API client, configuration, session storage, device lock, push, translations (`i18n.dart`, `i18n_fr.dart`) |
| `design/` | Colours, type, shared widgets and settings rows |
| `features/onboarding/` | Getting in: phone, code, name, @username |
| `features/home/` | Home, Activity and notifications |
| `features/collections/` | Create, invite, contribute, track and settle a collection |
| `features/people/` | Request and Pay, direct payments, Near2Pay |
| `features/account/` | Profile, Mobile Money numbers, account deletion |

Import app files as `package:sendoh_organizer/<folder>/<file>.dart`. Every string shown to people goes through `t()` and needs a French entry in `core/i18n_fr.dart`; a test fails otherwise.

## Website: `apps/guest_web/app`

| Path | What it is |
|---|---|
| `page.tsx`, `landing/`, `landing.css` | The public landing page |
| `demo/` | The demo film on its own page |
| `c/[token]/` | A collection link: the guest contribution flow, no app needed |
| `i/[id]/` | An invitation link |
| `api/guest/route.ts` | The only bridge from the browser to the API; tokens never reach browser code |
| `privacy/`, `terms/`, `support/`, `delete-account/` | Legal and help pages, text in `legal.ts` |
| `i18n.ts`, `i18n-fr.ts`, `lang.tsx` | English and French |

## Other folders

- `contracts/openapi/` — the exported API contract.
- `scripts/` — build, branding and CI helpers.
- `docs/` — current guides; `docs/history/` keeps the step-by-step notes from earlier increments.
- `onboarding-repair/` — an older repair snapshot, kept as is.

## Changing providers (payments and SMS)

Sendoh talks to outside providers through one small interface each ("ports
and adapters"). The money rules, limits, records and screens never name a
provider, so a new one is one new file plus one line.

**Payments.** The port is `PaymentGateway` in
`services/backend/app/payments/gateway.py`: collect, deposit, lookup, check a
record really matches what we asked for, read its reference, status and fee.
MeSomb is its adapter (`app/payments/providers/mesomb.py`). To add a provider:

1. Write an adapter with the same methods.
2. Add it to `GATEWAYS` in `gateway.py`.
3. On Render, set `SENDOH_PAYMENTS_PROVIDER` to its name.

Each payment records which provider handled it (`provider` column), so old
payments still reconcile against the provider that took them. An unknown name
stops the server at startup. `tests/test_payment_gateway.py` runs a whole
contribution through a made-up provider with a different record format, to
prove no MeSomb detail is left in the flows. The webhook route is still
MeSomb's own; a new provider adds its own route beside it.

**SMS.** The port is `SmsSender` in `app/identity/otp.py`: send one code,
return how it went out, raise if the provider refused it. Camoo, Infobip and
the development senders are adapters in `SENDERS`. To add one, write the
function, add it to `SENDERS` and to `VALID_OTP_PROVIDERS` in
`app/core/config.py`, then set `OTP_PROVIDER`. Delivery reports are
per provider (`/reports/camoo`).
