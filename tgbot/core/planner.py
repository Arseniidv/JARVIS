from __future__ import annotations

import asyncio
import json
import urllib.request
from collections.abc import Mapping
from typing import Any

from tgbot import llm
from tgbot.core.contracts import CorePlan, PlannedToolCall, Request
from tgbot.tools.contracts import ToolDefinition


class LLMPlanner:
    def __init__(
        self,
        *,
        timeout_seconds: float = 60.0,
        max_tokens: int = 1200,
        temperature: float = 0.2,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")

        self.timeout_seconds = timeout_seconds
        self.max_tokens = max_tokens
        self.temperature = temperature

    async def plan(
        self,
        request: Request,
        available_tools: tuple[ToolDefinition, ...],
    ) -> CorePlan:
        """Interpret a request and return an answer or execution plan."""

        user_id = self._user_id(request)
        user_text = self._request_text(request)

        if not user_text.strip():
            return CorePlan(
                answer="Не удалось определить содержание запроса."
            )

        keys = await asyncio.to_thread(llm.get_llm_keys)

        # Fallback without Groq.
        # This mode supports text responses but cannot execute tools.
        if not keys.get("groq"):
            answer = await asyncio.to_thread(
                llm.llm_answer,
                user_text,
                chat_id=user_id,
            )

            return CorePlan(
                answer=answer or "Сейчас языковая модель недоступна."
            )

        messages = [
            {
                "role": "system",
                "content": self._system_prompt(user_id),
            }
        ]

        messages.extend(self._history(user_id))
        messages.append(
            {
                "role": "user",
                "content": user_text,
            }
        )

        tool_specs = self._build_tool_specs(available_tools)
        model = keys.get("model") or "openai/gpt-oss-120b"

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        if tool_specs:
            payload["tools"] = tool_specs
            payload["tool_choice"] = "auto"

        response = await asyncio.to_thread(
            self._send_groq_request,
            keys["groq"],
            payload,
        )

        message = self._extract_message(response)
        calls = message.get("tool_calls") or []

        if calls:
            steps = self._parse_tool_calls(
                calls,
                available_tools,
            )
            return CorePlan(steps=steps)

        answer = message.get("content")

        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("LLM returned an empty response")

        return CorePlan(answer=answer.strip())

    @staticmethod
    def _user_id(request: Request) -> str:
        return str(getattr(request, "user_id", "unknown"))

    @staticmethod
    def _request_text(request: Request) -> str:
        """Convert a domain request into provider-neutral text."""

        content = getattr(request, "content", None)

        if isinstance(content, str):
            return content

        action = getattr(request, "action", "")
        payload = getattr(request, "payload", {})

        return (
            f"Automation action: {action}\n"
            f"Payload: {json.dumps(payload, ensure_ascii=False, default=str)}"
        )

    @staticmethod
    def _system_prompt(user_id: str) -> str:
        base = llm._system_prompt(user_id)

        return (
            base
            + "\n\n"

            "ОБЩИЕ ПРАВИЛА РАБОТЫ:\n"
            "1. Анализируй запрос пользователя и выбирай инструменты "
            "только из переданного списка.\n"
            "2. Если требуется действие, используй function calling.\n"
            "3. Не придумывай названия инструментов и аргументы.\n"
            "4. Если информации недостаточно, задай один конкретный вопрос.\n"
            "5. Если действие не требует инструмента, ответь обычным текстом.\n"
            "6. Ты только формируешь план. Выполнение происходит отдельно.\n"
            "7. Не утверждай, что действие выполнено, пока не получен "
            "результат его выполнения.\n\n"

            "ПРАВИЛА РАБОТЫ С ДОЛГОВРЕМЕННОЙ ПАМЯТЬЮ:\n"
            "1. Если пользователь спрашивает, что ты помнишь о нём, "
            "его проектах, предпочтениях, планах или прошлых договорённостях, "
            "используй get_memory.\n"
            "2. get_memory предназначен исключительно для чтения "
            "сохранённых фактов.\n"
            "3. Никогда не используй remember для чтения или поиска "
            "информации.\n"
            "4. Если пользователь просит сохранить новый факт, "
            "используй remember.\n"
            "5. Не утверждай, что факт сохранён, пока remember "
            "не выполнен успешно.\n"
            "6. Если пользователь просит забыть факт, используй forget.\n"
            "7. Не придумывай содержимое долговременной памяти. "
            "Используй результаты get_memory и доступный контекст.\n"
            "8. Если get_memory не вернул нужную информацию, "
            "честно сообщи об этом.\n"
            "9. Не путай оперативную память компьютера и "
            "долговременную память пользователя.\n"
        )

    @staticmethod
    def _history(user_id: str) -> list[dict[str, Any]]:
        try:
            return llm._history_msgs(user_id)
        except Exception:
            return []

    @classmethod
    def _build_tool_specs(
        cls,
        definitions: tuple[ToolDefinition, ...],
    ) -> list[dict[str, Any]]:
        specs = []

        for definition in definitions:
            if not definition.availability:
                continue

            specs.append(
                {
                    "type": "function",
                    "function": {
                        "name": definition.name,
                        "description": definition.description,
                        "parameters": cls._json_value(
                            definition.input_schema
                        ),
                    },
                }
            )

        return specs

    @staticmethod
    def _json_value(value: Any) -> Any:
        """Convert immutable mappings and tuples into JSON-compatible data."""

        if isinstance(value, Mapping):
            return {
                str(key): LLMPlanner._json_value(item)
                for key, item in value.items()
            }

        if isinstance(value, (tuple, list)):
            return [
                LLMPlanner._json_value(item)
                for item in value
            ]

        return value

    def _send_groq_request(
        self,
        api_key: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        request = urllib.request.Request(
            llm.GROQ_URL,
            data=json.dumps(
                payload,
                ensure_ascii=False,
            ).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": llm.UA,
            },
        )

        with urllib.request.urlopen(
            request,
            timeout=self.timeout_seconds,
        ) as response:
            result = json.loads(response.read())

        if not isinstance(result, dict):
            raise ValueError("Invalid Groq response")

        return result

    @staticmethod
    def _extract_message(
        response: dict[str, Any],
    ) -> dict[str, Any]:
        choices = response.get("choices")

        if not isinstance(choices, list) or not choices:
            raise ValueError("Groq returned no choices")

        message = choices[0].get("message")

        if not isinstance(message, dict):
            raise ValueError("Groq returned an invalid message")

        return message

    @staticmethod
    def _parse_tool_calls(
        calls: list[dict[str, Any]],
        available_tools: tuple[ToolDefinition, ...],
    ) -> tuple[PlannedToolCall, ...]:
        """Validate model-generated calls against the available catalog."""

        definitions = {
            definition.name: definition
            for definition in available_tools
            if definition.availability
        }

        steps = []

        for index, call in enumerate(calls):
            function = call.get("function") or {}
            name = function.get("name")

            if not isinstance(name, str) or name not in definitions:
                raise ValueError(
                    f"LLM requested an unavailable tool: {name!r}"
                )

            raw_arguments = function.get("arguments") or "{}"

            if isinstance(raw_arguments, str):
                arguments = json.loads(raw_arguments)

            elif isinstance(raw_arguments, Mapping):
                arguments = dict(raw_arguments)

            else:
                raise ValueError(
                    f"Invalid arguments for tool {name}"
                )

            if not isinstance(arguments, dict):
                raise ValueError(
                    f"Arguments for tool {name} must be a JSON object"
                )

            call_id = call.get("id")

            step_id = (
                str(call_id)
                if call_id
                else f"step_{index + 1}"
            )

            steps.append(
                PlannedToolCall(
                    step_id=step_id,
                    tool_name=name,
                    arguments=arguments,
                )
            )

        return tuple(steps)
