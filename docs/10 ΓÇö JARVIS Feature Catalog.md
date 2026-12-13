# 10 — JARVIS Feature Catalog

## 1. Назначение

Документ — функциональная спецификация JARVIS V2.0. Он описывает
пользовательские возможности и связывает их с архитектурой 00–09.

Каталог не заменяет технические документы. Каждая функция должна быть
реализована через Core, Tool Registry, Security и соответствующие adapters.

## 2. Формат функции

Каждая функция описана через:

- **Purpose** — зачем нужна;
- **UX** — как пользователь взаимодействует;
- **Behavior** — ожидаемое поведение;
- **Workflow** — последовательность выполнения;
- **Capabilities** — конкретные возможности;
- **Limitations** — запрещенные или не поддерживаемые действия;
- **Security** — требуемые permissions и approvals;
- **Dependencies** — необходимые компоненты;
- **Acceptance** — критерии проверки.

## 3. Status

- `planned` — функция описана, но не реализована;
- `partial` — часть поведения существует;
- `ready` — функция проходит acceptance;
- `deprecated` — заменяется новой capability.

В этом каталоге функции имеют статус `planned`, если не указано иначе.
Функция `IN-07` описана как `PARTIALLY_IMPLEMENTED` и является отдельным
функциональным требованием с детальной спецификацией в `functional-spec/10`.

## 4. 01 — Intelligence & Conversation

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| IC-01 | Natural conversation | Естественное общение | Текст или голос | Понимает русский и другие языки, сохраняет тон | Normalize → interpret → context → answer | Dialogue, clarification, style adaptation | Не выдумывает факты | Message input; no side effect | Channel, Core, ModelProvider, Memory | Ответ релевантен и не противоречит context |
| IC-02 | Conversation context | Сохранять контекст беседы | Продолжение диалога | Разрешает references и short replies | Session load → resolve → update | Recent messages, reply context, pending input | Не переносит secrets в unrelated session | Session scope | Memory, Core | «да/нет» интерпретируется по предыдущему шагу |
| IC-03 | Intent recognition | Определять намерение | Пользователь пишет естественно | Deterministic route или LLM classification | Normalize → classify → confidence check | Commands, questions, actions, ambiguity | Не выполняет действие при low confidence | Input only | Interpreter, ModelProvider | Intent и confidence записаны в trace |
| IC-04 | Multi-step planning | Выполнять сложные задачи | Один запрос → несколько действий | Создает plan с dependencies | Interpret → plan → policy → execute → validate | Decompose, order, adapt, partial result | Нет бесконечных итераций | Per-step permissions | Core, Planner, ToolExecutor | Plan выполняется и проверяется |
| IC-05 | Ambiguity clarification | Уточнять запрос | Короткий вопрос | Запрашивает только недостающие данные | Detect ambiguity → ask → await input → resume | One-question clarification, defaults | Не спрашивает уже известное | No side effect | Core, Session Memory | Неизвестное поле запрашивается один раз |
| IC-06 | Multi-provider LLM | Использовать разные модели | Невидимо пользователю | Routes model by task/privacy/cost | Request → capabilities → choose → invoke → fallback | Groq/OpenAI/Anthropic/local, tool calling | Не привязывает Core к SDK | Model credentials, data boundary | ModelProvider, Config, Observability | Provider switch без изменения Core |

## 5. 02 — Personal Memory

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| PM-01 | Durable personal memory | Помнить пользователя | `/remember` или естественная команда | Сохраняет facts с provenance | Parse → validate → dedup → store → audit | Preferences, projects, goals, decisions | Не сохраняет временный context | Memory write permission | MemoryService, Repository | Fact доступен после restart |
| PM-02 | Short-term context | Хранить текущий диалог | Автоматически | Использует recent messages и pending state | Session load → retrieve → update | Conversation, reply, temporary vars | Не становится durable без explicit rule | Session scope | Session Memory | Context очищается после reset |
| PM-03 | Preferences and habits | Персонализировать ответы | Пользователь задает предпочтения | Applies style, language, priorities | Store → retrieve → apply → observe | Language, brevity, notification times | Не меняет security policy | Memory read/write | Memory, Core | Preference влияет на ответ |
| PM-04 | Fact and event links | Связывать знания | Автоматически | Extracts entities and links facts | Extract → resolve → link → persist | Graph, related facts, timelines | Не делает необоснованные связи | Memory write | Provenance, SemanticMemory | Связи видны в graph/search |
| PM-05 | Interaction history search | Искать прошлое | «Что мы обсуждали» | Semantic and exact retrieval | Query → scope → retrieve → rank → cite | Date/topic/decision search | Не раскрывает unrelated user | Memory read; scope filter | Memory, Embeddings, Repository | Релевантный факт найден с source |
| PM-06 | Memory conflict resolution | Обновлять и разрешать противоречия | Пользователь подтверждает спорное | Marks superseded fact, keeps audit | Detect → compare → propose → resolve | Update, supersede, merge, forget | Не удаляет source silently | Memory write; user confirmation | MemoryService, Audit | Старый факт не используется |

## 6. 03 — Voice Assistant

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| VA-01 | Voice message recognition | Принимать голос | Telegram voice/audio | STT с fallback | Download → convert → transcribe → normalize | Russian/other languages, language detect | Не принимает необратимый audio | File download; no secret | Telegram, STT, TempStorage | Voice превращается в text |
| VA-02 | Voice responses | Отвечать голосом | Toggle voice mode | TTS and optional text | CoreResult → format → synthesize → deliver | Voice profile, speed, language | Не озвучивает secrets | Channel voice permission | TTS, TelegramAdapter | Voice отправляется и readable |
| VA-03 | Continuous voice dialogue | Разговор без повторного запуска | Голосовой интерфейс | Keeps session and turn context | Listen → STT → Core → TTS → listen | Turn-taking, interruption, context | Нет бесконечного listening без consent | Session; microphone permission | VoiceRuntime, Core, Memory | Последовательные turns связаны |
| VA-04 | Wake word | Активировать голос | Сказать wake word | Local wake detection | Listen → detect → activate → session | Configurable wake word, cooldown | Нет cloud wake без consent | Mic permission, privacy policy | LocalWake, VoiceRuntime | Wake activates only configured phrase |
| VA-05 | Voice without Telegram | Управлять голосом вне Telegram | macOS/voice client | Channel-independent voice adapter | Capture → normalize → Core → output | Local microphone/speaker | Не дублирует Core logic | Channel trust, mic permission | ChannelAdapter, VoiceRuntime | Same Core handles Telegram/voice |
| VA-06 | Voice profiles | Переключать голос | Команда или setting | Applies profile and language | Select → validate → persist → synthesize | Voice, language, rate, style | Не меняет identity/security | User setting | TTS, Config, Memory | Profile persists and applies |

## 7. 04 — Computer Control

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| CC-01 | App launch/close | Управлять приложениями | «Открой/закрой» | Resolves app and executes action | Parse → resolve → policy → invoke → verify | Launch, terminate, restart | Не закрывает protected app silently | App control permission; approval for close | macOS Adapter, ToolExecutor | App state verified |
| CC-02 | Window management | Управлять окнами | «Разверни/перемести» | Manipulates active or named window | Resolve app/window → action → verify | Focus, resize, move, minimize | Не управляет inaccessible UI | UI automation permission | macOS Accessibility, ToolAdapter | Window state changes |
| CC-03 | Files and folders | Работать с файловой системой | Natural command | Safe path resolution | Resolve → policy → operation → verify | List/read/create/copy/move/delete | Нет path escape or blocked secret | Filesystem permission/risk | Filesystem Adapter, Security | Allowed path works; blocked path denied |
| CC-04 | Application UI interaction | Нажимать и вводить в UI | Voice/text instruction | Uses accessibility/UI automation | Observe UI → plan → action → verify | Click, type, menu, shortcut | Не угадывает unsafe destructive UI | UI automation + approval | Accessibility Adapter, Core | Action applied and result verified |
| CC-05 | Terminal commands | Выполнять разрешенные команды | «Выполни» | Structured argv, allowlist | Parse → validate → policy → execute → capture | Allowed executables and args | Нет arbitrary shell string | System critical; approval | Terminal Adapter, Security | Unknown command denied |
| CC-06 | macOS management | Управлять системой | «Включи режим» | Controls approved system settings | Resolve setting → policy → apply → verify | Volume, power, network, devices | Не меняет protected system config | High/Critical permission | macOS Adapter, Security | Setting applied or denied |

## 8. 05 — Autonomous Agent

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| AA-01 | Task decomposition | Разбивать сложную задачу | Один запрос | Creates ordered substeps | Analyze → plan → validate dependencies | Decompose, dependency graph | Нет скрытых steps | Plan policy | Core, Planner | Plan is inspectable |
| AA-02 | Sequential execution | Выполнять steps | Status updates | Executes plan and checks outcomes | Execute → validate → adapt → persist | Ordered/parallel steps | Не превышает limits | Per-step Security | Core, ToolExecutor | Completed steps not repeated |
| AA-03 | Intermediate validation | Проверять промежуточные результаты | Status/partial result | Compares output to expected result | Validate → evidence → decide | Schema/semantic checks | Не считает output valid без check | Tool result policy | Validator, Observability | Invalid result triggers recovery |
| AA-04 | Error retries | Повторять ошибки | Progress/error notice | Retry only repeatable failures | Classify → policy → retry → backoff | Temporary failure, timeout | Нет retry destructive operation | Idempotency required | Recovery, ToolExecutor | Duplicate side effect prevented |
| AA-05 | Crash recovery | Восстанавливать работу | Continue after restart | Restores workflow and pending steps | Load → reconcile → resume → persist | Resume, orphan recovery | Не повторяет unknown side effect | Workflow permissions | WorkflowRepository, Automation | Restart continues at pending step |
| AA-06 | Dangerous action approval | Запрашивать разрешение | Inline/other approval UI | Stops before risky action | Classify → approval → wait → execute/deny | Exact action/args approval | Нет approval reuse after mutation | High/Critical policy | Security, ChannelGateway | Changed args invalidate approval |

## 9. 06 — Automation & Proactivity

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| AP-01 | Reminders | Напоминать в заданное время | «Напомни» | Durable one-time reminder | Parse → schedule → lease → notify | Relative/absolute time, timezone | Нет delivery guarantee before recovery | Reminder permission | Automation, ChannelGateway | Reminder fires once after restart |
| AP-02 | Schedules | Повторять задачи | Daily/weekly/interval | Creates recurring task | Parse recurrence → persist → scheduler | Daily, weekly, interval, once | Нет ambiguous timezone | Schedule permission | Automation, Clock | Correct next_run_at |
| AP-03 | Event triggers | Реагировать на события | Rule/configuration | Starts workflow on event | Subscribe → match → enqueue → execute | File, system, calendar, webhook | Нет arbitrary event code | Trigger scope | Automation, Adapters | Event fires exactly once per lease |
| AP-04 | Condition monitoring | Следить за условиями | «Следи за» | Periodically evaluates condition | Register → poll → compare → notify | Disk/RAM/service/site/file | Нет high-frequency unlimited polling | Monitor permission | Automation, SystemAdapters | Threshold notification tested |
| AP-05 | Proactive notifications | Сообщать важное | Automatic message | Sends only relevant, deduplicated notices | Evaluate → policy → digest → outbox → deliver | Briefing, alerts, wake greeting | Нет notification spam | Notification permission | Automation, Outbox, Channel | One notification per cooldown |
| AP-06 | Automatic scenarios | Запускать сценарии | Named automation | Executes approved workflow | Trigger → request handler → tools → result | Multi-step scenario, chaining | Нет unrestricted agent | Scenario permissions | Automation, Core, Security | Scenario completes or fails explicitly |

## 10. 07 — Knowledge & Research

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| KR-01 | Web search | Искать информацию | «Найди» | Searches multiple providers and normalizes results | Query → provider → rank → summarize | Search, source links, fallback | Нет claims without source | Web permission | Web Adapter, ModelProvider | Results include source links |
| KR-02 | Document analysis | Анализировать документы | Upload/document link | Extracts text and analyzes | Download → extract → chunk → analyze | Summary, questions, comparison | Нет unsupported format | Document read permission | Document Adapter, ModelProvider | Supported format summary |
| KR-03 | PDF/DOCX formats | Работать с форматами | Upload file | Extracts text/table/image where supported | Detect → extract → validate → report | PDF, DOCX, XLSX, PPTX, TXT, MD | Нет OCR for every scanned PDF | File read; size limits | Document Adapter, OCR | Format and limits reported |
| KR-04 | Multi-source collection | Собирать сведения | «Сравни источники» | Fetches and compares sources | Plan → fetch → normalize → compare | Multiple sources, conflicts | Не смешивает opinion/fact | Web permission | Web, Core, ModelProvider | Conflicts explicitly shown |
| KR-05 | Research reports | Готовить отчеты | «Сделай отчет» | Produces structured report with sources | Plan → collect → analyze → write → validate | Executive summary, findings, citations | Нет fabricated citations | Report generation permission | Core, Web, Document | Report has traceable sources |
| KR-06 | Personal knowledge base | Собирать знания | Save/search content | Stores source, provenance, confidence | Ingest → extract → dedup → store → retrieve | Facts, docs, links, entities | Не stores secrets by default | Memory write/read | MemoryService, SemanticMemory | Source and provenance preserved |

## 11. 08 — Developer Assistant

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| DA-01 | Code reading and analysis | Понимать проект | «Объясни код» | Reads selected project files and symbols | Resolve → read → analyze → answer | Structure, symbols, explanations | Не читает blocked paths | Filesystem read | Filesystem, ModelProvider | Answer cites file/symbol |
| DA-02 | Git operations | Работать с Git | `/git` or natural request | Executes allowed Git command | Parse → validate → policy → run → verify | Status, log, diff, pull, push, commit | Нет force push/unsafe reset | Git read/write; high approval | Git Adapter, Security | Git result and exit code returned |
| DA-03 | Build and tests | Собирать и тестировать | «Собери/прогони тесты» | Detects project and executes runner | Detect → select → run → parse → report | Swift, Rust, npm, tests | Нет arbitrary build script | Build permission | Build Adapter, Process | Exit code and errors returned |
| DA-04 | Error search | Находить ошибки | «Найди баг» | Analyzes code/logs/tests | Gather → analyze → rank → propose | Static analysis, log errors, tests | Не claims bug without evidence | Read permission | Code, Logs, ModelProvider | Findings include location/evidence |
| DA-05 | Project file editing | Изменять код | «Исправь» | Applies scoped patch and validates | Read → plan → patch → test → review | Create, edit, refactor | Нет broad rewrite without approval | File write; high approval | Filesystem, Core, TestRunner | Patch passes targeted tests |
| DA-06 | Software development help | Помогать с разработкой | Task description | Plans and executes development steps | Understand → plan → tools → verify → report | Analysis, implementation, docs, review | Нет hidden production changes | Per-step policy | Core, Tools, Memory | Acceptance tests pass |

## 12. 09 — Integrations

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| IN-01 | Telegram | Первый интерфейс | Telegram chat/topic | Normalizes updates and delivers results | Update → adapter → Core → adapter → send | Text, voice, files, callbacks, topics | Не содержит business logic | Trusted principal; channel scope | ChannelGateway, TelegramAdapter | Existing UX regression passes |
| IN-02 | Calendar | Управлять календарём | Natural request | Read/create/update/delete events | Parse → policy → adapter → verify | Apple/Google calendar, conflicts | Нет silent delete | Calendar read/write; approval for delete | Calendar Adapter, Security | Event created/read/deleted correctly |
| IN-03 | Email | Работать с почтой | Search/draft/send | Reads, drafts and sends with approval | Auth → query → draft → approval → send | Search, summarize, attachments, draft | Нет send without approval | Email read/write/send permissions | Email Adapter, Security | Send requires explicit approval |
| IN-04 | System notifications | Уведомлять локально | macOS notification | Sends approved system notice | Evaluate → format → policy → deliver | Alerts, reminders, summaries | Нет duplicate notification | Notification permission | macOS Adapter, Automation | Notification delivered once |
| IN-05 | Cloud services | Подключать облако | OAuth/setup | Uses scoped provider credentials | Configure → auth → discover → invoke | Drive, storage, cloud APIs | Нет broad OAuth scope | Provider auth, scoped permissions | Integration Adapter, SecretProvider | Scoped integration works |
| IN-06 | Third-party APIs/MCP | Расширять capabilities | Admin/setup | Registers versioned tools | Discover → validate → security → register | MCP tools, external APIs | Нет untrusted tool bypass | Tool policy, MCP isolation | ToolRegistry, MCP Adapter | New tool works without Core change |
| IN-07 | Universal Service Integration | Самостоятельно находить, изучать и подключать новый цифровой сервис | Предложение подключения с объяснением scopes | Discover capability → inspect official docs → select mechanism → approve → authorize → create adapter → verify → register → resume task | REST/GraphQL, OAuth, MCP, CLI, SDK, browser, native, database; custom API docs | Closed/unsupported service, password collection, API bypass, broad scopes | Connection approval + action approval; least privilege | Service Discovery, Connection Manager, Permission Manager, Credential Storage, Adapter Factory, Integration Registry | Missing provider detected, official mechanism selected, adapter verified, capability registered, task resumes |

## 13. 10 — User Interface & Presence

| ID | Function | Purpose | UX | Behavior | Workflow | Capabilities | Limitations | Security | Dependencies | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| UI-01 | Telegram interface | Основной channel | Chat, topics, callbacks | Formats CoreResult for Telegram | Normalize → Core → format → deliver | Text, voice, files, buttons | Не реализует business logic | Trusted channel principal | ChannelGateway, TelegramAdapter | Telegram regression passes |
| UI-02 | Desktop interface | macOS App | Native UI | Uses same Core and channels | Event → normalize → Core → render | Status, controls, history | Не duplicate Core logic | Desktop trusted principal | ChannelAdapter, Core | Same request yields same result |
| UI-03 | Voice interface | Голосовой channel | Mic/speaker | Captures and emits voice | Capture → STT → Core → TTS | Continuous dialogue, profiles | Нет always-on without consent | Mic, session scope | VoiceRuntime, Core | Voice request handled end-to-end |
| UI-04 | Task statuses | Показывать прогресс | Status message/card | Displays workflow state and partial result | Workflow event → update → render | Pending, running, approval, done, failed | Не показывает secret details | Read status permission | WorkflowRepository, Channel | Status reflects durable state |
| UI-05 | Action history | Просматривать действия | History screen | Lists requests, tools, approvals and errors | Query → filter → redact → render | Search, trace, replay details | Нет raw secrets | Audit read permission | AuditRepository, Channel | History is traceable and redacted |
| UI-06 | Assistant settings | Настраивать behavior | Settings UI | Updates preferences and feature flags | Validate → policy → persist → apply | Language, style, voice, notifications | Нет permission escalation | Settings permission | Config, Memory, FeatureFlags | Setting persists and applies |

## 14. Связь с архитектурой

- `Core` отвечает за planning, reasoning, model routing и orchestration.
- `Tool Registry/Executor` реализует capabilities.
- `Memory` хранит context, knowledge и provenance.
- `Automation` выполняет schedules, triggers и workflows.
- `Security` проверяет permission, risk и approvals.
- `Channel Adapters` обеспечивают Telegram, voice и desktop UX.
- `Observability` связывает request, workflow, tool и audit.

## 15. Acceptance для каталога

- все 10 категорий представлены;
- каталог содержит 61 функцию;
- каждая функция имеет 9 обязательных полей;
- функции имеют stable ID;
- capability с side effects имеет Security и Dependencies;
- ограничения не противоречат архитектуре;
- новые функции добавляются через ToolDefinition;
- изменения функций отражаются в test strategy;
- catalog не дублирует технические спецификации 00–09.
