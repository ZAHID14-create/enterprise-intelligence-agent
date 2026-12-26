"""Working memory maintaining sliding context window and active task observations."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class ObservationEntry:
    task_id: str
    tool_name: str
    summary: str
    source_ids: list[str]
    success: bool
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class WorkingMemory:
    """Short-term investigation memory with a bounded sliding context window."""

    def __init__(self, goal: str, window_size: int = 12) -> None:
        self.goal = goal
        self.window_size = max(4, window_size)
        self._observations: deque[ObservationEntry] = deque(maxlen=self.window_size)
        self.task_states: dict[str, str] = {}
        self.tool_errors: list[dict[str, Any]] = []

    def record_observation(
        self,
        task_id: str,
        tool_name: str,
        summary: str,
        source_ids: list[str],
        success: bool,
    ) -> None:
        self._observations.append(
            ObservationEntry(
                task_id=task_id,
                tool_name=tool_name,
                summary=summary[:600],
                source_ids=source_ids,
                success=success,
            )
        )
        if not success:
            self.tool_errors.append(
                {
                    "task_id": task_id,
                    "tool_name": tool_name,
                    "summary": summary[:400],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )

    def set_task_state(self, task_id: str, state: str) -> None:
        self.task_states[task_id] = state

    def recent_observations(self, task_id: str | None = None) -> list[ObservationEntry]:
        if task_id is None:
            return list(self._observations)
        return [obs for obs in self._observations if obs.task_id == task_id]

    def format_context(self, task_id: str | None = None) -> str:
        entries = self.recent_observations(task_id)
        if not entries:
            return "No prior observations recorded yet."
        lines = []
        for idx, obs in enumerate(entries, start=1):
            src = f" [sources: {', '.join(obs.source_ids)}]" if obs.source_ids else ""
            status = "OK" if obs.success else "ERR"
            lines.append(f"{idx}. [{status}] ({obs.task_id}/{obs.tool_name}) {obs.summary}{src}")
        return "\n".join(lines)
