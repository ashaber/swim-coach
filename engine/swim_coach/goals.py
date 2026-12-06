"""Goal helpers (IDEA 010). Goals live on `Athlete.goals` and are never deleted: revising a
goal creates a new `Goal` and retires the old one (`status="revised"`, `retired_by`), the
same never-delete history `AthleteNote` keeps. These functions mutate the in-memory
`Athlete`; the caller saves it through the store. Pure and deterministic -- no I/O.
"""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID, uuid4

from swim_coach.models import Athlete, Goal, GoalLevel, GoalStatus

# "revised" is only ever set by `revise_goal`, which also records `retired_by`.
_SETTABLE_STATUSES: tuple[str, ...] = ("draft", "active", "achieved", "released")


def _find(athlete: Athlete, goal_id: UUID) -> Goal:
    for goal in athlete.goals:
        if goal.id == goal_id:
            return goal
    raise KeyError(f"no goal {goal_id} for athlete {athlete.slug}")


def add_goal(athlete: Athlete, goal: Goal) -> Goal:
    """Append `goal`. Rejects a duplicate id or a `parent_id` that is not one of the
    athlete's goals."""
    if any(existing.id == goal.id for existing in athlete.goals):
        raise ValueError(f"goal {goal.id} already exists")
    if goal.parent_id is not None and all(g.id != goal.parent_id for g in athlete.goals):
        raise ValueError(f"parent goal {goal.parent_id} not found")
    athlete.goals.append(goal)
    return goal


def revise_goal(athlete: Athlete, goal_id: UUID, *, today: date, **changes: Any) -> Goal:
    """Replace a goal without deleting it: build a new `Goal` from the old one plus `changes`
    (fresh id, `created=today`), mark the old one `revised` with `retired_by` set. The new goal
    is validated before anything is mutated, so a bad revision leaves the athlete untouched."""
    old = _find(athlete, goal_id)
    if old.status == "revised":
        raise ValueError(f"goal {goal_id} was already revised (see retired_by)")
    data = old.model_dump()
    data.update(changes)
    data.update(id=uuid4(), created=today, retired_by=None)
    new = Goal.model_validate(data)
    old.status = "revised"
    old.retired_by = new.id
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
