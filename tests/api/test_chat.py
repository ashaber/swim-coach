"""POST /api/chat: request-shape assertions (the exact Claude API usage
this build is supposed to follow) plus the tool loop and SSE streaming
behavior. The Anthropic client is always fake -- see conftest.py.
"""

from __future__ import annotations

import json

from fakes import (
    auth_headers,
    make_final_message,
    message_text,
    make_text_block,
    make_tool_use_block,
    make_usage,
)


def _chat_payload(**overrides) -> dict:
    payload = {"message": "why is this week's volume lower?", "history": [], "athlete": "renee", "expert_mode": False}
    payload.update(overrides)
    return payload


def test_request_shape_no_temperature_top_p_top_k(client, fake_claude_chat_factory) -> None:
    final = make_final_message([make_text_block("because you're in a mini-taper week")], "end_turn")
    chat = fake_claude_chat_factory([(["because you're in a mini-taper week"], final)])

    response = client.post("/api/chat", json=_chat_payload(), headers=auth_headers())
    assert response.status_code == 200

    assert len(chat.client.messages.calls) == 1
    kwargs = chat.client.messages.calls[0]
    assert kwargs["model"] == client.app.state.settings.claude_model  # default pinned in test_config
    # 32000 (CLAUDE_MAX_TOKENS default), not 2048: max_tokens covers adaptive thinking + text on Sonnet 5,
    # and 2048 produced empty replies in prod (thinking consumed it all).
    assert kwargs["max_tokens"] == 32000
    for forbidden in ("temperature", "top_p", "top_k"):
        assert forbidden not in kwargs
    # adaptive (the default) is passed explicitly -- omission would mean
    # "off" on the Opus line.
    assert kwargs["thinking"] == {"type": "adaptive"}


def _all_logged(capsys) -> list[dict]:
    # capsys.readouterr() is destructive (drains the buffer) -- read it
    # exactly ONCE per test and filter the same list for each msg, rather
    # than calling it once per msg (which would lose everything after the
    # first call).
    return [
        json.loads(line)
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("{")
    ]


def test_library_route_and_claude_turn_complete_share_a_request_id(
    client, fake_claude_chat_factory, capsys
) -> None:
    # IDEA 025 step 1: one "library route" line per chat request, joined to
    # "claude turn complete" by request_id so cost can be joined to routing.
    final = make_final_message([make_text_block("ok")], "end_turn")
    fake_claude_chat_factory([(["ok"], final)])

    response = client.post("/api/chat", json=_chat_payload(), headers=auth_headers())
    assert response.status_code == 200

    logged = _all_logged(capsys)
    route_lines = [line for line in logged if line.get("msg") == "library route"]
    turn_lines = [line for line in logged if line.get("msg") == "claude turn complete"]
    assert len(route_lines) == 1
    assert len(turn_lines) == 1
    assert route_lines[0]["request_id"] == turn_lines[0]["request_id"]
    assert route_lines[0]["request_id"]  # non-empty
    assert "routed_files" in route_lines[0]
    assert "matched_keywords" in route_lines[0]
    assert "n_ref_entries_attached" in route_lines[0]
    assert "ref_chars" in route_lines[0]


def test_request_shape_includes_tools(client, fake_claude_chat_factory) -> None:
    final = make_final_message([make_text_block("ok")], "end_turn")
    chat = fake_claude_chat_factory([(["ok"], final)])

    client.post("/api/chat", json=_chat_payload(), headers=auth_headers())

    tools = chat.client.messages.calls[0]["tools"]
    tool_names = {t["name"] for t in tools}
    assert tool_names == {
        "propose_adaptation",
        "get_plan_summary",
        "get_week_plan",
        "flag_for_coach_review",
        "log_app_feedback",
        "lookup_reference",
        "read_library",
        "record_health_status",
        "resolve_health_status",
        "record_threshold_test",
        "update_athlete_profile",
        "set_weekly_template",
        "save_athlete_note",
        "save_setup_note",
        "get_setup_log",
        "get_bike_fit",
        "get_season_review",
        "check_goal_feasibility",
        "save_goal",
        "list_goals",
        "revise_goal",
        "set_goal_status",
        "retire_athlete_note",
        "set_race_week_checklist",
        "get_race_checklist",
        "update_race_checklist",
        "get_workouts",
        "reanalyze_workout",
        "get_ride_pacing",
        "pull_activity_stream",
        "sync_workouts",
        "push_to_garmin",
        "export_zwo_workout",
        "create_event",
        "set_event_group",
        "get_event_groups",
        "author_macro_plan",
        "check_plan",
        "compute_fueling_plan",
        "set_pool_coach_status",
        "author_week_plan",
        "reschedule_session",
        "set_week_volume_target",
        "patch_week_plan",
        "merge_week_plan",
        "set_event_active_status",
        "propose_session_adjustment",
        "propose_injury_adapted_taper",
        "render_plan_table",
        "save_race_debrief",
        "get_race_debriefs",
        "set_workout_chat_muted",
        "set_workout_kind",
        "set_race_start",
    }


def test_request_shape_system_is_three_cacheable_blocks(client, fake_claude_chat_factory) -> None:
    # context-trim build, Phase 2: block C (the athlete's own per-request context) now rides
    # here too, between block A and block B -- see app.context.build_system's docstring.
    final = make_final_message([make_text_block("ok")], "end_turn")
    chat = fake_claude_chat_factory([(["ok"], final)])

    client.post("/api/chat", json=_chat_payload(), headers=auth_headers())

    system = chat.client.messages.calls[0]["system"]
    assert len(system) == 3
    assert all(block["cache_control"] == {"type": "ephemeral"} for block in system)
    assert "## Athlete context" in system[1]["text"]


def test_system_prefix_is_byte_stable_across_two_different_messages(
    client, fake_claude_chat_factory
) -> None:
    final_1 = make_final_message([make_text_block("a")], "end_turn")
    chat_1 = fake_claude_chat_factory([(["a"], final_1)])
    client.post(
        "/api/chat",
        json=_chat_payload(message="why did this week get cut?"),
        headers=auth_headers(),
    )
    system_1 = chat_1.client.messages.calls[0]["system"]

    final_2 = make_final_message([make_text_block("b")], "end_turn")
    chat_2 = fake_claude_chat_factory([(["b"], final_2)])
    client.post(
        "/api/chat",
        json=_chat_payload(message="why was my plan repeated, not advanced?"),
        headers=auth_headers(),
    )
    system_2 = chat_2.client.messages.calls[0]["system"]

    # Both questions land in the same keyword bucket (03-periodization.md) --
    # the cacheable system prefix must be byte-identical so they share a
    # cache entry.
    assert system_1 == system_2


def test_disabled_thinking_mode_is_passed_explicitly(app_env, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_THINKING", "disabled")
    monkeypatch.setenv("CLAUDE_MODEL", "claude-sonnet-5")  # 5.5 rejects disabled thinking
    # app_env's app fixture already built an app with the default (adaptive)
    # setting, so build a fresh one here with CLAUDE_THINKING=disabled.
    from app.main import create_app
    from app.claude import ClaudeChat
    from app.routes.chat import get_claude_chat
    from fakes import FakeAnthropicClient
    from fastapi.testclient import TestClient

    app = create_app()
    assert app.state.settings.claude_thinking == "disabled"

    final = make_final_message([make_text_block("ok")], "end_turn")
    fake_client = FakeAnthropicClient([(["ok"], final)])
    app.dependency_overrides[get_claude_chat] = lambda: ClaudeChat(
        app.state.settings, client=fake_client
    )

    with TestClient(app) as local_client:
        local_client.post("/api/chat", json=_chat_payload(), headers=auth_headers())

    kwargs = fake_client.messages.calls[0]
    assert kwargs["thinking"] == {"type": "disabled"}


def test_streaming_text_reaches_the_client(client, fake_claude_chat_factory) -> None:
    final = make_final_message(
        [make_text_block("Your volume is lower this week because of a mini-taper.")], "end_turn"
    )
    fake_claude_chat_factory(
        [(["Your volume is lower ", "this week because of a mini-taper."], final)]
    )

    response = client.post("/api/chat", json=_chat_payload(), headers=auth_headers())
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "Your volume is lower" in response.text
    assert "mini-taper" in response.text
    assert '"type": "done"' in response.text


def test_max_tokens_truncation_marker_reaches_the_client(client, fake_claude_chat_factory) -> None:
    from app.claude import MAX_TOKENS_TRUNCATION_MARKER

    final = make_final_message(
        [make_text_block("Redraft so far: Mon easy 2k, Tue ...")],
        "max_tokens",
        usage=make_usage(output_tokens=16384),
    )
    fake_claude_chat_factory([(["Redraft so far: Mon easy 2k, Tue ..."], final)])

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="redraft this whole week please"),
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert "Redraft so far" in response.text
    # The marker's ASCII spine survives SSE JSON-encoding (emoji/em-dash are
    # \u-escaped in transport but decode fine in the browser).
    assert "cut off at the token limit" in response.text
    assert "reply 'continue' to resume" in response.text
    assert "cut off at the token limit" in MAX_TOKENS_TRUNCATION_MARKER
    assert '"stop_reason": "max_tokens"' in response.text


def test_refusal_stop_reason_is_handled_before_reading_content(
    client, fake_claude_chat_factory
) -> None:
    final = make_final_message([], "refusal", usage=make_usage())
    fake_claude_chat_factory([([], final)])

    response = client.post("/api/chat", json=_chat_payload(), headers=auth_headers())
    assert response.status_code == 200
    assert '"type": "refusal"' in response.text


def test_tool_loop_calls_get_plan_summary_and_continues(client, fake_claude_chat_factory) -> None:
    tool_use = make_tool_use_block("toolu_1", "get_plan_summary", {"weeks": 4})
    turn_1 = make_final_message([tool_use], "tool_use")
    turn_2 = make_final_message(
        [make_text_block("Your compliance has been solid the last 4 weeks.")], "end_turn"
    )
    chat = fake_claude_chat_factory(
        [([], turn_1), (["Your compliance has been solid the last 4 weeks."], turn_2)]
    )

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="how is my compliance / consistency looking?"),
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert '"type": "tool_use"' in response.text
    assert "compliance has been solid" in response.text

    # The second turn's request must include the tool_result appended to messages.
    assert len(chat.client.messages.calls) == 2
    second_call_messages = chat.client.messages.calls[1]["messages"]
    assert second_call_messages[-1]["role"] == "user"
    tool_result_blocks = second_call_messages[-1]["content"]
    assert tool_result_blocks[0]["type"] == "tool_result"
    assert tool_result_blocks[0]["tool_use_id"] == "toolu_1"
    result_payload = json.loads(tool_result_blocks[0]["content"])
    assert "compliance_pct" in result_payload


def test_tool_loop_propose_adaptation_does_not_persist(client, fake_claude_chat_factory, athletes_dir) -> None:
    tool_use = make_tool_use_block("toolu_2", "propose_adaptation", {"iso_week": "2026-W30"})
    turn_1 = make_final_message([tool_use], "tool_use")
    turn_2 = make_final_message([make_text_block("Here's a draft for next week.")], "end_turn")
    fake_claude_chat_factory([([], turn_1), (["Here's a draft for next week."], turn_2)])

    week_file = athletes_dir / "renee" / "plan" / "weeks" / "2026-W30.yaml"
    assert not week_file.exists()

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="can you draft next week for me?"),
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert "Here's a draft" in response.text

    # propose_adaptation must never write to disk.
    assert not week_file.exists()


def test_tool_loop_flag_for_coach_review_persists_feedback(
    client, fake_claude_chat_factory, athletes_dir, run_tag
) -> None:
    question = f"does cold-water acclimation change fueling needs? [{run_tag}]"
    tool_use = make_tool_use_block(
        "toolu_3",
        "flag_for_coach_review",
        {"question": question, "topic": "nutrition", "research_gap": True},
    )
    turn_1 = make_final_message([tool_use], "tool_use")
    turn_2 = make_final_message(
        [make_text_block("I don't know -- I've logged that for follow-up.")], "end_turn"
    )
    fake_claude_chat_factory(
        [([], turn_1), (["I don't know -- I've logged that for follow-up."], turn_2)]
    )

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="does cold water change fueling?", expert_mode=True),
        headers=auth_headers(),
    )
    assert response.status_code == 200

    from swim_coach.store import FileStore

    store = FileStore(base_dir=athletes_dir)
    entries = store.list_feedback(athlete="renee")
    matching = [e for e in entries if run_tag in e.body]
    assert len(matching) == 1
    assert matching[0].type == "research_question"
    assert matching[0].source == "coach"
    assert matching[0].context["topic"] == "nutrition"
    assert matching[0].context["expert_mode"] is True


# --- workout-scoped chat (optional workout_id in the request body) ----------


def _save_rich_workout(athletes_dir):
    from swim_coach.models import WorkoutAnalytics, WorkoutLap, WorkoutPause
    from swim_coach.store import FileStore

    from fakes import make_workout

    store = FileStore(base_dir=athletes_dir)
    profile = store.load_athlete("renee")
    workout = make_workout(
        athlete_id=profile.id,
        sport="swim_ow",
        source="fit",
        distance_m=5000,
        duration_min=95.0,
        avg_hr=132,
        analytics=WorkoutAnalytics(cardiac_drift_pct=6.4, split_label="positive"),
        laps=[WorkoutLap(index=0, duration_s=1830.0, distance_m=2500.0)],
        pauses=[WorkoutPause(start_offset_s=754.0, duration_s=45.0, source="gap")],
    )
    store.save_workout("renee", workout)
    return workout


def test_workout_id_injects_focused_block_into_system(
    client, fake_claude_chat_factory, athletes_dir
) -> None:
    # context-trim build, Phase 2: the focused workout is stable for the whole scoped
    # conversation, so it renders into system block C now, not the newest message -- see
    # app.context.build_context_block's docstring.
    workout = _save_rich_workout(athletes_dir)
    final = make_final_message([make_text_block("Nice negative effort out there.")], "end_turn")
    chat = fake_claude_chat_factory([(["Nice negative effort out there."], final)])

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="how did this swim go?", workout_id=str(workout.id)),
        headers=auth_headers(),
    )
    assert response.status_code == 200

    call = chat.client.messages.calls[0]
    system_text = "".join(block["text"] for block in call["system"])
    assert "specific workout the athlete is asking about" in system_text
    assert str(workout.id) in system_text
    assert '"cardiac_drift_pct": 6.4' in system_text
    assert '"source": "gap"' in system_text
    # The newest message carries only the athlete's own question.
    assert message_text(call["messages"][0]["content"]) == "how did this swim go?"


def test_multi_turn_request_keeps_history_and_newest_message_bare_context_in_block_c(
    client, fake_claude_chat_factory
) -> None:
    # What reaches the Anthropic client: prior turns carry no per-request context (so the
    # prefix is cacheable), the newest message carries only the athlete's own text, and the
    # athlete context lives once, in system block C.
    final = make_final_message([make_text_block("ok")], "end_turn")
    chat = fake_claude_chat_factory([(["ok"], final)])

    response = client.post(
        "/api/chat",
        json=_chat_payload(
            message="and now?",
            history=[
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "hello"},
            ],
        ),
        headers=auth_headers(),
    )
    assert response.status_code == 200

    call = chat.client.messages.calls[0]
    sent = call["messages"]
    assert sent[0] == {"role": "user", "content": "hi"}
    assert sent[1]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert "## Athlete context" not in str(sent)
    assert sent[2] == {"role": "user", "content": "and now?"}
    system_text = "".join(block["text"] for block in call["system"])
    assert "## Athlete context" in system_text


def test_workout_id_prefix_also_resolves(client, fake_claude_chat_factory, athletes_dir) -> None:
    workout = _save_rich_workout(athletes_dir)
    final = make_final_message([make_text_block("ok")], "end_turn")
    chat = fake_claude_chat_factory([(["ok"], final)])

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="thoughts?", workout_id=str(workout.id)[:8]),
        headers=auth_headers(),
    )
    assert response.status_code == 200
    system_text = "".join(block["text"] for block in chat.client.messages.calls[0]["system"])
    assert str(workout.id) in system_text


def test_no_workout_id_means_no_focused_block(client, fake_claude_chat_factory) -> None:
    final = make_final_message([make_text_block("ok")], "end_turn")
    chat = fake_claude_chat_factory([(["ok"], final)])

    response = client.post("/api/chat", json=_chat_payload(), headers=auth_headers())
    assert response.status_code == 200

    system_text = "".join(block["text"] for block in chat.client.messages.calls[0]["system"])
    assert "specific workout the athlete is asking about" not in system_text


def test_workout_chat_persists_both_the_athlete_message_and_the_ai_reply(
    client, fake_claude_chat_factory, athletes_dir
) -> None:
    from swim_coach.store import FileStore

    workout = _save_rich_workout(athletes_dir)
    final = make_final_message([make_text_block("Nice negative split.")], "end_turn")
    fake_claude_chat_factory([(["Nice negative split."], final)])

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="how did this swim go?", workout_id=str(workout.id)),
        headers=auth_headers(),
    )
    assert response.status_code == 200

    reloaded = FileStore(base_dir=athletes_dir).get_workout("renee", workout.id)
    assert [m.sender_role for m in reloaded.chat_messages] == ["athlete", "ai_coach"]
    assert reloaded.chat_messages[0].body == "how did this swim go?"
    assert reloaded.chat_messages[1].body == "Nice negative split."
    assert reloaded.chat_ai_muted is False


def test_workout_chat_muted_thread_skips_the_model_but_still_saves_the_athlete_message(
    client, fake_claude_chat_factory, athletes_dir
) -> None:
    from swim_coach.store import FileStore

    workout = _save_rich_workout(athletes_dir)
    store = FileStore(base_dir=athletes_dir)
    workout.chat_ai_muted = True
    store.save_workout("renee", workout)
    chat = fake_claude_chat_factory([])  # no turns queued -- a real call would raise/hang

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="just logging this, no need to reply", workout_id=str(workout.id)),
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert chat.client.messages.calls == []  # the model was never called -- deterministic, not hoped-for

    reloaded = store.get_workout("renee", workout.id)
    assert len(reloaded.chat_messages) == 1
    assert reloaded.chat_messages[0].sender_role == "athlete"
    assert reloaded.chat_messages[0].body == "just logging this, no need to reply"
    assert reloaded.chat_ai_muted is True  # unaffected by this turn


def test_workout_chat_folds_a_pending_human_coach_comment_into_the_ai_turn(
    client, fake_claude_chat_factory, athletes_dir
) -> None:
    """A workout thread whose last entry is an unanswered human-coach comment: the AI must see
    it, and the request sent to Anthropic must never carry two consecutive "user" turns (the
    Messages API would reject that)."""
    import uuid as uuid_mod
    from datetime import datetime, timezone

    from swim_coach.models import WorkoutChatMessage
    from swim_coach.store import FileStore

    workout = _save_rich_workout(athletes_dir)
    store = FileStore(base_dir=athletes_dir)
    workout.chat_messages = [
        WorkoutChatMessage(
            id=uuid_mod.uuid4(), sender_role="athlete", body="rough start, faded late",
            created_at=datetime(2026, 9, 23, 8, 0, 0, tzinfo=timezone.utc),
        ),
        WorkoutChatMessage(
            id=uuid_mod.uuid4(), sender_role="ai_coach", body="looked like a positive split, what happened?",
            created_at=datetime(2026, 9, 23, 8, 0, 5, tzinfo=timezone.utc),
        ),
        WorkoutChatMessage(
            id=uuid_mod.uuid4(), sender_role="coach", coach_athlete_id=uuid_mod.uuid4(),
            body="I was there -- she was fighting a current on the back half.",
            created_at=datetime(2026, 9, 23, 9, 0, 0, tzinfo=timezone.utc),
        ),
    ]
    store.save_workout("renee", workout)
    final = make_final_message([make_text_block("that explains it, good context.")], "end_turn")
    chat = fake_claude_chat_factory([(["that explains it, good context."], final)])

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="anything I should change next time?", workout_id=str(workout.id)),
        headers=auth_headers(),
    )
    assert response.status_code == 200

    sent_messages = chat.client.messages.calls[0]["messages"]
    roles = [m["role"] for m in sent_messages]
    # Strict alternation -- never two "user" entries back to back.
    assert all(a != b for a, b in zip(roles, roles[1:]))
    last_text = message_text(sent_messages[-1]["content"])
    assert "fighting a current" in last_text  # the coach's comment reached the model
    assert "anything I should change next time?" in last_text  # alongside the athlete's new message

    reloaded = store.get_workout("renee", workout.id)
    assert [m.sender_role for m in reloaded.chat_messages] == ["athlete", "ai_coach", "coach", "athlete", "ai_coach"]


def test_unknown_workout_id_is_a_404_error_not_a_crash(
    client, fake_claude_chat_factory
) -> None:
    chat = fake_claude_chat_factory([])

    response = client.post(
        "/api/chat",
        json=_chat_payload(workout_id="ffffffff-0000-0000-0000-000000000000"),
        headers=auth_headers(),
    )

    assert response.status_code == 404
    assert "error" in response.json()
    # Resolved (and rejected) before any model call or stream ever started.
    assert chat.client.messages.calls == []


def test_flag_on_moves_routed_library_from_system_to_the_newest_message(
    app, client, fake_claude_chat_factory
) -> None:
    import dataclasses

    app.state.settings = dataclasses.replace(app.state.settings, routed_library_in_message=True)
    final = make_final_message([make_text_block("ok")], "end_turn")
    chat = fake_claude_chat_factory([(["ok"], final)])

    response = client.post(
        "/api/chat",
        json=_chat_payload(message="how should I fuel a 4 hour swim?"),
        headers=auth_headers(),
    )
    assert response.status_code == 200

    call = chat.client.messages.calls[0]
    assert len(call["system"]) == 2  # block A + block C -- no block B
    assert "library/08-ultra-feeding.md" not in call["system"][0]["text"]
    assert "library/08-ultra-feeding.md" not in call["system"][1]["text"]
    assert "library/08-ultra-feeding.md" in str(call["messages"][-1]["content"])


def test_flag_off_keeps_routed_library_in_the_system_prompt(client, fake_claude_chat_factory) -> None:
    final = make_final_message([make_text_block("ok")], "end_turn")
    chat = fake_claude_chat_factory([(["ok"], final)])
    response = client.post(
        "/api/chat", json=_chat_payload(message="how should I fuel a 4 hour swim?"), headers=auth_headers()
    )
    assert response.status_code == 200
    call = chat.client.messages.calls[0]
    assert len(call["system"]) == 3  # block A + block C + block B
    assert "library/08-ultra-feeding.md" in call["system"][2]["text"]
