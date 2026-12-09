"""Domain types shared by the environment and the agent.

This module is intentionally free of LangGraph imports so that the domain
model can be tested in isolation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Literal

ActionKind = Literal["schedule", "postpone", "finish", "abort"]


class Priority(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class Status(str, Enum):
    PENDING = "Pending"
    SCHEDULED = "Scheduled"
    POSTPONED = "Postponed"


class EnvError(Exception):
    """Domain error raised by the environment.

    The stable ``code`` attribute is the contract; callers must not parse the
    human-readable message.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class InvariantError(EnvError):
    """Raised when a post-run invariant is violated (a programming bug)."""

    def __init__(self, message: str) -> None:
        super().__init__("INVARIANT_VIOLATED", message)


@dataclass
class Task:
    """Mutable task record owned by the environment.

    Inputs are validated at construction time. ``Environment.add_task`` still
    re-validates because it is the public boundary for external events.
    """

    id: str
    name: str
    priority: Priority
    due_in_days: int
    duration_min: int
    status: Status = Status.PENDING

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("id tidak boleh kosong")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name tidak boleh kosong")
        if not isinstance(self.due_in_days, int) or self.due_in_days < 0:
            raise ValueError(f"due_in_days tidak boleh negatif: {self.due_in_days!r}")
        if not isinstance(self.duration_min, int) or self.duration_min <= 0:
            raise ValueError(f"duration_min harus > 0: {self.duration_min!r}")
        try:
            self.priority = Priority(self.priority)
        except ValueError as exc:
            raise ValueError(f"priority tidak valid: {self.priority!r}") from exc
        try:
            self.status = Status(self.status)
        except ValueError as exc:
            raise ValueError(f"status tidak valid: {self.status!r}") from exc

    def view(self) -> "TaskView":
        return TaskView(
            id=self.id,
            name=self.name,
            priority=self.priority,
            due_in_days=self.due_in_days,
            duration_min=self.duration_min,
            status=self.status,
        )


@dataclass(frozen=True)
class TaskView:
    """Immutable copy of a task handed to the agent."""

    id: str
    name: str
    priority: Priority
    due_in_days: int
    duration_min: int
    status: Status


@dataclass(frozen=True)
class Snapshot:
    """Immutable environment state observed by the agent."""

    version: int
    remaining_min: int
    initial_remaining_min: int
    tasks: tuple[TaskView, ...]
    schedule: tuple[str, ...]


@dataclass(frozen=True)
class Action:
    kind: ActionKind
    task_id: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class Decision:
    rule_id: str
    action: Action
    note: str = ""


@dataclass(frozen=True)
class TraceEntry:
    """One line of the agent's decision log."""

    step: int
    rule_id: str
    action: str
    task_id: str | None
    score: int | None
    remaining_before: int
    remaining_after: int
    status: str  # "ok" | "rejected" | "abort"
    message: str = ""
