"""set_week_volume_target: changes a saved week's target, with the +8%/week confirmation."""

from __future__ import annotations

import pytest
from swim_coach.store import FileStore

from app.tools import build_tool_handlers

WEEK = "2026-W29"
PREVIOUS_WEEK = "2026-W28"


@pytest.fixture
def store(athletes_dir) -> FileStore:
    store = FileStore(base_dir=athletes_dir)
    previous = store.load_week("renee", PREVIOUS_WEEK)
    previous.target_volume_m = 10_000
    store.save_week("renee", previous)
    week = previous.model_copy(update={"iso_week": WEEK, "target_volume_m": 10_000}, deep=True)
    store.save_week("renee", week)
    return store


def _tool(store: FileStore, **kwargs):
    return build_tool_handlers(store, slug="renee", expert_mode=False, **kwargs)["set_week_volume_target"]


def test_small_change_is_saved_and_sessions_are_untouched(store) -> None:
    before = store.load_week("renee", WEEK)
    result = _tool(store)({"iso_week": WEEK, "target_volume_m": 10_500})
    after = store.load_week("renee", WEEK)
    assert result["updated"] is True and result["previous_target_m"] == 10_000
    assert after.target_volume_m == 10_500
    assert after.sessions == before.sessions
    assert after.confirmations == []


def test_increase_past_the_rail_is_refused_without_words(store) -> None:
    result = _tool(store)({"iso_week": WEEK, "target_volume_m": 12_000})
    assert result["updated"] is False
    assert result["needs_confirmation"] == ["confirm-weekly-volume-ramp"]
    assert store.load_week("renee", WEEK).target_volume_m == 10_000


def test_confirmed_increase_records_who_confirmed(store) -> None:
    tool = _tool(store, confirmer_role="coach", confirmer_id="tim")
    result = tool({"iso_week": WEEK, "target_volume_m": 12_000, "athlete_words": "yes, go to 12k"})
    after = store.load_week("renee", WEEK)
    assert result["updated"] is True and after.target_volume_m == 12_000
    (record,) = after.confirmations
    assert (record.finding_id, record.role, record.id, record.words) == (
        "confirm-weekly-volume-ramp", "coach", "tim", "yes, go to 12k",
    )


@pytest.mark.parametrize("bad", [-1, 1.5, "12000", True, None])
def test_invalid_target_is_an_error(store, bad) -> None:
    result = _tool(store)({"iso_week": WEEK, "target_volume_m": bad})
    assert result["updated"] is False and "error" in result
    assert store.load_week("renee", WEEK).target_volume_m == 10_000


def test_missing_week_is_an_error(store) -> None:
    result = _tool(store)({"iso_week": "2027-W10", "target_volume_m": 9_000})
    assert result["updated"] is False and "no saved week plan" in result["error"]
