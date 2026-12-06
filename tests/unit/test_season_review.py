"""Tests for swim_coach.season_review (IDEA 010 Phase 2). Deterministic, no network/LLM."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone

import pytest

from swim_coach.cli import main
from swim_coach.models import Athlete, Event, HealthStatus, RaceDebrief, ThresholdRecord, Workout
from swim_coach.season_review import season_review
from swim_coach.store import FileStore

SLUG = "sr"
MON = date(2026, 3, 2)  # a Monday


def _workout(athlete: Athlete, day: date, sport: str, minutes: float, rpe: int = 5) -> Workout:
    return Workout(
        id=uuid.uuid4(), athlete_id=athlete.id, date=day, sport=sport, source="manual",
        distance_m=1000 if sport.startswith("swim") else 0, duration_min=minutes, rpe=rpe,
    )


@pytest.fixture
def store(tmp_path):
    s = FileStore(base_dir=tmp_path)
    s.save_athlete(Athlete(id=uuid.uuid4(), slug=SLUG, name="T", css_pace_s_per_100m=95.0,
                           zones=None, constraints={}, pool_schedule=["tue"]))
    return s


def _add(store, athlete, day, sport, minutes):
    store.save_workout(SLUG, _workout(athlete, day, sport, minutes))


def test_empty_window(store):
    athlete = store.load_athlete(SLUG)
    r = season_review(athlete, store, MON, date(2026, 3, 29))
    assert r.sport_mix == []
    assert r.ctl_peak is None and r.ctl_start is None
    assert r.weekly_hours == [0.0] * 4
    assert r.zero_hour_weeks == 4
    assert r.longest_nonzero_streak == 0
    assert r.races == []
    assert any("no workouts" in n for n in r.notes)


def test_sport_mix_includes_non_swim(store):
    a = store.load_athlete(SLUG)
    _add(store, a, MON, "swim_pool", 60)
    _add(store, a, date(2026, 3, 3), "bike", 120)
    _add(store, a, date(2026, 3, 4), "bike", 60)
    _add(store, a, date(2026, 3, 5), "cross_train", 30)
    _add(store, a, date(2026, 3, 6), "strength", 45)
    r = season_review(a, store, MON, date(2026, 3, 8))
    mix = {m.sport: m for m in r.sport_mix}
    assert mix["bike"].sessions == 2 and mix["bike"].hours == pytest.approx(3.0)
    assert set(mix) == {"swim_pool", "bike", "cross_train", "strength"}
    assert r.total_hours == pytest.approx(5.25)


def test_consistency_zero_weeks_sd_and_streak(store):
    a = store.load_athlete(SLUG)
    # weeks (Mondays 3/2, 3/9, 3/16, 3/23): 2h, 4h, 0, 2h
    _add(store, a, date(2026, 3, 2), "bike", 120)
    _add(store, a, date(2026, 3, 10), "bike", 240)
    _add(store, a, date(2026, 3, 24), "swim_pool", 120)
    r = season_review(a, store, MON, date(2026, 3, 29))
    assert r.weekly_hours == [2.0, 4.0, 0.0, 2.0]
    assert r.mean_weekly_hours == pytest.approx(2.0)
    assert r.sd_weekly_hours == pytest.approx(1.63299, abs=1e-4)  # sample SD
    assert r.zero_hour_weeks == 1
    assert r.longest_nonzero_streak == 2


def test_ctl_peak_and_start_end(store):
    a = store.load_athlete(SLUG)
    for d in range(2, 9):
        _add(store, a, date(2026, 3, d), "bike", 90)
    r = season_review(a, store, MON, date(2026, 3, 29))
    assert r.ctl_peak is not None and r.ctl_peak_date == date(2026, 3, 8)
    assert r.ctl_end < r.ctl_peak
    assert r.ctl_start is not None


def test_races_with_debrief_and_priority(store):
    a = store.load_athlete(SLUG)
    ev = Event(id=uuid.uuid4(), athlete_id=a.id, name="Big Swim", event_date=date(2026, 3, 14),
               distance_m=5000, priority="A")
    out = Event(id=uuid.uuid4(), athlete_id=a.id, name="Outside", event_date=date(2026, 6, 1),
                distance_m=5000, priority="B")
    store.save_events(SLUG, [ev, out])
    a.race_debriefs.append(RaceDebrief(id=uuid.uuid4(), event_id=ev.id, event_name="Big Swim",
                                       event_date=ev.event_date, logged=date(2026, 3, 15),
                                       result="1:40:00", went_well="pacing"))
    r = season_review(a, store, MON, date(2026, 3, 29))
    assert [x.name for x in r.races] == ["Big Swim"]
    assert r.races[0].priority == "A" and r.races[0].result == "1:40:00"
    assert r.races[0].went_well == "pacing"


def test_best_thresholds_and_health(store):
    a = store.load_athlete(SLUG)
    for v, d in [(250, date(2026, 3, 3)), (270, date(2026, 3, 20)), (300, date(2025, 1, 1))]:
        store.save_threshold_record(SLUG, ThresholdRecord(
            id=uuid.uuid4(), athlete_id=a.id, sport="bike", metric="ftp_watts", value=v,
            measured_at=d, source="ramp_test"))
    for v, d in [(92.0, date(2026, 3, 4)), (96.0, date(2026, 3, 18))]:
        store.save_threshold_record(SLUG, ThresholdRecord(
            id=uuid.uuid4(), athlete_id=a.id, sport="swim_pool", metric="css_pace_s_per_100m",
            value=v, measured_at=d, source="field_test"))
    store.save_health_status(SLUG, HealthStatus(
        id=uuid.uuid4(), athlete_id=a.id, reported_at=datetime(2026, 3, 10, tzinfo=timezone.utc),
        reported_by="athlete", source="self_reported", description="shoulder", restriction="light_only"))
    store.save_health_status(SLUG, HealthStatus(
        id=uuid.uuid4(), athlete_id=a.id, reported_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        reported_by="athlete", source="self_reported", description="old cold", restriction="none",
        resolved=True, resolved_at=datetime(2026, 1, 5, tzinfo=timezone.utc)))
    r = season_review(a, store, MON, date(2026, 3, 29))
    assert r.best_ftp_watts == 270 and r.best_ftp_date == date(2026, 3, 20)
    assert r.best_css_pace_s_per_100m == 92.0  # lower pace is better
    assert [h.description for h in r.health] == ["shoulder"]


def test_cli_prints_json(tmp_path, store, capsys):
    a = store.load_athlete(SLUG)
    _add(store, a, MON, "bike", 60)
    code = main(["--base-dir", str(tmp_path), "season-review", "--athlete", SLUG,
                 "--start", "2026-03-02", "--end", "2026-03-08"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["total_hours"] == 1.0 and data["athlete"] == SLUG
