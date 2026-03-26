"""ToolRegistry — maps tool name strings to async Python callables.

Usage
-----
Register a tool:

    @tool_registry.register(
        name="create_client_profile",
        description="Creates and persists a new client profile.",
        input_schema={
            "type": "object",
            "properties": {
                "business_name": {"type": "string"},
            },
            "required": ["business_name"],
        },
    )
    async def create_client_profile(data: dict, db: AsyncSession) -> dict:
        ...

Pass the registry's tool definitions to Claude:

    response = await client.messages.create(
        tools=tool_registry.get_definitions(["create_client_profile", ...]),
        ...
    )

Execute a tool use block:

    result = await tool_registry.execute(tool_name, tool_input, db=session)
"""

from __future__ import annotations

import asyncio
import inspect
from typing import Any, Callable, Coroutine


class ToolDefinition:
    def __init__(
        self,
        name: str,
        description: str,
        input_schema: dict,
        fn: Callable,
    ) -> None:
        self.name = name
        self.description = description
        self.input_schema = input_schema
        self.fn = fn

    def to_claude_format(self) -> dict:
        """Return the dict format expected by the Anthropic messages API."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class ToolRegistry:
    """Central registry for all agent tools."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(
        self,
        name: str,
        description: str,
        input_schema: dict,
    ) -> Callable:
        """Decorator that registers a function as a named tool."""

        def decorator(fn: Callable) -> Callable:
            self._tools[name] = ToolDefinition(
                name=name,
                description=description,
                input_schema=input_schema,
                fn=fn,
            )
            return fn

        return decorator

    def get_definition(self, name: str) -> ToolDefinition:
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' is not registered.")
        return self._tools[name]

    def get_definitions(self, names: list[str]) -> list[dict]:
        """Return Claude-formatted tool definitions for the given names."""
        return [self.get_definition(n).to_claude_format() for n in names]

    def get_all_definitions(self) -> list[dict]:
        return [t.to_claude_format() for t in self._tools.values()]

    async def execute(self, name: str, tool_input: dict, **kwargs: Any) -> Any:
        """Call the registered function, injecting kwargs as extra arguments."""
        defn = self.get_definition(name)
        fn = defn.fn
        sig = inspect.signature(fn)

        # Only pass kwargs that the function actually accepts
        accepted = {k: v for k, v in kwargs.items() if k in sig.parameters}
        merged = {**tool_input, **accepted}

        if asyncio.iscoroutinefunction(fn):
            return await fn(**merged)
        return fn(**merged)

    def list_names(self) -> list[str]:
        return list(self._tools.keys())


# Global singleton used by all agents and tool modules
tool_registry = ToolRegistry()
