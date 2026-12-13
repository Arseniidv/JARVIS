# 08 — Infrastructure & Operations

## 1. Назначение

Документ описывает конфигурацию, хранение, logging, monitoring, deployment,
backup и recovery JARVIS V2.0.

## 2. Runtime model

Начальный runtime — один Python-процесс:

- Telegram polling;
- Core;
- tool adapters;
- automation scheduler;
- worker;
- memory/repositories;
- observability.

Отдельные процессы вводятся только при реальной необходимости:

- automation worker;
- tool executor;
- memory/embedding service;
- API gateway;
- external MCP server.

## 3. Configuration

Typed settings разделяются на:

- environment;
- config file;
- secrets provider;
- feature flags;
- tool configuration;
- policy configuration.

Секреты не записываются в config file с исходным кодом.

`app.py` создает:

- database;
- model provider;
- security engine;
- memory service;
- tool registry/executor;
- core orchestrator;
- automation engine;
- channel gateway.

## 4. Storage

Начальная реализация — SQLite с versioned migrations.

Хранилища:

- workflows/tasks/approvals/audit;
- memory/facts/history/embeddings;
- artifacts;
- outbox;
- idempotency keys;
- worker leases;
- schema migrations.

Repository interfaces не должны зависеть от SQLite.

### Transaction rules

- task state и workflow state обновляются транзакционно;
- outbox event записывается в той же transaction;
- approval decision и execution связываются;
- side effect reconciliation сохраняется;
- migration atomic.

## 5. Migrations

Каждая migration имеет:

- version;
- name;
- checksum;
- applied_at;
- forward SQL;
- rollback/checkpoint;
- test.

Migration:

- non-destructive;
- repeatable;
- resumable;
- backup before switch;
- source retained until confirmation.

## 6. Logging

Structured JSON logs:

- timestamp;
- level;
- `trace_id`;
- `request_id`;
- `workflow_id`;
- `step_id`;
- `user_id` hashed;
- component;
- event;
- duration;
- error code.

Запрещено:

- API keys;
- auth tokens;
- raw secrets;
- private file content;
- full personal messages без opt-in;
- internal absolute paths в user-facing errors.

Diagnostic stack trace хранится отдельно с restricted access.

## 7. Metrics

### Core

- request count/status;
- latency p50/p95/p99;
- plan size;
- completion/failure rate;
- needs_input/approval rate;
- resume count.

### Tools

- invocation count;
- latency;
- error/timeout/retry rate;
- permission deny;
- adapter availability.

### Automation

- scheduler lag;
- ready/running/failed;
- lease expiry;
- orphan recovery;
- duplicate prevention;
- outbox backlog.

### Memory

- retrieval latency;
- hit count;
- confidence distribution;
- conflict/update/forget.

### Models

- provider availability;
- token usage;
- latency;
- error/retry;
- model routing.

## 8. Alerts

Alerts:

- repeated Core failure;
- tool timeout spike;
- Security deny spike;
- scheduler lag;
- orphaned tasks;
- outbox backlog;
- database locked/corrupt;
- disk full;
- model/provider unavailable;
- approval backlog;
- sensitive data redaction failure.

Alert cooldown и deduplication обязательны.

## 9. Backup and restore

Backup:

- SQLite database;
- artifact store;
- configuration (без secrets);
- schema version;
- legacy source;
- encryption keys separately.

Restore:

1. stop new writes;
2. verify backup;
3. restore database/artifacts;
4. verify schema/checksum;
5. run recovery;
6. resume tasks;
7. verify active reminders/jobs;
8. re-enable channels.

## 10. Recovery

При restart:

- load durable workflow/task state;
- recover expired leases;
- resume pending steps;
- restore approval decisions;
- reconcile unknown side effects;
- replay outbox;
- notify channel через gateway.

При database failure:

- fail closed for write operations;
- preserve read-only diagnostics;
- no silent fallback;
- alert operator;
- retain legacy source.

## 11. Graceful shutdown

Shutdown sequence:

1. stop accepting new channel events;
2. stop scheduler admission;
3. cancel new work;
4. wait active tasks until deadline;
5. persist workflow/task state;
6. release leases;
7. flush telemetry/audit;
8. close database/providers;
9. exit.

## 12. Health checks

### Liveness

- process alive;
- event loop responsive;
- scheduler heartbeat.

### Readiness

- database accessible;
- migrations current;
- model provider available;
- security policy loaded;
- tool registry loaded;
- channel transport available.

### Dependency health

- Telegram API;
- Groq/OpenAI/Anthropic;
- web/MCP;
- filesystem;
- Apple Calendar;
- local whisper.

## 13. Deployment

Начальный deployment — локальный macOS process или launch daemon.

Требования:

- stable working directory;
- config path;
- cache/database path;
- logs path;
- permissions;
- restart policy;
- backup schedule;
- environment isolation.

Распределенный deployment допустим только после подтверждения real need.

## 14. Incident response

При incident:

1. stop write tools;
2. preserve trace/audit;
3. isolate affected capability;
4. rollback feature flag;
5. restore from backup;
6. reconcile side effects;
7. notify user;
8. write postmortem.

## 15. Operations acceptance criteria

- migration has backup/rollback;
- health/readiness defined;
- logs structured/redacted;
- metrics and alerts available;
- recovery after process restart tested;
- graceful shutdown tested;
- secrets excluded from config/log;
- restore procedure tested.

