# ADR-002: Device Pairing and Realtime Events

## Status

Accepted (Phase 3/4 foundation).

## Context

The Flutter desktop app must not store `TELEGRAM_BOT_TOKEN`: anyone who
extracts it controls the bot. Desktop needs its own credential path that
still resolves to the canonical owner identity (ADR-001).

## Decision

### Pairing (`tgbot/api/pairing.py`)

- `POST /api/auth/pair/start` → `PairingManager` generates a random
  6-digit code (5-minute TTL, single-use, in-memory) and delivers it to
  the owner's Telegram chat via `sendMessage`. The code is **never**
  returned in the API response — possession of the owner's Telegram
  account is the authorization factor.
- `POST /api/auth/pair/complete {code}` → valid code is consumed and a
  normal `SessionManager` session is issued for the canonical owner id.
  Sessions are revocable via `POST /api/auth/logout` (existing
  `SQLiteSessionStore`).
- Delivery failure → 503; invalid/expired/reused code → 401.
- `POST /api/auth/bot-token` is retained as an admin/dev fallback but is
  **not used by the Flutter client**.

### Realtime (`tgbot/api/events.py`, `/api/ws`)

- `EventBus`: per-user `asyncio.Queue` fan-out; `publish()` is
  thread-safe (`loop.call_soon_threadsafe`) so sync service code can
  emit from FastAPI's threadpool.
- `WS /api/ws?token=<session>`: token auth via query param (WS clients
  can't set headers portably), `{"type":"ping"}` → `{"type":"pong"}`,
  close code 4001 on auth failure.
- Envelope: `{id, type, ts, user_id, data}`.
- `ApiServices.chat` emits `assistant.response.started` /
  `.completed` / `.failed` with `conversation_id`.
- Events are best-effort: REST remains the source of truth; clients
  refetch after events rather than trusting event payloads.

### Flutter

- Riverpod providers (`core/providers.dart`): auth, API client, server
  URL (persisted), conversations/messages families, realtime controller
  with exponential-backoff reconnect + 30s ping.
- Login = pairing only. Router gates on `AuthController` state.
- `material_ui`/`cupertino_ui` packages are kept: Flutter 3.50 deprecates
  `package:flutter/material.dart` in favor of them.

## Consequences

- No long-lived secret on desktop; pairing codes are short-lived and
  single-use; sessions revocable server-side.
- Cross-channel continuity: `GET /api/conversations` auto-ensures the
  primary "General" conversation that Telegram also writes to.
- Chat remains synchronous request→response; WS carries lifecycle
  events for progress indicators and cache invalidation. Token-level
  streaming is deferred until the Core supports it.

## Tests

`tests/test_api_realtime.py` (pairing manager unit tests, pair flow,
delivery failure, WS auth, event routing, user isolation).
Flutter: `flutter analyze` clean, 5 widget tests pass.
