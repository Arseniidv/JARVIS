"""JARVIS server application — composes channels, Core, and runtime."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from tgbot.channels.base import ChannelGateway, ChannelReply
from tgbot.channels.telegram.adapter import TelegramAdapter
from tgbot.channels.telegram.polling import TelegramPoller
from tgbot.config import load_config
from tgbot.core.bootstrap import build_core_runtime
from tgbot.core.contracts import ExecutionContextFactory, Planner
from tgbot.governance import GovernanceEngine


@dataclass
class JarvisApp:
    """Top-level application container."""

    token: str
    chat_id: int
    user_id: int
    gateway: ChannelGateway
    poller: TelegramPoller
    runtime: Any


async def build_app(
    *,
    planner: Planner,
    context_factory: ExecutionContextFactory,
    governance: Any | None = None,
) -> JarvisApp:
    """Build the complete JARVIS application with channels and Core."""
    token, chat_id, user_id = load_config()

    # 1. Build Intelligence Core runtime
    gov = governance or GovernanceEngine()
    runtime = await build_core_runtime(
        planner=planner,
        context_factory=context_factory,
        governance=gov,
    )

    # 2. Build Channel Gateway
    gateway = ChannelGateway(core_handler=runtime.intelligence)

    # 3. Register Telegram adapter
    adapter = TelegramAdapter(token=token, chat_id=chat_id)
    gateway.register(adapter)

    # 4. Build poller
    async def on_event(event):
        reply = await gateway.handle_event("telegram", event)
        if reply:
            await adapter.deliver(reply)

    poller = TelegramPoller(
        token=token,
        chat_id=chat_id,
        adapter=adapter,
        on_event=on_event,
    )

    return JarvisApp(
        token=token,
        chat_id=chat_id,
        user_id=user_id,
        gateway=gateway,
        poller=poller,
        runtime=runtime,
    )


def main() -> None:
    """Entry point for running JARVIS with Telegram channel."""
    import asyncio

    async def _amain():
        from tgbot.core.planner import LLMPlanner
        from tgbot.security.contracts import ExecutionContext

        class DefaultContextFactory:
            async def create(self, request, *, request_id, trace_id, workflow_id, step_id, timeout_seconds=None):
                from tgbot.domain.security import Principal
                from tgbot.security.contracts import CancellationToken
                return ExecutionContext(
                    trace_id=trace_id,
                    request_id=request_id,
                    workflow_id=workflow_id,
                    step_id=step_id,
                    principal=Principal(
                        principal_id=request.user_id,
                        kind="user",
                        trusted_channel="telegram",
                        user_id=request.user_id,
                        session_id=request.session_id,
                    ),
                    session_id=request.session_id,
                    permissions=frozenset(),
                    idempotency_key=None,
                    deadline=None,
                    cancellation_token=CancellationToken(token_id="", cancelled=False),
                )

        app = await build_app(
            planner=LLMPlanner(),
            context_factory=DefaultContextFactory(),
        )
        await app.poller.run_forever()

    asyncio.run(_amain())


if __name__ == "__main__":
    main()