"""Goal feasibility checker (IDEA 010 Phase 2b), anchored on library/51's acceptance table.
No network, no LLM."""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta

import pytest

from swim_coach.cli import main
from swim_coach.feasibility import (
    FeasibilityHistory,
    HistoryPoint,
    acknowledge,
    age_factor,
    goal_feasibility,
)
from swim_coach.goals import add_goal, revise_goal
from swim_coach.models import Athlete, Goal

TODAY = date(2026, 12, 5)


def _athlete(**kw) -> Athlete:
    d = dict(id=uuid.uuid4(), slug="andrew", name="Andrew", constraints={}, pool_schedule=[],
             dob=date(1981, 12, 5), sex="male", weight_kg=80.0)
    d.update(kw)
    return Athlete(**d)


def _goal(athlete: Athlete, metric: str | None, target: float | None, **kw) -> Goal:
    d = dict(id=uuid.uuid4(), athlete_id=athlete.id, created=TODAY, level="performance",
             statement="goal", status="active", metric=metric, target_value=target)
    d.update(kw)
    return Goal(**d)


def _ftp_history(best: float = 278.0, years: float = 5.0) -> FeasibilityHistory:
    return FeasibilityHistory(points=[
        HistoryPoint(metric="ftp_watts", value=best - 20, on=TODAY - timedelta(days=int(365.25 * years))),
        HistoryPoint(metric="ftp_watts", value=best, on=TODAY - timedelta(days=60)),
    ])


def _run(athlete, metric, target, history=None, **kw):
    return goal_feasibility(_goal(athlete, metric, target, **kw), athlete, TODAY, history)


# ---- acceptance anchors (library/51)

def test_ftp_300_is_stretch():
    a = _athlete(ftp_watts=278.0)
    r = _run(a, "ftp_watts", 300.0, _ftp_history())
    assert r.band == "stretch" and not r.needs_ack and not r.refused
    assert r.baseline_value == 278.0 and r.baseline_basis == "season_best"
    assert r.training_age_class == "trained"
    assert r.required_gain == pytest.approx(0.0791, abs=1e-3)
    assert r.realistic_allowance == pytest.approx(0.05) and r.stretch_allowance == pytest.approx(0.10)


def test_ftp_360_is_unlikely_needs_ack():
    a = _athlete(ftp_watts=278.0)
    r = _run(a, "ftp_watts", 360.0, _ftp_history())
    assert r.band == "unlikely" and r.needs_ack and not r.refused
    assert r.required_gain == pytest.approx(0.295, abs=1e-3)


def test_marathon_no_history_is_beyond_ceiling_and_add_goal_raises():
    a = _athlete()
    g = _goal(a, "marathon_time_s", 7200.0)
    r = goal_feasibility(g, a, TODAY)
    assert r.band == "beyond_ceiling" and r.refused and "human ceiling" in r.evidence[0]
    assert r.ceiling_value == pytest.approx(7170 / age_factor(44.99 + 0.01), rel=1e-3)
    with pytest.raises(ValueError, match="beyond"):
        add_goal(a, g, today=TODAY)
    assert a.goals == []


# ---- other behaviours

def test_elite_own_best_waives_ceiling_refusal():
    a = _athlete(ftp_watts=495.0)  # 6.19 W/kg, ceiling 6.5*0.93=6.05 -> 484 W
    r = _run(a, "ftp_watts", 500.0, FeasibilityHistory(points=[
        HistoryPoint(metric="ftp_watts", value=495.0, on=TODAY - timedelta(days=30))]))
    assert not r.refused and r.band != "beyond_ceiling"
    assert r.training_age_class == "elite"


def test_rebuild_multiplier_applies_below_all_time_best():
    a = _athlete(ftp_watts=250.0)
    hist = FeasibilityHistory(points=[
        HistoryPoint(metric="ftp_watts", value=300.0, on=TODAY - timedelta(days=1500)),
        HistoryPoint(metric="ftp_watts", value=250.0, on=TODAY - timedelta(days=30)),
    ])
    r = _run(a, "ftp_watts", 290.0, hist)  # +16% but under the old 300 best
    assert r.rebuild and r.realistic_allowance == pytest.approx(0.075)
    assert r.band == "unlikely"  # 16% > stretch 15%
    assert _run(a, "ftp_watts", 265.0, hist).band == "realistic"  # +6% <= 7.5%

def test_rebuild_not_flagged_above_best():
    a = _athlete(ftp_watts=250.0)
    assert not _run(a, "ftp_watts", 270.0, _ftp_history(250.0)).rebuild


def test_unsupported_metric_and_open_goal_do_not_crash():
    a = _athlete()
    r = _run(a, "vo2max", 60.0)
    assert r.band is None and not r.refused and "no feasibility model for metric vo2max" in r.evidence[0]
    assert goal_feasibility(_goal(a, None, None), a, TODAY).band is None


def test_no_history_wide_band_and_never_realistic_near_record():
    a = _athlete(sex="female", dob=date(1996, 1, 1))
    r = _run(a, "5k_time_s", 900.0)  # within 15% of 13:58 record, no history
    assert r.band in ("stretch", "unlikely") and r.band != "realistic"
    assert r.training_age_class == "untrained"
    easy = _run(a, "5k_time_s", 2400.0)
    assert easy.band in ("stretch", "realistic")


def test_no_history_untrained_widens_allowance():
    a = _athlete(ftp_watts=200.0)
    r = _run(a, "ftp_watts", 225.0)  # +12.5%, untrained realistic 15%
    assert r.baseline_basis == "current" and r.training_age_class == "untrained" and r.band == "realistic"


def test_age_over_60_reduces_gain_and_ceiling():
    assert age_factor(35) == 1.0
    assert age_factor(45) == pytest.approx(0.93)
    assert age_factor(65) == pytest.approx(0.825 - 0.012 * 5)
    a = _athlete(dob=date(1961, 12, 5), ftp_watts=278.0)
    r = _run(a, "ftp_watts", 300.0, _ftp_history())
    assert r.realistic_allowance == pytest.approx(0.05 * 0.75)
    assert r.ceiling_value < 6.5 * 80


def test_time_goals_use_speed_and_target_date_sets_runway():
    a = _athlete()
    hist = FeasibilityHistory(points=[
        HistoryPoint(metric="10k_time_s", value=3000.0, on=TODAY - timedelta(days=90)),
        HistoryPoint(metric="10k_time_s", value=3300.0, on=TODAY - timedelta(days=1500))])
    r = goal_feasibility(_goal(a, "10k_time_s", 2850.0, target_date=TODAY + timedelta(days=26 * 7)), a, TODAY, hist)
    assert r.weeks == 26.0
    assert r.required_gain == pytest.approx(3000 / 2850 - 1, abs=1e-3)


def test_acknowledge_requires_unlikely():
    a = _athlete(ftp_watts=278.0)
    ok = _run(a, "ftp_watts", 360.0, _ftp_history())
    ack = acknowledge(_goal(a, "ftp_watts", 360.0), ok, "coach", "I know", TODAY, who="tim")
    assert ack.band == "unlikely" and ack.role == "coach" and ack.id == "tim"
    with pytest.raises(ValueError):
        acknowledge(_goal(a, "ftp_watts", 300.0), _run(a, "ftp_watts", 300.0, _ftp_history()), "athlete", "x", TODAY)


# ---- hard rail in goals.py

def test_add_goal_unlikely_active_needs_ack():
    a = _athlete(ftp_watts=278.0)
    g = _goal(a, "ftp_watts", 360.0)
    res = goal_feasibility(g, a, TODAY, _ftp_history())
    with pytest.raises(ValueError, match="acknowledg"):
        add_goal(a, g, feasibility=res)
    g.feasibility_ack = acknowledge(g, res, "athlete", "going for it", TODAY)
    assert add_goal(a, g, feasibility=res) is g


def test_add_goal_draft_unlikely_allowed_and_stretch_allowed():
    a = _athlete(ftp_watts=278.0)
    draft = _goal(a, "ftp_watts", 360.0, status="draft")
    add_goal(a, draft, feasibility=goal_feasibility(draft, a, TODAY, _ftp_history()))
    stretch = _goal(a, "ftp_watts", 300.0)
    add_goal(a, stretch, feasibility=goal_feasibility(stretch, a, TODAY, _ftp_history()))
    assert len(a.goals) == 2


def test_refused_goal_cannot_be_added_even_as_draft_with_ack():
    a = _athlete()
    g = _goal(a, "marathon_time_s", 7200.0, status="draft")
    with pytest.raises(ValueError, match="beyond"):
        add_goal(a, g, today=TODAY)


def test_revise_goal_enforces_rail_and_leaves_athlete_untouched():
    a = _athlete(ftp_watts=278.0)
    g = _goal(a, "ftp_watts", 300.0)
    add_goal(a, g, today=TODAY)
    with pytest.raises(ValueError, match="acknowledg"):
        revise_goal(a, g.id, today=TODAY, target_value=400.0)
    assert len(a.goals) == 1 and a.goals[0].status == "active"
    with pytest.raises(ValueError, match="beyond"):
        revise_goal(a, g.id, today=TODAY, target_value=600.0)
    assert len(a.goals) == 1


def test_goals_without_metric_unaffected_by_rail():
    a = _athlete()
    add_goal(a, _goal(a, None, None, level="outcome"), today=TODAY)
    assert len(a.goals) == 1


# ---- CLI

def test_cli_goal_feasibility_prints_json(tmp_path, capsys):
    from swim_coach.store import FileStore

    FileStore(tmp_path).save_athlete(_athlete(ftp_watts=278.0))
    code = main(["--base-dir", str(tmp_path), "goal-feasibility", "--athlete", "andrew",
                 "--metric", "ftp_watts", "--target", "360", "--sport", "bike"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["metric"] == "ftp_watts" and out["band"] in ("stretch", "unlikely")
