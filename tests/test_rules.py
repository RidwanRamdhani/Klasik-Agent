from __future__ import annotations

from agent.rules import RULES, decide
from agent.types import Priority, Snapshot, Status, TaskView


def view(
    task_id: str,
    priority: Priority,
    due_in_days: int,
    duration_min: int,
    status: Status = Status.PENDING,
) -> TaskView:
    return TaskView(
        id=task_id,
        name=task_id,
        priority=priority,
        due_in_days=due_in_days,
        duration_min=duration_min,
        status=status,
    )


def snap(
    tasks: tuple[TaskView, ...],
    remaining_min: int = 180,
    schedule: tuple[str, ...] = (),
) -> Snapshot:
    return Snapshot(
        version=0,
        remaining_min=remaining_min,
        initial_remaining_min=180,
        tasks=tasks,
        schedule=schedule,
    )


def test_rules_order_is_explicit() -> None:
    assert [rule.id for rule in RULES] == ["R1", "R2", "R3"]


def test_empty_snapshot_finishes() -> None:
    decision = decide(snap(()))
    assert decision.rule_id == "R3"
    assert decision.action.kind == "finish"


def test_infeasible_task_is_postponed() -> None:
    decision = decide(snap((view("A", Priority.HIGH, 1, 200),)))
    assert decision.rule_id == "R1"
    assert decision.action.kind == "postpone"
    assert decision.action.task_id == "A"


def test_r1_uses_smallest_id_for_multiple_infeasible() -> None:
    decision = decide(
        snap(
            (
                view("C", Priority.LOW, 7, 200),
                view("B", Priority.HIGH, 1, 300),
            )
        )
    )
    assert decision.rule_id == "R1"
    assert decision.action.task_id == "B"


def test_r1_takes_precedence_over_feasible_tasks() -> None:
    decision = decide(
        snap(
            (
                view("A", Priority.HIGH, 1, 200),
                view("B", Priority.LOW, 7, 10),
            )
        )
    )
    assert decision.rule_id == "R1"
    assert decision.action.task_id == "A"


def test_r2_schedules_highest_score() -> None:
    decision = decide(
        snap(
            (
                view("A", Priority.HIGH, 7, 10),  # 4
                view("B", Priority.MEDIUM, 1, 10),  # 5
            )
        )
    )
    assert decision.rule_id == "R2"
    assert decision.action.kind == "schedule"
    assert decision.action.task_id == "B"


def test_r2_ignores_non_pending_tasks() -> None:
    decision = decide(
        snap(
            (
                view("A", Priority.HIGH, 1, 10, Status.SCHEDULED),
                view("B", Priority.LOW, 7, 10),
            )
        )
    )
    assert decision.rule_id == "R2"
    assert decision.action.task_id == "B"


def test_r2_tie_break_nearest_deadline() -> None:
    decision = decide(
        snap(
            (
                view("A", Priority.MEDIUM, 3, 10),  # 4
                view("B", Priority.MEDIUM, 1, 10),  # 5, not a tie
            )
        )
    )
    assert decision.action.task_id == "B"

    # Exact score tie: High+7 (4) vs Medium+4 (3)? Build with same score:
    # High+4 = 4 and Medium+3 = 4.
    decision = decide(
        snap(
            (
                view("A", Priority.HIGH, 4, 10),
                view("B", Priority.MEDIUM, 3, 10),
            )
        )
    )
    assert decision.action.task_id == "B"  # nearest deadline


def test_r2_tie_break_shortest_then_id() -> None:
    decision = decide(
        snap(
            (
                view("A", Priority.HIGH, 1, 60),
                view("B", Priority.HIGH, 1, 30),
            )
        )
    )
    assert decision.action.task_id == "B"

    decision = decide(
        snap(
            (
                view("B", Priority.HIGH, 1, 30),
                view("A", Priority.HIGH, 1, 30),
            )
        )
    )
    assert decision.action.task_id == "A"


def test_decide_does_not_mutate_snapshot() -> None:
    snapshot = snap(
        (
            view("A", Priority.HIGH, 1, 200),
            view("B", Priority.LOW, 7, 10),
        )
    )
    before = snapshot
    decide(snapshot)
    assert snapshot == before
