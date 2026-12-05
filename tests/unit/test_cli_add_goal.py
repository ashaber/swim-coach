"""`cli add-goal`: persist a goal from YAML through the engine's hard feasibility rail (IDEA 010 Phase 3)."""

from __future__ import annotations

import json
import uuid
from datetime import date

import yaml

from swim_coach.cli import main
from swim_coach.models import Athlete
from swim_coach.store import FileStore


def _setup(tmp_path) -> FileStore:
    store = FileStore(tmp_path)
    store.save_athlete(Athlete(
        id=uuid.uuid4(), slug="andrew", name="Andrew", constraints={}, pool_schedule=[],
        dob=date(1981, 12, 5), sex="male", weight_kg=80.0, ftp_watts=278.0,
    ))
    return store


def _run(tmp_path, capsys, goal: dict, *extra: str) -> tuple[int, dict]:
    path = tmp_path / "goal.yaml"
    path.write_text(yaml.safe_dump(goal), encoding="utf-8")
    code = main(["--base-dir", str(tmp_path), "add-goal", "--athlete", "andrew", "--file", str(path), *extra])
    return code, json.loads(capsys.readouterr().out)


def test_saves_an_open_goal(tmp_path, capsys) -> None:
    store = _setup(tmp_path)
    code, out = _run(tmp_path, capsys, {"level": "outcome", "statement": "Ride the loop just because"})
    assert code == 0 and out["saved"] is True
    (goal,) = store.load_athlete("andrew").goals
    assert goal.statement == "Ride the loop just because" and goal.status == "active" and goal.metric is None


def test_refuses_a_beyond_ceiling_goal(tmp_path, capsys) -> None:
    store = _setup(tmp_path)
    code, out = _run(tmp_path, capsys, {"level": "performance", "statement": "x", "metric": "marathon_time_s", "target_value": 7000})
    assert code == 1 and out["refused"] is True and store.load_athlete("andrew").goals == []


def test_unlikely_active_goal_needs_ack_words(tmp_path, capsys) -> None:
    store = _setup(tmp_path)
    goal = {"level": "performance", "statement": "x", "sport": "bike", "metric": "ftp_watts", "target_value": 480}
    code, out = _run(tmp_path, capsys, goal)
    assert code == 1 and out["needs_ack"] is True and store.load_athlete("andrew").goals == []

    code, out = _run(tmp_path, capsys, goal, "--ack-words", "I know, I want it anyway")
    assert code == 0 and out["band"] == "unlikely"
    assert store.load_athlete("andrew").goals[0].feasibility_ack.words == "I know, I want it anyway"


def test_bad_file_is_a_json_error_not_a_traceback(tmp_path, capsys) -> None:
    _setup(tmp_path)
    code, out = _run(tmp_path, capsys, {"statement": "no level"})
    assert code == 1 and "error" in out
