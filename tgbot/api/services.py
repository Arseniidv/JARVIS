"""Adapters exposing existing JARVIS modules through API services."""
from __future__ import annotations

from tgbot import conversations, knowledge
from tgbot.bot import dispatch
from tgbot.integrations import JsonIntegrationRegistry
from tgbot.store import load_approvals, load_jobs, load_reminders


class ConversationNotFoundError(LookupError):
    pass


class ApiServices:
    def __init__(self, state_store, integrations_path, events=None):
        self.state_store = state_store
        self.__integration_registry = JsonIntegrationRegistry(integrations_path)
        self._events = events

    def _publish(self, user_id: str, event_type: str, data: dict) -> None:
        if self._events is None:
            return
        try:
            self._events.publish(user_id, event_type, data)
        except Exception:
            pass

    def chat(
        self,
        user_id: str,
        text: str,
        conversation_id: str | None = None,
    ) -> dict:
        if conversation_id is not None:
            if conversations.get_conversation(
                conversation_id, user_id=user_id
            ) is None:
                raise ConversationNotFoundError(conversation_id)
        else:
            conversation_id = conversations.ensure_primary_conversation(
                user_id, channel="api"
            )
        self._publish(
            user_id,
            "assistant.response.started",
            {"conversation_id": conversation_id, "channel": "api"},
        )
        state = self.state_store.load(user_id)
        try:
            reply, file_path = dispatch(
                text,
                state,
                chat_id=user_id,
                thread_id=None,
                topics={},
                routes={},
                ctx="",
                channel="api",
                conversation_id=conversation_id,
            )
        except Exception as exc:
            self._publish(
                user_id,
                "assistant.response.failed",
                {
                    "conversation_id": conversation_id,
                    "error": str(exc),
                },
            )
            raise
        self.state_store.save(user_id, state)
        conversations.record_exchange(
            user_id,
            channel="api",
            user_text=text,
            assistant_text=reply,
            conversation_id=conversation_id,
        )
        if reply is not None:
            knowledge.history_add(str(user_id), "user", text)
            knowledge.history_add(str(user_id), "assistant", reply)
        self._publish(
            user_id,
            "assistant.response.completed",
            {
                "conversation_id": conversation_id,
                "has_attachment": file_path is not None,
            },
        )
        return {
            "reply": reply,
            "has_attachment": file_path is not None,
            "status": "completed",
            "conversation_id": conversation_id,
        }

    def list_conversations(self, user_id: str) -> list[dict]:
        # Ensure the shared primary conversation exists so Telegram and
        # desktop always have a common thread to continue.
        conversations.ensure_primary_conversation(user_id, channel="api")
        return conversations.list_conversations(user_id)

    def create_conversation(self, user_id: str, title: str = "") -> dict:
        return conversations.create_conversation(
            user_id, title=title, channel="api"
        )

    def list_messages(
        self,
        user_id: str,
        conversation_id: str,
        *,
        before_id: int | None = None,
        limit: int = 50,
    ) -> list[dict]:
        if conversations.get_conversation(
            conversation_id, user_id=user_id
        ) is None:
            raise ConversationNotFoundError(conversation_id)
        return conversations.list_messages(
            conversation_id,
            user_id=user_id,
            before_id=before_id,
            limit=limit,
        )

    def dashboard(self, user_id: str) -> dict:
        jobs = [job for job in load_jobs() if str(job.get("chat_id")) == user_id]
        reminders = [
            item
            for item in load_reminders()
            if str(item.get("chat_id")) == user_id
        ]
        approvals = {
            key: value
            for key, value in load_approvals().items()
            if str(value.get("chat_id")) == user_id
        }
        connections = self.__integration_registry.list_connections(user_id)
        return {
            "status": "online",
            "statistics": {
                "memories": len(knowledge.facts_all(user_id)),
                "integrations": len(connections),
                "active_tasks": len(
                    [job for job in jobs if job.get("enabled", True)]
                ),
                "pending_approvals": len(approvals),
                "reminders": len(reminders),
            },
        }

    def memory(self, user_id: str) -> list[dict]:
        return [
            {"id": str(index), "text": text, "entities": entities}
            for index, (text, entities) in enumerate(
                knowledge.facts_all(user_id),
                start=1,
            )
        ]

    def add_memory(self, user_id: str, text: str) -> dict:
        return {"message": knowledge.fact_add(text, user_id=user_id)}

    def tasks(self, user_id: str) -> list[dict]:
        return [
            job
            for job in load_jobs()
            if str(job.get("chat_id")) == user_id
        ]

    def approvals(self, user_id: str) -> list[dict]:
        return [
            {"id": key, **value}
            for key, value in load_approvals().items()
            if str(value.get("chat_id")) == user_id
        ]

    def integrations(self, user_id: str) -> list[dict]:
        return [
            {
                "id": connection.connection_id,
                "provider_id": connection.provider_id,
                "status": connection.status.value,
                "scopes": sorted(connection.scopes),
                "metadata": dict(connection.metadata),
            }
            for connection in self.__integration_registry.list_connections(user_id)
        ]

    def settings(self, user_id: str) -> dict:
        state = self.state_store.load(user_id)
        return {
            "voice_mode": bool(state.get("voice_mode", False)),
            "sfx": bool(state.get("sfx", True)),
        }

    def update_settings(self, user_id: str, updates: dict) -> dict:
        state = self.state_store.load(user_id)
        if "voice_mode" in updates:
            state["voice_mode"] = bool(updates["voice_mode"])
        if "sfx" in updates:
            state["sfx"] = bool(updates["sfx"])
        self.state_store.save(user_id, state)
        return self.settings(user_id)
