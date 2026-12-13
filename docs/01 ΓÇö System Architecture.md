# 01 — System Architecture

## 1. Назначение

JARVIS V2.0 — персональная интеллектуальная система управления информацией,
задачами, устройствами и цифровой средой. Основной язык реализации на текущем
этапе — Python.

Документ описывает целевую архитектуру до рефакторинга. Он фиксирует границы
подсистем, потоки данных, правила зависимости и требования к расширяемости.

## 2. Базовые решения

1. Telegram — первый интерфейс, но не часть бизнес-логики.
2. Python — основной язык реализации на текущем этапе.
3. Intelligence Core — единая точка принятия решений.
4. Tool Registry — единый механизм подключения и выполнения инструментов.
5. Memory Service — отдельная подсистема с несколькими уровнями памяти.
6. Automation Engine — независимая система фонового выполнения.
7. Security Engine — обязательный контроль всех операций.
8. Новые интерфейсы и интеграции подключаются без изменения ядра.

## 3. Архитектурные принципы

- **Interface-independent core:** ядро не знает Telegram, macOS UI или конкретный
  канал доставки.
- **One decision point:** запросы пользователя, фоновые задачи и внутренние
  вызовы проходят через Intelligence Core.
- **Capability-based execution:** действие доступно только через Tool Registry.
- **Policy before execution:** Security Engine проверяет каждую операцию до
  вызова инструмента.
- **Durable state:** незавершенные процессы, задачи и approvals сохраняются.
- **Compatibility by adapters:** текущие команды и ответы сохраняются через
  адаптеры, а не дублируются в ядре.
- **Observable execution:** каждый запуск имеет trace, действия, результаты,
  ошибки и время выполнения.
- **Fail explicitly:** ошибки не маскируются success-ответом.

## 4. Системный контекст

```text
Telegram     macOS UI     Voice/API     Other Channels
    │            │            │              │
    └────────────┴────────────┴──────────────┘
                         │
                  Channel Gateway
                         │
                 Intelligence Core
            ┌────────────┼────────────┐
            │            │            │
Tool Registry/Executor  Memory Service  Automation Engine
            │            │            │
            └──── Security Engine ───┘
                         │
            Observability / Audit / Storage
```

## 5. Основные компоненты

### 5.1 Channel Gateway

Нормализует входные сообщения разных интерфейсов в `UserRequest`.

Ответственность:

- получение событий;
- идентификация пользователя и сессии;
- преобразование текста, голоса, изображений и документов;
- доставка структурированного результата обратно в канал;
- сохранение UX-поведения конкретного интерфейса.

Channel Gateway не принимает решения о выполнении действий.

### 5.2 Intelligence Core

Единая точка принятия решений. Подробный контракт описан в документе
`02 — Core Orchestrator & Tool System`.

Core:

- интерпретирует намерение;
- собирает необходимый контекст;
- строит план;
- вызывает инструменты;
- проверяет результаты;
- запрашивает уточнение или approval;
- формирует итоговый ответ;
- сохраняет состояние незавершенной работы.

### 5.3 Tool Registry и Tool Executor

Tool Registry хранит декларативные определения и выполняет поиск capability.
Tool Executor проверяет security, валидирует вход и выход, вызывает adapter,
применяет timeout/retry и формирует ToolResult.

Каждый tool имеет:

- стабильное имя и версию;
- JSON Schema входа и выхода;
- permission level;
- timeout и retry policy;
- idempotency key;
- ссылка на adapter resolver;
- метаданные для audit и observability.

### 5.4 Memory Service

Отдельная подсистема хранения и получения контекста. Уровни памяти и правила
доступа описаны в документе `03 — Memory & Automation Architecture`.

### 5.5 Automation Engine

Независимая подсистема фонового выполнения:

- scheduled jobs;
- reminders;
- alerts;
- recurring tasks;
- autonomous agent runs;
- retry и resume.

Automation Engine вызывает общий `RequestHandler` contract, который реализует
Core. Automation не импортирует реализацию Orchestrator и не содержит
Telegram-специфичную логику.

Точные этапы миграции описаны в `05 — Development & Migration Plan`.

### 5.6 Security Engine

Обязательный policy layer для всех операций.

Проверяет:

- identity и user/session scope;
- разрешения tool;
- risk level;
- пути, команды и внешние ресурсы;
- необходимость подтверждения;
- лимиты времени и количества действий;
- audit trail.

Security Engine применяется как к пользовательским запросам, так и к
автоматическим задачам. Permission/risk/approval model описан в
`06 — Security & Permission Model`.

### 5.7 Observability & Audit

Единый журнал выполнения:

- request/trace ID;
- correlation и session ID;
- выбранный intent/model;
- план и шаги;
- tool calls и результаты;
- approvals;
- ошибки и retry;
- latency и token/API usage;
- финальный результат.

Секреты и пользовательские данные в logs должны маскироваться.

## 6. Основные потоки

### 6.1 Пользовательский запрос

```text
Channel → UserRequest → Security pre-check → Core
Core → Memory context → plan → Tool Registry
Tool Registry → Tool Executor → Security policy → adapter → result
result → Core validation → Memory update → response
response → Channel Gateway → channel-specific output
```

### 6.2 Фоновая задача

```text
Automation Engine → durable task → RequestHandler contract
RequestHandler → Core implementation
Core → plan/tool calls → result
Core → task state update → notification
```

### 6.3 Критическая операция

```text
Core → risk classification → Security Engine
Security Engine → approval required → Channel Gateway
user decision → Security Engine → execute or deny
```

## 7. Контракты подсистем

### UserRequest

- `request_id`
- `user_id`
- `session_id`
- `channel`
- `content`
- `attachments`
- `reply_context`
- `preferences`
- `metadata`

### CoreResult

- `request_id`
- `status`: completed, needs_input, requires_approval, failed, cancelled
- `answer`
- `artifacts`
- `next_actions`
- `trace_id`
- `error`

### ToolResult

- `tool_name`
- `tool_version`
- `status`
- `output`
- `error`
- `duration_ms`
- `retry_count`
- `side_effects`

## 8. Границы и зависимости

Разрешенные зависимости:

```text
Channel → application contracts → Core
Core → Memory, Tool Registry, Tool Executor, Security
Automation → domain/application contracts
Tool Executor → Security
Adapters → external systems
```

Запрещено:

- Channel импортировать business modules;
- Tool adapter вызывать Core;
- Memory напрямую изменять системное состояние;
- Automation импортировать реализацию Core;
- Automation отправлять сообщения через Telegram-specific API;
- компонент обходить Security Engine.

## 9. Хранение

Минимальный набор:

- relational store для sessions, tasks, approvals, audit и workflow state;
- memory store для facts, history, embeddings и provenance;
- artifact store для файлов и документов;
- configuration store для permissions и integrations.

На текущем этапе допустим SQLite с явными migration. Для production-масштаба
хранилища могут быть заменены через repository interfaces.

## 10. Развертывание V2.0

Начальный вариант — один Python-процесс с отдельными worker-компонентами.
Важны не процессы, а границы модулей.

Впоследствии допустимо вынести:

- Automation Worker;
- Tool Executor;
- Memory/embedding service;
- API Gateway;
- внешние MCP-серверы.

## 11. Стратегия миграции

1. Зафиксировать behavior tests для текущего Telegram UX.
2. Ввести normalized request/result.
3. Вынести Core из `bot.py`.
4. Перевести существующие команды в compatibility adapters.
5. Подключить Tool Registry.
6. Перевести state и scheduler на durable workflow store.
7. Ввести Security и audit.
8. Постепенно заменять JSON/SQLite-реализации через repositories.

До завершения первых четырех шагов новые интеграции не добавляются.

## 12. Критерии готовности архитектуры

- Telegram можно заменить новым channel без изменения Core.
- Каждый tool вызывается только через Registry.
- Любая операция проходит Security Engine.
- Незавершенная задача возобновляется после перезапуска.
- Memory не смешивает session, durable и semantic уровни.
- Каждый запрос имеет trace и audit record.
- Existing Telegram scenarios проходят regression tests.

