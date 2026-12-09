"""Rule engine: a pure ``decide(snapshot) -> Decision`` function.

Rules are checked in order and the first match wins. ``when``/``then`` never
mutate the snapshot; the only side effect happens later in the ``act`` node.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from agent.scoring import rank_key
from agent.types import Action, Decision, Snapshot, Status, TaskView


def pending_tasks(snapshot: Snapshot) -> list[TaskView]:
    return [task for task in snapshot.tasks if task.status == Status.PENDING]


def infeasible_tasks(snapshot: Snapshot) -> list[TaskView]:
    return [
        task
        for task in pending_tasks(snapshot)
        if task.duration_min > snapshot.remaining_min
    ]


def postpone_key(task: TaskView) -> tuple[str]:
    """Deterministic fallback for R1: smallest id first.

    Every infeasible task stays infeasible because ``remaining_min`` only
    decreases, so the postpone order does not change the final outcome.
    """
    return (task.id,)


def _postpone_action(snapshot: Snapshot) -> Action:
    task = min(infeasible_tasks(snapshot), key=postpone_key)
    return Action("postpone", task.id)


def _schedule_action(snapshot: Snapshot) -> Action:
    # R1 runs first, so every pending task is feasible here.
    task = min(pending_tasks(snapshot), key=rank_key)
    return Action("schedule", task.id)


@dataclass(frozen=True)
class Rule:
    id: str
    when: Callable[[Snapshot], bool]
    then: Callable[[Snapshot], Action]


RULES: tuple[Rule, ...] = (
    Rule("R1", lambda snap: bool(infeasible_tasks(snap)), _postpone_action),
    Rule("R2", lambda snap: bool(pending_tasks(snap)), _schedule_action),
    Rule("R3", lambda snap: True, lambda snap: Action("finish")),
)


def decide(snapshot: Snapshot) -> Decision:
    """Pick the first matching rule. Pure: never mutates ``snapshot``."""
    for rule in RULES:
        if rule.when(snapshot):
            return Decision(rule.id, rule.then(snapshot))
    # R3 is unconditional, so reaching this line means the rule table is broken.
    raise RuntimeError("Tidak ada rule yang cocok; invariant rule engine rusak")
