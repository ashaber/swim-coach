"""Goal feasibility checker (IDEA 010 Phase 2b). Pure and deterministic -- no I/O.

Two independent layers judge a numeric `Goal`, per library/51-goal-feasibility-trainability.md
(every constant below cites that card):

1. SPORT CEILING (human limit, age- and sex-adjusted). A target at or beyond the age-adjusted
   ceiling is `beyond_ceiling` and REFUSED -- a hard rail Andrew asked for, enforced in
   `goals.add_goal`/`revise_goal` -- unless the athlete's own best is already within 3% of that
   ceiling.
2. PERSONAL PROGRESSION: the gain required from the athlete's baseline vs allowances by training
   age, age, runway and rebuild status -> realistic / stretch / unlikely.

Times and paces are converted to SPEED before any gain math (a 5% speed gain is ~4.8% less time).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from swim_coach.models import Athlete, FeasibilityAck, FeasibilityBand, Goal, ThresholdRecord, Workout

LIBRARY_REF = "library/51-goal-feasibility-trainability.md"
DEFAULT_WEEKS = 52  # no target_date: a one-year runway (the card's acceptance-anchor runway)

# --- Constants, all library/51 "Band thresholds for the checker" / "Engine constants" unless
# marked otherwise.
# Trainability table (annual gain fraction by training age): library/51 "Engine constants".
TRAINING_AGE_ALLOWANCES: dict[str, tuple[float, float]] = {
    "untrained": (0.15, 0.30),
    "recreational": (0.08, 0.15),
    "trained": (0.05, 0.10),
    "elite": (0.015, 0.03),
}
RECREATIONAL_MIN_YEARS = 1.0  # library/51 table: untrained = under 1 yr structured
TRAINED_MIN_YEARS = 3.0  # library/51 table: trained = 3+ yr
ELITE_CEILING_FRACTION = 0.85  # library/51: "within ~15% of ceiling" / "exceeds 85% of the ceiling"
OWN_BEST_CEILING_EXCEPTION = 0.03  # library/51: refusal waived if own history within 3% of ceiling
NO_HISTORY_ELITE_TARGET_MARGIN = 0.15  # library/51: no history -> never "realistic" within 15% of record
REBUILD_MULTIPLIER = 1.5  # library/51 (Mujika & Padilla direction; "the 1.5 is a guess")
RUNWAY_EXPONENT = 0.8  # library/51: runway_factor = (weeks/52)^0.8
BASELINE_WINDOW_DAYS = 365  # library/51: "current-season best" -> best in the last 12 months
# library/51 "Age adjustment of ceilings" (Coach judgment, Tanaka & Seals 2008 / Donato 2003).
AGE_FACTOR_FLAT_UNTIL = 35
AGE_FACTOR_SLOPE_35_60 = 0.007
AGE_FACTOR_AT_60 = 0.825
AGE_FACTOR_SLOPE_60_70 = 0.012
AGE_FACTOR_AT_70 = 0.705
AGE_FACTOR_SLOPE_70_PLUS = 0.02
# Picked by this module, NOT specified by library/51: a past/zero runway is floored at one week.
MIN_WEEKS = 1.0

Kind = Literal["power_w", "wkg", "time_s", "pace_s_per_100m"]


class _Spec(BaseModel):
    sport: Literal["bike", "run", "swim"]
    kind: Kind
    men: float  # ceiling record (seconds, s/100m, W/kg) -- library/51 ceiling table
    women: float


# Records as read 2026-12-05, library/51 "Sport ceilings". Swim CSS ceiling = 1500 m free record
# pace (picked here, not in the card: CSS is ~ 1500 m race pace).
_SPECS: dict[str, _Spec] = {
    "ftp_watts": _Spec(sport="bike", kind="power_w", men=6.5, women=5.7),  # W/kg, Coach judgment in card
    "wkg": _Spec(sport="bike", kind="wkg", men=6.5, women=5.7),
    "marathon_time_s": _Spec(sport="run", kind="time_s", men=7170.0, women=7796.0),  # 1:59:30 / 2:09:56
    "half_marathon_time_s": _Spec(sport="run", kind="time_s", men=3411.0, women=3772.0),  # 56:51 / 1:02:52
    "10k_time_s": _Spec(sport="run", kind="time_s", men=1591.0, women=1726.0),  # 26:31 / 28:46
    "5k_time_s": _Spec(sport="run", kind="time_s", men=755.36, women=838.06),  # 12:35.36 / 13:58.06
    "mile_time_s": _Spec(sport="run", kind="time_s", men=222.66, women=247.64),  # 3:42.66 / 4:07.64
    "swim_1500_time_s": _Spec(sport="swim", kind="time_s", men=866.79, women=920.48),  # 14:26.79 / 15:20.48
    "swim_400_time_s": _Spec(sport="swim", kind="time_s", men=219.96, women=234.18),  # 3:39.96 / 3:54.18
    "css_pace_s_per_100m": _Spec(sport="swim", kind="pace_s_per_100m", men=866.79 / 15, women=920.48 / 15),
}
SUPPORTED_METRICS: tuple[str, ...] = tuple(_SPECS)


class HistoryPoint(BaseModel):
    """One dated reading of a metric (an FTP/CSS threshold record or a logged race result)."""

    metric: str
    value: float
    on: date


class FeasibilityHistory(BaseModel):
    """What the checker may know about the athlete's past, assembled by the caller (no I/O here).
    `first_logged` maps "bike"/"swim"/"run" to the date of the earliest logged session."""

    points: list[HistoryPoint] = Field(default_factory=list)
    first_logged: dict[str, date] = Field(default_factory=dict)


class FeasibilityResult(BaseModel):
    metric: str
    target_value: float | None = None
    band: FeasibilityBand | None = None  # None = no model for this metric / open goal
    required_gain: float | None = None  # fraction, in speed/value terms
    realistic_allowance: float | None = None
    stretch_allowance: float | None = None
    ceiling_value: float | None = None  # age-adjusted, in the metric's own units
    ceiling_basis: str | None = None
    baseline_value: float | None = None
    baseline_basis: Literal["season_best", "current", "none"] = "none"
    training_age_class: str | None = None
    training_age_basis: str | None = None
    rebuild: bool = False
    weeks: float | None = None
    refused: bool = False
    needs_ack: bool = False
    evidence: list[str] = Field(default_factory=list)
    library: str = LIBRARY_REF


def age_years(dob: date | None, today: date) -> float | None:
    return None if dob is None else (today - dob).days / 365.25


def age_factor(age: float | None) -> float:
    """Performance retained vs age 35 -- library/51 "Age adjustment of ceilings"."""
    if age is None or age <= AGE_FACTOR_FLAT_UNTIL:
        return 1.0
    if age <= 60:
        return 1 - AGE_FACTOR_SLOPE_35_60 * (age - AGE_FACTOR_FLAT_UNTIL)
    if age <= 70:
        return AGE_FACTOR_AT_60 - AGE_FACTOR_SLOPE_60_70 * (age - 60)
    return AGE_FACTOR_AT_70 - AGE_FACTOR_SLOPE_70_PLUS * (age - 70)


def age_gain_factor(age: float | None) -> float:
    """library/51 band thresholds: 1.0 under 50, 0.9 for 50-59, 0.75 for 60+."""
    if age is None or age < 50:
        return 1.0
    return 0.9 if age < 60 else 0.75


def _lower_is_better(spec: _Spec) -> bool:
    return spec.kind in ("time_s", "pace_s_per_100m")


def _speed(value: float, spec: _Spec) -> float:
    return 1.0 / value if _lower_is_better(spec) else value


def _from_speed(speed: float, spec: _Spec) -> float:
    return 1.0 / speed if _lower_is_better(spec) else speed


def _best(values: list[float], spec: _Spec) -> float:
    return _from_speed(max(_speed(v, spec) for v in values), spec)


def _points_for(metric: str, athlete: Athlete, history: FeasibilityHistory | None) -> list[HistoryPoint]:
    """History points in the goal metric's units. FTP history feeds `wkg` via body weight."""
    pts = list(history.points) if history else []
    out = [p for p in pts if p.metric == metric]
    if metric == "wkg" and athlete.weight_kg:
        out += [HistoryPoint(metric="wkg", value=p.value / athlete.weight_kg, on=p.on)
                for p in pts if p.metric == "ftp_watts"]
    return out


def _current_value(metric: str, athlete: Athlete) -> float | None:
    if metric == "ftp_watts":
        return athlete.ftp_watts
    if metric == "wkg":
        return athlete.ftp_watts / athlete.weight_kg if athlete.ftp_watts and athlete.weight_kg else None
    if metric == "css_pace_s_per_100m":
        return athlete.css_pace_s_per_100m
    return None


def _training_age(spec: _Spec, pts: list[HistoryPoint], history: FeasibilityHistory | None,
                  today: date) -> tuple[float | None, str]:
    starts = [p.on for p in pts]
    if history and spec.sport in history.first_logged:
        starts.append(history.first_logged[spec.sport])
    if not starts:
        return None, "no logged history in this sport"
    years = (today - min(starts)).days / 365.25
    return years, f"{years:.1f} yr of logged history (earliest {min(starts).isoformat()})"


def _unmodelled(metric: str, target: float | None, why: str) -> FeasibilityResult:
    return FeasibilityResult(metric=metric, target_value=target, evidence=[why])


def _ceiling(spec: _Spec, record: float, a_factor: float, athlete: Athlete, ev: list[str]) -> float | None:
    if spec.kind == "power_w":
        if athlete.weight_kg:
            return record * a_factor * athlete.weight_kg
        ev.append("no weight on file: W/kg ceiling cannot be converted to watts, ceiling layer skipped")
        return None
    if spec.kind == "wkg":
        return record * a_factor
    return record / a_factor


def goal_feasibility(
    goal: Goal, athlete: Athlete, today: date, history: FeasibilityHistory | None = None
) -> FeasibilityResult:
    """Band `goal` realistic / stretch / unlikely / beyond_ceiling per library/51. An open goal or
    an unsupported metric returns `band=None` with an evidence line (never raises)."""
    metric, target = goal.metric, goal.target_value
    if metric is None or target is None:
        return _unmodelled(metric or "", target, "open goal: no metric/target to check")
    spec = _SPECS.get(metric)
    if spec is None:
        return _unmodelled(metric, target, f"no feasibility model for metric {metric}")
    ev: list[str] = []
    res = FeasibilityResult(metric=metric, target_value=target, evidence=ev)

    age = age_years(athlete.dob, today)
    if age is None:
        ev.append("no date of birth on file: no age adjustment applied")
    a_factor = age_factor(age)
    if athlete.sex == "female":
        record, sex_note = spec.women, "women's"
    else:
        record, sex_note = spec.men, "men's"
        if athlete.sex != "male":
            ev.append("sex not recorded: men's ceiling used (conservative-for-refusal)")
    weeks = max((goal.target_date - today).days / 7 if goal.target_date else float(DEFAULT_WEEKS), MIN_WEEKS)
    res.weeks = round(weeks, 1)

    ceiling = _ceiling(spec, record, a_factor, athlete, ev)
    res.ceiling_value = None if ceiling is None else round(ceiling, 2)
    res.ceiling_basis = f"{sex_note} ceiling {record:g} x age factor {a_factor:.3f} ({LIBRARY_REF})"

    # ---- baseline from real data
    pts = _points_for(metric, athlete, history)
    window_start = today - timedelta(days=BASELINE_WINDOW_DAYS)
    recent = [p.value for p in pts if p.on >= window_start]
    cur = _current_value(metric, athlete)
    baseline: float | None
    if recent:
        baseline, res.baseline_basis = _best(recent, spec), "season_best"
    elif cur is not None:
        baseline, res.baseline_basis = cur, "current"
    else:
        baseline = None
    res.baseline_value = baseline
    all_vals = [p.value for p in pts] + ([cur] if cur is not None else [])
    alltime = _best(all_vals, spec) if all_vals else None

    t_speed = _speed(target, spec)
    c_speed = None if ceiling is None else _speed(ceiling, spec)

    # ---- layer 1: sport ceiling
    if c_speed is not None and t_speed >= c_speed:
        if alltime is not None and _speed(alltime, spec) >= c_speed * (1 - OWN_BEST_CEILING_EXCEPTION):
            ev.append(f"target at/beyond the age-adjusted ceiling but own best {alltime:g} is within "
                      f"{OWN_BEST_CEILING_EXCEPTION:.0%} of it: ceiling refusal waived")
        else:
            res.band, res.refused = "beyond_ceiling", True
            ev.append(f"target {target:g} is at or beyond the age-adjusted human ceiling {ceiling:.2f}")
            return res

    # ---- layer 2: personal progression
    years, basis = _training_age(spec, pts, history, today)
    res.training_age_basis = basis
    elite = baseline is not None and c_speed is not None and _speed(baseline, spec) >= c_speed * ELITE_CEILING_FRACTION
    if elite:
        cls = "elite"
    elif years is None or years < RECREATIONAL_MIN_YEARS:
        cls = "untrained"
    elif years < TRAINED_MIN_YEARS:
        cls = "recreational"
    else:
        cls = "trained"
    res.training_age_class = cls
    near_record = c_speed is not None and t_speed >= c_speed * (1 - NO_HISTORY_ELITE_TARGET_MARGIN)

    if baseline is None:
        res.band = "unlikely" if near_record else "stretch"
        ev.append("no baseline value on file: gain cannot be computed; "
                  + ("target is within 15% of the age-adjusted record" if near_record
                     else "banded stretch by default, confirm a current value"))
        res.needs_ack = res.band == "unlikely"
        return res

    b_speed = _speed(baseline, spec)
    res.required_gain = round(t_speed / b_speed - 1, 4)
    res.rebuild = alltime is not None and t_speed <= _speed(alltime, spec) and _speed(alltime, spec) > b_speed * 1.0001
    realistic_r, stretch_r = TRAINING_AGE_ALLOWANCES[cls]
    scale = (age_gain_factor(age) * (weeks / DEFAULT_WEEKS) ** RUNWAY_EXPONENT
             * (REBUILD_MULTIPLIER if res.rebuild else 1.0))
    res.realistic_allowance, res.stretch_allowance = round(realistic_r * scale, 4), round(stretch_r * scale, 4)
    if res.required_gain <= res.realistic_allowance:
        res.band = "realistic"
    elif res.required_gain <= res.stretch_allowance:
        res.band = "stretch"
    else:
        res.band = "unlikely"
    if years is None and res.band == "realistic" and near_record:
        res.band = "stretch"
        ev.append("no logged history and target within 15% of the age-adjusted record: never 'realistic'")
    res.needs_ack = res.band == "unlikely"
    ev.append(f"{res.required_gain:+.1%} needed from {baseline:g} ({res.baseline_basis}) in {weeks:.0f} wk; "
              f"{cls} allowance realistic {res.realistic_allowance:.1%} / stretch {res.stretch_allowance:.1%}"
              + (" (rebuild x1.5)" if res.rebuild else ""))
    return res


def acknowledge(
    goal: Goal, result: FeasibilityResult, role: Literal["athlete", "coach"], words: str,
    today: date, who: str | None = None,
) -> FeasibilityAck:
    """Build the `FeasibilityAck` for an "unlikely" goal (role athlete, or the human coach
    acknowledging on the athlete's behalf, recorded as theirs). `who` is the person's slug."""
    if result.band != "unlikely":
        raise ValueError(f"only an 'unlikely' band is acknowledged, got {result.band!r}")
    summary = "; ".join(result.evidence) or f"{result.metric} target {result.target_value:g} banded unlikely"
    return FeasibilityAck(role=role, id=who, acknowledged_on=today, band="unlikely", summary=summary, words=words)


def history_from_records(thresholds: list[ThresholdRecord], workouts: list[Workout]) -> FeasibilityHistory:
    """Assemble a `FeasibilityHistory` from stored threshold records and workouts."""
    points = [HistoryPoint(metric=t.metric, value=t.value, on=t.measured_at)
              for t in thresholds if t.metric in ("ftp_watts", "css_pace_s_per_100m")]
    first: dict[str, date] = {}
    group = {"bike": "bike", "swim_pool": "swim", "swim_ow": "swim"}
    for w in workouts:
        g = group.get(w.sport)
        if g and (g not in first or w.date < first[g]):
            first[g] = w.date
    return FeasibilityHistory(points=points, first_logged=first)
