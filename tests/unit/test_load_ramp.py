"""The load ramp guardrail: load (not hours) against what the athlete really did."""

import uuid
from datetime import date, timedelta

import pytest

from swim_coach.load_ramp import (
    RampContext,
    build_ramp_context,
    load_ceiling,
    season_ramp_flag,
    sustained_load,
    week_ramp_flags,
)
from swim_coach.models import Athlete, Event, MacroPlan, MacroWeek, Session, WeekPlan, Workout
from swim_coach.plan_check import check_macro, check_week

WEEK = date(2027, 1, 4)  # a Monday
ATHLETE = Athlete(
    id=uuid.uuid4(), slug="rider", name="Rider", css_pace_s_per_100m=None, constraints={}, pool_schedule=[], ftp_watts=250.0
)


def _session(offset: int, minutes: float, *, zone: str = "Z2", sport: str = "bike", kind=None, week: date = WEEK) -> Session:
    return Session(
        id=uuid.uuid4(), athlete_id=ATHLETE.id, date=week + timedelta(days=offset), sport=sport, source="ai_coach",
        duration_min=minutes, intensity={"zone": zone}, purpose="ride", kind=kind,
    )


def _plan(sessions: list[Session], week: date) -> WeekPlan:
    year, number, _ = week.isocalendar()
    return WeekPlan(
        id=uuid.uuid4(), athlete_id=ATHLETE.id, iso_week=f"{year}-W{number:02d}", meso_block="build", focus="x",
        target_volume_m=0, sessions=sessions,
    )


def _workout(day: date, minutes: float, *, sport: str = "bike", kind=None, rpe: int = 4) -> Workout:
    return Workout(
        id=uuid.uuid4(), athlete_id=ATHLETE.id, date=day, sport=sport, source="manual", distance_m=0,
        duration_min=minutes, rpe=rpe, kind=kind,
    )


def _weeks(values: list[float]) -> dict[date, float]:
    """`values` oldest first, the last one being the week before WEEK."""
    return {WEEK - timedelta(weeks=len(values) - i): v for i, v in enumerate(values)}


def _flags(sessions: list[Session], **context) -> dict[str, object]:
    hard = lambda s: s.intensity.get("zone") in ("Z4", "Z5")  # noqa: E731
    return {f.id: f for f in week_ramp_flags(sessions, WEEK, ATHLETE, RampContext(**context), is_hard=hard)}


# --- the ceiling ---------------------------------------------------------------


def test_a_recovery_week_does_not_lower_the_base():
    assert load_ceiling(_weeks([300, 300, 300, 150]), WEEK).base == 300


def test_first_week_back_after_a_short_dip_may_start_at_70_percent_of_the_sustained_level():
    ceiling = load_ceiling(_weeks([300.0] * 14 + [100.0] * 5), WEEK)
    assert ceiling.sustained == 300 and ceiling.ceiling == pytest.approx(210)


def test_after_a_long_layoff_the_start_is_half_of_that():
    assert load_ceiling(_weeks([300.0] * 14 + [20.0] * 10), WEEK).ceiling == pytest.approx(105)


def test_below_the_sustained_level_the_step_is_25_percent_above_it_15():
    assert load_ceiling(_weeks([300.0] * 14 + [220.0] * 4), WEEK).ceiling == pytest.approx(275)
    assert load_ceiling(_weeks([300.0] * 18), WEEK).ceiling == pytest.approx(345)


def test_the_return_step_never_jumps_past_the_sustained_level():
    assert load_ceiling(_weeks([300.0] * 14 + [255.0] * 4), WEEK).ceiling == pytest.approx(300)


@pytest.mark.parametrize("recent", range(0, 400, 7))
def test_the_ceiling_never_falls_when_recent_training_grows(recent: int):
    def ceiling(value: float) -> float:
        return load_ceiling(_weeks([300.0] * 14 + [value] * 4), WEEK).ceiling

    assert ceiling(recent + 7) >= ceiling(recent) - 1e-9


def test_one_huge_week_does_not_set_the_sustained_level():
    assert sustained_load(_weeks([300.0] * 6 + [1500.0] + [300.0] * 6)) == 300


def test_no_history_is_not_judged():
    assert load_ceiling({}, WEEK) is None
    assert _flags([_session(0, 600)]) == {}


# --- the week ------------------------------------------------------------------


def test_easy_hours_may_grow_faster_than_hard_ones():
    history = _weeks([200.0] * 4)  # ceiling 230
    assert _flags([_session(0, 165), _session(2, 165)], weekly_loads=history) == {}
    same_hours_harder = [_session(0, 165, zone="Z3"), _session(2, 165, zone="Z3")]
    assert "load-ramp" in _flags(same_hours_harder, weekly_loads=history)


def test_a_big_jump_needs_the_athletes_yes():
    flags = _flags([_session(i, 180) for i in range(3)], weekly_loads=_weeks([200.0] * 4))  # 360 > 1.5 x 200
    assert "confirm-load-ramp" in flags and "360" in flags["confirm-load-ramp"].evidence


def test_race_and_warmup_are_not_counted_but_an_opener_is():
    history = _weeks([100.0] * 4)
    race = [_session(5, 30, kind="warmup"), _session(5, 600, zone="Z4", kind="race")]
    assert _flags([_session(1, 150), *race], weekly_loads=history) == {}
    assert _flags([_session(1, 150), _session(4, 60, kind="opener")], weekly_loads=history)


def test_an_untagged_ride_on_a_race_date_counts_as_the_race():
    ride = _session(5, 600)
    flags = week_ramp_flags(
        [ride], WEEK, ATHLETE, RampContext(weekly_loads=_weeks([100.0] * 4)), is_hard=lambda s: False,
        race_dates=frozenset({ride.date}),
    )
    assert flags == []


def test_swim_only_weeks_are_left_to_the_swim_rails():
    assert _flags([_session(0, 600, sport="swim_ow")], weekly_loads=_weeks([10.0] * 4)) == {}


# --- single rides ----------------------------------------------------------------


@pytest.mark.parametrize(("hours", "expected"), [(4.5, None), (5.0, "long-ride-step"), (6.5, "confirm-long-ride-step")])
def test_long_ride_steps_from_a_3_hour_ride(hours: float, expected: str | None):
    flags = [i for i in _flags([_session(5, hours * 60)], longest_ride_min=180) if "long-ride" in i]
    assert flags == ([expected] if expected else [])


def test_a_two_hour_ride_is_never_a_big_step():
    assert _flags([_session(5, 120)], longest_ride_min=45) == {}


def test_a_ride_over_half_the_week_flags_a_hard_session_right_after():
    flags = _flags([_session(1, 300), _session(3, 60, zone="Z4")])
    assert "big-ride-then-hard" in flags
    assert "big-ride-then-hard" not in _flags([_session(1, 300), _session(4, 60, zone="Z4")])


def test_a_big_sunday_ride_last_week_protects_tuesday():
    before = WEEK - timedelta(weeks=1)
    previous = _plan([_session(6, 300, week=before)], before)
    assert "big-ride-then-hard" in _flags([_session(1, 60, zone="Z4")], previous_week=previous)


def test_longer_ride_and_more_hard_minutes_together_are_flagged():
    before = WEEK - timedelta(weeks=1)
    previous = _plan([_session(1, 60, zone="Z4", week=before)], before)
    together = [_session(1, 90, zone="Z4"), _session(5, 220)]
    assert "length-and-intensity-together" in _flags(together, previous_week=previous, longest_ride_min=180)
    held = [_session(1, 60, zone="Z4"), _session(5, 220)]
    assert "length-and-intensity-together" not in _flags(held, previous_week=previous, longest_ride_min=180)


# --- history -----------------------------------------------------------------------


def test_history_is_what_was_done_not_what_was_planned():
    before = WEEK - timedelta(weeks=1)
    plan = _plan([_session(1, 600, week=before)], before)
    context = build_ramp_context(
        [_workout(before, 60)], ATHLETE, [], week_start=WEEK, today=WEEK, previous_week=plan
    )
    assert context.longest_ride_min == 60
    assert set(context.weekly_loads) == {before}
    done = build_ramp_context([_workout(before, 60)], ATHLETE, [], week_start=WEEK, today=WEEK)
    assert context.weekly_loads == done.weekly_loads


def test_a_week_still_running_uses_its_plan():
    this_week = WEEK - timedelta(weeks=1)
    plan = _plan([_session(1, 300, week=this_week)], this_week)
    context = build_ramp_context(
        [], ATHLETE, [], week_start=WEEK, today=this_week + timedelta(days=2), previous_week=plan
    )
    assert context.weekly_loads[this_week] == pytest.approx(200)
    assert context.longest_ride_min == 300


def test_races_recovery_and_swims_stay_out_of_the_history():
    before = WEEK - timedelta(weeks=1)
    extras = [
        _workout(before, 300, kind="race"), _workout(before, 90, sport="recovery"), _workout(before, 90, sport="swim_pool"),
    ]
    plain = build_ramp_context([_workout(before, 60)], ATHLETE, [], week_start=WEEK, today=WEEK)
    full = build_ramp_context([_workout(before, 60), *extras], ATHLETE, [], week_start=WEEK, today=WEEK)
    assert full.weekly_loads == plain.weekly_loads


# --- the season --------------------------------------------------------------------


def test_season_ramp_builds_on_its_own_planned_weeks():
    history = _weeks([300.0] * 14 + [100.0] * 4)
    steady = {WEEK + timedelta(weeks=i): v for i, v in enumerate([210, 260, 300, 200, 340])}
    assert season_ramp_flag(steady, history) is None
    steep = {**steady, WEEK + timedelta(weeks=5): 600.0}
    flag = season_ramp_flag(steep, history)
    assert flag.id == "load-ramp" and flag.severity == "medium" and "600" in flag.evidence


# --- through the plan checks --------------------------------------------------------


def _event(day: date) -> Event:
    return Event(
        id=uuid.uuid4(), athlete_id=ATHLETE.id, name="A race", event_date=day, primary_sport="bike",
        event_format="single_day", priority="A", target_metric="duration_min", target_value=600, taper_shape="endurance", active=True, constraints=[],
    )


def test_check_week_reports_the_ramp_as_a_judgment_finding():
    plan = _plan([_session(i, 180) for i in range(3)], WEEK)
    quiet = check_week(plan, None, ATHLETE, recent_weeks=[])
    assert not any("ramp" in f.id for f in quiet.findings)  # no history given, nothing claimed
    report = check_week(plan, None, ATHLETE, recent_weeks=[], ramp=RampContext(weekly_loads=_weeks([200.0] * 4)))
    assert "confirm-load-ramp" in {f.id for f in report.findings}


def test_check_macro_judges_the_season_against_real_history():
    event = _event(WEEK + timedelta(weeks=5, days=5))
    weeks = [
        MacroWeek(
            week_start=WEEK + timedelta(weeks=i), phase="base", focus="f", target_volume_m=0, is_cutback=False, load_tss=load
        )
        for i, load in enumerate([250, 280, 800, 250, 200, 120])
    ]
    macro = MacroPlan(id=uuid.uuid4(), athlete_id=ATHLETE.id, event_id=event.id, blocks=[], weeks=weeks)
    common = dict(current_ctl=40.0, recent_weekly_hours=[7.0], events=[event], today=WEEK)
    with_history = check_macro(macro, ATHLETE, weekly_training_loads=_weeks([300.0] * 18), **common)
    assert any(f.id == "load-ramp" and "800" in f.evidence for f in with_history.findings)
    assert not any(f.id == "load-ramp" for f in check_macro(macro, ATHLETE, **common).findings)
