"""Demo runner: scenario 9.1 and 9.2 from the design document."""

from __future__ import annotations

from agent.agent import RunResult, SchedulerAgent
from agent.types import Priority, Task, TraceEntry
from environment import Environment


def task(task_id: str, priority: Priority, due_in_days: int, duration_min: int) -> Task:
    return Task(
        id=task_id,
        name=f"Task {task_id}",
        priority=priority,
        due_in_days=due_in_days,
        duration_min=duration_min,
    )


def print_trace(history: tuple[TraceEntry, ...]) -> None:
    print(f"{'step':>4}  {'rule':<4}  {'action':<8}  {'task':<4}  "
          f"{'before':>6}  {'after':>5}  {'score':>5}  status")
    for entry in history:
        print(
            f"{entry.step:>4}  {entry.rule_id:<4}  {entry.action:<8}  "
            f"{entry.task_id or '-':<4}  {entry.remaining_before:>6}  "
            f"{entry.remaining_after:>5}  "
            f"{'-' if entry.score is None else entry.score:>5}  {entry.status}"
        )


def show(title: str, result: RunResult) -> None:
    print(f"\n=== {title} ===")
    print_trace(result.history)
    print("summary:", result.summary())


def snapshot_summary(env: Environment) -> dict[str, object]:
    snap = env.get_task_state()
    return {
        "scheduled": list(snap.schedule),
        "postponed": [
            t.id for t in snap.tasks if t.status.value == "Postponed"
        ],
        "pending": [t.id for t in snap.tasks if t.status.value == "Pending"],
        "remaining_min": snap.remaining_min,
        "version": snap.version,
    }


def scenario_9_1() -> None:
    env = Environment(
        [
            task("A", Priority.HIGH, 1, 120),
            task("B", Priority.MEDIUM, 3, 60),
            task("C", Priority.LOW, 7, 30),
        ]
    )
    show("9.1 Dasar (180 menit)", SchedulerAgent(env).run())


def scenario_9_2() -> None:
    env = Environment(
        [
            task("A", Priority.HIGH, 1, 120),
            task("B", Priority.MEDIUM, 3, 60),
            task("C", Priority.LOW, 7, 30),
        ]
    )
    agent = SchedulerAgent(env)
    entries: list[TraceEntry] = []
    injected = False

    for chunk in agent.stream():
        if "act" not in chunk:
            continue
        entries.extend(chunk["act"].get("history", []))
        if not injected:
            env.add_task(task("D", Priority.HIGH, 1, 60))
            injected = True
            print("\n--- Task D masuk setelah act siklus 1 ---")

    print("\n=== 9.2 Perubahan environment ===")
    print_trace(tuple(entries))
    print("summary:", snapshot_summary(env))


if __name__ == "__main__":
    scenario_9_1()
    scenario_9_2()
