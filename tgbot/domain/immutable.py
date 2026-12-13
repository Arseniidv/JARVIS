"""Helpers for immutable domain collections."""
from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType


def freeze_value(value):
    if isinstance(value, Mapping):
        return MappingProxyType(
            {key: freeze_value(item) for key, item in value.items()}
        )
    if isinstance(value, tuple):
        return tuple(freeze_value(item) for item in value)
    if isinstance(value, list):
        return tuple(freeze_value(item) for item in value)
    if isinstance(value, set):
        return frozenset(freeze_value(item) for item in value)
    return value


def immutable_mapping(value: Mapping[str, object] | None):
    return freeze_value(value or {})


def to_plain(value):
    if isinstance(value, Mapping):
        return {key: to_plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list, frozenset)):
        return [to_plain(item) for item in value]
    return value
