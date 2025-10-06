# Architecture Overview

This service is a Flask-based API and webhook handler to deliver personalized WhatsApp messages via Twilio Sandbox. It includes a minimal static UI for manual testing and a small synchronous campaign runner for demonstration.

## Components
- **App Factory (`event_driven_message_platform/app/__init__.py`)**
  - Creates the Flask app, registers the API and webhook blueprints, serves the static UI, sets up SQLAlchemy, Migrate, JWT, and CORS.
- **Models (`event_driven_message_platform/app/models.py`)**
  - Users, Topics (for subscriptions), Segments, Templates, Campaigns, Messages, InboundMessage, DeliveryReceipt, SendAudit.
  - JSON fields use `db.JSON` for dev SQLite compatibility.
- **API (`event_driven_message_platform/app/api/`)**
  - Users, Templates, Segments, Campaigns, Messages.
  - Ingestion endpoints for Users (CSV/JSON) and Triggers (JSONL).
  - Inbound listing endpoint.
- **Webhooks (`event_driven_message_platform/app/webhooks/`)**
  - Twilio inbound and status callbacks, storing raw payloads and normalized fields.
- **Services (`event_driven_message_platform/app/services/`)**
  - `segment_engine.py`: simple rules engine for evaluating users.
  - `campaign_runner.py`: synchronous campaign executor for demo (consent, quiet hours, rate limiting, audits, Twilio send or test mode).
- **Frontend (`event_driven_message_platform/frontend/`)**
  - Static HTML page wired to the API with fetch calls.

## Data Contracts
- **Users**: `phone_number` (E.164, unique), `attributes` (JSON), `consent_state`.
- **Subscriptions**: `user_subscriptions` (users ↔ topics).
- **Segments**: `rules` (JSON DSL with conditions and logical_operator).
- **Templates**: `content`, `variables`, `channel`, `locale`.
- **Campaigns**: `segment_id`, `template_id`, `status`, `rate_limit`, `quiet_hours` window.
- **Messages**: `external_id` (Twilio SID), `status`, `error_code`, `error_message`, `provider_meta` (JSON).
- **Inbound**: `from_number`, `to_number`, `body`, `message_sid`, `raw_data`.
- **DeliveryReceipts**: `message_sid`, `status`, `error_code`, `error_message`, `raw_data`.
- **SendAudit**: `decision` (`sent`, `skipped_consent`, `skipped_quiet_hours`, `error`), `reason`.

## Execution Flow (Demo)
1. Ingest users (CSV/JSON) → normalized and merged into `users`.
2. Create a segment and template.
3. Create a campaign referencing the segment + template.
4. Launch campaign → `run_campaign()` evaluates users, enforces rules, sends messages.
5. Twilio status callbacks update `messages` and `delivery_receipts` records.
6. Inbound messages appear under `/api/v1/inbound`.

## Production Considerations
- Swap SQLite for PostgreSQL; re-enable JSONB and GIN indexes.
- Asynchronous campaign execution (Celery worker) and horizontal scaling.
- More robust rules engine and rate limiter.
- Richer audit logging and observability.
- Harden auth model, RBAC, and tenancy as needed.
