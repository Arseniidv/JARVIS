"""Isolated execution boundary for registered tools."""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from tgbot.domain.errors import JarvisError
from tgbot.domain.results import ToolResult
from tgbot.domain.security import Action
from tgbot.domain.types import ToolStatus
from tgbot.security.contracts import ExecutionContext
from tgbot.tools.contracts import ToolDefinition
from tgbot.tools.registry import AmbiguousToolVersionError, ToolNotFoundError
from tgbot.tools.resolver import AdapterResolutionError


_SENSITIVE_KEY_PARTS = (
    "secret",
    "token",
    "credential",
    "password",
    "api_key",
    "authorization",
    "private_key",
)


class _SchemaValidationError(ValueError):
    pass


class _ExecutionFailure(Exception):
    def __init__(self, retry_count: int) -> None:
        super().__init__()
        self.retry_count = retry_count


class ToolExecutor:
    """Resolve, authorize, execute, validate and standardize tool calls."""

    def __init__(self, registry, adapter_resolver, governance) -> None:
        self._registry = registry
        self._adapter_resolver = adapter_resolver
        self._governance = governance

    async def invoke(
        self,
        name: str,
        arguments: Mapping[str, object],
        context: ExecutionContext,
    ) -> ToolResult:
        started = time.monotonic()
        self._check_cancellation(context)

        try:
            definition = await self._registry.resolve(name)
        except AmbiguousToolVersionError:
            return self._failure(
                name,
                "",
                context,
                started,
                "tool.ambiguous_version",
                "Tool has multiple versions",
                retryable=False,
            )
        except (ToolNotFoundError, LookupError):
            return self._failure(
                name,
                "",
                context,
                started,
                "tool.not_found",
                "Tool was not found",
                retryable=False,
            )
        except Exception:
            return self._failure(
                name,
                "",
                context,
                started,
                "tool.registry_error",
                "Tool registry failed",
                retryable=False,
            )

        try:
            self._validate_schema(arguments, definition.input_schema)
        except (TypeError, _SchemaValidationError):
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "tool.invalid_arguments",
                "Arguments do not match the tool schema",
                retryable=False,
            )

        action = Action(
             action_id=context.request_id,
            capability=definition.permission,
            arguments=dict(arguments),
            resource_refs=(),
         tool_name=definition.name,
        )

        try:
            authorization = await self._governance.authorize(context, action)
        except asyncio.CancelledError:
            raise
        except Exception:
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "governance.error",
                "Governance authorization failed",
                retryable=False,
            )

        if authorization.approval_required:
            if authorization.approval_id is None:
                return self._failure(
                    name,
                    definition.version,
                    context,
                    started,
                    "approval_required",
                    "Approval is required",
                    retryable=False,
                )

            try:
                approved = await self._governance.consume_approval(
                    approval_id=authorization.approval_id,
                    principal=context.principal,
                    action=action,
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                approved = False

            if not approved:
                return self._failure(
                    name,
                    definition.version,
                    context,
                    started,
                    "approval_required",
                    "Approval is invalid or expired",
                    retryable=False,
                )

        if not authorization.allow:
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "governance.denied",
                "Governance denied the action",
                retryable=False,
            )

        if not definition.adapter_key:
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "adapter.not_found",
                "Tool adapter was not found",
                retryable=False,
            )

        try:
            adapter = await self._adapter_resolver.resolve(
                definition.adapter_key,
                definition.version,
            )
        except asyncio.CancelledError:
            raise
        except (AdapterResolutionError, LookupError):
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "adapter.not_found",
                "Tool adapter was not found",
                retryable=False,
            )
        except Exception:
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "adapter.resolution_error",
                "Tool adapter resolution failed",
                retryable=False,
            )

        operation_metadata = {
            "tool_name": definition.name,
            "tool_version": definition.version,
            "permission": definition.permission,
            "risk_level": definition.risk_level.value,
            "idempotent": definition.idempotent,
        }

        try:
            output, retry_count = await self._execute_with_retry(
                adapter,
                arguments,
                context,
                definition,
                operation_metadata,
            )
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "tool.timeout",
                "Tool execution timed out",
                retryable=True,
            )
        except _ExecutionFailure as failure:
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "tool.execution_error",
                "Tool execution failed",
                retryable=False,
                retry_count=failure.retry_count,
            )
        except Exception:
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "tool.execution_error",
                "Tool execution failed",
                retryable=False,
            )

        try:
            self._validate_schema(output, definition.output_schema)
        except (TypeError, _SchemaValidationError):
            return self._failure(
                name,
                definition.version,
                context,
                started,
                "tool.invalid_result",
                "Tool result does not match the output schema",
                retryable=False,
                retry_count=retry_count,
            )

        public_output = self._sanitize_output(output)
        return ToolResult(
            tool_name=name,
            tool_version=definition.version,
            status=ToolStatus.SUCCEEDED,
            output=public_output,
            error=None,
            duration_ms=self._duration_ms(started),
            retry_count=retry_count,
            side_effects=(),
            idempotency_key=context.idempotency_key,
            trace_id=context.trace_id,
        )

    async def _execute_with_retry(
        self,
        adapter,
        arguments: Mapping[str, object],
        context: ExecutionContext,
        definition: ToolDefinition,
        operation_metadata: Mapping[str, object],
    ) -> tuple[object, int]:
        deadline = self._execution_deadline(context, definition.timeout_seconds)
        attempts = definition.retry_policy.max_attempts
        retry_count = 0

        for attempt in range(attempts):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError

            try:
                output = await asyncio.wait_for(
                    adapter.invoke(
                        arguments,
                        context,
                        operation_metadata=operation_metadata,
                    ),
                    timeout=remaining,
                )
                return output, retry_count
            except asyncio.CancelledError:
                raise
            except TimeoutError:
                raise
            except Exception as exc:
                retryable = (
                    definition.idempotent
                    and type(exc).__name__
                    in definition.retry_policy.retryable_errors
                )
                if not retryable or attempt + 1 >= attempts:
                    raise _ExecutionFailure(retry_count) from exc
                retry_count += 1

        raise RuntimeError("retry loop exhausted")

    @staticmethod
    def _check_cancellation(context: ExecutionContext) -> None:
        token = context.cancellation_token
        if token is not None and token.cancelled:
            raise asyncio.CancelledError

    @staticmethod
    def _execution_deadline(
        context: ExecutionContext,
        timeout_seconds: float,
    ) -> float:
        deadline = time.monotonic() + timeout_seconds
        context_deadline = context.deadline

        if context_deadline is not None:
            deadline_value = context_deadline
            if deadline_value.tzinfo is None:
                deadline_value = deadline_value.replace(tzinfo=timezone.utc)
            context_timestamp = deadline_value.timestamp()
            now_timestamp = datetime.now(timezone.utc).timestamp()
            deadline = min(
                deadline,
                time.monotonic() + max(0.0, context_timestamp - now_timestamp),
            )

        return deadline

    @staticmethod
    def _validate_schema(value: object, schema: Mapping[str, object]) -> None:
        errors = _validate_json_schema(value, schema, "$")
        if errors:
            raise _SchemaValidationError(errors[0])

    @staticmethod
    def _sanitize_output(value: object) -> object:
        if isinstance(value, Mapping):
            return {
                key: ToolExecutor._sanitize_output(item)
                for key, item in value.items()
                if not _is_sensitive_key(key)
            }
        if isinstance(value, (list, tuple)):
            return [ToolExecutor._sanitize_output(item) for item in value]
        return value

    @staticmethod
    def _duration_ms(started: float) -> int:
        return int((time.monotonic() - started) * 1000)

    def _failure(
        self,
        tool_name: str,
        tool_version: str,
        context: ExecutionContext,
        started: float,
        code: str,
        message: str,
        *,
        retryable: bool,
        retry_count: int = 0,
    ) -> ToolResult:
        return ToolResult(
            tool_name=tool_name,
            tool_version=tool_version,
            status=(
                ToolStatus.TIMED_OUT
                if code == "tool.timeout"
                else ToolStatus.FAILED
            ),
            output=None,
            error=JarvisError(
                code=code,
                message=message,
                retryable=retryable,
                trace_id=context.trace_id,
                step_id=context.step_id,
            ),
            duration_ms=self._duration_ms(started),
            retry_count=retry_count,
            side_effects=(),
            idempotency_key=context.idempotency_key,
            trace_id=context.trace_id,
        )


def _is_sensitive_key(key: object) -> bool:
    if not isinstance(key, str):
        return False
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in _SENSITIVE_KEY_PARTS)


def _validate_json_schema(
    value: object,
    schema: Mapping[str, object],
    path: str,
) -> list[str]:
    errors: list[str] = []

    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: const mismatch")

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: enum mismatch")

    expected_type = schema.get("type")
    if expected_type is not None:
        expected_types = (
            tuple(expected_type)
            if isinstance(expected_type, (list, tuple))
            else (expected_type,)
        )
        if not any(_matches_type(value, item) for item in expected_types):
            errors.append(f"{path}: invalid type")
            return errors

    if isinstance(value, Mapping):
        required = schema.get("required", ())
        if isinstance(required, (list, tuple)):
            for key in required:
                if key not in value:
                    errors.append(f"{path}.{key}: required")

        properties = schema.get("properties", {})
        if isinstance(properties, Mapping):
            for key, property_schema in properties.items():
                if key in value and isinstance(property_schema, Mapping):
                    errors.extend(
                        _validate_json_schema(
                            value[key],
                            property_schema,
                            f"{path}.{key}",
                        )
                    )

        if schema.get("additionalProperties") is False:
            allowed = set(properties) if isinstance(properties, Mapping) else set()
            for key in value:
                if key not in allowed:
                    errors.append(f"{path}.{key}: additional property")

    if isinstance(value, list):
        items = schema.get("items")
        if isinstance(items, Mapping):
            for index, item in enumerate(value):
                errors.extend(
                    _validate_json_schema(item, items, f"{path}[{index}]")
                )

        min_items = schema.get("minItems")
        if isinstance(min_items, int) and len(value) < min_items:
            errors.append(f"{path}: too few items")

        max_items = schema.get("maxItems")
        if isinstance(max_items, int) and len(value) > max_items:
            errors.append(f"{path}: too many items")

    if isinstance(value, str):
        min_length = schema.get("minLength")
        if isinstance(min_length, int) and len(value) < min_length:
            errors.append(f"{path}: string too short")

        max_length = schema.get("maxLength")
        if isinstance(max_length, int) and len(value) > max_length:
            errors.append(f"{path}: string too long")

        pattern = schema.get("pattern")
        if isinstance(pattern, str):
            try:
                if re.search(pattern, value) is None:
                    errors.append(f"{path}: pattern mismatch")
            except re.error:
                errors.append(f"{path}: invalid schema pattern")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        if isinstance(minimum, (int, float)) and value < minimum:
            errors.append(f"{path}: below minimum")

        maximum = schema.get("maximum")
        if isinstance(maximum, (int, float)) and value > maximum:
            errors.append(f"{path}: above maximum")

    for combination in ("allOf", "anyOf", "oneOf"):
        alternatives = schema.get(combination)
        if not isinstance(alternatives, (list, tuple)):
            continue
        validation_counts = []
        for alternative in alternatives:
            if isinstance(alternative, Mapping):
                validation_counts.append(
                    not _validate_json_schema(value, alternative, path)
                )
        if combination == "allOf" and not all(validation_counts):
            errors.append(f"{path}: allOf mismatch")
        if combination == "anyOf" and not any(validation_counts):
            errors.append(f"{path}: anyOf mismatch")
        if combination == "oneOf" and sum(validation_counts) != 1:
            errors.append(f"{path}: oneOf mismatch")

    return errors


def _matches_type(value: object, expected: object) -> bool:
    if expected == "object":
        return isinstance(value, Mapping)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return False
