"""Task scoring configuration and ranking.

Kept pure: no I/O, no environment mutation. Weights are additive, so a
``Medium`` task due tomorrow (5) beats a ``High`` task due in a week (4).
This is intentional and documented in ``desain_A_classical_agent.txt``.
"""

from __future__ import annotations

from agent.types import Priority, TaskView

PRIORITY_POINTS: dict[Priority, int] = {
    Priority.HIGH: 3,
    Priority.MEDIUM: 2,
    Priority.LOW: 1,
}


def deadline_points(due_in_days: int) -> int:
    """Deadline points: <= 1 day = 3, <= 3 days = 2, otherwise 1.

    ``due_in_days <= 0`` counts as overdue and also receives 3 points.
    """
    if due_in_days <= 1:
        return 3
    if due_in_days <= 3:
        return 2
    return 1


def score(task: TaskView) -> int:
    return PRIORITY_POINTS[task.priority] + deadline_points(task.due_in_days)


def rank_key(task: TaskView) -> tuple[int, int, int, str]:
    """Sort key: highest score, nearest deadline, shortest duration, then id."""
    return (-score(task), task.due_in_days, task.duration_min, task.id)
