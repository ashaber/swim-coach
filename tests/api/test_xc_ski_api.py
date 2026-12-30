"""Cross-country skiing through the API: upload/confirm, auto-sync, tools and push refusal."""

from __future__ import annotations

from pathlib import Path

import httpx
from fakes import auth_headers
from swim_coach.store import FileStore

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
