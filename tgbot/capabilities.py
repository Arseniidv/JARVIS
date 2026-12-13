"""Capability Registry — программный реестр возможностей JARVIS."""
from __future__ import annotations

from copy import deepcopy


class CapabilityRegistry:
    def __init__(self):
        self._definitions = {}

    def register(self, definition):
        function = definition.get("function", {})
        name = function.get("name")
        if not name:
            raise ValueError("Capability definition requires function.name")
        self._definitions[name] = deepcopy(definition)

    def refresh(self, definitions):
        refreshed = {}
        for definition in definitions:
            function = definition.get("function", {})
            name = function.get("name")
            if not name:
                raise ValueError("Capability definition requires function.name")
            refreshed[name] = deepcopy(definition)
        self._definitions = refreshed

    def get(self, name):
        definition = self._definitions.get(name)
        return deepcopy(definition) if definition else None

    def list(self):
        return [
            deepcopy(definition)
            for _, definition in sorted(self._definitions.items())
        ]

    def names(self):
        return tuple(sorted(self._definitions))


CAPABILITY_REGISTRY = CapabilityRegistry()


def refresh_capabilities():
    from tgbot.tools import tool_defs

    CAPABILITY_REGISTRY.refresh(tool_defs())
    return CAPABILITY_REGISTRY


def get_registered_capabilities():
    refresh_capabilities()
    result = []
    for definition in CAPABILITY_REGISTRY.list():
        function = definition.get("function", {})
        result.append({
            "name": function.get("name"),
            "description": function.get("description"),
        })
    return result
