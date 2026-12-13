# 10 — Integrations

## 1. Назначение

Документ описывает функциональные требования подсистемы Integrations.
Он фиксирует способ подключения внешних сервисов к JARVIS без изменения
Core и с обязательным одобрением пользователя.

Основное функциональное требование:

> **Universal Integration & Extensibility**

JARVIS должен иметь возможность интегрироваться практически с любым
цифровым сервисом, устройством или программной системой, если пользователь
хочет предоставить ему доступ.

JARVIS не должен заранее знать интеграцию с каждым сервисом. Он должен
самостоятельно находить поддерживаемый способ взаимодействия, изучать
документацию, определять permissions, запрашивать одобрение, создавать
адаптер, проверять интеграцию и сохранять её как reusable capability.

## 2. Статус и приоритет

- **Implementation Status:** `PARTIALLY_IMPLEMENTED`
- **Priority:** `P1`
- **Current State:** существующие integrations работают как отдельные модули;
- **Target State:** discovery, connection lifecycle и permission control
  работают через общие contracts.

Статус `PARTIALLY_IMPLEMENTED` означает, что provider-neutral runtime,
registry, connection lifecycle, permission, credential storage, REST/GraphQL
adapter и OAuth PKCE contracts реализованы частично. Полный discovery,
Adapter Factory и пользовательский authorization UI остаются в разработке.

## 3. Scope

В scope:

- обнаружение необходимого внешнего сервиса;
- проверка существующего подключения;
- предложение авторизации;
- объяснение запрашиваемых разрешений;
- REST и GraphQL API;
- OAuth 2.0 и другие официальные authorization mechanisms;
- MCP;
- CLI;
- SDK;
- browser automation;
- native OS integrations;
- database connectors;
- собственные API по предоставленной документации;
- secure credential storage;
- token refresh;
- проверка подключения;
- registration integration;
- отключение и отзыв доступа;
- granular permission model;
- resume исходной задачи после подключения.

Вне scope:

- получение паролей аккаунтов;
- обход OAuth/API;
- автоматическое предоставление всех разрешений;
- использование неофициальных endpoints;
- скрытая авторизация;
- отправка или удаление данных без отдельного approval;
- немедленная реализация всех providers.

## 3.1 Universal Integration principle

JARVIS способен осваивать новые способы взаимодействия при наличии:

- официальной документации;
- поддерживаемого API или протокола;
- разрешенного authorization mechanism;
- необходимых permissions;
- доступного runtime/adapter.

Если сервис закрыт, не предоставляет API или требует недоступных разрешений,
JARVIS сообщает об ограничении и не пытается обходить защиту.

## 4. Архитектурные компоненты

```text
JARVIS Core
    │
    ├── Existing Modules
    │   ├── Telegram
    │   ├── Memory
    │   ├── Voice
    │   ├── System
    │   ├── Calendar
    │   └── Tools
    │
    └── Integrations
        ├── Service Discovery
        ├── Connection Manager
        ├── Permission Manager
        ├── Credential Storage
        ├── Integration Registry
        ├── Adapter Factory
        ├── Capability Catalog
        └── Providers / Connectors
            ├── REST / GraphQL
            ├── OAuth
            ├── MCP
            ├── CLI
            ├── SDK
            ├── Browser Automation
            ├── Native OS
            └── Database
```

Компоненты должны быть доступны Core через contracts и не должны создавать
собственную business-logic или дублировать orchestration.

## 5. Service Discovery

### Purpose

Определить, какой внешний сервис необходим для выполнения задачи, и проверить,
доступно ли уже соответствующее подключение.

### User Experience

Пользователь формулирует задачу естественным языком. JARVIS не требует заранее
знать название integration и не показывает техническое меню без необходимости.

Пример:

> «Джарвис, проверь мою почту и найди последние письма от разработчиков Apple».

Если Gmail не подключён, JARVIS объясняет, что для задачи требуется Gmail,
какие разрешения нужны и предлагает подключить сервис.

### Behavior

Service Discovery:

1. анализирует intent исходной задачи;
2. определяет required capabilities;
3. сопоставляет capability с Integration Registry;
4. проверяет существующие connections;
5. проверяет permission scope;
6. определяет, достаточно ли существующего подключения;
7. формирует request на подключение или продолжает исходную задачу;
8. при отсутствии provider ищет официальный способ интеграции;
9. создает или предлагает создать adapter.

### Workflow

```text
task intent
→ required capabilities
→ registry lookup
→ connection lookup
→ permission check
→ execute / request connection
```

### Capabilities

- capability-to-provider mapping;
- provider discovery;
- existing connection lookup;
- scope compatibility check;
- provider availability check;
- fallback provider selection;
- supported mechanism discovery;
- official documentation analysis;
- adapter proposal;
- custom API support;
- explanation of missing capability.

### Limitations

- не выбирает provider без доказанной необходимости;
- не подключает сервис автоматически без одобрения;
- не считает integration доступным при отсутствии permission;
- не использует provider-specific logic в Core;
- не считает сервис подключенным только из-за найденной документации;
- не скрывает отсутствие подключения.

### Security

- discovery не читает credentials;
- provider metadata и capability descriptions trusted;
- user input не определяет provider/permission;
- connection lookup ограничен текущим user;
- audit discovery decision.

### Dependencies

- Intelligence Core;
- Tool Registry;
- Integration Registry;
- Connection Manager;
- Permission Manager;
- Audit.

### Acceptance Criteria

- request requiring Gmail detects Gmail capability;
- existing connection is found before authorization;
- missing connection produces explicit proposal;
- insufficient scope produces scoped connection request;
- unrelated provider is not selected;
- discovery decision recorded in trace.

## 6. Adapter Factory

### Purpose

Создавать reusable adapter для нового supported mechanism без изменения Core.

### Behavior

Adapter Factory:

1. получает provider contract и official documentation;
2. выбирает mechanism: REST, GraphQL, OAuth, MCP, CLI, SDK, browser,
   native или database;
3. создает declarative ToolDefinition;
4. создает или конфигурирует adapter;
5. применяет permission/risk mapping;
6. запускает contract/security tests;
7. сохраняет configuration;
8. регистрирует capability в Catalog.

### Workflow

```text
provider contract
→ mechanism selection
→ schema mapping
→ adapter configuration
→ security mapping
→ contract test
→ health check
→ register
```

### Capabilities

- REST/GraphQL endpoint mapping;
- OAuth scope mapping;
- MCP server registration;
- CLI executable/argument mapping;
- SDK library configuration;
- browser automation profile;
- native OS adapter;
- database connector;
- custom API documentation analysis.

### Limitations

- не генерирует adapter для закрытого или unsupported service;
- не использует browser automation вместо missing official API;
- не добавляет capability без security review;
- не хранит credentials внутри adapter;
- не изменяет Core.

### Security

- generated adapter проходит schema validation;
- every operation mapped to permission/risk;
- secrets supplied by Secret Provider;
- network destinations allowlisted;
- browser automation restricted to approved domain;
- database connector restricted by host/database/schema.
- audit adapter creation.

### Dependencies

- Integration Registry;
- Tool Registry;
- Security Engine;
- Provider Contract;
- Documentation Analyzer;
- Adapter Resolver;
- Contract Tests;
- Credential Storage.

### Acceptance Criteria

- adapter created from declarative contract;
- new mechanism works without Core change;
- generated tool definitions pass schema validation;
- security mapping exists for every operation;
- adapter health check succeeds;
- unsupported mechanism produces explicit limitation.

## 7. Connection Manager

### Purpose

Управлять жизненным циклом подключения внешнего сервиса.

### User Experience

После одобрения JARVIS открывает официальный authorization flow в браузере,
системном OAuth или другом официальном механизме. Пользователь видит,
какой аккаунт и какие разрешения он предоставляет.

### Behavior

Connection Manager:

1. выбирает официальный authorization mechanism;
2. создает authorization session;
3. показывает requested permissions;
4. инициирует OAuth/system authorization;
5. получает authorization code или system grant;
6. обменивает code на tokens;
7. сохраняет credentials;
8. проверяет connection;
9. регистрирует provider;
10. сохраняет reusable configuration;
11. добавляет доступные операции в Capability Catalog;
12. возвращает результат Core.

### Workflow

```text
connection request
→ select provider/mechanism
→ create authorization session
→ user approval
→ official authorization
→ token exchange
→ secure storage
→ verify connection
→ register integration
→ resume original task
```

### Capabilities

- OAuth 2.0 authorization code flow;
- PKCE;
- system authorization mechanisms;
- API-key setup when officially supported;
- REST/GraphQL endpoint setup;
- MCP server setup;
- CLI executable setup;
- SDK/library setup;
- browser automation setup;
- native OS integration setup;
- database connector setup;
- token refresh;
- connection verification;
- revoke/disconnect;
- provider health check;
- reauthorization;
- scope upgrade;
- registration and deregistration.

### Limitations

- не запрашивает пароль аккаунта;
- не обходит OAuth;
- не сохраняет raw credentials в plaintext;
- не использует unofficial API;
- не использует browser automation для обхода отсутствующего API;
- не получает более широкие scopes без отдельного approval;
- не считает token exchange успешным до проверки API;
- не удаляет existing connection при failed reauthorization.

### Security

- state и PKCE обязательны для OAuth;
- redirect URI allowlisted;
- authorization session expires;
- credentials encrypted at rest;
- refresh tokens protected;
- secret provider for credentials;
- revoke on disconnect;
- audit all lifecycle changes;
- no credentials in logs/prompts.

### Dependencies

- Permission Manager;
- Credential Storage;
- Integration Registry;
- Provider Adapter;
- Browser/System Authorization Adapter;
- Secret Provider;
- Audit;
- Core.

### Acceptance Criteria

- official authorization opens only after approval;
- OAuth state mismatch rejected;
- token exchange verified;
- credentials encrypted;
- connection health check succeeds;
- provider registered only after verification;
- failed authorization does not overwrite existing connection;
- disconnect revokes or removes access according to provider policy.

## 8. Permission Manager

### Purpose

Контролировать согласие пользователя и разрешения для подключения и действий.

### User Experience

JARVIS объясняет:

- зачем нужен сервис;
- какие permissions запрашиваются;
- какие данные будут доступны;
- можно ли использовать чтение без отправки;
- какие действия требуют отдельного approval.

Пользователь одобряет подключение и отдельные опасные действия.

### Behavior

Permission Manager разделяет:

- connection approval;
- capability permission;
- action approval;
- scoped grant;
- grant expiry;
- revocation.

### Workflow

```text
required capability
→ permission description
→ connection approval
→ provider authorization
→ scoped grant
→ action approval when required
→ execute
```

### Capabilities

- read/write/send/delete permission separation;
- least-privilege scopes;
- connection approval;
- action approval;
- grant expiry;
- revocation;
- permission inspection;
- scope upgrade approval;
- exact action/arguments approval.

### Limitations

- Gmail read не означает send/delete;
- connection approval не является action approval;
- approval не переиспользуется после изменения arguments;
- no broad permission inferred from provider;
- no approval reuse across principal;
- no permission escalation from LLM output.

### Security

- high/critical actions require explicit approval;
- approval bound to exact action and arguments;
- permission grant server-side;
- one-time approval for dangerous action;
- revoked grant immediately denied;
- audit permission and approval events.

### Dependencies

- Security Engine;
- Approval Lifecycle;
- Integration Registry;
- Credential Storage;
- Channel Gateway;
- Audit.

### Acceptance Criteria

- read-only Gmail connection cannot send;
- send requires separate approval;
- changed arguments invalidate approval;
- rejected/expired approval cannot execute;
- revoke removes capability immediately;
- permission explanation matches actual provider scopes.

## 9. Credential Storage

### Purpose

Безопасно хранить credentials и обеспечивать rotation/revocation.

### Behavior

- credentials stored in encrypted secret provider;
- access token and refresh token separated;
- provider/account identifiers stored as metadata;
- secret values never in prompt/log;
- rotation and refresh are auditable;
- disconnect removes or revokes credentials according to policy.

### Workflow

```text
token exchange
→ encrypt
→ store
→ verify
→ refresh when needed
→ rotate/revoke
→ audit
```

### Capabilities

- encrypted storage;
- secret provider abstraction;
- token refresh;
- rotation;
- revoke;
- access policy;
- retention policy;
- backup/recovery.

### Limitations

- no plaintext credential file;
- no credential in domain model;
- no credential in ToolDefinition;
- no credential in telemetry;
- no export without explicit permission.

### Security

- least-privilege secret access;
- encryption key separated from data;
- redaction;
- restricted recovery;
- audit secret access;
- no direct user/LLM access.

### Dependencies

- Secret Provider;
- Encryption;
- Connection Manager;
- Audit;
- Storage.

### Acceptance Criteria

- credentials encrypted at rest;
- secret value absent from logs;
- refresh succeeds;
- revoke removes provider access;
- backup restore preserves encrypted credentials;
- direct credential read denied to Core/LLM.

## 10. Integration Registry

### Purpose

Хранить доступные providers, capabilities, scopes и adapter contracts.

### Behavior

Registry содержит declarative provider metadata:

- provider ID;
- supported capabilities;
- authorization mechanism;
- required/optional scopes;
- permission mapping;
- adapter resolver;
- availability;
- status;
- deprecation.

### Workflow

```text
provider definition
→ validate
→ register
→ discover
→ authorize
→ invoke
→ health check
→ deprecate
```

### Capabilities

- provider discovery;
- capability lookup;
- versioning;
- status;
- scope metadata;
- adapter resolver;
- health;
- compatibility aliases.

### Limitations

- Registry не содержит credentials;
- Registry не выполняет provider call;
- unknown provider denied;
- provider metadata не может escalate permission.

### Security

- provider definitions trusted;
- schema validation;
- permission mapping verified;
- provider status audited;
- third-party provider isolated.

### Dependencies

- Tool Registry;
- Provider Adapters;
- Security Engine;
- Config;
- Audit.

### Acceptance Criteria

- provider discovered by capability;
- unknown provider rejected;
- provider metadata schema valid;
- adapter resolver maps provider to implementation;
- provider registration requires verified connection.

## 11. Supported service families

The following families are examples, not a fixed provider list.

### Облачные сервисы

- Google Drive, Dropbox, OneDrive, iCloud;
- provider-specific OAuth/API;
- read/write/delete scopes;
- official endpoint and SDK only.

### Почта и коммуникации

- Gmail, Outlook, Telegram, Discord, Slack;
- read/search/send/delete permissions separated;
- send/delete require action approval.

### Календарь и задачи

- Apple Calendar, Google Calendar, Outlook Calendar;
- Notion, Todoist;
- read/write/delete permission separated;
- system authorization or OAuth.

### Разработка

- GitHub, GitLab, Bitbucket, Jira;
- repository/issue/PR/workflow scopes;
- merge, force push, close/delete critical.

### Умный дом

- Home Assistant, Apple Home, Philips Hue;
- local API, native integration or official SDK;
- device control requires explicit permission;
- unsafe device action requires approval.

### Финансы

- банковские API и финансовые платформы;
- only official API and user-authorized scopes;
- read-only by default;
- payment/transfer always separate approval;
- provider restrictions respected.

### Локальные системы

- macOS/Windows applications;
- CLI tools;
- databases;
- local servers;
- native and SDK adapters;
- allowed executable/path/database policy.

### Собственные API

- user provides documentation, endpoint and credentials;
- JARVIS analyzes documentation;
- adapter created only if supported mechanism exists;
- endpoint/schema validated before registration.

## 12. End-to-end example

User request:

> «Джарвис, проверь мою почту и найди последние письма от разработчиков Apple».

```text
1. Core interprets required capability: email.read.
2. Service Discovery identifies Gmail provider.
3. Registry lookup: Gmail provider not registered.
4. Discovery finds official Gmail API and OAuth mechanism.
5. Permission Manager explains read-only scope.
6. Core asks user to approve connection.
7. Connection Manager opens official Google OAuth.
8. User approves Google account and scopes.
9. Tokens exchanged and encrypted.
10. Adapter Factory creates Gmail adapter from provider contract.
11. Connection health check succeeds.
12. Gmail registered in Integration Registry.
13. Available operations added to Capability Catalog.
14. Core resumes original task.
15. Gmail search executes with read permission.
16. Result returned to user.
```

Если user rejects:

- original task remains pending or is cancelled;
- no credentials created;
- rejection recorded;
- no provider registration.

## 13. Failure handling

Failures:

- provider unavailable;
- authorization rejected;
- OAuth state mismatch;
- token exchange failed;
- scope insufficient;
- connection verification failed;
- token refresh failed;
- provider revoked access;
- credential storage failed;
- connection already exists.

Behavior:

- explicit machine-readable error;
- no silent fallback;
- existing connection preserved;
- retry only for temporary errors;
- user informed;
- original task remains resumable;
- audit event created.

## 14. Status model

Connection states:

```text
discovered
→ proposed
→ awaiting_approval
→ authorizing
→ exchanging
→ verifying
→ connected
→ refreshing
→ disconnected
→ revoked
→ failed
```

Approval states:

```text
pending
→ approved / rejected / expired / cancelled
```

## 15. Security guarantees

- no password collection;
- official authorization only;
- no broad OAuth scopes;
- connection approval separate from action approval;
- credentials encrypted;
- no secret in prompt/log;
- exact action/arguments approval;
- revoke/disconnect supported;
- audit lifecycle;
- fail closed;
- provider unavailable does not bypass policy.

## 16. Acceptance Criteria

### Discovery

- missing provider detected;
- existing connection discovered;
- insufficient scope detected;
- provider selection explained;
- no unrelated provider selected.

### Connection

- official OAuth/system flow opened after approval;
- state/PKCE validated;
- token exchange verified;
- credential encrypted;
- connection health check succeeds;
- provider registered after verification.

### Permission

- read/send/delete scopes separated;
- connection approval separate from action approval;
- changed arguments invalidate approval;
- revoked scope denied;
- permission explanation matches provider.

### Recovery

- failed connection does not overwrite existing connection;
- original task resumes after successful connection;
- rejected connection leaves no credential;
- token refresh/revoke tested;
- restart restores connection state.

### Architecture

- Core not provider-specific;
- new provider added without Core change;
- Integration Registry and Tool Registry connected;
- provider adapter has contract tests;
- no credentials in domain models or prompts.

## 17. Связь с другими документами

- `01 — System Architecture & Runtime` — runtime и orchestration;
- `docs/06 — Security & Permission Model` — permission/risk/approval;
- `docs/09 — Integrations & Capability Catalog` — provider catalog;
- `docs/04 — JARVIS Implementation Blueprint` — contracts и migration;
- `docs/05 — Development & Migration Plan` — этапы реализации;
- `docs/07 — Testing & Quality Strategy` — acceptance и security tests.
