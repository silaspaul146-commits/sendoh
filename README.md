# Sendoh

Sendoh keeps group money safe and makes moving it feel easy. People in Cameroon use it to collect money as a group with one link, ask a friend to pay them back, send money to a @username, and pay the person next to them (Near2Pay). Payments run on MTN MoMo and Orange Money through MeSomb. Sendoh is a coordination layer, not a wallet.

| Part | Where | Runs on |
|---|---|---|
| Android app (organizers and members) | [`apps/organizer_flutter`](apps/organizer_flutter) | Flutter |
| Website and guest checkout (no app needed) | [`apps/guest_web`](apps/guest_web) | Next.js on Vercel |
| API, payments and payouts | [`services/backend`](services/backend) | FastAPI on Render, PostgreSQL on Neon |

How the code is organised: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Every other document: [`docs/README.md`](docs/README.md).

## Run it locally

**API** (Python 3.12), from `services/backend`:

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.lock
export SENDOH_ENV=development DATABASE_URL=sqlite:///./sendoh.db PUBLIC_WEB_URL=http://localhost:3000
alembic upgrade head
uvicorn app.main:app --port 8000
```

Interactive API documentation is at `http://localhost:8000/docs`. The exported contract is [`contracts/openapi/sendoh.json`](contracts/openapi/sendoh.json).

**Website**, from `apps/guest_web`: `npm ci`, then `npm run dev`. It talks to `http://127.0.0.1:8000` unless `API_INTERNAL_URL` says otherwise.

**App**: run `./scripts/bootstrap_flutter.sh` once, then from `apps/organizer_flutter`:

```bash
flutter run --dart-define=API_URL=http://10.0.2.2:8000   # Android emulator
```

Release builds use the hosted API in `lib/core/config.dart`.

## Checks

```bash
cd services/backend && python -m pytest -q && alembic check
cd apps/guest_web && npm run typecheck && npm run build && node --test scripts/*.cjs
cd apps/organizer_flutter && flutter analyze && flutter test
```

The same checks run on every push (`.github/workflows/ci.yml`). Payment tests use a fake provider: they prove the logic, not that MeSomb moved money.

## Deploying

Staging setup, environment variables and SMS: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). Releasing the Android app: [`docs/STORE_RELEASE.md`](docs/STORE_RELEASE.md).
