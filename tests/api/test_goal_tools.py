"""Goal-interview chat tools (IDEA 010 Phase 3): season review, feasibility, save/list/revise/status,
the hard feasibility rail as structured tool errors, compact context, and routing."""

from __future__ import annotations


import pytest
from datetime import date
from swim_coach.store import FileStore

from app.context import build_per_request_context, route_library_files
from app.tools import TOOLS_SCHEMA, build_tool_handlers

# renee: CSS 90 s/100m. 85 = realistic, 62 = unlikely; a 1:56 marathon is beyond the human record.
WHY = "I want to feel strong on a long swim again, not prove anything"


def _h(athletes_dir):
    store = FileStore(base_dir=athletes_dir)
    return store, build_tool_handlers(store, slug="renee", expert_mode=False)


def _goals(store):
    return store.load_athlete("renee").goals


def test_all_six_tools_are_registered_with_schemas(athletes_dir) -> None:
    _, h = _h(athletes_dir)
    names = {"get_season_review", "check_goal_feasibility", "save_goal", "list_goals", "revise_goal", "set_goal_status"}
    assert names <= set(h) and names <= {t["name"] for t in TOOLS_SCHEMA}


def test_season_review_defaults_to_the_last_12_months(athletes_dir) -> None:
    _, h = _h(athletes_dir)
    review = h["get_season_review"]({})
    assert review["athlete"] == "renee"
    assert (date.fromisoformat(review["end"]) - date.fromisoformat(review["start"])).days == 365
    assert "error" in h["get_season_review"]({"start": "nope"})
    assert "error" in h["get_season_review"]({"start": "2026-02-01", "end": "2026-01-01"})


def test_feasibility_tool_bands_and_saves_nothing(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    assert h["check_goal_feasibility"]({"metric": "css_pace_s_per_100m", "target_value": 85})["band"] == "realistic"
    assert h["check_goal_feasibility"]({"metric": "marathon_time_s", "target_value": 7000})["refused"] is True
    assert "error" in h["check_goal_feasibility"]({"metric": "css_pace_s_per_100m"})
    assert _goals(store) == []


def test_save_an_open_goal_keeps_the_athletes_words(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    r = h["save_goal"]({"level": "outcome", "statement": "Swim across the lake", "why": WHY, "shared_with": "my sister"})
    assert r["saved"] is True and r["status"] == "active" and r["band"] is None
    (g,) = _goals(store)
    assert (g.statement, g.why, g.metric, g.shared_with) == ("Swim across the lake", WHY, None, "my sister")


def test_save_a_smart_goal_with_woop(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    r = h["save_goal"]({
        "level": "performance", "statement": "Hold a faster CSS", "metric": "css_pace_s_per_100m", "target_value": 85,
        "target_date": "2027-06-01", "obstacles": ["travel weeks"], "if_then": ["if I travel, then 2 short swims"],
        "minimum_version": "two swims a week", "review_on": "2027-01-15",
    })
    assert r["saved"] is True and r["band"] == "realistic"
    (g,) = _goals(store)
    assert g.target_value == 85 and g.if_then == ["if I travel, then 2 short swims"] and str(g.review_on) == "2027-01-15"


def test_a_marathon_beyond_the_record_is_refused_as_a_structured_error(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    r = h["save_goal"]({"level": "outcome", "statement": "Sub 1:56 marathon", "metric": "marathon_time_s", "target_value": 7000})
    assert r["code"] == "goal_refused" and "error" in r and r["evidence"] and "what_to_do" in r
    assert _goals(store) == []


def test_unlikely_active_goal_needs_ack_then_saves_with_the_athletes_words(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    goal = {"level": "performance", "statement": "CSS of 1:02", "metric": "css_pace_s_per_100m", "target_value": 62}
    blocked = h["save_goal"](goal)
    assert blocked["code"] == "needs_ack" and "ack_words" in blocked["what_to_do"] and _goals(store) == []

    ok = h["save_goal"]({**goal, "ack_words": "I know it is a long shot, I want it anyway"})
    assert ok["saved"] is True and ok["band"] == "unlikely"
    (g,) = _goals(store)
    assert g.feasibility_ack.role == "athlete" and g.feasibility_ack.words == "I know it is a long shot, I want it anyway"


def test_unlikely_goal_can_be_saved_as_a_draft_without_ack(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    r = h["save_goal"]({"level": "performance", "statement": "x", "metric": "css_pace_s_per_100m", "target_value": 62, "status": "draft"})
    assert r["saved"] is True and r["status"] == "draft"


@pytest.mark.parametrize("payload", [{"statement": "x"}, {"level": "dream", "statement": "x"}, {"level": "outcome"},
                                      {"level": "outcome", "statement": "x", "metric": "css_pace_s_per_100m"}])
def test_bad_input_is_an_error_not_a_crash(athletes_dir, payload) -> None:
    store, h = _h(athletes_dir)
    assert "error" in h["save_goal"](payload) and _goals(store) == []


def test_list_goals_hides_revised_by_default_and_filters_by_status(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    a = h["save_goal"]({"level": "outcome", "statement": "Open goal"})
    h["save_goal"]({"level": "process", "statement": "Swim 3x a week", "status": "draft"})
    h["revise_goal"]({"goal_id": a["id"], "statement": "Open goal v2"})
    assert [g["statement"] for g in h["list_goals"]({})["goals"]] == ["Swim 3x a week", "Open goal v2"]
    assert h["list_goals"]({"status": "draft"})["count"] == 1
    assert h["list_goals"]({"status": "all"})["count"] == 3
    assert "error" in h["list_goals"]({"status": "bogus"})


def test_revise_retires_the_old_goal_and_never_deletes(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    a = h["save_goal"]({"level": "outcome", "statement": "Old words"})
    r = h["revise_goal"]({"goal_id": a["id"][:8], "statement": "New words", "why": WHY})
    assert r["saved"] is True and r["retired"] == a["id"]
    old, new = _goals(store)
    assert (old.status, str(old.retired_by)) == ("revised", r["id"]) and (new.statement, new.why) == ("New words", WHY)
    assert "error" in h["revise_goal"]({"goal_id": "ffffffff", "statement": "x"})


def test_revising_into_a_refused_or_unacknowledged_goal_is_blocked_and_changes_nothing(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    a = h["save_goal"]({"level": "performance", "statement": "CSS", "metric": "css_pace_s_per_100m", "target_value": 85})
    assert h["revise_goal"]({"goal_id": a["id"], "target_value": 62})["code"] == "needs_ack"
    assert len(_goals(store)) == 1 and _goals(store)[0].status == "active"
    ok = h["revise_goal"]({"goal_id": a["id"], "target_value": 62, "ack_words": "still want it"})
    assert ok["saved"] is True and _goals(store)[1].feasibility_ack.words == "still want it"


def test_set_goal_status_never_deletes(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    a = h["save_goal"]({"level": "outcome", "statement": "Let it go"})
    assert h["set_goal_status"]({"goal_id": a["id"], "status": "released"})["status"] == "released"
    assert len(_goals(store)) == 1
    assert "error" in h["set_goal_status"]({"goal_id": a["id"], "status": "revised"})


def test_activating_an_unacknowledged_unlikely_draft_is_blocked(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    a = h["save_goal"]({"level": "performance", "statement": "x", "metric": "css_pace_s_per_100m", "target_value": 62, "status": "draft"})
    assert h["set_goal_status"]({"goal_id": a["id"], "status": "active"})["code"] == "needs_ack"
    assert h["set_goal_status"]({"goal_id": a["id"], "status": "active", "ack_words": "yes"})["updated"] is True


# --- per-request context ---------------------------------------------------------------------


def _context(store, athletes_dir) -> str:
    return build_per_request_context(store, "renee", expert_mode=False)


def test_context_counts_suggested_supporting_goals_until_they_are_agreed(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    head = h["save_goal"]({"level": "outcome", "statement": "Finish the long race"})["id"]
    draft = h["save_goal"]({"level": "process", "statement": "Long session on Saturdays", "status": "draft", "parent_id": head})["id"]
    waiting = _context(store, athletes_dir)
    assert "1 suggested supporting goal(s)" in waiting and "Long session on Saturdays" not in waiting
    h["set_goal_status"]({"goal_id": draft, "status": "active"})
    agreed = _context(store, athletes_dir)
    assert "suggested supporting" not in agreed and "Long session on Saturdays" in agreed


def test_context_shows_active_goals_compactly_and_not_the_full_record(athletes_dir) -> None:
    store, h = _h(athletes_dir)
    before = _context(store, athletes_dir)
    assert "Active goals" not in before
    h["save_goal"]({"level": "performance", "statement": "Hold a faster CSS", "why": WHY, "metric": "css_pace_s_per_100m",
                    "target_value": 85, "target_date": "2027-06-01", "review_on": "2027-01-15",
                    "obstacles": ["travel weeks"], "if_then": ["if I travel then two swims"]})
    h["save_goal"]({"level": "process", "statement": "Released one", "status": "draft"})
    after = _context(store, athletes_dir)
    assert "Active goals" in after and "Hold a faster CSS" in after and "css_pace_s_per_100m" in after and "2027-01-15" in after
    assert "Released one" not in after  # draft goals are not shown
    assert WHY not in after and "travel weeks" not in after  # the full record stays behind list_goals
    assert after.count("Hold a faster CSS") == 1  # not duplicated through the profile JSON
    assert len(after) - len(before) < 900  # tiny: roughly 150 tokens for one goal


# --- routing ---------------------------------------------------------------------------------


@pytest.mark.parametrize("message", ["Help me set a goal for next season", "what should I aim for in 2027?",
                                      "my season goals feel too big", "are my goals realistic?"])
def test_goal_vocabulary_routes_to_the_goal_setting_card(message) -> None:
    assert "50-goal-setting.md" in route_library_files(message)


def test_feasibility_vocabulary_also_routes_the_trainability_card() -> None:
    assert "51-goal-feasibility-trainability.md" in route_library_files("is a 4.5 w/kg FTP realistic for me?")
