"""Demo runner: basic scenario and task-injection scenario."""

from __future__ import annotations

from agent.agent import RunResult, SchedulerAgent
from agent.types import Priority, Snapshot, Status, Task, TraceEntry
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


def print_final_schedule(snapshot: Snapshot) -> None:
    """Print the resulting schedule in execution order."""
    by_id = {task.id: task for task in snapshot.tasks}

    print("\n=== Jadwal akhir ===")
    if not snapshot.schedule:
        print("(tidak ada task yang dijadwalkan)")
    else:
        header = (
            f"{'#':>2}  {'id':<8}  {'nama':<24}  {'priority':<8}  "
            f"{'durasi':>6}  {'mulai':>6}  {'selesai':>7}"
        )
        print(header)
        print("-" * len(header))
        elapsed = 0
        for index, task_id in enumerate(snapshot.schedule, start=1):
            item = by_id[task_id]
            start = elapsed
            elapsed += item.duration_min
            name = item.name if len(item.name) <= 24 else item.name[:21] + "..."
            print(
                f"{index:>2}  {item.id:<8}  {name:<24}  {item.priority.value:<8}  "
                f"{item.duration_min:>6}  {start:>6}  {elapsed:>7}"
            )
        print("(mulai/selesai dalam menit, dihitung dari awal jadwal)")

    postponed = [
        item for item in snapshot.tasks if item.status == Status.POSTPONED
    ]
    if postponed:
        print("\nDitunda (tidak masuk jadwal):")
        for item in postponed:
            print(
                f"  - {item.id} ({item.name}) - {item.duration_min} menit, "
                f"due {item.due_in_days} hari"
            )

    print(f"\nSisa waktu: {snapshot.remaining_min} menit")


def show(title: str, result: RunResult) -> None:
    print(f"\n=== {title} ===")
    print_trace(result.history)
    print_final_schedule(result.snapshot)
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
    show("Skenario dasar (180 menit)", SchedulerAgent(env).run())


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

    print("\n=== Skenario injeksi task ===")
    print_trace(tuple(entries))
    print_final_schedule(env.get_task_state())
    print("summary:", snapshot_summary(env))


if __name__ == "__main__":
    scenario_9_1()
    scenario_9_2()
