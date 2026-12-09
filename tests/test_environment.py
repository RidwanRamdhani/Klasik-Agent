from __future__ import annotations

import pytest

from agent.types import EnvError, Priority, Snapshot, Status, Task
from environment import Environment


def make_task(
    task_id: str = "A",
    *,
    priority: Priority = Priority.MEDIUM,
    due_in_days: int = 3,
    duration_min: int = 30,
    status: Status = Status.PENDING,
) -> Task:
    return Task(
        id=task_id,
        name=f"Task {task_id}",
        priority=priority,
        due_in_days=due_in_days,
        duration_min=duration_min,
        status=status,
    )


# --------------------------------------------------------------------- happy
def test_schedule_task_success() -> None:
    env = Environment([make_task("A", duration_min=120)])
    env.schedule_task("A")

    snap = env.get_task_state()
    assert snap.remaining_min == 60
    assert snap.schedule == ("A",)
    assert snap.tasks[0].status == Status.SCHEDULED
    env.check_invariants()


def test_postpone_task_does_not_consume_time() -> None:
    env = Environment([make_task("A", duration_min=120)])
    env.postpone_task("A")

    snap = env.get_task_state()
    assert snap.remaining_min == 180
    assert snap.schedule == ()
    assert snap.tasks[0].status == Status.POSTPONED
    env.check_invariants()


def test_task_exactly_fits_remaining_time() -> None:
    env = Environment([make_task("A", duration_min=180)])
    env.schedule_task("A")
    assert env.remaining_min == 0


# ---------------------------------------------------------------- rejections
def test_schedule_over_remaining_is_rejected_without_mutation() -> None:
    env = Environment([make_task("A", duration_min=181)])
    before = env.get_task_state()

    with pytest.raises(EnvError) as excinfo:
        env.schedule_task("A")

    assert excinfo.value.code == "INSUFFICIENT_TIME"
    assert env.get_task_state() == before


def test_schedule_unknown_id() -> None:
    env = Environment([make_task("A")])
    with pytest.raises(EnvError) as excinfo:
        env.schedule_task("Z")
    assert excinfo.value.code == "TASK_NOT_FOUND"


def test_schedule_non_pending_task() -> None:
    env = Environment([make_task("A")])
    env.schedule_task("A")
    with pytest.raises(EnvError) as excinfo:
        env.schedule_task("A")
    assert excinfo.value.code == "TASK_NOT_PENDING"


def test_postpone_non_pending_task() -> None:
    env = Environment([make_task("A")])
    env.postpone_task("A")
    with pytest.raises(EnvError) as excinfo:
        env.postpone_task("A")
    assert excinfo.value.code == "TASK_NOT_PENDING"


def test_add_duplicate_id() -> None:
    env = Environment([make_task("A")])
    with pytest.raises(EnvError) as excinfo:
        env.add_task(make_task("A"))
    assert excinfo.value.code == "DUPLICATE_ID"


def test_add_task_must_be_pending() -> None:
    env = Environment()
    with pytest.raises(EnvError) as excinfo:
        env.add_task(make_task("A", status=Status.SCHEDULED))
    assert excinfo.value.code == "INVALID_TASK"


def test_max_tasks_reached() -> None:
    env = Environment(max_tasks=2)
    env.add_task(make_task("A"))
    env.add_task(make_task("B"))
    with pytest.raises(EnvError) as excinfo:
        env.add_task(make_task("C"))
    assert excinfo.value.code == "MAX_TASKS_REACHED"


# ---------------------------------------------------------------- validation
@pytest.mark.parametrize(
    "kwargs",
    [
        {"duration_min": 0},
        {"duration_min": -5},
        {"due_in_days": -1},
    ],
)
def test_invalid_task_fields_raise_value_error(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        make_task("A", **kwargs)


def test_invalid_priority_and_status_raise_value_error() -> None:
    with pytest.raises(ValueError):
        Task("A", "A", "Urgent", 1, 10)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        make_task("A", status="Bogus")  # type: ignore[arg-type]


def test_negative_remaining_rejected() -> None:
    with pytest.raises(ValueError):
        Environment(remaining_min=-1)


# ------------------------------------------------------------------ snapshot
def test_snapshot_is_immutable_copy() -> None:
    task = make_task("A")
    env = Environment([task])
    snap = env.get_task_state()

    task.status = Status.POSTPONED  # caller-side mutation must not leak
    env.schedule_task("A")

    assert snap.tasks[0].status == Status.PENDING
    assert snap.remaining_min == 180
    assert snap.schedule == ()
    with pytest.raises(Exception):
        snap.tasks[0].status = Status.SCHEDULED  # type: ignore[misc]


def test_snapshot_copies_schedule_list() -> None:
    env = Environment([make_task("A")])
    snap_before = env.get_task_state()
    env.schedule_task("A")
    snap_after = env.get_task_state()

    assert snap_before.schedule == ()
    assert snap_after.schedule == ("A",)


def test_invariant_detects_pending_tasks() -> None:
    env = Environment([make_task("A")])
    with pytest.raises(EnvError) as excinfo:
        env.check_invariants()
    assert excinfo.value.code == "INVARIANT_VIOLATED"


def test_snapshot_carries_initial_remaining() -> None:
    env = Environment([make_task("A")], remaining_min=100)
    assert env.get_task_state().initial_remaining_min == 100
