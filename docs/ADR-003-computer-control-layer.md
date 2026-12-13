# ADR-003: Computer Control Layer (Phase A)

## Status

Accepted — Phase A implemented and live-verified.

## Context

Directive V1.0 requires JARVIS to execute real computer actions
(«запусти Telegram») through the same governed path from Telegram and
Flutter, without giving the LLM arbitrary execution.

## Decision

### New package `tgbot/computer/`

- `base.py` — `ComputerPlatform` protocol + `ApplicationInfo`,
  `ProcessInfo`, `LaunchResult` contracts. Platform-agnostic so Windows/
  Linux adapters can be added later.
- `macos.py` — `MacOSComputer`: app discovery via standard `.app` dirs
  (`/Applications`, `~/Applications`, `/System/Applications*`) plus
  `mdfind` supplement; launch via `/usr/bin/open <path>` with bundle-id
  fallback; process check via `ps -axo pid=,comm=`; top processes by RSS.
  All calls are argv lists — no shell interpolation.
- `service.py` — `ComputerControl`: name resolution (exact → partial →
  ambiguous candidates), launch with process verification (polls `ps`
  up to 6s for the app process), honest `verified` flag.
- `intents.py` — deterministic «запусти/открой/launch X» matcher placed
  before the file-handling branch in `intents.natural_dispatch`.
  File/path hints and vague requests («запусти игру») are excluded or
  turned into candidate lists. Execution still goes through
  `tools.run_tool` → Governance.
- `tools.py` — four tool definitions merged into legacy `tool_defs()`:
  `computer_find_application`, `computer_launch_application`,
  `computer_is_running`, `computer_list_processes`. Because they live in
  `tool_defs()`, they are automatically: (a) visible to Groq
  function-calling, (b) registered as Self-Model capabilities, (c)
  published to the Core `ToolRegistry` via `legacy_catalog`.

### Governance

- `TOOL_POLICIES`: read tools → `read`/LOW; launch → new operation
  `launch`/LOW/no-approval.
- `AuthorityManager`: new `launch|open|activate` branch → `ALLOWED`,
  LOW, permission `computer.launch`. Rationale: launching a local app is
  reversible, user-visible, and fully audited; `execute`-class actions
  still require approval per charter.
- Every action is audit-logged (`GOVERNANCE_AUDIT`) with tool, operation,
  decision, user — verified live.

### What was NOT done (by design)

- No Intelligence Core rewiring: the Core path stays behind
  `JARVIS_CORE_ENABLED`; production path remains `natural_dispatch` +
  `llm_chat` tools, which both channels share.
- No Window Manager, File System writes, Browser automation — Phase B+.
- No new approval system; existing Governance is the single gate.

## Verification

- `tests/test_computer.py`: 18 tests (service resolution, tool defs,
  governance allow/deny, intent routing, file-exclusion).
- Live on this Mac: `computer_find_application("Telegram")` →
  `/Applications/Telegram.app` (`ru.keepcoder.Telegram`);
  `computer_launch_application` → pid 43628, `verified: true`;
  intent «запусти telegram» → «✅ Telegram запущен (процесс подтверждён)».
- Full suite: 160 passed.

## Phase B — Computer Interaction (added)

### New tools (10 total in `computer_tool_defs`)

- `computer_activate_application` — `activate`/LOW: resolves app, uses
  `/usr/bin/open` on the running `.app` to bring it to the foreground;
  launches first if not running.
- `computer_terminate_application` — `terminate`/HIGH/**approval
  required**: SIGTERM to the resolved pid, 5s verification via `ps`
  state (zombies count as exited). `_PROTECTED_PROCESSES` denylist
  (kernel_task, launchd, WindowServer, loginwindow, SystemUIServer,
  Finder, Dock, opendirectoryd, securityd, syspolicyd) is enforced in the
  service before any signal — independent of approval state. Vague
  requests («закрой все окна») are refused; window-level management is
  deferred.
- `computer_search_files` — `read`/LOW: Spotlight `mdfind -name` with
  `find` fallback over ~/Downloads|Desktop|Documents; results filtered
  to `ALLOWED_ROOTS`.
- `computer_open_file` — `open`/LOW: `/usr/bin/open` on a path that must
  resolve inside `ALLOWED_ROOTS` and outside `BLOCKED_PATHS`.
- `computer_create_directory`, `computer_create_file` —
  `create`/MEDIUM/**approval required**: same sandbox; file writes
  capped at 256 KB, `overwrite` flag required to replace existing files.

### Path sandbox

`ComputerControl._resolve` expands `~`, resolves relative paths against
the session `workdir`, then enforces `ALLOWED_ROOTS`
(`~`, `/tmp`, `/Volumes`) and `BLOCKED_PATHS` (`.ssh`, `.gnupg`,
`.aws`, `.kube`, bot env files). Roots are compared resolved — macOS
`/tmp` → `/private/tmp` symlink required this (bug found in live test).

### Approval flow (first real use of governance approvals from chat)

When `run_tool` returns `blocked/approval_required`, computer intents
call `_request_approval`: creates an `APPROVAL_MANAGER` record bound to
`{tool}.{operation}` + exact arguments hash (10 min TTL), then — only
when the chat is the configured Telegram owner chat — proposes inline
✅/❌ buttons via the legacy `approvals` store with a new
`{"type": "governed_tool"}` spec. On confirm, `_execute` re-runs
`tools.run_tool` with `ctx["approval_id"]`, which `consume()` validates
(one-time, argument-hash bound). API/Flutter clients get the approval id
in the reply text; the approval REST endpoints already exist. Flutter
approval UI remains Phase F.

### Intents added

«закрой/заверши/kill X», «создай папку/директорию X», «создай файл X
[с текстом Y]», «открой файл/папку/документ X», «найди файл X» (now
routed through the governed `find_file` tool instead of bypassing
Governance via `fs.cmd_find`), «переключись на/активируй X».

## Known limitations

- Process verification matches by executable name; helper processes or
  renamed binaries may not be detected (reported honestly as
  `verified: false`).
- Vague queries («запусти игру») list up to 8 apps alphabetically — no
  usage-frequency ranking yet.
- Multi-word app names with special characters rely on substring match.
- Window Manager (list/activate/close individual windows) needs macOS
  Accessibility permission — not implemented; «закрой все окна»
  explains this.
- File deletion/move/rename intentionally NOT exposed yet — charter
  denies destructive ops; would need explicit approval UX first.
- API clients cannot yet complete approvals from Flutter (Phase F);
  Telegram has working buttons.
- `fs.cmd_find`/`fs.cmd_ls` natural-language branches still bypass
  Governance (pre-existing); only the «найди файл» phrasing was moved
  onto the governed path.
