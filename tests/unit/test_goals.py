"""Goal model, never-delete helpers, YAML/DB round-trip, validate CLI (IDEA 010 Phase 1).
No network, no LLM."""

from __future__ import annotations

import json
import uuid
from datetime import date

import pytest
import yaml
from pydantic import ValidationError

from swim_coach.cli import main
from swim_coach.goals import active_goals, add_goal, revise_goal, set_goal_status
from swim_coach.models import Athlete, FeasibilityAck, Goal
from swim_coach.store import FileStore
from swim_coach.store_db import athlete_to_row, row_to_athlete

TODAY = date(2026, 12, 5)


def _athlete(**kw) -> Athlete:
    d = dict(id=uuid.uuid4(), slug="andrew", name="Andrew", constraints={}, pool_schedule=[])
    d.update(kw)
    return Athlete(**d)


def _goal(athlete: Athlete, **kw) -> Goal:
    d = dict(
        id=uuid.uuid4(), athlete_id=athlete.id, created=TODAY, level="outcome",
        statement="ride a 24h MTB race",
    )
    d.update(kw)
    return Goal(**d)


def test_open_goal_is_valid():
    a = _athlete()
    g = _goal(a)
    assert g.metric is None and g.target_value is None and g.status == "draft"
    assert g.obstacles == [] and g.shared_with is None and g.schema_version == 1


def test_smart_goal_is_valid():
    a = _athlete()
    g = _goal(a, level="performance", metric="wkg", target_value=4.0)
    assert g.target_value == 4.0


@pytest.mark.parametrize("kw", [{"metric": "wkg"}, {"target_value": 4.0}])
def test_metric_and_target_must_pair(kw):
    a = _athlete()
    with pytest.raises(ValidationError):
        _goal(a, **kw)


def test_parent_cannot_be_self():
    a = _athlete()
    gid = uuid.uuid4()
    with pytest.raises(ValidationError):
        _goal(a, id=gid, parent_id=gid)


def test_invalid_status_and_level_rejected():
    a = _athlete()
    with pytest.raises(ValidationError):
        _goal(a, status="deleted")
    with pytest.raises(ValidationError):
        _goal(a, level="dream")


def test_add_goal_appends():
    a = _athlete()
    g = add_goal(a, _goal(a))
    assert a.goals == [g]


def test_add_goal_rejects_unknown_parent_and_duplicate_id():
    a = _athlete()
    with pytest.raises(ValueError):
        add_goal(a, _goal(a, parent_id=uuid.uuid4()))
    g = add_goal(a, _goal(a))
    with pytest.raises(ValueError):
        add_goal(a, g)


def test_add_goal_links_process_goal_to_outcome():
    a = _athlete()
    outcome = add_goal(a, _goal(a))
    proc = add_goal(a, _goal(a, level="process", statement="ride 4x/wk", parent_id=outcome.id))
    assert proc.parent_id == outcome.id


def test_revise_creates_new_goal_and_retires_old_never_deleting():
    a = _athlete()
    old = add_goal(a, _goal(a, status="active", why="love the long days"))
    new = revise_goal(a, old.id, today=date(2027, 1, 5), statement="finish a 12h MTB race")
    assert len(a.goals) == 2
    assert old.status == "revised" and old.retired_by == new.id
    assert new.id != old.id and new.status == "active"
    assert new.statement == "finish a 12h MTB race"
    assert new.created == date(2027, 1, 5)
    assert new.why == old.why and new.retired_by is None


def test_revise_unknown_or_already_revised_raises():
    a = _athlete()
    with pytest.raises(KeyError):
        revise_goal(a, uuid.uuid4(), today=TODAY, statement="x")
    old = add_goal(a, _goal(a, status="active"))
    revise_goal(a, old.id, today=TODAY, statement="y")
    with pytest.raises(ValueError):
        revise_goal(a, old.id, today=TODAY, statement="z")


def test_revise_result_is_validated_and_leaves_state_untouched():
    a = _athlete()
    old = add_goal(a, _goal(a, status="active"))
    with pytest.raises(ValidationError):
        revise_goal(a, old.id, today=TODAY, metric="wkg")
    assert len(a.goals) == 1 and old.status == "active" and old.retired_by is None


def test_set_goal_status_keeps_goal():
    a = _athlete()
    g = add_goal(a, _goal(a))
    set_goal_status(a, g.id, "active")
    assert a.goals[0].status == "active"
    set_goal_status(a, g.id, "released")
    assert len(a.goals) == 1 and a.goals[0].status == "released"
    with pytest.raises(ValueError):
        set_goal_status(a, g.id, "revised")


def test_active_goals_filters():
    a = _athlete()
    g1 = add_goal(a, _goal(a, status="active"))
    add_goal(a, _goal(a, status="draft"))
    add_goal(a, _goal(a, status="released"))
    assert active_goals(a) == [g1]
    assert active_goals(a, level="performance") == []


def test_feasibility_ack_round_trips():
    a = _athlete()
    ack = FeasibilityAck(role="coach", id="jonathan", acknowledged_on=TODAY, band="unlikely",
                         summary="needs ~6y at 3%/yr", words="He knows; go ahead")
    g = add_goal(a, _goal(a, feasibility_ack=ack))
    assert Goal.model_validate(g.model_dump(mode="json")).feasibility_ack == ack


def test_db_row_round_trip_keeps_goals():
    a = _athlete()
    add_goal(a, _goal(a, status="active", obstacles=["travel"], if_then=["if tired then easy spin"]))
    back = row_to_athlete(athlete_to_row(a))
    assert back.goals == a.goals


def test_yaml_store_round_trip(tmp_path):
    store = FileStore(base_dir=tmp_path)
    a = _athlete()
    add_goal(a, _goal(a, status="active", target_date=date(2027, 6, 1), metric="ftp_watts", target_value=300))
    store.save_athlete(a)
    assert store.load_athlete("andrew").goals == a.goals


def test_validate_cli_covers_goals(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("STORE_BACKEND", raising=False)
    store = FileStore(base_dir=tmp_path)
    a = _athlete()
    add_goal(a, _goal(a))
    store.save_athlete(a)
    assert main(["--base-dir", str(tmp_path), "validate", "--athlete", "andrew"]) == 0
    capsys.readouterr()
    path = tmp_path / "andrew" / "profile.yaml"
    data = yaml.safe_load(path.read_text())
    data["goals"][0]["metric"] = "wkg"  # target_value missing -> invalid
    path.write_text(yaml.safe_dump(data))
    assert main(["--base-dir", str(tmp_path), "validate", "--athlete", "andrew"]) == 1
    assert "error" in json.loads(capsys.readouterr().out.strip())


def test_revise_repoints_goals_that_served_the_old_one():
    a = _athlete()
    parent = add_goal(a, _goal(a))
    child = add_goal(a, _goal(a, level="process", parent_id=parent.id))
    new = revise_goal(a, parent.id, today=date(2027, 1, 5), minimum_version="one ride")
    assert child.parent_id == new.id
