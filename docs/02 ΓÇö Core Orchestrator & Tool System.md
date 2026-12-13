# 02 — Core Orchestrator & Tool System

## 1. Назначение

Документ описывает Intelligence Core и Tool Registry: как JARVIS принимает
решение, планирует работу, вызывает инструменты, проверяет результат и
возобновляет незавершенные процессы.

## 2. Intelligence Core

Core — единая точка принятия решений. Он не знает деталей Telegram или
конкретных внешних API.

### 2.1 Основные функции

- распознавание intent;
- уточнение неоднозначного запроса;
- получение контекста из Memory Service;
- построение плана;
- выбор tools;
- выполнение шагов;
- проверка результатов;
- retry и изменение плана;
- request approval;
- формирование ответа;
- сохранение workflow state.

### 2.2 Вход и выход

Вход — `UserRequest` или `AutomationRequest`.

Выход — `CoreResult`:

- `status`;
- `answer`;
- `artifacts`;
- `next_actions`;
- `pending_input`;
- `approval_requests`;
- `trace_id`;
- `error`.

### 2.3 State machine

```text
received
  → interpreting
  → planning
  → executing
      → awaiting_input
      → awaiting_approval
      → retrying
      → completed
      → failed
      → cancelled
```

Каждый переход сохраняется в durable workflow store.

## 3. Pipeline выполнения

1. **Normalize:** привести вход к единому request model.
2. **Authorize:** выполнить базовую проверку Security Engine.
3. **Interpret:** определить intent и необходимые данные.
4. **Context:** получить relevant memory и session context.
5. **Plan:** создать последовательность шагов.
6. **Policy check:** проверить риск и permissions каждого шага.
7. **Execute:** вызвать tool через Registry.
8. **Validate:** проверить schema, семантику и side effects.
9. **Adapt:** retry, изменить план или запросить уточнение.
10. **Persist:** сохранить промежуточный и финальный state.
11. **Respond:** сформировать channel-independent результат.

## 4. Планирование

План состоит из отдельных шагов:

```text
Step {
  step_id
  capability
  arguments
  expected_result
  permission
  timeout
  retry_policy
  depends_on
  compensation
}
```

Правила:

- простой запрос может выполняться без явного многошагового плана;
- сложный запрос разбивается на независимые и зависимые шаги;
- каждый шаг должен иметь проверяемый expected result;
- критические операции требуют approval;
- план может изменяться после получения результата.

## 5. Tool Registry и Tool Executor

Tool Registry — хранилище и поиск декларативных capability.
Tool Executor — безопасное выполнение capability.

### 5.1 Tool contract

```text
ToolDefinition {
  name
  version
  description
  input_schema
  output_schema
  permission
  risk_level
  timeout
  retry_policy
  idempotency
  adapter_resolver_key
  availability
}
```

### 5.2 Tool lifecycle

```text
register → validate → discover → resolve_adapter
→ authorize → invoke → validate_output → observe → return
```

Registry обязан:

- валидировать декларативное определение;
- контролировать доступность tool;
- выдавать immutable definition;
- разрешать поиск по имени, версии и capability.

Executor обязан:

- проверять schema входа;
- применять Security policy;
- применять timeout;
- выполнять retry только для разрешенных ошибок;
- проверять idempotency;
- валидировать output;
- маскировать секреты;
- записывать audit и telemetry.

Runtime adapter не хранится внутри ToolDefinition. Adapter resolver сопоставляет
tool name/version с реализацией.

### 5.3 Категории tools

- `read` — чтение состояния;
- `write` — изменение локальных данных;
- `external` — сетевой/API-вызов;
- `system` — macOS/system operations;
- `communication` — Telegram/email/messages;
- `generation` — текст, изображение, документ;
- `agent` — вложенный автономный workflow.

## 6. Security в Tool System

Перед вызовом tool Security Engine проверяет:

- user/session permissions;
- tool permission;
- risk level;
- аргументы;
- filesystem paths;
- shell commands;
- external destinations;
- approval state;
- rate/time limits.

Риск:

- `low`: чтение без side effects;
- `medium`: локальное изменение;
- `high`: удаление, отправка, финансовые или системные изменения;
- `critical`: необратимое действие или доступ к секретам.

High/critical операции требуют явного approval, если не существует заранее
выданного scoped permission.

## 7. Ошибки и retry

Типы ошибок:

- `validation_error`;
- `permission_denied`;
- `approval_required`;
- `timeout`;
- `temporary_failure`;
- `external_unavailable`;
- `conflict`;
- `invalid_result`;
- `cancelled`.

Retry допустим только для `temporary_failure` и `timeout`, если операция
идемпотентна или существует безопасный replay key.

Невосстановимая ошибка должна содержать:

- human-readable explanation;
- machine-readable code;
- failed step;
- возможность повторить или изменить план.

## 8. Tool adapters

Adapter реализует только доступ к внешней системе:

- macOS command adapter;
- filesystem adapter;
- Apple Calendar adapter;
- web adapter;
- Telegram adapter;
- Git adapter;
- MCP adapter;
- future API integrations.

Adapter не должен принимать бизнес-решение. Он возвращает `ToolResult`.

## 9. Модели и routing

Core может использовать несколько моделей:

- быстрый локальный/облачный model для intent;
- основная reasoning-модель;
- специализированная модель для документов/изображений;
- локальная модель для приватных операций.

Routing определяется:

- сложностью задачи;
- приватностью;
- latency;
- стоимостью;
- доступностью;
- требованиями к точности.

Модель не должна быть жестко встроена в tool adapters.

## 10. Уточнения и approvals

Core должен различать:

- `needs_input`: данных недостаточно;
- `requires_approval`: действие допустимо, но требует подтверждения;
- `blocked`: операция запрещена policy;
- `failed`: выполнение не удалось.

Approval хранит:

- request и step ID;
- действие и аргументы;
- риск;
- срок жизни;
- выбранное решение;
- audit record.

## 11. Resume и отмена

Durable workflow state содержит:

- исходный request;
- plan;
- completed steps;
- pending steps;
- tool outputs;
- approval decisions;
- retry counter;
- cancel token.

После перезапуска Core восстанавливает workflow и продолжает с первого
невыполненного шага.

## 12. Совместимость с текущей системой

Текущие slash-команды и regex-интенты переводятся в compatibility adapters:

- `/mem`, `/disk`, `/git`, `/find`, `/build`;
- `/remind`, `/event`, `/job`;
- естественные русскоязычные intent routes.

Adapter преобразует старый вызов в `UserRequest`, а `CoreResult` — в текущее
Telegram-представление.

## 13. Критерии готовности

- Core не импортирует Telegram.
- Все tools вызываются через Registry.
- Все вызовы проходят Security.
- Существует schema для входа и выхода каждого tool.
- Ошибки имеют machine-readable code.
- Workflow восстанавливается после перезапуска.
- Один и тот же Core может обслуживать Telegram и новый interface.

