# Device Control Runtime — Architecture V1

## Current state (implemented)

Computer control exists **inside the backend**, not in Flutter:

- `tgbot/computer/` — platform abstraction (`base.py`), macOS impl
  (`macos.py`), orchestration (`service.py`), intents, tools.
- 10 `computer_*` tools routed through the unified pipeline:
  `run_tool` → `ExecutionGovernance` → `GovernanceEngine` → audit.
- Operations: find/launch/is_running/list_processes, terminate
  (approval), activate, search/open files, create dir/file (approval).
- Path sandbox: `ALLOWED_ROOTS` + `BLOCKED_PATHS`
  (`tgbot/config.py`); symlink-resolved checks.
- Approvals: exact-argument, single-use, TTL-bound; decided via
  Telegram inline buttons (`governed_tool` spec in `tgbot/approvals.py`).

Flutter exposes none of this directly — device actions are invoked via
chat (Assistant section or Telegram), which is the intended UX.

## Target architecture (Phase 4–5, not yet built)

```
Flutter ──► FastAPI ──► Intelligence Core ──► Tool Registry
                │                            │
                │                     Execution Runtime
                │                            │
                │                     Governance (approve/deny/audit)
                │                            │
                ▼                            ▼
          Device Agent ◄────────────── command channel
          (local runtime: register, bind, heartbeat, cancel, journal)
```

Requirements for the Device Agent runtime:

1. **Device identity & binding** — register device, bind to owner user,
   per-device credentials; no cross-device command routing.
2. **Secure channel** — authenticated, replay-protected command channel
   (extends existing session/WS auth).
3. **Permission model** — granular grants per action class, expiration,
   revocation, global stop; exact-argument approvals.
4. **Execution lifecycle** — start/progress/cancel/result events on the
   existing EventBus; audit every operation.
5. **Platform abstraction** — `ComputerPlatform` contract already exists;
   Windows/Linux implementations plug in later.

## Hard rules (already enforced backend-side)

- No arbitrary shell execution from LLM — only registered tools.
- Fail-closed governance; unknown operations are blocked.
- Protected process denylist for termination.
- No TCC/Accessibility bypass; screen/mic capture requires explicit
  user-granted modes with visible indicators.
