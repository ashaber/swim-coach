"""Cross-country skiing as a first-class sport: model, parser, matching, load."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import get_args

import pytest
from swim_coach.formatting import iso_week_str
from swim_coach.garmin_export import to_garmin_fit_workout
from swim_coach.health_vocab import compile_terms, sport_terms
from swim_coach.load import session_load, weekly_volume_m
from swim_coach.models import (
    DISCIPLINES,
    Athlete,
    Session,
    Sport,
    Workout,
    WorkoutStep,
    WorkoutStructure,
    WorkoutTarget,
)
from swim_coach.parse_files import _build_series, _fit_sport, parse_fit, ski_discipline_for
from swim_coach.plan import _generic_slot_sport, generate_week
from swim_coach.quality import match_workout_to_session
from test_plan import _make_bike_macro


def _workout(**overrides) -> Workout:
    fields = {
        "id": uuid.uuid4(), "athlete_id": uuid.uuid4(), "date": date(2026, 12, 29), "sport": "xc_ski",
        "source": "fit", "distance_m": 10_000, "duration_min": 75.0,
    }
    return Workout(**{**fields, **overrides})


def test_xc_ski_is_a_sport_and_an_unknown_discipline_stays_empty() -> None:
    assert "xc_ski" in get_args(Sport)
    assert set(DISCIPLINES) <= set(get_args(Sport))
    assert _workout().discipline is None
    assert _workout().effective_discipline is None


def test_the_discipline_choice_wins_over_the_device_value_and_both_are_kept() -> None:
    chosen = _workout(discipline="skate", discipline_override="classic")
    assert (chosen.discipline, chosen.discipline_override) == ("skate", "classic")
    assert chosen.effective_discipline == "classic"
    assert _workout(discipline="classic").effective_discipline == "classic"


def test_a_sport_without_disciplines_never_carries_one() -> None:
    bike = _workout(sport="bike", discipline="classic", discipline_override="skate")
    assert (bike.discipline, bike.discipline_override) == (None, None)


@pytest.mark.parametrize("field", ["discipline", "discipline_override"])
def test_an_undeclared_discipline_is_rejected(field: str) -> None:
    with pytest.raises(ValueError, match="telemark"):
        _workout(**{field: "telemark"})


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
def test_real_ski_fixtures_parse_as_skiing_with_no_discipline(name: str, distance_m: int) -> None:
    draft = parse_fit(FIT_DIR / name)
    assert (draft.sport, draft.discipline, draft.sport_detail) == ("xc_ski", None, "cross_country_skiing")
    assert not any("cross_train" in w for w in draft.warnings)
    assert draft.distance_m == distance_m
    assert draft.avg_pace_s_per_100m is None
    assert {"altitude_m", "grade", "hr", "speed_mps"} <= set(draft.series)
    assert not {"power_w", "grit", "flow"} & set(draft.series)
    stopped_min = sum(p.duration_s for p in draft.pauses if p.source == "stationary") / 60
    assert 11 <= stopped_min <= 16
    workout = draft.to_workout(athlete_id=uuid.uuid4())
    assert (workout.discipline, workout.sport_detail) == (None, "cross_country_skiing")


@pytest.mark.parametrize("sub_sport,discipline", [
    ("skate_skiing", "skate"), ("generic", None), (None, None),
    ("classic_skiing", "classic"), ("Classic", "classic"),
])
def test_ski_discipline_from_sub_sport(sub_sport: str | None, discipline: str | None) -> None:
    assert ski_discipline_for(sub_sport) == discipline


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
    assert draft.sport == "bike" and draft.discipline is None
    assert {"altitude_m", "grade"} <= set(draft.series)


def _session(day: date, sport: str) -> Session:
    return Session(
        id=uuid.uuid4(), athlete_id=uuid.uuid4(), date=day, sport=sport, source="ai_coach", duration_min=75.0,
        intensity={"anchor": "rpe"}, purpose="ski",
    )


def test_ski_workout_matches_a_planned_ski_session_the_same_day() -> None:
    planned = _session(date(2026, 12, 29), "xc_ski")
    sessions = [_session(date(2026, 12, 29), "bike"), planned]
    assert match_workout_to_session(_workout(), sessions) is planned


def test_ski_never_counts_in_swim_volume() -> None:
    assert weekly_volume_m([_workout()], date(2026, 12, 28)) == 0


@pytest.mark.parametrize("kind", ["ski", "skate ski", "xc ski", "nordic", "roller ski", "skiing", "xc_ski"])
def test_template_ski_kinds_plan_as_xc_ski(kind: str) -> None:
    assert _generic_slot_sport(kind, {}) == "xc_ski"


@pytest.mark.parametrize("kind", ["skills", "skipping", "run", "hike", "water ski", "nordic curls", "nordic walking"])
def test_template_kinds_that_only_contain_ski_letters_are_not_skiing(kind: str) -> None:
    assert _generic_slot_sport(kind, {}) == "cross_train"


def test_garmin_export_refuses_xc_ski() -> None:
    structured = WorkoutStructure(items=[
        WorkoutStep(label="ski", role="interval", duration_kind="time_s", duration_value=600,
                    target=WorkoutTarget(basis="rpe", low=3.0, high=4.0), modality="swim"),
    ])
    with pytest.raises(ValueError):
        to_garmin_fit_workout(structured, sport="xc_ski", name="ski")


def test_week_generator_never_schedules_skiing_on_its_own() -> None:
    athlete, _event, macro = _make_bike_macro()
    athlete = athlete.model_copy(update={"sports": ["bike", "xc_ski"]})
    week_start = macro.blocks[0].start_date
    week = generate_week(athlete, macro, iso_week_str(week_start), week_start, primary_sport="bike")
    assert week.sessions
    assert not [s for s in week.sessions if s.sport == "xc_ski"]


@pytest.mark.parametrize("text", [
    "I had a crash on the descent", "crashed twice", "fell on my wrist", "frostbite on an ear", "bit of frostnip",
    "numb fingers after", "numb toes",
])
def test_ski_health_terms_are_detected_for_skiers(text: str) -> None:
    assert compile_terms(sport_terms(["xc_ski"])).search(text)


def _athlete(**fields) -> Athlete:
    return Athlete.model_validate({"id": str(uuid.uuid4()), "slug": "a", "name": "A", **fields})


@pytest.mark.parametrize("sports,disciplines,expected", [
    (["bike", "xc_ski"], {"xc_ski": ["skate"]}, "skate"),
    (["xc_ski"], {"xc_ski": ["skate", "classic"]}, None),  # does both: the workout has to say
    (["xc_ski"], {}, None),
    (["bike"], {"xc_ski": ["skate"]}, None),  # no longer one of this athlete's sports
])
def test_only_a_single_declared_discipline_is_the_usual_one(sports, disciplines, expected) -> None:
    assert _athlete(sports=sports, disciplines=disciplines).usual_discipline("xc_ski") == expected


@pytest.mark.parametrize("disciplines", [{"xc_ski": ["telemark"]}, {"bike": ["skate"]}])
def test_an_athlete_cannot_declare_an_unknown_discipline(disciplines) -> None:
    with pytest.raises(ValueError, match="discipline"):
        _athlete(disciplines=disciplines)
