# 03 — Memory & Automation Architecture

## 1. Назначение

Документ описывает Memory Service и Automation Engine: уровни памяти,
контроль контекста, долговременное хранение, фоновые задачи и автономные
процессы.

## 2. Memory Service

Memory Service отвечает за получение, сохранение, обновление и удаление
информации о пользователе и выполненных задачах.

### 2.1 Уровни памяти

#### Session Memory

Краткосрочный контекст текущего диалога:

- последние сообщения;
- pending request;
- промежуточные tool results;
- временные переменные;
- reply context;
- текущий workflow.

Session Memory хранится до завершения сессии или до явного reset.

#### Working Memory

Контекст активной задачи:

- plan;
- completed/pending steps;
- результаты инструментов;
- ограничения;
- approvals;
- измененный план.

Working Memory является частью workflow state.

#### Durable Memory

Долгосрочные факты о пользователе:

- предпочтения;
- профессиональные навыки;
- проекты;
- цели;
- решения;
- важные события;
- часто используемые команды.

#### Semantic Memory

Смысловой индекс:

- embeddings;
- связи фактов;
- темы;
- повторяющиеся паттерны;
- похожие решения;
- релевантные прошлые задачи.

#### Provenance / Audit Memory

Происхождение информации:

- source;
- timestamp;
- confidence;
- extraction method;
- conversation/task ID;
- validation status;
- superseded-by relation.

### 2.2 Memory operations

- `get_context(query, scope, limit)`;
- `store_fact(fact, provenance)`;
- `update_fact(id, fact, reason)`;
- `forget(match, scope)`;
- `search_semantic(query)`;
- `link_entities`;
- `resolve_conflict`;
- `expire`;
- `export/import`.

### 2.3 Правила записи

- факты записываются только с provenance;
- повторяющийся факт не создается дважды;
- противоречивый факт требует update или explicit resolution;
- устаревший факт не удаляется без audit;
- временные данные не попадают в durable memory;
- пользователь может удалить отдельный факт или всю память;
- sensitive facts требуют ограниченного scope.

### 2.4 Retrieval

Core запрашивает память через:

```text
MemoryQuery {
  query
  session_id
  user_id
  scopes
  required_facts
  max_items
  min_confidence
}
```

Результат содержит факт, confidence, source и provenance.

### 2.5 Совместимость

Текущие `/remember`, `/forget`, `/memory`, `/graph` сохраняются как adapters.
Существующая SQLite БД мигрируется в новые таблицы через versioned migration.

## 3. Automation Engine

Automation Engine выполняет фоновые и автономные задачи независимо от
Telegram ingress.

### 3.1 Типы задач

- interval;
- daily/weekly schedule;
- once;
- reminder;
- alert;
- monitor;
- autonomous agent run;
- chained workflow.

### 3.2 Task state machine

```text
created
  → scheduled
  → ready
  → leased
  → running
      → awaiting_approval
      → retrying
      → completed
      → failed
      → cancelled
      → expired
```

### 3.3 Durable task record

```text
Task {
  task_id
  kind
  schedule
  action
  user_id
  channel_context
  state
  attempts
  next_run_at
  last_run_at
  timeout
  retry_policy
  payload
  trace_id
}
```

### 3.4 Scheduler

Scheduler:

- получает ready tasks;
- применяет lease/lock;
- запускает worker;
- обновляет state;
- выполняет retry;
- обеспечивает не более одного execution для same task/lease;
- восстанавливает orphaned tasks.

В начальном варианте scheduler может быть частью Python-процесса. Но его
state должен быть durable и не зависеть от памяти процесса.

### 3.5 Worker

Worker вызывает общий `RequestHandler` contract с `AutomationRequest`.
Реализация contract — Core Orchestrator, предоставляемый composition root.

- task ID;
- user/session context;
- action;
- policy scope;
- timeout;
- retry count.

Worker не импортирует CoreOrchestrator и не содержит Telegram-specific
delivery.

### 3.6 Notifications

После выполнения CoreResult передается Channel Gateway.

Notification:

- может быть отложена;
- может быть объединена в digest;
- не должна изменять task state;
- проходит Security/notification policy.

## 4. Autonomous agents

Autonomous agent — специальный workflow Core:

1. создать план;
2. разбить задачу на подзадачи;
3. выбрать tools;
4. выполнить шаг;
5. проверить result;
6. изменить план при препятствии;
7. повторить ограниченное число раз;
8. запросить approval;
9. сохранить state;
10. сформировать отчет.

Обязательные ограничения:

- max iterations;
- max duration;
- max tool calls;
- allowed tools;
- allowed data scope;
- approval для high/critical actions;
- emergency cancel.

## 5. Retry, resume и recovery

### Retry

Retry применяется только к:

- temporary_failure;
- timeout;
- external unavailable.

Нельзя повторять:

- необратимое действие;
- отправку сообщения;
- удаление;
- финансовую операцию;
- действие без idempotency key.

### Resume

После перезапуска:

- scheduler восстанавливает pending tasks;
- Core восстанавливает workflow;
- completed steps не выполняются повторно;
- pending steps продолжаются;
- approval decisions восстанавливаются;
- orphaned running task переводится в retry/recovery.

### Cancel

Cancel token должен быть проверяемым на каждом step.

## 6. Хранение

Memory и Automation используют repositories:

- `MemoryRepository`;
- `SessionRepository`;
- `WorkflowRepository`;
- `TaskRepository`;
- `ApprovalRepository`;
- `AuditRepository`.

На текущем этапе реализации допустим SQLite. В интерфейсах не должно быть
прямой зависимости от SQLite.

## 7. Консистентность

- task state и workflow state обновляются транзакционно;
- tool side effect не может считаться завершенным до записи результата;
- при unknown outcome выполняется reconciliation;
- idempotency key предотвращает повторное side effect;
- approval и execution связываются одним task/step ID.

## 8. Текущая миграция

Существующие JSON-файлы:

- `tg_reminders.json`;
- `tg_jobs.json`;
- `tg_alerts.json`;
- `tg_approvals.json`;
- `tg_bot_state.json`.

Миграция:

1. чтение legacy JSON;
2. преобразование в durable records;
3. проверка дубликатов;
4. backup;
5. atomic import;
6. включение нового scheduler;
7. rollback на legacy adapter.

SQLite `tg_jarvis.db` мигрируется в memory tables с сохранением history/facts.

## 9. Критерии готовности

- Memory разделяет session, working, durable, semantic и provenance.
- Core получает context через Memory Service, а не через прямую БД.
- Automation не зависит от Telegram.
- Task resume работает после перезапуска.
- Невозможны duplicate side effects при retry.
- Approval и execution связаны audit record.
- Autonomous agent ограничен временем, итерациями и tools.
- Legacy JSON/SQLite мигрируются без потери активных задач.
