# JARVIS Desktop — Roadmap V1

## Done

- **Phase 0–1 (this release)**: audit, monochrome design system,
  component library, three-region shell (sidebar / workspace / context
  panel), navigation for all planned sections, real backend wiring for
  Overview/Assistant/Tasks/Memory/Integrations/Activity/Permissions/
  Settings, honest placeholders for Projects/Devices/Automations.
- Earlier phases: unified auth+pairing (Telegram button confirm),
  conversations/messages/memory shared with Telegram, WS realtime,
  governance approvals, computer-control tools (backend Phase A/B),
  approval continuation (approve → auto-execute stored action,
  single-use, exact-argument bound, result recorded to conversation).
- **Phase F.3 — Execution Lifecycle**: unified execution model
  (queued/running/completed/failed/blocked/cancel_requested/cancelled/
  interrupted), persistent Execution Manager (`tgbot/executions.py`,
  SQLite `~/.cache/tg_executions.db`), controlled transitions, real
  cancellation (queued→cancelled, running via cancel hooks — honest
  "unsupported" otherwise), restart recovery (in-flight→interrupted),
  audit API `GET /api/executions[/{id}]` + `POST …/cancel`, WS events
  `execution.started/.completed/.failed/.blocked/.cancel_requested/
  .cancelled`, Activity page on real records with live updates.
- **Projects / Devices / Automations runtimes**: `tgbot/projects.py`
  (registration, file index, language/manifest analysis, text search),
  `tgbot/devices.py` (device registry, token heartbeat, built-in local
  Mac with computer_* capabilities), `tgbot/automations.py`
  (trigger→conditions→actions rules, interval/daily/manual triggers,
  message/notify/tool actions, scheduler + run log). Full CRUD REST
  APIs and real Flutter pages replaced all three `soon` placeholders.

## Next (recommended order)

1. ~~Phase F.3 — Execution Lifecycle~~ — done.
2. **Phase D — Devices**: real device state via Device Agent contract.
3. **Phase 5 — macOS device control UI**: Devices section shows real
   device state, running apps/processes, pending governed actions.
4. **Phase 2 completion — Projects**: backend project registry +
   indexing; Projects page lists/analyzes repos.
5. **Phase 3 — Unified interaction**: lifecycle event rendering in chat
   (tool calls, approvals, progress) instead of only final replies.
6. **Phase 6 — Autonomous execution**: planner/orchestrator; Tasks page
   becomes real task runtime with plan/steps/cancel.
7. **Phase C — Integrations Runtime**: OAuth flows for Gmail/Calendar/
   GitHub (deferred until execution lifecycle is proven).
8. **Phase 7 — Advanced**: automation engine UI, context awareness,
   voice, proactive intelligence, multi-agent.

## Cross-cutting

- Signed build → restore Keychain-backed `SecureStorage`.
- Audit-trail endpoint → full Activity page.
- Adaptive/responsive layout refinement.
