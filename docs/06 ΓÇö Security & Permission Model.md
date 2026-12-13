# 06 — Security & Permission Model

## 1. Назначение

Документ определяет Security Engine, permissions, risk levels, approvals,
защиту данных и audit для JARVIS V2.0.

Security применяется ко всем операциям: пользовательским, фоновым,
автономным и внутренним.

## 2. Security principles

- deny by default;
- least privilege;
- explicit trust boundary;
- policy before execution;
- approval for risky actions;
- immutable audit;
- secrets never enter prompts/logs;
- user-controlled input never defines principal/permissions;
- no alternate bypass around policy.

## 3. Trust boundaries

### Trusted

- `app.py` composition root;
- Security Engine;
- validated channel identity;
- policy configuration;
- server-side permission grants;
- durable approval records.

### Untrusted

- user text;
- attachment content;
- reply context;
- channel metadata;
- LLM output;
- MCP tool output;
- external API response;
- arbitrary file content.

`Principal` создается доверенным channel adapter и проверяется Security.
LLM или user metadata не могут изменять principal, permissions или scope.

## 4. Principal и context

```text
Principal {
  principal_id
  kind
  trusted_channel
  user_id
  session_id
}

SecurityContext {
  principal
  trace_id
  request_id
  workflow_id
  step_id
  policy_scope
}
```

`ExecutionContext` содержит:

- trusted principal;
- permissions из Security;
- idempotency key;
- deadline;
- cancellation token.

## 5. Permission model

Permission имеет формат:

```text
<domain>.<resource>.<operation>
```

Примеры:

- `system.read`;
- `filesystem.read`;
- `filesystem.delete`;
- `git.read`;
- `git.write`;
- `calendar.read`;
- `calendar.write`;
- `communication.telegram.send`;
- `memory.read`;
- `memory.write`;
- `model.generate`;
- `integration.github.read`.

Permission grant содержит:

- principal;
- permission;
- scope;
- risk;
- expiration;
- approval requirement;
- source;
- audit ID.

Unknown permission → deny.

## 6. Risk levels

| Risk | Примеры | Требование |
|---|---|---|
| Low | чтение, поиск, status | permission |
| Medium | локальное изменение, calendar create | permission; policy-dependent approval |
| High | delete, send, git push, system change | explicit approval |
| Critical | irreversible delete, secrets, finance, root/system | explicit approval + short TTL + audit |

Risk определяется ToolDefinition и может повышаться Security policy.
Нельзя снижать risk из user input или LLM output.

## 7. Authorization flow

```text
request
→ resolve trusted principal
→ validate action/schema
→ resolve permission
→ validate resource/arguments
→ classify risk
→ evaluate policy
→ approval decision
→ audit
→ execute or deny
```

`AuthorizationDecision` содержит:

- allow;
- deny_reason;
- approval_required;
- permissions;
- scope;
- expires_at;
- audit_id.

## 8. Approval lifecycle

```text
pending
  ├── approved
  ├── rejected
  ├── expired
  └── cancelled
```

Approval привязан к:

- workflow ID;
- step ID;
- principal;
- exact action;
- arguments hash;
- resource refs;
- risk;
- expiry;
- one-time flag.

Изменение аргументов делает approval недействительным.
Approval не передается другому principal.
One-time approval расходуется при execution.

## 9. Filesystem policy

Allowed roots:

- `$HOME`;
- `/tmp`;
- `/Volumes`.

Blocked paths:

- `.ssh`;
- `.gnupg`;
- `.aws`;
- `.kube`;
- `telegram_bot.env`;
- secret/config files по policy.

Правила:

- resolve/normalize path до проверки;
- запрещать symlink escape;
- запрещать prefix collision;
- read/write/delete имеют разные permissions;
- recursive delete требует critical approval;
- blocked path всегда deny.

## 10. Shell policy

Запрещено:

- raw shell string из user/LLM;
- `shell=True`;
- command chaining;
- arbitrary `rm -rf`;
- dynamic command construction;
- unknown executable;
- environment override без policy.

Разрешено:

- allowlisted executable;
- fixed argument schema;
- structured argv;
- cwd в allowed root;
- timeout;
- output limits;
- audit.

## 11. External integrations

Для MCP/API/integration:

- разрешен только declared endpoint;
- credentials хранятся в secret provider;
- outbound URL проверяется;
- SSRF protection;
- rate limits;
- response schema validation;
- redaction;
- provider errors map в `JarvisError`.

Third-party MCP tool получает только минимальный `ExecutionContext`.

## 12. Data protection

### Secrets

- secrets не хранятся в domain models;
- secrets не передаются в prompt;
- secrets не попадают в logs;
- secret provider обязан поддерживать rotation;
- ошибки не раскрывают secret value.

### Personal data

- memory retrieval ограничен scope;
- documents передаются модели только при разрешенном policy;
- private content не попадает в telemetry;
- artifact retention задается policy;
- user может удалить данные;
- export/import требует audit.

### Redaction

Redaction применяется к:

- logs;
- audit details;
- tool output;
- model prompt;
- error details;
- stored arguments/results.

## 13. Audit

Каждое security decision сохраняет:

- `event_id`;
- `trace_id`;
- `request_id`;
- `workflow_id`;
- `step_id`;
- `principal_id`;
- `action`;
- `permission`;
- `risk`;
- `decision`;
- `approval_id`;
- `error_code`;
- `created_at`.

Audit должен быть append-only.
Изменение audit record запрещено.

## 14. Security failure behavior

- Security failure → deny;
- unknown tool → deny;
- invalid schema → deny;
- approval expired → deny;
- missing principal → deny;
- missing permission → deny;
- unknown resource → deny;
- timeout → fail closed;
- policy unavailable → deny for medium/high/critical.

Security error не раскрывает internal path, secret или policy details.

## 15. Agent limits

Autonomous agent ограничивается:

- max iterations;
- max duration;
- max tool calls;
- allowed tools;
- allowed data scope;
- per-user concurrency;
- approval для high/critical;
- emergency cancel.

Agent не получает broad permission автоматически.

## 16. Security acceptance criteria

- every operation проходит Security;
- unknown permission denied;
- write tools require policy;
- high/critical requires approval;
- approval exact-match;
- filesystem and shell escapes blocked;
- secrets absent from prompt/log;
- audit immutable;
- security failure fail closed;
- channel metadata cannot override principal.

