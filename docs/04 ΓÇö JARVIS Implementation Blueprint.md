# 04 — JARVIS Implementation Blueprint

## 1. Назначение

Этот документ является каноническим техническим blueprint JARVIS V2.0.
Он фиксирует контракты, которые должны быть согласованы до начала
рефакторинга.

Blueprint объединяет и заменяет ранее подготовленные проектные версии:

- dependency rules;
- Tool Registry / Tool Executor;
- domain types;
- ExecutionContext;
- approval lifecycle;
- async/concurrency model;
- durable automation;
- storage schema;
- implementation sequence;
- configuration, migration и feature flags.

Код до согласования Blueprint не изменяется.

## 2. Архитектурные границы

```text
Channel Adapters
      │
      ▼
Intelligence Core
      │
      ├── Memory Service
      ├── Tool Registry / Tool Executor
      ├── Security Engine
      └── Observability

Automation ──► RequestHandler contract ──► Core implementation
```

### 2.1 Dependency rules

Разрешенные направления:

```text
channels -> application contracts
core -> domain, memory, tools, security
automation -> domain/application contracts
tools -> domain, security
adapters -> external systems
infrastructure -> repository interfaces
app -> все реализации
```

Критическое правило:

- `Automation` не импортирует `CoreOrchestrator`;
- `Core` не импортирует `Automation`;
- оба зависят от общего `RequestHandler` contract;
- реализацию `RequestHandler` предоставляет `app.py`.

Запрещено:

- channel импортировать `system`, `fs`, `dev`, `calendar`;
- core импортировать `channels.telegram`;
- tool adapter принимать бизнес-решение;
- domain импортировать SQLite или Telegram;
- LLM/user metadata формировать `principal` или permissions;
- обходить Security Engine.

## 3. Composition Root

Только `app.py` собирает реализации:

```text
app.py
  ├── Config
  ├── Database
  ├── ModelProvider
  ├── SecurityEngine
  ├── MemoryService
  ├── ToolRegistry
  ├── ToolExecutor
  ├── CoreOrchestrator
  ├── AutomationEngine
  ├── ChannelGateway
  └── TelegramAdapter
```

Остальные компоненты получают зависимости через конструкторы или фабрики.
Не используются глобальные singleton-объекты для runtime state.

## 4. Domain Types & State Machines

Все базовые типы находятся в `tgbot/domain/`.

### 4.1 Core enums

```python
class CoreStatus(str, Enum):
    COMPLETED = "completed"
    NEEDS_INPUT = "needs_input"
    REQUIRES_APPROVAL = "requires_approval"
    FAILED = "failed"
    CANCELLED = "cancelled"

class ToolStatus(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"

class WorkflowState(str, Enum):
    RECEIVED = "received"
    INTERPRETING = "interpreting"
    PLANNING = "planning"
    EXECUTING = "executing"
    AWAITING_INPUT = "awaiting_input"
    AWAITING_APPROVAL = "awaiting_approval"
    RETRYING = "retrying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class TaskState(str, Enum):
    CREATED = "created"
    SCHEDULED = "scheduled"
    READY = "ready"
    LEASED = "leased"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    RETRYING = "retrying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"

class TaskKind(str, Enum):
    INTERVAL = "interval"
    DAILY = "daily"
    WEEKLY = "weekly"
    ONCE = "once"
    REMINDER = "reminder"
    ALERT = "alert"
    MONITOR = "monitor"
    AGENT = "agent"

class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"

class MemoryScope(str, Enum):
    SESSION = "session"
    WORKING = "working"
    DURABLE = "durable"
    SEMANTIC = "semantic"
    AUDIT = "audit"

class MemoryKind(str, Enum):
    FACT = "fact"
    PREFERENCE = "preference"
    PROJECT = "project"
    GOAL = "goal"
    DECISION = "decision"
    EVENT = "event"
```

### 4.2 Базовые models

```python
@dataclass(frozen=True)
class Attachment:
    attachment_id: str
    kind: str
    name: str
    mime_type: str
    size_bytes: int
    storage_ref: str
    trusted: bool

@dataclass(frozen=True)
class Artifact:
    artifact_id: str
    kind: str
    storage_ref: str
    name: str
    mime_type: str
    metadata: Mapping[str, object]

@dataclass(frozen=True)
class NextAction:
    action_id: str
    label: str
    command: str | None
    requires_approval: bool

@dataclass(frozen=True)
class PendingInput:
    field: str
    prompt: str
    expected_schema: Mapping[str, object]

@dataclass(frozen=True)
class Principal:
    principal_id: str
    kind: str
    trusted_channel: str
    user_id: str
    session_id: str

@dataclass(frozen=True)
class Action:
    action_id: str
    capability: str
    arguments: Mapping[str, object]
    resource_refs: tuple[str, ...]

@dataclass(frozen=True)
class SecurityContext:
    principal: Principal
    trace_id: str
    request_id: str
    workflow_id: str | None
    step_id: str | None
    policy_scope: str

@dataclass(frozen=True)
class AuthorizationDecision:
    allow: bool
    deny_reason: str | None
    approval_required: bool
    permissions: frozenset[str]
    scope: str
    expires_at: datetime | None
    audit_id: str
```

Все `dict`, `list` и `set` внутри domain models должны быть преобразованы в
`MappingProxyType`, tuple или frozenset. Для сложных моделей допустим Pydantic
с валидированными immutable-моделями.

### 4.3 Request and result models

```python
@dataclass(frozen=True)
class UserRequest:
    request_id: str
    user_id: str
    session_id: str
    channel: str
    content: str
    attachments: tuple[Attachment, ...]
    reply_context: "ReplyContext | None"
    preferences: Mapping[str, object]
    metadata: Mapping[str, object]
    timezone: str
    created_at: datetime

@dataclass(frozen=True)
class CoreResult:
    request_id: str
    status: CoreStatus
    answer: str | None
    artifacts: tuple[Artifact, ...]
    next_actions: tuple[NextAction, ...]
    pending_input: PendingInput | None
    approval_requests: tuple["ApprovalRequest", ...]
    partial_results: tuple["PartialResult", ...]
    trace_id: str
    error: "JarvisError | None"
```

`metadata` является недоверенным channel metadata. Он не может переопределять
`principal`, permissions, security scope или system prompt.

`reply_context` содержит тип, источник и доверие контекста. Пользовательский
reply не считается system instruction.

## 5. ExecutionContext

```python
@dataclass(frozen=True)
class ExecutionContext:
    trace_id: str
    request_id: str
    workflow_id: str | None
    step_id: str | None
    principal: Principal
    session_id: str
    permissions: frozenset[str]
    idempotency_key: str | None
    deadline: datetime | None
    cancellation_token: "CancellationToken | None"
```

Правила:

- `principal` создается доверенным channel adapter и проверяется Security;
- `permissions` выдаются только Security Engine;
- пользовательский input и metadata не могут изменять эти поля;
- `idempotency_key` обязателен для write/communication/system tools;
- `deadline` ограничивает весь execution chain;
- cancellation token проверяется до и после внешнего вызова.

## 6. Tool Registry и Tool Executor

### 6.1 ToolDefinition

`ToolDefinition` — декларативный, сериализуемый контракт:

```python
@dataclass(frozen=True)
class ToolDefinition:
    name: str
    version: str
    description: str
    input_schema: Mapping[str, object]
    output_schema: Mapping[str, object]
    permission: str
    risk_level: RiskLevel
    timeout_seconds: int
    retry_policy: "RetryPolicy"
    idempotency: "IdempotencyPolicy"
    availability: "Availability"
```

`ToolDefinition` не содержит runtime adapter.

### 6.2 ToolRegistry

Ответственность:

- register/unregister;
- validate definition;
- get/discover;
- resolve version;
- serialize definitions;
- expose availability.

### 6.3 ToolExecutor

Ответственность:

- authorize;
- validate input;
- resolve adapter;
- invoke;
- apply timeout;
- apply retry;
- validate output;
- record side effects;
- create ToolResult.

```python
class ToolExecutor(Protocol):
    async def invoke(
        self,
        name: str,
        arguments: Mapping[str, object],
        context: ExecutionContext,
    ) -> ToolResult:
        ...
```

Adapter resolver сопоставляет `tool_name/version` с runtime adapter.
Для MCP adapter resolver загружает external MCP definition и transport.

### 6.4 ToolResult

```python
@dataclass(frozen=True)
class ToolResult:
    tool_name: str
    tool_version: str
    status: ToolStatus
    output: Mapping[str, object] | None
    error: "JarvisError | None"
    duration_ms: int
    retry_count: int
    side_effects: tuple["SideEffect", ...]
    idempotency_key: str | None
    trace_id: str
```

`SideEffect` содержит тип, resource, outcome и reconciliation status.

## 7. Approval Lifecycle

### 7.1 States

```text
pending
  ├── approved
  ├── rejected
  ├── expired
  └── cancelled
```

### 7.2 ApprovalRequest

```python
@dataclass(frozen=True)
class ApprovalRequest:
    approval_id: str
    workflow_id: str
    step_id: str
    requested_by: Principal
    confirmed_by: Principal | None
    action: Action
    arguments_hash: str
    resource_refs: tuple[str, ...]
    risk_level: RiskLevel
    status: ApprovalStatus
    one_time: bool
    expires_at: datetime
    created_at: datetime
    updated_at: datetime
```

Правила:

- approval привязан к конкретному `workflow_id`, `step_id` и `Action`;
- hash аргументов и resource refs проверяется перед execution;
- изменение аргументов делает approval недействительным;
- one-time approval удаляется после использования;
- approval не передается другому principal;
- expired/rejected/cancelled не могут стать approved;
- approval decision сохраняется как отдельное audit event.

## 8. Security Engine

Security Contract вводится на этапе A.

Минимальный контракт:

```python
class SecurityEngine(Protocol):
    async def authorize(
        self,
        principal: Principal,
        action: Action,
        context: SecurityContext,
    ) -> AuthorizationDecision:
        ...
```

Полный Engine реализуется до массовой миграции tools.

Security проверяет:

- identity и trusted channel;
- permission;
- risk;
- arguments;
- path/command/resource;
- approval;
- deadline;
- rate/time limits;
- audit.

Read-only tools могут мигрироваться в Tool Registry раньше, чем write tools.
Write/communication/system tools подключаются только после Security и Approval.

## 9. Async и Concurrency

Основной runtime contract — `asyncio`.

```python
async def handle(self, request: UserRequest) -> CoreResult:
    ...

async def invoke(
    self,
    name: str,
    arguments: Mapping[str, object],
    context: ExecutionContext,
) -> ToolResult:
    ...
```

Правила:

- сетевые API, Telegram delivery, model provider и automation worker async;
- sync-only adapters оборачиваются в `asyncio.to_thread`;
- CPU-intensive операции не блокируют event loop;
- sync и async интерфейсы не смешиваются внутри одного execution chain;
- каждый async вызов имеет timeout;
- cancellation проверяется перед и после I/O;
- graceful shutdown ожидает active tasks с deadline.

### 9.1 Concurrency limits

- global concurrent requests;
- concurrent tools per request;
- concurrent external requests;
- worker concurrency;
- model provider concurrency;
- per-user concurrency.

Limits задаются Config и должны быть observable.

### 9.2 Worker lifecycle

```text
start → acquire lease → mark running → execute → persist result
→ release lease → publish outbox event → stop
```

При падении процесса:

- lease истекает;
- task возвращается в ready/retry;
- orphaned task восстанавливается;
- unknown side effect проходит reconciliation.

## 10. Durable Automation

### 10.1 Task lease

```python
@dataclass
class TaskLease:
    task_id: str
    worker_id: str
    lease_until: datetime
    acquired_at: datetime
```

Task record содержит:

- `lease_until`;
- `locked_by`;
- `idempotency_key`;
- `scheduler_owner`;
- `recurrence`;
- `timezone`;
- `next_run_at`;
- `attempts`;
- `last_error`.

### 10.2 Exactly-once vs at-least-once

Внешние side effects не получают exactly-once автоматически.

Используется:

- idempotency key;
- lease;
- reconciliation;
- transactional outbox;
- retry только для повторяемых операций.

Для необратимых операций:

- execution не повторяется;
- outcome восстанавливается из external system;
- при неизвестном результате task остается `awaiting_reconciliation`.

### 10.3 Transactional outbox

После успешного изменения state создается outbox event:

```text
task/result commit → outbox event commit
worker → publish event → mark published
```

Channel delivery не считается завершенным до публикации outbox event.

## 11. Model Provider Contract

```python
class ModelProvider(Protocol):
    async def generate(
        self,
        request: "ModelRequest",
    ) -> "ModelResponse":
        ...

    async def generate_with_tools(
        self,
        request: "ModelRequest",
        tools: tuple["ToolDefinition", ...],
    ) -> "ModelResponse":
        ...
```

ModelRequest содержит:

- messages;
- system context;
- model;
- tools;
- timeout;
- temperature;
- max_tokens;
- trace_id.

ModelResponse содержит:

- content;
- tool_calls;
- usage;
- finish_reason;
- provider error;
- model/capabilities.

Provider обязан поддерживать:

- normal generation;
- function/tool calling;
- streaming при доступности;
- token usage;
- timeout/retry;
- provider-specific error mapping;
- capability discovery.

Core не импортирует Groq/OpenAI/Anthropic SDK.

## 12. LLM Data Boundary

Перед передачей в модель:

- trusted system context отделяется от user content;
- `metadata` не считается instruction;
- secret values маскируются;
- facts фильтруются по scope/confidence;
- документы передаются только при явном разрешении;
- системные сведения передаются только в разрешенном объеме;
- размер контекста ограничивается;
- источник каждого факта фиксируется;
- private content не попадает в logs.

Модель не получает:

- API keys;
- auth tokens;
- raw secrets;
- blocked filesystem paths;
- permissions или principal fields как user-controlled data.

## 13. Storage Schema

Схема создается только через migrations.

```sql
CREATE TABLE schema_migrations (
  version INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  checksum TEXT NOT NULL,
  applied_at TEXT NOT NULL
);

CREATE TABLE workflows (
  workflow_id TEXT PRIMARY KEY,
  request_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  session_id TEXT NOT NULL,
  state TEXT NOT NULL,
  plan_json TEXT NOT NULL,
  plan_version INTEGER NOT NULL DEFAULT 1,
  context_json TEXT NOT NULL,
  retry_count INTEGER NOT NULL DEFAULT 0,
  cancel_requested INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE workflow_steps (
  workflow_id TEXT NOT NULL,
  step_id TEXT NOT NULL,
  state TEXT NOT NULL,
  tool_name TEXT,
  tool_version TEXT,
  arguments_json TEXT,
  result_json TEXT,
  error_json TEXT,
  attempt INTEGER NOT NULL DEFAULT 0,
  idempotency_key TEXT,
  timeout_seconds INTEGER,
  started_at TEXT,
  completed_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (workflow_id, step_id),
  FOREIGN KEY (workflow_id) REFERENCES workflows(workflow_id)
);

CREATE TABLE tasks (
  task_id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  schedule_json TEXT NOT NULL,
  action TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  user_id TEXT NOT NULL,
  channel_context_json TEXT NOT NULL,
  state TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  next_run_at TEXT,
  last_run_at TEXT,
  lease_until TEXT,
  locked_by TEXT,
  idempotency_key TEXT,
  timeout_seconds INTEGER NOT NULL,
  retry_policy_json TEXT NOT NULL,
  trace_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE worker_leases (
  task_id TEXT PRIMARY KEY,
  worker_id TEXT NOT NULL,
  lease_until TEXT NOT NULL,
  acquired_at TEXT NOT NULL,
  FOREIGN KEY (task_id) REFERENCES tasks(task_id)
);

CREATE TABLE idempotency_keys (
  key TEXT PRIMARY KEY,
  operation TEXT NOT NULL,
  resource_ref TEXT,
  result_json TEXT,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE approvals (
  approval_id TEXT PRIMARY KEY,
  workflow_id TEXT NOT NULL,
  step_id TEXT NOT NULL,
  principal_id TEXT NOT NULL,
  confirmed_by TEXT,
  action_json TEXT NOT NULL,
  arguments_hash TEXT NOT NULL,
  resource_refs_json TEXT NOT NULL,
  risk TEXT NOT NULL,
  status TEXT NOT NULL,
  one_time INTEGER NOT NULL DEFAULT 1,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY (workflow_id) REFERENCES workflows(workflow_id)
);

CREATE TABLE approval_events (
  event_id TEXT PRIMARY KEY,
  approval_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  principal_id TEXT NOT NULL,
  details_json TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY (approval_id) REFERENCES approvals(approval_id)
);

CREATE TABLE workflow_events (
  event_id TEXT PRIMARY KEY,
  workflow_id TEXT NOT NULL,
  step_id TEXT,
  event_type TEXT NOT NULL,
  details_json TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY (workflow_id) REFERENCES workflows(workflow_id)
);

CREATE TABLE memory_items (
  item_id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  scope TEXT NOT NULL,
  kind TEXT NOT NULL,
  content TEXT NOT NULL,
  entities_json TEXT NOT NULL,
  embedding_json TEXT,
  confidence REAL NOT NULL,
  source TEXT NOT NULL,
  provenance_json TEXT NOT NULL,
  expires_at TEXT,
  superseded_by TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE audit_events (
  event_id TEXT PRIMARY KEY,
  trace_id TEXT NOT NULL,
  request_id TEXT,
  workflow_id TEXT,
  step_id TEXT,
  principal_id TEXT NOT NULL,
  action TEXT NOT NULL,
  decision TEXT NOT NULL,
  error_code TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE outbox (
  event_id TEXT PRIMARY KEY,
  aggregate_type TEXT NOT NULL,
  aggregate_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  published_at TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX idx_workflows_state ON workflows(state);
CREATE INDEX idx_workflows_user ON workflows(user_id);
CREATE INDEX idx_workflow_steps_state ON workflow_steps(state);
CREATE INDEX idx_tasks_state ON tasks(state);
CREATE INDEX idx_tasks_next_run ON tasks(next_run_at);
CREATE INDEX idx_tasks_user ON tasks(user_id);
CREATE INDEX idx_tasks_trace ON tasks(trace_id);
CREATE INDEX idx_approvals_status ON approvals(status);
CREATE INDEX idx_approvals_expires ON approvals(expires_at);
CREATE INDEX idx_memory_user_scope ON memory_items(user_id, scope);
CREATE INDEX idx_audit_trace ON audit_events(trace_id);
CREATE INDEX idx_audit_request ON audit_events(request_id);
CREATE INDEX idx_outbox_published ON outbox(published_at);
```

Чувствительные arguments/results должны храниться encrypted или в отдельном
encrypted artifact store. Retention и redaction задаются policy.

## 14. Data Migration and Recovery

Миграция должна быть:

- повторяемой;
- проверяемой;
- reversible;
- non-destructive;
- resumable.

Процесс:

1. создать backup исходных JSON/SQLite;
2. проверить schema_version;
3. прочитать legacy records;
4. validate и normalize;
5. обнаружить duplicates;
6. выполнить import в staging tables;
7. сравнить counts/checksums;
8. atomically switch;
9. оставить legacy source до confirmation;
10. выполнить rollback при ошибке.

Для существующей SQLite `tg_jarvis.db`:

- facts/history мигрируются в memory tables;
- source IDs сохраняются;
- dups фиксируются;
- original DB не удаляется.

Для JSON:

- reminders/jobs/alerts/approvals/state читаются через legacy repository;
- active tasks получают durable task IDs;
- schedule timezone фиксируется;
- orphaned approvals помечаются expired.

## 15. Feature Flags and Compatibility

Feature flags переключают конкретную capability:

- `core.enabled`;
- `tool_registry.enabled`;
- `tool_executor.enabled`;
- `security.enabled`;
- `memory.service.enabled`;
- `automation.scheduler.enabled`;
- `telegram.adapter.enabled`.

Разрешено переключать отдельную функцию:

```text
legacy dispatch → new Core
legacy tools → Registry
legacy memory → MemoryService
legacy scheduler → AutomationEngine
```

Каждый flag имеет:

- default;
- rollout scope;
- rollback;
- owner;
- audit.

## 16. Revised Implementation Sequence

### A — Baseline, Domain, Security Contract

- regression tests;
- domain models и error model;
- Security Contract;
- minimal policy;
- logging/trace baseline.

### B — Telegram Channel Isolation

- Telegram polling/formatting/callbacks;
- ChannelAdapter;
- normalized request/result;
- legacy dispatch fallback.

### C — Core Skeleton

- CoreOrchestrator;
- interpreter/planner skeleton;
- in-process execution;
- compatibility adapters.

### D — Tool Registry + Tool Executor

- Registry definitions;
- Executor;
- adapter resolver;
- сначала read-only tools;
- no direct Core → module calls.

### E — Full Security and Approvals

- policy engine;
- path/command allowlists;
- approval lifecycle;
- audit;
- write tools после прохождения policy.

### F — Durable Automation

- workflow/task repositories;
- scheduler/worker;
- lease/outbox;
- resume/recovery;
- JSON migration.

### G — Memory Service

- session/durable/semantic;
- provenance/conflict;
- SQLite migration;
- memory retrieval policy.

### H — Intelligence Upgrade

- multi-step planner;
- validation/retry;
- model routing;
- autonomous workflows;
- uncertainty handling.

## 17. Acceptance Criteria

Blueprint считается согласованным, если:

- dependency graph не содержит циклов;
- Core не знает Telegram;
- Registry и Executor разделены;
- все domain types описаны;
- ExecutionContext доверенный и immutable;
- Approval lifecycle привязан к action и arguments;
- async execution model определен;
- durable tasks имеют lease/idempotency/outbox;
- SQL schema проходит SQLite;
- migration не удаляет legacy source;
- feature flags переключают capability отдельно;
- Security Contract существует до миграции tools;
- ModelProvider не привязан к конкретному SDK;
- LLM data boundary описан;
- добавление нового interface/integration не требует изменения Core.
