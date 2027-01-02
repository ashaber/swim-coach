"""Unit tests for `app.context`: the cacheable system prefix must be
byte-identical across different user messages (no leaked per-request data),
and keyword routing must pick sensible library files."""

from __future__ import annotations

import inspect
import re
import json
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from swim_coach.store import FileStore

from swim_coach.models import HealthStatus, ThresholdRecord, WorkoutAnalytics, WorkoutLap, WorkoutPause

from app.context import (
    FOCUSED_WORKOUT_LAPS_CAP,
    build_context_block,
    build_messages,
    build_routed_library_text,
    build_per_request_context,
    build_per_request_context_and_sizes,
    build_routed_block,
    build_system,
    build_system_blocks,
    find_workout_by_id,
    render_focused_session,
    render_focused_workout,
    route_info_for_logging,
    route_library_files,
    summarize_rollup,
)
from fakes import make_event, make_session, make_wellness, make_workout
from swim_coach.load import (
    ctl_atl_tsb_series,
    daily_loads as compute_daily_loads,
    wellness_baseline_deviation,
)


def test_system_block_a_is_byte_identical_regardless_of_message(library_dir) -> None:
    # build_system_blocks takes no per-request argument at all -- calling it
    # twice with nothing to vary is the point: there is no code path by
    # which per-request data could leak in.
    block_1 = build_system_blocks(library_dir)
    block_2 = build_system_blocks(library_dir)
    assert block_1 == block_2


def test_system_block_a_is_byte_identical_across_messages_for_fixed_sport_scope(library_dir) -> None:
    # Block A no longer takes zero arguments (Finding 1's fix threads
    # athlete_sports through it), but it must still be byte-stable across
    # different MESSAGES for the same athlete sport scope.
    block_1 = build_system_blocks(library_dir, athlete_sports=["swim_pool", "swim_ow"])
    block_2 = build_system_blocks(library_dir, athlete_sports=["swim_pool", "swim_ow"])
    assert block_1 == block_2


def test_system_block_a_excludes_cycling_content_for_undeclared_or_swim_only_athlete(
    library_dir,
) -> None:
    # Core Finding-1 guarantee for system block A specifically (not just
    # block B's routed files): the cycling library file's own INDEX.md row
    # and its topic-routing rows must never reach a swim-only (or
    # undeclared -- every real athlete today) athlete's system prompt at
    # all, full stop. `00-conventions.md`'s own generic tag-scheme
    # documentation mentions the filename once as an example of the
    # `[EVIDENCE: cycling]` tag -- that's fine, out of scope for this
    # guarantee (it's not cycling training GUIDANCE, and isn't gated by the
    # INDEX.md sport-scope markers) -- so this checks the INDEX.md row's own
    # distinctive content, not the bare filename string.
    default_text = build_system_blocks(library_dir)[0]["text"]
    swim_only_text = build_system_blocks(library_dir, athlete_sports=["swim_pool", "swim_ow"])[0][
        "text"
    ]
    for text in (default_text, swim_only_text):
        assert "First cycling-native library file" not in text
        assert "Power zones, FTP, %FTP training zones for cycling" not in text
        assert "library-index:sport-scope" not in text  # markers never leak as visible text


def test_system_block_a_includes_cycling_content_for_bike_athlete(library_dir) -> None:
    text = build_system_blocks(library_dir, athlete_sports=["bike"])[0]["text"]
    assert "23-cycling-training.md" in text
    assert "Coggan 7-zone" in text  # the file's own INDEX.md row summary
    assert "library-index:sport-scope" not in text  # markers stripped either way


def test_system_block_a_has_cache_control(library_dir) -> None:
    blocks = build_system_blocks(library_dir)
    assert len(blocks) == 1
    assert blocks[0]["cache_control"] == {"type": "ephemeral"}
    assert "CRITICAL SAFETY WARNING" in blocks[0]["text"]
    # IDEA 025 step 1: reference_list.md (~58k tokens) no longer rides block A
    # at all -- it was paid on every cold cache start regardless of whether
    # the turn cited anything. Only the entries the routed topic files
    # actually cite are attached now (see build_routed_library_text), plus
    # the lookup_reference tool for anything else.
    assert "# library/reference_list.md" not in blocks[0]["text"]
    assert "Research Reference List" not in blocks[0]["text"]


def test_system_block_a_preserves_safety_and_grounding_invariants(library_dir) -> None:
    # The coach-voice softening pass (backend/coach-voice) must not touch a
    # single word of these -- the safety override and rules 3/4/5 are the
    # invariants that make this a coaching aid, not a chatbot. Asserted by
    # content fragments so a wording tweak elsewhere in the block can't
    # accidentally satisfy the test without the substance surviving.
    text = build_system_blocks(library_dir)[0]["text"]
    # Safety override, verbatim in substance.
    assert "CRITICAL SAFETY WARNING" in text
    assert "acute physical distress" in text
    assert "Pause training, alert your support crew" in text
    # Rule 3: "I don't know" + flag_for_coach_review -- the whole research
    # queue depends on this never softening into improvisation.
    assert '"I don\'t know"' in text
    assert "flag_for_coach_review" in text
    assert "research_gap" in text
    assert "needs_human_review" in text
    # An explicit request to reach the real human coach, and a low-confidence
    # high-stakes call, must both always flag for human review too.
    assert "EXPLICITLY asks to talk to" in text
    assert "high-stakes" in text
    # The safety override must ALSO trigger a parallel, invisible-to-the-
    # athlete flag_for_coach_review call -- not just the fixed warning text.
    assert "acute safety override triggered" in text
    # Rule 4: never hand-compute, never exceed engine caps.
    assert "Never hand-compute zones, loads, or volumes" in text
    assert "ramp-cap" in text
    # Rule 5 (revised 2026-09-21, Andrew): no silent changes AND no hand-offs -- show a draft,
    # and once the athlete agrees the coach WRITES it; it may never say it cannot.
    assert "No silent changes, and no hand-offs" in text
    assert "propose_adaptation" in text
    assert "you never persist a plan change" not in text


def test_system_block_a_instructs_recheck_of_race_dates_before_labelling_sessions(
    library_dir,
) -> None:
    # Defect 2: on a long chat the coach re-labelled a race date as a
    # training session. PERSONA_AND_RULES must make race dates a first-class
    # fact the coach re-checks before naming any session that falls on one.
    text = build_system_blocks(library_dir)[0]["text"]
    assert "race date" in text.lower()
    assert "Upcoming events" in text  # names the pinned per-request block
    assert "re-check" in text.lower() or "recheck" in text.lower()


def test_system_block_a_instructs_concise_plan_build_replies(library_dir) -> None:
    # Defect 1b: the coach must NOT narrate a whole plan as a big markdown
    # table in the same turn it does the thinking + tool call (that's what
    # blows the token ceiling). Short summary + render_plan_table for the
    # full table.
    text = build_system_blocks(library_dir)[0]["text"]
    assert "render_plan_table" in text
    assert "author_macro_plan" in text and "author_week_plan" in text
    # The instruction to keep the narrated reply short on a plan-build turn.
    lowered = text.lower()
    assert "short summary" in lowered or "keep your reply" in lowered or "concise" in lowered


def test_system_block_a_has_voice_section_with_warmth_and_firmness(library_dir) -> None:
    text = build_system_blocks(library_dir)[0]["text"]
    assert "## Voice" in text
    # Warmth.
    assert "warm" in text.lower()
    # Firmness/guidance -- not just encouragement.
    assert "Encouraging does not mean soft" in text
    assert "NEVER soften a real warning" in text


def test_system_block_a_voice_bounds_response_length(library_dir) -> None:
    # The athlete-facing replies must stay TLDR-scannable: bottom line first,
    # a paragraph or two, not an essay -- with expert mode exempted so its
    # full evidence trail isn't truncated.
    text = build_system_blocks(library_dir)[0]["text"]
    assert "phone between sets" in text
    assert "not an essay" in text
    assert "Expert mode is the exception" in text


def test_system_block_a_rule_2_covers_both_asker_modes(library_dir) -> None:
    # Evidence-surfacing is asker-mode-conditional, but the conditioning
    # lives entirely inside the byte-stable system text (it references the
    # existing per-request "Asker mode" line rather than the system block
    # being forked per request) -- so the SAME stable block must describe
    # both branches.
    text = build_system_blocks(library_dir)[0]["text"]
    assert "Athlete mode" in text
    assert "Expert mode" in text
    assert "Asker mode" in text
    # Athlete-mode guidance: no raw tag strings in chat prose.
    assert "no raw tag strings like" in text or "don't recite it" in text
    # Expert-mode guidance: unchanged full rigor, tags/confidence named.
    assert "[EVIDENCE: swim-ultra]" in text
    assert "Confidence:" in text
    assert "Test:" in text


def test_full_system_is_byte_identical_across_two_different_questions_in_same_bucket(
    library_dir,
) -> None:
    # Both route to 03-periodization.md via different keywords ("cut" vs "repeat").
    system_1 = build_system(library_dir, "why did this week get cut?", context_cache_ttl="5m")
    system_2 = build_system(library_dir, "why was this week repeated instead of advanced?", context_cache_ttl="5m")
    assert system_1 == system_2


def test_system_differs_across_different_buckets(library_dir) -> None:
    pace_system = build_system(library_dir, "what pace should I swim the long set at?", context_cache_ttl="5m")
    ow_system = build_system(library_dir, "what pace should I expect in a wetsuit?", context_cache_ttl="5m")
    # Block A (index 0) is identical; block B (index 1) differs by bucket.
    assert pace_system[0] == ow_system[0]
    assert pace_system[1] != ow_system[1]


def test_route_library_files_pace_question() -> None:
    files = route_library_files("What pace should I swim my Z2 set at?")
    assert "04-css-intensity-anchors.md" in files


def test_route_library_files_open_water_question() -> None:
    files = route_library_files("How should I adjust my pace for a wetsuit swim in chop?")
    assert "05-open-water-pace-inference.md" in files


def test_route_library_files_long_swim_question() -> None:
    files = route_library_files("How big should my next long swim be after the last milestone?")
    assert "06-long-swim-progression.md" in files


def test_route_library_files_default_bucket_when_no_keyword_matches() -> None:
    files = route_library_files("What's the weather like for swimming today?")
    assert files  # falls back to the default bucket, never empty
    assert "03-periodization.md" in files


def test_route_library_files_strength_question_reaches_07() -> None:
    files = route_library_files("What exercises should I do for my dryland strength session?")
    assert "07-strength-dryland.md" in files


def test_route_library_files_set_structure_question_reaches_14() -> None:
    files = route_library_files("What should my warm-up and main set look like today?")
    assert "14-swim-set-structure.md" in files


# --- 33/34/35 routing (2026-09-23 nutrition/kettlebell/return-from-layoff --
# --- research build): general/all-athlete files, not sport-scoped. -------


def test_route_library_files_creatine_question_reaches_33() -> None:
    files = route_library_files("Should I take creatine supplements?")
    assert "33-daily-nutrition-and-supplements.md" in files


def test_route_library_files_kettlebell_question_reaches_34() -> None:
    files = route_library_files("What kettlebell exercises should I do for my strength session?")
    assert "34-kettlebell-strength-programming.md" in files


def test_route_library_files_layoff_question_reaches_35() -> None:
    files = route_library_files("I'm coming back after 5 months off, how fast can I ramp up?")
    assert "35-return-from-layoff.md" in files


def test_route_library_files_unrelated_question_excludes_33_34_35() -> None:
    files = route_library_files("What pace should I swim my Z2 set at?")
    assert "33-daily-nutrition-and-supplements.md" not in files
    assert "34-kettlebell-strength-programming.md" not in files
    assert "35-return-from-layoff.md" not in files


def test_route_library_files_planning_question_reaches_37() -> None:
    # engine/plan-check-red-team PR 3: 37-plan-authoring-guide.md is routed
    # ONLY on planning turns (never the always-on system-block-A prefix --
    # see test_system_block_a_is_byte_identical_regardless_of_message).
    files = route_library_files("Can you build my plan for the next block of the season?")
    assert "37-plan-authoring-guide.md" in files


def test_route_library_files_race_debrief_question_reaches_37() -> None:
    files = route_library_files("Let's do the race debrief and adapt next block's plan.")
    assert "37-plan-authoring-guide.md" in files


def test_route_library_files_unrelated_question_excludes_37() -> None:
    files = route_library_files("What pace should I swim my Z2 set at?")
    assert "37-plan-authoring-guide.md" not in files


def test_route_library_files_macro_season_question_reaches_37_and_36() -> None:
    # Real production failure (2026-09-27): "Build my macro for the rest of
    # the CX season" routed 37 alone (keywords "macro"/"season") -- 36, the
    # evidence dossier behind check_macro's own constants (ramp caps, the
    # taper cut-fraction band), never routed at all. 36 now always rides
    # along with 37 (a minimal, dedicated MAX_ROUTED_FILES exception -- see
    # route_library_files's own docstring/comments), so the coach has the
    # evidence on hand to defend or challenge a red-team finding honestly.
    files = route_library_files("Build my macro for the rest of the CX season and write workouts through Oct 18")
    assert "37-plan-authoring-guide.md" in files
    assert "36-plan-authoring-limits.md" in files


def test_route_library_files_unrelated_question_excludes_36_too() -> None:
    files = route_library_files("What pace should I swim my Z2 set at?")
    assert "36-plan-authoring-limits.md" not in files


# --- sport-scope filtering (IDEA 008: never surface cycling content to a ---
# --- swim-only athlete, or vice versa; see context.filter_files_by_sport_
# --- scope's own docstring) ---------------------------------------------


def test_route_library_files_cycling_keyword_excluded_when_sports_none() -> None:
    # Real review bug (PR #167 review, Finding 1), reproduced exactly here:
    # every real athlete today has Athlete.sports=None -- the ORIGINAL
    # behavior treated that as "apply no filtering," so cycling content
    # reached 100% of real athletes (all swim-only) whenever their message
    # happened to match a cycling keyword. `athlete_sports=None` must now
    # resolve to swim-only, same as `Athlete.effective_sports`, so the
    # cycling file never reaches an undeclared (real, today) athlete.
    files = route_library_files("What's my FTP zone for this ride?")
    assert "23-cycling-training.md" not in files


def test_route_library_files_reviewer_repro_no_cycling_leak_with_sports_none() -> None:
    # The reviewer's own live repro, verified word-for-word: previously
    # returned ['03-periodization.md', '06-long-swim-progression.md',
    # '23-cycling-training.md'] -- cycling content reaching a swim-only
    # athlete (every real athlete has athlete_sports=None today).
    files = route_library_files(
        "Should I ride my road bike on recovery days?", athlete_sports=None
    )
    assert "23-cycling-training.md" not in files


def test_route_library_files_bike_athlete_reaches_cycling_file() -> None:
    files = route_library_files(
        "What's my FTP zone for this ride?", athlete_sports=["bike"]
    )
    assert "23-cycling-training.md" in files


# --- 30-altitude-power-adjustment.md routing (2026-09-14 defect) -----------
# Real gap: the file existed (PR #187) but was never wired into keyword
# routing at all -- no entry in _LIBRARY_FILES_IN_PRIORITY_ORDER or
# _KEYWORD_ROUTES, unlike 23-cycling-training.md's real
# _CYCLING_KEYWORD_ROUTES entries. A general "at what elevation would
# adjustments matter" question had nothing to route to; the coach could
# only see a per-workout altitude_context string once a ride had already
# been analyzed. Mirrors the cycling routing tests above exactly.
def test_route_library_files_bike_athlete_reaches_altitude_file() -> None:
    files = route_library_files(
        "At what elevation would this ride's power have been affected?",
        athlete_sports=["bike"],
    )
    assert "30-altitude-power-adjustment.md" in files


def test_route_library_files_altitude_keyword_variants_all_route() -> None:
    for message in (
        "does altitude affect my power output",
        "I was climbing at high elevation for most of the ride",
        "how does elevation gain change my effective FTP",
    ):
        files = route_library_files(message, athlete_sports=["bike"])
        assert "30-altitude-power-adjustment.md" in files, message


def test_route_library_files_swim_only_athlete_excludes_altitude_file() -> None:
    # Same IDEA 008 sport-scope guarantee 23-cycling-training.md already
    # gets: a swim-configured athlete's altitude-keyword-matching question
    # must never route to a bike-only file, even though the keyword matched.
    files = route_library_files(
        "does altitude affect my power output", athlete_sports=["swim_pool", "swim_ow"]
    )
    assert "30-altitude-power-adjustment.md" not in files


def test_route_library_files_altitude_leak_excluded_with_sports_none() -> None:
    # Same reviewer repro pattern as cycling's own
    # test_route_library_files_reviewer_repro_no_cycling_leak_with_sports_none
    # -- every real athlete has athlete_sports=None today, which must
    # resolve to swim-only, not "no filtering."
    files = route_library_files("does altitude affect my power output", athlete_sports=None)
    assert "30-altitude-power-adjustment.md" not in files


def test_route_library_files_swim_only_athlete_excludes_cycling_file() -> None:
    # The core IDEA 008 guarantee: a swim-configured athlete's cycling-
    # keyword-matching question must never route to 23-cycling-training.md,
    # even though the keyword matched.
    files = route_library_files(
        "What's my FTP zone for this ride?", athlete_sports=["swim_pool", "swim_ow"]
    )
    assert "23-cycling-training.md" not in files


def test_route_library_files_off_scope_question_falls_back_not_empty() -> None:
    # Real review bug fixed here (PR #167 review, Finding 8): the reviewer's
    # own live repro -- a swim_ow-only athlete asking a mountain-bike-
    # keyword-matching question -- used to return [] entirely (no topic
    # grounding at all, not even a graceful default), because
    # `DEFAULT_ROUTE_FILES`'s fallback ran BEFORE sport-scope filtering, so
    # filtering could empty an already-non-empty matched set. The fallback
    # must re-apply AFTER filtering so a routed block is never empty for a
    # sport-scoped athlete.
    files = route_library_files(
        "my mountain bike ride left my knee sore", athlete_sports=["swim_ow"]
    )
    assert files  # never empty
    assert "23-cycling-training.md" not in files  # still correctly excluded
    assert "03-periodization.md" in files  # DEFAULT_ROUTE_FILES fallback


def test_route_library_files_swim_only_athlete_swim_routing_unaffected() -> None:
    # Sport-scope filtering must not touch UNSCOPED files -- a swim
    # athlete's ordinary swim-keyword routing is untouched.
    files = route_library_files(
        "What pace should I swim my Z2 set at?", athlete_sports=["swim_pool", "swim_ow"]
    )
    assert "04-css-intensity-anchors.md" in files


def test_filter_files_by_sport_scope_none_resolves_to_swim_only() -> None:
    # Real review bug fixed here (PR #167 review, Finding 1): None used to
    # be a no-op (no filtering at all); it must now behave exactly like an
    # explicit swim-only athlete, since that's every real athlete today.
    from app.context import filter_files_by_sport_scope

    files = ["03-periodization.md", "23-cycling-training.md"]
    assert filter_files_by_sport_scope(files, None) == ["03-periodization.md"]
    assert filter_files_by_sport_scope(files, None) == filter_files_by_sport_scope(
        files, ["swim_pool", "swim_ow"]
    )


def test_filter_files_by_sport_scope_unscoped_file_never_excluded() -> None:
    from app.context import filter_files_by_sport_scope

    # 03-periodization.md has no declared sport scope -- it must survive
    # filtering for ANY athlete_sports value, bike-only included.
    files = ["03-periodization.md", "23-cycling-training.md"]
    assert filter_files_by_sport_scope(files, ["bike"]) == files


def test_filter_files_by_sport_scope_is_symmetric_not_cycling_special_cased(
    monkeypatch,
) -> None:
    # Proves the mechanism itself is generic (works "or the reverse"), using
    # a synthetic swim-scoped file -- no real swim library file is scoped
    # today, but the filter function must not special-case cycling.
    import app.context as context_module

    monkeypatch.setitem(
        context_module._LIBRARY_FILE_SPORT_SCOPE,
        "99-fake-swim-only.md",
        frozenset({"swim_pool"}),
    )
    files = ["99-fake-swim-only.md", "23-cycling-training.md"]
    assert context_module.filter_files_by_sport_scope(files, ["bike"]) == [
        "23-cycling-training.md"
    ]
    assert context_module.filter_files_by_sport_scope(files, ["swim_pool"]) == [
        "99-fake-swim-only.md"
    ]


def test_every_bike_numbered_library_file_is_sport_scoped() -> None:
    # web/resources-tab-library-review build: the Resources tab's card view
    # reuses _LIBRARY_FILE_SPORT_SCOPE directly (not just chat's
    # _KEYWORD_ROUTES) to decide what a swim-only athlete may see, so every
    # file that self-declares "Sport scope: `bike`" in its own header must
    # be listed here even if chat doesn't route to it yet.
    import app.context as context_module

    for n in (23, 24, 25, 26, 27, 28, 29, 30, 31, 32):
        matches = [f for f in context_module._LIBRARY_FILE_SPORT_SCOPE if f.startswith(f"{n}-")]
        assert matches, f"{n}-*.md should be in _LIBRARY_FILE_SPORT_SCOPE"
        assert context_module._LIBRARY_FILE_SPORT_SCOPE[matches[0]] == frozenset({"bike"})


def test_routed_block_attaches_cited_entries_not_the_whole_bibliography(library_dir) -> None:
    # IDEA 025 step 1 fix: COACH_ROUTED_LIBRARY_IN_MESSAGE is unset in
    # production, so build_routed_block (system block B) -- not
    # build_routed_library_text -- is the path that's actually live. It must
    # attach the cited entries itself, or the coach loses citations
    # entirely on the default config. It must still never embed the whole
    # ~58k-token bibliography.
    block = build_routed_block(library_dir, "is creatine worth taking daily?", cache_ttl="5m")
    assert "## library/reference_list.md entries cited by the files above" in block[0]["text"]
    assert "Chilibeck P.D. et al. (2017)" in block[0]["text"]
    assert "Research Reference List" not in block[0]["text"]  # the file's own H1, never embedded
    assert block[0]["cache_control"] == {"type": "ephemeral"}


def test_block_a_is_identical_whatever_the_message_so_topic_changes_only_rewrite_block_b(library_dir) -> None:
    fuel = build_system(library_dir, "how should I fuel a 4 hour ride?", context_cache_ttl="5m")
    pace = build_system(library_dir, "what pace should I swim at?", context_cache_ttl="5m")
    assert fuel[0] == pace[0]  # the stable, cached prefix (persona + conventions + index)
    assert fuel[1] != pace[1]  # only the routed topic files differ


def test_reference_list_whole_bibliography_never_rides_build_system(library_dir) -> None:
    # IDEA 025 step 1: the WHOLE ~58k-token bibliography is never part of
    # build_system's output (neither block A nor block B) -- only the cited
    # entries are, attached in block B by default (build_routed_block,
    # production's live path since COACH_ROUTED_LIBRARY_IN_MESSAGE is unset)
    # or on the message when that flag is set (build_routed_library_text).
    blocks = build_system(library_dir, "what pace should I swim at?", context_cache_ttl="5m")
    full = "\n".join(b["text"] for b in blocks)
    assert "Research Reference List" not in full  # the file's own H1 title

    library_text = build_routed_library_text(library_dir, "what pace should I swim at?")
    assert "## library/reference_list.md entries cited by the files above" in library_text


def test_build_messages_shape_with_history() -> None:
    history = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello!"},
    ]
    messages = build_messages(message="what's next?", history=history, cache_ttl="5m")
    assert len(messages) == 3
    # History is replayed verbatim (byte-stable, cacheable); the newest
    # message carries only the athlete's own text -- context-trim build,
    # Phase 2 moved the athlete's per-request context into system block C
    # (build_context_block), so it never touches `messages` at all any more.
    assert messages[0] == {"role": "user", "content": "hi"}
    assert messages[1]["role"] == "assistant"
    assert messages[1]["content"][0]["text"] == "hello!"
    assert messages[2] == {"role": "user", "content": "what's next?"}


def _history_of(n_turns: int) -> list[dict[str, str]]:
    history: list[dict[str, str]] = []
    for i in range(n_turns):
        history.append({"role": "user", "content": f"question {i}"})
        history.append({"role": "assistant", "content": f"answer {i}"})
    return history


def test_build_messages_is_fully_determined_by_message_and_history(app_env) -> None:
    # Nothing athlete-data-shaped rides `messages` any more -- build_messages doesn't even take
    # a store/slug, so the SAME (message, history, library_text) always produces byte-identical
    # output regardless of what the athlete's own data does between calls. (The athlete-data-
    # sensitive half now lives in build_context_block -- see the tests below.)
    store = FileStore(base_dir=app_env)
    history = _history_of(3)
    first = build_messages(message="q3", history=history, cache_ttl="5m")
    store.save_workout("renee", make_workout(date=date.today(), sport="bike"))
    second = build_messages(message="q3", history=history, cache_ttl="5m")

    assert first == second


def test_context_block_reflects_current_data_on_the_latest_call(app_env) -> None:
    # Freshness must survive the move to a cached block: a workout logged between calls shows up
    # in the very next request's block C.
    store = FileStore(base_dir=app_env)
    workout = make_workout(date=date.today(), sport="bike")
    store.save_workout("renee", workout)

    block = build_context_block(store, "renee", expert_mode=False)

    assert f'"id": "{workout.id}"' in block[0]["text"]


def test_build_messages_marks_end_of_history_as_cache_breakpoint() -> None:
    history = _history_of(2)
    messages = build_messages(message="q2", history=history, cache_ttl="5m")

    breakpoint_msg = messages[-2]
    assert breakpoint_msg["role"] == "assistant"
    assert breakpoint_msg["content"] == [
        {"type": "text", "text": "answer 1", "cache_control": {"type": "ephemeral"}}
    ]
    # exactly one breakpoint in messages -- the API allows 4 total; system
    # blocks A/C/B can use up to 3 of them (see build_system's docstring)
    marked = [
        m for m in messages if isinstance(m["content"], list)
        and any("cache_control" in b for b in m["content"])
    ]
    assert len(marked) == 1


def test_build_messages_shape_without_history() -> None:
    messages = build_messages(message="hello coach", history=[], cache_ttl="5m")
    assert messages == [{"role": "user", "content": "hello coach"}]


def test_per_request_context_computes_age_and_shows_sex_when_dob_set(app_env) -> None:
    # The production bug this build fixes: with no demographic fields on
    # Athlete at all, the coach guessed an age/sex from nothing. Once a real
    # dob/sex is on file, the rendered context must show a computed age (not
    # a stored one -- age drifts, dob doesn't) and the sex, as fact.
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    athlete = athlete.model_copy(
        update={"dob": date(1969, 3, 14), "sex": "female", "height_cm": 168.0, "weight_kg": 63.5}
    )
    store.save_athlete(athlete)

    text = build_per_request_context(store, "renee", expert_mode=False)
    profile_section = text.split("### Profile")[1].split("### Current week plan")[0]

    expected_age = (
        date.today().year
        - 1969
        - ((date.today().month, date.today().day) < (3, 14))
    )
    assert f'"age": {expected_age}' in profile_section
    assert '"sex": "female"' in profile_section
    assert '"height_cm": 168.0' in profile_section
    assert '"weight_kg": 63.5' in profile_section


def test_per_request_context_omits_age_when_no_dob(app_env) -> None:
    # Renee's real profile.yaml (as committed) carries none of the new
    # demographic fields -- must render without crashing and without a
    # fabricated age.
    store = FileStore(base_dir=app_env)
    text = build_per_request_context(store, "renee", expert_mode=False)
    profile_section = text.split("### Profile")[1].split("### Current week plan")[0]
    assert '"age"' not in profile_section


def test_per_request_context_reflects_expert_mode(app_env) -> None:
    store = FileStore(base_dir=app_env)
    expert_text = build_per_request_context(store, "renee", expert_mode=True)
    athlete_text = build_per_request_context(store, "renee", expert_mode=False)
    assert "expert" in expert_text.lower()
    assert "expert" not in athlete_text.lower().split("current week")[0]


def test_per_request_context_includes_summarize_rollup(app_env) -> None:
    store = FileStore(base_dir=app_env)
    text = build_per_request_context(store, "renee", expert_mode=False)
    assert "compliance_pct" in text
    assert "load_ratio_7d_28d" in text


def _health_status(athlete_id: uuid.UUID, **overrides) -> HealthStatus:
    data: dict = dict(
        id=uuid.uuid4(),
        athlete_id=athlete_id,
        reported_at=datetime.now(timezone.utc),
        reported_by="athlete",
        source="self_reported",
        description="Right shoulder's been sharp on catch-up drills.",
        restriction="light_only",
    )
    data.update(overrides)
    return HealthStatus(**data)


def test_per_request_context_no_active_health_status_message_when_none_on_file(app_env) -> None:
    store = FileStore(base_dir=app_env)
    text = build_per_request_context(store, "renee", expert_mode=False)
    health_section = text.split("### Health status")[1].split("### Current week plan")[0]
    assert "No active health status is on file" in health_section
    assert "NOT a confirmation" in health_section


def test_per_request_context_shows_active_health_status(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    entry = _health_status(
        athlete.id,
        description="Sharp shoulder pain on catch-up drills",
        restriction="light_only",
    )
    store.save_health_status("renee", entry)

    text = build_per_request_context(store, "renee", expert_mode=False)
    health_section = text.split("### Health status")[1].split("### Current week plan")[0]

    assert "ACTIVE HEALTH STATUS ON FILE" in health_section
    assert "light_only" in health_section
    assert "Sharp shoulder pain on catch-up drills" in health_section
    assert "No active health status is on file" not in health_section


def test_per_request_context_omits_resolved_health_status_from_active_block(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    entry = _health_status(
        athlete.id,
        description="Old resolved shoulder issue",
        restriction="light_only",
        resolved=True,
        resolved_at=datetime.now(timezone.utc),
    )
    store.save_health_status("renee", entry)

    text = build_per_request_context(store, "renee", expert_mode=False)
    health_section = text.split("### Health status")[1].split("### Current week plan")[0]

    assert "No active health status is on file" in health_section
    assert "Old resolved shoulder issue" not in health_section


def test_per_request_context_shows_all_unresolved_entries_not_just_the_newest(app_env) -> None:
    # Real review bug fixed before merge: an older, still-unresolved entry
    # must NOT silently disappear from the "active" view just because a
    # newer, unrelated one was logged later -- nothing auto-resolves an
    # entry, so both are genuinely active simultaneously and BOTH must be
    # visible to the model's judgment, not just whichever was reported last.
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    older = _health_status(
        athlete.id,
        description="older issue",
        reported_at=datetime(2026, 8, 1, tzinfo=timezone.utc),
    )
    newer = _health_status(
        athlete.id,
        description="newer issue",
        reported_at=datetime(2026, 8, 20, tzinfo=timezone.utc),
    )
    store.save_health_status("renee", older)
    store.save_health_status("renee", newer)

    text = build_per_request_context(store, "renee", expert_mode=False)
    health_section = text.split("### Health status")[1].split("### Current week plan")[0]

    assert "newer issue" in health_section
    assert "older issue" in health_section
    assert "2 ACTIVE HEALTH STATUSES ON FILE" in health_section


def test_per_request_context_active_health_status_shows_new_fields_when_set(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    entry = _health_status(
        athlete.id,
        description="Shoulder flare-up again, same spot",
        restriction="light_only",
        body_region="shoulder",
        onset="gradual",
        severity="moderate",
    )
    store.save_health_status("renee", entry)

    text = build_per_request_context(store, "renee", expert_mode=False)
    health_section = text.split("### Health status")[1].split("### Current week plan")[0]

    assert "Body region: shoulder" in health_section
    assert "Onset: gradual" in health_section
    assert "Severity: moderate" in health_section


def test_per_request_context_active_health_status_omits_unset_new_fields(app_env) -> None:
    # Matches the ORIGINAL PR's own "minimal entry" convention: none of the
    # new fields set must render none of their lines -- never "Body region:
    # None" or similar noise.
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    entry = _health_status(
        athlete.id,
        description="Sharp shoulder pain on catch-up drills",
        restriction="light_only",
    )
    store.save_health_status("renee", entry)

    text = build_per_request_context(store, "renee", expert_mode=False)
    health_section = text.split("### Health status")[1].split("### Current week plan")[0]

    assert "Body region" not in health_section
    assert "Onset:" not in health_section
    assert "Severity:" not in health_section


# --- threshold history (dated, per-sport FTP/LTHR/CSS log) -----------------


def _threshold_record(athlete_id: uuid.UUID, **overrides) -> ThresholdRecord:
    data: dict = dict(
        id=uuid.uuid4(),
        athlete_id=athlete_id,
        sport="bike",
        metric="ftp_watts",
        value=263.0,
        measured_at=date(2026, 9, 1),
        source="ramp_test",
    )
    data.update(overrides)
    return ThresholdRecord(**data)


def _threshold_section(text: str) -> str:
    return text.split("### Threshold history")[1].split("### Current week plan")[0]


def test_per_request_context_no_threshold_history_message_when_none_on_file(app_env) -> None:
    store = FileStore(base_dir=app_env)
    text = build_per_request_context(store, "renee", expert_mode=False)
    section = _threshold_section(text)
    assert "No threshold-test history is on file" in section
    assert "does NOT mean the athlete has no real threshold" in section


def test_per_request_context_shows_threshold_history_entry(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    entry = _threshold_record(athlete.id, value=263.0, source="ramp_test")
    store.save_threshold_record("renee", entry)

    text = build_per_request_context(store, "renee", expert_mode=False)
    section = _threshold_section(text)

    assert "bike / ftp_watts" in section
    assert "263.0" in section
    assert "ramp test" in section
    assert "2026-09-01" in section
    assert "No threshold-test history is on file" not in section


def test_per_request_context_shows_both_old_and_recent_threshold_readings_never_picks_a_winner(
    app_env,
) -> None:
    # ThresholdRecord's own design decision, verified end-to-end here: an
    # old self-reported value and a recent field test must BOTH be visible
    # to the coach's judgment -- the context render never silently drops or
    # picks between them.
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    old = _threshold_record(
        athlete.id,
        value=350.0,
        measured_at=date(2016, 1, 1),
        source="self_reported_historical",
        notes="I was 350w 10 years ago",
    )
    recent = _threshold_record(
        athlete.id, value=263.0, measured_at=date(2026, 9, 1), source="ramp_test"
    )
    store.save_threshold_record("renee", old)
    store.save_threshold_record("renee", recent)

    text = build_per_request_context(store, "renee", expert_mode=False)
    section = _threshold_section(text)

    assert "350.0" in section
    assert "263.0" in section
    assert "I was 350w 10 years ago" in section
    assert "2 reading(s)" in section
    # Newest first within the group.
    assert section.index("263.0") < section.index("350.0")


def test_per_request_context_threshold_history_groups_by_sport_and_metric(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    bike_ftp = _threshold_record(athlete.id, sport="bike", metric="ftp_watts", value=263.0)
    swim_css = _threshold_record(
        athlete.id, sport="swim_pool", metric="css_pace_s_per_100m", value=90.0
    )
    store.save_threshold_record("renee", bike_ftp)
    store.save_threshold_record("renee", swim_css)

    text = build_per_request_context(store, "renee", expert_mode=False)
    section = _threshold_section(text)

    assert "bike / ftp_watts" in section
    assert "swim_pool / css_pace_s_per_100m" in section
    assert "2 sport/metric combination(s)" in section


def test_per_request_context_ranks_more_severe_restriction_first_when_multiple_active(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    milder_but_newer = _health_status(
        athlete.id,
        description="minor cold",
        restriction="light_only",
        reported_at=datetime(2026, 8, 20, tzinfo=timezone.utc),
    )
    severe_but_older = _health_status(
        athlete.id,
        description="shoulder injury, no training",
        restriction="no_training",
        reported_at=datetime(2026, 8, 1, tzinfo=timezone.utc),
    )
    store.save_health_status("renee", milder_but_newer)
    store.save_health_status("renee", severe_but_older)

    text = build_per_request_context(store, "renee", expert_mode=False)
    health_section = text.split("### Health status")[1].split("### Current week plan")[0]

    # The more severe (no_training) entry must be listed BEFORE the milder
    # (light_only) one, even though it was reported earlier.
    assert health_section.index("shoulder injury") < health_section.index("minor cold")


def test_summarize_rollup_ctl_atl_tsb_uses_full_history_but_windows_output(app_env) -> None:
    # `loads = daily_loads(workouts)` inside summarize_rollup already sees
    # the FULL logged history -- the CTL/ATL series must be computed from
    # that same full history (so the exponential average gets a real
    # warm-up), but the returned "ctl_atl_tsb" list must only include the
    # dates that fall inside the requested weeks-N window, same
    # window-relative convention `wellness_trend`'s "trend" field uses.
    store = FileStore(base_dir=app_env)
    as_of = date(2026, 7, 6)  # Monday
    workouts = [
        # Well before the 1-week window -- exists only to warm up CTL/ATL.
        make_workout(date=as_of - timedelta(days=100), rpe=6, duration_min=60.0, avg_pace_s_per_100m=None),
        # Inside the window.
        make_workout(date=as_of + timedelta(days=1), rpe=7, duration_min=45.0, avg_pace_s_per_100m=None),
    ]
    for w in workouts:
        store.save_workout("renee", w)

    rollup = summarize_rollup(store, "renee", weeks=1, as_of=as_of, workouts=workouts)

    assert "ctl_atl_tsb" in rollup
    span_start, span_end = as_of, as_of + timedelta(days=6)
    full_series = ctl_atl_tsb_series(compute_daily_loads(workouts))
    expected = [
        [d.isoformat(), round(ctl, 1), round(atl, 1), round(tsb, 1)]
        for d, ctl, atl, tsb in full_series
        if span_start <= d <= span_end
    ]
    assert expected, "test setup should produce a non-empty windowed series"
    assert rollup["ctl_atl_tsb"] == expected
    # The 100-day-old workout falls outside the window, but its effect on
    # CTL/ATL should still be visible -- i.e. this isn't just recomputed
    # from `window_loads` alone (which would start the recursion at zero
    # right at span_start instead of carrying warmed-up history into it).
    window_only_series = ctl_atl_tsb_series(
        {d: v for d, v in compute_daily_loads(workouts).items() if span_start <= d <= span_end}
    )
    window_only_first_ctl = window_only_series[0][1]
    full_history_first_ctl = full_series[
        [d for d, _, _, _ in full_series].index(span_start)
    ][1]
    assert full_history_first_ctl != pytest.approx(window_only_first_ctl)


def test_summarize_rollup_includes_wellness_baseline_deviation(app_env) -> None:
    # Same shape/field-naming as the "ctl_atl_tsb" pattern above: a
    # separate, distinctly-named key -- never folded into "ctl_atl_tsb" --
    # computed from the FULL wellness history (not window_wellness), so a
    # short weeks=N window doesn't starve the 28-day chronic baseline.
    store = FileStore(base_dir=app_env)
    as_of = date(2026, 7, 28)
    entries = [
        make_wellness(date=as_of - timedelta(days=i), resting_hr=44, hrv=None)
        for i in range(7, 28)
    ] + [
        make_wellness(date=as_of - timedelta(days=i), resting_hr=60, hrv=None)
        for i in range(0, 7)
    ]
    for entry in entries:
        store.save_wellness("renee", entry)

    rollup = summarize_rollup(store, "renee", weeks=1, as_of=as_of, workouts=[])

    assert "wellness_baseline_deviation" in rollup
    expected = wellness_baseline_deviation(entries, as_of)
    assert rollup["wellness_baseline_deviation"] == {
        "resting_hr_pct_deviation": round(expected["resting_hr_pct_deviation"], 1),
        "hrv_pct_deviation": expected["hrv_pct_deviation"],
    }
    assert rollup["wellness_baseline_deviation"]["resting_hr_pct_deviation"] == pytest.approx(25.0)
    assert rollup["wellness_baseline_deviation"]["hrv_pct_deviation"] is None


def test_per_request_context_labels_rollup_as_aggregate(app_env) -> None:
    # Andrew flagged that it wasn't clear what/how much was aggregate --
    # the rollup header must say so explicitly so the model can't confuse
    # it with the exact per-session facts above it.
    store = FileStore(base_dir=app_env)
    text = build_per_request_context(store, "renee", expert_mode=False)
    assert "AGGREGATE" in text
    assert "derived from the sessions above" in text


def test_per_request_context_exact_sessions_carry_workout_id(app_env) -> None:
    # Per-workout tools (get_ride_pacing, reanalyze_workout) key on
    # workout_id; the coach can only call them if the id is in its context.
    store = FileStore(base_dir=app_env)
    workout = make_workout(date=date.today() - timedelta(days=1), sport="bike")
    store.save_workout("renee", workout)

    text = build_per_request_context(store, "renee", expert_mode=False)

    assert f'"id": "{workout.id}"' in text


def test_per_request_context_lists_exact_sessions_with_distinct_sports(app_env) -> None:
    # The production bug this build fixes: the coach called a logged
    # swim_ow session a "pool" session because it could only see an
    # aggregate rollup, never an individual workout's sport.
    store = FileStore(base_dir=app_env)
    today = date.today()
    ow_workout = make_workout(
        date=today - timedelta(days=2),
        sport="swim_ow",
        distance_m=8000,
        duration_min=150.0,
        rpe=5,
        avg_pace_s_per_100m=112.5,
    )
    pool_workout = make_workout(
        date=today - timedelta(days=4),
        sport="swim_pool",
        distance_m=3200,
        duration_min=65.0,
        rpe=6,
        avg_pace_s_per_100m=95.0,
    )
    store.save_workout("renee", ow_workout)
    store.save_workout("renee", pool_workout)

    text = build_per_request_context(store, "renee", expert_mode=False)

    assert "### Exact logged sessions (last 28 days)" in text
    assert "ground truth" in text
    assert '"sport": "swim_ow"' in text
    assert '"sport": "swim_pool"' in text
    assert '"distance_m": 8000' in text
    assert '"distance_m": 3200' in text
    # Isolate the exact-logged-sessions section and parse its rows -- asserting on
    # text.index() over the whole context is fragile (it collides with other
    # in-window workouts that share a sport, e.g. renee's real 2026-07-06 swim_ow).
    header = "### Exact logged sessions"
    start = text.index(header)
    end = text.index("\n### ", start + len(header))
    rows = [json.loads(ln) for ln in text[start:end].splitlines() if ln.startswith("{")]
    # ordering contract: rows are chronological (oldest-first), regardless of which
    # other sessions fall in the window.
    dates = [r["date"] for r in rows]
    assert dates == sorted(dates)
    # the two injected workouts specifically: older pool (3200m) precedes newer ow (8000m).
    pool_i = next(i for i, r in enumerate(rows) if r["distance_m"] == 3200)
    ow_i = next(i for i, r in enumerate(rows) if r["distance_m"] == 8000)
    assert pool_i < ow_i


def test_per_request_context_excludes_stale_sessions_outside_window(app_env) -> None:
    store = FileStore(base_dir=app_env)
    today = date.today()
    stale_workout = make_workout(
        date=today - timedelta(days=90),
        sport="swim_pool",
        distance_m=1234,
    )
    store.save_workout("renee", stale_workout)

    text = build_per_request_context(store, "renee", expert_mode=False)
    assert '"distance_m": 1234' not in text


def test_per_request_context_has_no_sessions_message_when_none_logged(app_env, tmp_path) -> None:
    # A freshly onboarded athlete with no logged workouts yet -- the
    # section must say so plainly rather than rendering an empty/ambiguous
    # block.
    from swim_coach.models import Athlete

    empty_dir = tmp_path / "athletes_empty"
    store = FileStore(base_dir=empty_dir)
    store.save_athlete(Athlete(id=uuid.uuid4(), slug="newbie", name="Newbie"))

    text = build_per_request_context(store, "newbie", expert_mode=False)
    assert "### Exact logged sessions (last 28 days)" in text
    assert "none logged" in text.lower()


def test_per_request_context_lists_events_with_dates_and_days_until(app_env) -> None:
    store = FileStore(base_dir=app_env)
    today = date.today()
    event = make_event(
        name="UltraSwim 33.3 Greece",
        event_date=today + timedelta(days=45),
        distance_m=33300,
        event_format="single_day",
    )
    store.save_events("renee", [event])

    text = build_per_request_context(store, "renee", expert_mode=False)

    assert "### Events / races" in text
    assert '"name": "UltraSwim 33.3 Greece"' in text
    assert f'"event_date": "{(today + timedelta(days=45)).isoformat()}"' in text
    assert '"days_until": 45' in text
    assert '"distance_m": 33300' in text


def test_per_request_context_no_events_message_when_none_on_file(app_env) -> None:
    store = FileStore(base_dir=app_env)
    store.save_events("renee", [])

    text = build_per_request_context(store, "renee", expert_mode=False)
    assert "### Events / races" in text
    assert "no events on file" in text.lower()


def test_per_request_context_events_include_active_status(app_env) -> None:
    # Regression: PERSONA_AND_RULES instructs the model to treat
    # `active: false` events as archived and not suggest them, but that's
    # only followable if the per-request context actually surfaces the
    # field -- confirm both an active and a deactivated event show their
    # real `active` value in the rendered text.
    store = FileStore(base_dir=app_env)
    today = date.today()
    live_event = make_event(
        name="Live Event",
        event_date=today + timedelta(days=30),
        distance_m=10000,
    )
    archived_event = make_event(
        name="Archived Event",
        event_date=today + timedelta(days=60),
        distance_m=20000,
        active=False,
    )
    store.save_events("renee", [live_event, archived_event])

    text = build_per_request_context(store, "renee", expert_mode=False)

    assert '"name": "Live Event"' in text
    assert '"name": "Archived Event"' in text
    live_line = next(line for line in text.splitlines() if '"name": "Live Event"' in line)
    archived_line = next(line for line in text.splitlines() if '"name": "Archived Event"' in line)
    assert '"active": true' in live_line
    assert '"active": false' in archived_line


# --- event-date salience (defect 2: coach loses race dates on long chats) ---


def test_per_request_context_pins_upcoming_events_above_profile_and_sessions(app_env) -> None:
    # Prod 2026-09-10: early in a chat the coach knew 9/19 was "the Season
    # Opener race"; later in the same long chat it called 9/19 a training
    # session and dropped 9/20 entirely. `_render_events` sits BELOW the big
    # 28-day session dumps and the current/next week JSON -- easy to lose on
    # a long history. Fix: a high-salience upcoming-events block near the TOP.
    store = FileStore(base_dir=app_env)
    today = date.today()
    opener = make_event(
        name="Season Opener CX",
        event_date=today + timedelta(days=9),
        distance_m=30000,
    )
    race2 = make_event(
        name="Race 2 CX",
        event_date=today + timedelta(days=10),
        distance_m=30000,
    )
    store.save_events("renee", [race2, opener])

    text = build_per_request_context(store, "renee", expert_mode=False)

    pinned_idx = text.index("Upcoming events")
    profile_idx = text.index("### Profile")
    sessions_idx = text.index("### Exact logged sessions")
    assert pinned_idx < profile_idx < sessions_idx
    # Both races, with their dates, are in the pinned block (before Profile).
    head = text[:profile_idx]
    assert "Season Opener CX" in head
    assert "Race 2 CX" in head
    assert (today + timedelta(days=9)).isoformat() in head
    assert (today + timedelta(days=10)).isoformat() in head


def test_per_request_context_pinned_events_exclude_past_and_archived(app_env) -> None:
    store = FileStore(base_dir=app_env)
    today = date.today()
    past = make_event(name="Old Race", event_date=today - timedelta(days=5), distance_m=10000)
    archived = make_event(
        name="Cancelled Race", event_date=today + timedelta(days=20), distance_m=10000, active=False
    )
    upcoming = make_event(name="Real Target", event_date=today + timedelta(days=14), distance_m=10000)
    store.save_events("renee", [past, archived, upcoming])

    text = build_per_request_context(store, "renee", expert_mode=False)
    head = text[: text.index("### Profile")]
    assert "Real Target" in head
    assert "Old Race" not in head
    assert "Cancelled Race" not in head
    # The full "### Events / races" block lower down still lists everything.
    assert "Cancelled Race" in text
    assert "Old Race" in text


def test_context_block_keeps_pinned_events_near_top_of_context(app_env) -> None:
    store = FileStore(base_dir=app_env)
    today = date.today()
    store.save_events(
        "renee",
        [make_event(name="Pinned Race", event_date=today + timedelta(days=12), distance_m=10000)],
    )

    block = build_context_block(store, "renee", expert_mode=False)
    text = block[0]["text"]
    assert "Pinned Race" in text
    # The pinned block is near the very top of the assembled context, not
    # buried under the week JSON / session dump -- still true now that this
    # text lives in system block C rather than the newest message.
    assert text.index("Upcoming events") < text.index("### Profile")
    assert text.index("Pinned Race") < text.index("### Exact logged sessions")


# --- non-swim weekly volume target (defect 3: swim meters on a bike week) ----


def _make_bike_primary_target(store, app_env, today):
    """Point renee's macro at a fresh bike-primary event so downstream
    rendering can resolve primary_sport == 'bike', and persist a bike week
    for the current ISO week so the volume note has a week to annotate."""
    from swim_coach.models import Event, MacroBlock, MacroPlan, Session, WeekPlan

    athlete = store.load_athlete("renee")
    bike_event = Event(
        id=uuid.uuid4(),
        athlete_id=athlete.id,
        name="Gravel Worlds",
        event_date=today + timedelta(days=120),
        target_metric="duration_min",
        target_value=600.0,
        primary_sport="bike",
        priority="A",
    )
    store.save_events("renee", [bike_event])
    macro = MacroPlan(
        id=uuid.uuid4(),
        athlete_id=athlete.id,
        event_id=bike_event.id,
        blocks=[
            MacroBlock(
                name="base",
                start_date=today - timedelta(days=14),
                end_date=today + timedelta(days=100),
                weekly_volume_target_m=480,
                focus="aerobic base",
            )
        ],
    )
    store.save_macro("renee", macro)

    iso = today.isocalendar()
    iso_week = f"{iso[0]}-W{iso[1]:02d}"
    monday = date.fromisocalendar(iso[0], iso[1], 1)
    store.save_week(
        "renee",
        WeekPlan(
            id=uuid.uuid4(),
            athlete_id=athlete.id,
            iso_week=iso_week,
            meso_block="base",
            focus="aerobic base",
            target_volume_m=503,
            sessions=[
                Session(
                    id=uuid.uuid4(),
                    athlete_id=athlete.id,
                    date=monday,
                    sport="bike",
                    source="ai_coach",
                    duration_min=120.0,
                    distance_m=40000,
                    intensity={"zone": "Z2"},
                    purpose="endurance ride",
                    structure=None,
                    status="planned",
                )
            ],
        ),
    )
    return bike_event


def test_per_request_context_flags_meters_target_as_not_applicable_for_bike_primary(app_env) -> None:
    store = FileStore(base_dir=app_env)
    today = date.today()
    _make_bike_primary_target(store, app_env, today)

    text = build_per_request_context(store, "renee", expert_mode=False)

    # The week JSON still round-trips its raw field, but the context now
    # tells the model that a meters figure is not a distance for this
    # athlete -- so it never parrots "503m" as a swim distance on a bike week.
    assert "primary sport is bike" in text.lower() or "not a swim distance" in text.lower()
    assert "target_volume_m" in text  # raw field still present, just annotated


def test_per_request_context_swim_athlete_has_no_non_swim_volume_note(app_env) -> None:
    store = FileStore(base_dir=app_env)
    text = build_per_request_context(store, "renee", expert_mode=False)
    assert "not a swim distance" not in text.lower()


# --- focused workout (Log tab's embedded workout chat) -----------------------


def _rich_workout(**overrides):
    """A .fit-shaped workout with laps/pauses/analytics/sport_detail -- the
    fields render_focused_workout exists to surface (the ordinary 28-day
    exact-sessions list deliberately omits all of them)."""
    data = dict(
        sport="cross_train",
        sport_detail="cycling/mountain",
        source="fit",
        avg_hr=132,
        max_hr=158,
        analytics=WorkoutAnalytics(cardiac_drift_pct=6.4, split_label="positive"),
        laps=[
            WorkoutLap(index=0, duration_s=1830.0, distance_m=2500.0, avg_hr=128),
            WorkoutLap(index=1, duration_s=1980.0, distance_m=2500.0, avg_hr=136),
        ],
        pauses=[
            WorkoutPause(start_offset_s=754.0, duration_s=45.0, source="gap"),
            WorkoutPause(start_offset_s=2600.0, duration_s=90.0, source="timer"),
        ],
        notes="Choppy back half.",
    )
    data.update(overrides)
    return make_workout(**data)


def test_find_workout_by_id_matches_exact_and_prefix_case_insensitively() -> None:
    w1 = make_workout()
    w2 = make_workout()
    workouts = [w1, w2]

    assert find_workout_by_id(workouts, str(w2.id)) is w2
    assert find_workout_by_id(workouts, str(w2.id)[:8]) is w2
    assert find_workout_by_id(workouts, str(w2.id)[:8].upper()) is w2


def test_find_workout_by_id_unknown_or_empty_is_none() -> None:
    workouts = [make_workout()]
    assert find_workout_by_id(workouts, "ffffffff-0000-0000-0000-000000000000") is None
    assert find_workout_by_id(workouts, "") is None
    assert find_workout_by_id(workouts, "   ") is None


def _athlete_for_load(**overrides):
    from swim_coach.models import Athlete
    payload = {"id": uuid.uuid4(), "slug": "renee", "name": "Renee", "css_pace_s_per_100m": 90.0}
    payload.update(overrides)
    return Athlete(**payload)


def test_render_focused_workout_includes_summary_analytics_laps_pauses_sport_detail() -> None:
    workout = _rich_workout()
    text = render_focused_workout(workout, athlete=_athlete_for_load(), hr_max=None, wellness=[])

    assert "specific workout the athlete is asking about" in text
    assert str(workout.id) in text
    assert '"sport_detail": "cycling/mountain"' in text
    assert '"cardiac_drift_pct": 6.4' in text
    assert "split_label" not in text  # a swim-only field; this workout is not a swim
    assert '"avg_hr": 132' in text
    assert "Choppy back half." in text
    # Laps table (both laps) and pauses (both, with their sources).
    assert "### Laps (2 of 2 shown)" in text
    assert '"duration_s": 1830.0' in text
    assert "### Pauses (2)" in text
    assert '"source": "gap"' in text
    assert '"source": "timer"' in text


def test_render_focused_workout_caps_laps_and_labels_truncation() -> None:
    laps = [WorkoutLap(index=i, duration_s=60.0, distance_m=100.0) for i in range(50)]
    workout = _rich_workout(laps=laps)

    text = render_focused_workout(workout, athlete=_athlete_for_load(), hr_max=None, wellness=[])

    assert f"### Laps ({FOCUSED_WORKOUT_LAPS_CAP} of 50 shown, truncated)" in text
    assert f'"index": {FOCUSED_WORKOUT_LAPS_CAP - 1}' in text
    assert f'"index": {FOCUSED_WORKOUT_LAPS_CAP}' not in text


def test_render_focused_workout_bare_manual_workout_renders_cleanly() -> None:
    workout = make_workout()  # no laps/pauses/analytics/sport_detail
    text = render_focused_workout(workout, athlete=_athlete_for_load(), hr_max=None, wellness=[])

    assert "specific workout the athlete is asking about" in text
    assert "(no laps recorded)" in text
    assert "(no pauses recorded)" in text
    assert '"analytics": null' in text


def test_render_focused_workout_includes_load_au_and_tier() -> None:
    # Real bug, reported live: without this, the coach could see rpe/avg_hr
    # but never the actual computed load or which tier produced it, and
    # confabulated a wrong explanation for an RPE-less, HR-only workout.
    workout = _rich_workout(rpe=None, avg_hr=140, duration_min=60)
    text = render_focused_workout(workout, athlete=_athlete_for_load(), hr_max=180.0, wellness=[])
    assert '"load_tier": "hr_trimp"' in text
    assert '"load_au":' in text


def test_per_request_context_appends_focused_workout_only_when_given(app_env) -> None:
    store = FileStore(base_dir=app_env)
    workout = _rich_workout()

    without = build_per_request_context(store, "renee", expert_mode=False)
    with_focus = build_per_request_context(
        store, "renee", expert_mode=False, focused_workout=workout
    )

    assert "specific workout the athlete is asking about" not in without
    assert "specific workout the athlete is asking about" in with_focus
    assert str(workout.id) in with_focus
    # Appended after the aggregate rollup -- still per-request, never system.
    assert with_focus.index("AGGREGATE") < with_focus.index("specific workout")


def test_context_block_carries_the_focused_workout_not_the_message(app_env) -> None:
    # Context-trim build, Phase 2: focused_workout/focused_session are per-CONVERSATION, not
    # per-message -- every turn of one scoped Log-tab chat is about the same workout -- so they
    # render into system block C (cacheable across that conversation's own follow-ups), not the
    # newest message (build_messages doesn't even accept a focused_workout argument any more).
    store = FileStore(base_dir=app_env)
    workout = _rich_workout()

    block = build_context_block(store, "renee", expert_mode=False, focused_workout=workout)
    messages = build_messages(message="how did this one go?", history=[], cache_ttl="5m")

    assert "specific workout the athlete is asking about" in block[0]["text"]
    assert str(workout.id) in block[0]["text"]
    assert messages == [{"role": "user", "content": "how did this one go?"}]


def test_system_prefix_untouched_by_focused_workout(library_dir) -> None:
    # The workout block is per-request only -- the byte-stable system prefix
    # (build_system) takes no workout argument at all, so scoped and unscoped
    # chats about the same message share the same cache entry by construction.
    message = "how did this workout go?"
    assert build_system(library_dir, message, context_cache_ttl="5m") == build_system(library_dir, message, context_cache_ttl="5m")


# --- focused session (Plan tab's embedded "ask about this session" chat) ----
# Mirrors the focused-workout section above exactly, for a PLANNED Session
# instead of a completed Workout -- see `render_focused_session`'s docstring.


def test_render_focused_session_includes_summary_fields() -> None:
    session = make_session(
        sport="swim_ow",
        purpose="race-pace open water",
        structure="continuous 90min @ css",
        distance_m=6000,
        duration_min=90.0,
    )
    text = render_focused_session(session)

    assert "specific planned session the athlete is asking about" in text
    assert str(session.id) in text
    assert '"sport": "swim_ow"' in text
    assert '"purpose": "race-pace open water"' in text
    assert '"structure": "continuous 90min @ css"' in text
    assert '"distance_m": 6000' in text
    assert '"duration_min": 90.0' in text
    assert '"status": "planned"' in text


def test_render_focused_session_bare_session_renders_cleanly() -> None:
    session = make_session(structure=None)
    text = render_focused_session(session)

    assert "specific planned session the athlete is asking about" in text
    assert '"structure": null' in text
    assert '"structured": null' in text


def test_per_request_context_appends_focused_session_only_when_given(app_env) -> None:
    store = FileStore(base_dir=app_env)
    session = make_session(purpose="a very specific planned purpose")

    without = build_per_request_context(store, "renee", expert_mode=False)
    with_focus = build_per_request_context(
        store, "renee", expert_mode=False, focused_session=session
    )

    assert "specific planned session the athlete is asking about" not in without
    assert "specific planned session the athlete is asking about" in with_focus
    assert str(session.id) in with_focus
    # Appended after the aggregate rollup -- still per-request, never system.
    assert with_focus.index("AGGREGATE") < with_focus.index("specific planned session")


def test_context_block_carries_the_focused_session_not_the_message(app_env) -> None:
    store = FileStore(base_dir=app_env)
    session = make_session(purpose="taper-week technique focus")

    block = build_context_block(store, "renee", expert_mode=False, focused_session=session)
    messages = build_messages(message="what's today's session about?", history=[], cache_ttl="5m")

    assert "specific planned session the athlete is asking about" in block[0]["text"]
    assert "taper-week technique focus" in block[0]["text"]
    assert messages == [{"role": "user", "content": "what's today's session about?"}]


# ===========================================================================
# Build E (race-week-content-refinement) -- persona gap fix: bike taper/
# opener/primer content must be authored consistent with real pre-race
# practice, not a disguised interval workout.
#
# engine/plan-check-red-team PR 2: there is no more separate generator to
# defer to at all (author_week_plan is always coach-authored), so the
# original "check whether the engine already produces it" framing is gone --
# the real incident's lesson (don't author a stiffer/higher-intensity
# opener than real pre-race practice) is kept as direct authoring guidance.
# ===========================================================================


def test_persona_warns_bike_openers_should_not_be_stiffer_than_real_practice() -> None:
    from app.context import PERSONA_AND_RULES

    text = PERSONA_AND_RULES
    assert "authored directly" in text
    assert "author_week_plan" in text
    # must explicitly connect this to the real incident that motivated it
    assert "stiffer" in text.lower() or "felt stiffer" in text.lower()


def test_persona_limits_retries_on_tool_error_to_once() -> None:
    from app.context import PERSONA_AND_RULES

    text = PERSONA_AND_RULES
    assert "retry **at most once**" in text
    assert "MAX_TOOL_ITERATIONS" in text
    for tool_name in (
        "author_macro_plan", "author_week_plan", "propose_adaptation", "propose_session_adjustment",
    ):
        assert tool_name in text


# --- routed library in the newest message (IDEA 022 step 4, flag-gated) -------
# System blocks sit BEFORE history in the cached prefix, so a topic-dependent
# system block (block B) invalidates the whole conversation cache behind it
# whenever the topic changes. With the flag on, everything message-dependent
# rides the newest message and system + history are byte-stable.


def test_build_system_can_omit_the_routed_block(library_dir) -> None:
    full = build_system(library_dir, "how should I fuel a 4 hour ride?", context_cache_ttl="5m")
    stable_only = build_system(library_dir, "how should I fuel a 4 hour ride?", include_routed=False, context_cache_ttl="5m")
    assert len(full) == 2 and len(stable_only) == 1
    assert stable_only == full[:1]


# --- system block C (context-trim build, Phase 2) --------------------------


def test_build_system_places_context_block_between_a_and_b(app_env, library_dir) -> None:
    store = FileStore(base_dir=app_env)
    context_block = build_context_block(store, "renee", expert_mode=False)

    system = build_system(library_dir, "how should I fuel a 4 hour ride?", context_block=context_block, context_cache_ttl="5m")

    assert len(system) == 3
    assert "swim-coach AI coaching agent" in system[0]["text"]  # sanity: block A is persona/rules/INDEX text
    assert system[1] == context_block[0]
    assert "## Athlete context" in system[1]["text"]
    assert "library/08-ultra-feeding.md" in system[2]["text"]  # block B, still last


def test_build_system_without_context_block_is_unchanged(library_dir) -> None:
    # Every existing call site that doesn't pass context_block keeps producing exactly the old
    # two-block shape -- no silent behavior change for a caller that hasn't adopted block C.
    with_none = build_system(library_dir, "hi", context_block=None, context_cache_ttl="5m")
    omitted = build_system(library_dir, "hi", context_cache_ttl="5m")
    assert with_none == omitted
    assert len(with_none) == 2


def test_context_block_has_its_own_cache_control(app_env) -> None:
    store = FileStore(base_dir=app_env)
    block = build_context_block(store, "renee", expert_mode=False)
    assert block[0]["cache_control"] == {"type": "ephemeral"}

    block_1h = build_context_block(store, "renee", expert_mode=False, cache_ttl="1h")
    assert block_1h[0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    # The TTL is a billing hint only -- text is unaffected.
    assert block_1h[0]["text"] == block[0]["text"]


def test_context_block_cache_key_is_unaffected_by_which_topic_file_follows_it(app_env, library_dir) -> None:
    # The whole point of C sitting BEFORE B (build_system's own docstring): a request whose
    # topic (and therefore block B) differs must still produce the IDENTICAL block A + block C
    # prefix, so that cache read survives a routing change even when block B's own read doesn't.
    store = FileStore(base_dir=app_env)
    context_block = build_context_block(store, "renee", expert_mode=False)

    fuel_system = build_system(library_dir, "how should I fuel a 4 hour ride?", context_block=context_block, context_cache_ttl="5m")
    pace_system = build_system(library_dir, "what pace should I swim at?", context_block=context_block, context_cache_ttl="5m")

    assert fuel_system[:2] == pace_system[:2]  # A + C identical regardless of B
    assert fuel_system[2] != pace_system[2]  # B itself legitimately differs


def test_context_block_is_byte_identical_across_calls_with_unchanged_data(app_env) -> None:
    # Task acceptance test: two renders with nothing about the athlete's data changed must be
    # byte-identical -- the premise this whole phase is built on (IDEA 022's original "context
    # differs almost every turn" claim, re-measured false on 2026-09-23).
    store = FileStore(base_dir=app_env)
    first = build_context_block(store, "renee", expert_mode=False)
    second = build_context_block(store, "renee", expert_mode=False)
    assert first == second


def test_context_block_logs_context_sizes_with_a_stable_hash(app_env, capsys) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")

    build_context_block(store, "renee", expert_mode=False)
    build_context_block(store, "renee", expert_mode=False)

    logged = [
        json.loads(line)
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("{") and json.loads(line).get("msg") == "context sizes"
    ]
    assert len(logged) == 2
    assert logged[0]["athlete_id"] == str(athlete.id)
    assert "block_c_hash" in logged[0]
    assert isinstance(logged[0]["block_c_hash"], str) and logged[0]["block_c_hash"]
    # Same hash both times -- unchanged data, unchanged block C bytes.
    assert logged[0]["block_c_hash"] == logged[1]["block_c_hash"]


def test_context_block_hash_changes_when_data_changes(app_env) -> None:
    from app.context import _stable_hash

    store = FileStore(base_dir=app_env)
    before = _stable_hash(build_context_block(store, "renee", expert_mode=False)[0]["text"])
    store.save_workout("renee", make_workout(date=date.today(), sport="bike"))
    after = _stable_hash(build_context_block(store, "renee", expert_mode=False)[0]["text"])
    assert before != after


def test_routed_library_text_is_the_routed_files_labelled_as_reference(library_dir) -> None:
    text = build_routed_library_text(library_dir, "how should I fuel a 4 hour ride?")
    assert "library/08-ultra-feeding.md" in text
    assert "reference_list" not in text.lower().replace("reference_list.md", "")  # not the bibliography
    assert "Research Reference List" not in text


def test_creatine_question_attaches_chilibeck_entries_not_an_unrelated_cycling_one(library_dir) -> None:
    # IDEA 025 step 1's own acceptance test: a creatine question routes to
    # 33-daily-nutrition-and-supplements.md (which cites Chilibeck twice --
    # 2017 and 2023) and attaches those two reference_list.md entries
    # verbatim, but never a cycling-only entry (Coggan, cited only by
    # 23-cycling-training.md, which a creatine question never routes to).
    text = build_routed_library_text(library_dir, "is creatine worth taking daily?")
    assert "library/33-daily-nutrition-and-supplements.md" in text
    assert "## library/reference_list.md entries cited by the files above" in text
    assert "Chilibeck P.D. et al. (2017)" in text
    assert "Chilibeck P.D. et al. (2023)" in text
    assert "Coggan" not in text


def test_default_config_creatine_question_attaches_chilibeck_in_block_b(library_dir) -> None:
    # Real bug caught before this PR merged: production leaves
    # COACH_ROUTED_LIBRARY_IN_MESSAGE unset, so build_system's default
    # (include_routed=True -> build_routed_block, system block B) is the
    # path actually live -- not build_routed_library_text. Citations must
    # attach there too, with no flag involved at all.
    blocks = build_system(library_dir, "is creatine worth taking daily?", context_cache_ttl="5m")
    block_b_text = blocks[1]["text"]
    assert "Chilibeck P.D. et al. (2017)" in block_b_text


def test_route_info_for_logging_matches_creatine_routing_and_citation_count(library_dir) -> None:
    info = route_info_for_logging(library_dir, "is creatine worth taking daily?")
    assert info["routed_files"] == ["33-daily-nutrition-and-supplements.md"]
    assert "creatine" in info["matched_keywords"]
    assert info["n_ref_entries_attached"] >= 2  # at least both Chilibeck entries
    assert info["ref_chars"] > 0


def test_build_messages_puts_library_then_question_in_the_newest_message(library_dir) -> None:
    library_text = build_routed_library_text(library_dir, "how should I fuel a 4 hour ride?")
    messages = build_messages(message="how should I fuel?", history=[], library_text=library_text, cache_ttl="5m")
    body = messages[-1]["content"]
    assert body.index("library/08-ultra-feeding.md") >= 0
    assert body.endswith("how should I fuel?")
    # Context-trim build, Phase 2: the athlete context no longer rides this message at all --
    # it moved to system block C (build_context_block).
    assert "## Athlete context" not in body


def test_history_prefix_stays_byte_stable_when_the_topic_changes(library_dir) -> None:
    history = _history_of(3)
    a = build_messages(
        message="fuel?", history=history,
        library_text=build_routed_library_text(library_dir, "how should I fuel a 4 hour ride?"), cache_ttl="5m",
    )
    b = build_messages(
        message="pace?", history=history,
        library_text=build_routed_library_text(library_dir, "what pace should I swim at?"), cache_ttl="5m",
    )
    assert a[:-1] == b[:-1]


# ===========================================================================
# context-trim build (.claude/plans/context-trim-build.md): slim week/session
# JSON (drop `structured` + internal ids/bookkeeping), compact JSON for
# profile/weeks/rollup, and the "context sizes" measurement log line.
# ===========================================================================


def _week_with_full_fields(athlete_id, year: int, week: int):
    from swim_coach.models import Session, WeekPlan, WorkoutStep, WorkoutStructure, WorkoutTarget

    monday = date.fromisocalendar(year, week, 1)
    iso_week = f"{year}-W{week:02d}"
    structured = WorkoutStructure(
        items=[
            WorkoutStep(
                label="main set",
                role="interval",
                duration_kind="distance_m",
                duration_value=800,
                target=WorkoutTarget(basis="absolute", low=90.0, high=95.0),
                modality="swim",
            ),
        ]
    )
    session = Session(
        id=uuid.uuid4(),
        athlete_id=athlete_id,
        date=monday,
        sport="swim_pool",
        source="pool_coach",
        duration_min=60.0,
        distance_m=3000,
        intensity={"zone": "Z3"},
        purpose="main set work",
        structure="4x200 @ css",
        structured=structured,
        status="planned",
        is_indoor=False,
    )
    return WeekPlan(
        id=uuid.uuid4(),
        athlete_id=athlete_id,
        iso_week=iso_week,
        meso_block="build",
        focus="test week",
        target_volume_m=3000,
        sessions=[session],
        adaptation_rationale="because reasons",
        draft=False,
        drafted_at=datetime.now(timezone.utc),
        drafted_by="propose_adaptation",
        planning_warnings=["watch the ramp"],
    )


def test_current_week_context_drops_structured_and_internal_fields(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    today = date.today()
    year, week, _ = today.isocalendar()
    store.save_week("renee", _week_with_full_fields(athlete.id, year, week))

    text = build_per_request_context(store, "renee", expert_mode=False)
    section = text.split("### Current week plan")[1].split("### Next week plan")[0]

    # Dropped: the structured step tree, internal identifiers, schema
    # version, and HELD-draft bookkeeping (already covered separately by
    # "Drafts waiting" when a draft is actually pending).
    for dropped_key in ('"structured"', '"athlete_id"', '"schema_version"', '"drafted_at"', '"drafted_by"', '"source"', '"is_indoor"'):
        assert dropped_key not in section, f"{dropped_key} should have been dropped from {section!r}"

    # Kept: everything the coach needs to discuss or build on top of the week.
    for kept_key in ('"iso_week"', '"meso_block"', '"focus"', '"target_volume_m"', '"adaptation_rationale"', '"planning_warnings"'):
        assert kept_key in section
    assert '"date"' in section
    assert '"sport":"swim_pool"' in section  # compact separators: no space after colon
    assert '"purpose":"main set work"' in section
    assert '"structure":"4x200 @ css"' in section
    assert '"duration_min":60.0' in section
    assert '"distance_m":3000' in section
    assert '"status":"planned"' in section


def test_next_week_context_drops_structured_and_internal_fields(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    next_monday = date.today() + timedelta(days=7)
    year, week, _ = next_monday.isocalendar()
    store.save_week("renee", _week_with_full_fields(athlete.id, year, week))

    text = build_per_request_context(store, "renee", expert_mode=False)
    section = text.split("### Next week plan")[1].split("### Exact logged sessions")[0]

    assert '"structured"' not in section
    assert re.search(r'"id":"[0-9a-f]{8}"', section)  # short id only, so tools can take session_id
    assert not re.search(r'[0-9a-f]{8}-[0-9a-f]{4}-', section)  # never the full uuid
    assert '"athlete_id"' not in section
    assert '"schema_version"' not in section
    assert '"purpose":"main set work"' in section
    assert '"target_volume_m"' in section


def _first_json_line(text: str) -> str:
    """The first whole line of `text` that starts with `{` -- headers like
    `### Current week plan (2026-W39)` carry a parenthetical suffix on the
    SAME line the section starts on, so "first line after the header" isn't
    always the JSON line; "first line starting with `{`" always is."""
    return next(ln for ln in text.splitlines() if ln.startswith("{"))


def test_current_week_json_is_compact_not_pretty_printed(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    today = date.today()
    year, week, _ = today.isocalendar()
    store.save_week("renee", _week_with_full_fields(athlete.id, year, week))

    text = build_per_request_context(store, "renee", expert_mode=False)
    section = text.split("### Current week plan")[1].split("### Next week plan")[0]
    week_json_line = _first_json_line(section)

    parsed = json.loads(week_json_line)  # still valid JSON
    assert parsed["iso_week"] is not None
    assert '": ' not in week_json_line  # no space after a key's colon
    assert ', "' not in week_json_line  # no space after a comma


def test_profile_json_is_compact_and_drops_fields_duplicated_by_demographics(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    athlete = athlete.model_copy(
        update={"dob": date(1980, 5, 1), "sex": "female", "height_cm": 170.0, "weight_kg": 60.0}
    )
    store.save_athlete(athlete)

    text = build_per_request_context(store, "renee", expert_mode=False)
    profile_section = text.split("### Profile")[1].split("### Health status")[0]
    profile_json_line = _first_json_line(profile_section)

    # Dropped from the profile JSON itself -- provably duplicated verbatim by
    # the Demographics block immediately below whenever they're set.
    assert '"sex"' not in profile_json_line
    assert '"height_cm"' not in profile_json_line
    assert '"weight_kg"' not in profile_json_line
    # compact separators
    assert '": ' not in profile_json_line
    assert ', "' not in profile_json_line
    # still valid JSON with real content
    parsed = json.loads(profile_json_line)
    assert parsed["slug"] == "renee"

    # Still surfaced to the model -- via the Demographics block, unchanged.
    assert '"sex": "female"' in profile_section
    assert '"height_cm": 170.0' in profile_section
    assert '"weight_kg": 60.0' in profile_section


def test_rollup_json_is_compact(app_env) -> None:
    store = FileStore(base_dir=app_env)
    text = build_per_request_context(store, "renee", expert_mode=False)
    rollup_section = text.split("### 28-day AGGREGATE rollup")[1]
    rollup_json_line = _first_json_line(rollup_section)

    assert '": ' not in rollup_json_line
    assert ', "' not in rollup_json_line
    parsed = json.loads(rollup_json_line)
    assert parsed["athlete"] == "renee"
    assert "volume_m" in parsed
    assert "compliance_pct" in parsed


def test_build_per_request_context_and_sizes_returns_athlete_id_not_slug(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")

    _text, sizes, athlete_id = build_per_request_context_and_sizes(store, "renee", expert_mode=False)

    assert athlete_id == str(athlete.id)
    assert athlete_id != "renee"
    for key in (
        "profile_chars", "current_week_chars", "next_week_chars", "recent_sessions_chars",
        "rollup_chars", "health_chars", "thresholds_chars", "events_chars",
        "notes_debriefs_chars", "total_context_chars",
    ):
        assert key in sizes
        assert isinstance(sizes[key], int)


def test_context_block_logs_context_sizes_with_athlete_id_never_slug(app_env, capsys) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")

    build_context_block(store, "renee", expert_mode=False)

    logged = [
        json.loads(line)
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("{") and json.loads(line).get("msg") == "context sizes"
    ]
    assert len(logged) == 1
    entry = logged[0]
    assert entry["athlete_id"] == str(athlete.id)
    assert "slug" not in entry
    assert "renee" not in json.dumps(entry)
    for key in (
        "profile_chars", "current_week_chars", "next_week_chars", "recent_sessions_chars",
        "rollup_chars", "health_chars", "thresholds_chars", "events_chars",
        "notes_debriefs_chars", "total_context_chars", "block_c_hash", "cache_ttl",
    ):
        assert key in entry


def test_build_messages_logs_message_sizes_reflecting_routed_library_and_history(capsys) -> None:
    history = _history_of(2)
    expected_history_chars = sum(len(turn["content"]) for turn in history)

    build_messages(message="hi", history=history, library_text="x" * 500, cache_ttl="5m")

    logged = [
        json.loads(line)
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("{") and json.loads(line).get("msg") == "message sizes"
    ]
    assert len(logged) == 1
    entry = logged[0]
    assert entry["routed_library_chars"] == 500
    assert entry["history_chars"] == expected_history_chars
    assert entry["history_turns"] == len(history)
    assert entry["question_chars"] == len("hi")


def test_profile_json_leaves_race_checklists_to_the_tool(app_env) -> None:
    # The race-day template and per-race plans grow with every race; the coach reads them
    # with `get_race_checklist`, so they must not ride in every request's profile block.
    from swim_coach.models import RaceChecklistTemplate, RaceDayPlan

    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    template = RaceChecklistTemplate.model_validate(
        {"sections": [{"id": "kit", "title": "Kit", "items": [{"id": "k1", "text": "Helmet-xyz"}]}], "timeline": []}
    )
    plan = RaceDayPlan.model_validate(
        {"id": "p1", "date": "2026-10-17", "name": "Race-xyz", "sections": template.model_dump()["sections"]}
    )
    store.save_athlete(athlete.model_copy(update={"race_checklist_template": template, "race_day_plans": [plan]}))

    text = build_per_request_context(store, "renee", expert_mode=False)
    profile_section = text.split("### Profile")[1].split("### Current week plan")[0]
    assert "race_checklist_template" not in profile_section
    assert "race_day_plans" not in profile_section
    assert "Helmet-xyz" not in text


def _health_section(app_env) -> str:
    store = FileStore(base_dir=app_env)
    text = build_per_request_context(store, "renee", expert_mode=False)
    return text.split("### Health status")[1].split("### Current week plan")[0]


def test_active_health_status_lists_id_age_and_region(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    entry = _health_status(
        athlete.id, body_region="head_neck", restriction="light_only",
        reported_at=datetime.now(timezone.utc) - timedelta(days=10),
    )
    store.save_health_status("renee", entry)
    section = _health_section(app_env)
    assert f"Id: {entry.id}" in section
    assert "Body region: head_neck" in section
    assert "10 days ago" in section
    assert "may be stale" not in section


def test_old_unrestricted_status_gets_a_stale_hint(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    old = _health_status(
        athlete.id, restriction="none", reported_at=datetime.now(timezone.utc) - timedelta(days=40)
    )
    store.save_health_status("renee", old)
    section = _health_section(app_env)
    assert "40 days ago" in section
    assert "may be stale" in section and "resolve_health_status" in section


def test_stale_hint_needs_age_over_threshold_and_no_restriction(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee")
    store.save_health_status("renee", _health_status(
        athlete.id, restriction="none", reported_at=datetime.now(timezone.utc) - timedelta(days=20)))
    store.save_health_status("renee", _health_status(
        athlete.id, restriction="light_only", reported_at=datetime.now(timezone.utc) - timedelta(days=90)))
    assert "may be stale" not in _health_section(app_env)


# --- 42-ultra-mtb-endurance.md routing -------------------------------------
# Bike-scoped like the other cycling files. Keywords are deliberately
# multi-word / bike-qualified: a bare "ultra" or "24 hour" would also match
# swim-ultra and everyday phrasing, so a swimmer's "ultra swim" question must
# never reach this file.
_ULTRA_MTB_FILE = "42-ultra-mtb-endurance.md"


@pytest.mark.parametrize(
    "message",
    [
        "How should I pace a solo 24 hour race?",
        "Training for a 24-hour race in April",
        "What FTP gain should I expect for a 12-hour race build?",
        "My first 6 hour race is in March",
        "Tips for ultra MTB pacing?",
        "How do I train durability for long rides?",
        "Any advice on night riding at a 24h race?",
        "Planning an ultra-cycling event",
    ],
)
def test_route_library_files_bike_athlete_reaches_ultra_mtb_file(message: str) -> None:
    assert _ULTRA_MTB_FILE in route_library_files(message, athlete_sports=["bike"])


@pytest.mark.parametrize(
    "message",
    [
        "How should I pace a solo 24 hour race?",
        "Tips for ultra MTB pacing?",
    ],
)
def test_route_library_files_swim_only_athlete_excludes_ultra_mtb_file(message: str) -> None:
    assert _ULTRA_MTB_FILE not in route_library_files(message, athlete_sports=["swim_ow"])
    assert _ULTRA_MTB_FILE not in route_library_files(message, athlete_sports=None)


@pytest.mark.parametrize(
    "message",
    [
        "How should I fuel an ultra swim?",
        "What pace for my ultra-distance open water swim?",
        "I slept 24 hours after the swim, is that normal?",
    ],
)
def test_route_library_files_ultra_swim_question_does_not_reach_ultra_mtb_file(
    message: str,
) -> None:
    # Even for an athlete who has bike in scope.
    assert _ULTRA_MTB_FILE not in route_library_files(message, athlete_sports=["bike", "swim_ow"])


def test_ultra_mtb_file_is_bike_sport_scoped() -> None:
    import app.context as context_module

    assert context_module._LIBRARY_FILE_SPORT_SCOPE[_ULTRA_MTB_FILE] == frozenset({"bike"})


# --- 43-skate-ski-cross-training.md routing ---------------------------------
# Not sport-scoped (unlike the bike-only files above): any athlete, swim or
# bike, may cross-train on skis, so the file must route for every athlete.
def test_route_library_files_ski_keywords_reach_43() -> None:
    for message in (
        "Can skate skiing replace my trainer base this winter?",
        "I want to try cross-country skiing for cross training",
        "Is cross country ski training good for my fitness?",
        "How should I set heart rate zones on my xc ski days?",
        "Is nordic training worth it?",
        "I bought roller skis for the fall",
        "Will skiing keep my bike fitness?",
        "Best winter cross-training for a racer?",
    ):
        files = route_library_files(message, athlete_sports=["bike"])
        assert "43-skate-ski-cross-training.md" in files, message


def test_route_library_files_ski_file_is_not_sport_scoped() -> None:
    for sports in (None, ["swim_pool", "swim_ow"], ["bike"]):
        files = route_library_files("how do I load-count skate skiing?", athlete_sports=sports)
        assert "43-skate-ski-cross-training.md" in files, sports


def test_route_library_files_ski_keywords_do_not_collide_with_skill_words() -> None:
    # "skills", "risking" etc. contain "ski" as a substring; the routes use
    # longer phrases so they must not pull in the ski file.
    for message in (
        "work on my cyclocross skills this week",
        "I am risking an injury if I push the long swim",
        "a skinny wetsuit fit question",
    ):
        files = route_library_files(message, athlete_sports=["bike"])
        assert "43-skate-ski-cross-training.md" not in files, message


def test_persona_week_plan_self_fixes_authoring_findings_but_not_macro_or_confirm() -> None:
    from app.context import PERSONA_AND_RULES

    text = PERSONA_AND_RULES
    week = text[text.index("`author_week_plan` when a specific ISO week"):]
    week = week[: week.index("**Safety rail")]
    assert "`category`" in week and "`authoring`" in week and "`judgment`" in week
    assert "SAME turn" in week
    assert "Save it?" in week
    assert "Fix it, or keep as-is?" in week
    assert "once" in week  # exactly one silent self-fix redraft
    # the macro flow keeps its show-every-finding rule
    assert "always show every finding" in text
    safety = text[text.index("**Safety rail -- the one hard stop"):]
    assert "never paraphrase her" in safety[:900]


# --- 44/45/46 tire pressure, bike race setup, cycling clothing routing ------
# All bike-scoped. Bare "pressure", "layers", "wear", "spoke" and "dress" must
# not route (race/blood pressure, tire wear, "spoke to", "address").
_TIRE_FILE = "44-tire-pressure.md"
_SETUP_FILE = "45-bike-race-setup.md"
_CLOTHING_FILE_NAME = "46-cycling-clothing-temperature.md"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("What tire pressure for a muddy CX race?", _TIRE_FILE),
        ("What tyre pressure should I run on gravel?", _TIRE_FILE),
        ("Is 30 psi too low?", _TIRE_FILE),
        ("My tubeless setup keeps burping", _TIRE_FILE),
        ("How often should I top up sealant?", _TIRE_FILE),
        ("I got a rim strike on that root", _TIRE_FILE),
        ("Should I change my tires for the mud?", _TIRE_FILE),
        ("How do I bed in new brake pads?", _SETUP_FILE),
        ("There is rotor rub after a wheel swap", _SETUP_FILE),
        ("Do I need spoke tension checked?", _SETUP_FILE),
        ("Is wax better than chain lube?", _SETUP_FILE),
        ("What torque wrench setting for carbon bars?", _SETUP_FILE),
        ("How should I set up my pit bike?", _SETUP_FILE),
        ("Pre-race bike check list please", _SETUP_FILE),
        ("What to wear at 40 degrees?", _CLOTHING_FILE_NAME),
        ("How should I dress for a cold start?", _CLOTHING_FILE_NAME),
        ("Do I need a base layer?", _CLOTHING_FILE_NAME),
        ("Are knee warmers enough?", _CLOTHING_FILE_NAME),
        ("Do I need shoe covers or booties?", _CLOTHING_FILE_NAME),
        ("Which gloves and jacket for racing in the rain?", _CLOTHING_FILE_NAME),
    ],
)
def test_route_library_files_bike_gear_keywords_reach_file(message: str, expected: str) -> None:
    assert expected in route_library_files(message, athlete_sports=["bike"])


@pytest.mark.parametrize(
    "message",
    ["What tire pressure should I run?", "How do I bed in brake pads?", "What to wear today?"],
)
def test_route_library_files_bike_gear_files_excluded_for_swim_only(message: str) -> None:
    for sports in (["swim_ow"], None):
        files = route_library_files(message, athlete_sports=sports)
        for name in (_TIRE_FILE, _SETUP_FILE, _CLOTHING_FILE_NAME):
            assert name not in files, (message, sports)


@pytest.mark.parametrize(
    "message",
    [
        "I feel a lot of pressure before the race",
        "Is my blood pressure a concern with training?",
        "Under pressure in the last lap",
        "I have layers of fatigue",
        "My tire wear is high",
        "I spoke to my coach about the plan",
        "Please address the new plan",
        "The collapsing pace at the end bothered me",
        "He retires from racing next year",
        "I will wear my watch on the long swim",
    ],
)
def test_route_library_files_bike_gear_keywords_do_not_false_positive(message: str) -> None:
    files = route_library_files(message, athlete_sports=["bike"])
    for name in (_TIRE_FILE, _SETUP_FILE, _CLOTHING_FILE_NAME):
        assert name not in files, (message, name)


@pytest.mark.parametrize(
    "message",
    [
        "Tires for tomorrow?",
        "PSI for mud?",
        "How many psi",
        "What about my tires?",
        "Tires, or tyres?",
        "Is 28psi ok? (tires)",
        "tyres.",
    ],
)
def test_route_library_files_word_boundary_keywords_at_edges(message: str) -> None:
    assert _TIRE_FILE in route_library_files(message, athlete_sports=["bike"])


_FIT_FILE = "47-bike-fit-measurement.md"


@pytest.mark.parametrize(
    "message",
    [
        "Is my bike fit okay?",
        "My bike fitter moved my saddle height",
        "What saddle tilt should I use?",
        "How much saddle setback is normal?",
        "Does reach and stack matter on a CX bike?",
        "Is my handlebar drop too big?",
        "Where should my cleat position be?",
        "Does crank length matter?",
        "I get low back pain on the bike",
        "Back pain when riding the MTB",
        "Can you compare my bike geometry snapshots?",
    ],
)
def test_route_library_files_bike_fit_phrases_reach_file(message: str) -> None:
    assert _FIT_FILE in route_library_files(message, athlete_sports=["bike"])


@pytest.mark.parametrize(
    "message",
    [
        "Does this workout fit my schedule?",
        "My fitness is improving",
        "How is my bike fitness this month?",
        "I had a setback in my training",
        "I want to reach my goal",
        "Stack the hard days together",
        "Low back pain after deadlifts",
        "My back pain started after the long swim",
        "Does the shoe fit?",
        "That crank of a coach",
    ],
)
def test_route_library_files_bike_fit_does_not_false_positive(message: str) -> None:
    assert _FIT_FILE not in route_library_files(message, athlete_sports=["bike"]), message


def test_route_library_files_bike_fit_excluded_for_swim_only() -> None:
    for sports in (["swim_ow"], None):
        assert _FIT_FILE not in route_library_files("What saddle height should I use?", athlete_sports=sports)


def test_bike_gear_files_are_bike_sport_scoped() -> None:
    import app.context as context_module

    for name in (_TIRE_FILE, _SETUP_FILE, _CLOTHING_FILE_NAME, _FIT_FILE):
        assert context_module._LIBRARY_FILE_SPORT_SCOPE[name] == frozenset({"bike"})


_GOAL_SETTING_FILE = "50-goal-setting.md"


@pytest.mark.parametrize(
    "message",
    [
        "Help me think through events for this year",
        "Which race should I do in July?",
        "What events this year make sense for me?",
        "I want to set my 2027 goals",
    ],
)
def test_choosing_events_reaches_the_goal_library(message: str) -> None:
    assert _GOAL_SETTING_FILE in route_library_files(message, athlete_sports=["bike"])


def test_lost_fitness_question_reaches_the_layoff_file() -> None:
    assert "35-return-from-layoff.md" in route_library_files("Have I lost fitness?", athlete_sports=["bike"])


def test_goal_interview_rules_cover_every_step() -> None:
    import app.context as context_module

    source = inspect.getsource(context_module)
    section = source.split("## Goal conversations")[1].split("## Post-race interview")[0]
    for needle in (
        "get_season_review", "check_goal_feasibility", "process goals", "if-then", "minimum_version",
        "shared_with", "after_plan", "review_on", "ONE question at a time", "already saved",
    ):
        assert needle in section, needle


def test_training_load_rule_says_ctl_is_not_fitness() -> None:
    import app.context as context_module

    section = inspect.getsource(context_module).split("## Training load is not fitness")[1].split("\n## ")[0]
    assert 'Call it "recent training load", never "fitness"' in section
    assert "first list what they DID" in section


def test_context_shows_the_season_trend_not_only_the_light_recent_weeks(app_env) -> None:
    store = FileStore(base_dir=app_env)
    athlete = store.load_athlete("renee").model_copy(update={"id": uuid.uuid4(), "slug": "trend-rider", "goals": []})
    store.save_athlete(athlete)
    monday = date.today() - timedelta(days=date.today().weekday())
    for i in range(1, 20):
        minutes = 120.0 if i <= 5 else 420.0
        store.save_workout("trend-rider", make_workout(
            athlete_id=athlete.id, date=monday - timedelta(weeks=i), sport="bike", distance_m=0, duration_min=minutes,
        ))
    text = build_per_request_context(store, "trend-rider", expert_mode=False)
    section = text.split("### Training trend")[1].split("###")[0]
    assert "Sustained level: 7.0 h/week" in section
    assert "bike 2.0" in section


def test_coach_is_told_not_to_ask_for_logged_training_hours() -> None:
    import app.context as context_module

    source = inspect.getsource(context_module)
    assert "BEFORE asking about training hours" in source
    assert "never plan for that athlete as if they were new" in source
