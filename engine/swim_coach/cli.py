"""Command-line entry point for the swim-coach engine.

Invocable as `python -m swim_coach.cli <command> ...` (or `python -m
swim_coach`, via `__main__.py`). Every command prints exactly one JSON
object to stdout and returns a process exit code: 0 on success, non-zero on
failure (errors are also JSON: `{"error": ..., ...}`), never a bare
traceback or HTML.

Skills/agents shell out to this module -- see ROADMAP.md "Engine CLI" --
and must never hand-compute zones/volumes/dates in chat; this is the only
place that logic runs.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import get_args
from uuid import UUID, uuid4

import yaml
from pydantic import ValidationError

from swim_coach.event_groups import effective_target, find_event
from swim_coach.feasibility import acknowledge, goal_feasibility, history_from_records
from swim_coach.goals import add_goal
from swim_coach.formatting import iso_week_str
from swim_coach.adapt import adapt_week
from swim_coach.analysis import build_analysis_context
from swim_coach.analytics import CARDIAC_DRIFT_FLAG_PCT
from swim_coach.athlete_time import athlete_today
from swim_coach.load_ramp import season_weekly_loads
from swim_coach.load import (
    acute_chronic_ratio,
    compute_compliance,
    ctl_atl_tsb_series,
    daily_loads,
    monotony,
    recent_tss_per_hour as _recent_tss_per_hour,
    recent_weekly_hours as _recent_weekly_hours,
    weekly_volume_m,
    wellness_trend,
)
from swim_coach.library_cards import content_hash as card_content_hash
from swim_coach.library_cards import section_text as card_section_text
from swim_coach.library_cards import topic_sections
from swim_coach.library_review import (
    MECHANICAL,
    NEEDS_JUDGMENT,
    all_item_ids,
    find_markers,
    mark_index_reviewed,
    render_html,
    render_text,
    scan_file,
    scan_library,
    sort_for_review,
    strip_marker,
)
from swim_coach.models import (
    Athlete,
    Event,
    Feedback,
    Goal,
    HealthStatus,
    MacroPlan,
    Session,
    Sport,
    ThresholdRecord,
    Wellness,
    WeekPlan,
    Workout,
)
from swim_coach.parse_coach_text import parse_coach_text
from swim_coach.parse_files import (
    PARSERS_BY_EXTENSION,
    WorkoutDraft,
    backfill_cross_train_sport,
    backfill_sport_detail,
    parse_fit,
)
from swim_coach.plan import generate_week, scaffold_macro
from swim_coach.plan_check import check_macro
from swim_coach.season_review import season_review
from swim_coach.lever_read import read_levers
from swim_coach.progression import ProgressionRead, build_ledger
from swim_coach.workout_builders import compile_workout
from swim_coach.progression_check import build_progression_inputs, check_week_progression
from swim_coach.projection import (
    TrainingScenario,
    compare_scenarios,
    project_macro,
    project_scenario,
    split_load_per_hour,
)
from swim_coach.provision import provision_athlete
from swim_coach.quality import match_workout_to_session, workout_quality
from swim_coach.research_queue import (
    ResearchQueueError,
    dismiss,
    list_open_research_questions,
    resolve,
)
from swim_coach.store import FileStore, StoreInterface
from swim_coach.zones import css_from_test, zone_table


def parse_time_to_s(value: str) -> float:
    """Parse a CSS test time given as 'MM:SS[.f]' or plain seconds into seconds."""
    value = value.strip()
    if ":" in value:
        minutes_str, seconds_str = value.split(":", 1)
        return int(minutes_str) * 60 + float(seconds_str)
    return float(value)


def _load_yaml_file(path: Path) -> dict | list | None:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _error(message: str, **extra: object) -> int:
    print(json.dumps({"error": message, **extra}))
    return 1


def _error_from_exception(path: Path, exc: Exception) -> int:
    return _error(str(exc), file=str(path))


def _error_label(store: StoreInterface, slug: str, relative: str) -> str:
    """Human-readable path/label for an error message about `slug`'s
    `relative` file, for the `_error_from_exception` call sites that used to
    reach into `store.base_dir` directly. Returns the real on-disk path for a
    `FileStore`; falls back to a plain "slug/relative" string for any other
    store (e.g. `DbStore`, which has no `base_dir`) so error reporting never
    crashes with `AttributeError` just because STORE_BACKEND=db is set."""
    if isinstance(store, FileStore):
        return str(store.base_dir / slug / relative)
    return f"{slug}/{relative}"


def _validate_dir(directory: Path, model_cls, label: str, counts: dict) -> int | None:
    """Validate every *.yaml file in `directory` against `model_cls`.

    Returns None on success (with counts[label] set), or an int exit code
    (from _error_from_exception) on the first failure.
    """
    count = 0
    if directory.exists():
        for path in sorted(directory.glob("*.yaml")):
            try:
                model_cls.model_validate(_load_yaml_file(path))
            except Exception as exc:  # noqa: BLE001 - report, don't crash
                return _error_from_exception(path, exc)
            count += 1
    counts[label] = count
    return None


def _cmd_validate(args: argparse.Namespace, store: StoreInterface) -> int:
    slug = args.athlete
    counts: dict[str, int] = {}

    try:
        store.load_athlete(slug)
        counts["athlete"] = 1
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    try:
        counts["events"] = len(store.load_events(slug))
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "events.yaml"), exc)

    try:
        macro = store.load_macro(slug)
        counts["macro"] = 1 if macro is not None else 0
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "plan/macro.yaml"), exc)

    if isinstance(store, FileStore):
        # Directory-glob validation of raw weeks/workouts/wellness YAML files
        # is inherently a FileStore-tree concern (there's no directory to
        # glob against a DbStore, and CLAUDE.md's own "validate before
        # committing" rule is about the local tree anyway) -- report zero
        # counts for a non-FileStore backend rather than reach for a
        # base_dir that doesn't exist.
        athlete_dir = store.base_dir / slug
        rc = _validate_dir(athlete_dir / "plan" / "weeks", WeekPlan, "weeks", counts)
        if rc is not None:
            return rc
        rc = _validate_dir(athlete_dir / "logs" / "workouts", Workout, "workouts", counts)
        if rc is not None:
            return rc
        rc = _validate_dir(athlete_dir / "logs" / "wellness", Wellness, "wellness", counts)
        if rc is not None:
            return rc
        # health-status: the durable injury/illness log (backend/
        # health-status-record build) -- same directory-glob validation as
        # wellness/workouts above, so a malformed health-status YAML is
        # caught by `validate` before it's committed, same as every other
        # athlete-data log this command already covers.
        rc = _validate_dir(athlete_dir / "logs" / "health-status", HealthStatus, "health_status", counts)
        if rc is not None:
            return rc
        # threshold-records: the durable, dated, per-sport threshold log
        # (threshold-history build) -- same directory-glob validation as
        # health-status above.
        rc = _validate_dir(
            athlete_dir / "logs" / "threshold-records", ThresholdRecord, "threshold_records", counts
        )
        if rc is not None:
            return rc
    else:
        counts["weeks"] = 0
        counts["workouts"] = 0
        counts["wellness"] = 0
        counts["health_status"] = 0
        counts["threshold_records"] = 0

    print(json.dumps({"athlete": slug, "counts": counts}))
    return 0


def _cmd_zones(args: argparse.Namespace, store: StoreInterface) -> int:
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    if bool(args.test_400) != bool(args.test_200):
        return _error("--test-400 and --test-200 must be provided together")

    if args.test_400 and args.test_200:
        try:
            t400 = parse_time_to_s(args.test_400)
            t200 = parse_time_to_s(args.test_200)
            css = css_from_test(t400, t200)
        except ValueError as exc:
            return _error(str(exc))
    else:
        if athlete.css_pace_s_per_100m is None:
            return _error("athlete has no css_pace_s_per_100m and no test times were given")
        css = athlete.css_pace_s_per_100m

    table = zone_table(css)

    if args.write:
        athlete.css_pace_s_per_100m = css
        athlete.zones = table
        store.save_athlete(athlete)

    print(json.dumps({"athlete": slug, "css_pace_s_per_100m": css, "zones": table}))
    return 0


def _cmd_scaffold_macro(args: argparse.Namespace, store: StoreInterface) -> int:
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    try:
        events = store.load_events(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "events.yaml"), exc)

    event = find_event(events, args.event)
    if event is None:
        return _error(f"no event matching {args.event!r}")
    event = effective_target(event, events)

    # `athlete` loaded above -- an omitted `--start` defaults to this
    # athlete's own local today (`athlete_today`, honoring `Athlete.
    # timezone` when set) rather than server-UTC `date.today()`.
    start = date.fromisoformat(args.start) if args.start else athlete_today(athlete)

    if args.current_volume is None:
        return _error(
            "--current-volume is required (deriving it from logged history "
            "isn't implemented yet -- that lands with load.py)"
        )

    try:
        macro = scaffold_macro(
            athlete, event, start, args.current_volume, args.peak_volume
        )
    except ValueError as exc:
        return _error(str(exc))

    store.save_macro(slug, macro)
    print(
        json.dumps(
            {
                "athlete": slug,
                "event": event.name,
                "blocks": [
                    {
                        "name": block.name,
                        "start_date": block.start_date.isoformat(),
                        "end_date": block.end_date.isoformat(),
                        "weekly_volume_target_m": block.weekly_volume_target_m,
                        "focus": block.focus,
                    }
                    for block in macro.blocks
                ],
            }
        )
    )
    return 0


def _event_for_macro(store: StoreInterface, slug: str, macro) -> Event | None:
    """Look up the macro's Event, or `None` if it can't be found (e.g.
    deleted from events.yaml after the macro was scaffolded) -- never let a
    lookup miss crash plan-week. `_cmd_plan_week` derives `event_format`
    from the result (defaulting to `"single_day"`, also Event's own model
    default) and forwards the full `Event` to `generate_week` so its
    optional race-week-checklist gating (active/priority "A"/final taper
    week) has what it needs -- see `generate_week`'s own docstring."""
    try:
        events = store.load_events(slug)
    except Exception:  # noqa: BLE001
        return None
    for event in events:
        if event.id == macro.event_id:
            return event
    return None


def _cmd_plan_week(args: argparse.Namespace, store: StoreInterface) -> int:
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    try:
        macro = store.load_macro(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "plan/macro.yaml"), exc)
    if macro is None:
        return _error("no macro plan for this athlete; run scaffold-macro first")

    try:
        year_str, week_str = args.week.split("-W")
        week_start = date.fromisocalendar(int(year_str), int(week_str), 1)
    except (ValueError, IndexError):
        return _error(f"invalid --week {args.week!r}; expected format 'YYYY-Wnn'")

    existing = store.load_week(slug, args.week)
    if existing is not None and not existing.draft and not args.force:
        return _error(
            f"week {args.week} already exists and is not a draft; pass --force to overwrite"
        )

    event = _event_for_macro(store, slug, macro)
    event_format = event.event_format if event is not None else "single_day"
    # `primary_sport`/`ftp_watts` read straight off `event.primary_sport`
    # (never derived from `target_metric` -- see `Event.primary_sport`'s own
    # comment). threshold-history build, real audit finding: this call site
    # previously passed neither at all, so `plan-week` on a bike-primary
    # macro silently generated a full swim week (pool placeholders,
    # long-swim ladder) instead of real bike sessions.
    primary_sport = event.primary_sport if event is not None else "swim"
    ftp_watts = athlete.ftp_watts if primary_sport == "bike" else None
    try:
        week = generate_week(
            athlete,
            macro,
            args.week,
            week_start,
            event_format=event_format,
            event=event,
            primary_sport=primary_sport,
            ftp_watts=ftp_watts,
        )
    except ValueError as exc:
        return _error(str(exc))

    store.save_week(slug, week)
    print(
        json.dumps(
            {
                "athlete": slug,
                "iso_week": week.iso_week,
                "meso_block": week.meso_block,
                "focus": week.focus,
                "target_volume_m": week.target_volume_m,
                "sessions": [
                    {
                        "date": session.date.isoformat(),
                        "sport": session.sport,
                        "source": session.source,
                        "distance_m": session.distance_m,
                        "duration_min": session.duration_min,
                        "purpose": session.purpose,
                    }
                    for session in week.sessions
                ],
            }
        )
    )
    return 0


def _cmd_summarize(args: argparse.Namespace, store: StoreInterface) -> int:
    """Compact JSON training-load/wellness/compliance rollup over the
    trailing `--weeks` weeks (default 4), ending at `--as-of` (default
    today). Reused by `/adapt`'s Sunday ritual and, per ROADMAP.md, by
    Phase 2's chat context assembler.
    """
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    if args.as_of:
        try:
            as_of = date.fromisoformat(args.as_of)
        except ValueError:
            return _error(f"invalid --as-of {args.as_of!r}; expected 'YYYY-MM-DD'")
    else:
        # `athlete` loaded above -- an omitted `--as-of` defaults to this
        # athlete's own local today (`athlete_today`, honoring `Athlete.
        # timezone` when set) rather than server-UTC `date.today()`.
        as_of = athlete_today(athlete)

    weeks = args.weeks
    as_of_monday = as_of - timedelta(days=as_of.weekday())
    week_starts = [as_of_monday - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    span_start = week_starts[0]
    span_end = as_of_monday + timedelta(days=6)

    workouts = store.list_workouts(slug)
    wellness = store.list_wellness(slug)

    volume_by_week = {iso_week_str(ws): weekly_volume_m(workouts, ws) for ws in week_starts}

    # `athlete`/`wellness` unlock the HR-TRIMP (tier 2) and swim pace-IF
    # (tier 3) fallbacks for workouts with no logged RPE -- see
    # `load.daily_loads`'s docstring. Without them this would silently
    # fall back to tiers 1/4 only for every RPE-less workout.
    loads = daily_loads(workouts, athlete=athlete, wellness=wellness)
    window_loads = {d: v for d, v in loads.items() if span_start <= d <= span_end}
    monotony_value = monotony(window_loads)
    load_ratio = acute_chronic_ratio(workouts, as_of, athlete=athlete, wellness=wellness)

    window_wellness = [w for w in wellness if span_start <= w.date <= span_end]
    trend = wellness_trend(window_wellness)

    planned_sessions = []
    for ws in week_starts:
        week_plan = store.load_week(slug, iso_week_str(ws))
        if week_plan is not None:
            planned_sessions.extend(week_plan.sessions)
    window_workouts = [w for w in workouts if span_start <= w.date <= span_end]
    compliance_pct = (
        compute_compliance(planned_sessions, window_workouts, athlete) if planned_sessions else None
    )

    print(
        json.dumps(
            {
                "athlete": slug,
                "as_of": as_of.isoformat(),
                "weeks": weeks,
                "volume_m": volume_by_week,
                "srpe_load_by_day": {d.isoformat(): v for d, v in sorted(window_loads.items())},
                "load_ratio_7d_28d": load_ratio,
                "monotony": monotony_value,
                "wellness_trend": [[d.isoformat(), v] for d, v in trend],
                "compliance_pct": compliance_pct,
            }
        )
    )
    return 0


def _cmd_adapt(args: argparse.Namespace, store: StoreInterface) -> int:
    """Run the deterministic adaptation draft for `--week` and write it as a
    draft WeekPlan (`draft: true`) -- see `swim_coach.adapt.adapt_week`.
    Refuses to overwrite an existing non-draft week without `--force`."""
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    try:
        macro = store.load_macro(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "plan/macro.yaml"), exc)
    if macro is None:
        return _error("no macro plan for this athlete; run scaffold-macro first")

    try:
        events = store.load_events(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "events.yaml"), exc)
    event = next((e for e in events if e.id == macro.event_id), None)
    if event is None:
        return _error(f"macro's event_id {macro.event_id} not found in events.yaml")

    try:
        year_str, week_str = args.week.split("-W")
        week_start = date.fromisocalendar(int(year_str), int(week_str), 1)
    except (ValueError, IndexError):
        return _error(f"invalid --week {args.week!r}; expected format 'YYYY-Wnn'")

    existing = store.load_week(slug, args.week)
    if existing is not None and not existing.draft and not args.force:
        return _error(
            f"week {args.week} already exists and is not a draft; pass --force to overwrite"
        )

    current_week_start = week_start - timedelta(days=7)
    current_iso = iso_week_str(current_week_start)
    current_week = store.load_week(slug, current_iso)
    if current_week is None:
        return _error(
            f"no existing week plan for {current_iso!r} (the week before --week) to adapt from"
        )

    workouts = store.list_workouts(slug)
    wellness = store.list_wellness(slug)
    as_of = week_start - timedelta(days=1)

    # `primary_sport` read straight off `event.primary_sport` -- NOT derived
    # from `target_metric`. threshold-history build, real audit finding:
    # this used to be `"bike" if event.target_metric != "distance_m" else
    # "swim"`, which conflates UNITS (what target_metric describes) with
    # SPORT -- invisible only while bike was the sole non-swim sport and
    # happened to always use `duration_min`. A future running event
    # (running is typically ALSO distance-based, e.g. a 5K) would have been
    # misidentified as "swim" under that inference. See
    # `Event.primary_sport`'s own comment. `ftp_watts` comes straight off
    # the athlete profile (same field `.zwo` export already reads), only
    # meaningful for a bike-primary event -- PR #167 red-team review,
    # Finding 1 (must-fix): without a real `primary_sport` passed through at
    # all, `adapt_week`'s internal baseline call always defaulted to
    # `primary_sport="swim"`, silently substituting a full swim week for a
    # bike-primary athlete's real cut/advance draft.
    primary_sport = event.primary_sport
    ftp_watts = athlete.ftp_watts if primary_sport == "bike" else None
    try:
        week = adapt_week(
            athlete,
            event,
            macro,
            args.week,
            week_start,
            current_week,
            workouts,
            wellness,
            as_of,
            days_since_last_milestone=args.days_since_last_milestone,
            primary_sport=primary_sport,
            ftp_watts=ftp_watts,
        )
    except ValueError as exc:
        return _error(str(exc))

    store.save_week(slug, week)
    print(
        json.dumps(
            {
                "athlete": slug,
                "iso_week": week.iso_week,
                "draft": week.draft,
                "target_volume_m": week.target_volume_m,
                "rationale": json.loads(week.adaptation_rationale),
            }
        )
    )
    return 0


def _cmd_check_macro(args: argparse.Namespace, store: StoreInterface) -> int:
    """Red-team a coach-authored macro plan and print the report
    (`swim_coach.plan_check.check_macro`) -- advisory only, never clamps or
    edits the plan on disk. `--plan-file` checks a draft YAML `MacroPlan`
    (e.g. one the coach hasn't saved yet) instead of the athlete's stored
    macro -- useful for the coach skill to preview a plan before it's
    committed."""
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    if args.plan_file:
        path = Path(args.plan_file)
        try:
            plan = MacroPlan.model_validate(_load_yaml_file(path))
        except Exception as exc:  # noqa: BLE001
            return _error_from_exception(path, exc)
    else:
        try:
            plan = store.load_macro(slug)
        except Exception as exc:  # noqa: BLE001
            return _error_from_exception(_error_label(store, slug, "plan/macro.yaml"), exc)
        if plan is None:
            return _error("no macro plan for this athlete; run scaffold-macro first, or pass --plan-file")

    try:
        events = store.load_events(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "events.yaml"), exc)

    as_of = date.fromisoformat(args.as_of) if args.as_of else athlete_today(athlete)
    workouts = store.list_workouts(slug)
    wellness = store.list_wellness(slug)
    loads = daily_loads(workouts, athlete=athlete, wellness=wellness)
    series = ctl_atl_tsb_series(loads)
    current_ctl = series[-1][1] if series else 0.0
    current_atl = series[-1][2] if series else None
    recent_weekly_hours = _recent_weekly_hours(workouts, as_of)
    tss_per_hour = _recent_tss_per_hour(workouts, as_of, athlete=athlete, wellness=wellness)

    report = check_macro(
        plan,
        athlete,
        current_ctl=current_ctl,
        current_atl=current_atl,
        recent_weekly_hours=recent_weekly_hours,
        recent_tss_per_hour=tss_per_hour,
        weekly_training_loads=season_weekly_loads(workouts, athlete, wellness, as_of),
        events=events,
        today=as_of,
    )
    print(json.dumps({"athlete": slug, "as_of": as_of.isoformat(), **report.to_dict()}))
    return 0


def _cmd_season_review(args: argparse.Namespace, store: StoreInterface) -> int:
    """Print the deterministic `season_review` for [--start, --end] as JSON (IDEA 010 Phase 2)."""
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)
    try:
        start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
        review = season_review(athlete, store, start, end)
    except ValueError as exc:
        return _error(str(exc))
    print(json.dumps(review.model_dump(mode="json")))
    return 0


def _macro_week_for(store: StoreInterface, slug: str, iso_week: str):
    """The stored macro row for `iso_week` (YYYY-Wnn), or None."""
    macro = store.load_macro(slug)
    year, week_no = iso_week.split("-W")
    monday = date.fromisocalendar(int(year), int(week_no), 1)
    return next((w for w in macro.weeks if w.week_start == monday), None) if macro else None


def _read_json(read: ProgressionRead, athlete, compile_candidates: bool) -> dict:
    """One read as JSON: the dose fields, the reference rung, the candidates (rung and change, plus the
    compiled workout summary when `compile_candidates`), the rebase read and the retest flag."""
    out = read.model_dump(mode="json", exclude={"reference"})
    out["reference_rung"] = read.shape.describe() if read.shape else None
    for candidate, data in zip(read.candidates, out["candidates"]):
        if compile_candidates and candidate.shape is not None:
            compiled = compile_workout(candidate.shape.to_intent(), athlete)
            data["compiled"] = {
                "duration_min": compiled.duration_min, "distance_m": compiled.distance_m,
                "dose": compiled.dose.model_dump(mode="json") if compiled.dose else None,
                "adjustments": compiled.adjustments,
            }
    return out


def _cmd_progression(args: argparse.Namespace, store: StoreInterface) -> int:
    """Print the athlete's per-kind progression reads (with the lever view: reference shape, one-lever
    candidates, threshold rebase, retest flag; `--compile` adds each candidate's built workout), the
    week's stimulus review and, when that week has a plan, the advisory findings
    (`swim_coach.progression_check`)."""
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)
    as_of = date.fromisoformat(args.as_of) if args.as_of else athlete_today(athlete)
    iso_week = args.week or iso_week_str(as_of)
    weeks = [w for w in (store.load_week(slug, i) for i in store.list_week_ids(slug)) if w is not None]
    week = next((w for w in weeks if w.iso_week == iso_week), None)
    workouts, wellness = store.list_workouts(slug), store.list_wellness(slug)
    thresholds = store.list_threshold_records(slug)
    out: dict = {"athlete": slug, "as_of": as_of.isoformat(), "week": iso_week, "review": None, "findings": []}
    if week is None:
        ledger = build_ledger(workouts, weeks, wellness, athlete, as_of=as_of, thresholds=thresholds)
        reads = read_levers(ledger, athlete, as_of=as_of)
    else:
        inputs = build_progression_inputs(workouts, weeks, wellness, athlete, week, as_of=as_of, thresholds=thresholds)
        reads = inputs.reads
        out["review"] = inputs.review.model_dump(mode="json") if inputs.review else None
        findings = check_week_progression(week, athlete, reads=reads, review=inputs.review, ledger=inputs.ledger,
                                          macro_week=_macro_week_for(store, slug, iso_week), as_of=as_of)
        out["findings"] = [f.model_dump(mode="json") for f in findings]
    out["reads"] = [_read_json(r, athlete, args.compile) for r in reads]
    print(json.dumps(out))
    return 0


def _parse_scenario(spec: str) -> TrainingScenario:
    """`name:days:hours[:hard_sessions]` -> TrainingScenario."""
    parts = spec.split(":")
    if not 3 <= len(parts) <= 4:
        raise ValueError(f"scenario {spec!r} must look like name:days:hours[:hard]")
    fields: dict = {"name": parts[0], "days_per_week": int(parts[1]), "hours_per_week": float(parts[2])}
    if len(parts) == 4:
        fields["hard_sessions_per_week"] = int(parts[3])
    return TrainingScenario(**fields)


def _with_taper(scenario: TrainingScenario, spec: str | None) -> TrainingScenario:
    """Apply a `weeks:reduction` taper (the last `weeks` of the horizon) to a scenario."""
    if spec is None:
        return scenario
    weeks, _, reduction = spec.partition(":")
    if not reduction:
        raise ValueError(f"taper {spec!r} must look like weeks:reduction")
    return TrainingScenario(
        **{**scenario.model_dump(), "taper_weeks": int(weeks), "taper_reduction": float(reduction)}
    )


def _cmd_project(args: argparse.Namespace, store: StoreInterface) -> int:
    """Compare hypothetical training scenarios (and optionally the stored macro) on projected
    load and freshness -- `swim_coach.projection`; prints one JSON comparison, writes nothing."""
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
        events = store.load_events(slug)
        scenarios = [_with_taper(_parse_scenario(spec), args.taper) for spec in args.scenario]
    except Exception as exc:  # noqa: BLE001
        return _error(f"scenario or athlete data invalid: {exc}")
    as_of = athlete_today(athlete)
    start = as_of - timedelta(days=as_of.weekday())
    end = date.fromisoformat(args.until) if args.until else start + timedelta(weeks=args.weeks) - timedelta(days=1)
    workouts = store.list_workouts(slug)
    wellness = store.list_wellness(slug)
    series = ctl_atl_tsb_series(daily_loads(workouts, athlete=athlete, wellness=wellness))
    common = dict(
        current_ctl=series[-1][1] if series else 0.0,
        current_atl=series[-1][2] if series else None,
        start=start,
        end=end,
        events=events,
        recent_weekly_hours=_recent_weekly_hours(workouts, as_of),
        recent_tss_per_hour=_recent_tss_per_hour(workouts, as_of, athlete=athlete, wellness=wellness),
        today=as_of,
    )
    split = split_load_per_hour(workouts, as_of, athlete=athlete, wellness=wellness)
    rates = {"tss_per_hour_easy": split[0], "tss_per_hour_hard": split[1]} if split else {}
    try:
        projections = [project_scenario(s, athlete, **common, **rates) for s in scenarios]
        if args.include_current_plan:
            macro = store.load_macro(slug)
            if macro is None:
                return _error("no macro plan for this athlete; drop --include-current-plan")
            projections.insert(0, project_macro(macro, athlete, **common))
        comparison = compare_scenarios(projections)
    except ValueError as exc:
        return _error(str(exc))
    print(
        json.dumps(
            {
                "athlete": slug,
                "as_of": as_of.isoformat(),
                "comparison": comparison.model_dump(mode="json"),
                "projections": [p.to_summary() for p in projections],
            }
        )
    )
    return 0


def _cmd_parse_coach_text(args: argparse.Namespace, store: StoreInterface) -> int:
    slug = args.athlete
    path = Path(args.file)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return _error(str(exc), file=str(path))

    # This is exactly the "evening workout confused as tomorrow" scenario
    # this whole build exists to fix: the pool coach hands out today's
    # workout text after practice, often in the evening -- an omitted
    # `--date` must default to this athlete's own local today
    # (`athlete_today`, honoring `Athlete.timezone` when set), not
    # server-UTC `date.today()`, which can already read "tomorrow" by the
    # time an evening practice ends.
    if args.date:
        day = date.fromisoformat(args.date)
    else:
        try:
            athlete = store.load_athlete(slug)
        except Exception as exc:  # noqa: BLE001
            return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)
        day = athlete_today(athlete)

    # Save the verbatim text BEFORE parsing (CLAUDE.md: "Coach text is
    # saved verbatim to logs/coach-texts/ BEFORE any parsing").
    try:
        saved_path = store.save_coach_text(slug, day, text, force=args.force)
    except FileExistsError as exc:
        return _error(str(exc))

    result = parse_coach_text(text)
    output = {"athlete": slug, "saved_to": saved_path}
    output.update(result.model_dump(mode="json"))
    print(json.dumps(output))
    return 0


def _analytics_summary_text(analytics) -> str:
    """Short human-readable line for a WorkoutAnalytics -- drift, splits,
    pauses, SWOLF when present. Used by both `ingest` and `analyze`."""
    if analytics is None:
        return "no analytics available"
    parts: list[str] = []
    if analytics.cardiac_drift_pct is not None:
        flag = " [flagged]" if analytics.cardiac_drift_pct >= CARDIAC_DRIFT_FLAG_PCT else ""
        parts.append(f"cardiac drift {analytics.cardiac_drift_pct:+.1f}%{flag}")
    if analytics.split_label is not None:
        parts.append(
            f"{analytics.split_label} split "
            f"({analytics.first_half_pace_s_per_100m:.1f}s -> "
            f"{analytics.second_half_pace_s_per_100m:.1f}s per 100m)"
        )
    if analytics.pause_count:
        parts.append(f"{analytics.pause_count} pause(s) totaling {analytics.pause_total_min:.1f}min")
    else:
        parts.append("no pauses detected")
    if analytics.swolf_degradation_pct is not None:
        parts.append(
            f"SWOLF {analytics.swolf_first_quarter:.1f} -> {analytics.swolf_last_quarter:.1f} "
            f"({analytics.swolf_degradation_pct:+.1f}%)"
        )
    return "; ".join(parts) if parts else "no analytics available"


def _build_workout_from_draft(draft: WorkoutDraft, athlete_id, *, raw_ref: str | None) -> Workout:
    return draft.to_workout(athlete_id=athlete_id, raw_ref=raw_ref).model_copy(update={"analytics": None})


def _cmd_ingest(args: argparse.Namespace, store: StoreInterface) -> int:
    slug = args.athlete
    path = Path(args.file)
    parser_fn = PARSERS_BY_EXTENSION.get(path.suffix.lower())
    if parser_fn is None:
        return _error(
            f"unsupported file extension {path.suffix!r}; expected one of "
            f"{sorted(PARSERS_BY_EXTENSION)}"
        )

    try:
        draft = parser_fn(path)
    except (OSError, ValueError) as exc:
        return _error(str(exc), file=str(path))

    if args.date:
        draft.date = date.fromisoformat(args.date)
    if args.rpe is not None:
        draft.rpe = args.rpe
    if args.sport:
        draft.sport = args.sport

    draft_dump = draft.model_dump(mode="json")
    # `series` (a per-record time-series payload -- thousands of samples for
    # a multi-hour .fit) is never printed: it's an ingest-time-only value,
    # not part of the CLI's JSON summary contract, and would dwarf every
    # other command's output.
    draft_dump.pop("series", None)
    output: dict[str, object] = {"athlete": slug, **draft_dump}

    if args.save:
        try:
            athlete = store.load_athlete(slug)
        except Exception as exc:  # noqa: BLE001
            return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)
        draft.fill_usual_discipline(athlete)
        output["discipline"] = draft.discipline

        try:
            workout = _build_workout_from_draft(draft, athlete.id, raw_ref=draft.raw_ref)
        except ValidationError as exc:
            return _error(str(exc))

        # Only copy/persist once validation above succeeded -- an invalid
        # draft (e.g. bad --rpe) must not leave an orphaned raw-file copy or
        # sidecar with no corresponding saved Workout.
        try:
            raw_ref = store.save_raw_file(slug, path)
        except FileExistsError as exc:
            return _error(str(exc))
        workout.raw_ref = raw_ref

        series_ref = None
        if draft.series is not None:
            series_ref = store.save_series(slug, workout.date, workout.sport, workout.id, draft.series)
        workout.series_ref = series_ref

        ctx = build_analysis_context(store, slug, workout, series=draft.series, elapsed_min=draft.elapsed_min)
        workout.analytics = workout.analyze(ctx)

        store.save_workout(slug, workout)
        output["saved"] = True
        output["workout_id"] = str(workout.id)
        output["raw_ref"] = raw_ref
        output["series_ref"] = series_ref
        output["analytics"] = workout.analytics.model_dump(mode="json")
        output["summary"] = _analytics_summary_text(workout.analytics)
    else:
        output["saved"] = False

    print(json.dumps(output))
    return 0


def _cmd_analyze(args: argparse.Namespace, store: StoreInterface) -> int:
    """Re-parse a workout's already-ingested raw .fit file and recompute
    laps/lengths/pauses/series/analytics in place -- for when analytics.py's
    math changes after the original ingest, or Slice-1 ships after some
    workouts were already logged. Never deletes a workout file; a workout
    with no raw_ref, a missing raw file, or a non-.fit raw file is reported
    as skipped, not an error."""
    slug = args.athlete
    try:
        store.load_athlete(slug)  # fail early if the athlete is missing
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    workouts = store.list_workouts(slug)
    if args.workout_id:
        query = args.workout_id.strip().lower()
        targets = [w for w in workouts if str(w.id).lower().startswith(query)]
        if not targets:
            return _error(f"no workout matching id {args.workout_id!r}")
    else:
        targets = [w for w in workouts if w.raw_ref]

    results = []
    for workout in targets:
        entry: dict[str, object] = {"workout_id": str(workout.id), "date": workout.date.isoformat()}
        if not workout.raw_ref:
            entry["skipped"] = "no raw_ref on this workout"
            results.append(entry)
            continue
        raw_path = Path(workout.raw_ref)
        if not raw_path.exists():
            entry["skipped"] = f"raw file missing: {raw_path}"
            results.append(entry)
            continue
        if raw_path.suffix.lower() != ".fit":
            entry["skipped"] = f"not a .fit file: {raw_path}"
            results.append(entry)
            continue

        try:
            draft = parse_fit(raw_path)
        except (OSError, ValueError) as exc:
            entry["skipped"] = f"parse error: {exc}"
            results.append(entry)
            continue

        # Recompute the analytics-related fields only -- id/date/sport/rpe/
        # notes/planned_session_id/sets (and distance_m/duration_min/
        # avg_pace_s_per_100m/source/raw_ref) stay exactly as already
        # persisted from the original ingest.
        workout.avg_hr = draft.avg_hr
        workout.max_hr = draft.max_hr
        workout.laps = draft.laps
        workout.lengths = draft.lengths
        workout.pauses = draft.pauses

        series_ref = None
        if draft.series is not None:
            series_ref = store.save_series(slug, workout.date, workout.sport, workout.id, draft.series)
        workout.series_ref = series_ref

        ctx = build_analysis_context(store, slug, workout, series=draft.series, elapsed_min=draft.elapsed_min)
        workout.analytics = workout.analyze(ctx)

        store.save_workout(slug, workout)
        entry["sport"] = workout.sport
        entry["n_laps"] = len(workout.laps)
        entry["n_lengths"] = len(workout.lengths)
        entry["n_pauses"] = len(workout.pauses)
        entry["series_ref"] = series_ref
        entry["analytics"] = workout.analytics.model_dump(mode="json")
        entry["summary"] = _analytics_summary_text(workout.analytics)
        results.append(entry)

    skipped_count = sum(1 for r in results if "skipped" in r)
    print(
        json.dumps(
            {
                "athlete": slug,
                "analyzed": len(results) - skipped_count,
                "skipped": skipped_count,
                "results": results,
            }
        )
    )
    return 0


def _cmd_backfill_sport_detail(args: argparse.Namespace, store: StoreInterface) -> int:
    """One-time historical backfill of `backfill_sport_detail` (see
    parse_files.py) across an athlete's already-persisted workouts --
    closes the gap left by PR #116, which only fixed the walk/run
    `sport_detail` mislabel (a Garmin "Run" activity profile worn during an
    actual walk) for *newly ingested* .fit files, not workouts logged
    before that fix shipped.

    Defaults to a dry run: every workout that WOULD change is reported
    (old -> new label) but nothing is saved. Pass `--apply` to actually
    persist the relabel via `store.save_workout` -- an in-place field
    update, never a delete, consistent with CLAUDE.md's "never delete
    logs" safety rail. Never touches `workout.sport` (the resolved enum
    bucket) or any workout that isn't a "run"-labeled cross_train entry --
    see `backfill_sport_detail`'s docstring for the exact rule.
    """
    slug = args.athlete
    try:
        store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    workouts = store.list_workouts(slug)
    changes = []
    for workout in workouts:
        updated = backfill_sport_detail(workout)
        if updated is None:
            continue
        entry = {
            "workout_id": str(workout.id),
            "date": workout.date.isoformat(),
            "old_sport_detail": workout.sport_detail,
            "new_sport_detail": updated.sport_detail,
        }
        if args.apply:
            store.save_workout(slug, updated)
        changes.append(entry)

    print(
        json.dumps(
            {
                "athlete": slug,
                "applied": bool(args.apply),
                "scanned": len(workouts),
                "changed": len(changes),
                "changes": changes,
            }
        )
    )
    return 0


def _cmd_backfill_cross_train_sport(args: argparse.Namespace, store: StoreInterface) -> int:
    """DRY-RUN-ONLY report of historical `cross_train` workouts whose
    already-stored `sport_detail` (see `backfill_cross_train_sport` in
    parse_files.py) shows they were really cycling -- closes the gap left
    by `engine/cycling-coach` Part C (landed 2026-09-07), which only fixed
    the cross_train -> bike bucketing for *newly ingested* .fit files, not
    workouts logged before that carve-out shipped.

    Deliberately does NOT mirror `backfill-sport-detail`'s `--apply`
    mechanics: there is no `--apply` flag here at all, by design (see
    build brief "Build G", item 3 -- lower priority, dry-run only). This
    command only ever reports what WOULD change; nothing is ever
    persisted, on any invocation. Andrew reviews the printed report and
    applies any real change by hand (e.g. via a one-off script or a future
    PR that adds --apply once the dry-run report has been reviewed against
    real athlete data).

    Uses only what's already stored locally -- no intervals.icu re-pull --
    to keep this offline and cheap. For actually re-analyzing a
    mistagged workout against the fresh source of truth, see
    `pull_activity_stream` (backend/app/tools.py), which is the
    higher-priority fix this backfill is secondary to.
    """
    slug = args.athlete
    try:
        store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    workouts = store.list_workouts(slug)
    changes = []
    for workout in workouts:
        updated = backfill_cross_train_sport(workout)
        if updated is None:
            continue
        changes.append(
            {
                "workout_id": str(workout.id),
                "date": workout.date.isoformat(),
                "sport_detail": workout.sport_detail,
                "current_sport": workout.sport,
                "would_become_sport": updated.sport,
            }
        )
        # Intentionally never store.save_workout(...) here -- dry-run only,
        # no --apply path exists on this command.

    print(
        json.dumps(
            {
                "athlete": slug,
                "dry_run": True,
                "scanned": len(workouts),
                "changed": len(changes),
                "changes": changes,
            }
        )
    )
    return 0


LOAD_MODEL_VALIDATION_BAND_PCT = 20.0
# Coach judgment: the "is the projected/target load model tracking reality"
# band-width reported by `validate-load-model` below -- an actual load
# within +-20% of its matched session's projected load counts as "close
# enough" for this informational diagnostic. Not itself an [EVIDENCE]/
# [ADAPTED] citation (no library source calibrates a specific acceptable-
# error band for this athlete population); chosen as a round, generous
# number given `session_target_load_au`'s own `ZONE_ASSUMED_RPE` mapping is
# itself explicitly provisional (see that constant's docstring in
# load.py) -- a tight band here would overstate how precise either side of
# the comparison actually is. Revisit once enough real planned-vs-actual
# history exists to see what error band this model naturally produces.


def _cmd_validate_load_model(args: argparse.Namespace, store: StoreInterface) -> int:
    """Read-only diagnostic: how well does `session_target_load_au`'s
    projected load track `session_load`'s actual load, across this
    athlete's real logged history? Structured like
    `_cmd_backfill_sport_detail` for how it loads the athlete/workouts/
    weeks, but there is no `--apply` flag at all -- this command NEVER
    writes anything, unconditionally, unlike that command's dry-run
    default.

    For every logged workout, matches it to a planned session
    (`quality.match_workout_to_session`, scanning every session across
    every saved week -- same "search everything on file" scope
    `backfill-sport-detail` and `analyze --all` already use for this class
    of one-off diagnostic) and reads `quality.workout_quality`'s
    `load_delta_pct` for the match. Prints one JSON object:
    `{"athlete", "scanned", "matched", "mean_delta_pct",
    "median_delta_pct", "pct_within_20pct_band"}` -- `scanned` is the total
    workout count regardless of match; `matched` is how many found a
    planned session at all; the three stats are computed only over
    workouts that both matched AND produced a real `load_delta_pct`, and
    are honestly `None` (never a fabricated 0 or 100) when that set is
    empty -- same "no data means None, not a misleading number" convention
    `monotony()`/`wellness_baseline_deviation()` already use in load.py.

    Purely informational -- see `quality.workout_quality`'s docstring and
    this project's `wellness_baseline_signal` precedent
    (`library/17-wellness-load-integration.md`) for why this never touches
    `adapt.py`.
    """
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)

    workouts = store.list_workouts(slug)

    sessions: list[Session] = []
    for iso_week in store.list_week_ids(slug):
        week = store.load_week(slug, iso_week)
        if week is not None:
            sessions.extend(week.sessions)

    matched_count = 0
    deltas: list[float] = []
    for workout in workouts:
        session = match_workout_to_session(workout, sessions)
        quality = workout_quality(workout, session, athlete=athlete)
        if quality.matched:
            matched_count += 1
        if quality.load_delta_pct is not None:
            deltas.append(quality.load_delta_pct)

    if deltas:
        mean_delta_pct = round(statistics.mean(deltas), 1)
        median_delta_pct = round(statistics.median(deltas), 1)
        pct_within_20pct_band = round(
            sum(1 for d in deltas if abs(d) <= LOAD_MODEL_VALIDATION_BAND_PCT)
            / len(deltas)
            * 100,
            1,
        )
    else:
        mean_delta_pct = None
        median_delta_pct = None
        pct_within_20pct_band = None

    print(
        json.dumps(
            {
                "athlete": slug,
                "scanned": len(workouts),
                "matched": matched_count,
                "mean_delta_pct": mean_delta_pct,
                "median_delta_pct": median_delta_pct,
                "pct_within_20pct_band": pct_within_20pct_band,
            }
        )
    )
    return 0


def _cmd_invite(args: argparse.Namespace, store: StoreInterface) -> int:
    """Add (or re-invite) a beta user to the server-side allowlist
    (allowed_emails). Adding a beta user is a DATA change -- this row -- never
    a code deploy. The email is normalized (stripped/lowercased) by the
    store; a mismatched athlete slug is a clean error, not a traceback.

    `--athlete` is OPTIONAL (Slice 1 of self-service onboarding, see
    docs/design-self-service-onboarding.md): with no `--athlete`, this
    creates a PENDING invite -- an allowlisted email with no athlete behind
    it yet. That person's first Google sign-in mints an onboarding-scoped
    session (backend/app/routes/auth.py) rather than an athlete session;
    provisioning the athlete (Slice 2) later upserts this same row from
    pending to athlete-bound.

    `store` is a FileStore unless --database-url/$DATABASE_URL routed this
    invocation at a DbStore (see `_select_store`) -- against a DbStore, a
    NON-pending invite's athlete row must already exist in that database
    (allowed_emails.athlete_id is a FK to athletes when set), so a
    `--athlete`-bound invite still can't provision a brand-new athlete; a
    pending (`--athlete`-less) invite has no such requirement."""
    try:
        entry = store.add_allowed_email(args.email, athlete=args.athlete, note=args.note)
    except FileNotFoundError:
        return _error(f"no such athlete: {args.athlete}")
    print(
        json.dumps(
            {
                "invited": entry.email,
                "athlete": entry.athlete_slug,
                "pending": entry.athlete_slug is None,
                "note": entry.note,
                "created_at": entry.created_at.isoformat(),
            }
        )
    )
    return 0


def _cmd_list_invites(args: argparse.Namespace, store: StoreInterface) -> int:
    """List every allowlisted beta user, oldest-invited first. A PENDING
    (onboarding) invite -- allowlisted with no athlete yet -- prints
    `"athlete": null, "pending": true` rather than being omitted."""
    entries = store.list_allowed_emails()
    print(
        json.dumps(
            {
                "count": len(entries),
                "invites": [
                    {
                        "email": e.email,
                        "athlete": e.athlete_slug,
                        "pending": e.athlete_slug is None,
                        "note": e.note,
                        "created_at": e.created_at.isoformat(),
                    }
                    for e in entries
                ],
            }
        )
    )
    return 0


def _cmd_revoke_invite(args: argparse.Namespace, store: StoreInterface) -> int:
    """Remove a beta user from the allowlist. Existing sessions are NOT
    revoked here (that's a separate concern); this only stops future
    sign-ins for that email. Reports whether an entry was actually removed."""
    removed = store.remove_allowed_email(args.email)
    normalized = args.email.strip().lower()
    if not removed:
        return _error(f"not on the allowlist: {normalized}")
    print(json.dumps({"revoked": normalized}))
    return 0


def _cmd_onboard(args: argparse.Namespace, store: StoreInterface) -> int:
    """Provision a brand-new athlete straight to `store` from LOCAL
    (uncommitted) YAML files -- profile + zones + macro scaffold + first
    week + allowlist entry, in one command (GitHub issue #61 "Tier C"). No
    repo commit; no manual `scripts/migrate_files_to_db.py` run afterward.

    A THIN wrapper: all orchestration -- and the FK-safe write order -- lives
    in `swim_coach.provision.provision_athlete`, reused as-is so a future
    in-app onboarding route can call the exact same function. This command's
    own job is only: parse local YAML into the same `Athlete`/`Event`
    pydantic models the FileStore path already validates against, resolve
    the CLI-only conveniences (fuzzy `--event` matching via the same
    `find_event` `scaffold-macro` uses; `--test-400`/`--test-200` CSS-test
    parsing via the same `zones.css_from_test`/`parse_time_to_s` the `zones`
    subcommand uses), and format the JSON summary.

    `--profile` need not include an `id` -- if omitted, an existing athlete
    at that `slug` (if any, in the target `store`) is reused (an idempotent
    re-run updates that athlete rather than minting a duplicate); otherwise
    a fresh UUID is minted. See `provision_athlete`'s docstring for exactly
    what re-running does and doesn't do.
    """
    profile_path = Path(args.profile)
    try:
        profile_data = _load_yaml_file(profile_path)
    except OSError as exc:
        return _error(str(exc), file=str(profile_path))
    if not isinstance(profile_data, dict):
        return _error(f"{profile_path} must contain a YAML mapping (an athlete profile)")

    slug = profile_data.get("slug")
    if not slug:
        return _error(f"{profile_path} is missing required field 'slug'")

    if not profile_data.get("id"):
        try:
            profile_data["id"] = str(store.load_athlete(slug).id)
        except FileNotFoundError:
            profile_data["id"] = str(uuid4())

    if bool(args.test_400) != bool(args.test_200):
        return _error("--test-400 and --test-200 must be provided together")
    if args.test_400 and args.test_200:
        try:
            t400 = parse_time_to_s(args.test_400)
            t200 = parse_time_to_s(args.test_200)
            profile_data["css_pace_s_per_100m"] = css_from_test(t400, t200)
        except ValueError as exc:
            return _error(str(exc))

    try:
        profile = Athlete.model_validate(profile_data)
    except ValidationError as exc:
        return _error(str(exc), file=str(profile_path))

    events: list[Event] = []
    if args.events:
        events_path = Path(args.events)
        try:
            events_data = _load_yaml_file(events_path)
        except OSError as exc:
            return _error(str(exc), file=str(events_path))
        if events_data is None:
            events_data = []
        if not isinstance(events_data, list):
            return _error(f"{events_path} must contain a YAML list of events")
        for item in events_data:
            if not isinstance(item, dict):
                return _error(f"{events_path} must contain a YAML list of event mappings")
            item.setdefault("id", str(uuid4()))
            item.setdefault("athlete_id", str(profile.id))
            try:
                events.append(Event.model_validate(item))
            except ValidationError as exc:
                return _error(str(exc), file=str(events_path))

    target_event: Event | None = None
    if args.event:
        target_event = find_event(events, args.event)
        if target_event is None:
            return _error(f"no event matching {args.event!r} in {args.events!r}")
    elif len(events) == 1:
        target_event = events[0]
    elif len(events) > 1:
        return _error(
            f"{args.events!r} has {len(events)} events; pass --event to pick which one "
            "to scaffold the macro against"
        )

    macro_start = None
    if args.start:
        try:
            macro_start = date.fromisoformat(args.start)
        except ValueError:
            return _error(f"invalid --start {args.start!r}; expected 'YYYY-MM-DD'")

    try:
        result = provision_athlete(
            store,
            profile=profile,
            events=events,
            email=args.email,
            note=args.note,
            target_event=target_event,
            current_volume_m=args.current_volume,
            peak_volume_m=args.peak_volume,
            macro_start=macro_start,
        )
    except (ValueError, FileNotFoundError) as exc:
        return _error(str(exc))

    print(
        json.dumps(
            {
                "athlete": result.athlete.slug,
                "athlete_id": str(result.athlete.id),
                "created": {
                    "profile": True,
                    "zones": result.athlete.zones is not None,
                    "events": len(result.events),
                    "macro": result.macro is not None,
                    "first_week": result.week.iso_week if result.week is not None else None,
                },
                "allowlisted_email": (
                    result.allowed_email.email if result.allowed_email is not None else None
                ),
                "skipped": result.skipped,
            }
        )
    )
    return 0


def _feedback_summary(f: Feedback) -> dict[str, object]:
    """Compact JSON-serializable view of a Feedback row for research-queue
    CLI output -- never the full row (context can carry an AI provisional
    answer / coach reply text not needed for triage at a glance)."""
    return {
        "id": str(f.id),
        "created_at": f.created_at.isoformat(),
        "topic": f.context.get("topic"),
        "body": f.body,
        "status": f.status,
    }


def _cmd_research_queue_list(args: argparse.Namespace, store: StoreInterface) -> int:
    """List open `research_question` feedback rows -- optionally grouped by
    `context.topic` -- so the coach's re-logged questions can be triaged
    (deduped, dismissed, or queued for a research pass) instead of piling
    up unseen. See docs/research-workflow.md step 1."""
    result = list_open_research_questions(store, group_by_topic=args.group_by_topic)
    if args.group_by_topic:
        assert isinstance(result, dict)
        output: dict[str, object] = {
            "grouped_by_topic": {
                topic: [_feedback_summary(f) for f in rows] for topic, rows in result.items()
            },
            "total_open": sum(len(rows) for rows in result.values()),
        }
    else:
        assert isinstance(result, list)
        output = {"open": [_feedback_summary(f) for f in result], "total_open": len(result)}
    print(json.dumps(output))
    return 0


def _cmd_research_queue_resolve(args: argparse.Namespace, store: StoreInterface) -> int:
    """Mark one or more open `research_question` rows resolved, citing the
    library file(s) (and, once known, the PR number) that answered them.
    Only meant to be run AFTER the answering content is merged AND
    deployed -- see docs/research-workflow.md step 6; this command has no
    way to verify that itself, `--dry-run` plus human judgment is the gate.
    """
    library_dir = Path(args.library_dir)
    results: list[dict[str, object]] = []
    errors: list[str] = []
    for raw_id in args.ids:
        try:
            feedback_id = UUID(raw_id)
        except ValueError:
            errors.append(f"{raw_id}: not a valid UUID")
            results.append({"id": raw_id, "status": "invalid-id"})
            continue
        if args.dry_run:
            existing = store.get_feedback(feedback_id)
            if existing is None:
                errors.append(f"{raw_id}: no feedback row with that id")
                results.append({"id": raw_id, "status": "not-found"})
                continue
            if existing.type != "research_question" or existing.status != "open":
                errors.append(
                    f"{raw_id}: type={existing.type!r} status={existing.status!r}, "
                    "not an open research_question -- refusing"
                )
                results.append({"id": raw_id, "status": "refused"})
                continue
            missing = [f for f in args.library_file if not (library_dir / f).exists()]
            if missing:
                errors.append(f"{raw_id}: library file(s) do not exist: {missing}")
                results.append({"id": raw_id, "status": "invalid-library-file"})
                continue
            results.append(
                {
                    "id": raw_id,
                    "status": "would-resolve",
                    "library_files": args.library_file,
                    "note": args.note,
                    "pr": args.pr,
                }
            )
            continue
        try:
            updated = resolve(
                store,
                feedback_id,
                library_files=args.library_file,
                note=args.note,
                pr=args.pr,
                library_dir=library_dir,
            )
        except ResearchQueueError as exc:
            errors.append(f"{raw_id}: {exc}")
            results.append({"id": raw_id, "status": "refused"})
            continue
        results.append({"id": raw_id, "status": "resolved", "resolved_by": updated.context.get("resolved_by")})

    if errors:
        return _error("; ".join(errors), results=results, dry_run=args.dry_run)
    print(json.dumps({"results": results, "dry_run": args.dry_run}))
    return 0


def _cmd_research_queue_dismiss(args: argparse.Namespace, store: StoreInterface) -> int:
    """Mark one open `research_question` row dismissed -- for a duplicate of
    another open row, a bug report mis-logged as a research question, or a
    question that's no longer relevant. See docs/research-workflow.md
    step 1 (triage)."""
    try:
        feedback_id = UUID(args.id)
    except ValueError:
        return _error(f"{args.id}: not a valid UUID")
    duplicate_of = None
    if args.duplicate_of is not None:
        try:
            duplicate_of = UUID(args.duplicate_of)
        except ValueError:
            return _error(f"{args.duplicate_of}: not a valid UUID for --duplicate-of")

    if args.dry_run:
        existing = store.get_feedback(feedback_id)
        if existing is None:
            return _error(f"{args.id}: no feedback row with that id")
        if existing.type != "research_question" or existing.status != "open":
            return _error(
                f"{args.id}: type={existing.type!r} status={existing.status!r}, "
                "not an open research_question -- refusing"
            )
        print(
            json.dumps(
                {
                    "id": args.id,
                    "status": "would-dismiss",
                    "reason": args.reason,
                    "note": args.note,
                    "duplicate_of": args.duplicate_of,
                    "dry_run": True,
                }
            )
        )
        return 0

    try:
        updated = dismiss(
            store, feedback_id, reason=args.reason, note=args.note, duplicate_of=duplicate_of
        )
    except ResearchQueueError as exc:
        return _error(str(exc))
    print(json.dumps({"id": args.id, "status": updated.status, "dry_run": False}))
    return 0


def _cmd_review_queue(args: argparse.Namespace, store: StoreInterface) -> int:
    """Print the library/ review queue -- every claim covered by an
    UNREVIEWED marker, needs-judgment first. Human-readable by default;
    `--json` for the machine-readable form. See swim_coach.library_review
    for the marker-scope/claim-block parsing this reports."""
    library_dir = Path(args.library_dir)
    if not library_dir.exists():
        return _error(f"library dir not found: {library_dir}")

    items = scan_library(library_dir)
    if args.file:
        items = [item for item in items if item.file == args.file]

    html_written_to = None
    if args.html:
        html_path = Path(args.html)
        html_path.write_text(render_html(items), encoding="utf-8")
        html_written_to = str(html_path)

    ordered = sort_for_review(items)
    needs = [item for item in ordered if item.classification == NEEDS_JUDGMENT]
    mechanical = [item for item in ordered if item.classification == MECHANICAL]

    if args.json:
        output: dict[str, object] = {
            "needs_judgment": [item.as_dict() for item in needs],
            "mechanical": [item.as_dict() for item in mechanical],
            "counts": {
                "needs_judgment": len(needs),
                "mechanical": len(mechanical),
                "weak_sourced": len([i for i in needs if i.weak_sources]),
                "total": len(items),
            },
        }
        if html_written_to is not None:
            output["html_written_to"] = html_written_to
        print(json.dumps(output))
        return 0

    print(render_text(items))
    if html_written_to is not None:
        print(f"HTML written to {html_written_to}")
    return 0


def _cmd_review_accept(args: argparse.Namespace, store: StoreInterface) -> int:
    """Strip the UNREVIEWED marker governing one or more review-queue ids,
    leaving all surrounding prose byte-identical (see
    swim_coach.library_review.strip_marker). Idempotent: accepting an
    already-accepted id is a clear no-op, not an error. When a file's last
    pending item clears, its INDEX.md row is updated to "Human-reviewed."

    A claim covered by a *file-level* marker has no marker of its own to
    strip -- accepting it individually is refused, pointing at the id that
    does own that marker (accepting which clears every claim it covered).
    That keeps acceptance honest: the marker is the unit of review, and the
    queue's job is to show the human every claim it covers first.
    """
    library_dir = Path(args.library_dir)
    if not library_dir.exists():
        return _error(f"library dir not found: {library_dir}")
    dossiers_dir = library_dir / "research-dossiers"

    results: list[dict[str, object]] = []
    errors: list[str] = []
    touched_files: set[str] = set()

    for item_id in args.ids:
        filename, sep, _slug = item_id.partition("#")
        path = library_dir / filename
        if not sep or not path.exists():
            errors.append(f"{item_id}: no such library file")
            results.append({"id": item_id, "status": "unknown-id"})
            continue

        # Re-read + re-scan fresh per id (not a cached snapshot) so an
        # earlier id in this same call that already edited this file is
        # reflected before we look at the next one.
        text = path.read_text(encoding="utf-8")
        pending = {item.id: item for item in scan_file(filename, text, [], dossiers_dir)}
        match = pending.get(item_id)

        if match is None:
            # A real id whose marker is already gone is a clean no-op; an id
            # that this file could never produce is a typo.
            if item_id in all_item_ids(filename, text):
                results.append({"id": item_id, "status": "already-accepted"})
            else:
                errors.append(f"{item_id}: not a review-queue id in {filename}")
                results.append({"id": item_id, "status": "unknown-id"})
            continue

        if not match.owns_marker:
            owner = next(
                (
                    item.id
                    for item in pending.values()
                    if item.owns_marker and item.marker_start == match.marker_start
                ),
                None,
            )
            errors.append(
                f"{item_id}: covered by a {match.marker_scope}-level marker it doesn't own; "
                f"accept {owner!r} to clear the marker (and every claim it covers)"
            )
            results.append({"id": item_id, "status": "not-marker-owner", "marker_owner": owner})
            continue

        cleared = [
            item.id
            for item in pending.values()
            if item.marker_start == match.marker_start and item.id != item_id
        ]
        path.write_text(strip_marker(text, match.marker_start, match.marker_end), encoding="utf-8")
        touched_files.add(filename)
        results.append({"id": item_id, "status": "accepted", "also_cleared": cleared})

    if errors:
        return _error("; ".join(errors), results=results)

    index_path = library_dir / "INDEX.md"
    index_updated: list[str] = []
    if index_path.exists():
        index_text = index_path.read_text(encoding="utf-8")
        for filename in sorted(touched_files):
            remaining = scan_file(
                filename, (library_dir / filename).read_text(encoding="utf-8"), [], dossiers_dir
            )
            if remaining:
                continue
            index_text, changed = mark_index_reviewed(index_text, filename)
            if changed:
                index_updated.append(filename)
        if index_updated:
            index_path.write_text(index_text, encoding="utf-8")

    print(json.dumps({"results": results, "index_updated": index_updated}))
    return 0


def _cmd_library_review_apply(args: argparse.Namespace, store: StoreInterface) -> int:
    """Applies ACCEPTED admin decisions from the review-card store (web
    Resources tab, `POST /api/library/reviews`) back into `library/*.md` --
    strips the marker(s) an accepted decision covers, the same edit
    `review-accept` makes, but driven by store decisions instead of a
    hand-typed review-queue id. Andrew runs this, reviews the resulting git
    diff, and commits via PR -- this command edits the working tree only,
    never commits.

    For each `(file, section)` whose CURRENT decision (most recent by
    `created_at`) is `"accepted"`:
      - if `content_hash` no longer matches the section's live text, it's
        skipped as stale (`reason: "stale-hash"`) -- the admin reviewed a
        version of this section that's since changed; it needs re-review,
        never a silent apply.
      - if the section carries its OWN section-scoped UNREVIEWED marker
        (exactly matching its span), that marker is stripped directly.
      - if the section is covered by the file's own file-level marker
        instead, nothing is stripped for it alone -- a file-level marker is
        the unit `review-accept` already treats as atomic, so it's only
        stripped once EVERY section in that file has a current accepted
        decision with a matching hash. A file with any section not yet
        accepted (or missing, or stale) reports `reason: "partial-file"`
        with the sections still blocking it. Clearing a file-level marker
        also updates `INDEX.md` to "Human-reviewed.", same as
        `review-accept`.

    `--dry-run` reports every action it WOULD take without writing anything.
    """
    library_dir = Path(args.library_dir)
    if not library_dir.exists():
        return _error(f"library dir not found: {library_dir}")
    dry_run = bool(args.dry_run)

    latest_by_key: dict[tuple[str, str], object] = {}
    for review in store.list_library_reviews():
        key = (review.file, review.section)
        if key not in latest_by_key:
            latest_by_key[key] = review

    accepted_by_file: dict[str, list[tuple[str, object]]] = {}
    for (filename, section), review in latest_by_key.items():
        if review.decision != "accepted":
            continue
        accepted_by_file.setdefault(filename, []).append((section, review))

    applied: list[dict[str, object]] = []
    skipped: list[dict[str, object]] = []
    index_updated: list[str] = []

    index_path = library_dir / "INDEX.md"
    index_text = index_path.read_text(encoding="utf-8") if index_path.exists() else None

    for filename in sorted(accepted_by_file):
        section_reviews = accepted_by_file[filename]
        path = library_dir / filename
        if not path.exists():
            for section, _review in section_reviews:
                skipped.append({"file": filename, "section": section, "reason": "no-such-file"})
            continue

        text = path.read_text(encoding="utf-8")
        sections_by_slug = {s.slug: s for s in topic_sections(text)}
        all_slugs = set(sections_by_slug)
        markers = find_markers(text)
        file_marker = next((m for m in markers if m.scope == "file"), None)

        current_accepted_slugs: set[str] = set()
        to_strip: list[tuple[str, object]] = []  # (section slug, Marker)

        for section_slug, review in sorted(section_reviews):
            section = sections_by_slug.get(section_slug)
            if section is None:
                skipped.append(
                    {"file": filename, "section": section_slug, "reason": "section-not-found"}
                )
                continue
            own_marker = next(
                (
                    m
                    for m in markers
                    if m.scope == "section"
                    and m.scope_start == section.start
                    and m.scope_end == section.end
                ),
                None,
            )
            covered_by_file_marker = file_marker is not None and (
                file_marker.scope_start <= section.start and section.end <= file_marker.scope_end
            )
            if own_marker is None and not covered_by_file_marker:
                # No active marker covers this section at all -- an earlier
                # apply run already handled it (or it was never gated in the
                # first place). Nothing to do, and the hash is irrelevant --
                # stripping a marker necessarily changes the section's own
                # text, so re-checking the hash here would misreport a
                # successfully-applied section as "stale" on every
                # subsequent run. Same "already-accepted" idempotence
                # review-accept's own CLI command already guarantees.
                continue

            live_text = card_section_text(text, section)
            if card_content_hash(live_text) != review.content_hash:
                skipped.append({"file": filename, "section": section_slug, "reason": "stale-hash"})
                continue
            current_accepted_slugs.add(section_slug)
            if own_marker is not None:
                to_strip.append((section_slug, own_marker))

        changed = False
        for section_slug, marker in to_strip:
            if dry_run:
                applied.append(
                    {"file": filename, "section": section_slug, "action": "would-strip-section-marker"}
                )
                continue
            text = strip_marker(text, marker.start, marker.end)
            changed = True
            applied.append(
                {"file": filename, "section": section_slug, "action": "stripped-section-marker"}
            )

        file_marker = next((m for m in find_markers(text) if m.scope == "file"), None)
        if file_marker is not None:
            missing = all_slugs - current_accepted_slugs
            if all_slugs and not missing:
                if dry_run:
                    applied.append({"file": filename, "action": "would-strip-file-marker"})
                else:
                    text = strip_marker(text, file_marker.start, file_marker.end)
                    changed = True
                    applied.append({"file": filename, "action": "stripped-file-marker"})
                    if index_text is not None:
                        index_text, idx_changed = mark_index_reviewed(index_text, filename)
                        if idx_changed:
                            index_updated.append(filename)
            else:
                skipped.append(
                    {
                        "file": filename,
                        "reason": "partial-file",
                        "missing_sections": sorted(missing),
                    }
                )

        if changed and not dry_run:
            path.write_text(text, encoding="utf-8")

    if index_updated and index_text is not None and not dry_run:
        index_path.write_text(index_text, encoding="utf-8")

    print(
        json.dumps(
            {
                "applied": applied,
                "skipped": skipped,
                "index_updated": index_updated,
                "dry_run": dry_run,
            }
        )
    )
    return 0


def _add_database_url_arg(subparser: argparse.ArgumentParser, *, creates_athlete: bool = False) -> None:
    """Shared --database-url flag for the invite-family subcommands (and,
    with `creates_athlete=True`, `onboard`).

    Without it (and without $DATABASE_URL), these commands write the local
    FileStore tree only -- that does NOT reach the deployed backend, which
    resolves the allowlist from the Supabase DB. With it, they write straight
    to that DB via DbStore.

    For the invite family (`creates_athlete=False`, the default): the
    athlete row must already exist there (allowed_emails.athlete_id is a FK
    to athletes) -- these commands never create athletes. `onboard` is the
    one exception -- it creates the athlete row itself, first, in the same
    call (see `_cmd_onboard`/`provision.provision_athlete`'s FK-safe write
    order), so its --database-url target need NOT already have this
    athlete."""
    if creates_athlete:
        help_text = (
            "Supabase/Postgres DSN to provision this new athlete straight to "
            "prod (default: $DATABASE_URL). Omit to only touch the local "
            "--base-dir file tree. Unlike invite/list-invites/revoke-invite, "
            "this command CREATES the athlete row itself first (FK-safe "
            "order: athlete -> events -> macro -> first week -> allowlist), "
            "so the athlete need NOT already exist at --database-url."
        )
    else:
        help_text = (
            "Supabase/Postgres DSN to write this allowlist change straight to "
            "prod (default: $DATABASE_URL). Omit to only touch the local "
            "--base-dir file tree. The --athlete slug must already exist in "
            "that database -- this command never creates athletes."
        )
    subparser.add_argument("--database-url", default=None, help=help_text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m swim_coach.cli")
    parser.add_argument("--base-dir", default="athletes", help="athlete data root (default: athletes)")
    parser.add_argument("--library-dir", default="library", help="research library root (default: library)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_validate = subparsers.add_parser("validate", help="validate an athlete's whole data tree")
    p_validate.add_argument("--athlete", required=True)

    p_zones = subparsers.add_parser("zones", help="compute/print CSS zone table")
    p_zones.add_argument("--athlete", required=True)
    p_zones.add_argument("--test-400", dest="test_400")
    p_zones.add_argument("--test-200", dest="test_200")
    p_zones.add_argument("--write", action="store_true")

    p_scaffold = subparsers.add_parser("scaffold-macro", help="build the macro periodization scaffold")
    p_scaffold.add_argument("--athlete", required=True)
    p_scaffold.add_argument("--event", required=True, help="event name or id (prefix)")
    p_scaffold.add_argument("--start", help="YYYY-MM-DD, default today")
    p_scaffold.add_argument("--current-volume", dest="current_volume", type=int)
    p_scaffold.add_argument("--peak-volume", dest="peak_volume", type=int)

    p_plan_week = subparsers.add_parser("plan-week", help="generate one week's sessions")
    p_plan_week.add_argument("--athlete", required=True)
    p_plan_week.add_argument("--week", required=True, help="ISO week, e.g. 2026-W28")
    p_plan_week.add_argument("--force", action="store_true")

    p_summarize = subparsers.add_parser(
        "summarize", help="compact JSON training-load/wellness/compliance rollup"
    )
    p_summarize.add_argument("--athlete", required=True)
    p_summarize.add_argument("--weeks", type=int, default=4)
    p_summarize.add_argument("--as-of", dest="as_of", help="YYYY-MM-DD, default today")

    p_adapt = subparsers.add_parser(
        "adapt", help="run the deterministic adaptation draft for one week"
    )
    p_adapt.add_argument("--athlete", required=True)
    p_adapt.add_argument("--week", required=True, help="ISO week, e.g. 2026-W29")
    p_adapt.add_argument("--force", action="store_true")
    p_adapt.add_argument(
        "--days-since-last-milestone",
        dest="days_since_last_milestone",
        type=int,
        default=None,
        help="days since the last long-swim milestone, to gate the mandated recovery window",
    )

    p_check_macro = subparsers.add_parser(
        "check-macro", help="red-team a coach-authored macro plan (advisory only)"
    )
    p_check_macro.add_argument("--athlete", required=True)
    p_check_macro.add_argument(
        "--plan-file", dest="plan_file", help="check a draft YAML MacroPlan instead of the stored one"
    )
    p_check_macro.add_argument("--as-of", dest="as_of", help="YYYY-MM-DD, default today")

    p_season_review = subparsers.add_parser(
        "season-review", help="deterministic season review (races, CTL, volume mix, consistency) as JSON"
    )
    p_season_review.add_argument("--athlete", required=True)
    p_season_review.add_argument("--start", required=True, help="YYYY-MM-DD")
    p_season_review.add_argument("--end", required=True, help="YYYY-MM-DD")

    p_progression = subparsers.add_parser(
        "progression", help="per-kind progression reads, week stimulus review and guardrail findings (advisory)"
    )
    p_progression.add_argument("--athlete", required=True)
    p_progression.add_argument("--as-of", dest="as_of", help="YYYY-MM-DD, default today")
    p_progression.add_argument("--week", help="ISO week YYYY-Wnn, default the week of --as-of")
    p_progression.add_argument("--compile", action="store_true",
                               help="include each candidate's compiled workout summary (duration, dose, adjustments)")
    p_goal_feas = subparsers.add_parser(
        "goal-feasibility", help="band a numeric goal realistic/stretch/unlikely/beyond_ceiling (library/51)"
    )
    p_goal_feas.add_argument("--athlete", required=True)
    p_goal_feas.add_argument("--metric", required=True, help="e.g. ftp_watts, wkg, marathon_time_s, css_pace_s_per_100m")
    p_goal_feas.add_argument("--target", required=True, type=float)
    p_goal_feas.add_argument("--target-date", dest="target_date", help="YYYY-MM-DD, default a 52-week runway")
    p_goal_feas.add_argument("--sport", help="bike|run|swim (informational)")
    p_goal_feas.add_argument("--as-of", dest="as_of", help="YYYY-MM-DD, default today")
    p_add_goal = subparsers.add_parser(
        "add-goal", help="save a goal from a YAML file (hard feasibility rail applies; goals are never deleted)"
    )
    p_add_goal.add_argument("--athlete", required=True)
    p_add_goal.add_argument("--file", required=True, help="YAML with the Goal fields (level, statement, ...); id/created default")
    p_add_goal.add_argument("--ack-words", dest="ack_words",
                            help="the athlete's own words acknowledging an 'unlikely' band (only after telling them)")

    p_project = subparsers.add_parser(
        "project", help="compare training scenarios on projected load and freshness (advisory only)"
    )
    p_project.add_argument("--athlete", required=True)
    p_project.add_argument(
        "--scenario", action="append", required=True, help="name:days:hours[:hard_sessions], repeatable"
    )
    horizon = p_project.add_mutually_exclusive_group()
    horizon.add_argument("--weeks", type=int, default=12, help="projection length in weeks (default 12)")
    horizon.add_argument("--until", help="YYYY-MM-DD end of projection")
    p_project.add_argument(
        "--taper", help="weeks:reduction taper applied to every scenario, over the last weeks of the horizon"
    )
    p_project.add_argument(
        "--include-current-plan", dest="include_current_plan", action="store_true",
        help="add the athlete's stored macro plan to the comparison",
    )

    p_parse_coach_text = subparsers.add_parser(
        "parse-coach-text",
        help="save a pool-coach workout text verbatim and deterministically parse it",
    )
    p_parse_coach_text.add_argument("--athlete", required=True)
    p_parse_coach_text.add_argument("--file", required=True)
    p_parse_coach_text.add_argument("--date", help="YYYY-MM-DD, default today")
    p_parse_coach_text.add_argument("--force", action="store_true")

    p_ingest = subparsers.add_parser(
        "ingest", help="parse a .tcx/.csv/.fit workout export into a draft, optionally save it"
    )
    p_ingest.add_argument("--athlete", required=True)
    p_ingest.add_argument("--file", required=True)
    p_ingest.add_argument("--date", help="YYYY-MM-DD, overrides the parsed date")
    p_ingest.add_argument("--rpe", type=int, help="0-10 (Foster CR-10 scale), overrides/sets the parsed rpe")
    p_ingest.add_argument(
        "--sport",
        choices=list(get_args(Sport)),
        help="overrides the parsed sport",
    )
    p_ingest.add_argument("--save", action="store_true", help="persist the draft as a Workout")

    p_analyze = subparsers.add_parser(
        "analyze",
        help="re-parse an already-ingested workout's raw .fit and recompute laps/lengths/pauses/series/analytics in place",
    )
    p_analyze.add_argument("--athlete", required=True)
    analyze_target = p_analyze.add_mutually_exclusive_group(required=True)
    analyze_target.add_argument("--workout-id", dest="workout_id", help="UUID or 8-char prefix")
    analyze_target.add_argument("--all", action="store_true", help="re-analyze every workout with a raw_ref")

    p_backfill_sport_detail = subparsers.add_parser(
        "backfill-sport-detail",
        help=(
            "one-time backfill of the walk/run sport_detail relabel (PR #116) "
            "onto already-persisted workouts; dry-run by default, pass --apply "
            "to actually save"
        ),
    )
    p_backfill_sport_detail.add_argument("--athlete", required=True)
    p_backfill_sport_detail.add_argument(
        "--apply",
        action="store_true",
        help="persist the relabel (default: dry-run, prints changes without saving)",
    )

    p_backfill_cross_train_sport = subparsers.add_parser(
        "backfill-cross-train-sport",
        help=(
            "read-only report of historical cross_train workouts whose stored "
            "sport_detail (e.g. 'cycling/road') shows they were really cycling, "
            "predating the engine/cycling-coach Part C bike carve-out; always "
            "dry-run, no --apply flag -- Andrew applies any real change by hand"
        ),
    )
    p_backfill_cross_train_sport.add_argument("--athlete", required=True)

    p_validate_load_model = subparsers.add_parser(
        "validate-load-model",
        help=(
            "read-only diagnostic: compare projected (target) load against "
            "actual logged load across an athlete's history; always "
            "read-only, no --apply flag"
        ),
    )
    p_validate_load_model.add_argument("--athlete", required=True)

    p_invite = subparsers.add_parser(
        "invite", help="allowlist a beta user's Google email (server-side identity)"
    )
    p_invite.add_argument("email", help="the Google account email to allow")
    p_invite.add_argument(
        "--athlete",
        required=False,
        default=None,
        help=(
            "athlete slug this email signs in as; omit for a PENDING "
            "(self-service onboarding) invite with no athlete yet"
        ),
    )
    p_invite.add_argument("--note", help="optional freeform note")
    _add_database_url_arg(p_invite)

    p_list_invites = subparsers.add_parser("list-invites", help="list every allowlisted beta user")
    _add_database_url_arg(p_list_invites)

    p_revoke = subparsers.add_parser(
        "revoke-invite", help="remove a beta user from the allowlist"
    )
    p_revoke.add_argument("email", help="the Google account email to remove")
    _add_database_url_arg(p_revoke)

    p_onboard = subparsers.add_parser(
        "onboard",
        help=(
            "provision a brand-new athlete straight to the store (profile + zones + "
            "macro scaffold + first week + allowlist) from local YAML -- no repo commit"
        ),
    )
    p_onboard.add_argument(
        "--profile", required=True, help="path to a local (uncommitted) profile.yaml, athlete-tree format"
    )
    p_onboard.add_argument(
        "--events",
        help=(
            "path to a local events.yaml (athlete-tree format, a YAML list); omit to "
            "skip the macro scaffold/first week (profile + zones + allowlist only)"
        ),
    )
    p_onboard.add_argument(
        "--event",
        help=(
            "name or id-prefix of the target event within --events to scaffold the macro "
            "against; only required if --events has more than one event"
        ),
    )
    p_onboard.add_argument(
        "--current-volume",
        dest="current_volume",
        type=int,
        help="current weekly swim volume in meters -- with a resolved target event, required to scaffold the macro/first week",
    )
    p_onboard.add_argument("--peak-volume", dest="peak_volume", type=int)
    p_onboard.add_argument("--start", help="macro scaffold start date, YYYY-MM-DD, default today")
    p_onboard.add_argument(
        "--test-400",
        dest="test_400",
        help="400m CSS test time (MM:SS); with --test-200, overrides any css_pace_s_per_100m in --profile",
    )
    p_onboard.add_argument("--test-200", dest="test_200")
    p_onboard.add_argument("--email", required=True, help="the Google account email to allowlist for this new athlete")
    p_onboard.add_argument("--note", help="optional freeform note on the allowlist entry")
    _add_database_url_arg(p_onboard, creates_athlete=True)

    p_review_queue = subparsers.add_parser(
        "review-queue", help="print the library/ review queue, needs-judgment first"
    )
    p_review_queue.add_argument("--file", help="restrict to one library/ filename, e.g. 07-strength-dryland.md")
    p_review_queue.add_argument("--html", help="write a self-contained HTML review page to this path")
    p_review_queue.add_argument(
        "--json", action="store_true", help="print the machine-readable JSON form instead of the terminal report"
    )

    p_review_accept = subparsers.add_parser(
        "review-accept", help="strip the UNREVIEWED marker governing one or more review-queue ids"
    )
    p_review_accept.add_argument(
        "ids", nargs="+", help="review-queue item id(s), e.g. 07-strength-dryland.md#session-duration-45-minutes"
    )

    p_library_review_apply = subparsers.add_parser(
        "library-review-apply",
        help="apply ACCEPTED review-card decisions (POST /api/library/reviews) back into library/*.md",
    )
    p_library_review_apply.add_argument(
        "--dry-run", action="store_true", help="report what would change without writing anything"
    )

    p_rq_list = subparsers.add_parser(
        "research-queue-list",
        help="list open research_question feedback rows, optionally grouped by topic",
    )
    p_rq_list.add_argument(
        "--group-by-topic",
        dest="group_by_topic",
        action="store_true",
        help="group the output by context.topic instead of a flat list",
    )

    p_rq_resolve = subparsers.add_parser(
        "research-queue-resolve",
        help="mark one or more open research_question rows resolved, citing the answering library file(s)",
    )
    p_rq_resolve.add_argument("ids", nargs="+", help="feedback row id(s) (UUIDs) to resolve")
    p_rq_resolve.add_argument(
        "--library-file",
        dest="library_file",
        action="append",
        required=True,
        help="library/ filename that answers this question, e.g. 34-kettlebell-strength-programming.md "
        "(repeatable for multiple files)",
    )
    p_rq_resolve.add_argument("--note", required=True, help="human-readable summary of the resolution")
    p_rq_resolve.add_argument("--pr", type=int, default=None, help="PR number that shipped the answering content")
    p_rq_resolve.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="validate and report what would happen; write nothing",
    )

    p_rq_dismiss = subparsers.add_parser(
        "research-queue-dismiss",
        help="mark one open research_question row dismissed (duplicate/not_research/obsolete)",
    )
    p_rq_dismiss.add_argument("id", help="feedback row id (UUID) to dismiss")
    p_rq_dismiss.add_argument(
        "--reason",
        required=True,
        choices=["duplicate", "not_research", "obsolete"],
        help="why this row is being dismissed rather than resolved",
    )
    p_rq_dismiss.add_argument(
        "--duplicate-of",
        dest="duplicate_of",
        default=None,
        help="feedback row id (UUID) this is a duplicate of, when --reason duplicate",
    )
    p_rq_dismiss.add_argument("--note", required=True, help="human-readable reason for the dismissal")
    p_rq_dismiss.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="validate and report what would happen; write nothing",
    )

    return parser


def _cmd_goal_feasibility(args: argparse.Namespace, store: StoreInterface) -> int:
    """Print the two-layer feasibility band (`swim_coach.feasibility.goal_feasibility`) for a
    hypothetical `--metric`/`--target` goal as JSON, using the athlete's real threshold and
    workout history."""
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)
    today = date.fromisoformat(args.as_of) if args.as_of else athlete_today(athlete)
    goal = Goal(
        id=uuid.uuid4(), athlete_id=athlete.id, created=today, level="performance", statement="feasibility probe",
        sport=args.sport, metric=args.metric, target_value=args.target,
        target_date=date.fromisoformat(args.target_date) if args.target_date else None,
    )
    history = history_from_records(store.list_threshold_records(slug), store.list_workouts(slug))
    print(goal_feasibility(goal, athlete, today, history).model_dump_json())
    return 0


def _cmd_add_goal(args: argparse.Namespace, store: StoreInterface) -> int:
    """Append a goal from `--file` through `goals.add_goal`, so the hard feasibility rail applies:
    a beyond-ceiling goal is refused and an active 'unlikely' goal needs `--ack-words`."""
    slug = args.athlete
    try:
        athlete = store.load_athlete(slug)
    except Exception as exc:  # noqa: BLE001
        return _error_from_exception(_error_label(store, slug, "profile.yaml"), exc)
    try:
        raw = yaml.safe_load(Path(args.file).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return _error(f"cannot read {args.file}: {exc}")
    if not isinstance(raw, dict):
        return _error(f"{args.file} must be a YAML mapping of Goal fields")
    today = athlete_today(athlete)
    feas = None
    try:
        goal = Goal.model_validate({"id": uuid4(), "created": today, "status": "active", **raw, "athlete_id": athlete.id})
        history = history_from_records(store.list_threshold_records(slug), store.list_workouts(slug))
        feas = goal_feasibility(goal, athlete, today, history)
        if args.ack_words and feas.band == "unlikely":
            goal.feasibility_ack = acknowledge(goal, feas, "athlete", args.ack_words, today, slug)
        add_goal(athlete, goal, feasibility=feas, today=today, history=history)
    except (ValidationError, ValueError) as exc:
        return _error(str(exc), refused=bool(feas and feas.refused), needs_ack=bool(feas and feas.band == "unlikely"))
    store.save_athlete(athlete)
    print(json.dumps({"saved": True, "id": str(goal.id), "status": goal.status, "band": feas.band}))
    return 0


_COMMANDS = {
    "add-goal": _cmd_add_goal,
    "goal-feasibility": _cmd_goal_feasibility,
    "validate": _cmd_validate,
    "zones": _cmd_zones,
    "scaffold-macro": _cmd_scaffold_macro,
    "plan-week": _cmd_plan_week,
    "summarize": _cmd_summarize,
    "adapt": _cmd_adapt,
    "check-macro": _cmd_check_macro,
    "season-review": _cmd_season_review,
    "progression": _cmd_progression,
    "project": _cmd_project,
    "parse-coach-text": _cmd_parse_coach_text,
    "ingest": _cmd_ingest,
    "analyze": _cmd_analyze,
    "backfill-sport-detail": _cmd_backfill_sport_detail,
    "backfill-cross-train-sport": _cmd_backfill_cross_train_sport,
    "validate-load-model": _cmd_validate_load_model,
    "invite": _cmd_invite,
    "list-invites": _cmd_list_invites,
    "revoke-invite": _cmd_revoke_invite,
    "onboard": _cmd_onboard,
    "review-queue": _cmd_review_queue,
    "review-accept": _cmd_review_accept,
    "library-review-apply": _cmd_library_review_apply,
    "research-queue-list": _cmd_research_queue_list,
    "research-queue-resolve": _cmd_research_queue_resolve,
    "research-queue-dismiss": _cmd_research_queue_dismiss,
}


# Commands that may target the prod DB directly instead of the local
# FileStore tree via their own --database-url flag -- see
# `_add_database_url_arg`/`_select_store`. `onboard` (unlike the rest of this
# set) CREATES the athlete row itself -- see `_add_database_url_arg`'s
# `creates_athlete=True` help text.
_DB_CAPABLE_COMMANDS = {"invite", "list-invites", "revoke-invite", "onboard"}


def _select_store(args: argparse.Namespace) -> StoreInterface:
    """Pick the persistence backend for this invocation. Two independent
    mechanisms, checked in this order:

    1. The invite family's own --database-url flag (else $DATABASE_URL),
       for `invite`/`list-invites`/`revoke-invite`/`onboard` only -- lets
       those commands write the Supabase DB the deployed backend actually
       reads, instead of only the local file tree, without affecting any
       other command. Unchanged from before this slice.
    2. STORE_BACKEND=db (with DATABASE_URL) -- a small, engine-side mirror of
       `backend/app/store_factory.make_store`'s env vars/logic (the engine
       can't import `app.*`; `store_db.py`'s own docstring already
       anticipated engine-side DB consumers by keeping psycopg a lazy/
       optional import). This applies to EVERY command, which is what
       fixes the regression: production (`swim-coach-api`) has run with
       STORE_BACKEND=db since Phase 2.5, but `validate`/`zones`/
       `scaffold-macro`/`plan-week`/`summarize`/`adapt` -- the commands the
       /plan-week, /adapt, and /onboard-athlete skills shell out to -- have
       only ever constructed a FileStore, so every run against a
       STORE_BACKEND=db deployment was silently writing to a local YAML
       tree production never reads. Default (STORE_BACKEND unset, or
       "file") is untouched: FileStore over --base-dir, byte-for-byte the
       CLI's original, unconditional behavior.

    Never prints/logs a DSN -- it carries a password."""
    if args.command in _DB_CAPABLE_COMMANDS:
        database_url = getattr(args, "database_url", None) or os.environ.get("DATABASE_URL")
        if database_url:
            # Imported here, not at module top, so the rest of the CLI keeps
            # working without the optional 'db' extra (psycopg) installed.
            from swim_coach.store_db import DbStore

            return DbStore(dsn=database_url)

    store_backend = os.environ.get("STORE_BACKEND", "file")
    if store_backend == "db":
        database_url = (os.environ.get("DATABASE_URL") or "").strip()
        if not database_url:
            raise RuntimeError(
                "STORE_BACKEND=db requires DATABASE_URL (the Supabase "
                "transaction-pooler connection string) -- see .env.example"
            )
        from swim_coach.store_db import DbStore

        return DbStore(dsn=database_url)
    if store_backend != "file":
        raise RuntimeError(f"unknown STORE_BACKEND: {store_backend!r}")

    return FileStore(base_dir=args.base_dir)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        store = _select_store(args)
    except Exception as exc:  # noqa: BLE001 - never let the CLI crash with a traceback
        return _error(f"unexpected error: {exc}")

    handler = _COMMANDS[args.command]
    try:
        return handler(args, store)
    except Exception as exc:  # noqa: BLE001 - never let the CLI crash with a traceback
        return _error(f"unexpected error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
