"""Cross-country skiing through the API: upload/confirm, auto-sync, tools and push refusal."""

from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path

import httpx
import pytest
from fakes import auth_headers
from swim_coach.models import Session, WorkoutStep, WorkoutStructure, WorkoutTarget
from swim_coach.store import FileStore

from app import tools
from app.garmin_push import build_workout_event
from app.sync import IntervalsAthleteConfig, IntervalsClient, sync_athlete

SKI_FIT = Path(__file__).resolve().parents[1] / "unit" / "fixtures" / "fit" / "real_xc_ski_flat.fit"


def _confirm(client, **fields) -> dict:
    payload = {"date": "2026-12-27", "sport": "xc_ski", "distance_m": 10000, "duration_min": 75, **fields}
    response = client.post("/api/workouts?athlete=renee", json=payload, headers=auth_headers())
    assert response.status_code == 200, response.text
    return response.json()


def test_upload_returns_a_ski_draft_without_guessing_the_discipline(client) -> None:
    response = client.post(
        "/api/workouts/ingest?athlete=renee",
        files={"file": (SKI_FIT.name, SKI_FIT.read_bytes(), "application/octet-stream")},
        headers=auth_headers(),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["sport"], body["discipline"]) == ("xc_ski", None)


def test_confirming_a_ski_workout_stores_only_a_known_discipline(client) -> None:
    assert _confirm(client)["discipline"] is None
    assert _confirm(client, discipline="classic")["discipline"] == "classic"


def test_changing_the_sport_away_from_ski_drops_the_discipline(client) -> None:
    assert _confirm(client, sport="bike", discipline="skate")["discipline"] is None


def test_sync_stores_a_ski_activity_without_guessing_the_discipline(athletes_dir: Path) -> None:
    store = FileStore(base_dir=athletes_dir)
    activity = {
        "id": "i555", "start_date_local": "2026-12-27T10:00:00", "type": "NordicSki",
        "source": "GARMIN_CONNECT", "distance": 10382,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/activities"):
            return httpx.Response(200, json=[activity])
        if request.url.path == "/api/v1/activity/i555/file":
            return httpx.Response(200, content=SKI_FIT.read_bytes())
        return httpx.Response(404, json={"error": "not found"})

    client = IntervalsClient("i999", "test-api-key", transport=httpx.MockTransport(handler))
    cfg = IntervalsAthleteConfig(slug="renee", intervals_athlete_id="i999", api_key="test-key")
    assert sync_athlete(cfg, store=store, client=client)["saved"] == 1
    (saved,) = [w for w in store.list_workouts("renee") if w.external_id == "intervals:i555"]
    assert (saved.sport, saved.discipline, saved.discipline_override) == ("xc_ski", None, None)


@pytest.mark.parametrize("word", [
    "ski", "Skiing", "skate ski", "skate skiing", "cross-country ski", "cross-country skiing", "cross country ski",
    "cross country skiing", "xc ski", "nordic", "nordic ski", "nordic skiing", "classic ski", "roller ski", "xc_ski",
])
def test_plan_sport_words_map_to_xc_ski(word: str) -> None:
    assert tools._normalize_plan_sport(word)[0] == "xc_ski"


def test_water_ski_is_not_cross_country_skiing() -> None:
    assert tools._normalize_plan_sport("water ski")[0] == "cross_train"


def test_garmin_push_refuses_a_ski_session() -> None:
    structured = WorkoutStructure(items=[
        WorkoutStep(label="ski", role="interval", duration_kind="time_s", duration_value=600,
                    target=WorkoutTarget(basis="rpe", low=3.0, high=4.0), modality="swim"),
    ])
    session = Session(
        id=uuid.uuid4(), athlete_id=uuid.uuid4(), date=date(2026, 12, 29), sport="xc_ski", source="ai_coach",
        duration_min=60.0, intensity={"anchor": "rpe"}, purpose="ski", structured=structured,
    )
    with pytest.raises(ValueError, match="xc_ski"):
        build_workout_event(session)


def _kind(client, workout_id: str, body: dict) -> httpx.Response:
    return client.post(f"/api/workouts/{workout_id}/kind?athlete=renee", json=body, headers=auth_headers())


def test_discipline_can_be_set_without_a_kind_and_does_not_reanalyse(client, athletes_dir, monkeypatch) -> None:
    workout_id = _confirm(client)["id"]
    reanalysed: list = []
    monkeypatch.setattr(tools, "_handle_reanalyze_workout", lambda *a, **k: reanalysed.append(a) or {})
    response = _kind(client, workout_id, {"discipline": "classic"})
    assert response.status_code == 200, response.text
    assert (response.json()["discipline"], response.json()["discipline_override"]) == (None, "classic")
    assert response.json()["kind_override"] is None
    assert reanalysed == []
    saved = FileStore(base_dir=athletes_dir).get_workout("renee", uuid.UUID(workout_id))
    assert (saved.discipline, saved.effective_discipline) == (None, "classic")


def test_kind_and_discipline_can_be_set_together(client) -> None:
    body = _kind(client, _confirm(client)["id"], {"kind": "race", "discipline": "classic"}).json()
    assert (body["kind_override"], body["discipline_override"]) == ("race", "classic")


def test_the_coach_is_told_never_to_infer_the_discipline() -> None:
    (tool,) = [t for t in tools.TOOLS_SCHEMA if t["name"] == "set_workout_kind"]
    assert "never infer" in tool["description"]


def test_discipline_is_refused_for_other_sports_and_bad_values(client) -> None:
    bike = _confirm(client, sport="bike")["id"]
    response = _kind(client, bike, {"kind": "race", "discipline": "classic"})
    assert response.status_code == 422 and "bike" in response.json()["error"]
    ski = _confirm(client)["id"]
    assert _kind(client, ski, {"discipline": "telemark"}).status_code == 422
    assert _kind(client, ski, {}).status_code == 422


def _profile(athletes_dir: Path, body: dict) -> dict:
    store = FileStore(base_dir=athletes_dir)
    return tools.build_tool_handlers(store, slug="renee", expert_mode=False)["update_athlete_profile"](body)


def _upload(client) -> dict:
    files = {"file": (SKI_FIT.name, SKI_FIT.read_bytes(), "application/octet-stream")}
    return client.post("/api/workouts/ingest?athlete=renee", files=files, headers=auth_headers()).json()


def test_an_unlabelled_ski_takes_the_athletes_only_declared_discipline(client, athletes_dir) -> None:
    assert _profile(athletes_dir, {"disciplines": {"xc_ski": ["skate"]}})["updated"] is True
    draft = _upload(client)
    assert (draft["discipline"], draft["sport_detail"]) == ("skate", "cross_country_skiing")
    _profile(athletes_dir, {"disciplines": {"xc_ski": ["skate", "classic"]}})
    assert _upload(client)["discipline"] is None


def test_the_device_value_beats_the_athletes_usual_discipline(client, athletes_dir, monkeypatch) -> None:
    from swim_coach import parse_files

    monkeypatch.setattr(parse_files, "ski_discipline_for", lambda sub_sport: "classic")
    _profile(athletes_dir, {"disciplines": {"xc_ski": ["skate"]}})
    assert _upload(client)["discipline"] == "classic"


def test_declaring_a_discipline_adds_its_sport_and_keeps_the_others(athletes_dir) -> None:
    _profile(athletes_dir, {"sports": ["bike", "strength"]})
    _profile(athletes_dir, {"disciplines": {"xc_ski": ["skate"]}})
    athlete = FileStore(base_dir=athletes_dir).load_athlete("renee")
    assert athlete.sports == ["bike", "strength", "xc_ski"]
    assert athlete.disciplines == {"xc_ski": ["skate"]}
    _profile(athletes_dir, {"disciplines": {"xc_ski": []}})
    athlete = FileStore(base_dir=athletes_dir).load_athlete("renee")
    assert (athlete.sports, athlete.disciplines) == (["bike", "strength", "xc_ski"], {})


@pytest.mark.parametrize("bad", [{"xc_ski": ["telemark"]}, {"bike": ["skate"]}, {"xc_ski": "skate"}, ["skate"]])
def test_an_invalid_discipline_declaration_is_refused(athletes_dir, bad) -> None:
    assert "disciplines" in _profile(athletes_dir, {"disciplines": bad})["error"]
