"""Goal-interview chat tools (IDEA 010 Phase 3): `get_season_review`, `check_goal_feasibility`,
`save_goal`, `list_goals`, `revise_goal`, `set_goal_status`.

Everything numeric comes from the engine (`swim_coach.season_review`, `feasibility`, `goals`); this
module only validates input, applies the engine's hard feasibility rail through `goals.add_goal` /
`goals.revise_goal`, and turns a refusal into a structured tool result the coach can act on (never a
500). Goals are never deleted -- revising retires the old goal. The athlete's own words (`statement`,
`why`) are personal and are never logged; ids, level and band are.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

from pydantic import ValidationError
from swim_coach.athlete_time import athlete_today
from swim_coach.feasibility import FeasibilityHistory, FeasibilityResult, acknowledge, goal_feasibility, history_from_records
from swim_coach.goals import add_goal, revise_goal, set_goal_status
from swim_coach.models import Athlete, Goal
from swim_coach.season_review import season_review
from swim_coach.store import StoreInterface

from app.logging_config import get_logger
from app.tool_errors import storage_error

log = get_logger(__name__)

DEFAULT_REVIEW_DAYS = 365
_GOAL_FIELDS = (
    "season", "parent_id", "statement", "why", "real_goal", "sport", "metric", "target_value", "target_date",
    "event_id", "minimum_version", "obstacles", "if_then", "shared_with", "after_plan", "review_on",
)
_ACK_HINT = (
    "This goal is banded 'unlikely'. Tell the athlete plainly what the band and evidence say, ask whether they "
    "still want it, and only when they say so in their own words call save_goal again with `ack_words` set to "
    "those exact words. Never invent the acknowledgement."
)


def _error(message: str, code: str, **extra: Any) -> dict[str, Any]:
    return {"error": message, "code": code, **extra}


def _load(store: StoreInterface, slug: str) -> tuple[Athlete | None, dict[str, Any] | None]:
    try:
        return store.load_athlete(slug), None
    except Exception as exc:  # noqa: BLE001 - tool boundary: the coach gets a structured storage error
        log.error("storage read failed", what="athlete profile", exc_info=True)
        return None, storage_error("athlete profile", exc)


def _history(store: StoreInterface, slug: str) -> FeasibilityHistory:
    return history_from_records(store.list_threshold_records(slug), store.list_workouts(slug))


def _parse_date(value: Any, name: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO date (YYYY-MM-DD), got {value!r}") from exc


def handle_get_season_review(input_data: dict[str, Any], *, store: StoreInterface, slug: str) -> dict[str, Any]:
    """The deterministic season review for [start, end] (default: the last 12 months)."""
    athlete, err = _load(store, slug)
    if err:
        return err
    try:
        end = _parse_date(input_data["end"], "end") if input_data.get("end") else athlete_today(athlete)
        start = _parse_date(input_data["start"], "start") if input_data.get("start") else end - timedelta(days=DEFAULT_REVIEW_DAYS)
        review = season_review(athlete, store, start, end)
    except ValueError as exc:
        return _error(str(exc), "bad_input", input_problem=True)
    log.info("season review read", athlete=slug, start=start.isoformat(), end=end.isoformat())
    return review.model_dump(mode="json")


def _probe(athlete: Athlete, today: date, input_data: dict[str, Any]) -> Goal:
    return Goal(
        id=uuid.uuid4(), athlete_id=athlete.id, created=today, level="performance", statement="feasibility probe",
        sport=input_data.get("sport"), metric=input_data.get("metric"), target_value=input_data.get("target_value"),
        target_date=_parse_date(input_data["target_date"], "target_date") if input_data.get("target_date") else None,
    )


def handle_check_goal_feasibility(input_data: dict[str, Any], *, store: StoreInterface, slug: str) -> dict[str, Any]:
    """Band a hypothetical numeric goal realistic/stretch/unlikely/beyond_ceiling. Persists nothing."""
    if not input_data.get("metric") or input_data.get("target_value") is None:
        return _error("metric and target_value are required", "bad_input", input_problem=True)
    athlete, err = _load(store, slug)
    if err:
        return err
    today = athlete_today(athlete)
    try:
        goal = _probe(athlete, today, input_data)
    except (ValueError, ValidationError) as exc:
        return _error(str(exc)[:300], "bad_input", input_problem=True)
    result = goal_feasibility(goal, athlete, today, _history(store, slug))
    log.info("goal feasibility checked", athlete=slug, metric=goal.metric, band=result.band, refused=result.refused)
    return result.model_dump(mode="json")


def _fields(input_data: dict[str, Any]) -> dict[str, Any]:
    return {k: input_data[k] for k in _GOAL_FIELDS if input_data.get(k) is not None}


def _blocked(exc: ValueError, feas: FeasibilityResult | None) -> dict[str, Any]:
    if feas is not None and feas.refused:
        return _error(
            str(exc), "goal_refused", band=feas.band, ceiling_value=feas.ceiling_value, evidence=feas.evidence,
            what_to_do="Do not save this goal. Tell the athlete plainly what the ceiling is and offer a smaller or "
                       "differently-shaped target (or an open goal). Do not praise the original goal.",
        )
    if feas is not None and feas.band == "unlikely":
        return _error(str(exc), "needs_ack", band=feas.band, evidence=feas.evidence, what_to_do=_ACK_HINT)
    return _error(str(exc), "bad_input", input_problem=True)


def _with_ack(goal: Goal, feas: FeasibilityResult, ack_words: Any, today: date, slug: str) -> None:
    if isinstance(ack_words, str) and ack_words.strip() and feas.band == "unlikely":
        goal.feasibility_ack = acknowledge(goal, feas, "athlete", ack_words.strip(), today, slug)


def _summary(goal: Goal) -> dict[str, Any]:
    return goal.model_dump(mode="json", exclude_none=True, exclude={"schema_version", "athlete_id"})


def _invalid(exc: ValidationError) -> dict[str, Any]:
    first = exc.errors()[0]
    return _error(f"invalid goal: {first['loc']} {first['msg']}", "bad_input", input_problem=True)


def handle_save_goal(input_data: dict[str, Any], *, store: StoreInterface, slug: str) -> dict[str, Any]:
    """Save a goal. Open goals (no metric/target) and SMART ones are equally valid. The engine's hard
    rail refuses a beyond-ceiling goal and an active 'unlikely' goal without the athlete's `ack_words`."""
    if input_data.get("level") not in ("outcome", "performance", "process"):
        return _error("level must be outcome, performance or process", "bad_input", input_problem=True)
    if not str(input_data.get("statement") or "").strip():
        return _error("statement is required: the goal in the athlete's own words", "bad_input", input_problem=True)
    athlete, err = _load(store, slug)
    if err:
        return err
    today = athlete_today(athlete)
    try:
        goal = Goal.model_validate({
            **_fields(input_data), "id": uuid.uuid4(), "athlete_id": athlete.id, "created": today,
            "level": input_data["level"], "status": input_data.get("status") or "active",
        })
    except ValidationError as exc:
        return _invalid(exc)
    history = _history(store, slug)
    feas = goal_feasibility(goal, athlete, today, history)
    _with_ack(goal, feas, input_data.get("ack_words"), today, slug)
    try:
        add_goal(athlete, goal, feasibility=feas, today=today, history=history)
    except ValueError as exc:
        log.warn("goal blocked", athlete=slug, level=goal.level, band=feas.band, refused=feas.refused)
        return _blocked(exc, feas)
    store.save_athlete(athlete)
    log.info("goal saved", athlete=slug, goal_id=str(goal.id), level=goal.level, status=goal.status, band=feas.band)
    return {"saved": True, "id": str(goal.id), "status": goal.status, "band": feas.band, "evidence": feas.evidence,
            "goal": _summary(goal)}


def _find(athlete: Athlete, ref: Any) -> Goal | str:
    text = str(ref or "").strip().lower()
    hits = [g for g in athlete.goals if len(text) >= 4 and str(g.id).startswith(text)]
    if len(hits) == 1:
        return hits[0]
    return f"goal id {ref!r} " + ("is ambiguous" if hits else "matched no goal (use list_goals)")


def handle_list_goals(input_data: dict[str, Any], *, store: StoreInterface, slug: str) -> dict[str, Any]:
    """The athlete's goals, never-deleted history included (revised goals only when asked for)."""
    athlete, err = _load(store, slug)
    if err:
        return err
    status = input_data.get("status")
    if status not in (None, "all", "draft", "active", "achieved", "released", "revised"):
        return _error(f"unknown status {status!r}", "bad_input", input_problem=True)
    goals = [g for g in athlete.goals if status == "all" or (g.status == status if status else g.status != "revised")]
    return {"count": len(goals), "goals": [_summary(g) for g in goals]}


def handle_revise_goal(input_data: dict[str, Any], *, store: StoreInterface, slug: str) -> dict[str, Any]:
    """Replace a goal without deleting it (new goal, old one marked revised). Same hard rail as save_goal."""
    athlete, err = _load(store, slug)
    if err:
        return err
    old = _find(athlete, input_data.get("goal_id"))
    if isinstance(old, str):
        return _error(old, "bad_input", input_problem=True)
    today = athlete_today(athlete)
    changes = _fields(input_data)
    history = _history(store, slug)
    try:
        merged = Goal.model_validate({**old.model_dump(), **changes, "id": uuid.uuid4(), "created": today,
                                      "retired_by": None, "feasibility_ack": None})
    except ValidationError as exc:
        return _invalid(exc)
    feas = goal_feasibility(merged, athlete, today, history)
    _with_ack(merged, feas, input_data.get("ack_words"), today, slug)
    if merged.feasibility_ack is not None:
        changes["feasibility_ack"] = merged.feasibility_ack
    try:
        new = revise_goal(athlete, old.id, today=today, feasibility=feas, history=history, **changes)
    except ValueError as exc:
        log.warn("goal revision blocked", athlete=slug, goal_id=str(old.id), band=feas.band, refused=feas.refused)
        return _blocked(exc, feas)
    store.save_athlete(athlete)
    log.info("goal revised", athlete=slug, old_id=str(old.id), goal_id=str(new.id), band=feas.band)
    return {"saved": True, "id": str(new.id), "retired": str(old.id), "band": feas.band, "evidence": feas.evidence,
            "goal": _summary(new)}


def handle_set_goal_status(input_data: dict[str, Any], *, store: StoreInterface, slug: str) -> dict[str, Any]:
    """Move a goal to draft/active/achieved/released. Activating a numeric goal re-runs the hard rail."""
    athlete, err = _load(store, slug)
    if err:
        return err
    goal = _find(athlete, input_data.get("goal_id"))
    if isinstance(goal, str):
        return _error(goal, "bad_input", input_problem=True)
    status = input_data.get("status")
    if status == "active" and goal.metric is not None and goal.status != "active":
        today = athlete_today(athlete)
        feas = goal_feasibility(goal, athlete, today, _history(store, slug))
        _with_ack(goal, feas, input_data.get("ack_words"), today, slug)
        if feas.refused or (feas.band == "unlikely" and goal.feasibility_ack is None):
            return _blocked(ValueError(f"cannot activate: {'; '.join(feas.evidence)}"), feas)
    try:
        set_goal_status(athlete, goal.id, status)
    except ValueError as exc:
        return _error(str(exc), "bad_input", input_problem=True)
    store.save_athlete(athlete)
    log.info("goal status set", athlete=slug, goal_id=str(goal.id), status=status)
    return {"updated": True, "id": str(goal.id), "status": goal.status}


def _prop(kind: str, description: str) -> dict[str, Any]:
    return {"type": kind, "description": description}


_STR_LIST = {"type": "array", "items": {"type": "string"}}
_GOAL_PROPS: dict[str, Any] = {
    "statement": _prop("string", "The goal in the athlete's own words, verbatim."),
    "why": _prop("string", "Why it matters to them, verbatim."),
    "real_goal": _prop("string", "The curiosity behind any number."),
    "season": _prop("string", "e.g. '2027'."),
    "sport": _prop("string", "bike | run | swim (informational)."),
    "metric": _prop("string", "Only if they want a number (ftp_watts, wkg, css_pace_s_per_100m, marathon_time_s...). Needs target_value."),
    "target_value": _prop("number", "Numeric target for `metric`."),
    "target_date": _prop("string", "ISO date."),
    "event_id": _prop("string", "Event id this serves."),
    "parent_id": _prop("string", "Outcome goal id a performance/process goal serves."),
    "minimum_version": _prop("string", "What counts as a win on a bad week."),
    "obstacles": {**_STR_LIST, "description": "WOOP obstacles, athlete's words."},
    "if_then": {**_STR_LIST, "description": "If-then plans."},
    "shared_with": _prop("string", "Who knows and why; omit = private."),
    "after_plan": _prop("string", "Break, maintenance, and when the next goal is chosen."),
    "review_on": _prop("string", "ISO date to revisit."),
    "ack_words": _prop("string", "ONLY the athlete's own words acknowledging an 'unlikely' band, after you told them the band."),
}

GOAL_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_season_review",
        "description": "Deterministic look-back (races, CTL = training load, volume mix, consistency, health) for the goal interview. Default window: last 12 months. Cite its numbers; never compute your own.",
        "input_schema": {"type": "object", "properties": {"start": _prop("string", "ISO date."), "end": _prop("string", "ISO date.")},
                         "required": [], "additionalProperties": False},
    },
    {
        "name": "check_goal_feasibility",
        "description": "Band a numeric goal realistic/stretch/unlikely/beyond_ceiling from the athlete's own history. Saves nothing. Call BEFORE reacting to any numeric goal; never praise it first.",
        "input_schema": {"type": "object", "properties": {
            "metric": _prop("string", "ftp_watts, wkg, css_pace_s_per_100m, marathon_time_s ..."),
            "target_value": _prop("number", "Target in the metric's units."),
            "target_date": _prop("string", "ISO date; default a 52-week runway."), "sport": _prop("string", "bike | run | swim.")},
            "required": ["metric", "target_value"], "additionalProperties": False},
    },
    {
        "name": "save_goal",
        "description": ("Save a goal. An open goal (no metric/target) is as valid as a SMART one. Beyond-ceiling goals are refused; an "
                        "active 'unlikely' goal returns code needs_ack until the athlete acknowledges in their own words (`ack_words`)."),
        "input_schema": {"type": "object", "properties": {
            "level": {"type": "string", "enum": ["outcome", "performance", "process"]},
            "status": {"type": "string", "enum": ["draft", "active"], "description": "Default active."}, **_GOAL_PROPS},
            "required": ["level", "statement"], "additionalProperties": False},
    },
    {
        "name": "list_goals",
        "description": "The athlete's goals in full. Default: everything except revised; `status` filters, 'all' includes revised.",
        "input_schema": {"type": "object", "properties": {"status": {"type": "string", "enum": ["draft", "active", "achieved", "released", "revised", "all"]}},
                         "required": [], "additionalProperties": False},
    },
    {
        "name": "revise_goal",
        "description": "Change a goal (never deleted: a new goal replaces it, the old is marked revised). Pass only the changed fields. Same feasibility rail as save_goal.",
        "input_schema": {"type": "object", "properties": {"goal_id": _prop("string", "Goal id (or its first 8 chars)."), **_GOAL_PROPS},
                         "required": ["goal_id"], "additionalProperties": False},
    },
    {
        "name": "set_goal_status",
        "description": "Mark a goal draft/active/achieved/released (release it when the athlete lets it go; never delete).",
        "input_schema": {"type": "object", "properties": {
            "goal_id": _prop("string", "Goal id (or its first 8 chars)."),
            "status": {"type": "string", "enum": ["draft", "active", "achieved", "released"]},
            "ack_words": _GOAL_PROPS["ack_words"]}, "required": ["goal_id", "status"], "additionalProperties": False},
    },
]
