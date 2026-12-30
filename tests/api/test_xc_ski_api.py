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


def test_upload_returns_a_skate_ski_draft(client) -> None:
    response = client.post(
        "/api/workouts/ingest?athlete=renee",
        files={"file": (SKI_FIT.name, SKI_FIT.read_bytes(), "application/octet-stream")},
        headers=auth_headers(),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["sport"], body["ski_technique"]) == ("xc_ski", "skate")


def test_confirming_a_ski_workout_without_a_technique_stores_skate(client) -> None:
    assert _confirm(client)["ski_technique"] == "skate"
    assert _confirm(client, ski_technique="classic")["ski_technique"] == "classic"


def test_changing_the_sport_away_from_ski_drops_the_technique(client) -> None:
    assert _confirm(client, sport="bike", ski_technique="skate")["ski_technique"] is None


def test_sync_stores_a_ski_activity_with_its_technique(athletes_dir: Path) -> None:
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
    assert (saved.sport, saved.ski_technique) == ("xc_ski", "skate")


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


def test_technique_can_be_set_without_a_kind_and_does_not_reanalyse(client, athletes_dir, monkeypatch) -> None:
    workout_id = _confirm(client)["id"]
    reanalysed: list = []
    monkeypatch.setattr(tools, "_handle_reanalyze_workout", lambda *a, **k: reanalysed.append(a) or {})
    response = _kind(client, workout_id, {"ski_technique": "classic"})
    assert response.status_code == 200, response.text
    assert response.json()["ski_technique"] == "classic"
    assert response.json()["kind_override"] is None
    assert reanalysed == []
    saved = FileStore(base_dir=athletes_dir).get_workout("renee", uuid.UUID(workout_id))
    assert saved.ski_technique == "classic"


def test_kind_and_technique_can_be_set_together(client) -> None:
    body = _kind(client, _confirm(client)["id"], {"kind": "race", "ski_technique": "classic"}).json()
    assert (body["kind_override"], body["ski_technique"]) == ("race", "classic")


def test_technique_is_refused_for_other_sports_and_bad_values(client) -> None:
    bike = _confirm(client, sport="bike")["id"]
    response = _kind(client, bike, {"kind": "race", "ski_technique": "classic"})
    assert response.status_code == 422 and "xc_ski" in response.json()["error"]
    ski = _confirm(client)["id"]
    assert _kind(client, ski, {"ski_technique": "telemark"}).status_code == 422
    assert _kind(client, ski, {}).status_code == 422
