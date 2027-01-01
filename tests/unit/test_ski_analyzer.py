"""`XcSkiAnalyzer`: the real ski fixtures, what it suppresses and what it owns."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from swim_coach.analysis import ANALYZERS, SKI_FIELDS, AnalysisContext, analytics_for_coach
from swim_coach.models import Athlete, Session
from swim_coach.parse_files import parse_fit
from swim_coach.quality import workout_quality
from swim_coach.store import FileStore

FIT_DIR = Path(__file__).parent / "fixtures" / "fit"

# name -> device ascent/descent, minutes and flat m/beat per (climb, flat, descent)
FIXTURES = {
    "flat": {"device": (56, 65), "minutes": (2.6, 59.3, 1.0), "flat": 1.034, "climb": 0.893},
    "rolling": {"device": (263, 269), "minutes": (35.3, 24.7, 21.8), "flat": 1.342, "climb": 1.044},
}


def _analyzed(name: str, **ctx):
    draft = parse_fit(FIT_DIR / f"real_xc_ski_{name}.fit")
    workout = draft.to_workout(athlete_id=uuid.uuid4())
    return draft, workout, workout.analyze(AnalysisContext(series=draft.series, elapsed_min=draft.elapsed_min, **ctx))


@pytest.mark.parametrize("name", FIXTURES)
def test_real_ski_terrain(name: str) -> None:
    expected = FIXTURES[name]
    draft, _, analytics = _analyzed(name)
    ski = analytics.ski
    assert [s.terrain for s in ski.terrain] == ["climb", "flat", "descent"]
    assert [s.duration_s / 60 for s in ski.terrain] == pytest.approx(expected["minutes"], abs=0.5)
    assert sum(s.duration_s for s in ski.terrain) == pytest.approx(ski.duration_s, abs=1)
    assert ski.duration_s / 60 == pytest.approx(analytics.moving_min, abs=0.1)
    assert sum(s.distance_m for s in ski.terrain) == pytest.approx(ski.distance_m, abs=1)
    assert ski.distance_m == pytest.approx(draft.distance_m, abs=1)
    up, down = expected["device"]
    assert ski.ascent_m == pytest.approx(up, rel=0.07)
    assert ski.descent_m == pytest.approx(down, rel=0.07)
    assert sum(s.ascent_m for s in ski.terrain) == pytest.approx(ski.ascent_m, abs=0.5)
    climb, flat, descent = ski.terrain
    assert flat.m_per_beat == pytest.approx(expected["flat"], abs=0.02)
    assert climb.m_per_beat == pytest.approx(expected["climb"], abs=0.02)
    assert descent.m_per_beat is None
    assert flat.first_half_m_per_beat is not None and flat.second_half_m_per_beat is not None
    assert 0 < len(ski.climbs) <= 5


@pytest.mark.parametrize("name", FIXTURES)
def test_ski_hides_whole_session_drift_and_pace(name: str) -> None:
    _, workout, analytics = _analyzed(name)
    assert analytics.cardiac_drift_pct is None
    assert analytics.split_label is None and analytics.first_half_pace_s_per_100m is None
    view = analytics_for_coach(analytics, sport=workout.sport)
    assert "cardiac_drift_pct" not in view
    assert view["ski"]["terrain"][1]["m_per_beat"] == analytics.ski.terrain[1].m_per_beat
    assert view["pause_count"] > 0


def test_a_matched_ski_is_not_told_its_drift_is_normal() -> None:
    draft, workout, analytics = _analyzed("flat")
    session = Session(
        id=uuid.uuid4(), athlete_id=workout.athlete_id, date=workout.date, sport="xc_ski", source="ai_coach",
        duration_min=60, intensity={"zone": "Z2"}, purpose="Easy ski",
    )
    athlete = Athlete(id=workout.athlete_id, slug="a", name="A", css_pace_s_per_100m=100.0)
    summary = workout_quality(workout.model_copy(update={"analytics": analytics}), session, athlete=athlete).quality_summary
    assert "normal" not in summary and "not assessed" in summary


def test_ski_analyzer_is_registered_and_owns_the_field() -> None:
    assert ANALYZERS["xc_ski"].fields == SKI_FIELDS == {"ski"}
    assert not ANALYZERS["xc_ski"].detailed


def test_a_ski_without_a_series_keeps_the_base_numbers() -> None:
    draft = parse_fit(FIT_DIR / "real_xc_ski_flat.fit")
    analytics = draft.to_workout(athlete_id=uuid.uuid4()).analyze(AnalysisContext())
    assert analytics.ski is None and analytics.pause_count == len(draft.pauses)


@pytest.mark.parametrize("sport", ["bike", "swim_pool", "swim_ow", "cross_train", "strength", "recovery"])
def test_other_sports_never_get_or_show_the_ski_block(sport: str) -> None:
    draft = parse_fit(FIT_DIR / "real_xc_ski_flat.fit")
    workout = draft.to_workout(athlete_id=uuid.uuid4()).model_copy(update={"sport": sport, "discipline": None})
    analytics = workout.analyze(AnalysisContext(series=draft.series, elapsed_min=draft.elapsed_min))
    assert analytics.ski is None and "ski" not in analytics.model_dump() and '"ski"' not in analytics.model_dump_json()
    assert analytics.cardiac_drift_pct is not None  # still reported outside skiing
    assert "ski" not in analytics_for_coach(analytics, sport=sport)


def test_file_store_keeps_one_file_per_workout_when_the_sport_is_corrected(tmp_path: Path) -> None:
    store = FileStore(base_dir=tmp_path)
    draft = parse_fit(FIT_DIR / "real_xc_ski_flat.fit")
    workout = draft.to_workout(athlete_id=uuid.uuid4()).model_copy(update={"sport": "cross_train", "discipline": None})
    other = workout.model_copy(update={"id": uuid.uuid4()})
    for w in (workout, other):
        store.save_workout("a", w)
        store.save_series("a", w.date, w.sport, w.id, {"t_s": [0.0]})

    corrected = workout.model_copy(update={"sport": "xc_ski"})
    store.save_workout("a", corrected)
    store.save_series("a", corrected.date, corrected.sport, corrected.id, {"t_s": [1.0]})

    assert sorted((w.id == workout.id, w.sport) for w in store.list_workouts("a")) == [(False, "cross_train"), (True, "xc_ski")]
    assert store.load_series("a", workout.id) == {"t_s": [1.0]}
    assert store.load_series("a", other.id) == {"t_s": [0.0]}
    assert len(list((tmp_path / "a" / "logs" / "series").glob("*.json"))) == 2
