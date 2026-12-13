# 04 — JARVIS Implementation Blueprint V1.1

## 1. Назначение

Этот документ уточняет `04 — JARVIS Implementation Blueprint` для первого
реализуемого архитектурного узла:

- Intelligence Core;
- Tool Registry / Tool Executor;
- Integration Registry;
- Connection Manager;
- Governance как обязательная граница выполнения.

V1.1 не требует переписывания текущего проекта. Он определяет контракты,
порядок их внедрения и правила совместимости с существующими `tgbot/tools.py`,
`tgbot/integrations/*`, `tgbot/governance/*` и Telegram runtime.

## 2. Текущий фундамент и целевой контракт

Текущие реализации уже дают полезный baseline:

- `tgbot/domain/contracts.py` содержит `RequestHandler`;
- `tgbot/security/contracts.py` содержит `SecurityEngine`,
  `SecurityContext`, `AuthorizationDecision`, `ExecutionContext`;
- `tgbot/integrations/registry.py` хранит provider metadata и connection
  state;
- `tgbot/integrations/connection.py` реализует connection proposal,
  approval, authorization и disconnect;
- `tgbot/integrations/runtime.py` проверяет connection, scope и approval,
  затем вызывает adapter;
- `tgbot/governance/*` реализует authority, approval и audit.

В V1.1 эти реализации считаются compatibility implementations. Их можно
переиспользовать, но их прямые зависимости не должны становиться публичным
контрактом Core.

Целевая граница:

```text
Channel Adapter
       │ UserRequest
       ▼
Intelligence Core
       │ capability query / proposed invocation
       ▼
Tool Registry  ──►  Tool Executor
                        │
                        ├──► Governance / Security
                        │
                        └──► Adapter Resolver
                                  │
                                  ├──► local tool adapter
                                  └──► Integration Runtime
                                           │
                                           ├──► Integration Registry
                                           └──► Connection Manager
```

Core не импортирует provider-specific integration code. Core не получает
credentials и не вызывает external adapter напрямую.

## 3. Кто принимает решения

### 3.1 Intelligence Core

Core принимает бизнес-решения:

- интерпретирует request;
- определяет intent и недостающие данные;
- выбирает capability;
- формирует plan;
- решает, нужен ли уточняющий вопрос;
- решает, нужен ли approval;
- адаптирует план после результата;
- формирует channel-independent `CoreResult`.

Core не принимает security decision:

- он не определяет permission;
- он не понижает risk;
- он не проверяет secret/path/endpoint;
- он не расходует approval;
- он не выполняет external call.

### 3.2 Tool Registry

Registry отвечает за discovery и декларативное описание:

- найти capability;
- вернуть immutable `ToolDefinition`;
- проверить совместимость версии;
- сообщить availability;
- предоставить provider-neutral capability metadata.

Registry не вызывает tool и не принимает решение о разрешении.

### 3.3 Tool Executor

Executor является единственной точкой запуска tool:

- валидирует input;
- вызывает Governance/Security;
- получает adapter;
- применяет timeout/cancellation;
- выполняет разрешенный retry;
- валидирует output;
- создает `ToolResult`;
- записывает audit/telemetry.

Executor не интерпретирует user request и не меняет план.

### 3.4 Integration Registry

Integration Registry хранит provider metadata:

- provider ID;
- mechanism;
- capabilities;
- operations;
- required scopes;
- adapter key;
- availability;
- version/status.

Registry не хранит credentials и не вызывает provider. Он публикует
provider capabilities в Tool Registry, но Core не обращается к нему
напрямую.

### 3.5 Connection Manager

Connection Manager управляет lifecycle подключения:

- propose connection;
- получить connection approval;
- создать authorization session;
- сохранить credentials через Credential Store;
- проверить connection;
- refresh/revoke/disconnect;
- вернуть connection status.

Connection Manager не запускает tool и не выдает permission для опасного
действия. Connection approval и action approval — отдельные согласования.

### 3.6 Governance

Governance — обязательная граница перед каждым execution:

```text
Core proposes action
→ ToolExecutor validates invocation
→ Governance authorizes principal/action/context
→ approval consumed if required
→ adapter invoked
→ result/audit returned
```

Governance не зависит от LLM output и channel metadata.

## 4. Основной поток данных

```text
1. Channel Adapter → UserRequest
2. Core → interpret(request)
3. Core → ToolRegistry.discover(capability)
4. ToolRegistry → ToolDefinition
5. Core → create proposed ToolInvocation
6. ToolExecutor → Governance.authorize(...)
7. Governance → allow / deny / approval_required
8. ToolExecutor → AdapterResolver.resolve(tool_name, version)
9. Adapter → local system or Integration Runtime
10. Integration Runtime → ConnectionManager / CredentialStore
11. ToolExecutor → ToolResult
12. Core → adapt plan / result / approval / needs_input
13. Core → CoreResult
14. Channel Adapter → user-facing response
```

Если connection отсутствует, ToolExecutor не выполняет external call и
возвращает `ToolResult` с `connection_requirement`. Core формирует
`CoreResult` с предложением подключения. Это не считается permission denial.

Если action требует approval, Governance возвращает `approval_required`.
Core формирует approval request. Подтверждение не передается в ToolExecutor
как произвольный пользовательский флаг: Executor получает durable
`approval_id`, который Governance проверяет и расходует.

## 5. Контракты

### 5.1 Core-facing contract

Существующий `RequestHandler` остается compatibility contract:

```python
class RequestHandler(Protocol):
    async def handle(
        self,
        request: UserRequest | AutomationRequest,
    ) -> CoreResult:
        ...
```

Core не должен зависеть от конкретного channel или provider.

### 5.2 Tool Registry contract

```python
class ToolRegistry(Protocol):
    async def discover(
        self,
        query: CapabilityQuery,
    ) -> tuple[ToolDefinition, ...]:
        ...

    async def resolve(
        self,
        name: str,
        version: str | None = None,
    ) -> ToolDefinition:
        ...

    async def register(
        self,
        definition: ToolDefinition,
    ) -> None:
        ...
```

`CapabilityQuery` содержит capability name, optional version, required
permission и availability filter. Registry не принимает `user_id`:
доступность capability и разрешение — разные вопросы.

`ToolDefinition` остается декларативным и сериализуемым. Runtime adapter
не хранится внутри definition.

### 5.3 Tool Executor contract

Сохраняется совместимый метод:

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

Для migration executor может принимать `ToolInvocation`, но public contract
должен сохранять `invoke(name, arguments, context)` до завершения перехода.

Executor обязан:

- проверить `context.principal`, `request_id`, `workflow_id`, `step_id`;
- получить immutable `ToolDefinition`;
- вызвать Governance;
- проверить approval;
- применить deadline/cancellation;
- вызвать adapter;
- сопоставить adapter error в `JarvisError`;
- вернуть `ToolResult`.

`ToolExecutor` не должен принимать `approval_required` или `permissions`
из LLM/user metadata.

### 5.4 Adapter Resolver contract

```python
class AdapterResolver(Protocol):
    async def resolve(
        self,
        name: str,
        version: str,
    ) -> ToolAdapter:
        ...
```

Adapter resolver сопоставляет `tool_name/version` с runtime implementation.
Для integration capability он возвращает integration bridge, а не provider
adapter напрямую.

### 5.5 Integration Registry contract

```python
class IntegrationRegistry(Protocol):
    async def get_provider(
        self,
        provider_id: str,
    ) -> ProviderDefinition:
        ...

    async def find_by_capability(
        self,
        capability: str,
    ) -> tuple[ProviderDefinition, ...]:
        ...

    async def publish(
        self,
        provider: ProviderDefinition,
    ) -> tuple[IntegrationCapabilityPublication, ...]:
        ...
```

`IntegrationCapabilityPublication` содержит:

- provider ID;
- capability name;
- operation;
- permission mapping;
- risk;
- adapter key;
- availability;
- schema references.

Publishing не изменяет Core. Tool Registry получает publication через
dedicated publisher/adapter.

### 5.6 Connection Manager contract

```python
class ConnectionManager(Protocol):
    async def propose(
        self,
        *,
        principal: Principal,
        provider_id: str,
        scopes: frozenset[str],
    ) -> ConnectionProposal:
        ...

    async def approve(
        self,
        *,
        proposal_id: str,
        principal: Principal,
    ) -> Connection:
        ...

    async def complete(
        self,
        *,
        principal: Principal,
        provider_id: str,
        authorization_result: AuthorizationResult,
    ) -> Connection:
        ...

    async def disconnect(
        self,
        *,
        principal: Principal,
        provider_id: str,
    ) -> None:
        ...
```

Connection Manager не принимает raw credentials в Core contract.
AuthorizationResult является opaque/validated object, созданный
authorization adapter.

### 5.7 Governance contract

Существующий `SecurityEngine.authorize(...)` остается минимальным contract.
Для tool execution дополнительно используется durable approval manager:

```python
class GovernanceEngine(Protocol):
    async def authorize(
        self,
        context: ExecutionContext,
        action: Action,
    ) -> AuthorizationDecision:
        ...

    async def consume_approval(
        self,
        *,
        approval_id: str,
        principal: Principal,
        action: Action,
    ) -> bool:
        ...
```

Governance проверяет exact action/arguments, principal, risk, permission,
deadline, approval state и audit.

## 6. Передаваемые данные

### 6.1 Core → Tool Registry

Core передает только capability query:

- capability name;
- requested version;
- required result type;
- availability filter.

Core не передает provider-specific URL, credentials или permission.

### 6.2 Tool Registry → Core

Registry передает immutable `ToolDefinition`:

- name/version;
- description;
- input/output schema;
- permission;
- risk;
- timeout;
- retry policy;
- idempotency policy;
- availability.

Для integration capability definition содержит opaque `adapter_key`, но не
provider credentials.

### 6.3 Core → Tool Executor

Core передает proposed invocation:

- tool name/version;
- arguments;
- trusted `ExecutionContext`;
- workflow/step IDs;
- idempotency key;
- deadline.

Core не передает `permissions`, `principal` или approval decision как
пользовательские данные. Эти поля создаются доверенным channel/security
runtime.

### 6.4 Tool Executor → Adapter

Adapter получает:

- validated arguments;
- trusted `ExecutionContext`;
- operation metadata;
- bounded timeout/cancellation.

Adapter не получает full system prompt, unrelated memory или raw secrets.
Credential Store предоставляет credential только integration runtime.

### 6.5 Integration Registry → Tool Registry

Publisher передает:

- provider ID;
- capability and operation;
- schema;
- permission/risk mapping;
- adapter key;
- availability.

Tool Registry не получает credentials и не получает mutable provider config.

### 6.6 Connection Manager → Core

Connection Manager возвращает:

- proposal ID;
- provider ID;
- requested scopes;
- mechanism;
- status;
- expiry;
- human-readable explanation.

Core не получает credential values.

## 7. Границы ответственности

| Вопрос | Ответственный компонент |
|---|---|
| Какой intent и capability нужны? | Core |
| Какая capability существует? | Tool Registry |
| Можно ли выполнить действие? | Governance |
| Кто запускает tool? | Tool Executor |
| Как вызвать local adapter? | Adapter Resolver |
| Какой provider поддерживает capability? | Integration Registry |
| Подключен ли provider? | Connection Manager |
| Есть ли credential? | Credential Store через Integration Runtime |
| Нужна ли connection approval? | Connection Manager |
| Нужен ли action approval? | Governance |
| Как повторить действие? | Tool Executor + retry policy |
| Как изменить план? | Core |
| Как сформировать ответ? | Core + Channel Adapter |

## 8. Governance и два типа согласования

### 8.1 Connection approval

Connection approval означает:

- пользователь согласен подключить provider;
- provider получит указанные scopes;
- credential будет сохранен;
- connection может быть использован для разрешенных operations.

Connection approval не означает, что dangerous action разрешен.

### 8.2 Action approval

Action approval означает:

- конкретный `workflow_id` и `step_id`;
- конкретный capability;
- exact arguments hash;
- resource refs;
- risk;
- expiry;
- one-time/reusable policy.

Изменение arguments делает approval недействительным.

### 8.3 Порядок

```text
connection required
→ connection approval
→ authorization / verification
→ provider connected
→ action proposed
→ governance authorization
→ action approval if required
→ execute
→ audit
```

Для read-only provider capability connection approval может быть достаточным,
если provider scope уже является read-only и policy это разрешает.

## 9. Ошибки и повторные попытки

### 9.1 Error mapping

Все adapter failures преобразуются в `JarvisError`:

- `validation_error`;
- `permission_denied`;
- `approval_required`;
- `connection_required`;
- `connection_not_connected`;
- `connection_expired`;
- `timeout`;
- `temporary_failure`;
- `external_unavailable`;
- `conflict`;
- `invalid_result`;
- `cancelled`.

`IntegrationError` остается compatibility error и маппится в `JarvisError`
на границе integration adapter.

### 9.2 Retry

Retry выполняет только Tool Executor.

Retry допустим только если:

- ошибка `temporary_failure` или `timeout`;
- операция идемпотентна либо есть idempotency key;
- deadline не истек;
- retry policy tool definition разрешает retry;
- cancellation не запрошен.

Невосстановимый error возвращается Core. Core может:

- запросить уточнение;
- изменить plan;
- перейти к fallback capability;
- вернуть failed result.

Core не должен повторять invocation произвольным способом.

### 9.3 Unknown external outcome

Для необратимой операции:

- неизвестный provider outcome не считается success;
- retry не выполняется;
- ToolResult содержит `reconciliation_required`;
- Core сохраняет workflow;
- пользователь получает безопасный status.

## 10. Асинхронность

Target runtime — `asyncio`. `RequestHandler`, `ToolExecutor`,
`ToolRegistry`, `ConnectionManager` и `SecurityEngine` асинхронны.

Текущий `IntegrationRuntime` синхронный. До migration:

- он вызывается из async integration bridge через `asyncio.to_thread`;
- timeout и cancellation проверяются до и после thread call;
- sync-only adapter не становится public Core contract;
- sync и async calls не смешиваются внутри одной chain.

В будущем integration adapter должен иметь async `invoke`.

## 11. Структура Python-пакетов

Целевая структура:

```text
tgbot/
  domain/
    contracts.py
    requests.py
    results.py
    security.py
    errors.py
    immutable.py

  core/
    contracts.py
    orchestrator.py
    interpreter.py
    planner.py
    decision_engine.py
    memory_access.py
    recovery.py

  tools/
    contracts.py
    registry.py
    executor.py
    resolver.py
    retry.py
    adapters/
      local.py
      integration.py

  integrations/
    contracts.py
    registry.py
    publisher.py
    connection.py
    credentials.py
    permissions.py
    runtime.py
    adapters.py
    oauth.py

  governance/
    contracts.py
    engine.py
    approvals.py
    audit.py
    policy.py

  channels/
    contracts.py
    gateway.py
    telegram/

  app.py
```

Новые файлы добавляются без удаления legacy:

- `tgbot/core/contracts.py`;
- `tgbot/tools/contracts.py`;
- `tgbot/tools/registry.py`;
- `tgbot/tools/executor.py`;
- `tgbot/tools/resolver.py`;
- `tgbot/integrations/contracts.py`;
- `tgbot/integrations/publisher.py`;
- `tgbot/governance/contracts.py`.

`app.py` остается composition root. Только composition root создает
registry, executor, security engine, connection manager и integration
runtime.

## 12. Порядок миграции

### Phase 0 — Contract freeze

Цель:

- согласовать interfaces;
- добавить contract tests;
- не подключать новые runtime components.

Результат:

- `RequestHandler`, `SecurityEngine`, `ToolExecutor` runtime-checkable;
- `ToolDefinition` и `ToolResult` immutable;
- `IntegrationRegistry` и `ConnectionManager` имеют protocol adapters;
- существующие 64 tests остаются green.

### Phase 1 — Compatibility adapters

Цель:

- сделать legacy implementations доступными через новые protocols.

Шаги:

1. `tgbot/tools.py` остается compatibility facade.
2. `run_tool(...)` делегирует `ToolExecutor` через adapter.
3. `IntegrationRuntime` оборачивается `IntegrationToolAdapter`.
4. `IntegrationRegistry` реализует provider metadata contract.
5. `ConnectionManager` реализует lifecycle contract.

Rollback:

- feature flag переключает legacy `run_tool`;
- новые adapters не вызываются без feature flag.

### Phase 2 — Tool Registry

Цель:

- перенести read-only capabilities в Registry.

Порядок:

1. `system_status`;
2. `get_time`;
3. `get_weather`;
4. `find_file`.

Acceptance:

- Core не вызывает module functions;
- definitions проходят schema validation;
- Registry discover/resolve покрыт contract tests;
- legacy tool remains fallback.

### Phase 3 — Tool Executor и Governance

Цель:

- один execution path для всех tools.

Шаги:

1. Executor вызывает `SecurityEngine`.
2. Executor применяет timeout/cancellation.
3. Executor валидирует input/output.
4. Executor maps errors.
5. Governance audit записывает trace/request/step.

Write tools подключаются только после прохождения policy.

### Phase 4 — Integration publication

Цель:

- интеграции предоставляют capabilities Tool Registry.

Шаги:

1. `ProviderDefinition` → `IntegrationCapabilityPublication`.
2. Publisher registers ToolDefinition.
3. `IntegrationToolAdapter` resolves provider/operation.
4. Connection status проверяется через Connection Manager.
5. Credentials читаются только Integration Runtime.

Core не получает provider-specific metadata.

### Phase 5 — Connection lifecycle

Цель:

- подключение и action approval разделены.

Шаги:

1. Core получает `connection_required`;
2. Core вызывает Connection Manager через его protocol contract;
3. proposal/authorization/verification сохраняются;
4. provider registration происходит только после verification;
5. original workflow resumes после connection.

Connection approval не расходует action approval.

### Phase 6 — Async migration

Цель:

- убрать sync-only execution из async chain.

Шаги:

1. `IntegrationRuntime` вызывается через `to_thread`;
2. async integration adapters добавляются по одному;
3. sync adapter остается compatibility implementation;
4. timeout/cancellation проверяются до и после I/O.

### Phase 7 — Write tools и integrations

Цель:

- безопасно включить side effects.

Порядок:

1. explicit policy;
2. exact approval;
3. idempotency;
4. audit;
5. feature flag;
6. limited rollout;
7. rollback.

Write capability не включается без Governance.

## 13. Feature flags

Каждый migration step имеет отдельный flag:

- `core.enabled`;
- `tool_registry.enabled`;
- `tool_executor.enabled`;
- `integration_publisher.enabled`;
- `connection_manager.enabled`;
- `governance.strict_enabled`;
- `integration.async_enabled`.

Flag должен содержать:

- default;
- rollout scope;
- rollback behavior;
- owner;
- audit event.

Для write/critical actions fallback на legacy path запрещен.

## 14. Acceptance criteria

V1.1 считается реализованным, когда:

- Core не импортирует Telegram, provider-specific integration или credentials;
- Core получает capabilities только через Tool Registry;
- Integration Registry публикует capabilities через publisher;
- Tool Executor — единственная точка запуска tool;
- каждый tool call проходит Governance;
- connection approval и action approval разделены;
- connection required не считается permission denied;
- errors имеют machine-readable `JarvisError` code;
- retry выполняется только по policy;
- timeout/cancellation проверяются до и после external call;
- `IntegrationRuntime` не получает full Core context;
- async/sync boundary явно изолирован;
- existing Telegram behavior preserved;
- existing tests remain green;
- new contract tests cover all four component boundaries.

## 15. Контрактные тесты

Минимальный набор:

1. Core cannot call tool adapter directly.
2. Registry discover returns immutable definitions.
3. Executor denies unknown tool.
4. Executor calls Governance before adapter.
5. Governance denies missing principal/permission.
6. Approval exact-match rejects changed arguments.
7. Connection approval does not authorize dangerous action.
8. Missing connection returns `connection_required`.
9. Integration publication creates ToolDefinition without credentials.
10. Integration error maps to `JarvisError`.
11. Retry occurs only for temporary/idempotent operation.
12. Deadline/cancellation prevents adapter invocation.
13. Legacy `run_tool` and Telegram path remain compatible.

## 16. Решения, закрепленные V1.1

1. Core — единая точка бизнес-решений.
2. Tool Executor — единственная точка запуска tools.
3. Tool Registry — Core-facing catalog capabilities.
4. Integration Registry — provider metadata, не Core-facing catalog.
5. Connection Manager управляет lifecycle, но не executes actions.
6. Governance — обязательная граница перед execution.
7. Connection approval и action approval — отдельные согласования.
8. Core не получает credentials или provider-specific runtime.
9. Integration capability публикуется в Tool Registry.
10. Existing integrations migrate через compatibility adapters.
11. Async target, sync compatibility только через `to_thread`.
12. Retry выполняется Executor, plan adaptation — Core.
13. Legacy behavior сохраняется через feature flags до regression green.
