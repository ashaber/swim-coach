"""Season review (IDEA 010 Phase 2): deterministic reflection inputs for a date window.

The coach cites these numbers; it never computes them. Pure read -- no writes, no LLM, no
network. Reuses `load.daily_loads`/`ctl_atl_tsb_series` (CTL over the athlete's FULL history, so
the window's CTL is warmed up rather than cold-started), the store's workout/event/health/
threshold lists, and `Athlete.race_debriefs`.

Conventions:
- every sport counts toward the volume mix and weekly hours (cross_train, strength, recovery too);
- weeks are Monday-start calendar weeks overlapping the window; hours count only workouts dated
  inside [start, end], so a partial first/last week is partial in hours too;
- `sd_weekly_hours` is the SAMPLE standard deviation (None with fewer than 2 weeks);
- best CSS is the LOWEST pace (s/100m) among swim threshold readings dated in the window.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta

from pydantic import BaseModel, Field

from swim_coach.load import ctl_atl_tsb_series, daily_loads
from swim_coach.models import Athlete
from swim_coach.store import StoreInterface


class SeasonRace(BaseModel):
    name: str
    date: date
    priority: str
    result: str | None = None
    went_well: str | None = None
    work_on: str | None = None
    training_implication: str | None = None


class SportVolume(BaseModel):
    sport: str
    hours: float
    sessions: int


class SeasonHealthEntry(BaseModel):
    reported_on: date
    description: str
    restriction: str
    resolved: bool
    resolved_on: date | None = None


class SeasonReview(BaseModel):
    athlete: str
    start: date
    end: date
    races: list[SeasonRace] = Field(default_factory=list)
    ctl_start: float | None = None
    ctl_end: float | None = None
    ctl_peak: float | None = None
    ctl_peak_date: date | None = None
    sport_mix: list[SportVolume] = Field(default_factory=list)
    total_hours: float = 0.0
    weekly_hours: list[float] = Field(default_factory=list)
    mean_weekly_hours: float | None = None
    sd_weekly_hours: float | None = None
    zero_hour_weeks: int = 0
    longest_nonzero_streak: int = 0
    planned_session_status: dict[str, int] = Field(default_factory=dict)
    best_ftp_watts: float | None = None
    best_ftp_date: date | None = None
    best_css_pace_s_per_100m: float | None = None
    best_css_date: date | None = None
    health: list[SeasonHealthEntry] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


def _week_starts(start: date, end: date) -> list[date]:
    monday = start - timedelta(days=start.weekday())
    weeks: list[date] = []
    while monday <= end:
        weeks.append(monday)
        monday += timedelta(days=7)
    return weeks


def _longest_streak(hours: list[float]) -> int:
    best = run = 0
    for h in hours:
        run = run + 1 if h > 0 else 0
        best = max(best, run)
    return best


def _ctl_fields(workouts: list, athlete: Athlete, wellness: list, start: date, end: date) -> dict:
    """CTL at start/end of the window and its peak, over the athlete's full-history series."""
    loads = daily_loads(workouts, athlete=athlete, wellness=wellness)
    if not loads:
        return {}
    # The series stops at the last logged day; pin `end` as a zero-load day so CTL decays to it.
    loads.setdefault(max(max(loads), end), 0.0)
    series = ctl_atl_tsb_series(loads)
    by_day = {d: ctl for d, ctl, _atl, _tsb in series}

    def at(day: date) -> float | None:
        return by_day.get(day) if day >= series[0][0] else None

    in_window = [(d, c) for d, c, _a, _t in series if start <= d <= end]
    out: dict = {"ctl_start": at(start), "ctl_end": at(end)}
    if in_window:
        peak_day, peak = max(in_window, key=lambda dc: (dc[1], dc[0]))
        out.update(ctl_peak=peak, ctl_peak_date=peak_day)
    return out


def _races(athlete: Athlete, store: StoreInterface, start: date, end: date) -> list[SeasonRace]:
    debriefs = athlete.race_debriefs
    races: list[SeasonRace] = []
    for event in sorted(store.load_events(athlete.slug), key=lambda e: e.event_date):
        if not (start <= event.event_date <= end):
            continue
        matches = [
            d for d in debriefs
            if d.event_id == event.id or (d.event_name == event.name and d.event_date == event.event_date)
        ]
        debrief = max(matches, key=lambda d: d.logged) if matches else None
        races.append(SeasonRace(
            name=event.name, date=event.event_date, priority=event.priority,
            result=debrief.result if debrief else None,
            went_well=debrief.went_well if debrief else None,
            work_on=debrief.work_on if debrief else None,
            training_implication=debrief.training_implication if debrief else None,
        ))
    return races


def _health(store: StoreInterface, slug: str, start: date, end: date) -> list[SeasonHealthEntry]:
    entries = []
    for h in sorted(store.list_health_status(slug), key=lambda h: h.reported_at):
        reported = h.reported_at.date()
        resolved_on = h.resolved_at.date() if (h.resolved and h.resolved_at) else None
        if reported > end:
            continue
        if h.resolved and resolved_on is not None and resolved_on < start:
            continue
        entries.append(SeasonHealthEntry(
            reported_on=reported, description=h.description, restriction=h.restriction,
            resolved=h.resolved, resolved_on=resolved_on,
        ))
    return entries


def _best_thresholds(store: StoreInterface, slug: str, start: date, end: date) -> dict:
    out: dict = {}
    ftp = [r for r in store.list_threshold_records(slug, metric="ftp_watts") if start <= r.measured_at <= end]
    if ftp:
        best = max(ftp, key=lambda r: (r.value, r.measured_at))
        out.update(best_ftp_watts=best.value, best_ftp_date=best.measured_at)
    css = [
        r for r in store.list_threshold_records(slug, metric="css_pace_s_per_100m")
        if start <= r.measured_at <= end
    ]
    if css:
        best = min(css, key=lambda r: (r.value, r.measured_at))
        out.update(best_css_pace_s_per_100m=best.value, best_css_date=best.measured_at)
    return out


def _plan_status(store: StoreInterface, slug: str, start: date, end: date) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for iso_week in store.list_week_ids(slug):
        week = store.load_week(slug, iso_week)
        if week is None:
            continue
        for session in week.sessions:
            if start <= session.date <= end:
                counts[session.status] += 1
    return dict(counts)


def season_review(athlete: Athlete, store: StoreInterface, start: date, end: date) -> SeasonReview:
    """Deterministic review of [start, end] (inclusive) for `athlete`, read from `store`."""
    if end < start:
        raise ValueError("end must be on or after start")
    slug = athlete.slug
    all_workouts = store.list_workouts(slug)
    wellness = store.list_wellness(slug)
    workouts = [w for w in all_workouts if start <= w.date <= end]
    notes: list[str] = []

    hours_by_sport: dict[str, float] = defaultdict(float)
    sessions_by_sport: dict[str, int] = defaultdict(int)
    for w in workouts:
        hours_by_sport[w.sport] += w.duration_min / 60.0
        sessions_by_sport[w.sport] += 1
    sport_mix = [
        SportVolume(sport=s, hours=round(hours_by_sport[s], 2), sessions=sessions_by_sport[s])
        for s in sorted(hours_by_sport, key=lambda s: (-hours_by_sport[s], s))
    ]

    weeks = _week_starts(start, end)
    week_minutes = {ws: 0.0 for ws in weeks}
    for w in workouts:
        week_minutes[w.date - timedelta(days=w.date.weekday())] += w.duration_min
    weekly_hours = [round(week_minutes[ws] / 60.0, 2) for ws in weeks]

    if not workouts:
        notes.append("no workouts logged in the window")
    elif all_workouts and min(w.date for w in all_workouts) > start:
        notes.append(f"no workout data before {min(w.date for w in all_workouts).isoformat()}; early weeks read as zero")

    plan_status = _plan_status(store, slug, start, end)
    if not plan_status:
        notes.append("no planned sessions found in the window")
    notes.append(
        "key-session done-vs-skipped omitted: sessions carry no reliable key-session flag; "
        "planned_session_status counts all planned sessions by status instead"
    )

    review = SeasonReview(
        athlete=slug, start=start, end=end,
        races=_races(athlete, store, start, end),
        sport_mix=sport_mix,
        total_hours=round(sum(hours_by_sport.values()), 2),
        weekly_hours=weekly_hours,
        mean_weekly_hours=round(statistics.fmean(weekly_hours), 4) if weekly_hours else None,
        sd_weekly_hours=round(statistics.stdev(weekly_hours), 4) if len(weekly_hours) >= 2 else None,
        zero_hour_weeks=sum(1 for h in weekly_hours if h == 0),
        longest_nonzero_streak=_longest_streak(weekly_hours),
        planned_session_status=plan_status,
        health=_health(store, slug, start, end),
        notes=notes,
        **_ctl_fields(all_workouts, athlete, wellness, start, end),
        **_best_thresholds(store, slug, start, end),
    )
    if review.ctl_start is None and all_workouts:
        review.notes.append("CTL at start unavailable: window begins before the first logged workout")
    return review
