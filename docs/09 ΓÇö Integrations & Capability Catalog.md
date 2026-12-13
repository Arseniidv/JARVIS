# 09 — Integrations & Capability Catalog

## 1. Назначение

Документ определяет каталог возможностей JARVIS и правила подключения
интеграций через Tool Registry/MCP.

Новая интеграция не должна изменять Core.

## 2. Catalog principles

- stable capability name;
- versioned ToolDefinition;
- input/output schema;
- permission/risk;
- adapter resolver;
- availability;
- retry/idempotency;
- audit/telemetry;
- compatibility alias;
- deprecation policy.

## 3. Capability categories

### 3.1 Core/system

- system status;
- CPU/RAM/disk;
- uptime;
- process monitoring;
- cleanup;
- notifications;
- resource alerts.

### 3.2 Filesystem

- resolve path;
- list/read;
- find;
- copy/move/rename;
- create/delete;
- duplicate detection;
- file transfer;
- document extraction.

### 3.3 Developer

- Git status/log/diff;
- pull/push/commit;
- branch;
- build Swift/Rust/Node;
- test run;
- logs;
- project analysis;
- code edit/refactor;
- PR/Issue integration.

### 3.4 Calendar/time

- current time/date;
- reminders;
- alarms;
- recurring reminders;
- Apple Calendar;
- Google Calendar;
- schedule view;
- free slots;
- conflict warning.

### 3.5 Web/information

- web search;
- URL fetch;
- documentation search;
- news/scientific search;
- source comparison;
- fact checking;
- summarization;
- monitoring changes.

### 3.6 Documents

- TXT/Markdown;
- PDF;
- DOCX;
- XLSX;
- PPTX;
- create/edit/convert;
- table/image extraction;
- document summary/comparison.

### 3.7 Voice/multimodal

- voice STT;
- voice TTS;
- language detection;
- image analysis;
- OCR;
- screenshot/chart/diagram analysis;
- video/audio extraction;
- image generation/editing.

### 3.8 Communication

- Telegram messages/topics/routing;
- email read/search/draft/send approval;
- attachment search;
- other messenger APIs;
- notification management.

### 3.9 Finance

- income/expense;
- categorization;
- budgets;
- reports;
- subscriptions;
- currency conversion;
- financial goals.

### 3.10 Travel/geography

- weather;
- location search;
- routes;
- travel planning;
- hotels/transport;
- timezone.

### 3.11 Automation

- scheduled tasks;
- reminders;
- alerts;
- monitors;
- autonomous workflows;
- recurring operations;
- report generation.

### 3.12 Memory/knowledge

- fact store;
- history;
- semantic retrieval;
- graph;
- conflict resolution;
- memory export/delete.

## 4. Integration lifecycle

```text
proposal
→ definition
→ schema validation
→ security review
→ adapter implementation
→ contract tests
→ feature flag
→ rollout
→ monitor
→ deprecate/remove
```

Каждая интеграция должна иметь:

- owner;
- scope;
- permission;
- risk;
- availability;
- timeout;
- retry;
- idempotency;
- secrets;
- test strategy;
- rollback.

## 5. MCP integrations

MCP adapter:

- loads declared tools;
- validates schemas;
- maps MCP errors;
- applies timeout;
- applies Security;
- records audit;
- isolates server output;
- supports server health.

MCP server не получает:

- full system prompt;
- unscoped permissions;
- secret values;
- unrelated user memory.

## 6. Integration examples

### GitHub

Capabilities:

- repository read;
- issue read/write;
- PR read/write;
- commit/status;
- CI check;
- branch update.

Risk:

- read low;
- comment medium;
- merge/close high;
- force push/branch delete critical.

### Gmail

- read/search low;
- draft medium;
- send high;
- delete critical.

### Google/Apple Calendar

- read low;
- create/update medium;
- delete high.

### Google Drive/Dropbox

- read low;
- upload/update medium;
- delete high.

### Notion

- read low;
- create/update medium;
- delete high.

### OpenWeather

- read low;
- no write.

### Local AI model

- generation;
- embedding;
- capability discovery;
- privacy routing.

## 7. Capability definition

```text
ToolDefinition {
  name
  version
  category
  description
  input_schema
  output_schema
  permission
  risk_level
  timeout
  retry_policy
  idempotency
  availability
  adapter_resolver_key
}
```

Runtime adapter не хранится в definition.

## 8. Compatibility aliases

Legacy command может иметь aliases:

- `/git` → `git.execute`;
- `/find` → `filesystem.find`;
- `/build` → `developer.build`;
- `/remind` → `time.reminder.create`;
- `/search` → `web.search`.

Alias:

- имеет deprecation status;
- ведет к canonical tool;
- сохраняет old output adapter;
- не создает отдельную policy.

## 9. Capability rollout

Для новой capability:

1. definition;
2. read-only mode;
3. contract tests;
4. security review;
5. feature flag;
6. limited user rollout;
7. metrics;
8. write mode;
9. general availability.

Write capability не включается до прохождения Security/Approval.

## 10. Capability catalog maintenance

Catalog хранит:

- canonical name;
- version;
- status;
- owner;
- docs;
- permission/risk;
- examples;
- deprecation;
- replacement;
- compatibility aliases.

Catalog генерируется из ToolDefinition и не редактируется вручную.

## 11. Capability acceptance criteria

- integration uses ToolDefinition;
- no direct Core change;
- input/output schemas validated;
- Security policy defined;
- adapter contract tested;
- feature flag and rollback;
- observability/audit;
- MCP isolation;
- docs/catalog updated.

