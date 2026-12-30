"""Cross-country skiing as a first-class sport: model, parser, matching, load."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import get_args

import pytest
from swim_coach.load import session_load
from swim_coach.models import Athlete, Sport, Workout
from swim_coach.parse_files import _build_series, _fit_sport, parse_fit, ski_technique_for


def _workout(**overrides) -> Workout:
    fields = {
        "id": uuid.uuid4(), "athlete_id": uuid.uuid4(), "date": date(2026, 12, 29), "sport": "xc_ski",
        "source": "fit", "distance_m": 10_000, "duration_min": 75.0,
    }
    return Workout(**{**fields, **overrides})


def test_xc_ski_is_a_sport_and_technique_defaults_to_skate() -> None:
    assert "xc_ski" in get_args(Sport)
    assert _workout().ski_technique == "skate"
    assert _workout(ski_technique="classic").ski_technique == "classic"


def test_other_sports_never_carry_a_ski_technique() -> None:
    assert _workout(sport="bike", ski_technique="classic").ski_technique is None
    assert _workout(sport="swim_pool").ski_technique is None


def test_weekly_template_slot_accepts_an_xc_ski_sport() -> None:
    template = {"sat": [{"kind": "ski", "sport": "xc_ski", "duration_min": 60}]}
    athlete = Athlete.model_validate({"id": str(uuid.uuid4()), "slug": "a", "name": "A", "weekly_template": template})
    slot = athlete.weekly_template["sat"][0]
    assert slot["sport"] == "xc_ski"
    assert "_note" not in slot


def test_cli_ingest_sport_choices_include_xc_ski() -> None:
    from swim_coach.cli import build_parser

    args = build_parser().parse_args(["ingest", "--athlete", "a", "--file", "f.fit", "--sport", "xc_ski"])
    assert args.sport == "xc_ski"


FIT_DIR = Path(__file__).parent / "fixtures" / "fit"
SKI_FILES = (("real_xc_ski_flat.fit", 10_382), ("real_xc_ski_rolling.fit", 17_046))


@pytest.mark.parametrize("name,distance_m", SKI_FILES)
def test_real_ski_fixtures_parse_as_skate_skiing(name: str, distance_m: int) -> None:
    draft = parse_fit(FIT_DIR / name)
    assert (draft.sport, draft.ski_technique, draft.sport_detail) == ("xc_ski", "skate", "cross_country_skiing")
    assert not any("cross_train" in w for w in draft.warnings)
    assert draft.distance_m == distance_m
    assert draft.avg_pace_s_per_100m is None
    assert {"altitude_m", "grade", "hr", "speed_mps"} <= set(draft.series)
    assert not {"power_w", "grit", "flow"} & set(draft.series)
    stopped_min = sum(p.duration_s for p in draft.pauses if p.source == "stationary") / 60
    assert 11 <= stopped_min <= 16
    workout = draft.to_workout(athlete_id=uuid.uuid4())
    assert workout.ski_technique == "skate"


@pytest.mark.parametrize("sub_sport,technique", [
    ("skate_skiing", "skate"), ("generic", "skate"), (None, "skate"),
    ("classic_skiing", "classic"), ("Classic", "classic"),
])
def test_ski_technique_from_sub_sport(sub_sport: str | None, technique: str) -> None:
    assert ski_technique_for(sub_sport) == technique


def test_fit_sport_maps_cross_country_skiing_without_a_warning() -> None:
    warnings: list[str] = []
    assert _fit_sport("cross_country_skiing", "skate_skiing", warnings) == "xc_ski"
    assert warnings == []


def _records() -> list[dict]:
    t0 = datetime(2026, 12, 29, 15, tzinfo=timezone.utc)
    return [
        {
            "timestamp": t0 + timedelta(seconds=i), "heart_rate": 140, "distance": i * 4.0, "enhanced_speed": 4.0,
            "speed": None, "position_lat": None, "position_long": None, "power": 250, "cadence": 60,
            "enhanced_altitude": 300.0 + i * 0.1, "altitude": None, "grit": 1.0, "flow": 1.0,
        }
        for i in range(120)
    ]


def test_ski_series_keeps_terrain_and_cadence_but_never_power() -> None:
    records = _records()
    series = _build_series(records, records[0]["timestamp"], terrain=True)
    assert {"altitude_m", "grade", "cadence_rpm"} <= set(series)
    assert not {"power_w", "grit", "flow"} & set(series)
    plain = _build_series(records, records[0]["timestamp"])
    assert not {"altitude_m", "grade", "cadence_rpm", "power_w"} & set(plain)
    ride = _build_series(records, records[0]["timestamp"], extended=True)
    assert {"power_w", "cadence_rpm", "altitude_m", "grade", "grit", "flow"} <= set(ride)


def _write_ski_fit_with_power(path: Path) -> Path:
    from fit_tool.fit_file_builder import FitFileBuilder
    from fit_tool.profile.messages.lap_message import LapMessage
    from fit_tool.profile.messages.record_message import RecordMessage
    from fit_tool.profile.messages.session_message import SessionMessage
    from fit_tool.profile.profile_type import Sport as FitSport

    start = datetime(2026, 12, 29, 15, tzinfo=timezone.utc)

    def ms(offset: float) -> int:
        return int((start + timedelta(seconds=offset)).timestamp() * 1000)

    builder = FitFileBuilder(auto_define=True)
    for i in range(600):
        r = RecordMessage()
        r.timestamp, r.distance, r.speed, r.power, r.heart_rate = ms(i), i * 4.0, 4.0, 250, 140
        builder.add(r)
    for message in (LapMessage(), SessionMessage()):
        message.start_time, message.timestamp = ms(0), ms(600)
        message.total_timer_time = message.total_elapsed_time = 600.0
        message.total_distance = 2400.0
        message.avg_power = 250
        message.avg_heart_rate = 140
        if isinstance(message, SessionMessage):
            message.sport = FitSport.CROSS_COUNTRY_SKIING
        builder.add(message)
    builder.build().to_file(str(path))
    return path


def test_ski_power_is_dropped_so_load_scores_by_heart_rate(tmp_path: Path) -> None:
    draft = parse_fit(_write_ski_fit_with_power(tmp_path / "ski.fit"))
    assert draft.sport == "xc_ski"
    assert "power_w" not in draft.series
    assert [lap.avg_power_w for lap in draft.laps] == [None]
    workout = draft.to_workout(athlete_id=uuid.uuid4())
    load = session_load(workout, hr_max=185, hr_rest=50, lthr_bpm=165, ftp_watts=250)
    assert load.tier == "hr_trimp"


@pytest.mark.parametrize("name", ["real_kayak.fit", "real_swim.fit"])
def test_other_sports_gain_no_series_channels(name: str) -> None:
    series = parse_fit(FIT_DIR / name).series or {}
    assert not {"altitude_m", "grade", "cadence_rpm", "power_w"} & set(series)


def test_ride_fixture_keeps_its_series() -> None:
    draft = parse_fit(FIT_DIR / "real_mtb_race.fit")
    assert draft.sport == "bike" and draft.ski_technique is None
    assert {"altitude_m", "grade"} <= set(draft.series)
