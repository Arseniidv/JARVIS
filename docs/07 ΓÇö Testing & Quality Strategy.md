# 07 — Testing & Quality Strategy

## 1. Назначение

Документ определяет тестовую стратегию JARVIS V2.0 и критерии качества
для постепенного рефакторинга.

## 2. Test pyramid

```text
Acceptance / end-to-end
Integration / contract
Unit
```

Основной акцент:

- unit — pure logic;
- contract — interfaces и schemas;
- integration — реальные adapters/repositories;
- regression — существующие Telegram-сценарии;
- acceptance — пользовательский результат.

## 3. Unit tests

### Core

- intent classification;
- plan creation;
- dependency ordering;
- expected result validation;
- retry decision;
- cancellation;
- resume.

### Tool system

- schema validation;
- registry lookup;
- version resolution;
- executor timeout;
- retry policy;
- idempotency;
- output validation.

### Security

- permission allow/deny;
- risk classification;
- path normalization;
- symlink escape;
- shell allowlist;
- approval exact-match;
- expiry.

### Memory

- scope isolation;
- fact dedup;
- conflict resolution;
- provenance;
- confidence filter;
- forget.

### Automation

- schedule parsing;
- lease expiry;
- retry;
- orphan recovery;
- recurrence;
- timezone.

## 4. Contract tests

Контракты:

- `ChannelAdapter`;
- `Orchestrator`;
- `ToolRegistry`;
- `ToolExecutor`;
- `MemoryService`;
- `AutomationEngine`;
- `SecurityEngine`;
- `ModelProvider`;
- repositories.

Contract test проверяет:

- input/output shape;
- error mapping;
- timeout;
- cancellation;
- immutability;
- schema version;
- no direct runtime dependency.

## 5. Integration tests

### Core → Tool

- Core creates plan;
- Registry resolves tool;
- Executor authorizes and invokes adapter;
- output validates;
- trace/audit records created.

### Core → Security

- low-risk read allowed;
- medium policy decision;
- high/critical approval;
- denied action no side effect.

### Core → Memory

- context retrieval;
- fact store/update;
- scope filtering;
- provenance.

### Automation → Core

- task invokes RequestHandler;
- task state changes;
- retry/resume;
- outbox event.

### Telegram → Core

- update normalization;
- reply context;
- voice/audio;
- callbacks;
- file delivery;
- formatting.

## 6. Regression suite

Обязательные сценарии:

- `/help`, `/start`;
- `/mem`, `/disk`, `/top`, `/uptime`;
- `/git status/log/diff`;
- `/cd`, `/pwd`, `/ls`, `/cat`, `/find`, `/get`;
- `/build`;
- `/plan`, `/event`;
- `/remind`, `/reminders`;
- `/job add/list/off/on/run`;
- `/alerts`;
- `/remember`, `/forget`, `/memory`, `/graph`;
- `/search`, `/raw`;
- voice toggle;
- document summary;
- natural Russian intents;
- LLM-first fallback;
- unknown command/error response.

Regression tests фиксируют:

- exact command semantics;
- output shape;
- side effects;
- error behavior;
- Telegram UX;
- file path restrictions.

## 7. Acceptance tests

Acceptance test описывает пользовательский результат:

```text
Given: user request
When: JARVIS executes
Then: expected answer/artifact/action
And: security/audit/trace recorded
And: no unexpected side effect
```

Примеры:

- «поставь напоминание через 30 минут»;
- «найди файл X и пришли»;
- «создай событие завтра в 15:00»;
- «собери проект»;
- «запомни факт»;
- «каждое утро дай сводку».

## 8. Failure and recovery tests

- process crash during tool call;
- process crash after side effect before state update;
- lease expiration;
- unknown external outcome;
- duplicate retry;
- approval expiry;
- model provider timeout;
- tool timeout;
- invalid tool output;
- corrupt JSON;
- migration interruption;
- rollback.

## 9. Security tests

- prompt injection;
- metadata principal override;
- path traversal;
- symlink escape;
- blocked secret path;
- shell command injection;
- approval argument mutation;
- cross-user approval reuse;
- secret leakage in logs;
- MCP malicious output;
- overlong context.

## 10. Performance tests

Измеряются:

- request latency;
- tool latency;
- model provider latency;
- memory retrieval;
- scheduler lag;
- concurrent requests;
- Telegram delivery;
- SQLite migration time.

Baseline:

- p50/p95/p99;
- error rate;
- retry rate;
- approval rate;
- worker throughput;
- memory growth.

## 11. Test environment

- local SQLite;
- fake model provider;
- fake channel adapter;
- fake external APIs;
- temp directories;
- clock injection;
- UUID injection;
- process crash harness;
- deterministic time.

Тесты не используют реальные:

- Telegram production token;
- API keys;
- личные файлы;
- production calendar;
- реальную почту.

## 12. Quality gates

Каждый PR:

- unit/contract tests green;
- changed regression tests green;
- no direct dependency violation;
- no secret in diff;
- no broad exception catch;
- no silent failure;
- lint/type-check green;
- migration test green, если затронут storage.

Release gate:

- full regression green;
- security tests green;
- migration/rollback green;
- no unresolved critical bugs;
- telemetry available;
- feature flag configured.

## 13. Coverage policy

Coverage — вспомогательный показатель, не цель.

Обязательное покрытие:

- state transitions;
- security deny paths;
- error mapping;
- retry/idempotency;
- migration;
- approval lifecycle;
- cancellation;
- all existing commands.

## 14. Test organization

```text
tests/
├── unit/
├── contract/
├── integration/
├── regression/
├── acceptance/
├── security/
├── performance/
└── fixtures/
```

## 15. Definition of Done

Изменение считается завершенным, когда:

- behavior documented;
- tests added for changed behavior;
- existing behavior preserved;
- failure paths tested;
- security policy tested;
- observability asserted;
- rollback tested;
- test suite green.

