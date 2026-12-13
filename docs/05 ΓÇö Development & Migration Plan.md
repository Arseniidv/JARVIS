# 05 — Development & Migration Plan

## 1. Назначение

Документ превращает архитектуру 00–04 в последовательный план разработки.
Каждый этап имеет:

- цель;
- входные условия;
- изменяемые файлы;
- новые компоненты;
- тесты;
- критерии приёмки;
- rollback.

Рефакторинг выполняется небольшими инкрементами. Старый path остается
доступным до прохождения regression tests нового path.

## 2. Основные правила

- не переписывать JARVIS целиком;
- один migration step за итерацию;
- feature flag для каждого capability;
- тесты до удаления legacy adapter;
- Security до write tools;
- durable state до запуска новых autonomous workflows;
- rollback для каждого этапа;
- пользовательские данные не удаляются.

## 3. Структура итераций

Каждая итерация завершается:

1. implementation;
2. unit/contract tests;
3. regression tests;
4. telemetry/audit;
5. rollout через feature flag;
6. observation;
7. rollback или promotion.

## 4. Этап A — Baseline и Domain

### Цель

Зафиксировать текущее поведение и базовые contracts до изменения кода.

### Вход

- документы 00–04 согласованы;
- доступ к текущему `tgbot`;
- локальная конфигурация для тестового запуска.

### Изменяемые файлы

Новые:

- `tgbot/domain/requests.py`;
- `tgbot/domain/results.py`;
- `tgbot/domain/errors.py`;
- `tgbot/domain/workflow.py`;
- `tgbot/domain/types.py`;
- `tests/regression/*`;
- `tests/unit/*`.

Временные изменения:

- `tgbot/config.py` — только typed settings, если требуется.

### Tasks

- зафиксировать slash-команды;
- зафиксировать natural-language routes;
- зафиксировать memory commands;
- зафиксировать voice toggle;
- зафиксировать file find/send;
- зафиксировать reminders/jobs;
- зафиксировать error responses;
- определить `JarvisError`;
- определить `UserRequest`, `CoreResult`, `ToolResult`;
- определить `ExecutionContext`;
- определить Security Contract;
- создать test fixtures для Telegram updates.

### Acceptance

- regression suite запускается локально;
- baseline green;
- domain models immutable;
- error codes документированы;
- Security Contract существует;
- нет прямой зависимости domain от Telegram/SQLite.

### Rollback

Новый domain-код не подключается к runtime. При ошибке изменения не влияют
на production path.

## 5. Этап B — Telegram Channel Isolation

### Цель

Вынести Telegram I/O и преобразовать update в normalized request.

### Новые файлы

- `tgbot/channels/base.py`;
- `tgbot/channels/gateway.py`;
- `tgbot/channels/telegram/adapter.py`;
- `tgbot/channels/telegram/polling.py`;
- `tgbot/channels/telegram/formatter.py`;
- `tgbot/channels/telegram/callbacks.py`;
- `tgbot/channels/telegram/voice.py`;
- `tgbot/app.py`.

### Migration

1. Перенести API transport из `telegram.py`.
2. Перенести polling loop из `bot.py`.
3. Добавить `ChannelAdapter.normalize`.
4. Добавить `ChannelAdapter.deliver`.
5. Сохранить `dispatch()` как compatibility facade.
6. Подключить feature flag `telegram.adapter.enabled`.

### Acceptance

- Telegram adapter не вызывает `system/fs/dev/calendar`;
- `bot.py` не принимает решения о business logic;
- existing Telegram UX проходит regression;
- callback и voice behavior сохранены;
- channel-specific formatting остается в adapter.

### Rollback

Feature flag переключает polling на legacy `bot.py`.

## 6. Этап C — Core Skeleton

### Цель

Создать Core Orchestrator без полного multi-step planning.

### Новые файлы

- `tgbot/core/orchestrator.py`;
- `tgbot/core/interpreter.py`;
- `tgbot/core/planner.py`;
- `tgbot/core/executor.py`;
- `tgbot/core/validator.py`;
- `tgbot/core/recovery.py`.

### Migration

1. Ввести `Orchestrator.handle(UserRequest)`.
2. Перевести explicit slash commands в Core.
3. Перевести deterministic regex intents.
4. Для неизвестного запроса сохранить LLM-first fallback.
5. `dispatch()` вызывает Core через compatibility adapter.
6. Сохранить old dispatch как fallback.

### Acceptance

- Core не импортирует Telegram;
- Core принимает только domain requests;
- explicit commands и natural routes имеют одинаковые results;
- `CoreResult` покрывает needs_input/approval/error;
- Core state сохраняется;
- old path доступен через feature flag.

### Rollback

`core.enabled=false` возвращает legacy `dispatch`.

## 7. Этап D — Tool Registry + Executor

### Цель

Перевести capability execution на единый contract.

### Новые файлы

- `tgbot/tools/registry.py`;
- `tgbot/tools/contracts.py`;
- `tgbot/tools/executor.py`;
- `tgbot/tools/adapters/*`;
- `tgbot/tools/compatibility.py`.

### Migration order

1. Read-only tools:
   - `system_status`;
   - `get_time`;
   - `get_weather`;
   - `find_file`.
2. Read/write tools с явным policy:
   - Git read operations;
   - calendar read;
   - document read.
3. Write tools только после Security:
   - reminders;
   - calendar create;
   - cleanup;
   - git commit/push;
   - filesystem delete.

### Acceptance

- Registry хранит декларативные definitions;
- Executor отвечает за authorization/invoke/validate;
- Core не вызывает module functions напрямую;
- tools имеют input/output schema;
- read-only tools проходят contract tests;
- write tools требуют policy/approval;
- `tools.py` остается только compatibility facade.

### Rollback

`tool_registry.enabled` переключает конкретный tool на legacy implementation.

## 8. Этап E — Security и Approval

### Цель

Централизовать permissions, risk и approvals.

### Новые файлы

- `tgbot/security/engine.py`;
- `tgbot/security/policy.py`;
- `tgbot/security/approvals.py`;
- `tgbot/security/allowlists.py`;
- `tgbot/security/audit.py`.

### Migration

1. Вынести owner/chat authorization.
2. Вынести filesystem allowlist/blocklist.
3. Вынести shell command allowlist.
4. Ввести risk classification.
5. Ввести approval lifecycle.
6. Подключить audit для каждого tool call.
7. Перевести write tools.

### Acceptance

- все tool calls проходят Security;
- unknown permission → deny;
- critical action требует approval;
- approval привязан к action/arguments;
- secret paths недоступны;
- shell command не создается из raw user string;
- audit содержит trace/request/step.

### Rollback

Новый Security может быть выключен только для low-risk read-only tools.
Для write/critical tools fallback запрещен.

## 9. Этап F — Durable Automation

### Цель

Перевести reminders/jobs/alerts на durable state.

### Новые файлы

- `tgbot/automation/engine.py`;
- `tgbot/automation/scheduler.py`;
- `tgbot/automation/worker.py`;
- `tgbot/automation/workflows.py`;
- `tgbot/automation/repositories.py`.

### Migration

1. Создать durable tables/migrations.
2. Import legacy JSON в staging.
3. Проверить counts/checksums.
4. Включить new scheduler.
5. Запустить recovery для orphaned tasks.
6. Добавить leases, idempotency и outbox.
7. Сохранить legacy JSON до подтверждения.

### Acceptance

- task resume после process restart;
- one worker lease per task;
- retry только для repeatable operations;
- unknown outcome → reconciliation;
- outbox публикует channel notification;
- active reminders/jobs не потеряны;
- legacy JSON остается backup.

### Rollback

`automation.scheduler.enabled=false` переключает legacy scheduler.
Durable records остаются read-only до повторного promotion.

## 10. Этап G — Memory Service

### Цель

Разделить session, working, durable, semantic и provenance memory.

### Новые файлы

- `tgbot/memory/service.py`;
- `tgbot/memory/repositories.py`;
- `tgbot/memory/session.py`;
- `tgbot/memory/durable.py`;
- `tgbot/memory/semantic.py`;
- `tgbot/memory/provenance.py`.

### Migration

1. Перенести history/facts в repository.
2. Добавить memory scope.
3. Добавить provenance/confidence.
4. Добавить conflict resolution.
5. Ввести semantic retrieval.
6. Сохранить `/remember`, `/forget`, `/memory`, `/graph`.

### Acceptance

- Core не читает SQLite напрямую;
- session memory не попадает в durable;
- fact update/forget сохраняют audit;
- semantic retrieval ограничен scope/confidence;
- `tg_jarvis.db` мигрирован без потери facts/history;
- legacy commands работают.

### Rollback

`memory.service.enabled=false` переключает legacy `knowledge.py`.

## 11. Этап H — Intelligence Upgrade

### Цель

Добавить multi-step planning и model routing.

### Tasks

- decomposed plans;
- dependency graph;
- expected results;
- validation/recovery;
- uncertainty handling;
- model routing;
- agent iteration limits;
- cancellation;
- approval for critical steps.

### Acceptance

- сложный запрос разбивается на steps;
- plan изменяется после результата;
- retry ограничен policy;
- model routing не привязан к Core;
- autonomous workflow имеет limits;
- пользователь получает intermediate/partial result;
- каждый step имеет trace.

## 12. Порядок миграции существующих файлов

| Legacy file | Target | Step |
|---|---|---|
| `bot.py` | channel polling + app composition | B/C |
| `telegram.py` | channel transport/formatter | B |
| `intents.py` | interpreter/planner compatibility | C |
| `llm.py` | model provider + Core prompt assembly | C/H |
| `tools.py` | compatibility facade | D |
| `knowledge.py`, `memory.py` | Memory Service/repositories | G |
| `jobs.py`, `remind.py`, `alerts.py`, `wake.py` | Automation | F |
| `system.py`, `fs.py`, `dev.py` | tool adapters | D/E |
| `calendar.py` | calendar adapter | D/E |
| `web.py` | web adapter | D |
| `docs.py` | document adapter | D |
| `approvals.py` | Security approvals | E |
| `store.py` | repositories | F/G |
| `config.py` | typed settings/config provider | A |

## 13. Release Gates

### Gate 1 — Contracts

- domain models;
- error model;
- Security Contract;
- test fixtures.

### Gate 2 — Telegram isolation

- channel adapter;
- Core skeleton;
- regression green.

### Gate 3 — Tool system

- Registry + Executor;
- read-only tools;
- Security policy.

### Gate 4 — Durable system

- automation recovery;
- memory migration;
- audit.

### Gate 5 — Intelligence

- multi-step planning;
- model routing;
- autonomous limits.

## 14. Definition of Done

Этап считается завершенным, когда:

- acceptance criteria выполнены;
- tests green;
- feature flag имеет rollback;
- observability записывает trace;
- legacy source не удален до confirmation;
- documentation обновлена;
- review выполнен.

