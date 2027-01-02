"""Deterministic red-team review of a coach-AUTHORED plan.

Architecture (engine/plan-check-red-team, approved plan
`~/.claude/plans/just-exploring-a-design-cheeky-pretzel.md`): the LLM coach
authors macro/week plans directly (`MacroPlan.weeks`, real `Session`s); this
module computes and RED-TEAMS them with advisory findings. **It never
rejects or clamps a plan** -- `check_macro`/`check_week` always return a
`PlanCheckReport`, never raise, no matter how bad the input plan is. Findings
are bounded by research-based limits where evidence exists, and honestly
labelled `Coach judgment` / `PROVISIONAL` where it doesn't (several
constants below are explicitly placeholder values pending PR 3's dedicated
limits research -- see each constant's own comment).

Mirrors the shape of `ai-coach/.claude/agents/red-team.md`'s adversarial
review (VERDICT + ranked, capped objections: severity / evidence /
consequence / fix) -- deterministic engine code here instead of an LLM
subagent, per the approved plan's token-economics section.

Every named constant cites its `library/` file, per this project's own
"every engine constant must cite its library/ file" standing rule
(CLAUDE.md). Two already-cited files (`library/03-periodization.md`,
`library/24-cycling-periodization-intervals.md`) are already at or near the
2,500-word test cap (`tests/unit/test_library_discipline.py`'s Rule 5) --
this module cites them by REFERENCE for constants whose underlying
convention already lives there (CTL/ATL/TSB Banister model, ramp-rate
convention), without adding new prose to either file. `library/31-multi-
race-season-periodization.md` gets a genuinely NEW section (verified
short-event taper evidence -- Neary 2003, Houmard 1991, Rønnestad 2010 --
see that file's own new section for the citations).

**PR 3 update (engine/plan-check-red-team, 2026-09-27):** `library/36-
plan-authoring-limits.md` now grounds the constants PR 1 left labelled
PROVISIONAL, replacing that placeholder status with an honest verdict --
several stay `Coach judgment` because no evidence exists (masters ramp/
recovery cadence, time-feasibility margin), one changes on real evidence
(`MASTERS_ANNUAL_DECLINE_FRACTION`, Rogers 1990), and one is confirmed
already correct as-is (`GENERAL_TAPER_CUT_FRACTION_MIN/MAX`, Bosquet 2007).
Per the dossier's own orchestrator correction: `Hellard et al. (2013)`
studied a PREDEFINED overload/taper window and does not establish a
3-week taper as optimal, so `TAPER_WEEKS_LONG` (`plan.py`, the retired
scaffold's own constant) is NOT changed on that basis -- taper length is
now the coach's own per-event choice (`author_macro_plan`), this module's
taper constants only check the resulting plan's load reduction against
the evidence band, never pick a length for the coach.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from swim_coach.adapt import SINGLE_SESSION_STEP_CAP
from swim_coach.event_groups import planning_targets
from swim_coach.feasibility import FeasibilityHistory, goal_feasibility
from swim_coach.load_ramp import (
    NOT_TRAINING_KINDS,
    RIDE_SPORTS,
    RampContext,
    RampFlag,
    not_checked_flag,
    season_ramp_flag,
    week_ramp_flags,
)
from swim_coach.load import CTL_TIME_CONSTANT_DAYS, ATL_TIME_CONSTANT_DAYS, session_target_load_au
from swim_coach.models import (
    Athlete,
    Event,
    Goal,
    MacroPlan,
    MacroWeek,
    PlanCheckFinding,
    Session,
    WeekPlan,
)
from swim_coach.models import WorkoutRepeat, WorkoutStep, WorkoutStructure
from swim_coach.plan import WEEKLY_VOLUME_RAMP_CAP, evaluate_week_realism
from swim_coach.progression_check import ProgressionInputs, check_week_progression
from swim_coach.stimulus import intensity_is_hard, walk_leaves, zone_rank
from swim_coach.taper_search import RACE_DAY_TSB_BAND

Verdict = Literal["sound", "sound-with-caveats", "fragile", "not-feasible"]
Severity = Literal["high", "medium", "low"]


@dataclass(frozen=True)
class PlanCheckReport:
    """Computed/response shape only -- NOT persisted (same "no
    schema_version" convention `WorkoutQuality`/`PlanCheckFinding` in
    models.py already use for this codebase's other computed shapes; a
    dataclass rather than a pydantic BaseModel since nothing here is ever
    round-tripped through YAML/DB). `findings` is already ranked
    (highest-consequence first) and capped at `MAX_FINDINGS` -- callers
    never need to re-sort or re-truncate.

    `MacroPlan.red_team` (models.py) is the PERSISTED counterpart: once a
    coach reviews a report, PR 2's confirm flow copies each finding here
    into a `MacroRedTeamRecord`, adding the coach's own `fix`/`keep_as_is`
    decision (engine/red-team-taper-gate: not `accept`/`decline`, which
    caused a real bad outcome -- see that model's own docstring) -- this
    report itself is never written to disk.
    """

    verdict: Verdict
    findings: list[PlanCheckFinding] = field(default_factory=list)

    def to_dict(self) -> dict:
        """JSON-friendly shape for `cli.py`'s `check-macro`/`check-week`
        commands (every CLI command prints exactly one JSON object -- see
        that module's own docstring)."""
        return {
            "verdict": self.verdict,
            "findings": [
                {
                    "id": f.id,
                    "severity": f.severity,
                    "evidence": f.evidence,
                    "consequence": f.consequence,
                    "fix": f.fix,
                    "category": f.category,
                }
                for f in self.findings
            ],
        }


MAX_FINDINGS = 6
# Cap, per the approved plan and mirroring `ai-coach/.claude/agents/red-
# team.md`'s own "cap it at six objections... the three that matter are
# getting burying" discipline. Coach judgment -- a review-quality rule, not
# a physiology citation.

_SEVERITY_ORDER: dict[Severity, int] = {"high": 0, "medium": 1, "low": 2}


# ============================================================================
# Constants -- one cited source per number. "PROVISIONAL"/"Coach judgment"
# marks a placeholder this project has no direct evidence for yet (PR 3's
# dedicated limits-research dossier is expected to replace several of these).
# ============================================================================

# --- CTL ramp rate (dossier-season-taper-2026-09-26.md Q4, reconfirmed by
# library/36-plan-authoring-limits.md's "Masters ramp and recovery-week
# cadence" section: convention only, no peer-reviewed evidence found for a
# ramp-RATE number at all, masters or otherwise; Friel/TrainingPeaks
# practitioner convention, "5-8 CTL points/week," individualized). Mirrors
# `ai-coach/.claude/agents/red-team.md`'s own framing verbatim ("+5 to +7
# per week sustained is a flag for most athletes, lower for masters
# athletes and anyone with an injury history"). Coach judgment -- NOT an
# [EVIDENCE] claim; library/36 explicitly declines to invent a masters-
# specific ramp-rate number where none exists, and keeps this as a
# ceiling, not a target. library/03-periodization.md (CTL/ATL/TSB section)
# + library/36-plan-authoring-limits.md.
CTL_RAMP_CAP_PER_WEEK = 7.0
CTL_RAMP_CAP_PER_WEEK_MASTERS_OR_INJURY = 5.0
MASTERS_AGE_THRESHOLD = 40
# The approved plan's own spec: "lower for masters age >=40 or injury
# history." Coach judgment -- no citation pins 40 specifically as the
# masters cutoff for CTL-ramp tolerance; 40 is this project's chosen
# threshold, consistent with common masters-category conventions
# (USMS/British Masters swimming and masters cycling both use 25-40+
# tiers). library/03-periodization.md.

# --- Recovery cadence (approved plan: "recovery cadence (3:1, or 2:1
# masters)"). Coach judgment -- library/36-plan-authoring-limits.md
# ("Masters ramp and recovery-week cadence") confirms no study tests 3:1
# vs. 2:1 cadence in a real masters cohort; the 2:1 shift is a defensible
# default given real, cited context (Hottenrott 2022's well-trained-
# masters recovery-kinetics finding; Burtscher 2022's volume-matters-more-
# than-age finding), not itself a cadence trial. library/03-
# periodization.md (macro-block-shape conventions) + library/36.
RECOVERY_CADENCE_WEEKS = 3
RECOVERY_CADENCE_WEEKS_MASTERS_OR_INJURY = 2

# --- Taper: judged by ACTUAL LOAD REDUCTION, never by phase-name text.
# `MacroWeek.phase` is free text the coach chooses ("Peak," "Sharpen 3,"
# "Unload," ...) -- a plan that never once writes the literal word "taper"
# can still taper correctly (see library/31-multi-race-season-
# periodization.md's new "Short-event taper and in-season maintenance"
# section, Neary et al. (2003), verified this dossier pass: a 7-day,
# ~50%-volume-cut taper, intensity held, significantly improved a ~25-30
# min time-trial effort).
SHORT_EVENT_MAX_HOURS = 1.5
# Coach judgment: threshold below which an event counts as "short" for
# taper purposes. Neary 2003 studied a ~25-30 min TT; 1.5h is a generous
# ceiling that still comfortably covers a cyclocross race (typically
# 40-60 min) with margin, not itself an evidence-pinned cutoff.

SHORT_EVENT_TAPER_CUT_FRACTION_MIN = 0.30
SHORT_EVENT_TAPER_CUT_FRACTION_MAX = 0.65
# [EVIDENCE: cycling] Neary, Bhambhani & McKenzie (2003) -- 30%/50%/80%
# volume-cut tapers were tested; only the 50% cut reached significance.
# MIN/MAX bracket a band around that single validated point, short of the
# two non-significant tested extremes -- Coach judgment banding, not
# itself a validated range (only 50% is directly evidence-backed).
# library/31-multi-race-season-periodization.md.

GENERAL_TAPER_CUT_FRACTION_MIN = 0.41
GENERAL_TAPER_CUT_FRACTION_MAX = 0.60
# [ADAPTED: general-endurance] Bosquet, Montpetit, Arvisais & Mujika
# (2007) meta-analysis (already cited in library/31 and
# library/03-periodization.md): the optimal full taper is a ~2-week
# exponential volume reduction of 41-60%. Reused here unchanged for any
# event NOT classified "short" (SHORT_EVENT_MAX_HOURS).
#
# PR 3 confirmation (library/36-plan-authoring-limits.md, "Swim taper
# length"): this band is CONFIRMED, not changed -- it was already the
# best-supported number in the dossier pass, and stays the load-based
# check band regardless of event/sport. Explicitly NOT tightened toward a
# "3-week taper" reading of `Hellard et al. (2013)` -- that paper studied
# a PREDEFINED overload/taper window, not a length comparison, so it
# cannot ground a 3-week optimum (dossier's own orchestrator correction).
# `TAPER_WEEKS_LONG`/`TAPER_WEEKLY_DECAY` (plan.py's retired scaffold
# constants) are correspondingly left unchanged here too -- taper LENGTH
# is the coach's own per-event choice (`author_macro_plan`); this module
# only checks the resulting volume cut against the band above, it never
# picks a length. library/36-plan-authoring-limits.md.

TAPER_BASELINE_LOOKBACK_WEEKS = 4
# Coach judgment / PROVISIONAL: how many weeks back from the final
# pre-race week to look for the recent BUILD peak the cut is measured
# against. No citation pins this window specifically -- chosen to
# comfortably reach the recent build block without reaching back into an
# unrelated earlier phase of a long macro. library/31-multi-race-season-
# periodization.md.

# --- Taper-too-long (real production failure, 2026-09-27): a plan can pass
# `_check_one_event_taper`'s "is race week's own cut deep enough" question
# while still spending WEEKS of the build window already tapering before
# race week ever arrives -- exactly what shipped on the first real run
# ("Build my macro for the rest of the CX season"): Sep 28 Taper, Oct 5
# Taper, Oct 12 Race (the only race-free build window spent tapering, not
# building). The red team that day returned only medium findings (race-day
# TSB just outside band; recovery cadence) and the coach talked itself out
# of even those ("too fresh is a smaller risk than flat") -- contrary to
# the evidence below. This is the dedicated, load-based check for that
# failure mode.
TAPER_TOO_LONG_CUT_FRACTION = 0.20
# Coach judgment: a week counts as "already tapering" (not still build) once
# its volume sits at least 20% below the recent build peak -- comfortably
# below `SHORT_EVENT_TAPER_CUT_FRACTION_MIN` (0.30, the shallow end of the
# evidence-backed RACE-WEEK cut band) so an ordinary lighter week deep in
# the build isn't miscounted as the start of a taper run, while still
# catching a real multi-week glide-down. library/31-multi-race-season-
# periodization.md (Neary 2003, Houmard 1991), library/36-plan-authoring-
# limits.md (Bosquet 2007).
LONG_EVENT_MAX_TAPER_WEEKS_BEFORE_RACE = 2
# `[ADAPTED: general-endurance] Bosquet et al. (2007)`: the optimal FULL
# taper is a ~2-week exponential volume reduction (already-cited GROUNDS
# `GENERAL_TAPER_CUT_FRACTION_MIN/MAX` above; library/36-plan-authoring-
# limits.md's "Swim taper length" section, reconfirmed 2026-09-27). Weeks of
# already-tapered load beyond that 2-week window, sitting before race week
# itself, are "too long" for a long event -- not itself a citation for the
# number 2 as a hard ceiling, but the same evidence already anchoring the
# cut-depth band.

# --- Race-day TSB band (library/22-injury-adapted-taper.md's existing
# `RACE_DAY_TSB_BAND`, imported and reused unchanged -- not redefined here;
# see that module's own citation, Joe Friel via TrainingPeaks, Confidence:
# medium).

# --- Sustained low TSB (approved plan: "build TSB not sustained below -30
# without a reason"). Coach judgment / PROVISIONAL -- no citation pins -30
# specifically; chosen as a clearly-deep fatigue reading, well past the
# -10 to -20 range typically described as a normal, recoverable build-phase
# dip in cycling/TrainingPeaks practitioner literature (the same tier
# `library/22-injury-adapted-taper.md`'s own race-day-TSB citation comes
# from). library/03-periodization.md (CTL/ATL/TSB section).
SUSTAINED_LOW_TSB_THRESHOLD = -30.0
SUSTAINED_LOW_TSB_MIN_CONSECUTIVE_DAYS = 14

# --- Time-reality buffer (approved plan, quoting
# `ai-coach/.claude/agents/red-team.md` verbatim: "Plans routinely require
# 10% more time than they claim"). Coach judgment -- a planning-discipline
# heuristic, not a physiology citation; library/36-plan-authoring-limits.md
# ("Time-feasibility margin") confirms no peer-reviewed source gives a
# planned-vs-completed training-TIME adherence percentage for adult
# endurance athletes (the one quantified figure found is a poor
# population match -- junior netball, session-count not hours). Distinct
# from `Inoue et al. (2022)`'s real but ADJACENT finding (easy days run
# hotter than coaches plan, an intensity-perception gap, not a duration
# one) -- not folded into this fraction. library/03-periodization.md +
# library/36-plan-authoring-limits.md.
TIME_REALITY_BUFFER_FRACTION = 0.10

# --- Goal reality check (approved plan: "the implied rate of progress to
# the stated goal ... against research-based progression rates and the
# athlete's age"). PR 3 update (library/36-plan-authoring-limits.md):
#
# MAX_REALISTIC_ANNUAL_GAIN_FRACTION stays Coach judgment, NOT PROVISIONAL
# -- library/36's "Realistic progression rates" section confirms no
# numeric W/kg (or annual-%) ceiling is evidence-backed for a trained
# masters athlete; the QUALITATIVE shape is evidence-backed instead
# (Bacon 2013: diminishing returns with training age; Cove 2024: modest,
# single-digit-to-low-teens-% gains per block in trained cyclists, block
# DURATION predicting improvement, not added weekly volume). 0.08 (8%/yr)
# is a Coach-judgment pick inside that qualitative band, not a citation-
# derived number -- false precision would misrepresent the evidence.
#
# MASTERS_ANNUAL_DECLINE_FRACTION CHANGES on real evidence: `Rogers et al.
# (1990)`'s 8-year LONGITUDINAL cohort (not cross-sectional) found trained
# masters athletes' VO2max declined ~5.5%/decade, roughly half the
# sedentary rate (~12%/decade) -- library/36 flags `Pimentel et al.
# (2003)`'s contradicting cross-sectional finding honestly rather than
# picking a false-precision single "settled" number, but Rogers' same-
# cohort longitudinal design is the stronger design for isolating a
# training-maintenance effect, so it anchors this constant.
#
# GOAL_REALITY_CHECK_HORIZON_YEARS stays Coach judgment (review-cadence
# heuristic, not a citation) -- library/36 makes no horizon-length claim.
# library/36-plan-authoring-limits.md (all three).
MAX_REALISTIC_ANNUAL_GAIN_FRACTION = 0.08
MASTERS_ANNUAL_DECLINE_FRACTION = 0.006
GOAL_REALITY_CHECK_HORIZON_YEARS = 5.0

# --- Polarization (library/24-cycling-periodization-intervals.md's own
# existing Seiler-polarized citation, already grounding
# `plan.evaluate_week_realism`'s `BIKE_MAX_HARD_DAYS_PER_WEEK`; reused here
# as a session-count fraction rather than a raw day count, for a
# session-count-based read on non-bike-primary weeks too).
POLARIZED_MAX_HARD_SESSION_FRACTION = 1.0 / 3.0
HARD_MIN_ZONE_RANK = 4  # Z4+ is hard here; `plan._BIKE_HARD_MIN_ZONE_RANK` is 3 for its bike-only guardrails


def is_hard_session(session: Session, race_dates: frozenset[date] = frozenset()) -> bool:
    """A session counts as "hard" for the polarization check if it's planned at Z4/Z5, any sport
    (library/24, Seiler polarized distribution). NOTE: `plan._session_is_hard_bike` uses a wider
    Z3-Z5 threshold for its bike-only hard-day guardrails; the two intentionally keep their own
    thresholds and share only `stimulus.intensity_is_hard`."""
    if session.kind in ("warmup", "opener"):
        return False  # priming, not a hard training session (library/38)
    if session.kind == "race" or (session.kind is None and session.sport == "bike" and session.date in race_dates):
        return False  # a race is an additive slot, not a polarization-counted training session
    return intensity_is_hard(session, HARD_MIN_ZONE_RANK)


def _age_years(dob: date | None, as_of: date) -> float | None:
    if dob is None:
        return None
    years = as_of.year - dob.year - ((as_of.month, as_of.day) < (dob.month, dob.day))
    return float(years)


def _project_ctl_atl_tsb(
    current_ctl: float,
    daily_loads_by_date: dict[date, float],
    start: date,
    end: date,
    *,
    current_atl: float | None = None,
) -> list[tuple[date, float, float, float]]:
    """Project CTL/ATL/TSB day-by-day from `start` through `end` (inclusive),
    SEEDED at the athlete's real, ACTUAL current CTL -- not from zero.

    Same exact Banister recursion `load.ctl_atl_tsb_series` implements
    (`CTL_t = CTL_{t-1} + (load_t - CTL_{t-1}) / CTL_TIME_CONSTANT_DAYS`,
    same shape for ATL, both constants imported from `load.py` unchanged) --
    but that function always seeds `CTL = ATL = 0` immediately before the
    earliest day it walks (see its own "Known limitation -- cold start"
    section), which is the WRONG behavior for a plan-check projection: a
    macro review must start from where the athlete REALLY is today, not
    climb from zero over the projected weeks. This is a small, deliberate
    seeding fix, not a different model.

    `current_atl`: the athlete's REAL current ATL, when the caller has one
    (e.g. `load.ctl_atl_tsb_series` over her real logged history -- see
    `cli.py`'s `check-macro` command). Falls back to `current_ctl` (an
    assumed TSB=0 as of `start`) when omitted, same behavior as before this
    parameter existed -- every existing caller that only ever had a CTL
    number on hand keeps working unchanged.
    """
    ctl = current_ctl
    atl = current_ctl if current_atl is None else current_atl
    series: list[tuple[date, float, float, float]] = []
    day = start
    while day <= end:
        load = daily_loads_by_date.get(day, 0.0)
        ctl = ctl + (load - ctl) / CTL_TIME_CONSTANT_DAYS
        atl = atl + (load - atl) / ATL_TIME_CONSTANT_DAYS
        series.append((day, ctl, atl, ctl - atl))
        day += timedelta(days=1)
    return series


def _race_load(week: MacroWeek, recent_tss_per_hour: float | None) -> float | None:
    """Estimated load of the week's race(s): `race_hours` at the athlete's own recent
    load per hour, else at the week's own authored rate. `None` when neither exists."""
    if week.race_hours is None:
        return None
    if recent_tss_per_hour is not None:
        return week.race_hours * recent_tss_per_hour
    if week.load_tss is not None and week.hours:
        return week.race_hours * week.load_tss / week.hours
    return None


def _spread_weekly_tss_to_daily(
    weeks: list[MacroWeek],
    recent_tss_per_hour: float | None = None,
    race_dates: Collection[date] = (),
) -> tuple[dict[date, float], set[date], set[date]]:
    """Planned weekly load, spread evenly across that week's 7 days --
    the approved plan's own explicit instruction ("spread evenly per day
    unless better info exists"; this module has no per-day breakdown to do
    better with, since a `MacroWeek` is a macro-level row, not day-by-day
    `Session`s).

    Per-week resolution order: `load_tss` when the coach set it; else
    `hours * recent_tss_per_hour` when BOTH are available -- an ESTIMATE,
    tracked in the second return value (`estimated_week_starts`) so callers
    can label evidence honestly; else UNRESOLVED (`unresolved_week_starts`),
    **never silently zero-filled**. This replaces a real production defect:
    a week with `load_tss=None` used to contribute zero load days
    unconditionally, even when the coach had set real `hours` -- a 1-week
    and a 2-week hours-only taper decayed to the IDENTICAL fake TSB
    regardless of taper length, since both were silently treated as
    untrained rest rather than real (if lighter) training. See
    `check_macro`'s own "projection-unavailable" gate for what an
    unresolved week does to the downstream TSB-dependent checks --
    `_check_bike_weeks_missing_load` is a separate, independent finding for
    a bike week missing this data, not this function's job.

    A week's `race_hours` load (`_race_load`) lands on the matching
    `race_dates` (split evenly when there are several; the week's last day
    when none match), never spread over the days before the race. A race load
    that can't be estimated makes the week unresolved, same rule as above.

    Returns `(daily_loads_by_date, estimated_week_starts,
    unresolved_week_starts)`.
    """
    out: dict[date, float] = {}
    estimated_week_starts: set[date] = set()
    unresolved_week_starts: set[date] = set()
    for week in weeks:
        if week.load_tss is not None:
            total = week.load_tss
        elif week.hours is not None and recent_tss_per_hour is not None:
            total = week.hours * recent_tss_per_hour
            estimated_week_starts.add(week.week_start)
        else:
            unresolved_week_starts.add(week.week_start)
            continue
        daily = total / 7.0
        for offset in range(7):
            out[week.week_start + timedelta(days=offset)] = daily
        if week.race_hours is None:
            continue
        race_load = _race_load(week, recent_tss_per_hour)
        if race_load is None:
            unresolved_week_starts.add(week.week_start)
            continue
        estimated_week_starts.add(week.week_start)
        week_end = week.week_start + timedelta(days=6)
        days = sorted({d for d in race_dates if week.week_start <= d <= week_end}) or [week_end]
        for day in days:
            out[day] += race_load / len(days)
    return out, estimated_week_starts, unresolved_week_starts


def _projection_unavailable_finding(blocking_week_starts: list[date]) -> PlanCheckFinding:
    """One honest, capped-detail finding replacing a silent zero-fill --
    real production defect (engine/red-team-taper-gate): projecting an
    hours-only week as zero load produced a misleadingly precise-looking
    race-day TSB number that was actually meaningless. `blocking_week_starts`
    is never empty when this is called (see `check_macro`'s own gate)."""
    dates = ", ".join(ws.isoformat() for ws in blocking_week_starts[:3])
    more = f" (+{len(blocking_week_starts) - 3} more)" if len(blocking_week_starts) > 3 else ""
    return PlanCheckFinding(
        id="projection-unavailable",
        severity="medium",
        evidence=(
            f"{len(blocking_week_starts)} week(s) in the projected range have neither `load_tss` "
            f"nor a usable hours-based estimate (no recent logged workout history to estimate a "
            f"TSS/hour rate from): {dates}{more}."
        ),
        consequence=(
            "The CTL/ATL/TSB projection would be unreliable from here on (a week's real load, "
            "silently treated as zero, corrupts every later day's decay) -- race-day TSB and "
            "sustained-low-TSB findings are skipped rather than reported on numbers that look "
            "precise but aren't real."
        ),
        fix=(
            "Set `load_tss` for these weeks, or log enough recent real workouts that a TSS/hour "
            "rate can be estimated from `hours` instead."
        ),
    )


def _week_for_date(weeks: list[MacroWeek], day: date) -> MacroWeek | None:
    for week in weeks:
        if week.week_start <= day < week.week_start + timedelta(days=7):
            return week
    return None


def _sorted_weeks(weeks: list[MacroWeek]) -> list[MacroWeek]:
    return sorted(weeks, key=lambda w: w.week_start)


# ============================================================================
# check_macro
# ============================================================================


def check_macro(
    plan: MacroPlan,
    athlete: Athlete,
    *,
    current_ctl: float,
    current_atl: float | None = None,
    recent_weekly_hours: list[float],
    recent_tss_per_hour: float | None = None,
    weekly_training_loads: dict[date, float] | None = None,
    events: list[Event],
    today: date,
) -> PlanCheckReport:
    """Red-team a coach-authored macro plan (`plan.weeks`). Never raises,
    never clamps/edits `plan` -- always returns a `PlanCheckReport`, even
    for a badly broken plan (see `test_plan_check.py`'s
    `test_check_macro_never_raises_on_a_bad_plan`).

    `current_ctl`: the athlete's REAL current CTL (e.g. from
    `load.ctl_atl_tsb_series` over her actual logged history) -- the
    projection below starts here, not from zero.
    `current_atl`: the athlete's REAL current ATL from the same series,
    when the caller has one. Optional -- falls back to `current_ctl` (an
    assumed TSB=0 as of `today`) when omitted, same behavior as before
    this parameter existed.
    `recent_weekly_hours`: the athlete's actual weekly training hours over
    (nominally) the trailing ~12 weeks, most-recent-last or in any order --
    only `max()` is read.
    `recent_tss_per_hour`: the athlete's own real AU/hour over her
    trailing logged history (`load.recent_tss_per_hour`), used ONLY to
    estimate a week's load when the coach set `hours` but not `load_tss` --
    see `_spread_weekly_tss_to_daily`. `None` (the default -- every
    existing caller that doesn't pass this keeps working unchanged) means
    an hours-only week can't be estimated; see the "projection-unavailable"
    gate below for what that does to the TSB-dependent checks. Real
    production fix (engine/red-team-taper-gate): an hours-only week used to
    be silently projected as ZERO load, so a 1-week and a 2-week hours-only
    taper decayed to the identical fake race-day TSB regardless of taper
    length.
    `weekly_training_loads`: the athlete's real load per Monday
    (`load_ramp.build_ramp_context`); without it the season's load ramp is not
    checked.
    `events`: every `Event` this athlete has on file (active and inactive);
    only `active=True` events are checked.
    `today`: the date this check is run as-of.
    """
    weeks = _sorted_weeks(plan.weeks)
    active_events = [e for e in events if e.active]
    # taper / race-day TSB / B-C labelling check a GROUP once, at its peak race
    target_events = planning_targets(active_events)
    findings: list[PlanCheckFinding] = []

    if not weeks:
        findings.append(
            PlanCheckFinding(
                id="no-weeks",
                severity="high",
                evidence="MacroPlan.weeks is empty.",
                consequence="There is no week-by-week plan to check or for the athlete to follow.",
                fix="Author at least one MacroWeek row before requesting a check.",
            )
        )
        return PlanCheckReport(verdict=_verdict_from_findings(findings), findings=findings)

    plan_start = weeks[0].week_start
    plan_end_exclusive = weeks[-1].week_start + timedelta(days=7)

    daily_loads_by_date, estimated_week_starts, unresolved_week_starts = _spread_weekly_tss_to_daily(
        weeks, recent_tss_per_hour, [e.event_date for e in active_events]
    )
    projection_end = max(plan_end_exclusive - timedelta(days=1), today)
    series = _project_ctl_atl_tsb(
        current_ctl, daily_loads_by_date, today, projection_end, current_atl=current_atl
    )
    series_by_date = {d: (ctl, atl, tsb) for d, ctl, atl, tsb in series}

    # Projection-unavailable gate: a week in the ACTUALLY-PROJECTED range
    # ([today, projection_end]) with neither a real load_tss nor a
    # usable hours-based estimate corrupts every later day's CTL/ATL/TSB
    # decay if silently treated as zero -- never do that silently. Skip
    # the TSB-DEPENDENT findings (race-day TSB, sustained-low-TSB) and
    # surface one honest "projection-unavailable" finding instead. Findings
    # that read real per-week volume directly (`_week_volume`: hours OR
    # load_tss, no projection involved) -- the taper cut-depth and
    # taper-too-long checks -- are UNAFFECTED and still run normally.
    blocking_week_starts = sorted(
        ws for ws in unresolved_week_starts
        if ws + timedelta(days=6) >= today and ws <= projection_end
    )
    projection_ok = not blocking_week_starts
    any_estimated_in_projection = any(
        ws + timedelta(days=6) >= today and ws <= projection_end for ws in estimated_week_starts
    )

    findings.extend(_check_uncovered_weeks(weeks, active_events, plan_start, plan_end_exclusive))
    findings.extend(_check_ctl_ramp(weeks, athlete, today))
    findings.extend(_check_season_load_ramp(weeks, active_events, weekly_training_loads, recent_tss_per_hour, today))
    findings.extend(_check_recovery_cadence(weeks, athlete))
    taper_too_long_findings = _check_taper_too_long(weeks, target_events)
    taper_too_long_event_ids = frozenset(
        f.id[len("taper-too-long-"):] for f in taper_too_long_findings
    )
    findings.extend(taper_too_long_findings)
    findings.extend(
        _check_taper_and_race_day(
            weeks, target_events, series_by_date,
            taper_too_long_event_ids=taper_too_long_event_ids,
            estimated_week_starts=estimated_week_starts,
            skip_tsb=not projection_ok,
        )
    )
    if projection_ok:
        findings.extend(_check_sustained_low_tsb(series, estimated=any_estimated_in_projection))
    else:
        findings.append(_projection_unavailable_finding(blocking_week_starts))
    findings.extend(_check_hours_reality(weeks, recent_weekly_hours))
    findings.extend(_check_bc_races_labelled(weeks, target_events))
    findings.extend(_check_bike_weeks_missing_load(weeks, active_events))
    goal_finding = _check_goal_reality(plan, athlete, today)
    if goal_finding is not None:
        findings.append(goal_finding)

    findings = _rank_and_cap(findings)
    return PlanCheckReport(verdict=_verdict_from_findings(findings), findings=findings)


def _rank_and_cap(findings: list[PlanCheckFinding]) -> list[PlanCheckFinding]:
    """Severity first, judgment before authoring within a severity. Every `confirm-*` safety-rail
    finding is always kept (the confirm gate reads this list, so a capped-out one would let the
    confirm through without the athlete's words); the cap fills the other slots."""
    ranked = sorted(
        findings, key=lambda f: (_SEVERITY_ORDER[f.severity], f.category == "authoring")
    )
    n_confirm = sum(1 for f in ranked if f.id.startswith("confirm-"))
    room = max(MAX_FINDINGS - n_confirm, 0)
    kept: list[PlanCheckFinding] = []
    for f in ranked:
        if f.id.startswith("confirm-"):
            kept.append(f)
        elif room > 0:
            kept.append(f)
            room -= 1
    return kept


def _verdict_from_findings(findings: list[PlanCheckFinding]) -> Verdict:
    n_high = sum(1 for f in findings if f.severity == "high")
    if n_high >= 2:
        return "not-feasible"
    if n_high == 1:
        return "fragile"
    if findings:
        return "sound-with-caveats"
    return "sound"


def _check_uncovered_weeks(
    weeks: list[MacroWeek],
    active_events: list[Event],
    plan_start: date,
    plan_end_exclusive: date,
) -> list[PlanCheckFinding]:
    """No gap in weekly coverage through the last active event's date
    (approved plan: "no uncovered weeks through the last active event").
    Flags every distinct gap week once; a gap that also contains an active
    event is called out by name and escalated to high severity."""
    if not active_events:
        last_event_date = plan_end_exclusive - timedelta(days=1)
    else:
        last_event_date = max(e.event_date for e in active_events)
    if last_event_date < plan_start:
        return []
    findings: list[PlanCheckFinding] = []
    cursor = plan_start
    while cursor <= last_event_date:
        week = _week_for_date(weeks, cursor)
        if week is None:
            events_in_gap = [
                e for e in active_events if cursor <= e.event_date < cursor + timedelta(days=7)
            ]
            if events_in_gap:
                names = ", ".join(f"{e.name} ({e.priority})" for e in events_in_gap)
                findings.append(
                    PlanCheckFinding(
                        id=f"uncovered-race-week-{cursor.isoformat()}",
                        severity="high",
                        evidence=(
                            f"No MacroWeek row covers {cursor.isoformat()}-"
                            f"{(cursor + timedelta(days=6)).isoformat()}, the week "
                            f"containing: {names}."
                        ),
                        consequence=(
                            "The athlete has no plan at all for race week -- the exact "
                            "week the whole campaign is aimed at."
                        ),
                        fix="Author a MacroWeek row for this week before the race.",
                    )
                )
            else:
                findings.append(
                    PlanCheckFinding(
                        id=f"uncovered-week-{cursor.isoformat()}",
                        severity="medium",
                        evidence=(
                            f"No MacroWeek row covers {cursor.isoformat()}-"
                            f"{(cursor + timedelta(days=6)).isoformat()}."
                        ),
                        consequence="A gap in the plan the athlete/coach has to fill blind.",
                        fix="Author a MacroWeek row for this week.",
                    )
                )
        cursor += timedelta(days=7)
    return findings


def _check_ctl_ramp(
    weeks: list[MacroWeek], athlete: Athlete, today: date
) -> list[PlanCheckFinding]:
    """Week-over-week `ctl_target` delta vs `CTL_RAMP_CAP_PER_WEEK`
    (lower for masters/injury-history athletes)."""
    age = _age_years(athlete.dob, today)
    cap = CTL_RAMP_CAP_PER_WEEK
    if (age is not None and age >= MASTERS_AGE_THRESHOLD):
        cap = CTL_RAMP_CAP_PER_WEEK_MASTERS_OR_INJURY
    worst_delta = 0.0
    worst_week: MacroWeek | None = None
    prev: MacroWeek | None = None
    for week in weeks:
        if prev is not None and prev.ctl_target is not None and week.ctl_target is not None:
            delta = week.ctl_target - prev.ctl_target
            if delta > worst_delta:
                worst_delta = delta
                worst_week = week
        prev = week
    if worst_week is not None and worst_delta > cap:
        return [
            PlanCheckFinding(
                id="ctl-ramp-too-steep",
                severity="medium",
                evidence=(
                    f"ctl_target rises by {worst_delta:.1f}/week into the week starting "
                    f"{worst_week.week_start.isoformat()}, above the {cap:.0f}/week cap."
                ),
                consequence="A ramp this steep risks overreaching before it's ever tested in a race.",
                fix="Spread the CTL gain over more weeks, or confirm explicitly with the athlete.",
            )
        ]
    return []


def _check_recovery_cadence(
    weeks: list[MacroWeek], athlete: Athlete
) -> list[PlanCheckFinding]:
    cadence = RECOVERY_CADENCE_WEEKS
    age = _age_years(athlete.dob, weeks[0].week_start) if weeks else None
    if age is not None and age >= MASTERS_AGE_THRESHOLD:
        cadence = RECOVERY_CADENCE_WEEKS_MASTERS_OR_INJURY
    run = 0
    worst_run = 0
    worst_week: MacroWeek | None = None
    for week in weeks:
        if week.recovery:
            run = 0
            continue
        run += 1
        if run > worst_run:
            worst_run = run
            worst_week = week
    if worst_run > cadence:
        assert worst_week is not None
        return [
            PlanCheckFinding(
                id="recovery-cadence",
                severity="low",
                evidence=(
                    f"{worst_run} consecutive non-recovery weeks through the week starting "
                    f"{worst_week.week_start.isoformat()}, above the {cadence}:1 cadence."
                ),
                consequence="Fatigue accumulates with no deliberate release valve.",
                fix="Insert a recovery week (recovery=True), or confirm the long run is intentional.",
            )
        ]
    return []


def _check_taper_and_race_day(
    weeks: list[MacroWeek],
    active_events: list[Event],
    series_by_date: dict[date, tuple[float, float, float]],
    *,
    taper_too_long_event_ids: frozenset[str] = frozenset(),
    estimated_week_starts: frozenset[date] = frozenset(),
    skip_tsb: bool = False,
) -> list[PlanCheckFinding]:
    """`skip_tsb` (`check_macro`'s "projection-unavailable" gate): the
    real per-week-volume taper checks (`_check_one_event_taper`, load-based
    via `_week_volume` -- hours OR load_tss, no projection involved) always
    run regardless; only the projected race-day TSB reading below is
    skipped when the projection itself can't be trusted."""
    findings: list[PlanCheckFinding] = []
    a_events = [e for e in active_events if e.priority.strip().upper() == "A"]
    for event in a_events:
        findings.extend(_check_one_event_taper(weeks, event))
        if skip_tsb:
            continue
        # A race load sits on race day itself, so form is read the evening before.
        race_week = _week_for_date(weeks, event.event_date)
        race_load_on_day = race_week is not None and race_week.race_hours is not None
        reading_date = event.event_date - timedelta(days=1 if race_load_on_day else 0)
        tsb_reading = series_by_date.get(reading_date)
        if tsb_reading is not None:
            _ctl, _atl, tsb = tsb_reading
            if not (RACE_DAY_TSB_BAND["low"] <= tsb <= RACE_DAY_TSB_BAND["high"]):
                # Too FRESH (above the band) that coincides with an already-
                # confirmed taper-too-long finding for this same event is
                # escalated to high -- the real 2026-09-27 failure was the
                # coach reading a merely-medium "TSB just outside band"
                # finding in isolation and reasoning it away ("too fresh is
                # a smaller risk than flat"); paired with the load-based
                # taper-too-long finding for the SAME event, this is no
                # longer an ambiguous single medium signal to argue with.
                # Too FATIGUED (below the band) stays medium regardless --
                # that direction isn't the failure mode this escalation
                # targets, and isn't what a too-long taper produces anyway.
                too_fresh = tsb > RACE_DAY_TSB_BAND["high"]
                severity: Severity = (
                    "high" if too_fresh and str(event.id) in taper_too_long_event_ids else "medium"
                )
                # Estimated-load note (real production fix): an hours-only
                # week contributing to this reading used the athlete's own
                # recent AU/hour rate, not a directly authored/logged TSS
                # number -- said plainly rather than presenting an estimate
                # as if it were as solid as a real figure.
                used_estimate = any(ws <= event.event_date for ws in estimated_week_starts)
                findings.append(
                    PlanCheckFinding(
                        id=f"race-day-tsb-{event.id}",
                        severity=severity,
                        evidence=(
                            f"Projected TSB on {reading_date.isoformat()} ({event.name}) is "
                            f"{tsb:.1f}, outside the {RACE_DAY_TSB_BAND['low']:.0f} to "
                            f"{RACE_DAY_TSB_BAND['high']:.0f} race-day band (library/22)."
                            + (
                                " Coincides with a taper-too-long finding for this same race -- "
                                "not an ambiguous signal on its own."
                                if severity == "high"
                                else ""
                            )
                            + (
                                " Projection is partly ESTIMATED: some weeks used hours × the "
                                "athlete's own recent logged AU/hour rate, not a directly authored "
                                "or logged TSS number."
                                if used_estimate
                                else ""
                            )
                        ),
                        consequence="Racing too fresh (flat legs) or too fatigued (no snap) for the A race.",
                        fix="Adjust the taper depth/length so projected race-day TSB lands in-band.",
                    )
                )
    return findings


def _recent_build_peak(weeks_by_start: dict[date, MacroWeek], race_week_start: date) -> float | None:
    """Max real volume (`_week_volume`) over the `TAPER_BASELINE_LOOKBACK_WEEKS`
    weeks immediately before `race_week_start` -- the same recent-build-peak
    window `_check_one_event_taper` measures the race week's own cut
    against, reused here as the reference point for "how many of those
    weeks were already tapering." `None` when there's no usable data in the
    window (never a fabricated peak)."""
    candidates = [
        v
        for i in range(1, TAPER_BASELINE_LOOKBACK_WEEKS + 1)
        if (w := weeks_by_start.get(race_week_start - timedelta(weeks=i))) is not None
        and (v := _week_volume(w)) is not None
    ]
    return max(candidates) if candidates else None


def _consecutive_pre_race_tapered_weeks(weeks: list[MacroWeek], race_week: MacroWeek) -> int:
    """How many CONSECUTIVE weeks immediately before `race_week` already sit
    `TAPER_TOO_LONG_CUT_FRACTION` (20%) or more below the recent build peak
    -- i.e. how many weeks of the build window were already spent tapering
    before race week itself, as distinct from `_check_one_event_taper`'s
    "is race week's OWN cut deep enough" question. Walks backward from the
    week immediately before race week and stops at the first week that
    ISN'T already cut this much (a real build week), so an ordinary
    lighter week deep in the build isn't miscounted as part of a taper run.
    Returns 0 when there's no usable peak to measure against (never
    fabricates a reading)."""
    weeks_by_start = {w.week_start: w for w in weeks}
    peak = _recent_build_peak(weeks_by_start, race_week.week_start)
    if peak is None or peak <= 0:
        return 0
    run = 0
    i = 1
    while True:
        week = weeks_by_start.get(race_week.week_start - timedelta(weeks=i))
        if week is None:
            break
        volume = _week_volume(week)
        if volume is None:
            break
        if 1 - (volume / peak) < TAPER_TOO_LONG_CUT_FRACTION:
            break
        run += 1
        i += 1
    return run


def _check_taper_too_long(
    weeks: list[MacroWeek], active_events: list[Event]
) -> list[PlanCheckFinding]:
    """The real 2026-09-27 production failure: a plan can pass
    `_check_one_event_taper`'s "is race week's own cut deep enough" question
    while still spending weeks of the build window already tapering BEFORE
    race week ever arrives -- Sep 28 Taper, Oct 5 Taper, Oct 12 Race, the
    only race-free build window spent tapering instead of building. High
    severity, always, for a short event with ANY such week (Neary 2003,
    Houmard 1991 -- a multi-week taper buys a short event nothing extra and
    spends real build window); high beyond `LONG_EVENT_MAX_TAPER_WEEKS_BEFORE_RACE`
    (~2 weeks) for a long event (Bosquet 2007). Never fabricates a finding
    when there's no usable load data to judge (see
    `_consecutive_pre_race_tapered_weeks`)."""
    findings: list[PlanCheckFinding] = []
    a_events = [e for e in active_events if e.priority.strip().upper() == "A"]
    for event in a_events:
        race_week = _final_pre_race_week(weeks, event)
        if race_week is None:
            continue
        run = _consecutive_pre_race_tapered_weeks(weeks, race_week)
        if run <= 0:
            continue
        is_short = _event_hours(event) is not None and _event_hours(event) <= SHORT_EVENT_MAX_HOURS
        if is_short:
            too_long = True
            evidence_cite = (
                "Neary, Bhambhani & McKenzie (2003): only a 7-day, ~50% volume "
                "cut (intensity held) reached significance for a short event -- "
                "30%/80% cuts did not. Houmard (1991): fitness/performance holds "
                "10-28 days at volume cuts up to 70-80%. A multi-week taper buys "
                "a short event nothing extra and spends real build window "
                "(library/31, library/36)."
            )
            fix = "Keep build load until race week; taper within race week itself (~50% cut, intensity held)."
        else:
            too_long = run > LONG_EVENT_MAX_TAPER_WEEKS_BEFORE_RACE
            evidence_cite = (
                f"Bosquet et al. (2007): the optimal full taper is a ~2-week "
                f"exponential reduction (41-60% volume, intensity held) -- "
                f"{run} already-tapered week(s) sit before race week itself, "
                f"beyond that window (library/36)."
            )
            fix = "Shorten the taper toward Bosquet's ~2-week window; hold build load longer first."
        if not too_long:
            continue
        findings.append(
            PlanCheckFinding(
                id=f"taper-too-long-{event.id}",
                severity="high",
                evidence=(
                    f"{run} consecutive week(s) immediately before race week "
                    f"({race_week.week_start.isoformat()}, {event.name}) already sit "
                    f"{TAPER_TOO_LONG_CUT_FRACTION*100:.0f}%+ below the recent build peak. "
                    + evidence_cite
                ),
                consequence="Loses the build window, detraining risk, flat not fresh.",
                fix=fix,
            )
        )
    return findings


def _final_pre_race_week(weeks: list[MacroWeek], event: Event) -> MacroWeek | None:
    """The MacroWeek covering `event.event_date` -- for a Saturday/Sunday
    race this is the week most of the taper's final days actually fall in
    (Monday-Friday of race week, plus the race day itself), which is why
    this is compared against the recent build peak below, not the week
    strictly before it."""
    race_week_start = event.event_date - timedelta(days=event.event_date.weekday())
    return next((w for w in weeks if w.week_start == race_week_start), None)


def _week_volume(week: MacroWeek) -> float | None:
    """Volume proxy for the load-based taper check: `hours` when set
    (Neary et al.'s own studies measure a literal VOLUME cut, not a TSS
    figure), else `load_tss` as a fallback, else `None` -- never a
    fabricated number. `race_hours` is never counted: a race is not training
    volume. `None` here is a real "no usable data," not a
    zero -- callers must skip rather than treat it as zero volume."""
    if week.hours is not None:
        return week.hours
    if week.load_tss is not None:
        return week.load_tss
    return None


def _check_one_event_taper(weeks: list[MacroWeek], event: Event) -> list[PlanCheckFinding]:
    """Whether the plan actually TAPERS into this event -- judged purely by
    the real load numbers (hours/load_tss), never by what the coach
    happened to name the phase (`MacroWeek.phase` is free text; a week
    literally never called "taper" can still taper correctly, and one
    called "taper" can fail to). Compares the race week's own volume
    against the recent build peak (`TAPER_BASELINE_LOOKBACK_WEEKS` back)
    and checks the resulting cut fraction against the evidence-based band
    for this event's duration (library/31).

    Silently skips (returns no finding) whenever there isn't enough real
    data to judge honestly: a missing race week is already flagged by
    `_check_uncovered_weeks` (high severity); a race week or every
    candidate baseline week with neither `hours` nor `load_tss` set is
    already flagged by `_check_bike_weeks_missing_load`. Padding a second,
    lower-confidence finding on top of either of those would violate this
    module's own "don't manufacture objections" discipline
    (`ai-coach/.claude/agents/red-team.md`).
    """
    race_week = _final_pre_race_week(weeks, event)
    if race_week is None:
        return []
    race_volume = _week_volume(race_week)
    if race_volume is None:
        return []

    weeks_by_start = {w.week_start: w for w in weeks}
    baseline_candidates = [
        v
        for i in range(1, TAPER_BASELINE_LOOKBACK_WEEKS + 1)
        if (w := weeks_by_start.get(race_week.week_start - timedelta(weeks=i))) is not None
        and (v := _week_volume(w)) is not None
    ]
    if not baseline_candidates:
        return []
    baseline = max(baseline_candidates)
    if baseline <= 0:
        return []

    cut_fraction = 1 - (race_volume / baseline)
    is_short = _event_hours(event) is not None and _event_hours(event) <= SHORT_EVENT_MAX_HOURS
    cut_min = SHORT_EVENT_TAPER_CUT_FRACTION_MIN if is_short else GENERAL_TAPER_CUT_FRACTION_MIN
    cut_max = SHORT_EVENT_TAPER_CUT_FRACTION_MAX if is_short else GENERAL_TAPER_CUT_FRACTION_MAX

    if cut_fraction < 0:
        return [
            PlanCheckFinding(
                id=f"taper-load-increased-{event.id}",
                severity="high",
                evidence=(
                    f"Race week ({race_week.week_start.isoformat()}) volume is HIGHER than the "
                    f"recent build peak ({race_volume:g} vs {baseline:g}) going into "
                    f"{event.name} ({event.event_date.isoformat()})."
                ),
                consequence="The athlete races carrying full (or rising) training fatigue, not freshness.",
                fix=(
                    "Cut race week's volume below the recent build peak."
                    + (
                        ""
                        if race_week.race_hours is not None
                        else " If these hours include the race itself, put the race in "
                        "`race_hours` and keep only training in `hours`/`load_tss`."
                    )
                ),
            )
        ]
    if cut_fraction < cut_min:
        return [
            PlanCheckFinding(
                id=f"taper-insufficient-{event.id}",
                severity="medium",
                evidence=(
                    f"Race week volume is only {cut_fraction*100:.0f}% below the recent build peak "
                    f"({race_volume:g} vs {baseline:g}) going into {event.name} "
                    f"({event.event_date.isoformat()}); the evidence-based cut for this event is "
                    f"{cut_min*100:.0f}-{cut_max*100:.0f}%."
                ),
                consequence="A shallower-than-evidenced cut risks arriving under-tapered.",
                fix=f"Cut race week's volume {cut_min*100:.0f}-{cut_max*100:.0f}% below the recent build peak.",
            )
        ]
    if cut_fraction > cut_max:
        return [
            PlanCheckFinding(
                id=f"taper-too-deep-{event.id}",
                severity="low",
                evidence=(
                    f"Race week volume is {cut_fraction*100:.0f}% below the recent build peak "
                    f"({race_volume:g} vs {baseline:g}) going into {event.name} "
                    f"({event.event_date.isoformat()}); the evidence-based cut for this event is "
                    f"{cut_min*100:.0f}-{cut_max*100:.0f}%."
                ),
                consequence="An unnecessarily deep cut risks arriving flat/stale rather than sharp.",
                fix=f"Hold race week's volume closer to a {cut_min*100:.0f}-{cut_max*100:.0f}% cut.",
            )
        ]
    return []


def _event_hours(event: Event) -> float | None:
    if event.target_metric == "duration_min" and event.target_value is not None:
        return event.target_value / 60.0
    return None


def _check_sustained_low_tsb(
    series: list[tuple[date, float, float, float]], *, estimated: bool = False
) -> list[PlanCheckFinding]:
    run = 0
    worst_run = 0
    worst_start: date | None = None
    run_start: date | None = None
    for day, _ctl, _atl, tsb in series:
        if tsb < SUSTAINED_LOW_TSB_THRESHOLD:
            if run == 0:
                run_start = day
            run += 1
            if run > worst_run:
                worst_run = run
                worst_start = run_start
        else:
            run = 0
    if worst_run >= SUSTAINED_LOW_TSB_MIN_CONSECUTIVE_DAYS:
        return [
            PlanCheckFinding(
                id="sustained-low-tsb",
                severity="medium",
                evidence=(
                    f"Projected TSB stays below {SUSTAINED_LOW_TSB_THRESHOLD:.0f} for "
                    f"{worst_run} consecutive days starting {worst_start.isoformat()}."
                    + (
                        " Projection is partly ESTIMATED: some weeks used hours × the "
                        "athlete's own recent logged AU/hour rate, not a directly authored or "
                        "logged TSS number."
                        if estimated
                        else ""
                    )
                ),
                consequence="Extended deep fatigue without a planned release risks overreaching/illness.",
                fix="Insert a recovery week, or confirm this depth is deliberate and time-boxed.",
            )
        ]
    return []


def _check_hours_reality(
    weeks: list[MacroWeek], recent_weekly_hours: list[float]
) -> list[PlanCheckFinding]:
    if not recent_weekly_hours:
        return []
    ceiling = max(recent_weekly_hours)
    worst_week: MacroWeek | None = None
    worst_required = 0.0
    for week in weeks:
        if week.hours is None:
            continue
        required = week.hours * (1 + TIME_REALITY_BUFFER_FRACTION)
        if required > ceiling and required > worst_required:
            worst_required = required
            worst_week = week
    if worst_week is not None:
        return [
            PlanCheckFinding(
                id="hours-optimistic",
                severity="low",
                evidence=(
                    f"Week starting {worst_week.week_start.isoformat()} plans "
                    f"{worst_week.hours:.1f}h (~{worst_required:.1f}h with the "
                    f"{TIME_REALITY_BUFFER_FRACTION*100:.0f}% time-reality buffer), above the "
                    f"athlete's max sustained recent week ({ceiling:.1f}h)."
                ),
                consequence="Plans routinely take longer than they claim; this week is likely to slip.",
                fix="Trim the week's hours, or confirm the athlete genuinely has this much time free.",
            )
        ]
    return []


def _check_bc_races_labelled(
    weeks: list[MacroWeek], active_events: list[Event]
) -> list[PlanCheckFinding]:
    findings: list[PlanCheckFinding] = []
    for event in active_events:
        if event.priority.strip().upper() == "A":
            continue
        week = _week_for_date(weeks, event.event_date)
        if week is None:
            continue  # caught by _check_uncovered_weeks
        haystack = " ".join([week.notes or "", week.focus, *week.key_sessions]).lower()
        if event.name.lower() not in haystack and "race" not in haystack:
            findings.append(
                PlanCheckFinding(
                    id=f"bc-race-unlabelled-{event.id}",
                    severity="low",
                    evidence=(
                        f"{event.name} ({event.priority}) falls in the week starting "
                        f"{week.week_start.isoformat()}, which doesn't mention it or 'race'."
                    ),
                    consequence="The athlete may be surprised, or may over-taper for a training-stress race.",
                    fix="Note the B/C race explicitly in that week's key_sessions/notes.",
                )
            )
    return findings


def _check_bike_weeks_missing_load(
    weeks: list[MacroWeek], active_events: list[Event]
) -> list[PlanCheckFinding]:
    """The meters-for-bike defect: a bike-primary macro's week is
    meaningless if it carries neither hours nor load_tss -- bike load is
    not measured in meters (see the approved plan's context section:
    "bike volume in 'meters' (actually minutes)")."""
    is_bike_macro = any(e.primary_sport == "bike" for e in active_events)
    if not is_bike_macro:
        return []
    offending = [w for w in weeks if w.hours is None and w.load_tss is None]
    if not offending:
        return []
    dates = ", ".join(w.week_start.isoformat() for w in offending[:3])
    more = f" (+{len(offending) - 3} more)" if len(offending) > 3 else ""
    return [
        PlanCheckFinding(
            id="bike-weeks-missing-load",
            severity="high",
            evidence=f"{len(offending)} week(s) with neither hours nor load_tss set: {dates}{more}.",
            consequence=(
                "These weeks carry no usable training-load number at all -- CTL/TSB "
                "projections and ramp checks silently skip them (treated as zero load)."
            ),
            fix="Set hours and/or load_tss for every bike week; never record bike volume in meters.",
        )
    ]


_GOAL_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*W\s*/\s*kg", re.IGNORECASE)


def _structured_goal(goals: list[Goal]) -> Goal | None:
    """The first active performance Goal with metric "wkg" or "ftp_watts", else None."""
    for goal in goals:
        if (goal.status == "active" and goal.level == "performance" and goal.target_value is not None
                and goal.metric in ("wkg", "ftp_watts")):
            return goal
    return None


def _feasibility_goal_finding(
    goal: Goal, athlete: Athlete, today: date, history: FeasibilityHistory | None
) -> PlanCheckFinding | None:
    """Advisory finding from `goal_feasibility` (library/51) for a structured goal: nothing when
    the band is realistic/stretch, a finding when it is unlikely or beyond the ceiling."""
    result = goal_feasibility(goal, athlete, today, history)
    if result.band not in ("unlikely", "beyond_ceiling"):
        return None
    goal_wkg = goal.target_value if goal.metric == "wkg" else goal.target_value / athlete.weight_kg
    return PlanCheckFinding(
        id="goal-reality-check",
        severity="high" if result.band == "beyond_ceiling" else "medium",
        evidence=f"Goal {goal_wkg:.1f} W/kg banded {result.band}: " + "; ".join(result.evidence),
        consequence=(
            "The target is beyond the age-adjusted human ceiling and cannot be planned toward."
            if result.band == "beyond_ceiling"
            else "The target is above the stretch allowance for this athlete's baseline, training age "
                 "and runway; it needs an explicit acknowledgement."
        ),
        fix="Set an interim, reachable goal for this season; revisit the long-range target yearly. "
            f"See {result.library}.",
    )


def _check_goal_reality(
    plan: MacroPlan, athlete: Athlete, today: date, goals: list[Goal] | None = None,
    history: FeasibilityHistory | None = None,
) -> PlanCheckFinding | None:
    """Implied rate of progress to a stated W/kg goal vs. a research-based
    (here: PROVISIONAL placeholder, see constants above) progression rate
    and the athlete's age -- "the clock runs out first" framing from the
    approved plan. The goal is read from `plan.architecture`'s free text
    (Coach judgment: no structured goal field exists yet on any model;
    `architecture` is the coach's own written rationale, a natural place
    to state a numeric target).

    The structured read comes first: an active performance `Goal` (metric "wkg" or
    "ftp_watts"; `goals` defaults to `athlete.goals`) is judged by `feasibility.goal_feasibility`
    (IDEA 010 Phase 2b, library/51) -- the PROVISIONAL gain constants no longer apply to it. The
    `architecture` regex (and the old flat-rate maths) is kept only as the fallback for plans
    written before goals existed."""
    if athlete.ftp_watts is None or athlete.weight_kg is None:
        return None
    structured = _structured_goal(athlete.goals if goals is None else goals)
    if structured is not None:
        return _feasibility_goal_finding(structured, athlete, today, history)
    if not plan.architecture:
        return None
    match = _GOAL_PATTERN.search(plan.architecture)
    if match is None:
        return None
    goal_wkg = float(match.group(1))
    current_wkg = athlete.ftp_watts / athlete.weight_kg
    if goal_wkg <= current_wkg:
        return None
    age = _age_years(athlete.dob, today)
    decline = MASTERS_ANNUAL_DECLINE_FRACTION if (age is not None and age >= MASTERS_AGE_THRESHOLD) else 0.0
    net_annual_gain = MAX_REALISTIC_ANNUAL_GAIN_FRACTION - decline
    required_fraction = (goal_wkg - current_wkg) / current_wkg
    age_display = f"{age:.0f}" if age is not None else "unknown"
    if net_annual_gain <= 0:
        return PlanCheckFinding(
            id="goal-reality-check",
            severity="medium",
            evidence=(
                f"Goal {goal_wkg:.1f} W/kg from {current_wkg:.1f} W/kg at age "
                f"{age_display}: age-related decline "
                f"({decline*100:.0f}%/yr) meets or exceeds the realistic gain rate "
                f"({MAX_REALISTIC_ANNUAL_GAIN_FRACTION*100:.0f}%/yr, PROVISIONAL placeholder)."
            ),
            consequence="This goal cannot be reached at any horizon at the current age on these assumptions.",
            fix="Set a less aggressive goal, or revisit once PR 3's progression-rate research lands.",
        )
    years_needed = required_fraction / net_annual_gain
    if years_needed <= GOAL_REALITY_CHECK_HORIZON_YEARS:
        return None
    estimated_date = today + timedelta(days=round(years_needed * 365))
    return PlanCheckFinding(
        id="goal-reality-check",
        severity="medium",
        evidence=(
            f"Goal {goal_wkg:.1f} W/kg from {current_wkg:.1f} W/kg needs "
            f"~{years_needed:.1f} years at a {net_annual_gain*100:.1f}%/yr net realistic "
            f"gain rate (PROVISIONAL placeholder, PR 3 to replace) -- beyond the "
            f"{GOAL_REALITY_CHECK_HORIZON_YEARS:.0f}-year horizon this check treats as reasonable."
        ),
        consequence=(
            f"The clock runs out first: on these assumptions the goal isn't reached until "
            f"roughly {estimated_date.isoformat()}."
        ),
        fix="Set an interim, reachable goal for this season; revisit the long-range target yearly.",
    )


# ============================================================================
# check_week
# ============================================================================


def check_week(
    week: WeekPlan,
    macro_week: MacroWeek | None,
    athlete: Athlete,
    *,
    recent_weeks: list[WeekPlan],
    events: list[Event] | None = None,
    progression: ProgressionInputs | None = None,
    ramp: RampContext | None = None,
) -> PlanCheckReport:
    """Red-team one coach-authored WEEK of real `Session`s against its
    macro row and recent history. Never raises. `+8%` swim volume / `+15%`
    long-swim flags are `requires_athlete_confirmation` advisories (id
    prefix `confirm-`), never clamps -- CLAUDE.md's safety rail already
    requires explicit athlete confirmation past these thresholds; this
    function surfaces that requirement, it does not enforce it.

    `events`: the athlete's events. A bike session on an event's date counts as a race (even
    with `kind` unset) for the hard-day / back-to-back / polarization logic, so grouped race
    days (double header) never trip the back-to-back flag; an untagged one also draws a
    low-severity `authoring` finding asking for `kind`. Each finding carries a `category`:
    `authoring` = mechanical step-tree defects the coach can fix itself; everything else, and
    every `confirm-*` safety rail, is `judgment`. `progression`: when given, the week's
    `progression-*` / `unplanned-*` findings (`progression_check`) join the
    others before ranking. `ramp`: the athlete's real recent load; when given, `load_ramp` judges how
    fast riding and skiing grow."""
    findings: list[PlanCheckFinding] = []
    race_dates = frozenset(e.event_date for e in events or [])

    if macro_week is not None:
        sessions = week.sessions
        if macro_week.race_hours is not None:  # then `load_tss` is training only
            sessions = [
                s for s in sessions
                if s.kind not in NOT_TRAINING_KINDS and not (s.kind is None and s.sport in RIDE_SPORTS and s.date in race_dates)
            ]
        projected_total = sum(session_target_load_au(s, athlete) for s in sessions)
        if macro_week.load_tss is not None and macro_week.load_tss > 0:
            delta_pct = (projected_total / macro_week.load_tss - 1) * 100
            if abs(delta_pct) > 20.0:
                findings.append(
                    PlanCheckFinding(
                        id="week-tss-mismatch",
                        severity="low",
                        evidence=(
                            f"This week's sessions project to {projected_total:.0f} AU vs. "
                            f"the macro row's {macro_week.load_tss:.0f} TSS ({delta_pct:+.0f}%)."
                        ),
                        consequence="The week's real sessions don't match what the macro promised.",
                        fix="Reconcile the week's sessions with the macro row, or update the macro.",
                    )
                )

    bike_sessions = [s for s in week.sessions if s.sport == "bike"]
    if bike_sessions:
        for i, warning in enumerate(
            evaluate_week_realism(week.sessions, race_dates=race_dates)
        ):
            findings.append(
                PlanCheckFinding(
                    id=f"week-realism-{i}",
                    severity="medium",
                    evidence=warning,
                    consequence="Unrealistic session mix tends to get abandoned mid-week.",
                    fix="See evidence above (plan.evaluate_week_realism).",
                )
            )

    if week.sessions:
        hard_count = sum(1 for s in week.sessions if is_hard_session(s, race_dates))
        fraction = hard_count / len(week.sessions)
        if fraction > POLARIZED_MAX_HARD_SESSION_FRACTION:
            findings.append(
                PlanCheckFinding(
                    id="polarization",
                    severity="low",
                    evidence=(
                        f"{hard_count}/{len(week.sessions)} sessions this week are hard "
                        f"(Z4/Z5), above the polarized {POLARIZED_MAX_HARD_SESSION_FRACTION*100:.0f}% share."
                    ),
                    consequence="A grey-zone week plateaus performance (library/24, Seiler polarized distribution).",
                    fix="Move an extra hard session to easy endurance.",
                )
            )

    findings.extend(_check_week_volume_confirmation(week, recent_weeks))
    if ramp is not None and week.sessions:
        first = min(s.date for s in week.sessions)
        flags = week_ramp_flags(
            week.sessions, first - timedelta(days=first.weekday()), athlete, ramp,
            is_hard=lambda s: is_hard_session(s, race_dates), race_dates=race_dates,
        )
        findings.extend(_ramp_finding(f) for f in flags)
    elif any(s.sport in RIDE_SPORTS for s in week.sessions):
        findings.append(_ramp_finding(not_checked_flag("the athlete's training history was not available")))
    authoring: list[PlanCheckFinding] = []
    authoring.extend(_check_prose_only_pushable(week))
    authoring.extend(_check_bike_swim_basis(week))
    authoring.extend(_check_untagged_race_days(week, race_dates))
    for session in week.sessions:
        authoring.extend(_check_warmup_and_primer(session, athlete))
        authoring.extend(_check_race_warmup(session, athlete, week))
    findings.extend(f.model_copy(update={"category": "authoring"}) for f in authoring)
    if progression is not None:
        findings.extend(check_week_progression(
            week, athlete, reads=progression.reads, review=progression.review,
            ledger=progression.ledger, macro_week=macro_week, as_of=progression.as_of))

    findings = _rank_and_cap(findings)
    return PlanCheckReport(verdict=_verdict_from_findings(findings), findings=findings)


# Sports whose structured workout can be pushed to Garmin. Mirrors `canPushToGarmin` in
# web/src/sports.js (swim/strength pushes corrupt the FIT data, 2026-09-12, so only bike is on).
# Keep the two in step.
GARMIN_PUSHABLE_SPORTS = frozenset({"bike"})


def prose_only_pushable_sessions(sessions: list[Session]) -> list[Session]:
    """Sessions of a Garmin-pushable sport that carry prose `structure` but no `structured` workout."""
    return [
        s for s in sessions
        if s.sport in GARMIN_PUSHABLE_SPORTS and s.structured is None and (s.structure or "").strip()
    ]


SWIM_PACE_BASES = ("absolute", "percent_css")


def _leaf_steps(items: list) -> list[WorkoutStep]:
    steps: list[WorkoutStep] = []
    for item in items:
        if isinstance(item, WorkoutRepeat):
            steps.extend(_leaf_steps(item.steps))
        else:
            steps.append(item)
    return steps


def bike_swim_basis_steps(session: Session) -> list[WorkoutStep]:
    """Steps of a BIKE session's `structured` tree whose target uses a swim-pace
    basis (`absolute` = s/100m, `percent_css`). Watts belong in `power_w`.
    Real incident, prod 2026-10-10: watts written as `absolute` would export to
    Garmin as a pace target and the analyzer (which only resolves `power_w`)
    lost the rep targets."""
    if session.sport != "bike" or session.structured is None:
        return []
    return swim_basis_steps(session.structured)


def swim_basis_steps(structured: WorkoutStructure) -> list[WorkoutStep]:
    """Leaf steps of `structured` whose target basis is a swim-pace one."""
    return [
        s for s in _leaf_steps(structured.items)
        if s.target is not None and s.target.basis in SWIM_PACE_BASES
    ]


def _check_untagged_race_days(week: WeekPlan, race_dates: frozenset[date]) -> list[PlanCheckFinding]:
    """A bike session on an event date with no `kind` -- the coach should tag it so downstream
    race logic (race view, warm-up checks, ramp rail) treats it as the race it is."""
    return [
        PlanCheckFinding(
            id=f"race-day-untagged-{s.date.isoformat()}",
            severity="low",
            evidence=f"The {s.date.isoformat()} bike session ({s.id}) is on a race date but has no `kind` set.",
            consequence="Untagged, it is treated as a training ride by the race view and the volume/warm-up logic.",
            fix="Set `kind: race` on the race itself (`warmup` for the race-day warm-up, `opener` for the day-before primer).",
        )
        for s in week.sessions
        if s.sport == "bike" and s.kind is None and s.date in race_dates
    ]


def _check_bike_swim_basis(week: WeekPlan) -> list[PlanCheckFinding]:
    bad = [s for s in week.sessions if bike_swim_basis_steps(s)]
    if not bad:
        return []
    listed = ", ".join(f"{s.date.isoformat()} bike ({s.id})" for s in bad)
    return [
        PlanCheckFinding(
            id="bike-swim-pace-basis",
            severity="medium",
            evidence=f"{len(bad)} bike session(s) have step targets on a swim-pace basis (absolute/percent_css): {listed}.",
            consequence=(
                "`absolute` means swim pace in s/100m: a Garmin export would push a pace target, and the "
                "analyzer only resolves `power_w`, so rep matching loses its targets."
            ),
            fix="Rewrite those steps' targets with basis `power_w` (watts low/high) or basis `zone`, via patch_week_plan.",
        )
    ]


def _check_prose_only_pushable(week: WeekPlan) -> list[PlanCheckFinding]:
    gaps = prose_only_pushable_sessions(week.sessions)
    if not gaps:
        return []
    listed = ", ".join(f"{s.date.isoformat()} {s.sport} ({s.id})" for s in gaps)
    return [
        PlanCheckFinding(
            id="no-structured-workout",
            severity="medium",
            evidence=f"{len(gaps)} session(s) have workout text but no structured workout: {listed}.",
            consequence=(
                "No structured workout: it can't be pushed to Garmin and the analyzer can't match the "
                "ride's reps to the prescription."
            ),
            fix="Author `structured` (the step tree) alongside `structure` for each, via patch_week_plan session_overrides.",
        )
    ]


def _ramp_finding(flag: RampFlag) -> PlanCheckFinding:
    return PlanCheckFinding(
        id=flag.id, severity=flag.severity, evidence=flag.evidence, consequence=flag.consequence, fix=flag.fix
    )


def _check_season_load_ramp(
    weeks: list[MacroWeek], events: list[Event], history: dict[date, float] | None,
    recent_tss_per_hour: float | None, today: date,
) -> list[PlanCheckFinding]:
    """`load_ramp` over the season table, from the current week on. Bike-target plans only (swim volume
    has its own rail). What could not be checked is reported, never passed over."""
    if not any(e.primary_sport == "bike" for e in events):
        return []
    if not history:
        return [_ramp_finding(not_checked_flag("no finished week of training on record"))]
    planned: dict[date, float] = {}
    unchecked: date | None = None
    for week in weeks:
        if week.week_start + timedelta(days=6) < today:
            continue
        load = week.load_tss
        if load is None and week.hours is not None and recent_tss_per_hour is not None:
            load = week.hours * recent_tss_per_hour
        if load is None:
            unchecked = week.week_start
            break
        planned[week.week_start] = load
    flags = [season_ramp_flag(planned, history)]
    if unchecked is not None:
        flags.append(not_checked_flag(f"no usable load from the week of {unchecked.isoformat()} on"))
    return [_ramp_finding(f) for f in flags if f is not None]


def _check_week_volume_confirmation(
    week: WeekPlan, recent_weeks: list[WeekPlan]
) -> list[PlanCheckFinding]:
    if not recent_weeks:
        return []
    findings: list[PlanCheckFinding] = []
    prev = recent_weeks[-1]
    if prev.target_volume_m > 0:
        growth = week.target_volume_m / prev.target_volume_m - 1
        if growth > WEEKLY_VOLUME_RAMP_CAP:
            findings.append(
                PlanCheckFinding(
                    id="confirm-weekly-volume-ramp",
                    severity="low",
                    evidence=(
                        f"target_volume_m {week.target_volume_m} is +{growth*100:.0f}% over last "
                        f"week ({prev.target_volume_m}), past the "
                        f"+{WEEKLY_VOLUME_RAMP_CAP*100:.0f}%/week safety rail (CLAUDE.md)."
                    ),
                    consequence="Requires explicit athlete confirmation per CLAUDE.md's safety rail.",
                    fix="Confirm with the athlete, or spread the increase over more weeks.",
                )
            )

    def _longest_swim_m(w: WeekPlan) -> int:
        swim = [s for s in w.sessions if s.sport in {"swim_pool", "swim_ow"} and s.distance_m]
        return max((s.distance_m for s in swim), default=0)

    this_longest = _longest_swim_m(week)
    prev_longest = _longest_swim_m(prev)
    if prev_longest > 0 and this_longest > 0:
        growth = this_longest / prev_longest - 1
        if growth > SINGLE_SESSION_STEP_CAP:
            findings.append(
                PlanCheckFinding(
                    id="confirm-long-swim-step",
                    severity="low",
                    evidence=(
                        f"Longest swim {this_longest}m is +{growth*100:.0f}% over last week's "
                        f"{prev_longest}m, past the +{SINGLE_SESSION_STEP_CAP*100:.0f}% cap "
                        "(library/06-long-swim-progression.md)."
                    ),
                    consequence="Requires explicit athlete confirmation per CLAUDE.md's safety rail.",
                    fix="Confirm with the athlete, or step the long swim up more gradually.",
                )
            )
    return findings


# --- Warm-up and primer (library/37-plan-authoring-guide.md, "Warm-up and primers") ---
# Coach judgment (Andrew, 2026-09-29, after a 40/20 VO2 ride whose warm-up opened at
# 150-210 W and went straight into rep 1); no source verified. Bike sessions only:
# swim warm-ups are drill/pace-structured differently.
WARMUP_HARD_ZONE_RANK = 4  # Z4+ (threshold and above) counts as a hard rep
WARMUP_SHORT_SESSION_MIN = 50.0  # under this the expectation compresses
WARMUP_MAIN_MIN_REPS = 3  # an enclosing repeat product this large marks the main block
PRIMER_MAX_S = 120.0  # a hard step this short, before the main block, is a primer
WARMUP_START_MAX_RANK = 1  # a normal-length session opens at Z1
WARMUP_START_MAX_RANK_SHORT = 2  # a short one may open at Z2


def _check_warmup_and_primer(session: Session, athlete: Athlete) -> list[PlanCheckFinding]:
    if session.sport != "bike" or session.structured is None:
        return []
    if session.kind in ("opener", "warmup"):
        return []  # an opener IS a primer; race warm-ups have `_check_race_warmup`
    leaves = walk_leaves(session.structured, ftp_watts=athlete.ftp_watts, time_only=True)
    hard = [
        i for i, leaf in enumerate(leaves)
        if leaf.rank is not None and leaf.rank >= WARMUP_HARD_ZONE_RANK
        and (leaf.duration_s > PRIMER_MAX_S or leaf.reps >= WARMUP_MAIN_MIN_REPS)
    ]
    if not hard:
        return []
    main = hard[0]
    short = session.duration_min < WARMUP_SHORT_SESSION_MIN
    day = session.date.isoformat()
    findings: list[PlanCheckFinding] = []

    first = leaves[0]
    max_rank = WARMUP_START_MAX_RANK_SHORT if short else WARMUP_START_MAX_RANK
    if first.rank is not None and first.rank > max_rank:
        findings.append(
            PlanCheckFinding(
                id=f"warmup-start-{day}",
                severity="medium" if first.rank >= 3 else "low",
                evidence=(
                    f"The {day} bike session's warm-up opens at Z{first.rank}, above the Z{max_rank} "
                    f"start expected for a {'short' if short else 'normal-length'} session before hard reps."
                ),
                consequence="Starting hard skips the leg wake-up and makes the first reps cost more than the last.",
                fix=(
                    "Open the warm-up at Z1 (about 130 W or less), then ramp Z1 -> Z2 -> high Z2/low Z3 into the "
                    "work; compress the ramp, don't drop it, for short sessions (library/37, Warm-up and primers)."
                ),
            )
        )

    primer = any(
        leaves[i].rank is not None and leaves[i].rank >= WARMUP_HARD_ZONE_RANK and leaves[i].duration_s <= PRIMER_MAX_S
        for i in range(main)
    )
    if not primer:
        findings.append(
            PlanCheckFinding(
                id=f"primer-missing-{day}",
                severity="low" if short else "medium",
                evidence=f"The {day} bike session goes from warm-up straight into its first hard rep with no primer.",
                consequence="The first hard rep does the job of the primer, so it is usually the worst or the most costly.",
                fix=(
                    "Add a primer after the ramp: 20 s at the target intensity, 1 min easy, 20 s at target, then "
                    "2 min easy before rep 1 (one 20-30 s primer for a ~45 min session). Use a steady step, not an "
                    "interval step, so it is not read as a rep."
                ),
            )
        )
    return findings


# --- Race-day warm-up (library/38-race-week-sharpener-and-openers.md, "Race-day warm-up") ---
# Coach judgment (Andrew, 2026-10-17: an openers-only warm-up primed the legs but race HR then
# sat at 175-178 bpm, about LTHR, for 50 min); thresholds are practitioner shapes, not study results.
RACE_WARMUP_EFFORT_MIN_S = 120.0  # a race-pace effort in the warm-up lasts at least 2 min
RACE_WARMUP_EFFORT_MIN_FRAC_FTP = 0.88  # ...at roughly 88%+ FTP (the ask is 91-96%)
RACE_WARMUP_EFFORT_MIN_ZONE_RANK = 4  # a zone-only target counts from Z4 up


# Event classes by planned race duration (Coach judgment, Andrew 2026-10-17; library/38):
# short maximal-start (CX, XC short track, crit) < 75 min -> race-pace priming is required;
# mid-length 75-180 min -> a lighter priming effort is suggested; endurance/ultra > 180 min ->
# never flagged for lacking threshold work (the race's first km is the warm-up).
RACE_WARMUP_SHORT_MAX_MIN = 75.0
RACE_WARMUP_MID_MAX_MIN = 180.0
RACE_WARMUP_MID_EFFORT_MIN_S = 60.0


def _race_duration_min(session: Session, week: WeekPlan) -> float | None:
    """Planned duration of the same-day, same-sport `race` session, or None if the week has none."""
    races = [
        s for s in week.sessions
        if s.kind == "race" and s.sport == session.sport and s.date == session.date
    ]
    return max((r.duration_min for r in races), default=None)


def _is_race_pace_effort(
    step: WorkoutStep, ftp_watts: float | None, min_s: float = RACE_WARMUP_EFFORT_MIN_S
) -> bool:
    if step.duration_kind != "time_s" or not step.duration_value or step.target is None:
        return False
    if step.duration_value < min_s:
        return False
    if step.target.basis == "power_w" and ftp_watts:
        bounds = [b for b in (step.target.low, step.target.high) if b is not None]
        return bool(bounds) and sum(bounds) / len(bounds) >= RACE_WARMUP_EFFORT_MIN_FRAC_FTP * ftp_watts
    rank = zone_rank(step, ftp_watts=ftp_watts)
    return rank is not None and rank >= RACE_WARMUP_EFFORT_MIN_ZONE_RANK


def _check_race_warmup(session: Session, athlete: Athlete, week: WeekPlan) -> list[PlanCheckFinding]:
    """Advisory only. A `warmup`-kind bike session needs numeric targets and explicit durations on
    every step, and at least one race-pace effort so HR reaches race level before the start."""
    if session.sport != "bike" or session.kind != "warmup" or session.structured is None:
        return []
    steps = _leaf_steps(session.structured.items)
    day = session.date.isoformat()
    findings: list[PlanCheckFinding] = []

    bad_target = [s for s in steps if s.target is None or s.target.basis in ("rpe", "open")]
    if bad_target:
        findings.append(
            PlanCheckFinding(
                id=f"race-warmup-rpe-target-{day}",
                severity="medium",
                evidence=(
                    f"The {day} race warm-up has {len(bad_target)} step(s) with no numeric power target "
                    "(RPE or open)."
                ),
                consequence="RPE-only targets on short steps render as unreadable scrolling text on the Garmin.",
                fix="Give every step a power band in watts (basis power_w), including the easy recoveries (library/38).",
            )
        )
    untimed = [s for s in steps if s.duration_kind != "time_s" or not s.duration_value]
    if untimed:
        findings.append(
            PlanCheckFinding(
                id=f"race-warmup-untimed-{day}",
                severity="medium",
                evidence=f"The {day} race warm-up has {len(untimed)} step(s) without an explicit duration.",
                consequence="An untimed warm-up step gives no cue to start the race-pace effort or finish on time.",
                fix="Give every warm-up step a time in seconds so it ends 5-10 min before the start (library/38).",
            )
        )
    race_min = _race_duration_min(session, week)
    if race_min is None or race_min > RACE_WARMUP_MID_MAX_MIN:
        return findings  # class undeterminable or endurance/ultra: no priming requirement
    if race_min >= RACE_WARMUP_SHORT_MAX_MIN:
        if not any(
            _is_race_pace_effort(s, athlete.ftp_watts, RACE_WARMUP_MID_EFFORT_MIN_S) for s in steps
        ):
            findings.append(
                PlanCheckFinding(
                    id=f"race-warmup-no-priming-{day}",
                    severity="low",
                    evidence=(
                        f"The {day} race warm-up (race ~{race_min:.0f} min) has no step of at least "
                        f"{RACE_WARMUP_MID_EFFORT_MIN_S:.0f} s at {RACE_WARMUP_EFFORT_MIN_FRAC_FTP*100:.0f}% FTP or more."
                    ),
                    consequence="A mid-length race still benefits from a brief race-level priming effort (library/38).",
                    fix="Add one or two 1-2 min efforts at ~90% FTP, with easy spinning between.",
                )
            )
        return findings
    if not any(_is_race_pace_effort(s, athlete.ftp_watts) for s in steps):
        findings.append(
            PlanCheckFinding(
                id=f"race-warmup-no-race-pace-{day}",
                severity="medium",
                evidence=(
                    f"The {day} race warm-up has no work step of at least {RACE_WARMUP_EFFORT_MIN_S:.0f} s at "
                    f"{RACE_WARMUP_EFFORT_MIN_FRAC_FTP*100:.0f}% FTP or more."
                ),
                consequence=(
                    "Race warm-up has no race-pace effort -- HR may not reach race level before the start "
                    "(library/38); short openers prime the legs, not the heart and lungs."
                ),
                fix="Add 2 x 3 min at 91-96% FTP (HR about 90% LTHR) with 2 min easy between, then the short openers.",
            )
        )
    return findings
