"""FastAPI application for server deployment."""
from __future__ import annotations

import asyncio
import json
import os
import urllib.request
from datetime import datetime, timezone

from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from tgbot import accounts
from tgbot.api.auth import (
    AuthenticationError,
    SessionManager,
    validate_telegram_init_data,
    verify_bot_token,
)
from tgbot.api.config import load_api_config
from tgbot.api.events import EventBus
from tgbot.api.pairing import (
    DEFAULT_DEVICE_PAIRINGS_PATH,
    DevicePairingStore,
    PairingManager,
)
from tgbot.api.services import ApiServices, ConversationNotFoundError
from tgbot.api.session_store import SQLiteSessionStore
from tgbot.api.state import UserStateStore
from tgbot.config import INTEGRATIONS_PATH
from tgbot.governance import (
    APPROVAL_MANAGER,
    ActionRequest,
    GovernanceEngine,
)


class TelegramAuthRequest(BaseModel):
    init_data: str


class BotTokenAuthRequest(BaseModel):
    token: str


class PairingCompleteRequest(BaseModel):
    code: str | None = None
    pairing_id: str | None = None


class PairingStatusRequest(BaseModel):
    pairing_id: str


class ConversationCreateRequest(BaseModel):
    title: str = ""


class ChatRequest(BaseModel):
    text: str
    conversation_id: str | None = None


class MemoryRequest(BaseModel):
    text: str


class SettingsRequest(BaseModel):
    voice_mode: bool | None = None
    sfx: bool | None = None


class GovernanceRequest(BaseModel):
    tool_name: str
    operation: str
    arguments: dict = Field(default_factory=dict)


class ApprovalCreateRequest(BaseModel):
    tool_name: str
    operation: str
    arguments: dict = Field(default_factory=dict)
    ttl_seconds: int = 300


class ApprovalDecisionRequest(BaseModel):
    approval_id: str


class ProjectCreateRequest(BaseModel):
    name: str = ""
    path: str


class DeviceRegisterRequest(BaseModel):
    name: str = ""
    platform: str = ""
    capabilities: list[str] = Field(default_factory=list)


class DeviceHeartbeatRequest(BaseModel):
    token: str


class AutomationUpsertRequest(BaseModel):
    name: str = ""
    trigger: dict = Field(default_factory=dict)
    conditions: list = Field(default_factory=list)
    actions: list = Field(default_factory=list)


def _send_telegram_message(
    bot_token: str,
    chat_id: str,
    text: str,
    reply_markup: dict | None = None,
) -> None:
    payload_obj = {"chat_id": chat_id, "text": text}
    if reply_markup is not None:
        payload_obj["reply_markup"] = reply_markup
    payload = json.dumps(payload_obj).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError("Telegram delivery failed")


def create_app():
    config = load_api_config()
    sessions = SessionManager(
        config.session_secret,
        ttl_seconds=config.session_ttl_seconds,
        store=SQLiteSessionStore(config.db_path),
    )
    state_store = UserStateStore(config.state_root)
    events = EventBus()
    services = ApiServices(state_store, INTEGRATIONS_PATH, events=events)

    from tgbot import executions

    executions.set_event_sink(events.publish)
    executions.EXECUTIONS.register_process("api")
    executions.EXECUTIONS.recover()

    from tgbot import automations as _automations

    _automations.set_event_sink(events.publish)

    def _automation_tool_runner(user_id, tool, args):
        from tgbot.tools.legacy import run_tool

        return run_tool(
            tool, args or {},
            {"user_id": str(user_id), "channel": "automation"},
        )

    _automations.set_action_runner(_automation_tool_runner)
    _automations.AUTOMATIONS.start_scheduler()

    def notify_pairing_code(code: str) -> None:
        chat_id = accounts.owner_external_id()
        if not chat_id:
            raise RuntimeError("Owner chat is not configured")
        _send_telegram_message(
            config.bot_token,
            chat_id,
            "JARVIS desktop pairing code: "
            f"{code}\n"
            "Valid for 5 minutes, single use. "
            "If this was not you, ignore this message.",
        )

    pairing = PairingManager(notify=notify_pairing_code)
    device_pairings = DevicePairingStore(
        os.environ.get(
            "JARVIS_DEVICE_PAIRINGS_PATH",
            str(DEFAULT_DEVICE_PAIRINGS_PATH),
        )
    )

    app = FastAPI(title="JARVIS Server API", version="1.0")
    app.state.events = events
    app.state.pairing = pairing
    if config.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(config.allowed_origins),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    def current_user(authorization: str | None = Header(default=None)) -> str:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing session")
        try:
            return sessions.verify(authorization.removeprefix("Bearer "))
        except AuthenticationError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/auth/telegram")
    def auth_telegram(payload: TelegramAuthRequest):
        try:
            user = validate_telegram_init_data(
                payload.init_data,
                config.bot_token,
                max_age_seconds=config.init_data_ttl_seconds,
            )
        except AuthenticationError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        return {
            "session": sessions.issue(user.user_id),
            "user": {
                "id": user.user_id,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "username": user.username,
                "language_code": user.language_code,
            },
        }

    @app.post("/api/auth/bot-token")
    def auth_bot_token(payload: BotTokenAuthRequest):
        """Desktop login: prove control of the bot token.

        The session is issued for the canonical owner id, so desktop and
        Telegram share identity, memory, and conversations.
        """
        if not verify_bot_token(payload.token, config.bot_token):
            raise HTTPException(status_code=401, detail="Invalid bot token")
        user_id = accounts.owner_external_id()
        if not user_id:
            raise HTTPException(
                status_code=503,
                detail="Owner identity is not configured",
            )
        accounts.ensure_owner_link()
        return {
            "session": sessions.issue(user_id),
            "user": {"id": user_id, "first_name": "Owner"},
        }

    def _issue_owner_session():
        user_id = accounts.owner_external_id()
        if not user_id:
            raise HTTPException(
                status_code=503,
                detail="Owner identity is not configured",
            )
        accounts.ensure_owner_link()
        return {
            "session": sessions.issue(user_id),
            "user": {"id": user_id, "first_name": "Owner"},
        }

    @app.post("/api/auth/pair/start")
    def auth_pair_start():
        """Begin device pairing: owner confirms in Telegram via buttons.

        The client polls ``/api/auth/pair/status`` and then calls
        ``/api/auth/pair/complete`` — no code typing required.
        """
        chat_id = accounts.owner_external_id()
        if not chat_id:
            raise HTTPException(
                status_code=503,
                detail="Owner identity is not configured",
            )
        entry = device_pairings.create()
        pairing_id = entry["pairing_id"]
        try:
            _send_telegram_message(
                config.bot_token,
                chat_id,
                "JARVIS Desktop запрашивает подключение.\n"
                "Подтвердите кнопкой ниже — устройство получит доступ "
                "к вашему ассистенту.",
                reply_markup={
                    "inline_keyboard": [[
                        {
                            "text": "✅ Подключить",
                            "callback_data": f"dpair:{pairing_id}:y",
                        },
                        {
                            "text": "❌ Отклонить",
                            "callback_data": f"dpair:{pairing_id}:n",
                        },
                    ]]
                },
            )
        except Exception as exc:
            device_pairings.deny(pairing_id)
            raise HTTPException(
                status_code=503,
                detail="Pairing request delivery failed",
            ) from exc
        return {
            "status": "waiting_telegram",
            "pairing_id": pairing_id,
            "expires_in": entry["expires_in"],
        }

    @app.get("/api/auth/pair/status")
    def auth_pair_status(pairing_id: str):
        return {"status": device_pairings.status(pairing_id)}

    @app.post("/api/auth/pair/complete")
    def auth_pair_complete(payload: PairingCompleteRequest):
        if payload.pairing_id:
            if not device_pairings.consume(payload.pairing_id):
                raise HTTPException(
                    status_code=401,
                    detail="Pairing not confirmed, expired, or already used",
                )
            return _issue_owner_session()
        # Legacy one-time-code path (kept for older clients/tests).
        if payload.code is None or not pairing.complete(payload.code):
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired pairing code",
            )
        return _issue_owner_session()

    @app.get("/api/auth/session")
    def auth_session(user_id: str = Depends(current_user)):
        return {"user_id": user_id}

    @app.post("/api/auth/logout")
    def auth_logout(authorization: str | None = Header(default=None)):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing session")
        token = authorization.removeprefix("Bearer ")
        try:
            user_id = sessions.verify(token)
        except AuthenticationError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        sessions.revoke(token)
        return {"status": "logged_out", "user_id": user_id}

    @app.get("/api/dashboard")
    def dashboard(user_id: str = Depends(current_user)):
        return services.dashboard(user_id)

    @app.post("/api/chat/messages")
    def chat(payload: ChatRequest, user_id: str = Depends(current_user)):
        text = payload.text.strip()
        if not text:
            raise HTTPException(status_code=400, detail="Message is empty")
        try:
            return services.chat(
                user_id, text, conversation_id=payload.conversation_id
            )
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Conversation not found") from exc

    @app.get("/api/conversations")
    def conversations_list(user_id: str = Depends(current_user)):
        return {"items": services.list_conversations(user_id)}

    @app.post("/api/conversations")
    def conversations_create(
        payload: ConversationCreateRequest,
        user_id: str = Depends(current_user),
    ):
        return services.create_conversation(user_id, title=payload.title)

    @app.get("/api/conversations/{conversation_id}/messages")
    def conversation_messages(
        conversation_id: str,
        before: int | None = None,
        limit: int = 50,
        user_id: str = Depends(current_user),
    ):
        try:
            items = services.list_messages(
                user_id,
                conversation_id,
                before_id=before,
                limit=limit,
            )
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Conversation not found") from exc
        return {"items": items}

    @app.post("/api/conversations/{conversation_id}/messages")
    def conversation_send_message(
        conversation_id: str,
        payload: ChatRequest,
        user_id: str = Depends(current_user),
    ):
        text = payload.text.strip()
        if not text:
            raise HTTPException(status_code=400, detail="Message is empty")
        try:
            return services.chat(user_id, text, conversation_id=conversation_id)
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Conversation not found") from exc

    @app.get("/api/memory")
    def memory(user_id: str = Depends(current_user)):
        return {"items": services.memory(user_id)}

    @app.post("/api/memory")
    def add_memory(
        payload: MemoryRequest,
        user_id: str = Depends(current_user),
    ):
        return services.add_memory(user_id, payload.text)

    @app.get("/api/tasks")
    def tasks(user_id: str = Depends(current_user)):
        return {"items": services.tasks(user_id)}

    @app.get("/api/approvals")
    def approvals(user_id: str = Depends(current_user)):
        return {"items": services.approvals(user_id)}

    @app.get("/api/integrations")
    def integrations(user_id: str = Depends(current_user)):
        return {"items": services.integrations(user_id)}

    @app.get("/api/settings")
    def settings(user_id: str = Depends(current_user)):
        return services.settings(user_id)

    @app.get("/api/governance/state")
    def governance_state(user_id: str = Depends(current_user)):
        return {
            "user_id": user_id,
            "state": GovernanceEngine().get_governance_state(),
        }

    @app.post("/api/governance/evaluate")
    def governance_evaluate(
        payload: GovernanceRequest,
        user_id: str = Depends(current_user),
    ):
        action = ActionRequest(
            request_id=f"api-{user_id}",
            user_id=user_id,
            session_id=user_id,
            tool_name=payload.tool_name,
            operation=payload.operation,
            arguments=payload.arguments,
            source="api",
            created_at=datetime.now(timezone.utc),
        )
        result = GovernanceEngine().evaluate_action(action)
        return {
            "decision": result.decision.value,
            "authority": result.authority.state.value,
            "reason": result.reason,
            "audit_id": result.audit_id,
        }

    @app.post("/api/governance/approvals")
    def create_governance_approval(
        payload: ApprovalCreateRequest,
        user_id: str = Depends(current_user),
    ):
        approval = APPROVAL_MANAGER.create(
            user_id=user_id,
            action=f"{payload.tool_name}.{payload.operation}",
            arguments=payload.arguments,
            ttl_seconds=payload.ttl_seconds,
        )
        return {
            "approval_id": approval.approval_id,
            "status": approval.status,
            "expires_at": approval.expires_at.isoformat(),
        }

    @app.post("/api/governance/approvals/approve")
    def approve_governance_request(
        payload: ApprovalDecisionRequest,
        user_id: str = Depends(current_user),
    ):
        approval = APPROVAL_MANAGER.approve(
            payload.approval_id,
            user_id,
        )
        if approval is None:
            raise HTTPException(
                status_code=409,
                detail="Approval is invalid or already decided",
            )
        from tgbot.governance.continuation import try_execute_approved

        execution = try_execute_approved(
            payload.approval_id, user_id, events=events
        )
        return {
            "approval_id": approval.approval_id,
            "status": approval.status,
            "execution": execution,
        }

    @app.get("/api/governance/approvals")
    def list_governance_approvals(user_id: str = Depends(current_user)):
        return {
            "items": APPROVAL_MANAGER.list_pending_details(user_id)
        }

    @app.post("/api/governance/approvals/deny")
    def deny_governance_request(
        payload: ApprovalDecisionRequest,
        user_id: str = Depends(current_user),
    ):
        approval = APPROVAL_MANAGER.deny(
            payload.approval_id,
            user_id,
        )
        if approval is None:
            raise HTTPException(
                status_code=409,
                detail="Approval is invalid or already decided",
            )
        return {
            "approval_id": approval.approval_id,
            "status": approval.status,
        }

    @app.get("/api/executions")
    def executions_list(
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
        user_id: str = Depends(current_user),
    ):
        limit = max(1, min(limit, 200))
        offset = max(0, offset)
        items = executions.EXECUTIONS.list(
            user_id, status=status, limit=limit, offset=offset
        )
        return {"items": items, "limit": limit, "offset": offset}

    @app.get("/api/executions/{execution_id}")
    def execution_detail(
        execution_id: str,
        user_id: str = Depends(current_user),
    ):
        record = executions.EXECUTIONS.get(execution_id)
        if record is None or record["user_id"] != str(user_id):
            raise HTTPException(status_code=404, detail="Not found")
        return record

    @app.post("/api/executions/{execution_id}/cancel")
    def execution_cancel(
        execution_id: str,
        user_id: str = Depends(current_user),
    ):
        result = executions.EXECUTIONS.request_cancel(
            execution_id, user_id
        )
        if result["status"] == "invalid":
            raise HTTPException(status_code=404, detail="Not found")
        return result

    @app.websocket("/api/ws")
    async def websocket_events(websocket: WebSocket, token: str | None = None):
        """Realtime event stream for authenticated clients.

        Auth via ``?token=`` (WebSocket clients cannot set headers portably).
        Protocol: server pushes event envelopes; client may send
        ``{"type": "ping"}`` and receives ``{"type": "pong"}``.
        """
        if not token:
            await websocket.close(code=4001)
            return
        try:
            user_id = sessions.verify(token)
        except AuthenticationError:
            await websocket.close(code=4001)
            return
        await websocket.accept()
        queue = events.subscribe(user_id)

        async def receiver() -> None:
            while True:
                message = await websocket.receive_text()
                try:
                    data = json.loads(message)
                except json.JSONDecodeError:
                    continue
                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})

        async def sender() -> None:
            while True:
                event = await queue.get()
                await websocket.send_json(event)

        receiver_task = asyncio.create_task(receiver())
        sender_task = asyncio.create_task(sender())
        try:
            done, pending = await asyncio.wait(
                {receiver_task, sender_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            for task in done:
                exc = task.exception()
                if exc is not None and not isinstance(
                    exc, WebSocketDisconnect
                ):
                    raise exc
        finally:
            events.unsubscribe(user_id, queue)
            receiver_task.cancel()
            sender_task.cancel()

    # -- Projects ------------------------------------------------------------

    from tgbot import projects as project_runtime

    @app.get("/api/projects")
    def projects_list(user_id: str = Depends(current_user)):
        return {"items": project_runtime.PROJECTS.list(user_id)}

    @app.post("/api/projects")
    def projects_create(
        payload: ProjectCreateRequest,
        user_id: str = Depends(current_user),
    ):
        try:
            project = project_runtime.PROJECTS.register(
                user_id=user_id, name=payload.name, path=payload.path,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return project

    @app.get("/api/projects/{project_id}")
    def project_detail(
        project_id: str, user_id: str = Depends(current_user),
    ):
        project = project_runtime.PROJECTS.get(project_id, user_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Not found")
        return project

    @app.delete("/api/projects/{project_id}")
    def project_delete(
        project_id: str, user_id: str = Depends(current_user),
    ):
        if not project_runtime.PROJECTS.delete(project_id, user_id):
            raise HTTPException(status_code=404, detail="Not found")
        return {"deleted": True}

    @app.post("/api/projects/{project_id}/reindex")
    def project_reindex(
        project_id: str, user_id: str = Depends(current_user),
    ):
        if project_runtime.PROJECTS.get(project_id, user_id) is None:
            raise HTTPException(status_code=404, detail="Not found")
        project_runtime.PROJECTS.reindex(project_id)
        return project_runtime.PROJECTS.get(project_id, user_id)

    @app.get("/api/projects/{project_id}/tree")
    def project_tree(
        project_id: str,
        prefix: str = "",
        user_id: str = Depends(current_user),
    ):
        result = project_runtime.PROJECTS.tree(
            project_id, user_id, prefix=prefix,
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Not found")
        return result

    @app.get("/api/projects/{project_id}/analysis")
    def project_analysis(
        project_id: str, user_id: str = Depends(current_user),
    ):
        result = project_runtime.PROJECTS.analysis(project_id, user_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Not found")
        return result

    @app.get("/api/projects/{project_id}/search")
    def project_search(
        project_id: str,
        q: str = "",
        user_id: str = Depends(current_user),
    ):
        result = project_runtime.PROJECTS.search(
            project_id, user_id, q,
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Not found")
        return result

    # -- Devices -------------------------------------------------------------

    from tgbot import devices as device_runtime

    @app.get("/api/devices")
    def devices_list(user_id: str = Depends(current_user)):
        return {
            "items": device_runtime.DEVICES.list(user_id),
            "capabilities": device_runtime.DEVICES.capabilities(),
        }

    @app.post("/api/devices/register")
    def devices_register(
        payload: DeviceRegisterRequest,
        user_id: str = Depends(current_user),
    ):
        return device_runtime.DEVICES.register(
            user_id=user_id, name=payload.name,
            platform=payload.platform, capabilities=payload.capabilities,
        )

    @app.post("/api/devices/{device_id}/heartbeat")
    def devices_heartbeat(
        device_id: str, payload: DeviceHeartbeatRequest,
    ):
        device = device_runtime.DEVICES.heartbeat(
            device_id, payload.token,
        )
        if device is None:
            raise HTTPException(status_code=401, detail="Invalid device")
        return {"device_id": device["device_id"], "status": "online"}

    # -- Automations -----------------------------------------------------------

    from tgbot import automations as automation_runtime

    @app.get("/api/automations")
    def automations_list(user_id: str = Depends(current_user)):
        return {"items": automation_runtime.AUTOMATIONS.list(user_id)}

    @app.post("/api/automations")
    def automations_create(
        payload: AutomationUpsertRequest,
        user_id: str = Depends(current_user),
    ):
        try:
            rule = automation_runtime.AUTOMATIONS.create(
                user_id=user_id, name=payload.name,
                trigger=payload.trigger, conditions=payload.conditions,
                actions=payload.actions,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return rule

    @app.get("/api/automations/{rule_id}")
    def automation_detail(
        rule_id: str, user_id: str = Depends(current_user),
    ):
        rule = automation_runtime.AUTOMATIONS.get(rule_id, user_id)
        if rule is None:
            raise HTTPException(status_code=404, detail="Not found")
        return rule

    @app.patch("/api/automations/{rule_id}")
    def automation_update(
        rule_id: str,
        payload: AutomationUpsertRequest,
        user_id: str = Depends(current_user),
    ):
        try:
            rule = automation_runtime.AUTOMATIONS.update(
                rule_id, user_id,
                payload.model_dump(exclude_unset=True),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if rule is None:
            raise HTTPException(status_code=404, detail="Not found")
        return rule

    @app.delete("/api/automations/{rule_id}")
    def automation_delete(
        rule_id: str, user_id: str = Depends(current_user),
    ):
        if not automation_runtime.AUTOMATIONS.delete(rule_id, user_id):
            raise HTTPException(status_code=404, detail="Not found")
        return {"deleted": True}

    @app.post("/api/automations/{rule_id}/run")
    def automation_run(
        rule_id: str, user_id: str = Depends(current_user),
    ):
        result = automation_runtime.AUTOMATIONS.run(
            rule_id, user_id, triggered_by="manual",
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Not found")
        return result

    @app.patch("/api/settings")
    def update_settings(
        payload: SettingsRequest,
        user_id: str = Depends(current_user),
    ):
        updates = payload.model_dump(exclude_none=True)
        return services.update_settings(user_id, updates)

    return app


app = create_app()
