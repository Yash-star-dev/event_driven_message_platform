# Demo Guide: What to show and say

This guide helps you record a short, clear screen capture showing the end-to-end flow.

## Prerequisites
- Terminal with the app already running: `flask run`
- `.env` configured (see `example.env`). If Twilio is not configured, sends will be test-mode.
- Browser opened to `http://localhost:5000/`

## Script (What to say/do)

1. Introduce the app
   - “This is a small event-driven messaging platform. It ingests users, defines segments/templates, runs WhatsApp campaigns via Twilio Sandbox, tracks delivery status callbacks, and processes inbound commands. There’s a minimal UI calling the same APIs.”

2. Sign up and login (UI)
   - Enter phone and password, click Sign Up. Then Login.
   - Mention: “Tokens are stored locally; the backend is JWT-protected.”

3. Upload users
   - Click Upload Users, select a small CSV or JSON (show 3–5 users). Example CSV columns: `phone_number,first_name,attributes.country` or a JSON array.
   - Point out: “We normalize E.164, dedupe by phone, and merge attributes. The API returns a data-quality report.”

4. Create template
   - Name: `welcome` Content: `Hi {first_name}, welcome!`
   - “Templates support variables; a simple render is used in this demo.”

5. Create segment
   - Name: `subscribed_all`
   - Rules: `{ "conditions": [], "logical_operator": "and" }`
   - “Rules use a simple DSL. Empty conditions means all users.”

6. Create and launch campaign
   - Create campaign with the segment and template IDs.
   - Launch it.
   - “The demo runner enforces consent and quiet hours, applies rate limits, and records audits. If Twilio is configured, it will send via WhatsApp Sandbox; otherwise it marks messages as sent in test mode.”

7. Show inbound messages
   - Click Refresh under Inbound Messages.
   - “Inbound webhook stores raw and normalized records; status callbacks update message states.”

8. Wrap up
   - “This is production-style code with migrations, tests, and a simple UI. For production, we’d move the campaign execution to async workers, expand the rules engine, and switch SQLite to Postgres with JSONB/GiN.”

## Tips
- Keep the recording under 5 minutes.
- If Twilio isn’t configured, explicitly mention test mode.
- Keep files/snippets small so everything is readable.
