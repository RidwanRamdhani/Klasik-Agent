from __future__ import annotations

from agent.agent import SchedulerAgent, _execute, initial_state
from agent.types import (
    Action,
    Decision,
    Priority,
    Snapshot,
    Status,
    Task,
    TaskView,
    TraceEntry,
)
from environment import Environment


def make_task(
    task_id: str,
    priority: Priority,
    due_in_days: int,
    duration_min: int,
) -> Task:
    return Task(
        id=task_id,
        name=f"Task {task_id}",
        priority=priority,
        due_in_days=due_in_days,
        duration_min=duration_min,
    )


def base_tasks() -> list[Task]:
    return [
        make_task("A", Priority.HIGH, 1, 120),
        make_task("B", Priority.MEDIUM, 3, 60),
        make_task("C", Priority.LOW, 7, 30),
    ]


def trace_tuples(history: tuple[TraceEntry, ...]) -> list[tuple]:
    return [
        (
            entry.rule_id,
            entry.action,
            entry.task_id,
            entry.remaining_before,
            entry.remaining_after,
        )
        for entry in history
    ]


# ---------------------------------------------------------------- scenario 9.1
def test_scenario_9_1_exact_trace() -> None:
    env = Environment(base_tasks())
    result = SchedulerAgent(env).run()

    assert result.finished is True
    assert result.error is None
    assert trace_tuples(result.history) == [
        ("R2", "schedule", "A", 180, 60),
        ("R2", "schedule", "B", 60, 0),
        ("R1", "postpone", "C", 0, 0),
        ("R3", "finish", None, 0, 0),
    ]
    assert result.scheduled == ("A", "B")
    assert result.postponed == ("C",)
    assert result.pending == ()
    assert result.snapshot.remaining_min == 0
    assert result.summary()["remaining_min"] == 0


# ---------------------------------------------------------------- scenario 9.2
def test_scenario_9_2_injection_after_first_act() -> None:
    env = Environment(base_tasks())
    agent = SchedulerAgent(env)

    injected = False
    entries: list[TraceEntry] = []
    for chunk in agent.stream():
        if "act" not in chunk:
            continue
        entries.extend(chunk["act"].get("history", []))
        if not injected:
            env.add_task(make_task("D", Priority.HIGH, 1, 60))
            injected = True

    assert injected is True
    assert trace_tuples(tuple(entries)) == [
        ("R2", "schedule", "A", 180, 60),
        ("R2", "schedule", "D", 60, 0),
        ("R1", "postpone", "B", 0, 0),
        ("R1", "postpone", "C", 0, 0),
        ("R3", "finish", None, 0, 0),
    ]
    snap = env.get_task_state()
    assert snap.schedule == ("A", "D")
    assert [t.status for t in snap.tasks] == [
        Status.SCHEDULED,
        Status.POSTPONED,
        Status.POSTPONED,
        Status.SCHEDULED,
    ]
    env.check_invariants()


# --------------------------------------------------------------- guard limits
def test_ten_tasks_finish_without_abort() -> None:
    tasks = [make_task(f"T{i:02d}", Priority.MEDIUM, 3, 10) for i in range(10)]
    env = Environment(tasks)
    agent = SchedulerAgent(env)
    assert agent.max_steps == 10 + 5

    result = agent.run()

    assert result.error is None
    assert result.finished is True
    assert len(result.scheduled) == 10
    assert result.snapshot.remaining_min == 80
    assert result.steps == 11  # 10 actions + finish


def test_low_step_limit_aborts_explicitly() -> None:
    env = Environment(base_tasks())
    result = SchedulerAgent(env, max_steps=1).run()

    assert result.finished is True
    assert result.error == "MAX_STEPS_REACHED"
    assert result.steps == 2
    assert set(result.pending) == {"B", "C"}
    assert result.history[-1].status == "abort"
    assert "MAX_STEPS_REACHED" in result.history[-1].message


def test_recursion_limit_is_derived_from_max_steps() -> None:
    agent = SchedulerAgent(Environment(), max_steps=7)
    assert agent.recursion_limit == 3 * 7 + 20


# ------------------------------------------------------------------ edge cases
def test_empty_environment_finishes_immediately() -> None:
    result = SchedulerAgent(Environment()).run()
    assert result.finished is True
    assert result.error is None
    assert result.steps == 1
    assert result.scheduled == ()
    assert result.history[0].rule_id == "R3"


def test_task_exactly_matching_remaining_is_scheduled() -> None:
    env = Environment([make_task("A", Priority.HIGH, 1, 180)])
    result = SchedulerAgent(env).run()
    assert result.scheduled == ("A",)
    assert result.snapshot.remaining_min == 0


def test_task_one_minute_over_remaining_is_postponed() -> None:
    env = Environment([make_task("A", Priority.HIGH, 1, 181)])
    result = SchedulerAgent(env).run()
    assert result.scheduled == ()
    assert result.postponed == ("A",)
    assert result.snapshot.remaining_min == 180


def test_all_tasks_too_large_are_postponed_then_finish() -> None:
    env = Environment(
        [
            make_task("A", Priority.HIGH, 1, 200),
            make_task("B", Priority.LOW, 7, 300),
        ]
    )
    result = SchedulerAgent(env).run()
    assert result.postponed == ("A", "B")
    assert result.history[-1].rule_id == "R3"


# -------------------------------------------------------------- act fail-fast
def test_rejected_action_aborts_and_keeps_state() -> None:
    env = Environment([make_task("A", Priority.HIGH, 1, 30)])
    env.schedule_task("A")
    before = env.get_task_state()

    stale_view = TaskView(
        id="A",
        name="Task A",
        priority=Priority.HIGH,
        due_in_days=1,
        duration_min=30,
        status=Status.PENDING,
    )
    state = initial_state()
    state.update(
        snapshot=Snapshot(
            version=0,
            remaining_min=180,
            initial_remaining_min=180,
            tasks=(stale_view,),
            schedule=(),
        ),
        decision=Decision("R2", Action("schedule", "A")),
        step=1,
    )

    out = _execute(env, state)

    assert out["finished"] is True
    assert out["error"] == "TASK_NOT_PENDING"
    assert out["history"][0].status == "rejected"
    assert env.get_task_state() == before


def test_unknown_action_aborts() -> None:
    env = Environment()
    state = initial_state()
    state.update(
        snapshot=env.get_task_state(),
        decision=Decision("RX", Action("dance")),  # type: ignore[arg-type]
        step=1,
    )
    out = _execute(env, state)
    assert out["error"] == "UNKNOWN_ACTION"


# ----------------------------------------------------------- lifecycle add_task
def test_add_task_after_finish_needs_a_new_run() -> None:
    env = Environment([make_task("A", Priority.HIGH, 1, 120)])
    first = SchedulerAgent(env).run()
    assert first.scheduled == ("A",)

    env.add_task(make_task("E", Priority.MEDIUM, 3, 30))
    assert "E" in [t.id for t in env.get_task_state().tasks]
    assert [t.status for t in env.get_task_state().tasks] == [
        Status.SCHEDULED,
        Status.PENDING,
    ]

    second = SchedulerAgent(env).run()
    assert second.scheduled == ("A", "E")
    assert second.pending == ()


def test_add_task_between_cycles_is_processed() -> None:
    env = Environment(base_tasks())
    agent = SchedulerAgent(env)
    injected = False
    for chunk in agent.stream():
        if "act" in chunk and not injected:
            env.add_task(make_task("D", Priority.HIGH, 1, 60))
            injected = True

    assert env.get_task_state().schedule == ("A", "D")
    env.check_invariants()
