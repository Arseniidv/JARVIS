# ADR-001: Canonical Identity and Shared Conversation Store

## Status

Accepted (Phase 2 backend foundation).

## Context

JARVIS must present one assistant across Telegram and the Flutter desktop
app: same user, same memory, same conversation history. Before this change
the only message history was `knowledge.history`, keyed by Telegram
`chat_id`, and the API keyed it by session `user_id`. Forum topics also
share one `chat_id`, so the keys could diverge. There was no conversation
or message entity at all.

## Decision

1. **Canonical user identity** (`tgbot/accounts.py`).
   - Telegram identities are canonical: `canonical_user_id("telegram", id)`
     returns the Telegram user id unchanged.
   - A `user_links` SQLite table maps `(channel, external_id)` →
     `canonical_user_id` for future channels/providers.
   - Desktop resolves to the configured owner id
     (`TELEGRAM_USER_ID`, falling back to `TELEGRAM_CHAT_ID`).

2. **Desktop authentication by bot token** (`POST /api/auth/bot-token`).
   - The desktop client presents the Telegram bot token; the server
     compares it in constant time against `TELEGRAM_BOT_TOKEN` and issues
     a normal session for the canonical owner id.
   - A *different* valid bot token is rejected: possession of the
     configured token is the credential. The token never leaves the
     owner's own machines and is stored in Flutter secure storage.

3. **Canonical conversation store** (`tgbot/conversations.py`).
   - Tables `conversations` and `messages` live in the same SQLite
     database as knowledge (`~/.cache/tg_jarvis.db`, overridable via
     `JARVIS_DB_PATH`).
   - `channel` records message origin (`telegram`, `api`, …) without
     fragmenting history.
   - `ensure_primary_conversation(user_id)` provides the shared
     cross-channel thread; named conversations are supported for the
     future multi-conversation UI.
   - `record_exchange()` writes user + assistant messages atomically;
     callers: `ApiServices.chat` (channel `api`) and the Telegram poll
     loop in `bot.py` (channel `telegram`).

4. **API surface** (all under `/api`, session-authenticated):
   - `GET /api/conversations`, `POST /api/conversations`
   - `GET /api/conversations/{id}/messages?before&limit`
   - `POST /api/conversations/{id}/messages` (synchronous reply)
   - `POST /api/chat/messages` now accepts optional `conversation_id`
     and returns `conversation_id` — backward compatible.
   - Ownership is enforced on every read/write; foreign ids → 404.

## Consequences

- Telegram and Flutter now read/write the same message rows; a
  conversation started on either channel is visible on the other.
- `knowledge.history` (LLM context) is unchanged and still keyed by
  chat/user id — it remains the LLM short-term context, while
  `conversations.messages` is the canonical user-visible history.
- Memory facts still key on `user_id`; canonical id alignment makes
  Telegram and desktop share facts for the owner.
- WebSocket streaming/events are NOT in this change; chat remains
  request→response. Event schema is a Phase 4 concern.
- Legacy `approvals.py` (Telegram buttons) and governance
  `ApprovalManager` remain two systems — consolidation is deferred.

## Tests

`tests/test_conversations.py`, `tests/test_api_conversations.py` cover
store semantics, pagination, user isolation, bot-token auth, and
cross-channel continuity. Full suite: 134 passed.
