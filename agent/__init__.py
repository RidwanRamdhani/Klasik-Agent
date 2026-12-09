"""Version A: Classical (rule-based) Task Scheduling Agent."""

from agent.rules import RULES, decide
from agent.scoring import deadline_points, rank_key, score
from agent.types import (
    Action,
    Decision,
    EnvError,
    InvariantError,
    Priority,
    Snapshot,
    Status,
    Task,
    TaskView,
    TraceEntry,
)

__all__ = [
    "Action",
    "Decision",
    "EnvError",
    "InvariantError",
    "Priority",
    "RULES",
    "RunResult",
    "SchedulerAgent",
    "Snapshot",
    "Status",
    "Task",
    "TaskView",
    "TraceEntry",
    "build_graph",
    "deadline_points",
    "decide",
    "rank_key",
    "score",
]

# ``agent.agent`` imports ``environment``, which imports ``agent.types``. Import
# it lazily so that ``import environment`` never hits a partially initialised
# package.
_LAZY = {"RunResult", "SchedulerAgent", "build_graph"}


def __getattr__(name: str):
    if name in _LAZY:
        from agent import agent as agent_module

        return getattr(agent_module, name)
    raise AttributeError(f"module 'agent' has no attribute {name!r}")
