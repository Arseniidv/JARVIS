# JARVIS Desktop — Product Specification V1.0

Status: living document. Reflects **actual implemented state**, not intent.

## 1. Product concept

JARVIS Desktop is the **control center** of the JARVIS personal intelligent
system — not a second chat client. Telegram remains an alternative channel;
both share identity, conversations, memory, and the governance pipeline.

Architecture rule: all intelligence, execution, memory, and permissions live
in the backend (`tgbot`). Flutter is presentation + interaction only.

## 2. Implemented in V1 shell (this release)

| Section | Backend source | Status |
|---|---|---|
| Login / pairing | `/api/auth/pair/*` (Telegram button confirm) | Operational |
| Assistant (chat) | `/api/conversations`, `/api/conversations/{id}/messages`, `/api/chat/messages` | Operational — shared threads with Telegram |
| Overview | `/api/dashboard`, `/api/tasks`, `/api/approvals` + WS status | Operational |
| Tasks | `/api/tasks` (scheduled jobs/reminders) | Operational (list only; no orchestration UI) |
| Memory | `/api/memory` GET/POST | Operational |
| Integrations | `/api/integrations` | Operational (read-only list) |
| Activity | `/api/approvals` + `/api/tasks` | Partial — pending approvals & jobs; no audit-trail endpoint yet |
| Permissions | `/api/governance/state`, `/api/governance/approvals` (+approve/deny) | Operational — approve auto-executes stored action |
| Settings | `/api/settings` GET/PATCH (voice_mode, sfx) | Operational |
| Realtime | `/api/ws` EventBus, reconnect w/ backoff | Operational |

## 3. Planned (honest placeholders in UI)

- **Projects** — Project Intelligence (indexing, dependency graph, analysis).
  No backend runtime yet.
- **Devices** — computer_* tools exist backend-side (Phase A/B: apps,
  processes, files, approvals); Device Agent with registration/binding is
  Phase 4–5.
- **Automations** — Trigger→Conditions→Actions engine is Phase 7; simple
  schedules already work via bot jobs.

## 4. Explicit non-goals for V1

- No local memory in Flutter.
- No local task executor in Flutter.
- No governance bypass — all actions go through backend `run_tool` →
  `ExecutionGovernance`.
- No fake metrics, fake progress, or mock APIs.

## 5. Known limitations

- Session storage uses SharedPreferences (file-based `SecureStorage`)
  because `flutter_secure_storage` requires keychain entitlements
  unavailable in unsigned debug builds. Revisit for signed releases.
- Approval decisions (approve/deny governed actions) are Telegram-only;
  desktop approval UI is Phase F.
- Voice, file attachments, screen observation: not implemented.
