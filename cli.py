"""Command-line runner for the task scheduling agent.

Usage:
    python cli.py                    # input task interaktif
    python cli.py contoh_tasks.json  # input task dari file JSON
    python cli.py tasks.json --remaining 240
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from agent.agent import SchedulerAgent
from agent.types import EnvError, Priority, Task
from environment import INITIAL_REMAINING_MIN, Environment
from main import print_final_schedule, print_trace


def task_from_mapping(data: dict[str, Any]) -> Task:
    """Build a validated Task from one JSON object."""
    if not isinstance(data, dict):
        raise ValueError(f"setiap task harus berupa object, bukan {type(data).__name__}")
    try:
        task_id = str(data["id"])
        return Task(
            id=task_id,
            name=str(data.get("name") or task_id),
            priority=data.get("priority", "Medium"),
            due_in_days=int(data["due_in_days"]),
            duration_min=int(data["duration_min"]),
        )
    except KeyError as exc:
        raise ValueError(f"field wajib tidak ada: {exc.args[0]}") from exc


def load_input(path: str | Path) -> tuple[int, list[Task]]:
    """Load ``(remaining_min, tasks)`` from a JSON file.

    Accepted shapes::

        [{"id": "A", ...}, ...]

        {"remaining_min": 180, "tasks": [{"id": "A", ...}, ...]}
    """
    raw = json.loads(Path(path).read_text(encoding="utf-8"))

    if isinstance(raw, list):
        return INITIAL_REMAINING_MIN, [task_from_mapping(item) for item in raw]
    if not isinstance(raw, dict):
        raise ValueError(
            "JSON harus berupa list task atau object "
            '{"remaining_min": ..., "tasks": [...]}'
        )

    remaining = int(raw.get("remaining_min", INITIAL_REMAINING_MIN))
    items = raw.get("tasks")
    if not isinstance(items, list):
        raise ValueError("field 'tasks' harus berupa list")
    return remaining, [task_from_mapping(item) for item in items]


def read_interactive() -> list[Task]:
    """Prompt for tasks until the user enters an empty id."""
    print("Masukkan task satu per satu. ID kosong = selesai.\n")
    tasks: list[Task] = []

    while True:
        try:
            task_id = input("ID task (kosong=selesai): ").strip()
        except EOFError:
            break
        if not task_id:
            break
        if any(task.id == task_id for task in tasks):
            print(f"  ! id {task_id!r} sudah dipakai\n")
            continue

        try:
            name = input("Nama task: ").strip() or task_id
            priority_raw = (
                input("Priority [High/Medium/Low] (Medium): ").strip() or "Medium"
            )
            priority = Priority(priority_raw.capitalize())
            due_raw = input("Due in days (0): ").strip() or "0"
            duration_raw = input("Duration (minutes): ").strip()
            if not duration_raw:
                raise ValueError("duration wajib diisi")
            task = Task(
                id=task_id,
                name=name,
                priority=priority,
                due_in_days=int(due_raw),
                duration_min=int(duration_raw),
            )
        except EOFError:
            break
        except (ValueError, TypeError) as exc:
            print(f"  ! input tidak valid: {exc}\n")
            continue

        tasks.append(task)
        print(f"  + task {task.id} ditambahkan\n")

    return tasks


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Jalankan classical scheduling agent (tanpa LLM).",
    )
    parser.add_argument(
        "json_file",
        nargs="?",
        help="file JSON berisi task; jika kosong, mode interaktif",
    )
    parser.add_argument(
        "--remaining",
        type=int,
        default=None,
        help=f"sisa waktu awal dalam menit (default: {INITIAL_REMAINING_MIN})",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=None,
        help="batas langkah agent (default: jumlah task + 5)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        if args.json_file:
            remaining, tasks = load_input(args.json_file)
            if args.remaining is not None:
                remaining = args.remaining
        else:
            remaining = (
                args.remaining if args.remaining is not None else INITIAL_REMAINING_MIN
            )
            tasks = read_interactive()
    except (OSError, ValueError, TypeError, EnvError) as exc:
        print(f"Gagal membaca input: {exc}")
        return 2

    env = Environment(tasks, remaining_min=remaining)
    agent = SchedulerAgent(env, max_steps=args.max_steps)
    result = agent.run()

    print(f"\nSisa waktu awal: {remaining} menit")
    print("=== Hasil ===")
    print_trace(result.history)
    print_final_schedule(result.snapshot)
    print("summary:", result.summary())

    if result.error:
        print(f"ERROR: {result.error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
