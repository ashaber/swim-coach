"""How fast training may grow, judged by LOAD against what the athlete really did.

One rule for every non-swim endurance sport (library/36-plan-authoring-limits.md, "Load ramp
guardrail"). It replaced a +8%/week rule on bike MINUTES that compared against last week's plan, so
it flagged a normal week after a recovery week, missed a jump from what was really ridden, and
counted an easy hour like a hard one. Swimming keeps its own distance rails (shoulder load).

Advisory: flags never change a plan. Ids starting `confirm-` need the athlete's own words.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from swim_coach.athlete_time import athlete_today
from swim_coach.load import (
    BASE_DETECTION_LOOKBACK_WEEKS,
    SWIM_SPORTS,
    TREND_WEEKS,
    recent_tss_per_hour,
    session_target_load_au,
    workout_loads,
)
from swim_coach.models import Athlete, Session, WeekPlan, Wellness, Workout
from swim_coach.store import StoreInterface

# Every number here: Coach judgment, library/36-plan-authoring-limits.md "Load ramp guardrail".
RECENT_WEEKS = 4  # the biggest of these is the base, so a recovery week never lowers it
RETURN_STEP = 1.25  # step allowed while below the athlete's own sustained level
NEW_LEVEL_STEP = 1.15  # step allowed above it
RETURN_START_SHARE = 0.70  # first week back after a short dip, as a share of the sustained level
LONG_LAYOFF_START_SHARE = 0.35  # the same after a long one (top of library/35's 25-35%)
SHORT_DIP_MAX_WEEKS = 8
CONFIRM_STEP = 1.5  # past this multiple of the base, the athlete must say yes
LONG_RIDE_LOOKBACK_DAYS = 42
LONG_RIDE_STEP = 1.5
LONG_RIDE_CONFIRM_STEP = 2.0
LONG_RIDE_MIN_MINUTES = 120.0  # a ride this short is never "a big step"
BIG_RIDE_MIN_MINUTES = 150.0
BIG_RIDE_WEEK_SHARE = 0.5
EASY_DAYS_AFTER_BIG_RIDE = 2
GREW_FACTOR = 1.10  # "grew" for the long-ride-and-hard-minutes check

RIDE_SPORTS = frozenset({"bike", "xc_ski"})
NOT_TRAINING_KINDS = frozenset({"race", "warmup"})


@dataclass(frozen=True)
class RampFlag:
    id: str
    severity: Literal["low", "medium"]
    evidence: str
    consequence: str
    fix: str


@dataclass(frozen=True)
class RampContext:
    """What the athlete really did. `weekly_loads` maps Mondays to training load (races, race
    warm-ups, recovery sessions and swims left out); this week and any week between it and the
    checked one use their plan. `gap`: why the weekly load can't be judged, when it can't."""

    weekly_loads: dict[date, float] = field(default_factory=dict)
    longest_ride_min: float = 0.0
    previous_week: WeekPlan | None = None
    gap: str | None = None


@dataclass(frozen=True)
class LoadCeiling:
    base: float
    ceiling: float
    sustained: float | None


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def counts_toward_ramp(session: Session) -> bool:
    """A planned session the ramp rule counts: real training that is not a swim."""
    return session.sport not in SWIM_SPORTS | {"recovery"} and session.kind not in NOT_TRAINING_KINDS


def planned_training_load(sessions: list[Session], athlete: Athlete) -> float:
    return sum(session_target_load_au(s, athlete) for s in sessions if counts_toward_ramp(s))


def longest_ride_min(sessions: list[Session]) -> float:
    return max((s.duration_min for s in sessions if s.sport in RIDE_SPORTS and s.kind not in NOT_TRAINING_KINDS), default=0.0)


def _is_ride(workout: Workout) -> bool:
    return workout.sport in RIDE_SPORTS or (workout.sport_detail or "").startswith("cycling")


def build_ramp_context(
    workouts: list[Workout],
    athlete: Athlete,
    wellness: list[Wellness],
    *,
    week_start: date,
    today: date,
    planned_weeks: dict[date, WeekPlan | float] | None = None,
    include_swims: bool = False,
) -> RampContext:
    """Real history up to this week, then the plan (`planned_weeks`: a week plan, or a season row's
    load) for this week and every week up to `week_start`. This week takes the larger of plan and log."""
    planned_weeks = planned_weeks or {}
    left_out = {"recovery"} if include_swims else SWIM_SPORTS | {"recovery"}
    loads: dict[date, float] = {}
    this_monday = _monday(today)
    past = [w for w in workouts if w.date < week_start and w.date <= today]
    if past:
        monday = max(_monday(min(w.date for w in past)), week_start - timedelta(weeks=TREND_WEEKS))
        while monday < min(this_monday, week_start):
            loads[monday] = 0.0
            monday += timedelta(weeks=1)
    logged_this_week = 0.0
    for workout, load in workout_loads(workouts, athlete=athlete, wellness=wellness):
        monday = _monday(workout.date)
        if workout.sport in left_out or workout.kind in NOT_TRAINING_KINDS or monday >= week_start:
            continue
        if monday in loads:
            loads[monday] += load
        elif monday == this_monday:
            logged_this_week += load
    since = week_start - timedelta(days=LONG_RIDE_LOOKBACK_DAYS)
    rides = [w.duration_min for w in past if _is_ride(w) and w.date >= since]
    missing: list[date] = []
    monday = this_monday
    while monday < week_start:
        plan = planned_weeks.get(monday)
        if plan is None:
            missing.append(monday)
        else:
            load = planned_training_load(plan.sessions, athlete) if isinstance(plan, WeekPlan) else plan
            loads[monday] = max(load, logged_this_week if monday == this_monday else 0.0)
            if isinstance(plan, WeekPlan):
                rides += [s.duration_min for s in plan.sessions if s.sport in RIDE_SPORTS and s.date >= since]
        monday += timedelta(weeks=1)
    previous = planned_weeks.get(week_start - timedelta(weeks=1))
    gap = None
    if missing:
        gap = "no plan yet for the week(s) of " + ", ".join(m.isoformat() for m in missing[:3])
    return RampContext(
        weekly_loads=loads, longest_ride_min=max(rides, default=0.0),
        previous_week=previous if isinstance(previous, WeekPlan) else None, gap=gap,
    )


def ramp_context_from_store(store: StoreInterface, slug: str, athlete: Athlete, week_start: date) -> RampContext:
    """`build_ramp_context` from stored records: week plans, else the season table's row, for weeks
    that are not finished. Every caller of `check_week` uses this, so none checks less than another."""
    today = athlete_today(athlete)
    workouts, wellness = store.list_workouts(slug), store.list_wellness(slug)
    macro = store.load_macro(slug)
    rows = {w.week_start: w for w in macro.weeks} if macro is not None else {}
    rate = recent_tss_per_hour(workouts, today, athlete=athlete, wellness=wellness)
    planned: dict[date, WeekPlan | float] = {}
    monday = min(_monday(today), week_start - timedelta(weeks=1))
    while monday < week_start:
        year, number, _ = monday.isocalendar()
        week, row = store.load_week(slug, f"{year}-W{number:02d}"), rows.get(monday)
        if week is not None:
            planned[monday] = week
        elif row is not None and row.load_tss is not None:
            planned[monday] = row.load_tss
        elif row is not None and row.hours is not None and rate is not None:
            planned[monday] = row.hours * rate
        monday += timedelta(weeks=1)
    return build_ramp_context(workouts, athlete, wellness, week_start=week_start, today=today, planned_weeks=planned)


def season_weekly_loads(
    workouts: list[Workout], athlete: Athlete, wellness: list[Wellness], today: date
) -> dict[date, float]:
    """Real load per finished week, swims included, for checking a season table."""
    return build_ramp_context(
        workouts, athlete, wellness, week_start=_monday(today), today=today, include_swims=True
    ).weekly_loads


def sustained_load(weekly_loads: dict[date, float]) -> float | None:
    """Median weekly load of the athlete's best run of 12 weeks; None with a shorter history."""
    span = BASE_DETECTION_LOOKBACK_WEEKS
    values = [weekly_loads[m] for m in sorted(weekly_loads)][-TREND_WEEKS:]
    return max((statistics.median(values[i:i + span]) for i in range(len(values) - span + 1)), default=None)


def load_ceiling(weekly_loads: dict[date, float], week_start: date) -> LoadCeiling | None:
    """The biggest week the rule accepts without comment. None when nothing was trained."""
    history = {m: v for m, v in weekly_loads.items() if m < week_start}
    recent = max((v for m, v in history.items() if m >= week_start - timedelta(weeks=RECENT_WEEKS)), default=0.0)
    sustained = sustained_load(history)
    if not sustained:
        return LoadCeiling(recent, recent * NEW_LEVEL_STEP, None) if recent > 0 else None
    near_normal = [m for m, v in history.items() if v >= RETURN_START_SHARE * sustained]
    weeks_away = (week_start - max(near_normal)).days // 7 if near_normal else SHORT_DIP_MAX_WEEKS + 1
    share = RETURN_START_SHARE if weeks_away <= SHORT_DIP_MAX_WEEKS else LONG_LAYOFF_START_SHARE
    base = max(recent, share * sustained)
    if base == recent:
        ceiling = min(recent * RETURN_STEP, max(sustained, recent * NEW_LEVEL_STEP))
    else:
        ceiling = max(base, min(recent * RETURN_STEP, sustained))
    return LoadCeiling(base, ceiling, sustained)


def not_checked_flag(reason: str) -> RampFlag:
    """A skipped check must say so: silence would read as a pass."""
    return RampFlag(
        id="ramp-not-checked",
        severity="low",
        evidence=f"How fast load grows was not checked: {reason}.",
        consequence="A jump in training would not be flagged here.",
        fix="Compare it with recent training yourself, and say it was not checked.",
    )


def _week_load_flag(load: float, week_start: date, ceiling: LoadCeiling | None) -> RampFlag | None:
    if ceiling is None or load <= ceiling.ceiling:
        return None
    big = load > ceiling.base * CONFIRM_STEP
    level = f", against a sustained level of {ceiling.sustained:.0f}" if ceiling.sustained else ""
    return RampFlag(
        id="confirm-load-ramp" if big else "load-ramp",
        severity="medium" if big else "low",
        evidence=(
            f"Week of {week_start.isoformat()} plans {load:.0f} training load. Recent training supports up to "
            f"about {ceiling.ceiling:.0f} (base {ceiling.base:.0f}{level}). Races are not counted."
        ),
        consequence="Load growing much faster than recent training raises the odds of missed sessions and illness.",
        fix=(
            "Get the athlete's own yes, or spread the increase over more weeks." if big
            else "Fine if the extra is easy riding and the athlete is healthy; otherwise spread it out."
        ),
    )


def _long_ride_flag(sessions: list[Session], context: RampContext) -> RampFlag | None:
    rides = [s for s in sessions if s.sport in RIDE_SPORTS and s.kind not in NOT_TRAINING_KINDS]
    longest = max(rides, key=lambda s: s.duration_min, default=None)
    if longest is None or context.longest_ride_min <= 0:
        return None
    limit = max(context.longest_ride_min * LONG_RIDE_STEP, LONG_RIDE_MIN_MINUTES)
    if longest.duration_min <= limit:
        return None
    big = longest.duration_min > max(context.longest_ride_min * LONG_RIDE_CONFIRM_STEP, LONG_RIDE_MIN_MINUTES)
    return RampFlag(
        id="confirm-long-ride-step" if big else "long-ride-step",
        severity="medium" if big else "low",
        evidence=(
            f"The {longest.date.isoformat()} ride is {longest.duration_min / 60:.1f} h; the longest in the previous "
            f"6 weeks is {context.longest_ride_min / 60:.1f} h (+50% would be {limit / 60:.1f} h)."
        ),
        consequence="A big jump in one ride often costs the next hard sessions.",
        fix="Step up through a middle distance first, or keep it easy, fuel it well and protect the days after.",
    )


def _big_ride_flag(
    sessions: list[Session], previous_week: WeekPlan | None, athlete: Athlete, is_hard: Callable[[Session], bool]
) -> RampFlag | None:
    for week in ([previous_week.sessions] if previous_week is not None else []) + [sessions]:
        total = planned_training_load(week, athlete)
        for ride in week:
            if ride.sport not in RIDE_SPORTS or ride.kind in NOT_TRAINING_KINDS or ride.duration_min < BIG_RIDE_MIN_MINUTES:
                continue
            share = session_target_load_au(ride, athlete) / total
            if share <= BIG_RIDE_WEEK_SHARE:
                continue
            last = ride.date + timedelta(days=EASY_DAYS_AFTER_BIG_RIDE)
            hard = next((s for s in sessions if ride.date < s.date <= last and is_hard(s)), None)
            if hard is not None:
                return RampFlag(
                    id="big-ride-then-hard",
                    severity="low",
                    evidence=(
                        f"The {ride.date.isoformat()} ride is {share:.0%} of its week's load and a hard session "
                        f"follows on {hard.date.isoformat()}."
                    ),
                    consequence="The next hard session is the one most often missed after a ride this big.",
                    fix="Keep the long ride and move the hard session a day or two later.",
                )
    return None


def _length_and_intensity_flag(
    sessions: list[Session], context: RampContext, is_hard: Callable[[Session], bool]
) -> RampFlag | None:
    if context.previous_week is None or context.longest_ride_min <= 0:
        return None
    longest = longest_ride_min(sessions)
    hard = sum(s.duration_min for s in sessions if s.sport in RIDE_SPORTS and is_hard(s))
    hard_before = sum(s.duration_min for s in context.previous_week.sessions if s.sport in RIDE_SPORTS and is_hard(s))
    longer = longest >= LONG_RIDE_MIN_MINUTES and longest > context.longest_ride_min * GREW_FACTOR
    if not longer or hard_before <= 0 or hard <= hard_before * GREW_FACTOR:
        return None
    return RampFlag(
        id="length-and-intensity-together",
        severity="low",
        evidence=(
            f"The longest ride grows to {longest / 60:.1f} h (from {context.longest_ride_min / 60:.1f} h) in the same "
            f"week that hard sessions grow from {hard_before:.0f} to {hard:.0f} min."
        ),
        consequence="Two increases at once leave no way to tell which one was too much.",
        fix="Grow one this week and hold the other.",
    )


def week_ramp_flags(
    sessions: list[Session],
    week_start: date,
    athlete: Athlete,
    context: RampContext,
    *,
    is_hard: Callable[[Session], bool],
    race_dates: frozenset[date] = frozenset(),
) -> list[RampFlag]:
    """Every ramp flag for one planned week. Only weeks with riding or skiing are judged."""
    sessions = [
        s.model_copy(update={"kind": "race"}) if s.sport == "bike" and s.kind is None and s.date in race_dates else s
        for s in sessions
    ]
    if not any(s.sport in RIDE_SPORTS for s in sessions):
        return []
    ceiling = load_ceiling(context.weekly_loads, week_start)
    gap = context.gap or ("no recent training on record" if ceiling is None else None)
    flags = [
        not_checked_flag(gap) if gap else _week_load_flag(planned_training_load(sessions, athlete), week_start, ceiling),
        _long_ride_flag(sessions, context),
        _big_ride_flag(sessions, context.previous_week, athlete, is_hard),
        _length_and_intensity_flag(sessions, context, is_hard),
    ]
    return [f for f in flags if f is not None]


def season_ramp_flag(planned: dict[date, float], history: dict[date, float]) -> RampFlag | None:
    """The worst over-ceiling week of a season table, each week judged against the real history plus
    the planned weeks before it."""
    timeline = dict(history)
    worst: tuple[float, RampFlag] | None = None
    for monday in sorted(planned):
        ceiling = load_ceiling(timeline, monday)
        flag = _week_load_flag(planned[monday], monday, ceiling)
        if flag is not None and ceiling is not None:
            ratio = planned[monday] / ceiling.ceiling
            if worst is None or ratio > worst[0]:
                worst = (ratio, flag)
        timeline[monday] = planned[monday]
    return worst[1] if worst is not None else None
