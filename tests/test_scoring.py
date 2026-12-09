from __future__ import annotations

import pytest

from agent.scoring import deadline_points, rank_key, score
from agent.types import Priority, Status, TaskView


def view(
    task_id: str,
    priority: Priority,
    due_in_days: int,
    duration_min: int = 30,
) -> TaskView:
    return TaskView(
        id=task_id,
        name=task_id,
        priority=priority,
        due_in_days=due_in_days,
        duration_min=duration_min,
        status=Status.PENDING,
    )


@pytest.mark.parametrize(
    ("priority", "due_in_days", "expected"),
    [
        (Priority.HIGH, 0, 6),
        (Priority.HIGH, 1, 6),
        (Priority.HIGH, 2, 5),
        (Priority.HIGH, 3, 5),
        (Priority.HIGH, 4, 4),
        (Priority.HIGH, 7, 4),
        (Priority.MEDIUM, 1, 5),
        (Priority.MEDIUM, 3, 4),
        (Priority.MEDIUM, 7, 3),
        (Priority.LOW, 0, 4),
        (Priority.LOW, 1, 4),
        (Priority.LOW, 3, 3),
        (Priority.LOW, 7, 2),
    ],
)
def test_score(priority: Priority, due_in_days: int, expected: int) -> None:
    assert score(view("A", priority, due_in_days)) == expected


@pytest.mark.parametrize(
    ("due_in_days", "expected"),
    [(0, 3), (1, 3), (2, 2), (3, 2), (4, 1), (30, 1)],
)
def test_deadline_points(due_in_days: int, expected: int) -> None:
    assert deadline_points(due_in_days) == expected


def test_medium_tomorrow_beats_high_next_week() -> None:
    medium = view("M", Priority.MEDIUM, 1)
    high = view("H", Priority.HIGH, 7)
    assert score(medium) > score(high)


def test_rank_key_orders_by_score_first() -> None:
    high = view("H", Priority.HIGH, 7)  # 4
    medium = view("M", Priority.MEDIUM, 1)  # 5
    assert min([high, medium], key=rank_key).id == "M"


def test_rank_key_tie_breaks() -> None:
    # Same score (4), different deadline: nearest deadline wins.
    late_deadline = view("A", Priority.HIGH, 4)  # 3 + 1 = 4
    near_deadline = view("B", Priority.MEDIUM, 3)  # 2 + 2 = 4
    assert min([late_deadline, near_deadline], key=rank_key).id == "B"

    # Same score and deadline, different duration.
    long_task = view("A", Priority.HIGH, 2, duration_min=60)  # 5
    short_task = view("B", Priority.HIGH, 2, duration_min=30)  # 5
    assert min([long_task, short_task], key=rank_key).id == "B"

    # Same score, deadline, duration -> id ascending.
    first = view("A", Priority.HIGH, 2, duration_min=30)
    second = view("B", Priority.HIGH, 2, duration_min=30)
    assert min([second, first], key=rank_key).id == "A"


def test_rank_key_is_deterministic() -> None:
    tasks = [view(chr(65 + i), Priority.MEDIUM, 3) for i in range(5)]
    assert sorted(tasks, key=rank_key) == sorted(tasks, key=rank_key)
