"""Workout analysis dispatch: one public entry point, `Workout.analyze(ctx)`.

Every caller (upload ingest, intervals.icu sync, plan matching, `reanalyze_workout`,
`pull_activity_stream`, the CLI) builds an `AnalysisContext` and calls `workout.analyze(ctx)`.
The context carries the athlete (ALL thresholds come from it: FTP, LTHR, home elevation, ...),
the matched planned session, the workout's `SessionKind`, the stream, and the athlete's earlier
workouts (for the power-curve 42/90-day bests). A per-sport `WorkoutAnalyzer`, looked up in
`ANALYZERS`, decides what to compute AND owns its `WorkoutAnalytics` fields and its coach view
(`coach_view`): `BASE_FIELDS` are common to every sport, each analyzer's `fields` are its own.
A sport with no analyzer gets `DefaultAnalyzer` (base numbers, no interval/verdict layer; coach
view = BASE_FIELDS only). Adding a run analyzer is one registry entry; no call site changes.

Behaviour of `BikeAnalyzer` by kind (`models.SessionKind`):
  workout   -- prescription path: the matched session's structure / zone / text steer the reps
  race      -- race path: race-start read and per-lap numbers, no steady-ride decoupling read
               (the lap-to-lap `race_efficiency` block is the race's efficiency read)
  free_ride -- free effort detection (a repeating work/recovery lap pattern counts as structure),
               plus the `free_ride` read (`free_ride.py`: where the time went, notable efforts,
               matches burned, cost vs the week, steady-stretch drift, data quality). A "workout"
               ride whose matched session carries no structured prescription gets the same read.
  opener / warmup -- base analytics + power curve only: never evaluated or scored
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import TYPE_CHECKING, Mapping, Protocol, Sequence

from swim_coach.analytics import compute_analytics, merged_pause_s, true_moving_min
from swim_coach.models import Athlete, Event, PreviousRaceStart, RaceLap, Session, SessionKind, Workout, WorkoutAnalytics
from swim_coach.bike_coach_view import shape_ride_view
from swim_coach.canonical_laps import build_canonical_laps
from swim_coach.course_sectors import build_course_sectors
from swim_coach.free_ride import FREE_READ_KINDS, read_free_ride
from swim_coach.mtb_dynamics import build_mtb_dynamics
from swim_coach.race_efficiency import build_race_efficiency
from swim_coach.race_curve_compare import prior_race_curve
from swim_coach.race_view import pick_previous_race_start, build_finish_sprint, build_race_overview, build_race_start_trace, finish_s
from swim_coach.ski_terrain import build_ski_terrain
from swim_coach.swim_sets import (
    MIN_PLAUSIBLE_PACE_S_PER_100M,
    corrupt_length_reason,
    infer_pool,
    measured_pool_length,
    pace_is_implausible,
    pace_is_too_slow,
    segment_swim,
    swim_pace_block,
)
from swim_coach.power_curve import BEST_WINDOWS_DAYS, annotate_bests, race_window_curve

if TYPE_CHECKING:
    from swim_coach.store import StoreInterface

_log = logging.getLogger("swim_coach.analysis")


def _warn(what: str, slug: str, exc: Exception) -> None:
    _log.warning("analysis context: %s lookup failed for %s: %s", what, slug, exc)


@dataclass(frozen=True)
class AnalysisContext:
    """Everything an analyzer may need besides the workout itself."""

    athlete: Athlete | None = None
    session: Session | None = None
    kind: SessionKind = "free_ride"
    series: dict | None = None
    # Coach-supplied per-interval power target (reanalyze_workout), for a file with no structure.
    target_w: float | None = None
    # Wall-clock minutes when the caller has them from a fresh parse; else the workout's own.
    elapsed_min: float | None = None
    # The athlete's other workouts, for the power curve's 42/90-day bests.
    prior_workouts: Sequence[Workout] = field(default_factory=tuple)
    # Planned sessions on the days around the workout (the free-ride read's cost-vs-week note).
    neighbors: Sequence[Session] = field(default_factory=tuple)
    # The workout's athlete/coach-set race start (`Workout.race_start_s`); wins over detection.
    race_start_s: float | None = None
    # The workout's athlete-set section splits (`Workout.section_splits`) for the course-sector analysis.
    section_splits: Mapping[str, int] = field(default_factory=dict)
    # The athlete's previous race start of the same kind of race, for the side-by-side (`race_view`).
    previous_race_start: PreviousRaceStart | None = None
    # Races only: the athlete's workouts of the last year (the prior-race average's candidates), the macro
    # plan's first/last date, and the earliest logged workout date.
    prior_races: Sequence[Workout] = field(default_factory=tuple)
    plan_range: tuple[date, date] | None = None
    history_start: date | None = None


# Sport-agnostic fields every analyzer's coach view keeps.
BASE_FIELDS: frozenset[str] = frozenset(
    {"cardiac_drift_pct", "elapsed_min", "moving_min", "pause_total_min", "pause_count"}
)
SWIM_FIELDS: frozenset[str] = frozenset(
    {
        "split_label",
        "first_half_pace_s_per_100m",
        "second_half_pace_s_per_100m",
        "swolf_first_quarter",
        "swolf_last_quarter",
        "swolf_degradation_pct",
        "pool_unit",
        "pool_length_m",
        "moving_pace_s_per_100m",
        "elapsed_pace_s_per_100m",
        "moving_pace_s_per_100_unit",
        "elapsed_pace_s_per_100_unit",
        "rest_total_s",
        "swim_sets",
        "segmentation_note",
        "data_quality_note",
    }
)
BIKE_FIELDS: frozenset[str] = frozenset(
    {"intervals", "avg_power_w", "normalized_power_w", "power_curve", "free_ride", "mtb_dynamics", "course_sectors", "race_efficiency", "laps", "race_overview", "race_start", "finish_sprint", "prior_race_curve", "race_power_curve"}
)

SKI_FIELDS: frozenset[str] = frozenset({"ski"})


def prune_nulls(x):
    """Drop None values and empty lists/dicts recursively (the coach does not need to read
    what is absent)."""
    if isinstance(x, dict):
        return {
            k: v for k, v in ((k, prune_nulls(v)) for k, v in x.items()) if v is not None and v != [] and v != {}
        }
    if isinstance(x, list):
        return [prune_nulls(v) for v in x]
    return x


class WorkoutAnalyzer(Protocol):
    fields: frozenset[str]
    detailed: bool  # has an interval/verdict layer
    structured_is_key: bool  # a structured session of this sport is a key (interval) session
    reads_stream: bool  # has its own read of the time-series, so a fresh pull of the file is worth caching

    def analyze(self, workout: Workout, ctx: AnalysisContext) -> WorkoutAnalytics: ...

    def coach_view(self, analytics: WorkoutAnalytics | None, section_notes: Mapping[str, str] | None = None) -> dict | None: ...

    def needs_neighbors(self, kind: SessionKind) -> bool:
        """Whether analysing a workout of this kind reads the planned sessions around it
        (`AnalysisContext.neighbors`); the context builder only loads them when asked."""
        ...


class _CoachViewMixin:
    """`coach_view`: the dump restricted to BASE_FIELDS plus this analyzer's own `fields`, shaped by
    `_shape` (identity by default), nulls pruned."""

    fields: frozenset[str] = frozenset()
    detailed: bool = False
    # Whether a structured session of this sport is an interval session that fatigues the
    # neighbouring days (Coach judgment; library/03 load monitoring: hard endurance work, not
    # strength/recovery, is what the next day's quality depends on). Endurance analyzers set True.
    structured_is_key: bool = False
    reads_stream: bool = False

    def needs_neighbors(self, kind: SessionKind) -> bool:
        return False

    def _shape(self, out: dict, analytics: WorkoutAnalytics, section_notes: Mapping[str, str] | None = None) -> dict:
        return out

    def coach_view(self, analytics: WorkoutAnalytics | None, section_notes: Mapping[str, str] | None = None) -> dict | None:
        if analytics is None:
            return None
        keep = BASE_FIELDS | self.fields
        out = {k: v for k, v in analytics.model_dump(mode="json").items() if k in keep}
        return prune_nulls(self._shape(out, analytics, section_notes))


def _elapsed_min(workout: Workout, ctx: AnalysisContext) -> float | None:
    if ctx.elapsed_min is not None:
        return ctx.elapsed_min
    return workout.analytics.elapsed_min if workout.analytics else None


def _planned_zone(session: Session | None) -> str | None:
    zone = (session.intensity or {}).get("zone") if session else None
    return zone if isinstance(zone, str) else None


def _session_text(session: Session | None) -> str | None:
    if session is None:
        return None
    return " ".join(t for t in (session.purpose, session.structure) if t) or None


def _base_analytics(workout: Workout, ctx: AnalysisContext, **interval_kwargs) -> WorkoutAnalytics:
    return compute_analytics(
        laps=workout.laps,
        lengths=workout.lengths,
        pauses=workout.pauses,
        series=ctx.series,
        elapsed_min=_elapsed_min(workout, ctx),
        moving_min=true_moving_min(
            elapsed_min=_elapsed_min(workout, ctx),
            duration_min=workout.duration_min,
            lengths=workout.lengths,
            pauses=workout.pauses,
        ),
        sport=workout.sport,
        **interval_kwargs,
    )


def _annotated_curve(workout: Workout, curve: list, ctx: AnalysisContext) -> list:
    """`curve` with the 42/90-day-best comparison filled from the athlete's earlier rides' whole-file curves."""
    since = workout.date - timedelta(days=max(BEST_WINDOWS_DAYS))
    prior = [
        ((workout.date - w.date).days, w.analytics.power_curve)
        for w in ctx.prior_workouts
        if w.id != workout.id
        and since <= w.date < workout.date
        and w.analytics is not None
        and w.analytics.power_curve
    ]
    return annotate_bests(curve, prior)


def annotate_power_curve_bests(workout: Workout, analytics: WorkoutAnalytics, ctx: AnalysisContext) -> WorkoutAnalytics:
    """Fill the curve's 42/90-day-best comparison from the athlete's earlier rides' stored
    curves (rides without a curve are skipped)."""
    if not analytics.power_curve:
        return analytics
    return analytics.model_copy(update={"power_curve": _annotated_curve(workout, analytics.power_curve, ctx)})


class DefaultAnalyzer(_CoachViewMixin):
    """Every sport without its own analyzer: the base numbers, no interval/verdict layer."""

    def analyze(self, workout: Workout, ctx: AnalysisContext) -> WorkoutAnalytics:
        return annotate_power_curve_bests(workout, _base_analytics(workout, ctx, with_intervals=False), ctx)


COURSE_LAP_KINDS: tuple[SessionKind, ...] = ("race", "opener", "warmup")  # kinds whose laps are course repeats
UNSCORED_KINDS: tuple[SessionKind, ...] = ("opener", "warmup")  # load + base analytics + curve only


class SwimAnalyzer(_CoachViewMixin):
    """Pool and open-water swims: the base analytics (pace halves, SWOLF, drift, pauses),
    moving vs elapsed pace, and (pool) the set breakdown; no interval/verdict layer.
    `avg_pace_s_per_100m` on the workout stays elapsed-based; the coach view carries both paces."""

    fields = SWIM_FIELDS
    structured_is_key = True

    def _shape(self, out: dict, analytics: WorkoutAnalytics, section_notes: Mapping[str, str] | None = None) -> dict:
        # Descriptions only: the coach reads the set list, not every rep.
        out["swim_sets"] = [s.description for s in analytics.swim_sets]
        return out

    def analyze(self, workout: Workout, ctx: AnalysisContext) -> WorkoutAnalytics:
        analytics = annotate_power_curve_bests(workout, _base_analytics(workout, ctx, with_intervals=False), ctx)
        return analytics.model_copy(update=_swim_pace_and_sets(workout, analytics))


def _swim_pace_and_sets(workout: Workout, analytics: WorkoutAnalytics) -> dict:
    """Pool geometry (parsed, else inferred), moving/elapsed paces and the set list."""
    is_pool = workout.sport == "swim_pool"
    pool_length_m, unit = workout.pool_length_m, workout.pool_unit
    if is_pool and unit is None:
        pool_length_m, unit = infer_pool(workout.distance_m, len(workout.lengths))
    elapsed_s = (analytics.elapsed_min or workout.duration_min) * 60
    moving_s = (analytics.moving_min or workout.duration_min) * 60
    corrupt = corrupt_length_reason(workout.lengths, workout.pauses, elapsed_s=elapsed_s, moving_s=moving_s)
    if corrupt is not None:
        return _corrupt_swim_update(workout, elapsed_s, unit if is_pool else None, pool_length_m)
    update: dict = swim_pace_block(
        moving_s=moving_s, elapsed_s=elapsed_s, distance_m=workout.distance_m, pool_unit=unit if is_pool else None
    )
    sets: list = []
    note = None
    if is_pool:
        if pool_length_m is None:  # unclassified pool: segment on the measured length, unit stays "m"
            pool_length_m = measured_pool_length(workout.distance_m, len(workout.lengths))
        update["pool_unit"] = unit
        update["pool_length_m"] = pool_length_m
        if pool_length_m and workout.lengths:
            sets, note = segment_swim(
                workout.lengths, workout.pauses, pool_length_m=pool_length_m, pool_unit=unit, elapsed_s=elapsed_s
            )
    if _paces_implausible(update, sets, unit):
        return {
            "pool_unit": update.get("pool_unit"),
            "pool_length_m": update.get("pool_length_m"),
            "rest_total_s": update.get("rest_total_s"),
            "data_quality_note": "Pool length or turn count looks wrong — paces hidden.",
        }
    if pace_is_too_slow(update.get("moving_pace_s_per_100m")):
        return _corrupt_swim_update(workout, elapsed_s, unit if is_pool else None, pool_length_m)
    update["swim_sets"] = sets
    update["segmentation_note"] = note
    return update


def _corrupt_swim_update(workout: Workout, elapsed_s: float, unit: str | None, pool_length_m: float | None) -> dict:
    """Corrupt watch data: hide paces/sets/rest and fall back to a sane moving time (never > elapsed)."""
    valid = [p for p in workout.pauses if p.start_offset_s <= elapsed_s and p.duration_s <= elapsed_s]
    moving_s = elapsed_s - merged_pause_s(valid) if valid else workout.duration_min * 60
    return {
        "moving_min": min(max(moving_s, 0.0), elapsed_s) / 60.0,
        "pool_unit": unit,
        "pool_length_m": pool_length_m,
        "swim_sets": [],
        "segmentation_note": None,
        "rest_total_s": None,
        "moving_pace_s_per_100m": None,
        "elapsed_pace_s_per_100m": None,
        "moving_pace_s_per_100_unit": None,
        "elapsed_pace_s_per_100_unit": None,
        "split_label": None,
        "first_half_pace_s_per_100m": None,
        "second_half_pace_s_per_100m": None,
        "swolf_first_quarter": None,
        "swolf_last_quarter": None,
        "swolf_degradation_pct": None,
        "data_quality_note": "Length data from the watch is corrupt — paces and sets hidden.",
    }


def _paces_implausible(paces: dict, sets: list, unit: str | None) -> bool:
    """A pace faster than MIN_PLAUSIBLE_PACE_S_PER_100M overall or in any rep."""
    overall = paces.get("moving_pace_s_per_100m")
    if overall is not None and overall < MIN_PLAUSIBLE_PACE_S_PER_100M:
        return True
    return bool(unit) and any(pace_is_implausible(r.pace_s_per_100, unit) for s in sets for r in s.reps)


class BikeAnalyzer(_CoachViewMixin):
    """Rides: base analytics + interval analysis + power curve + bests; the interval layer
    follows `ctx.kind` (see the module docstring). Coach view: `bike_coach_view`."""

    fields = BIKE_FIELDS
    reads_stream = True
    detailed = True
    structured_is_key = True

    def _shape(self, out: dict, analytics: WorkoutAnalytics, section_notes: Mapping[str, str] | None = None) -> dict:
        return shape_ride_view(out, analytics, dict(section_notes or {}))

    def analyze(self, workout: Workout, ctx: AnalysisContext) -> WorkoutAnalytics:
        analytics = self._analyze_by_kind(workout, ctx)
        # ONE lap set (`canonical_laps`) feeds every lap-based read below and the race lap table.
        # Course sectors / race efficiency compare repeated laps of a course: a race or an
        # unstructured ride. A structured workout's laps are its reps: they pass through as the raw
        # device laps (never stored as canonical, never comparable). Device dynamics are descriptive,
        # so every kind gets them.
        course = self._compares_course_laps(ctx)
        laps = build_canonical_laps(
            workout.laps,
            ctx.series,
            race_start_s=self._race_start_s(analytics, ctx) if ctx.kind == "race" else None,
            course=course,
        )
        found = {
            "laps": (laps or None) if course else None,
            "mtb_dynamics": build_mtb_dynamics(workout, ctx.series, laps),
            "course_sectors": build_course_sectors(laps, ctx.series, ctx.section_splits) if course else None,
            "race_efficiency": build_race_efficiency(laps, ctx.series) if course else None,
        }
        analytics = analytics.model_copy(update={k: v for k, v in found.items() if v is not None})
        if ctx.kind == "race" and analytics.power_curve:
            curve = prior_race_curve(workout, ctx.prior_races, ctx.plan_range, ctx.history_start)
            analytics = analytics.model_copy(update={"prior_race_curve": curve})
        analytics = self._with_race_view(workout, analytics, laps, ctx)
        return self._with_race_laps(analytics, laps, ctx)

    def _with_race_view(self, workout: Workout, analytics: WorkoutAnalytics, laps: Sequence, ctx: AnalysisContext) -> WorkoutAnalytics:
        """The race window, the first 40 s and a sprint to the line: only for a race with a start."""
        start = self._race_start_s(analytics, ctx) if ctx.kind == "race" else None
        if start is None or not ctx.series:
            return analytics
        end = finish_s(laps) or ctx.series["t_s"][-1] + 1
        overview = build_race_overview(ctx.series, start, end)
        window_curve = race_window_curve(ctx.series, start, end)
        update = {
            "race_power_curve": _annotated_curve(workout, window_curve, ctx) if window_curve else None,
            "race_overview": overview,
            "race_start": build_race_start_trace(ctx.series, start, ctx.previous_race_start),
            "finish_sprint": build_finish_sprint(ctx.series, end, overview.np_w) if overview and laps and finish_s(laps) else None,
        }
        return analytics.model_copy(update=update)

    @staticmethod
    def _with_race_laps(analytics: WorkoutAnalytics, laps: Sequence, ctx: AnalysisContext) -> WorkoutAnalytics:
        """A race's lap table (`intervals.race_laps`) is the canonical laps."""
        if ctx.kind != "race" or analytics.intervals is None or not laps:
            return analytics
        table = [RaceLap(n=l.n, duration_s=round(l.duration_s, 1), avg_w=l.avg_power_w, avg_hr=l.avg_hr) for l in laps]
        return analytics.model_copy(update={"intervals": analytics.intervals.model_copy(update={"race_laps": table})})

    def _analyze_by_kind(self, workout: Workout, ctx: AnalysisContext) -> WorkoutAnalytics:
        if ctx.kind in UNSCORED_KINDS:
            return annotate_power_curve_bests(workout, _base_analytics(workout, ctx, with_intervals=False), ctx)
        athlete, session = ctx.athlete, ctx.session
        analytics = _base_analytics(
            workout,
            ctx,
            interval_target_w=ctx.target_w,
            # a coach-supplied target replaces the prescription (reanalyze_workout)
            prescribed_structure=session.structured if session and ctx.target_w is None else None,
            planned_zone=_planned_zone(session),
            home_elevation_m=athlete.home_elevation_m if athlete else None,
            ftp_watts=athlete.ftp_watts if athlete else None,
            lthr_bpm=athlete.lthr_bpm if athlete else None,
            race=ctx.kind == "race",
            race_start_s=ctx.race_start_s,
            session_text=_session_text(session),
        )
        analytics = annotate_power_curve_bests(workout, analytics, ctx)
        if not self._reads_as_free_ride(ctx):
            return analytics
        read = read_free_ride(
            workout=workout,
            analytics=analytics,
            series=ctx.series,
            ftp_watts=athlete.ftp_watts if athlete else None,
            lthr_bpm=athlete.lthr_bpm if athlete else None,
            intent_zone=_planned_zone(session),
            neighbors=[s for s in ctx.neighbors if is_key_session(s)],
            prior_workouts=ctx.prior_workouts,
        )
        return analytics.model_copy(update={"free_ride": read})

    def needs_neighbors(self, kind: SessionKind) -> bool:
        return kind in FREE_READ_KINDS

    @staticmethod
    def _race_start_s(analytics: WorkoutAnalytics, ctx: AnalysisContext) -> float | None:
        """Where the race began on the activity clock: the detected / set start the race read found
        (races only), else the athlete's own override."""
        found = analytics.intervals.race_start if analytics.intervals and ctx.kind == "race" else None
        return found.start_s if found else ctx.race_start_s

    @staticmethod
    def _compares_course_laps(ctx: AnalysisContext) -> bool:
        """Races, pre-race openers (a lap-per-circuit pre-ride) and unstructured rides repeat a
        course; a structured workout's laps are its reps."""
        return ctx.kind in COURSE_LAP_KINDS or BikeAnalyzer._reads_as_free_ride(ctx)

    @staticmethod
    def _reads_as_free_ride(ctx: AnalysisContext) -> bool:
        """A free ride, or a "workout" ride whose session prescribes no structure (nothing to
        score the reps against, so the free-ride read is the useful one)."""
        if ctx.kind == "free_ride":
            return True
        return ctx.kind == "workout" and (ctx.session is None or ctx.session.structured is None)


class XcSkiAnalyzer(_CoachViewMixin):
    """Cross-country ski: the base numbers plus climb / flat / descent splits (`ski_terrain`). No
    interval/verdict layer. Whole-session cardiac drift is withheld: on a ski it mostly reflects the
    terrain order and the warm-up (the per-terrain half-to-half efficiency is the read instead)."""

    fields = SKI_FIELDS
    reads_stream = True

    def analyze(self, workout: Workout, ctx: AnalysisContext) -> WorkoutAnalytics:
        analytics = _base_analytics(workout, ctx, with_intervals=False)
        return analytics.model_copy(
            update={"cardiac_drift_pct": None, "ski": build_ski_terrain(ctx.series, workout.pauses)}
        )


_SWIM = SwimAnalyzer()
ANALYZERS: dict[str, WorkoutAnalyzer] = {"bike": BikeAnalyzer(), "swim_pool": _SWIM, "swim_ow": _SWIM, "xc_ski": XcSkiAnalyzer()}
DEFAULT_ANALYZER: WorkoutAnalyzer = DefaultAnalyzer()


def analyzer_for(sport: str) -> WorkoutAnalyzer:
    return ANALYZERS.get(sport, DEFAULT_ANALYZER)


KEY_ZONES: frozenset[str] = frozenset({"Z4", "Z5"})  # a planned workout this hard is "key"


def is_key_session(session: Session) -> bool:
    """A session hurt by fatigue the day before/after: a race, or a planned workout in Z4/Z5, or a
    structured one of a sport whose analyzer says structured work is key (endurance sports;
    strength/recovery never, however structured)."""
    if session.effective_kind == "race":
        return True
    if session.effective_kind != "workout":
        return False
    if (session.intensity or {}).get("zone") in KEY_ZONES:
        return True
    return session.structured is not None and analyzer_for(session.sport).structured_is_key


def has_detailed_analyzer(sport: str) -> bool:
    return analyzer_for(sport).detailed


def reads_stream(sport: str) -> bool:
    return analyzer_for(sport).reads_stream


def analytics_for_coach(analytics: WorkoutAnalytics | None, sport: str, section_notes: Mapping[str, str] | None = None) -> dict | None:
    """`WorkoutAnalytics` as the JSON dict the coach reads on per-workout detail surfaces (never
    the always-loaded context): the sport's analyzer decides which fields and in what order."""
    return analyzer_for(sport).coach_view(analytics, section_notes)


def analyze_workout(workout: Workout, ctx: AnalysisContext) -> WorkoutAnalytics:
    """Target of `Workout.analyze`."""
    return analyzer_for(workout.sport).analyze(workout, ctx)


# --- kind derivation ----------------------------------------------------------------------


def _event_sport(workout_sport: str) -> str | None:
    if workout_sport.startswith("swim"):
        return "swim"
    return workout_sport if workout_sport == "bike" else None


def derive_workout_kind(workout: Workout, session: Session | None, events: Sequence[Event]) -> SessionKind:
    """The matched session's explicit kind; else an athlete event on that date in the workout's
    sport -> race (this also rescues a not-yet-backfilled untagged session); else the session's
    default ("workout"), or free_ride with no session. (`kind_override` is applied by the caller, see
    `Workout.effective_kind`.)"""
    if session is not None and session.kind is not None:
        return session.kind
    sport = _event_sport(workout.sport)
    if sport is not None:
        same_sport = [e for e in events if e.primary_sport == sport]
        # any member race date (of a group or not) is a race day; a rest day in a span is not
        if any(e.event_date == workout.date for e in same_sport):
            return "race"
    return session.effective_kind if session is not None else "free_ride"


def _neighbor_sessions(
    store: "StoreInterface", slug: str, workout: Workout, session: Session | None
) -> tuple[Session, ...]:
    """Key sessions (any sport) planned the day before / after the workout (best-effort, like
    every lookup)."""
    found: dict[str, Session] = {}
    for day in (workout.date - timedelta(days=1), workout.date + timedelta(days=1)):
        year, week, _ = day.isocalendar()
        try:
            plan = store.load_week(slug, f"{year}-W{week:02d}")
        except Exception as exc:  # noqa: BLE001 - the cost note reads fine without neighbours
            _warn("neighbor sessions", slug, exc)
            continue
        for s in (plan.sessions if plan else []):
            if s.date == day and (session is None or s.id != session.id) and is_key_session(s):
                found[str(s.id)] = s
    return tuple(found.values())


PREVIOUS_RACE_LOOKBACK_DAYS = 400  # Coach judgment: a race start is compared with the last race of the same kind within a season or so


def _race_history(store: "StoreInterface", slug: str, workout: Workout, kind: SessionKind) -> list[Workout]:
    """The athlete's workouts of the last ~year, for a race's comparisons (one lookup, shared by the
    previous-race start and the prior-race average; best-effort like every lookup)."""
    if kind != "race":
        return []
    try:
        return store.list_workouts(slug, since=workout.date - timedelta(days=PREVIOUS_RACE_LOOKBACK_DAYS))
    except Exception as exc:  # noqa: BLE001 - a race reads fine without comparisons
        _warn("race history", slug, exc)
        return []


def _plan_range(store: "StoreInterface", slug: str, kind: SessionKind) -> tuple[date, date] | None:
    """First and last date of the macro plan's blocks (races only)."""
    if kind != "race":
        return None
    try:
        macro = store.load_macro(slug)
    except Exception as exc:  # noqa: BLE001 - no plan reads as "no races on this plan"
        _warn("macro plan", slug, exc)
        return None
    if macro is None or not macro.blocks:
        return None
    return min(b.start_date for b in macro.blocks), max(b.end_date for b in macro.blocks)


def build_analysis_context(
    store: "StoreInterface",
    slug: str,
    workout: Workout,
    *,
    session: Session | None = None,
    series: dict | None = None,
    target_w: float | None = None,
    elapsed_min: float | None = None,
) -> AnalysisContext:
    """Load the athlete, events and prior workouts from `store` and derive the kind. Stamps the
    derived kind on `workout.kind` (the override, if any, still wins in the returned context).
    Every lookup is best-effort: a failure leaves that piece out rather than blocking analytics.
    """
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001 - analytics must still compute without thresholds
        _warn("athlete", slug, exc)
        athlete = None
    try:
        events = store.load_events(slug)
    except Exception as exc:  # noqa: BLE001 - a missing event list reads as "not a race"
        _warn("events", slug, exc)
        events = []
    prior: tuple[Workout, ...] = ()
    if series and series.get("power_w"):  # only a power stream has a curve to compare
        try:
            since = workout.date - timedelta(days=max(BEST_WINDOWS_DAYS))
            prior = tuple(w for w in store.list_workouts(slug, since=since) if w.id != workout.id)
        except Exception as exc:  # noqa: BLE001 - the curve is still valid without the comparison
            _warn("prior_workouts", slug, exc)
    workout.kind = derive_workout_kind(workout, session, events)
    kind = workout.effective_kind or workout.kind
    history = _race_history(store, slug, workout, kind)
    try:
        previous_race_start = pick_previous_race_start(history, workout) if history else None
    except Exception as exc:  # noqa: BLE001 - the start reads fine without a comparison
        _warn("previous race start", slug, exc)
        previous_race_start = None
    return AnalysisContext(
        athlete=athlete,
        session=session,
        kind=kind,
        series=series,
        target_w=target_w,
        elapsed_min=elapsed_min,
        prior_workouts=prior,
        race_start_s=workout.race_start_s,
        section_splits=dict(workout.section_splits),
        previous_race_start=previous_race_start,
        prior_races=tuple(history),
        plan_range=_plan_range(store, slug, kind),
        history_start=min((w.date for w in history), default=None),
        neighbors=_neighbor_sessions(store, slug, workout, session) if analyzer_for(workout.sport).needs_neighbors(kind) else (),
    )
