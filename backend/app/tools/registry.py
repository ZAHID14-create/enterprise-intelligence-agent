"""Tool registry exposing tool metadata and lookup for dynamic selection."""

from __future__ import annotations

from typing import Optional

from app.tools.base import BaseTool


class ToolRegistry:
    def __init__(self, tools: list[BaseTool] | None = None) -> None:
        self._tools: dict[str, BaseTool] = {}
        for tool in tools or []:
            self.register(tool)

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Optional[BaseTool]:
        return self._tools.get(name)

    def list_tools(self) -> list[BaseTool]:
        return list(self._tools.values())

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def describe_for_prompt(self) -> str:
        return "\n".join(
            f"- {t.name}: {t.description} | args={t.argument_hint}"
            for t in self._tools.values()
        )
