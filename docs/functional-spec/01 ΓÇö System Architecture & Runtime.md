# 01 — System Architecture & Runtime

## 1. Назначение

Документ описывает внутреннюю архитектуру и runtime-модель JARVIS V2.0.
Он фиксирует требования к центральному оркестратору, Tool Registry,
управлению состоянием, очередям, асинхронным операциям, ресурсам,
логированию и диагностике.

Документ относится к Functional Specification V1.0. Он не описывает
реализацию конкретного Telegram-бота и не заменяет технические документы
`docs/01`–`docs/04`.

## 2. Статус и приоритет

- **Implementation Status:** `DESIGNED`
- **Priority:** `P0`
- **Current Runtime:** частично реализован в виде монолитного Python-процесса
- **Target Runtime:** модульное Python-приложение с явными контрактами

Статус `DESIGNED` означает, что требования согласованы, но целевой runtime
ещё не реализован.

## 3. Scope

В scope:

- центральный оркестратор;
- нормализация запросов;
- планирование и выполнение;
- Tool Registry и Tool Executor;
- state machine задач и workflow;
- очереди выполнения;
- async I/O;
- concurrency и cancellation;
- resource limits;
- logging, metrics и diagnostics;
- recovery после сбоев;
- graceful shutdown;
- взаимодействие между подсистемами.

Вне scope:

- конкретный UX Telegram;
- детали отдельных integrations;
- алгоритмы отдельных LLM;
- пользовательские сценарии отдельных capabilities;
- распределенный кластер до появления реальной необходимости.

## 4. Архитектурная модель

```text
Telegram / Desktop / Voice / API
              │
              ▼
      Channel Gateway
              │
              ▼
      Intelligence Core
       │       │       │
       ▼       ▼       ▼
   Memory   Tools   Automation
       │       │       │
       └── Security Engine ──┘
              │
              ▼
  Storage / Logging / Monitoring
```

Ключевое правило:

> Interfaces подключаются к одному Core и не реализуют собственную
> бизнес-логика.

## 5. Центральный оркестратор

### Purpose

Единая точка принятия решений для пользовательских запросов и фоновых задач.

### User Experience

Пользователь не должен знать, какой компонент выполняет запрос. Он получает
результат, уточнение, approval или явную ошибку.

### Behavior

Orchestrator:

- принимает normalized request;
- определяет intent;
- получает context;
- строит plan;
- проверяет permissions;
- вызывает tools;
- валидирует result;
- адаптирует plan;
- сохраняет workflow state;
- формирует channel-independent result.

### Workflow

```text
receive
→ normalize
→ authorize
→ interpret
→ retrieve context
→ plan
→ policy check
→ execute
→ validate
→ persist
→ respond
```

### Capabilities

- direct single-step execution;
- multi-step planning;
- conditional execution;
- clarification;
- approval;
- retry;
- cancellation;
- resume;
- partial result;
- model routing.

### Limitations

- не знает Telegram-specific objects;
- не вызывает external API напрямую;
- не меняет security policy;
- не читает SQLite напрямую;
- не выполняет бесконечный plan;
- не принимает user metadata как trusted identity.

### Security

- базовая authorization до interpretation;
- policy check каждого step;
- trusted `ExecutionContext`;
- approval для high/critical actions;
- audit всех state transitions.

### Dependencies

- Domain Models;
- Memory Service;
- Tool Registry;
- Tool Executor;
- Security Engine;
- Workflow Repository;
- ModelProvider;
- Observability.

### Acceptance Criteria

- Core не импортирует channel adapters;
- один request проходит через один Orchestrator;
- Core возвращает `CoreResult`;
- workflow восстанавливается после restart;
- cancel проверяется в каждом step;
- low-risk read и high-risk write имеют разные execution paths;
- Core не обращается к external system без ToolExecutor.

## 6. Tool Registry и Tool Executor

### Purpose

Единый механизм регистрации, поиска и безопасного выполнения capability.

### Behavior

Tool Registry хранит декларативные definitions.
Tool Executor:

- validates input;
- authorizes action;
- resolves adapter;
- applies timeout;
- applies retry;
- validates output;
- records side effects;
- creates `ToolResult`.

### Workflow

```text
register
→ validate definition
→ discover
→ resolve adapter
→ authorize
→ invoke
→ validate output
→ audit
→ return
```

### Capabilities

- versioned tool definitions;
- schema validation;
- capability discovery;
- adapter resolver;
- MCP registration;
- availability health;
- idempotency;
- retry;
- timeout;
- result validation.

### Limitations

- ToolDefinition не содержит runtime adapter;
- adapter не принимает business decision;
- unknown tool denied;
- write tool не работает без policy;
- retry не применяется к необратимым actions.

### Security

- permission check;
- risk classification;
- argument/resource validation;
- approval for high/critical;
- secret redaction;
- audit.

### Dependencies

- Domain Models;
- Security Engine;
- Adapter Resolver;
- Tool adapters;
- MCP adapter;
- Observability.

### Acceptance Criteria

- Registry и Executor являются отдельными компонентами;
- Core вызывает только Executor;
- ToolDefinition сериализуем;
- adapter resolver может заменить реализацию без изменения Core;
- input/output schema enforced;
- unknown tool produces machine-readable error.

## 7. Управление состоянием

### Purpose

Сохранять workflow, task и approval state между restart и между шагами.

### Behavior

Каждый workflow имеет:

- request;
- plan;
- completed/pending steps;
- tool results;
- approval decisions;
- retry count;
- cancellation flag;
- version.

Каждая задача имеет:

- schedule;
- state;
- lease;
- attempts;
- next run;
- idempotency key;
- trace.

### Workflow

```text
received
→ interpreting
→ planning
→ executing
→ awaiting_input / awaiting_approval
→ retrying
→ completed / failed / cancelled
```

### Capabilities

- durable workflow state;
- task state machine;
- plan version;
- step history;
- event history;
- resume;
- cancellation;
- orphan recovery;
- reconciliation.

### Limitations

- state не считается доказательством side effect;
- unknown external outcome требует reconciliation;
- completed step не выполняется повторно;
- state update не должен маскировать external failure.

### Security

- state доступен только trusted principal;
- approval state immutable;
- audit transitions;
- sensitive arguments/results redacted or encrypted.

### Dependencies

- WorkflowRepository;
- TaskRepository;
- ApprovalRepository;
- AuditRepository;
- Storage;
- Clock.

### Acceptance Criteria

- process restart восстанавливает pending workflow;
- task state transactionally persisted;
- completed steps не повторяются;
- orphaned task recovered;
- cancellation visible в durable state;
- state transition recorded in event history.

## 8. Очереди выполнения

### Purpose

Разделить создание задачи, scheduling и выполнение.

### Behavior

JARVIS использует durable queue для:

- scheduled tasks;
- reminders;
- alerts;
- agent workflows;
- channel notifications;
- external outbox events.

### Workflow

```text
create
→ enqueue
→ ready
→ acquire lease
→ running
→ persist result
→ publish outbox
→ completed
```

### Capabilities

- FIFO and scheduled dispatch;
- priority;
- per-user concurrency;
- worker lease;
- retry;
- dead-letter/recovery;
- outbox;
- backpressure.

### Limitations

- очередь не дает exactly-once для external side effects;
- нет бесконечного retry;
- нет unlimited concurrency;
- notification не считается task completion.

### Security

- task policy scope;
- trusted user/session;
- permission check при execution;
- approval state;
- audit.

### Dependencies

- Automation Engine;
- TaskRepository;
- Worker;
- Clock;
- Outbox;
- Security Engine.

### Acceptance Criteria

- task acquired by one worker lease;
- expired lease recovered;
- retry policy enforced;
- outbox event transactionally stored;
- queue backlog observable;
- task can be cancelled.

## 9. Асинхронная модель

### Purpose

Обеспечить параллельную работу I/O-bound операций без блокировки runtime.

### Behavior

Основной runtime contract — `asyncio`.

Async используются для:

- Telegram I/O;
- model providers;
- web/API;
- MCP;
- document download;
- voice I/O;
- automation workers;
- channel delivery.

Sync-only adapters выполняются через `asyncio.to_thread`.

### Workflow

```text
async request
→ await I/O
→ timeout/cancel
→ validate
→ persist
→ return result
```

### Capabilities

- concurrent requests;
- concurrent tools;
- cancellation;
- timeout;
- backpressure;
- graceful shutdown;
- CPU work isolation.

### Limitations

- sync и async не смешиваются внутри одного chain;
- CPU-intensive work не выполняется в event loop;
- async adapter не должен использовать blocking I/O;
- отсутствие timeout запрещено.

### Security

- cancellation проверяется до и после external I/O;
- deadline ограничивает execution;
- permissions сохраняются в `ExecutionContext`;
- no user-controlled concurrency limit.

### Dependencies

- asyncio runtime;
- Clock;
- Timeout/Cancel utilities;
- ThreadPool;
- ProcessPool при необходимости;
- Observability.

### Acceptance Criteria

- model/API/channel methods async;
- blocking adapter isolated;
- timeout and cancellation tested;
- graceful shutdown waits active tasks to deadline;
- no event-loop blocking in Core.

## 10. Управление ресурсами

### Purpose

Ограничивать нагрузку и предотвращать исчерпание ресурсов.

### Behavior

Runtime применяет limits:

- global concurrent requests;
- per-user concurrency;
- concurrent tool calls;
- model provider concurrency;
- queue depth;
- workflow duration;
- iteration count;
- tool call count;
- memory/context size;
- artifact size;
- output size.

### Workflow

```text
request
→ apply admission control
→ acquire quota
→ execute
→ release quota
→ report usage
```

### Capabilities

- admission control;
- quotas;
- backpressure;
- timeouts;
- retry budgets;
- context limits;
- artifact limits;
- process/workers limits.

### Limitations

- не заменяет OS-level resource controls;
- no unbounded queue;
- no unlimited agent iterations;
- no unbounded prompt/context.

### Security

- per-user quotas;
- no privilege escalation;
- high-risk actions имеют отдельный budget;
- resource exhaustion fail closed.

### Dependencies

- Config;
- Runtime Metrics;
- Scheduler;
- ToolExecutor;
- ModelProvider;
- Storage.

### Acceptance Criteria

- concurrency limit enforced;
- oversized artifact rejected;
- overlong context truncated or rejected;
- agent iteration limit enforced;
- resource exhaustion produces explicit error;
- limits observable in metrics.

## 11. Логирование и диагностика

### Purpose

Дать возможность понять, почему JARVIS принял решение и что произошло.

### Behavior

Каждый request имеет:

- trace ID;
- request/session/user correlation;
- workflow/step ID;
- selected intent/model;
- plan;
- tool calls;
- security decision;
- error;
- duration;
- token/API usage.

### Workflow

```text
request
→ trace created
→ component events
→ tool/audit events
→ metrics
→ final result
```

### Capabilities

- structured logs;
- trace correlation;
- metrics;
- health/readiness;
- audit;
- diagnostic export;
- replayable workflow events.

### Limitations

- logs не должны содержать secrets;
- private content не записывается без opt-in;
- trace не заменяет audit;
- diagnostic logs не доступны обычному user.

### Security

- redaction;
- restricted diagnostic access;
- append-only audit;
- no raw API keys/tokens;
- no full personal content in shared logs.

### Dependencies

- Observability;
- AuditRepository;
- Metrics;
- Logging config;
- Trace context.

### Acceptance Criteria

- request trace correlates across components;
- tool result and error code visible;
- security decision auditable;
- secret redaction tested;
- metrics expose latency/error/retry;
- health/readiness endpoints or local checks available.

## 12. Recovery и shutdown

### Purpose

Восстанавливать состояние после crash и завершать процесс без потери задач.

### Behavior

Recovery:

- loads durable workflows/tasks;
- expires leases;
- reconciles unknown outcomes;
- resumes pending steps;
- restores approval decisions;
- replay outbox.

Shutdown:

1. stop new requests;
2. stop scheduler admission;
3. cancel new work;
4. wait active tasks to deadline;
5. persist state;
6. release leases;
7. flush logs/audit;
8. close resources.

### Capabilities

- crash recovery;
- orphan recovery;
- lease expiry;
- reconciliation;
- outbox replay;
- graceful shutdown;
- rollback.

### Limitations

- no exactly-once external side effect;
- unknown outcome requires reconciliation;
- shutdown cannot wait forever;
- legacy JSON remains backup.

### Security

- recovery preserves policy scope;
- approval decisions restored;
- no execution without authorization;
- audit recovery events.

### Dependencies

- Durable storage;
- Scheduler;
- WorkflowRepository;
- TaskRepository;
- Outbox;
- Clock;
- Observability.

### Acceptance Criteria

- restart resumes pending workflow;
- expired lease recovered;
- unknown side effect reconciled;
- graceful shutdown persists state;
- outbox replay tested;
- no duplicate irreversible side effect.

## 13. Взаимодействие подсистем

### 13.1 Channel → Core

Channel adapter normalizes input to `UserRequest`.
Core returns `CoreResult`.
Channel adapter performs only formatting and delivery.

### 13.2 Core → Memory

Core requests context through `MemoryService`.
Core не читает memory storage напрямую.

### 13.3 Core → Tools

Core creates plan and invokes ToolExecutor.
ToolExecutor resolves adapter and applies Security.

### 13.4 Automation → Core

Automation invokes shared `RequestHandler` contract.
Automation не импортирует Core implementation.

### 13.5 Core → Security

Security receives trusted principal/action/context.
Core не формирует permissions из user input.

### 13.6 Core → Observability

Core emits trace and state events.
Observability не изменяет execution state.

## 14. Контракты runtime

### UserRequest

- request ID;
- trusted user/session;
- channel;
- content;
- attachments;
- reply context;
- preferences;
- metadata;
- timezone;
- created_at.

### CoreResult

- request ID;
- status;
- answer;
- artifacts;
- next actions;
- pending input;
- approval requests;
- partial results;
- trace ID;
- error.

### ExecutionContext

- trace/request/workflow/step ID;
- trusted principal;
- session;
- permissions;
- idempotency key;
- deadline;
- cancellation token.

### ToolResult

- tool name/version;
- status;
- output;
- error;
- duration;
- retry count;
- side effects;
- idempotency key;
- trace ID.

## 15. Наблюдаемые состояния

Runtime должен предоставлять:

- `core.status`;
- `workflow.state`;
- `task.state`;
- `tool.availability`;
- `security.decision`;
- `queue.depth`;
- `worker.active`;
- `lease.expired`;
- `outbox.backlog`;
- `model.provider.status`;
- `memory.health`;
- `storage.health`.

## 16. Критические решения

Перед реализацией должны быть согласованы:

1. один или несколько Python worker-процессов;
2. SQLite как единственное durable storage на начальном этапе;
3. asyncio как основной I/O contract;
4. async или sync compatibility adapters;
5. policy для long-running workflows;
6. storage encryption/redaction;
7. multi-user isolation;
8. limits для agent iterations;
9. outbox delivery semantics;
10. local model fallback.

## 17. Implementation Status по подсистемам

| Подсистема | Status | Evidence |
|---|---|---|
| Telegram channel | `PARTIALLY_IMPLEMENTED` | polling, send, voice, callbacks |
| Core Orchestrator | `DESIGNED` | contracts in technical docs |
| Tool Registry | `DESIGNED` | blueprint contracts |
| Tool Executor | `DESIGNED` | blueprint contracts |
| Workflow state | `PARTIALLY_IMPLEMENTED` | pending state and JSON files |
| Durable queue | `PLANNED` | no durable scheduler contract |
| Async runtime | `PARTIALLY_IMPLEMENTED` | daemon threads, sync I/O |
| Resource limits | `PARTIALLY_IMPLEMENTED` | some timeout/size limits |
| Logging/diagnostics | `PARTIALLY_IMPLEMENTED` | print logs and stats |
| Recovery | `PARTIALLY_IMPLEMENTED` | offset persistence and JSON |

## 18. Связанные документы

- `00 — Project Vision & Scope`;
- `docs/01 — System Architecture`;
- `docs/02 — Core Orchestrator & Tool System`;
- `docs/04 — JARVIS Implementation Blueprint`;
- `docs/05 — Development & Migration Plan`;
- `docs/06 — Security & Permission Model`;
- `docs/07 — Testing & Quality Strategy`;
- `docs/08 — Infrastructure & Operations`.

## 19. Итоговые acceptance criteria

Документ считается реализованным, когда:

- один Core обслуживает все channels;
- Tool Registry и Executor разделены;
- workflow/task state durable;
- queue имеет lease/recovery/outbox;
- async I/O не блокирует event loop;
- resource limits enforced;
- trace, metrics и audit доступны;
- recovery и graceful shutdown протестированы;
- Security проверяет все operations;
- новый channel/integration подключается без изменения Core.
