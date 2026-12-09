"""Agent-agnostic task-scheduling environment.

The environment owns all mutable state. It exposes immutable snapshots to the
agent and validates every mutation. It has no notion of "finish": finishing is
an agent control signal, not an environment action.
"""

from __future__ import annotations

from typing import Iterable

from agent.types import (
    EnvError,
    InvariantError,
    Priority,
    Snapshot,
    Status,
    Task,
)

INITIAL_REMAINING_MIN = 180
MAX_TASKS = 50


class Environment:
    """Mutable world state for the scheduling agent.

    Lifecycle of ``add_task``: allowed before a run starts or between cycles
    (after ``act`` and before the next ``observe``). A task added after the
    agent finished is only processed by a new run.
    """

    def __init__(
        self,
        tasks: Iterable[Task] | None = None,
        remaining_min: int = INITIAL_REMAINING_MIN,
        max_tasks: int = MAX_TASKS,
    ) -> None:
        if not isinstance(remaining_min, int) or remaining_min < 0:
            raise ValueError(f"remaining_min tidak boleh negatif: {remaining_min!r}")
        if not isinstance(max_tasks, int) or max_tasks <= 0:
            raise ValueError(f"max_tasks harus > 0: {max_tasks!r}")

        self._tasks: dict[str, Task] = {}
        self._schedule: list[str] = []
        self._remaining_min = remaining_min
        self._initial_remaining_min = remaining_min
        self._max_tasks = max_tasks
        self._version = 0

        for task in tasks or ():
            self.add_task(task)

    # ------------------------------------------------------------------ read
    @property
    def remaining_min(self) -> int:
        return self._remaining_min

    @property
    def version(self) -> int:
        return self._version

    @property
    def initial_remaining_min(self) -> int:
        return self._initial_remaining_min

    @property
    def max_tasks(self) -> int:
        return self._max_tasks

    def get_task_state(self) -> Snapshot:
        """Return an immutable deep copy of the current state."""
        return Snapshot(
            version=self._version,
            remaining_min=self._remaining_min,
            initial_remaining_min=self._initial_remaining_min,
            tasks=tuple(task.view() for task in self._tasks.values()),
            schedule=tuple(self._schedule),
        )

    # ----------------------------------------------------------------- write
    def add_task(self, task: Task) -> None:
        """External event: add a new Pending task.

        Raises ``EnvError`` with a stable code on rejection.
        """
        if not isinstance(task, Task):
            raise EnvError("INVALID_TASK", f"objek bukan Task: {type(task).__name__}")
        self._validate_task_fields(task)
        if task.id in self._tasks:
            raise EnvError("DUPLICATE_ID", f"id task sudah dipakai: {task.id}")
        if task.status != Status.PENDING:
            raise EnvError(
                "INVALID_TASK",
                f"task baru harus berstatus Pending, bukan {task.status.value}",
            )
        if len(self._tasks) >= self._max_tasks:
            raise EnvError(
                "MAX_TASKS_REACHED",
                f"jumlah task sudah mencapai batas {self._max_tasks}",
            )

        # Store an owned copy: a caller keeping a reference to ``task`` must not
        # be able to mutate environment state behind the agent's back.
        self._tasks[task.id] = Task(
            id=task.id,
            name=task.name,
            priority=task.priority,
            due_in_days=task.due_in_days,
            duration_min=task.duration_min,
            status=Status.PENDING,
        )
        self._version += 1

    def schedule_task(self, task_id: str) -> None:
        """Schedule a Pending task if it fits in the remaining time."""
        task = self._get_pending(task_id)
        if task.duration_min > self._remaining_min:
            raise EnvError(
                "INSUFFICIENT_TIME",
                (
                    f"durasi {task.duration_min} menit melebihi sisa waktu "
                    f"{self._remaining_min} menit untuk task {task_id}"
                ),
            )

        task.status = Status.SCHEDULED
        self._schedule.append(task.id)
        self._remaining_min -= task.duration_min
        self._version += 1

    def postpone_task(self, task_id: str) -> None:
        """Postpone a Pending task without touching remaining time."""
        task = self._get_pending(task_id)
        task.status = Status.POSTPONED
        self._version += 1

    # ------------------------------------------------------------- invariant
    def check_invariants(self, snapshot: Snapshot | None = None) -> None:
        """Validate the post-finish invariants.

        Raises ``InvariantError`` (an ``EnvError``) when a bug is detected.
        """
        snap = snapshot or self.get_task_state()

        pending = [task.id for task in snap.tasks if task.status == Status.PENDING]
        if pending:
            raise InvariantError(f"masih ada task Pending setelah finish: {pending}")

        if len(snap.schedule) != len(set(snap.schedule)):
            raise InvariantError(f"schedule mengandung id ganda: {snap.schedule}")

        by_id = {task.id: task for task in snap.tasks}
        for task_id in snap.schedule:
            task = by_id.get(task_id)
            if task is None:
                raise InvariantError(f"id di schedule tidak dikenal: {task_id}")
            if task.status != Status.SCHEDULED:
                raise InvariantError(
                    f"id di schedule tidak berstatus Scheduled: {task_id}"
                )

        scheduled_total = sum(
            task.duration_min
            for task in snap.tasks
            if task.status == Status.SCHEDULED
        )
        consumed = snap.initial_remaining_min - snap.remaining_min
        if scheduled_total != consumed:
            raise InvariantError(
                "total durasi scheduled tidak sama dengan waktu terpakai: "
                f"{scheduled_total} != {consumed}"
            )
        if snap.remaining_min < 0:
            raise InvariantError(f"remaining_min negatif: {snap.remaining_min}")

    # --------------------------------------------------------------- private
    def _get_pending(self, task_id: str) -> Task:
        task = self._tasks.get(task_id)
        if task is None:
            raise EnvError("TASK_NOT_FOUND", f"task tidak ditemukan: {task_id}")
        if task.status != Status.PENDING:
            raise EnvError(
                "TASK_NOT_PENDING",
                f"task {task_id} berstatus {task.status.value}, bukan Pending",
            )
        return task

    @staticmethod
    def _validate_task_fields(task: Task) -> None:
        if not task.id.strip():
            raise EnvError("INVALID_TASK", "id tidak boleh kosong")
        if not task.name.strip():
            raise EnvError("INVALID_TASK", "name tidak boleh kosong")
        if task.duration_min <= 0:
            raise EnvError(
                "INVALID_TASK", f"duration_min harus > 0: {task.duration_min}"
            )
        if task.due_in_days < 0:
            raise EnvError(
                "INVALID_TASK", f"due_in_days tidak boleh negatif: {task.due_in_days}"
            )
        if not isinstance(task.priority, Priority):
            raise EnvError("INVALID_TASK", f"priority tidak valid: {task.priority!r}")
        if not isinstance(task.status, Status):
            raise EnvError("INVALID_TASK", f"status tidak valid: {task.status!r}")
