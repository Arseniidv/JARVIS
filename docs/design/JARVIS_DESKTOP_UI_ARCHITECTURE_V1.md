# JARVIS Desktop — UI Architecture V1

## Shell (`lib/features/shell/jarvis_shell.dart`)

Three-region layout:

```
┌──────────┬──────────────────────────────┬──────────────┐
│ Sidebar  │ Central workspace            │ Context panel│
│ 248px    │ (section content)            │ 300px (opt.) │
└──────────┴──────────────────────────────┴──────────────┘
```

- Context panel currently renders only on **Overview** when width > 1100px:
  server URL, realtime channel, memory/integration/approval counts,
  honest "Device Agent not connected" note.
- Section state lives in `shellSectionProvider` (Riverpod), not routes —
  sections are workspace modes, not pages.

## Navigation structure

- **Действия**: Новый диалог (→ Assistant)
- **Рабочее пространство**: Обзор · Ассистент · Задачи · Проекты* ·
  Устройства* · Автоматизации*  (* = planned, honest placeholder)
- **Интеллект**: Память · Интеграции · Активность
- **Система**: Разрешения · Настройки
- Bottom: user identity, realtime status dot, logout.

## Section → backend mapping

| Section | File | Endpoints |
|---|---|---|
| Overview | features/overview | /api/dashboard, /api/tasks, /api/approvals |
| Assistant | features/assistant + features/chat | /api/conversations*, WS events |
| Tasks | features/tasks | /api/tasks |
| Memory | features/memory | /api/memory |
| Integrations | features/integrations | /api/integrations |
| Activity | features/activity | /api/approvals, /api/tasks |
| Permissions | features/permissions | /api/governance/state, /api/approvals |
| Settings | features/settings | /api/settings |

## Data flow

- `core/providers.dart` — all Riverpod providers; domain providers are
  thin `FutureProvider`s over `ApiClient`.
- `RealtimeController` owns the WS connection (auto-start on auth,
  exponential-backoff reconnect, 30s ping); broadcasts `JarvisEvent`s.
- Chat invalidation: WS `assistant.response.*` events invalidate
  conversation/message providers.
- No business logic in widgets; pages compose providers + components.

## Responsive behavior

Desktop-first. Sidebar hides below 800px (chat-only fallback retained in
chat widgets); context panel requires >1100px. Full adaptive layout is a
later refinement.
