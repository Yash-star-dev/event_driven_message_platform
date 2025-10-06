# Event-Driven Messaging Platform (WhatsApp + Twilio Sandbox)

A small, production-style Flask service that ingests users, defines segments and templates, launches WhatsApp campaigns via Twilio Sandbox, tracks delivery status, and handles inbound commands. Includes a minimal web UI and tests.

## Features
- WhatsApp Twilio Sandbox webhooks: inbound and status callbacks
- Versioned REST API (`/api/v1`) for users, templates, segments, campaigns, messages
- CSV/JSON user ingestion with E.164 validation, dedupe, and attribute merge
- Synchronous demo campaign runner (consent, quiet hours, rate limit, audits)
- Minimal web UI served at `/` (upload users, create segment/template, launch)
- SQLite by default; SQLAlchemy models with Alembic migrations

## Quickstart

1) Create and activate a virtual environment, then install dependencies:
```
pip install -r requirements.txt
```

2) Copy and edit environment variables:
```
cp example.env .env
# edit .env as needed (secrets, Twilio creds, APP_URL)
```

3) Initialize the database:
```
set -a; source .env; set +a
flask db init
flask db migrate -m "Initial schema"
flask db upgrade
```

4) Run the server:
```
flask run
```

5) Open the UI:
- http://localhost:5000/

6) Health check (API):
- GET http://localhost:5000/api/v1/health

## Twilio Sandbox
- Configure your WhatsApp Sandbox to point to your server:
  - Inbound: `POST {APP_URL}/webhooks/twilio/inbound`
  - Status:  `POST {APP_URL}/webhooks/twilio/status`
- If Twilio env vars are not set, sends fall back to test mode and are recorded as `SENT` with `metadata.test_mode = true`.

## Tests
Run the test suite:
```
pytest -q --maxfail=1
```
- Unit tests validate transforms/normalization.
- E2E test exercises: user create → template/segment → campaign launch → message status path.

## Project Structure
- `event_driven_message_platform/app/__init__.py` — Flask app factory; registers API + webhooks; serves frontend
- `event_driven_message_platform/app/models.py` — SQLAlchemy models and enums
- `event_driven_message_platform/app/api/` — REST endpoints (users, templates, segments, campaigns, messages, ingestion, inbound)
- `event_driven_message_platform/app/webhooks/` — Twilio inbound + status routes
- `event_driven_message_platform/app/services/` — segment engine, campaign runner
- `event_driven_message_platform/frontend/` — minimal UI (static HTML)
- `tests/` — unit + E2E tests

## Notes
- Users use integer PK with unique E.164 `phone_number` (indexed). This keeps relations simple while meeting uniqueness and validation requirements.
- SQLAlchemy reserved attribute `metadata` is avoided on models; provider data uses `provider_meta` (exposed as `metadata` in API responses).
- For production, swap SQLite for Postgres by setting `DATABASE_URL` appropriately and running migrations.

See `docs/ARCHITECTURE.md` and `docs/DEMO_GUIDE.md` for more detail.
