"""Goal helpers (IDEA 010). Goals live on `Athlete.goals` and are never deleted: revising a
goal creates a new `Goal` and retires the old one (`status="revised"`, `retired_by`), the
same never-delete history `AthleteNote` keeps. These functions mutate the in-memory
`Athlete`; the caller saves it through the store. Pure and deterministic -- no I/O.
"""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID, uuid4

from swim_coach.feasibility import FeasibilityHistory, FeasibilityResult, goal_feasibility
from swim_coach.models import Athlete, Goal, GoalLevel, GoalStatus

# "revised" is only ever set by `revise_goal`, which also records `retired_by`.
_SETTABLE_STATUSES: tuple[str, ...] = ("draft", "active", "achieved", "released")


def _find(athlete: Athlete, goal_id: UUID) -> Goal:
    for goal in athlete.goals:
        if goal.id == goal_id:
            return goal
    raise KeyError(f"no goal {goal_id} for athlete {athlete.slug}")


def _enforce_feasibility(
    athlete: Athlete, goal: Goal, feasibility: FeasibilityResult | None,
    today: date | None, history: FeasibilityHistory | None,
) -> None:
    """The IDEA 010 Phase 2b hard rail (see `add_goal`). `feasibility` wins when supplied;
    otherwise a numeric goal is checked here against `athlete` (+ optional `history`) as of
    `today` (default `goal.created`). Open goals and unmodelled metrics pass."""
    if feasibility is None:
        if goal.metric is None:
            return
        feasibility = goal_feasibility(goal, athlete, today or goal.created, history)
    if feasibility.refused:
        raise ValueError(
            f"goal refused: target {goal.target_value:g} {goal.metric} is beyond the human ceiling "
            f"({'; '.join(feasibility.evidence)}). See {feasibility.library}."
        )
    if feasibility.band == "unlikely" and goal.status == "active":
        ack = goal.feasibility_ack
        if ack is None or ack.band != "unlikely":
            raise ValueError(
                f"goal banded 'unlikely' ({'; '.join(feasibility.evidence)}): an active goal needs a "
                "FeasibilityAck (feasibility.acknowledge) from the athlete or their coach"
            )


def add_goal(
    athlete: Athlete, goal: Goal, *, feasibility: FeasibilityResult | None = None,
    today: date | None = None, history: FeasibilityHistory | None = None,
) -> Goal:
    """Append `goal`. Rejects a duplicate id or a `parent_id` that is not one of the
    athlete's goals.

    HARD RAIL -- an Andrew-requested exception to the engine's advisory-only rule (IDEA 010
    Phase 2b, library/51): raises `ValueError` when the goal's feasibility is `beyond_ceiling`
    (refused, any status), or `unlikely` with `status="active"` and no `feasibility_ack`.
    Pass a precomputed `feasibility` (best: built with real `history`), or let it be computed
    from the athlete record; without `history` an elite athlete is judged on `ftp_watts`/CSS
    alone."""
    if any(existing.id == goal.id for existing in athlete.goals):
        raise ValueError(f"goal {goal.id} already exists")
    if goal.parent_id is not None and all(g.id != goal.parent_id for g in athlete.goals):
        raise ValueError(f"parent goal {goal.parent_id} not found")
    _enforce_feasibility(athlete, goal, feasibility, today, history)
    athlete.goals.append(goal)
    return goal


def revise_goal(
    athlete: Athlete, goal_id: UUID, *, today: date, feasibility: FeasibilityResult | None = None,
    history: FeasibilityHistory | None = None, **changes: Any,
) -> Goal:
    """Replace a goal without deleting it: build a new `Goal` from the old one plus `changes`
    (fresh id, `created=today`), mark the old one `revised` with `retired_by` set, and
    re-point goals that served the old one (`parent_id`) at the new one. The new goal
    is validated before anything is mutated, so a bad revision leaves the athlete untouched.
    Same hard feasibility rail as `add_goal`; a changed metric/target/date drops the old
    `feasibility_ack` unless `changes` supplies a new one."""
    old = _find(athlete, goal_id)
    if old.status == "revised":
        raise ValueError(f"goal {goal_id} was already revised (see retired_by)")
    data = old.model_dump()
    data.update(changes)
    data.update(id=uuid4(), created=today, retired_by=None)
    if "feasibility_ack" not in changes and any(
        k in changes for k in ("metric", "target_value", "target_date", "sport")
    ):
        data["feasibility_ack"] = None
    new = Goal.model_validate(data)
    _enforce_feasibility(athlete, new, feasibility, today, history)
    old.status = "revised"
    old.retired_by = new.id
    for child in athlete.goals:
        if child.parent_id == old.id:
            child.parent_id = new.id
    athlete.goals.append(new)
    return new


def set_goal_status(athlete: Athlete, goal_id: UUID, status: GoalStatus) -> Goal:
    """Move a goal between draft/active/achieved/released. Use `revise_goal` for "revised"."""
    if status not in _SETTABLE_STATUSES:
        raise ValueError(f"status {status!r} cannot be set directly; use revise_goal for 'revised'")
    goal = _find(athlete, goal_id)
    goal.status = status
    return goal


def active_goals(athlete: Athlete, *, level: GoalLevel | None = None) -> list[Goal]:
    """Goals with `status == "active"`, optionally only one `level`."""
    return [g for g in athlete.goals if g.status == "active" and (level is None or g.level == level)]
