from __future__ import annotations

import json

import pytest

import cli


def test_load_json_list_uses_default_remaining(tmp_path) -> None:
    path = tmp_path / "tasks.json"
    path.write_text(
        json.dumps(
            [
                {
                    "id": "A",
                    "priority": "High",
                    "due_in_days": 1,
                    "duration_min": 30,
                }
            ]
        ),
        encoding="utf-8",
    )

    remaining, tasks = cli.load_input(path)

    assert remaining == 180
    assert len(tasks) == 1
    assert tasks[0].name == "A"  # name falls back to id


def test_load_json_object_with_remaining(tmp_path) -> None:
    path = tmp_path / "tasks.json"
    path.write_text(
        json.dumps(
            {
                "remaining_min": 90,
                "tasks": [
                    {
                        "id": "A",
                        "name": "Task A",
                        "priority": "Medium",
                        "due_in_days": 2,
                        "duration_min": 30,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    remaining, tasks = cli.load_input(path)

    assert remaining == 90
    assert tasks[0].name == "Task A"


def test_load_json_missing_field(tmp_path) -> None:
    path = tmp_path / "tasks.json"
    path.write_text(
        json.dumps([{"id": "A", "priority": "High", "due_in_days": 1}]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="duration_min"):
        cli.load_input(path)


def test_cli_runs_json_file(tmp_path, capsys) -> None:
    path = tmp_path / "tasks.json"
    path.write_text(
        json.dumps(
            [
                {
                    "id": "A",
                    "name": "Task A",
                    "priority": "High",
                    "due_in_days": 1,
                    "duration_min": 120,
                },
                {
                    "id": "B",
                    "name": "Task B",
                    "priority": "Low",
                    "due_in_days": 7,
                    "duration_min": 90,
                },
            ]
        ),
        encoding="utf-8",
    )

    exit_code = cli.main([str(path)])

    out = capsys.readouterr().out
    assert exit_code == 0
    assert "schedule" in out
    assert "Jadwal akhir" in out
    assert "Task A" in out
    assert "Ditunda (tidak masuk jadwal)" in out
    assert "Sisa waktu: 60 menit" in out
    assert "'scheduled': ['A']" in out
    assert "'postponed': ['B']" in out


def test_cli_bad_json_returns_error(tmp_path, capsys) -> None:
    path = tmp_path / "tasks.json"
    path.write_text("{not valid json", encoding="utf-8")

    exit_code = cli.main([str(path)])

    assert exit_code == 2
    assert "Gagal membaca input" in capsys.readouterr().out
