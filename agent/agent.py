"""LangGraph orchestration for the classical agent.

Graph: START -> observe -> decide -> act -(not finished)-> observe
                                       -(finished/abort)-> END

LangGraph only orchestrates the loop. Every decision is made by the pure rule
engine in ``agent.rules``; the environment is injected via closure and is never
stored in graph state.
"""

from __future__ import annotations

import operator
from dataclasses import dataclass
from typing import Annotated, Iterator, TypedDict

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from agent.rules import decide
from agent.scoring import score
from agent.types import (
    Action,
    Decision,
    EnvError,
    Snapshot,
    Status,
    TraceEntry,
)
from environment import Environment

DEFAULT_MAX_STEP_MARGIN = 5


class AgentState(TypedDict):
    snapshot: Snapshot | None
    decision: Decision | None
    step: int
    finished: bool
    history: Annotated[list[TraceEntry], operator.add]
    error: str | None


@dataclass(frozen=True)
class RunResult:
    """Outcome of one agent run."""

    finished: bool
    error: str | None
    steps: int
    history: tuple[TraceEntry, ...]
    snapshot: Snapshot

    @property
    def scheduled(self) -> tuple[str, ...]:
        return self.snapshot.schedule

    @property
    def postponed(self) -> tuple[str, ...]:
        return tuple(
            task.id
            for task in self.snapshot.tasks
            if task.status == Status.POSTPONED
        )

    @property
    def pending(self) -> tuple[str, ...]:
        return tuple(
            task.id for task in self.snapshot.tasks if task.status == Status.PENDING
        )

    def summary(self) -> dict[str, object]:
        return {
            "finished": self.finished,
            "error": self.error,
            "steps": self.steps,
            "scheduled": list(self.scheduled),
            "postponed": list(self.postponed),
            "pending": list(self.pending),
            "remaining_min": self.snapshot.remaining_min,
        }


def initial_state() -> AgentState:
    return {
        "snapshot": None,
        "decision": None,
        "step": 0,
        "finished": False,
        "history": [],
        "error": None,
    }


def _trace(
    state: AgentState,
    action: Action,
    *,
    status: str,
    remaining_after: int,
    score_value: int | None = None,
    message: str = "",
) -> TraceEntry:
    snapshot = state["snapshot"]
    before = snapshot.remaining_min if snapshot else remaining_after
    return TraceEntry(
        step=state["step"],
        rule_id=state["decision"].rule_id if state["decision"] else "?",
        action=action.kind,
        task_id=action.task_id,
        score=score_value,
        remaining_before=before,
        remaining_after=remaining_after,
        status=status,
        message=message,
    )


def _execute(env: Environment, state: AgentState) -> dict:
    """Run the chosen action against the environment (fail-fast)."""
    decision = state["decision"]
    if decision is None:
        raise RuntimeError("act dipanggil tanpa decision")
    action = decision.action

    # ``finish`` is an agent control signal; it never touches the environment.
    if action.kind == "finish":
        return {
            "finished": True,
            "history": [
                _trace(
                    state,
                    action,
                    status="ok",
                    remaining_after=env.remaining_min,
                    message=decision.note or "run selesai",
                )
            ],
        }

    if action.kind == "abort":
        reason = action.reason or "ABORT"
        pending = [
            task.id
            for task in env.get_task_state().tasks
            if task.status == Status.PENDING
        ]
        return {
            "finished": True,
            "error": reason,
            "history": [
                _trace(
                    state,
                    action,
                    status="abort",
                    remaining_after=env.remaining_min,
                    message=f"{reason}; pending={pending}",
                )
            ],
        }

    if action.kind not in ("schedule", "postpone") or not action.task_id:
        reason = "UNKNOWN_ACTION"
        return {
            "finished": True,
            "error": reason,
            "history": [
                _trace(
                    state,
                    action,
                    status="abort",
                    remaining_after=env.remaining_min,
                    message=f"aksi tidak dikenal: {action.kind}",
                )
            ],
        }

    snapshot = state["snapshot"]
    target = None
    if snapshot is not None:
        target = next((t for t in snapshot.tasks if t.id == action.task_id), None)
    score_value = score(target) if target is not None else None

    try:
        if action.kind == "schedule":
            env.schedule_task(action.task_id)
        else:
            env.postpone_task(action.task_id)
    except EnvError as exc:
        # One rejection is enough: decide worked on a consistent snapshot, so a
        # rejection means a bug or an illegal external mutation. Never retry.
        return {
            "finished": True,
            "error": exc.code,
            "history": [
                _trace(
                    state,
                    action,
                    status="rejected",
                    remaining_after=env.remaining_min,
                    score_value=score_value,
                    message=f"{exc.code}: {exc}",
                )
            ],
        }

    return {
        "history": [
            _trace(
                state,
                action,
                status="ok",
                remaining_after=env.remaining_min,
                score_value=score_value,
            )
        ]
    }


def build_graph(env: Environment, max_steps: int):
    """Compile the graph once for a given environment and step budget."""

    def observe(state: AgentState) -> dict:
        return {
            "snapshot": env.get_task_state(),
            "step": state["step"] + 1,
        }

    def decide_node(state: AgentState) -> dict:
        if state["step"] > max_steps:
            return {
                "decision": Decision(
                    "LIMIT",
                    Action("abort", reason="MAX_STEPS_REACHED"),
                    note=f"step {state['step']} > MAX_STEPS {max_steps}",
                )
            }
        snapshot = state["snapshot"]
        if snapshot is None:
            raise RuntimeError("decide dipanggil tanpa snapshot")
        return {"decision": decide(snapshot)}

    def act(state: AgentState) -> dict:
        return _execute(env, state)

    def route_after_act(state: AgentState) -> str:
        return END if state.get("finished") else "observe"

    graph = StateGraph(AgentState)
    graph.add_node("observe", observe)
    graph.add_node("decide", decide_node)
    graph.add_node("act", act)
    graph.add_edge(START, "observe")
    graph.add_edge("observe", "decide")
    graph.add_edge("decide", "act")
    graph.add_conditional_edges(
        "act", route_after_act, {"observe": "observe", END: END}
    )
    return graph.compile()


class SchedulerAgent:
    """Compiles the graph once and runs it against one environment."""

    def __init__(
        self,
        env: Environment,
        max_steps: int | None = None,
        recursion_limit: int | None = None,
    ) -> None:
        self.env = env
        if max_steps is None:
            # Derived from the current task count, never a magic 10.
            max_steps = len(env.get_task_state().tasks) + DEFAULT_MAX_STEP_MARGIN
        if max_steps <= 0:
            raise ValueError(f"max_steps harus > 0: {max_steps}")
        self.max_steps = max_steps
        self.recursion_limit = (
            recursion_limit if recursion_limit is not None else 3 * max_steps + 20
        )
        self.graph = build_graph(env, max_steps)

    def initial_state(self) -> AgentState:
        return initial_state()

    def run(self) -> RunResult:
        try:
            final = self.graph.invoke(
                self.initial_state(),
                config={"recursion_limit": self.recursion_limit},
            )
        except GraphRecursionError:
            # Last-resort guard: the explicit MAX_STEPS abort should fire first.
            return RunResult(
                finished=False,
                error="GRAPH_RECURSION_LIMIT",
                steps=self.max_steps + 1,
                history=(),
                snapshot=self.env.get_task_state(),
            )

        finished = bool(final.get("finished"))
        error = final.get("error")
        if finished and error is None:
            self.env.check_invariants()

        return RunResult(
            finished=finished,
            error=error,
            steps=int(final.get("step", 0)),
            history=tuple(final.get("history", ())),
            snapshot=self.env.get_task_state(),
        )

    def stream(self, stream_mode: str = "updates") -> Iterator[dict]:
        """Stream graph updates (used by the 9.2 injection test harness)."""
        return self.graph.stream(
            self.initial_state(),
            stream_mode=stream_mode,
            config={"recursion_limit": self.recursion_limit},
        )
