"""File-based workout ingest: .tcx, .csv, .fit -> a common WorkoutDraft.

Each parser is best-effort and tolerant of missing/unexpected fields --
every assumption it has to make (units, defaulted dates, inferred sport)
is recorded in the returned draft's `warnings` list rather than silently
swallowed, so a human (or the /log-workout skill) can double check before
the draft becomes a persisted Workout.

None of these parsers call an LLM or the network -- `.tcx` uses stdlib
`xml.etree.ElementTree`, `.csv` uses stdlib `csv`, `.fit` uses
`fitdecode` (see engine/pyproject.toml).
"""

from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import fitdecode
from pydantic import BaseModel, Field

from swim_coach.analytics import GAP_THRESHOLD_S
from swim_coach.analytics import stationary_pauses as _stationary_pauses
from swim_coach.models import (
    Athlete,
    DISCIPLINES,
    DeviceDynamics,
    JumpRecord,
    SessionKind,
    Sport,
    Workout,
    WorkoutAnalytics,
    WorkoutLap,
    WorkoutLength,
    WorkoutPause,
    WorkoutSet,
)

WorkoutSource = Literal["manual", "fit", "tcx", "csv", "coach_text"]


class WorkoutDraft(BaseModel):
    """A not-yet-persisted Workout, as produced by a file parser.

    Mirrors `swim_coach.models.Workout` minus `id`/`athlete_id` (those are
    only known at save time -- see `cli.py`'s `ingest --save`), plus
    `warnings` for every assumption the parser had to make.
    """

    schema_version: int = 1
    date: date
    sport: Sport
    source: WorkoutSource
    distance_m: int = Field(ge=0)
    duration_min: float = Field(gt=0)
    avg_pace_s_per_100m: float | None = None
    # Mirrors Workout.pool_length_m / pool_unit (FIT session pool_length + pool_length_unit).
    pool_length_m: float | None = None
    pool_unit: Literal["yd", "m"] | None = None
    # 0-10 Foster CR-10 modified-Borg scale, mirrors Workout.rpe -- see
    # library/19-srpe-protocol.md.
    rpe: int | None = Field(default=None, ge=0, le=10)
    sets: list[WorkoutSet] = Field(default_factory=list)
    planned_session_id: UUID | None = None
    raw_ref: str | None = None
    notes: str | None = None
    warnings: list[str] = Field(default_factory=list)
    # Mirrors of Workout's .fit-analytics fields (Slice 1) -- see
    # swim_coach.models.Workout. `analytics` is left None by every parser;
    # cli.py's `ingest`/`analyze` commands compute it (swim_coach.analytics.
    # compute_analytics) once the draft is in hand, since that also needs
    # the caller's choice of what to persist. `series_ref` is likewise
    # filled in only once the CLI has actually written the sidecar file.
    avg_hr: int | None = None
    max_hr: int | None = None
    avg_temp_c: float | None = None
    min_temp_c: float | None = None
    max_temp_c: float | None = None
    laps: list[WorkoutLap] = Field(default_factory=list)
    lengths: list[WorkoutLength] = Field(default_factory=list)
    pauses: list[WorkoutPause] = Field(default_factory=list)
    analytics: WorkoutAnalytics | None = None
    series_ref: str | None = None
    # In-memory columnar time-series payload (see store.FileStore.save_series
    # for the on-disk shape) -- deliberately NOT a Workout field; committed
    # workout YAML must stay human-readable (CLAUDE.md), so full time-series
    # data lives only in the sidecar JSON, never in the draft/Workout YAML.
    series: dict[str, list] | None = None
    # Wall-clock (elapsed) minutes, distinct from `duration_min` (moving/
    # timer minutes) -- carried on the draft only long enough for the CLI to
    # pass both into swim_coach.analytics.compute_analytics.
    elapsed_min: float | None = None
    # Mirrors Workout.sport_detail -- see that field's docstring in
    # swim_coach.models. Set by parse_fit only (tcx/csv carry no sub-sport
    # detail); always None for swim_pool/swim_ow.
    sport_detail: str | None = None
    # Mirrors Workout.discipline. The parser sets only what the device reported (None when it did
    # not say); the backend's `enrich_draft` then falls back to the athlete's usual one.
    discipline: str | None = None
    # Mirrors Workout.started_at -- see that field's docstring in
    # swim_coach.models. Set by parse_fit only, from the FIT session
    # frame's own start_time when it's a real datetime (see parse_fit
    # below); tcx/csv parsers don't extract an equivalent field and always
    # leave this None.
    started_at: datetime | None = None
    # Mirrors Workout.kind (derived, see swim_coach.analysis); stamped by app.enrich.enrich_draft.
    kind: SessionKind | None = None
    # Garmin MTB dynamics totals + jumps from the FIT session/jump messages (parse_fit; None otherwise).
    device_dynamics: DeviceDynamics | None = None

    def fill_usual_discipline(self, athlete: Athlete) -> None:
        """The athlete's only declared discipline of this sport, when the file does not say which.
        Every path that saves a parsed file calls this; the device's own value always wins."""
        if self.discipline is None:
            self.discipline = athlete.usual_discipline(self.sport)

    def to_workout(self, *, athlete_id: UUID, workout_id: UUID | None = None, raw_ref: str | None = None) -> Workout:
        """The draft as a `Workout` (fresh id unless given); `raw_ref` defaults to the draft's own."""
        return Workout(
            id=workout_id or uuid4(),
            athlete_id=athlete_id,
            date=self.date,
            sport=self.sport,
            source=self.source,
            distance_m=self.distance_m,
            duration_min=self.duration_min,
            avg_pace_s_per_100m=self.avg_pace_s_per_100m,
            pool_length_m=self.pool_length_m,
            pool_unit=self.pool_unit,
            rpe=self.rpe,
            sets=self.sets,
            planned_session_id=self.planned_session_id,
            raw_ref=raw_ref if raw_ref is not None else self.raw_ref,
            notes=self.notes,
            avg_hr=self.avg_hr,
            max_hr=self.max_hr,
            avg_temp_c=self.avg_temp_c,
            min_temp_c=self.min_temp_c,
            max_temp_c=self.max_temp_c,
            laps=self.laps,
            lengths=self.lengths,
            pauses=self.pauses,
            analytics=self.analytics,
            sport_detail=self.sport_detail,
            discipline=self.discipline,
            started_at=self.started_at,
            kind=self.kind,
            device_dynamics=self.device_dynamics,
        )


# --- shared helpers ------------------------------------------------------------------

_MIN_DURATION_MIN = 0.1
# Workout.duration_min requires > 0; a file with no usable duration data
# floors to this rather than failing validation outright -- the draft's
# warnings list always explains why.

_SWIM_SPORTS = {"swim_pool", "swim_ow"}
# Build I fix: `avg_pace_s_per_100m` (s/100m) is a swim-only concept -- a
# real, confirmed defect (open since 2026-08-31, "workout analytics bug --
# cross-train pace/cardiac-drift calculation") had every parser here
# compute it unconditionally from raw distance/duration, regardless of
# sport, producing nonsense pace numbers for a real kayak trip
# (158s/100m) and real MTB laps (up to 920s/100m). Every avg_pace
# computation site in this module (parse_tcx, parse_csv, parse_fit's
# session total, _build_laps' per-lap total) is now gated on the resolved
# sport being in this set. Local to this module rather than importing
# `load._SWIM_SPORTS` -- deliberately the same "small, stable constant
# duplicated per-module rather than cross-imported" convention this file
# already follows for sport-family checks (see `_is_cycling_sport`'s own
# module-local, single-purpose predicate).


def _floor_duration_min(duration_min: float, warnings: list[str], reason: str) -> float:
    if duration_min <= 0:
        warnings.append(reason)
        return _MIN_DURATION_MIN
    return duration_min


# --- .tcx (stdlib ElementTree) ---------------------------------------------------------

_TCX_NS = {"tcx": "http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2"}


def _tcx_find(elem: ET.Element, tag: str) -> ET.Element | None:
    found = elem.find(f"tcx:{tag}", _TCX_NS)
    if found is None:
        found = elem.find(tag)  # tolerate a missing/different xmlns
    return found


def _parse_tcx_date(value: str) -> date:
    return date.fromisoformat(value[:10])


def parse_tcx(path: str | Path) -> WorkoutDraft:
    """Parse a Garmin/TrainingPeaks-style .tcx export into a WorkoutDraft.

    Sport inference: TCX's <Activity Sport="..."> attribute has no
    standard "open water swim" value, so this assumes swim_pool unless the
    attribute (or lack thereof) hints otherwise ("open"/"ow" substrings) --
    documented via a warning either way. Every <Lap> becomes one
    WorkoutSet (distance_m only; TCX laps don't carry stroke/interval
    data).
    """
    path = Path(path)
    warnings: list[str] = []
    tree = ET.parse(path)  # noqa: S314 - local trusted file, not untrusted network XML
    root = tree.getroot()

    activity = root.find(".//tcx:Activity", _TCX_NS)
    if activity is None:
        activity = root.find(".//Activity")
    if activity is None:
        raise ValueError(f"no <Activity> element found in {path}")

    sport_attr = (activity.get("Sport") or "").strip()
    sport: Sport = "swim_ow" if "open" in sport_attr.lower() or "ow" in sport_attr.lower() else "swim_pool"
    if not sport_attr:
        warnings.append("no Sport attribute on <Activity>; assumed swim_pool")
    elif sport != "swim_ow":
        warnings.append(f"Sport attribute {sport_attr!r} has no open-water hint; assumed swim_pool")

    id_elem = _tcx_find(activity, "Id")
    if id_elem is not None and id_elem.text:
        workout_date = _parse_tcx_date(id_elem.text)
    else:
        # Intentionally NOT athlete-aware: this module's parsers take only a
        # file path (see module docstring) -- no Athlete/store/slug is ever
        # in scope here, by design, to keep parsing decoupled from persistence.
        # This is also only a last-resort fallback for a source file that
        # itself carries no usable timestamp at all, already flagged via the
        # warning below for a human to double-check before the draft becomes
        # a persisted Workout.
        workout_date = date.today()
        warnings.append("no <Id> timestamp found; date defaulted to today")

    laps = activity.findall("tcx:Lap", _TCX_NS) or activity.findall("Lap")
    if not laps:
        warnings.append("no <Lap> elements found; distance/duration default to 0")

    sets: list[WorkoutSet] = []
    total_distance = 0.0
    total_time_s = 0.0
    for lap in laps:
        dist_elem = _tcx_find(lap, "DistanceMeters")
        time_elem = _tcx_find(lap, "TotalTimeSeconds")
        distance = float(dist_elem.text) if dist_elem is not None and dist_elem.text else 0.0
        time_s = float(time_elem.text) if time_elem is not None and time_elem.text else 0.0
        total_distance += distance
        total_time_s += time_s
        sets.append(WorkoutSet(distance_m=round(distance)))

    avg_pace = (
        total_time_s / (total_distance / 100)
        if sport in _SWIM_SPORTS and total_distance > 0 and total_time_s > 0
        else None
    )
    duration_min = _floor_duration_min(
        round(total_time_s / 60, 1),
        warnings,
        "total lap time is 0; duration_min floored to satisfy the Workout schema",
    )

    return WorkoutDraft(
        date=workout_date,
        sport=sport,
        source="tcx",
        distance_m=round(total_distance),
        duration_min=duration_min,
        avg_pace_s_per_100m=avg_pace,
        sets=sets,
        raw_ref=str(path),
        warnings=warnings,
    )


# --- .csv (stdlib csv, header-mapping table) --------------------------------------------

_CSV_DATE_ALIASES = ["date", "activity date"]
_CSV_DISTANCE_ALIASES = ["distance", "distance (m)", "distance_m"]
_CSV_DURATION_ALIASES = ["time", "moving time", "elapsed time", "duration"]
_CSV_PACE_ALIASES = ["avg pace", "average pace", "avg_pace", "avg_pace_s_per_100m"]
_CSV_SPORT_ALIASES = ["activity type", "type", "sport"]
# Common Garmin Connect / Strava per-activity export column names. Any
# missing column falls back to a documented default (see parse_csv).


def _normalize_csv_row(row: dict[str, str | None]) -> dict[str, str]:
    return {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}


def _first_present(norm_row: dict[str, str], aliases: list[str]) -> str | None:
    for alias in aliases:
        value = norm_row.get(alias)
        if value:
            return value
    return None


def _parse_clock_to_seconds(value: str) -> float:
    parts = [float(p) for p in value.strip().split(":")]
    if len(parts) == 3:
        hours, minutes, seconds = parts
    elif len(parts) == 2:
        hours, (minutes, seconds) = 0.0, parts
    elif len(parts) == 1:
        hours, minutes, seconds = 0.0, 0.0, parts[0]
    else:
        raise ValueError(f"unrecognized clock format: {value!r}")
    return hours * 3600 + minutes * 60 + seconds


def _parse_duration_to_min(value: str) -> float:
    value = value.strip()
    if ":" in value:
        return _parse_clock_to_seconds(value) / 60.0
    # A bare number with no colon is assumed to be seconds (matches raw
    # Strava "moving_time"/"elapsed_time" exports); documented via warning
    # by the caller.
    return float(value) / 60.0


def _parse_csv_date(value: str) -> tuple[date, bool]:
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).date(), True
        except ValueError:
            continue
    try:
        return date.fromisoformat(value[:10]), True
    except ValueError:
        # Intentionally NOT athlete-aware -- see parse_tcx's own comment on
        # its equivalent fallback: this module's parsers take only a file
        # path, no Athlete/store/slug ever in scope, and this only fires for
        # an unparseable date VALUE that IS present (the caller's own
        # "no column at all" case below has its own identical fallback).
        return date.today(), False


def parse_csv(path: str | Path) -> WorkoutDraft:
    """Parse a common Garmin/Strava per-activity export CSV into a WorkoutDraft.

    Only the first data row is used (one workout per CSV, matching a
    single-activity export); a warning notes it if more rows are present.
    Missing columns fall back to documented defaults rather than raising.
    A plain CSV row has no per-lap/set detail, so `sets` is always empty.
    """
    path = Path(path)
    warnings: list[str] = []
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError(f"no data rows found in {path}")
    if len(rows) > 1:
        warnings.append(f"{len(rows)} data rows found; only the first row is used")
    row = _normalize_csv_row(rows[0])

    date_raw = _first_present(row, _CSV_DATE_ALIASES)
    if date_raw is not None:
        workout_date, ok = _parse_csv_date(date_raw)
        if not ok:
            warnings.append(f"could not parse date {date_raw!r}; defaulted to today")
    else:
        # Intentionally NOT athlete-aware -- see parse_tcx's own comment on
        # its equivalent fallback.
        workout_date = date.today()
        warnings.append("no recognizable date column; defaulted to today")

    distance_raw = _first_present(row, _CSV_DISTANCE_ALIASES)
    if distance_raw is not None:
        try:
            distance_m = round(float(distance_raw.replace(",", "")))
        except ValueError:
            distance_m = 0
            warnings.append(f"could not parse distance {distance_raw!r}; defaulted to 0")
        else:
            warnings.append(
                "distance column assumed to already be in meters -- verify against your "
                "export's unit settings"
            )
    else:
        distance_m = 0
        warnings.append("no recognizable distance column; defaulted to 0")

    duration_raw = _first_present(row, _CSV_DURATION_ALIASES)
    duration_min = 0.0
    if duration_raw is not None:
        try:
            duration_min = _parse_duration_to_min(duration_raw)
            if ":" not in duration_raw:
                warnings.append(f"duration {duration_raw!r} has no ':'; assumed seconds")
        except ValueError:
            warnings.append(f"could not parse duration {duration_raw!r}; defaulted to 0")
    else:
        warnings.append("no recognizable duration column; defaulted to 0")
    duration_min = _floor_duration_min(
        duration_min, warnings, "duration is 0; duration_min floored to satisfy the Workout schema"
    )

    # Sport is resolved BEFORE pace below (moved ahead of its original
    # position in this function) so avg_pace's Build I sport gate can read
    # it -- pure reordering, no other behavior change.
    sport_raw = _first_present(row, _CSV_SPORT_ALIASES)
    sport: Sport = "swim_pool"
    if sport_raw is not None:
        lowered = sport_raw.lower()
        if "open" in lowered:
            sport = "swim_ow"
        elif "swim" not in lowered and "pool" not in lowered:
            warnings.append(f"unrecognized activity type {sport_raw!r}; assumed swim_pool")
    else:
        warnings.append("no recognizable activity-type column; assumed swim_pool")

    pace_raw = _first_present(row, _CSV_PACE_ALIASES)
    avg_pace: float | None = None
    if sport in _SWIM_SPORTS:
        if pace_raw is not None:
            try:
                avg_pace = _parse_clock_to_seconds(pace_raw) if ":" in pace_raw else float(pace_raw)
            except ValueError:
                warnings.append(f"could not parse avg pace {pace_raw!r}; left unset")
        if avg_pace is None and distance_m > 0 and duration_min > 0:
            avg_pace = (duration_min * 60) / (distance_m / 100)

    return WorkoutDraft(
        date=workout_date,
        sport=sport,
        source="csv",
        distance_m=distance_m,
        duration_min=duration_min,
        avg_pace_s_per_100m=avg_pace,
        sets=[],
        raw_ref=str(path),
        warnings=warnings,
    )


# --- .fit (fitdecode) ------------------------------------------------------------------


def _fit_value(frame: "fitdecode.FitDataMessage", name: str) -> object | None:
    return frame.get_value(name, fallback=None)


RECOVERY_TRAINING_SUB_SPORTS: frozenset[str] = frozenset({"yoga", "pilates", "flexibility_training", "breathing"})
"""FIT `sub_sport` values under `session.sport == "training"` that are mobility/recovery work,
not lifting: they map to this engine's `recovery` Sport (the Sport a planned yoga session has,
see `models.Session` kind "yoga"), so they match planned yoga and carry no strength load.

Names are the FIT SDK `sub_sport` enum entries fitdecode emits. Coach judgment: yoga, pilates,
stretching and breathing sessions are recovery sessions in this system's taxonomy. Strength
(`strength_training`) and everything else under "training" (`cardio_training`, `hiit`, ...)
stay `strength`."""


def is_recovery_training_detail(sport_detail: str | None) -> bool:
    """Whether a stored `sport_detail` (`"training/yoga"`) is a recovery-type training session.
    The backfill's selector; shares `RECOVERY_TRAINING_SUB_SPORTS` with `_fit_sport`."""
    if not sport_detail or "/" not in sport_detail:
        return False
    head, _, sub = sport_detail.lower().partition("/")
    return head == "training" and sub in RECOVERY_TRAINING_SUB_SPORTS


def _fit_sport(session_sport: object | None, session_sub_sport: object | None, warnings: list[str]) -> Sport:
    """Map a FIT session's sport/sub_sport to this engine's Sport values.

    Anything that isn't recognizably swimming maps to cross_train with a
    warning -- a kayak/run/ride file must never be silently logged as a swim
    (it would pollute swim-volume math; the first real .fit ingested,
    2026-07-09, was a kayak session). Two carve-outs, neither needing a
    warning since both are unambiguous:
      - Garmin encodes a logged strength workout as session.sport=="training"
        (sub_sport typically "strength_training", surfaces in intervals.icu
        as "WeightTraining") -- maps to this engine's own "strength" Sport,
        EXCEPT the mobility sub_sports in `RECOVERY_TRAINING_SUB_SPORTS`
        (yoga, pilates, ...), which map to "recovery".
      - engine/cycling-coach Part C: session.sport=="cycling" (road/mountain/
        gravel/cyclocross all share this same raw FIT sport, distinguished
        only by sub_sport -- see `_is_cycling_sport`, which this reuses) maps
        to this engine's own first-class, PLANNABLE "bike" Sport (see
        `models.Sport`'s own comment on why `bike` is NOT folded into
        `cross_train`) rather than falling through to the generic
        cross_train bucket below. Verified against this repo's two real MTB
        fixtures (`real_mtb_race.fit`/`real_mtb_0709.fit`, both
        sport="cycling"/sub_sport="mountain") -- confirmed real production
        data for the target athlete. `sport_detail` (see `_sport_detail`
        below) is completely unaffected by this change: it still resolves
        the same "cycling/mountain"/"cycling/road" free-text detail either
        way, from the same raw fields, regardless of which `Sport` bucket
        the activity resolves into.
      - session.sport=="cross_country_skiing" maps to "xc_ski"; skate vs
        classic is `ski_discipline_for`'s call.
    All of these count toward load, never swim volume, exactly like
    cross_train does; a kayak/walk/hike/run file still falls through to
    cross_train below.
    """
    if session_sub_sport is not None and "open" in str(session_sub_sport).lower():
        return "swim_ow"
    if session_sport is None:
        warnings.append("no session.sport field found; assumed swim_pool")
        return "swim_pool"
    session_sport_lower = str(session_sport).lower()
    if "swim" in session_sport_lower:
        return "swim_pool"
    if session_sport_lower == "training" and str(session_sub_sport or "").lower() in RECOVERY_TRAINING_SUB_SPORTS:
        return "recovery"
    if session_sport_lower == "training" or "strength" in str(session_sub_sport or "").lower():
        return "strength"
    if _is_cycling_sport(session_sport):
        return "bike"
    if _is_xc_ski_sport(session_sport):
        return "xc_ski"
    warnings.append(
        f"non-swim FIT sport '{session_sport}' mapped to cross_train "
        "(counts toward sRPE load, not swim volume)"
    )
    return "cross_train"


RUN_WALK_TRANSITION_MPS = 2.1
"""Average session speed below which a device-reported "run" sport is
relabeled "walking" in `_sport_detail`'s display text.

**[ADAPTED: general-endurance] Confidence: medium.** Grounded in the
gait-transition-speed biomechanics literature: humans switch from walking to
running at a preferred transition speed corresponding to a Froude number of
approximately 0.5 (see `Hreljac A. (1995)`, `reference_list.md`,
"Cross-discipline endurance"), which for typical adult leg lengths works out
to roughly 2.0-2.2 m/s. This project picks 2.1 m/s as one representative
value inside that well-supported range -- individual transition speed shifts
with leg length, fitness, terrain, and grade, so this is a practitioner's
judgment call within the literature's range, not a single universally-agreed
number, and it has not been calibrated against this athlete's own device
data the way `library/11-workout-analytics.md`'s stationary-pause thresholds
were calibrated against real MTB rides. See
`library/11-workout-analytics.md`, "Walk/run FIT sport-label sanity check"
for the full citation and caveats.
"""


def _sport_detail(
    session_sport: object | None,
    session_sub_sport: object | None,
    sport: Sport,
    avg_speed_mps: float | None = None,
    warnings: list[str] | None = None,
) -> str | None:
    """Free-text `f"{session_sport}/{session_sub_sport}"` detail carried
    alongside the resolved engine `Sport` enum, e.g. `"cycling/mountain"`,
    `"training/strength_training"`. Always `None` for `swim_pool`/`swim_ow`
    -- the Sport enum already distinguishes pool/open-water, so a detail
    string there would be redundant/confusing.

    A missing or "generic" sub_sport formats as the sport alone (e.g.
    `"walking"`, not `"walking/generic"`) -- verified against the real
    kayak fixture (tests/unit/fixtures/fit/real_kayak.fit), whose raw FIT
    session frame carries `sport="kayaking"`, `sub_sport="generic"`
    (checked via fitdecode, not assumed): this resolves to `"kayaking"`,
    not the `"paddling/kayaking"` guess an earlier draft of this feature
    used before the real fixture was inspected.

    Walk/run sanity check (real athlete feedback, 2026-08-19: "I do not run
    and the app is equating all walks as runs"): Garmin's raw `session.sport`
    is a *device activity-profile* label, not a measurement -- a watch left
    on its "Run" profile during an actual walk still reports
    `sport="running"`. When the raw sport contains "run" and `avg_speed_mps`
    is below `RUN_WALK_TRANSITION_MPS`, the displayed sport is relabeled
    "walking" instead of trusting the device label verbatim -- same
    derive-truth-from-the-data convention as `_is_cycling_sport`'s
    stationary-pause gating below. See `RUN_WALK_TRANSITION_MPS`'s docstring
    and `library/11-workout-analytics.md` ("Walk/run FIT sport-label sanity
    check") for the cited threshold and its honest confidence caveat. This
    only ever changes this free-text label, never the resolved `Sport` enum
    bucket (still `cross_train` either way). With no `avg_speed_mps`
    available, the device label passes through unchanged -- there's nothing
    to sanity-check it against.
    """
    if sport in ("swim_pool", "swim_ow"):
        return None
    if session_sport is None:
        return None
    sport_str = str(session_sport).strip().lower()
    if not sport_str:
        return None
    if (
        "run" in sport_str
        and avg_speed_mps is not None
        and avg_speed_mps < RUN_WALK_TRANSITION_MPS
    ):
        if warnings is not None:
            warnings.append(
                f"FIT sport '{sport_str}' relabeled 'walking' for display "
                f"(avg speed {avg_speed_mps:.2f} m/s is below the "
                f"{RUN_WALK_TRANSITION_MPS} m/s walk/run gait-transition threshold)"
            )
        sport_str = "walking"
    sub_str = str(session_sub_sport).strip().lower() if session_sub_sport is not None else ""
    if not sub_str or sub_str == "generic":
        return sport_str
    return f"{sport_str}/{sub_str}"


def backfill_sport_detail(workout: Workout) -> Workout | None:
    """One-time historical backfill for the walk/run relabeling `_sport_detail`
    already applies to every *newly ingested* `.fit` (see that function's
    docstring, and `RUN_WALK_TRANSITION_MPS` above, for the full citation and
    the original athlete feedback this closes: "I do not run and the app is
    equating all walks as runs").

    That fix only changed behavior going forward -- every `Workout` persisted
    *before* it shipped still carries the old, unrelabeled device string
    (e.g. `sport_detail="running"` for a workout that was actually a walk).
    This function re-derives what `_sport_detail` would have produced had the
    fix been in place at ingest time, using only fields a persisted `Workout`
    actually stores.

    The wrinkle: `_sport_detail`'s real signature wants the raw device
    `session_sport`/`session_sub_sport` strings, but those are never
    persisted on a `Workout` -- only the already-derived `sport_detail`
    string is (e.g. `"running"`, `"running/trail"`). `_sport_detail`'s own
    logic is deterministic and reversible enough to work around this: the
    stored string is exactly `f"{sport_str}/{sub_str}"` (or `sport_str`
    alone with no meaningful sub-sport), so the leading token before the
    first `/` stands in for the raw sport label, and everything after it
    (if anything) is an untouched sub-sport suffix to preserve verbatim.

    `avg_speed_mps` isn't persisted either, but it's cheaply recomputable
    from two fields every `Workout` does store, the same way `parse_fit`
    computes it fresh from the raw session fields (see the guard around
    this module's own `avg_speed_mps = session_distance / session_duration_s`
    above): `distance_m / (duration_min * 60)`, guarded the same way against
    a zero/falsy denominator.

    Relabeling rule (mirrors `_sport_detail` exactly, just re-expressed
    against the derived string instead of the raw one): only a `cross_train`
    workout whose `sport_detail` (case-insensitively) contains "run" and does
    NOT already contain "walk" is a candidate; among those, only one whose
    recomputed `avg_speed_mps` is below `RUN_WALK_TRANSITION_MPS` gets its
    leading sport token swapped to "walking", with any `/sub_sport` suffix
    preserved unchanged (`"running/trail"` -> `"walking/trail"`,
    `"running"` -> `"walking"`).

    Never touches `workout.sport` (the resolved enum bucket stays
    `cross_train` either way -- that bucketing bug was separately fixed
    2026-07-10) or any field but `sport_detail`. Returns `None` when nothing
    should change (already correctly labeled, not a "run"-ish cross_train
    entry, or missing the distance/duration needed to recompute speed) so
    callers can tell "checked, no change" apart from "changed" without
    diffing the whole object themselves.
    """
    if workout.sport != "cross_train":
        return None
    detail = workout.sport_detail
    if not detail:
        return None
    detail_lower = detail.lower()
    if "run" not in detail_lower or "walk" in detail_lower:
        return None

    # Same guard shape as parse_fit's own avg_speed_mps computation: a
    # missing/zero distance or duration means "can't recompute speed",
    # which is a reason to leave the workout alone, not a reason to guess.
    if not workout.distance_m or not workout.duration_min:
        return None
    avg_speed_mps = workout.distance_m / (workout.duration_min * 60)
    if avg_speed_mps >= RUN_WALK_TRANSITION_MPS:
        return None

    sport_token, sep, sub_token = detail.partition("/")
    new_detail = "walking" + sep + sub_token
    return workout.model_copy(update={"sport_detail": new_detail})


def backfill_cross_train_sport(workout: Workout) -> Workout | None:
    """One-time historical backfill for the `cross_train` -> `bike` bucketing
    fix `_fit_sport` already applies to every *newly ingested* `.fit` (see
    that function's docstring: `engine/cycling-coach Part C`, landed
    2026-09-07 -- session.sport=="cycling" now resolves to the first-class
    `bike` Sport instead of falling through to the generic cross_train
    bucket).

    That fix only changed behavior going forward: every `Workout` persisted
    *before* it shipped still carries the old `sport="cross_train"` bucket
    even when the ride was genuinely a bike ride. This function identifies
    those stale entries using only fields a persisted `Workout` already
    stores -- no re-pull from intervals.icu needed (that's what
    `pull_activity_stream`'s fresh-parse fix, the higher-priority sibling of
    this backfill, is for; this one stays offline and cheap).

    The signal: `sport_detail` (see `_sport_detail`) is derived from the
    exact same raw FIT `session_sport`/`session_sub_sport` fields
    `_fit_sport` itself reads, and -- per `_fit_sport`'s own docstring --
    `sport_detail`'s derivation was NEVER affected by the bike carve-out; it
    resolves the same `"cycling/mountain"`/`"cycling/road"` (or bare
    `"cycling"`) free-text detail either way. So a `cross_train` workout
    whose `sport_detail` leading token (before any `/`) is exactly
    `"cycling"` is unambiguous historical fallout from the old bucketing,
    not a judgment call -- it would resolve to `bike` today if re-ingested.

    Only ever touches the `sport` enum bucket, never `sport_detail` itself
    (the inverse of `backfill_sport_detail`, which only ever touches
    `sport_detail` and never `sport`) or any other field. Returns `None`
    when nothing should change (not `cross_train`, no `sport_detail`, or a
    non-cycling leading token) so callers can tell "checked, no change"
    apart from "changed" without diffing the whole object.

    DRY-RUN ONLY by design: unlike `backfill_sport_detail` (which has a
    corresponding `--apply`-gated CLI command), the `backfill-cross-train-
    sport` CLI command built on this function has no `--apply` path at all
    -- see that command's own docstring for why."""
    if workout.sport != "cross_train":
        return None
    detail = workout.sport_detail
    if not detail:
        return None
    sport_token = detail.partition("/")[0].strip().lower()
    if sport_token != "cycling":
        return None
    return workout.model_copy(update={"sport": "bike"})


def _is_cycling_sport(session_sport: object | None) -> bool:
    """True for any FIT session.sport value in the cycling family (road,
    mountain, gravel, etc. all share raw sport="cycling", distinguished
    only by sub_sport).

    Gates (with `_is_xc_ski_sport`) whether `parse_fit` runs the
    stationary-speed pause detector at all (see `library/11-workout-analytics.md`, "Stationary-speed pause
    detection" -- the pool/kayak reconciliation note). The detector is
    calibrated against real evidence from exactly this sport family (two
    real MTB `.fit` files); a real kayak fixture (tests/unit/fixtures/fit/
    real_kayak.fit) proved the same flat 0.5 m/s threshold produces ~50
    false-positive "stops" over a single 5-hour trip, because a kayak's
    normal cruising speed (avg 0.63 m/s for that trip) sits right at the
    threshold -- there is no "fast baseline, rare real stop" structure to
    exploit for a naturally slow-moving sport, unlike cycling. Scoping to
    cycling keeps the feature safe for the evidence it actually has,
    without silently mis-flagging kayak/paddle/walk/swim sessions. Skiing
    was added on its own real-file evidence (same library section).

    Reused (engine/cycling-coach Part C) by `_fit_sport` for the same raw
    field, for an unrelated purpose (resolving the engine's own `Sport`
    bucket to "bike" instead of the generic `cross_train`) -- one shared
    single-source-of-truth predicate for "is this raw FIT sport a cycling
    activity," not two independently-drifting string checks.
    """
    return session_sport is not None and str(session_sport).strip().lower() == "cycling"


def _is_xc_ski_sport(session_sport: object | None) -> bool:
    """True for FIT session.sport "cross_country_skiing" (skate and classic both)."""
    return session_sport is not None and str(session_sport).strip().lower() == "cross_country_skiing"


def ski_discipline_for(session_sub_sport: object | None) -> str | None:
    """The `DISCIPLINES["xc_ski"]` value the device named; None for "generic" or no sub-sport."""
    sub_sport = str(session_sub_sport or "").lower()
    return next((name for name in DISCIPLINES["xc_ski"] if name in sub_sport), None)


_SEMICIRCLE_TO_DEG = 180.0 / (2**31)
# FIT stores lat/long as 32-bit semicircles; this is the Garmin FIT SDK's
# documented conversion to degrees.


def _semicircles_to_degrees(value: object) -> float | None:
    if not isinstance(value, (int, float)):
        return None
    return value * _SEMICIRCLE_TO_DEG


def _lap_index_for_length(message_index: object, laps_raw: list[dict]) -> int | None:
    """Which lap (0-based position in laps_raw) a length frame belongs to,
    via the lap's first_length_index/num_lengths range. None if the length
    has no message_index, or no lap's range covers it (e.g. no lengths at
    all, as in a non-pool .fit)."""
    if not isinstance(message_index, int):
        return None
    for i, raw in enumerate(laps_raw):
        first = raw.get("first_length_index")
        count = raw.get("num_lengths")
        if not isinstance(first, int) or not isinstance(count, int):
            continue
        if first <= message_index < first + count:
            return i
    return None


def _build_laps(
    laps_raw: list[dict], t0: datetime | None, *, sport: Sport | None = None, extended: bool = False
) -> list[WorkoutLap]:
    """`sport` gates `avg_pace_s_per_100m` to swim sports only (Build I fix
    -- see `_SWIM_SPORTS`'s module docstring); `extended` (the same
    `_is_cycling_sport` predicate `_build_series`'s own `extended=` param
    uses) gates `avg_power_w` to cycling, so a swim/kayak/strength lap never
    gets a fabricated power reading and a bike lap with no power meter (real
    fixture: real_mtb_0709.fit) gets a real `None`, not a 0."""
    is_swim = sport in _SWIM_SPORTS
    laps: list[WorkoutLap] = []
    for i, raw in enumerate(laps_raw):
        duration_s = raw["total_timer_time"] or raw["total_elapsed_time"] or 0.0
        start_offset_s = None
        if t0 is not None and isinstance(raw["start_time"], datetime):
            start_offset_s = (raw["start_time"] - t0).total_seconds()
        distance_m = raw["total_distance"]
        avg_pace = duration_s / (distance_m / 100) if is_swim and distance_m and duration_s else None
        stroke = raw["swim_stroke"]
        laps.append(
            WorkoutLap(
                index=i,
                start_offset_s=start_offset_s,
                duration_s=duration_s,
                distance_m=distance_m,
                avg_hr=raw["avg_heart_rate"],
                max_hr=raw["max_heart_rate"],
                avg_pace_s_per_100m=avg_pace,
                stroke=str(stroke) if stroke is not None else None,
                num_lengths=raw["num_lengths"],
                avg_power_w=raw.get("avg_power") if extended else None,
            )
        )
    return laps


def _build_lengths(
    lengths_raw: list[dict], laps_raw: list[dict], t0: datetime | None
) -> tuple[list[WorkoutLength], list[WorkoutPause]]:
    """Active length frames -> WorkoutLength (sequential 0-based `index`,
    swolf = duration_s + strokes when both present); idle length frames ->
    WorkoutPause(source="idle_length")."""
    active: list[WorkoutLength] = []
    idle_pauses: list[WorkoutPause] = []
    active_index = 0
    for raw in lengths_raw:
        duration_s = raw["total_timer_time"] or raw["total_elapsed_time"] or 0.0
        start_offset_s = None
        if t0 is not None and isinstance(raw["start_time"], datetime):
            start_offset_s = (raw["start_time"] - t0).total_seconds()
        elif t0 is not None and isinstance(raw["timestamp"], datetime):
            start_offset_s = (raw["timestamp"] - t0).total_seconds() - duration_s

        if raw["length_type"] == "active":
            strokes = raw["total_strokes"]
            stroke = raw["swim_stroke"]
            swolf = (
                duration_s + strokes
                if duration_s is not None and strokes is not None
                else None
            )
            active.append(
                WorkoutLength(
                    index=active_index,
                    lap_index=_lap_index_for_length(raw["message_index"], laps_raw),
                    duration_s=duration_s,
                    strokes=strokes,
                    stroke=str(stroke) if stroke is not None else None,
                    swolf=swolf,
                    start_offset_s=start_offset_s,
                )
            )
            active_index += 1
        elif raw["length_type"] == "idle" and start_offset_s is not None:
            idle_pauses.append(
                WorkoutPause(start_offset_s=start_offset_s, duration_s=duration_s, source="idle_length")
            )
    return active, idle_pauses


def _build_timer_pauses(events_raw: list[dict], t0: datetime | None) -> list[WorkoutPause]:
    """Pair a timer stop (event_type in stop/stop_all/stop_disable) with the
    next timer start into one WorkoutPause. A trailing stop with no
    following start (e.g. the final stop_all) is the end of the activity,
    not a pause -- it produces nothing."""
    if t0 is None:
        return []
    pauses: list[WorkoutPause] = []
    pending_stop: datetime | None = None
    for event in events_raw:
        if event["event"] != "timer" or not isinstance(event["timestamp"], datetime):
            continue
        event_type = event["event_type"]
        if event_type == "start":
            if pending_stop is not None:
                duration_s = (event["timestamp"] - pending_stop).total_seconds()
                if duration_s > 0:
                    pauses.append(
                        WorkoutPause(
                            start_offset_s=(pending_stop - t0).total_seconds(),
                            duration_s=duration_s,
                            source="timer",
                        )
                    )
            pending_stop = None
        elif event_type in ("stop", "stop_all", "stop_disable"):
            pending_stop = event["timestamp"]
    return pauses


def _build_gap_pauses(records_raw: list[dict], t0: datetime | None) -> list[WorkoutPause]:
    """A record-frame timestamp gap longer than GAP_THRESHOLD_S (see
    swim_coach.analytics) becomes a pause -- distinguishes a real stop from
    ordinary smart-recording sampling variance."""
    if t0 is None:
        return []
    timestamps = [r["timestamp"] for r in records_raw if isinstance(r["timestamp"], datetime)]
    pauses: list[WorkoutPause] = []
    for prev, curr in zip(timestamps, timestamps[1:]):
        gap_s = (curr - prev).total_seconds()
        if gap_s > GAP_THRESHOLD_S:
            pauses.append(
                WorkoutPause(start_offset_s=(prev - t0).total_seconds(), duration_s=gap_s, source="gap")
            )
    return pauses


def _pause_overlaps(pause: WorkoutPause, others: list[WorkoutPause]) -> bool:
    pause_end = pause.start_offset_s + pause.duration_s
    return any(
        pause.start_offset_s < (other.start_offset_s + other.duration_s)
        and other.start_offset_s < pause_end
        for other in others
    )


def _merge_pauses(
    timer_pauses: list[WorkoutPause],
    gap_pauses: list[WorkoutPause],
    idle_pauses: list[WorkoutPause],
    stationary_pauses: list[WorkoutPause] | None = None,
) -> list[WorkoutPause]:
    """timer pauses always kept; gap/idle-length pauses that overlap a timer
    pause's span are dropped as duplicates of the same real stop.

    `stationary_pauses` (from the speed series -- see `analytics.
    stationary_pauses`) is the lowest-precedence source: it's the only one
    inferred purely from a coarse speed threshold rather than an explicit
    device signal (a timer event, an intra-record timestamp gap, or an
    idle pool length), so a stationary span that overlaps ANY of the other
    three sources -- not just timer, unlike gap/idle above -- is dropped as
    a duplicate of the same real stop those more precise signals already
    captured. `stationary_pauses` defaults to `[]` (not required) so
    existing callers/tests built around the original 3-source signature
    keep working unchanged.
    """
    stationary_pauses = stationary_pauses or []
    merged = list(timer_pauses)
    merged.extend(p for p in gap_pauses if not _pause_overlaps(p, timer_pauses))
    merged.extend(p for p in idle_pauses if not _pause_overlaps(p, timer_pauses))
    higher_precedence = timer_pauses + gap_pauses + idle_pauses
    merged.extend(p for p in stationary_pauses if not _pause_overlaps(p, higher_precedence))
    merged.sort(key=lambda p: p.start_offset_s)
    return merged


GRADE_SMOOTHING_M = 30.0
"""Distance (metres) over which a per-sample road grade (rise/run) is
measured for the interval analyzer's terrain-confound detection -- see
`swim_coach.interval_analysis` and `library/11-workout-analytics.md`
("Per-sample grade for terrain-confound detection"). A 30m rise/run window
smooths out the metre-to-metre altimeter jitter of a barometric device
without blurring the several-hundred-metre grade changes of a real climb or
descent. Coach judgment / engineering default, not a cited value."""

_GRADE_MAX_LOOKAHEAD_SAMPLES = 240
# Bound on how far ahead `_derive_grade` scans for the sample that closes a
# `GRADE_SMOOTHING_M` window before giving up (leaving that sample's grade
# None) -- keeps the scan linear on a stop-and-go ride where distance can
# stay flat for many samples, and a grade measured across a multi-minute
# stopped span would be meaningless anyway.


def _derive_grade(dist_m: list, altitude_m: list) -> list | None:
    """Per-sample road grade as a decimal fraction (0.08 == 8% uphill),
    from a forward `GRADE_SMOOTHING_M` rise/run window. `None` for any
    sample missing distance/altitude, or one that can't close a full window
    within `_GRADE_MAX_LOOKAHEAD_SAMPLES`. Returns `None` (no channel) when
    no sample could be computed. Clamped to +/-45% -- a real bike never
    sustains steeper, so anything past that is altimeter noise."""
    n = len(dist_m)
    grade: list = [None] * n
    computed_any = False
    for i in range(n):
        di, ai = dist_m[i], altitude_m[i]
        if di is None or ai is None:
            continue
        stop = min(n, i + 1 + _GRADE_MAX_LOOKAHEAD_SAMPLES)
        for j in range(i + 1, stop):
            dj, aj = dist_m[j], altitude_m[j]
            if dj is None or aj is None:
                continue
            run = dj - di
            if run >= GRADE_SMOOTHING_M:
                g = (aj - ai) / run
                grade[i] = max(-0.45, min(0.45, g))
                computed_any = True
                break
    return grade if computed_any else None


def _build_series(
    records_raw: list[dict], t0: datetime | None, *, extended: bool = False, terrain: bool = False
) -> dict[str, list] | None:
    """Columnar {t_s, hr, speed_mps, dist_m, lat, lng} series from record
    frames, t_s measured from t0. A channel key is included only if at
    least one sample has a non-None value for it (nulls allowed within an
    included channel, for gaps); returns None if every optional channel is
    entirely empty (e.g. a pool swim whose record frames carry only
    temperature+timestamp).

    `extended=True` (set by `parse_fit` only for FIT sessions whose raw
    sport is `"cycling"` -- see `_is_cycling_sport`) additionally emits
    `power_w`, `cadence_rpm`, `altitude_m`, and a derived `grade` channel
    for the deterministic interval analyzer (`swim_coach.interval_analysis`).
    Gated to cycling because these
    channels drive cycling-specific interval-quality math, and a real kayak
    export DOES carry `enhanced_altitude` on every record -- emitting it
    unconditionally would change that regression fixture's parsed output.
    Swim/kayak/other-sport `.fit` files are unaffected: their series is
    byte-identical to before this feature.

    `terrain=True` (cross-country skiing) emits only `cadence_rpm`,
    `altitude_m` and `grade`. Never `power_w`: `load.session_load` would
    score ski watts against the bike FTP."""
    if t0 is None or not records_raw:
        return None

    t_s: list[float] = []
    hr: list[object] = []
    speed_mps: list[object] = []
    dist_m: list[object] = []
    lat: list[object] = []
    lng: list[object] = []
    power_w: list[object] = []
    cadence_rpm: list[object] = []
    altitude_m: list[object] = []
    any_hr = any_speed = any_dist = any_lat = any_lng = False
    any_power = any_cadence = any_alt = False
    grit: list[object] = []
    flow: list[object] = []
    any_grit = any_flow = False
    prev_t: float | None = None
    prev_dist: float | None = None

    for record in records_raw:
        ts = record["timestamp"]
        if not isinstance(ts, datetime):
            continue
        t = (ts - t0).total_seconds()
        t_s.append(t)

        h = record["heart_rate"]
        hr.append(h)
        any_hr = any_hr or h is not None

        d = record["distance"]
        dist_m.append(d)
        any_dist = any_dist or d is not None

        speed = record["enhanced_speed"]
        if speed is None:
            speed = record["speed"]
        if speed is None and d is not None and prev_dist is not None and prev_t is not None and t > prev_t:
            speed = (d - prev_dist) / (t - prev_t)
        speed_mps.append(speed)
        any_speed = any_speed or speed is not None

        la = _semicircles_to_degrees(record["position_lat"])
        lo = _semicircles_to_degrees(record["position_long"])
        lat.append(la)
        lng.append(lo)
        any_lat = any_lat or la is not None
        any_lng = any_lng or lo is not None

        if extended or terrain:
            c = record.get("cadence")
            cadence_rpm.append(c)
            any_cadence = any_cadence or c is not None
            a = record.get("enhanced_altitude")
            if a is None:
                a = record.get("altitude")
            altitude_m.append(a)
            any_alt = any_alt or a is not None
        if extended:
            p = record.get("power")
            power_w.append(p)
            any_power = any_power or p is not None
            g = record.get("grit")
            grit.append(g)
            any_grit = any_grit or g is not None
            fl = record.get("flow")
            flow.append(fl)
            any_flow = any_flow or fl is not None

        prev_t = t
        if d is not None:
            prev_dist = d

    if not (any_hr or any_speed or any_dist or any_lat or any_lng or any_power or any_cadence or any_alt or any_grit or any_flow):
        return None

    series: dict[str, list] = {"t_s": t_s}
    if any_hr:
        series["hr"] = hr
    if any_speed:
        series["speed_mps"] = speed_mps
    if any_dist:
        series["dist_m"] = dist_m
    if any_lat:
        series["lat"] = lat
    if any_lng:
        series["lng"] = lng
    if any_power:
        series["power_w"] = power_w
    if any_cadence:
        series["cadence_rpm"] = cadence_rpm
    if any_grit:
        series["grit"] = grit  # Garmin MTB dynamics, raw per-record (see swim_coach.mtb_dynamics)
    if any_flow:
        series["flow"] = flow
    if any_alt:
        series["altitude_m"] = altitude_m
        if any_dist:
            grade = _derive_grade(dist_m, altitude_m)
            if grade is not None:
                series["grade"] = grade
    return series


def _device_dynamics(session: dict, jumps_raw: list[dict], t0: datetime | None) -> DeviceDynamics | None:
    """Garmin MTB dynamics from the session totals and `jump` frames; None when the file has none."""
    jumps = [
        JumpRecord(
            offset_s=(j["timestamp"] - t0).total_seconds() if t0 is not None and isinstance(j["timestamp"], datetime) else None,
            distance_m=j["distance"], height_m=j["height"], hang_time_s=j["hang_time"],
            score=j["score"], speed_mps=j["speed"],
        )
        for j in jumps_raw
    ]
    if not jumps and all(v is None for v in session.values()):
        return None
    return DeviceDynamics(
        total_grit=session.get("total_grit"), avg_flow=session.get("avg_flow"),
        jump_count=session.get("jump_count"), jumps=jumps,
    )


def _pool_geometry(sport: Sport, length: object, unit: object) -> tuple[float | None, Literal["yd", "m"] | None]:
    """FIT session `pool_length` (metres) + `pool_length_unit` ('statute' -> yards, else metres);
    pool swims only. Unreadable or missing -> (None, None) so the unit is inferred later."""
    if sport != "swim_pool" or not isinstance(length, (int, float)) or length <= 0:
        return None, None
    statute = str(unit).lower() in ("statute", "1")
    return float(length), "yd" if statute else "m"


def _resolve_temps(session_temps: dict[str, object | None], record_temps: list[float]) -> dict[str, float | None]:
    """avg/min/max degC from the FIT session message, each falling back to the record values."""
    fallback = {
        "avg": sum(record_temps) / len(record_temps) if record_temps else None,
        "min": min(record_temps) if record_temps else None,
        "max": max(record_temps) if record_temps else None,
    }
    out: dict[str, float | None] = {}
    for k in ("avg", "min", "max"):
        v = session_temps.get(k)
        out[f"{k}_temp_c"] = float(v) if isinstance(v, (int, float)) else fallback[k]
    return out


def parse_fit(path: str | Path) -> WorkoutDraft:
    """Parse a Garmin .fit file's session + lap + length + record + event
    data into a WorkoutDraft.

    Field-name assumptions follow the Garmin FIT SDK global profile
    (total_distance, total_timer_time/total_elapsed_time, sport, sub_sport,
    start_time, swim_stroke for session/lap; total_strokes, length_type,
    start_time for length; heart_rate, distance, enhanced_speed/speed,
    position_lat/position_long for record; event/event_type/timer_trigger
    for event). Verified against two real fixtures (see
    tests/unit/fixtures/fit/README.md): a pool swim (length/lap data, no
    HR, no GPS) and a kayak cross-train activity (record-level HR/GPS/
    distance, no lengths). Every field is read defensively (`fallback=None`
    via `_fit_value`) since real device exports vary in which optional
    fields they populate.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"no such file: {path}")

    warnings: list[str] = []
    session_distance: float | None = None
    session_duration_s: float | None = None  # moving/timer time
    session_elapsed_s: float | None = None  # wall-clock time
    session_sport: object | None = None
    session_sub_sport: object | None = None
    session_start_time: object | None = None
    session_avg_hr: int | None = None
    session_max_hr: int | None = None
    session_temps: dict[str, object | None] = {}
    record_temps: list[float] = []
    session_dynamics: dict = {}
    session_pool_length: object | None = None
    session_pool_unit: object | None = None
    jumps_raw: list[dict] = []

    sets: list[WorkoutSet] = []
    laps_raw: list[dict] = []
    lengths_raw: list[dict] = []
    records_raw: list[dict] = []
    events_raw: list[dict] = []

    with fitdecode.FitReader(path) as fit:
        for frame in fit:
            if frame.frame_type != fitdecode.FIT_FRAME_DATA:
                continue
            if frame.name == "session":
                session_distance = _fit_value(frame, "total_distance")
                session_duration_s = _fit_value(frame, "total_timer_time") or _fit_value(
                    frame, "total_elapsed_time"
                )
                session_elapsed_s = _fit_value(frame, "total_elapsed_time")
                session_sport = _fit_value(frame, "sport")
                session_sub_sport = _fit_value(frame, "sub_sport")
                session_start_time = _fit_value(frame, "start_time")
                session_avg_hr = _fit_value(frame, "avg_heart_rate")
                session_max_hr = _fit_value(frame, "max_heart_rate")
                session_temps = {
                    k: _fit_value(frame, f"{k}_temperature") for k in ("avg", "min", "max")
                }
                session_pool_length = _fit_value(frame, "pool_length")
                session_pool_unit = _fit_value(frame, "pool_length_unit")
                session_dynamics = {
                    "total_grit": _fit_value(frame, "total_grit"),
                    "avg_flow": _fit_value(frame, "avg_flow"),
                    "jump_count": _fit_value(frame, "jump_count"),
                }
            elif frame.name == "lap":
                lap_distance = _fit_value(frame, "total_distance")
                lap_time = _fit_value(frame, "total_elapsed_time")
                stroke = _fit_value(frame, "swim_stroke")
                if lap_distance is not None:
                    # Legacy behavior, kept for back-compat: one free-text
                    # WorkoutSet per lap with distance. _build_laps (below)
                    # separately produces the new numeric WorkoutLap list.
                    sets.append(
                        WorkoutSet(
                            distance_m=round(lap_distance),
                            stroke=str(stroke) if stroke is not None else None,
                            description=f"{lap_time:.0f}s" if isinstance(lap_time, (int, float)) else None,
                        )
                    )
                laps_raw.append(
                    {
                        "total_distance": lap_distance,
                        "total_timer_time": _fit_value(frame, "total_timer_time"),
                        "total_elapsed_time": lap_time,
                        "start_time": _fit_value(frame, "start_time"),
                        "avg_heart_rate": _fit_value(frame, "avg_heart_rate"),
                        "max_heart_rate": _fit_value(frame, "max_heart_rate"),
                        "swim_stroke": stroke,
                        "first_length_index": _fit_value(frame, "first_length_index"),
                        "num_lengths": _fit_value(frame, "num_lengths"),
                        # Bike lap-level power (Build I) -- read defensively
                        # like every other field; absent on swim/kayak laps
                        # and on a bike lap with no power meter (see
                        # _build_laps' `extended` gate, which decides
                        # whether this raw value actually reaches
                        # WorkoutLap.avg_power_w).
                        "avg_power": _fit_value(frame, "avg_power"),
                    }
                )
            elif frame.name == "length":
                lengths_raw.append(
                    {
                        "message_index": _fit_value(frame, "message_index"),
                        "start_time": _fit_value(frame, "start_time"),
                        "timestamp": _fit_value(frame, "timestamp"),
                        "total_timer_time": _fit_value(frame, "total_timer_time"),
                        "total_elapsed_time": _fit_value(frame, "total_elapsed_time"),
                        "total_strokes": _fit_value(frame, "total_strokes"),
                        "swim_stroke": _fit_value(frame, "swim_stroke"),
                        "length_type": _fit_value(frame, "length_type"),
                    }
                )
            elif frame.name == "record":
                rec_temp = _fit_value(frame, "temperature")
                if isinstance(rec_temp, (int, float)):
                    record_temps.append(float(rec_temp))
                records_raw.append(
                    {
                        "timestamp": _fit_value(frame, "timestamp"),
                        "heart_rate": _fit_value(frame, "heart_rate"),
                        "distance": _fit_value(frame, "distance"),
                        "enhanced_speed": _fit_value(frame, "enhanced_speed"),
                        "speed": _fit_value(frame, "speed"),
                        "position_lat": _fit_value(frame, "position_lat"),
                        "position_long": _fit_value(frame, "position_long"),
                        # Cycling interval-analyzer channels (emitted into the
                        # series only for cycling -- see _build_series's
                        # `extended` param). Read defensively like every
                        # other field; absent on swim/kayak/older exports.
                        "power": _fit_value(frame, "power"),
                        "cadence": _fit_value(frame, "cadence"),
                        "enhanced_altitude": _fit_value(frame, "enhanced_altitude"),
                        "altitude": _fit_value(frame, "altitude"),
                        "grit": _fit_value(frame, "grit"),
                        "flow": _fit_value(frame, "flow"),
                    }
                )
            elif frame.name == "jump":
                # position_lat/position_long deliberately never read (location is sensitive)
                jumps_raw.append(
                    {
                        "timestamp": _fit_value(frame, "timestamp"),
                        "distance": _fit_value(frame, "distance"),
                        "height": _fit_value(frame, "height"),
                        "hang_time": _fit_value(frame, "hang_time"),
                        "score": _fit_value(frame, "score"),
                        "speed": _fit_value(frame, "enhanced_speed") or _fit_value(frame, "speed"),
                    }
                )
            elif frame.name == "event":
                events_raw.append(
                    {
                        "timestamp": _fit_value(frame, "timestamp"),
                        "event": _fit_value(frame, "event"),
                        "event_type": _fit_value(frame, "event_type"),
                    }
                )

    if session_distance is None:
        warnings.append(
            "no session.total_distance field found; distance_m defaulted to sum of laps"
        )
        session_distance = float(sum(s.distance_m for s in sets))

    if session_duration_s is None:
        warnings.append(
            "no session total_timer_time/total_elapsed_time found; duration_min defaulted to 0"
        )
        session_duration_s = 0.0

    sport = _fit_sport(session_sport, session_sub_sport, warnings)

    t0: datetime | None
    if isinstance(session_start_time, datetime):
        workout_date = session_start_time.date()
        t0 = session_start_time
    else:
        # Intentionally NOT athlete-aware -- see parse_tcx's own comment on
        # its equivalent fallback.
        workout_date = date.today()
        warnings.append("no session.start_time found; date defaulted to today")
        first_record_ts = records_raw[0]["timestamp"] if records_raw else None
        t0 = first_record_ts if isinstance(first_record_ts, datetime) else None

    avg_pace = (
        session_duration_s / (session_distance / 100)
        if sport in _SWIM_SPORTS and session_distance and session_duration_s
        else None
    )
    duration_min = _floor_duration_min(
        round(session_duration_s / 60, 1),
        warnings,
        "session duration is 0; duration_min floored to satisfy the Workout schema",
    )

    pool_length_m, pool_unit = _pool_geometry(sport, session_pool_length, session_pool_unit)

    # Computed here (moved ahead of its original position below) so both
    # _build_laps' avg_power_w extraction and _build_series' extended=
    # power/cadence/altitude channels share the exact same cycling gate --
    # one predicate, not two independently-drifting checks.
    is_cycling = _is_cycling_sport(session_sport)
    is_ski = sport == "xc_ski"
    laps = _build_laps(laps_raw, t0, sport=sport, extended=is_cycling)
    lengths, idle_pauses = _build_lengths(lengths_raw, laps_raw, t0)
    timer_pauses = _build_timer_pauses(events_raw, t0)
    gap_pauses = _build_gap_pauses(records_raw, t0)
    series = _build_series(records_raw, t0, extended=is_cycling, terrain=is_ski)
    stationary = _stationary_pauses(series) if series is not None and (is_cycling or is_ski) else []
    pauses = _merge_pauses(timer_pauses, gap_pauses, idle_pauses, stationary)
    avg_speed_mps = (
        session_distance / session_duration_s
        if session_distance and session_duration_s
        else None
    )
    detail = _sport_detail(session_sport, session_sub_sport, sport, avg_speed_mps, warnings)
    # A4: the real FIT session start-time, when the device actually recorded
    # one -- NOT `t0` above, which also falls back to the first record's
    # timestamp when session.start_time is missing. `started_at` is
    # specifically "did the FIT file give us a real session start time,"
    # so it stays None in that fallback case rather than silently
    # borrowing a different (looser) signal.
    started_at = session_start_time if isinstance(session_start_time, datetime) else None

    return WorkoutDraft(
        date=workout_date,
        sport=sport,
        source="fit",
        distance_m=round(session_distance),
        duration_min=duration_min,
        avg_pace_s_per_100m=avg_pace,
        pool_length_m=pool_length_m,
        pool_unit=pool_unit,
        sets=sets,
        raw_ref=str(path),
        warnings=warnings,
        avg_hr=session_avg_hr,
        max_hr=session_max_hr,
        **_resolve_temps(session_temps, record_temps),
        laps=laps,
        lengths=lengths,
        pauses=pauses,
        series=series,
        elapsed_min=session_elapsed_s / 60 if session_elapsed_s is not None else None,
        sport_detail=detail,
        discipline=ski_discipline_for(session_sub_sport) if is_ski else None,
        started_at=started_at,
        device_dynamics=_device_dynamics(session_dynamics, jumps_raw, t0),
    )


# --- shared extension -> parser dispatch table -------------------------------------------
# The single source of truth for "which file extensions this system can
# ingest," keyed lowercase-with-dot. Both `cli.py`'s `ingest` subcommand and
# the backend's `POST /api/workouts/ingest` route (Phase 3, athlete-facing
# upload) dispatch through this same table rather than each keeping their own
# copy, so adding/removing a supported extension is a one-line change in one
# place.
PARSERS_BY_EXTENSION: dict[str, Callable[[str | Path], WorkoutDraft]] = {
    ".tcx": parse_tcx,
    ".csv": parse_csv,
    ".fit": parse_fit,
}
