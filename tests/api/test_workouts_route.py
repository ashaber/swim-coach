"""POST/GET /api/workouts -- logging and listing completed workouts.

Exercises the real `FileStore` (via the `client` fixture's isolated
`ATHLETES_DIR` tmp copy of `athletes/renee`) rather than a fake, so these
tests also prove the `make_store` seam end-to-end: a logged workout is
immediately visible to a subsequent GET, exactly like it would be against
`DbStore` in production.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from fakes import auth_headers
from swim_coach.interval_analysis import analyze
from swim_coach.models import Session, WeekPlan, Workout, WorkoutLap
from swim_coach.store import FileStore


def _valid_payload(**overrides) -> dict:
    payload = {
        "date": "2026-07-07",
        "sport": "swim_pool",
        "distance_m": 3000,
        "duration_min": 60,
        "rpe": 6,
        "notes": "felt smooth",
    }
    payload.update(overrides)
    return payload


def test_create_workout_requires_auth(client) -> None:
    response = client.post("/api/workouts?athlete=renee", json=_valid_payload())
    assert response.status_code == 401


def test_list_workouts_requires_auth(client) -> None:
    response = client.get("/api/workouts?athlete=renee")
    assert response.status_code == 401


def test_create_workout_persists_and_returns_created_object(client) -> None:
    response = client.post(
        "/api/workouts?athlete=renee", json=_valid_payload(), headers=auth_headers()
    )
    assert response.status_code == 200
    body = response.json()
    assert body["date"] == "2026-07-07"
    assert body["sport"] == "swim_pool"
    assert body["distance_m"] == 3000
    assert body["duration_min"] == 60
    assert body["rpe"] == 6
    assert body["notes"] == "felt smooth"
    assert body["source"] == "manual"
    assert body["schema_version"] == 1
    # Server-assigned fields.
    assert body["id"]
    assert body["athlete_id"]


def test_create_workout_rejects_invalid_input(client) -> None:
    response = client.post(
        "/api/workouts?athlete=renee",
        json=_valid_payload(sport="not_a_real_sport"),
        headers=auth_headers(),
    )
    assert response.status_code == 422
    assert "error" in response.json()


def test_create_workout_rejects_missing_required_field(client) -> None:
    payload = _valid_payload()
    del payload["distance_m"]
    response = client.post(
        "/api/workouts?athlete=renee", json=payload, headers=auth_headers()
    )
    assert response.status_code == 422
    assert "error" in response.json()


def test_create_workout_unknown_athlete_is_404(client) -> None:
    response = client.post(
        "/api/workouts?athlete=nobody", json=_valid_payload(), headers=auth_headers()
    )
    assert response.status_code == 404
    assert "error" in response.json()


def test_list_workouts_returns_what_was_saved(client) -> None:
    created = []
    for distance in (2000, 4000):
        response = client.post(
            "/api/workouts?athlete=renee",
            json=_valid_payload(distance_m=distance),
            headers=auth_headers(),
        )
        assert response.status_code == 200
        created.append(response.json())

    response = client.get("/api/workouts?athlete=renee", headers=auth_headers())
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    created_ids = {w["id"] for w in created}
    returned_ids = {w["id"] for w in body}
    assert created_ids.issubset(returned_ids)


def test_list_workouts_unknown_athlete_is_404(client) -> None:
    response = client.get("/api/workouts?athlete=nobody", headers=auth_headers())
    assert response.status_code == 404
    assert "error" in response.json()


# --- client-settable `source` (Phase 3: the confirm step of the two-step
# .fit/.tcx/.csv upload -- see routes/workouts.py's ingest_workout -- saves
# through this same endpoint with the draft's real source, not a fabricated
# "manual") -----------------------------------------------------------------


def test_create_workout_accepts_fit_source(client) -> None:
    response = client.post(
        "/api/workouts?athlete=renee",
        json=_valid_payload(source="fit"),
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert response.json()["source"] == "fit"


def test_create_workout_accepts_tcx_and_csv_source(client) -> None:
    for source in ("tcx", "csv"):
        response = client.post(
            "/api/workouts?athlete=renee",
            json=_valid_payload(source=source),
            headers=auth_headers(),
        )
        assert response.status_code == 200
        assert response.json()["source"] == source


def test_create_workout_rejects_coach_text_source(client) -> None:
    # coach_text is still CLI/skill-only (see engine/swim_coach/cli.py's
    # `_cmd_ingest`) -- a client of this JSON endpoint can't claim it, even
    # though Workout.source's Literal type would otherwise accept it.
    response = client.post(
        "/api/workouts?athlete=renee",
        json=_valid_payload(source="coach_text"),
        headers=auth_headers(),
    )
    assert response.status_code == 422
    assert "error" in response.json()


def test_create_workout_rejects_bogus_source(client) -> None:
    response = client.post(
        "/api/workouts?athlete=renee",
        json=_valid_payload(source="not_a_real_source"),
        headers=auth_headers(),
    )
    assert response.status_code == 422
    assert "error" in response.json()


# --- PATCH /api/workouts/{workout_id} (A5: correcting rpe/notes after the fact) -----


def _create(client, **overrides) -> dict:
    response = client.post(
        "/api/workouts?athlete=renee", json=_valid_payload(**overrides), headers=auth_headers()
    )
    assert response.status_code == 200
    return response.json()


def test_patch_workout_requires_auth(client) -> None:
    created = _create(client)
    response = client.patch(
        f"/api/workouts/{created['id']}?athlete=renee", json={"rpe": 9}
    )
    assert response.status_code == 401


def test_patch_workout_updates_rpe(client) -> None:
    created = _create(client, rpe=6)
    response = client.patch(
        f"/api/workouts/{created['id']}?athlete=renee",
        json={"rpe": 9},
        headers=auth_headers(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["rpe"] == 9
    assert body["id"] == created["id"]

    # persisted -- a subsequent GET reflects the correction
    listed = client.get("/api/workouts?athlete=renee", headers=auth_headers()).json()
    matching = [w for w in listed if w["id"] == created["id"]]
    assert len(matching) == 1
    assert matching[0]["rpe"] == 9


def test_patch_workout_updates_notes(client) -> None:
    created = _create(client, notes="original")
    response = client.patch(
        f"/api/workouts/{created['id']}?athlete=renee",
        json={"notes": "corrected after the fact"},
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert response.json()["notes"] == "corrected after the fact"


def test_patch_workout_toggles_chat_ai_muted(client) -> None:
    # IDEA 016: the athlete's own manual mute/unmute toggle for her workout's chat thread.
    created = _create(client)
    assert created["chat_ai_muted"] is False

    muted = client.patch(
        f"/api/workouts/{created['id']}?athlete=renee",
        json={"chat_ai_muted": True},
        headers=auth_headers(),
    )
    assert muted.status_code == 200
    assert muted.json()["chat_ai_muted"] is True

    unmuted = client.patch(
        f"/api/workouts/{created['id']}?athlete=renee",
        json={"chat_ai_muted": False},
        headers=auth_headers(),
    )
    assert unmuted.status_code == 200
    assert unmuted.json()["chat_ai_muted"] is False


def test_patch_workout_leaves_untouched_fields_alone(client) -> None:
    created = _create(client, distance_m=3000, duration_min=60, rpe=6, notes="felt smooth")
    response = client.patch(
        f"/api/workouts/{created['id']}?athlete=renee",
        json={"rpe": 8},
        headers=auth_headers(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["rpe"] == 8
    assert body["distance_m"] == 3000
    assert body["duration_min"] == 60
    assert body["notes"] == "felt smooth"
    assert body["sport"] == created["sport"]
    assert body["date"] == created["date"]


def test_patch_workout_ignores_disallowed_fields_silently(client) -> None:
    created = _create(client, distance_m=3000)
    response = client.patch(
        f"/api/workouts/{created['id']}?athlete=renee",
        json={"rpe": 7, "distance_m": 99999, "sport": "cross_train"},
        headers=auth_headers(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["rpe"] == 7
    # distance_m/sport are not in the {"rpe", "notes"} allowlist -- silently
    # ignored, not a 422 or an error.
    assert body["distance_m"] == 3000
    assert body["sport"] == created["sport"]


def test_patch_workout_rejects_rpe_out_of_range(client) -> None:
    created = _create(client)
    response = client.patch(
        f"/api/workouts/{created['id']}?athlete=renee",
        json={"rpe": 11},
        headers=auth_headers(),
    )
    assert response.status_code == 422
    assert "error" in response.json()


def test_patch_workout_accepts_rpe_zero(client) -> None:
    created = _create(client)
    response = client.patch(
        f"/api/workouts/{created['id']}?athlete=renee",
        json={"rpe": 0},
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert response.json()["rpe"] == 0


def test_patch_workout_unknown_id_is_404(client) -> None:
    response = client.patch(
        "/api/workouts/00000000-0000-0000-0000-000000000000?athlete=renee",
        json={"rpe": 5},
        headers=auth_headers(),
    )
    assert response.status_code == 404
    assert "error" in response.json()


def test_patch_workout_unknown_athlete_is_404(client) -> None:
    created = _create(client)
    response = client.patch(
        f"/api/workouts/{created['id']}?athlete=nobody",
        json={"rpe": 5},
        headers=auth_headers(),
    )
    assert response.status_code == 404
    assert "error" in response.json()


def test_patch_workout_wrong_athlete_id_is_404(client) -> None:
    # renee's workout id, patched against a real but different athlete
    # (andrew) -- must never resolve, matching get_workout's slug+id
    # scoping contract.
    created = _create(client)
    response = client.patch(
        f"/api/workouts/{created['id']}?athlete=andrew",
        json={"rpe": 5},
        headers=auth_headers(),
    )
    assert response.status_code == 404
    assert "error" in response.json()


# --- D2: load_au/load_tier attached to every GET/POST /api/workouts response ----
# `renee`'s real profile.yaml (see fixtures/conftest's ATHLETES_DIR copy) has
# `css_pace_s_per_100m: 90.0` and no `sex` set -- used below to reach the
# pace_if tier deterministically. Unlike `quality.workout_quality` (a pure
# function that only ever sees one workout, so it genuinely can't supply
# hr_max/hr_rest), these two routes DO have full store access -- they now
# load the athlete's full workout/wellness history the same way
# `load.daily_loads` does (`estimate_hr_max`/`estimate_hr_rest`), so
# hr_trimp (tier 2) is reachable here too when a workout has its own
# avg_hr and at least one workout in history has max_hr logged.


def test_create_workout_attaches_load_au_and_tier_srpe(client) -> None:
    response = client.post(
        "/api/workouts?athlete=renee",
        json=_valid_payload(rpe=6, duration_min=60),
        headers=auth_headers(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["load_tier"] == "srpe"
    assert body["load_au"] == pytest.approx(75.0)  # RPE 6 pool hour


def test_create_workout_attaches_load_au_and_tier_hr_trimp(client) -> None:
    # No rpe, but a real avg_hr on this workout and a max_hr logged
    # somewhere in the athlete's history (this same workout, here) --
    # hr_rest has no wellness data to draw on, so it falls back to
    # HR_REST_GENERIC_FALLBACK_BPM (60.0). HRR_fraction = (140-60)/(180-60)
    # = 0.6667; TRIMP = 60 * 0.6667 * mean(male, female Banister weight at
    # that fraction, since renee's profile has no `sex` set) ~= 98.4.
    payload = _valid_payload(duration_min=60, avg_hr=140, max_hr=180)
    del payload["rpe"]
    response = client.post(
        "/api/workouts?athlete=renee", json=payload, headers=auth_headers()
    )
    assert response.status_code == 200
    body = response.json()
    assert body["load_tier"] == "hr_trimp"
    assert body["load_au"] == pytest.approx(98.4, abs=0.1)


def test_list_workouts_attaches_load_au_and_tier_hr_trimp(client) -> None:
    created = _create(client, rpe=None, duration_min=60, avg_hr=140, max_hr=180)
    response = client.get("/api/workouts?athlete=renee", headers=auth_headers())
    assert response.status_code == 200
    body = response.json()
    matching = [w for w in body if w["id"] == created["id"]]
    assert len(matching) == 1
    assert matching[0]["load_tier"] == "hr_trimp"
    assert matching[0]["load_au"] == pytest.approx(98.4, abs=0.1)


def test_create_workout_attaches_load_au_and_tier_pace_if(client) -> None:
    # No rpe, a swim with a known avg pace -- css_pace_s_per_100m=90.0
    # (renee's profile) makes this deterministic: IF = 90/100, duration_hours
    # = 1.0, swim_tss = 1.0 * (0.9**3) * 100 = 72.9.
    payload = _valid_payload(duration_min=60)
    del payload["rpe"]
    payload["avg_pace_s_per_100m"] = 100
    response = client.post(
        "/api/workouts?athlete=renee", json=payload, headers=auth_headers()
    )
    assert response.status_code == 200
    body = response.json()
    assert body["load_tier"] == "pace_if"
    assert body["load_au"] == pytest.approx(72.9, abs=0.1)


def test_create_workout_attaches_load_au_and_tier_duration_fallback(client) -> None:
    # No rpe, no HR context reachable, not a swim -- falls all the way to
    # the unconditional duration-only tier.
    payload = _valid_payload(sport="cross_train", duration_min=45, distance_m=0)
    del payload["rpe"]
    response = client.post(
        "/api/workouts?athlete=renee", json=payload, headers=auth_headers()
    )
    assert response.status_code == 200
    body = response.json()
    assert body["load_tier"] == "duration"
    assert body["load_au"] == pytest.approx(30.0, abs=0.01)


def test_list_workouts_attaches_load_au_and_tier(client) -> None:
    created = _create(client, rpe=8, duration_min=50)
    response = client.get("/api/workouts?athlete=renee", headers=auth_headers())
    assert response.status_code == 200
    body = response.json()
    matching = [w for w in body if w["id"] == created["id"]]
    assert len(matching) == 1
    assert matching[0]["load_tier"] == "srpe"
    assert matching[0]["load_au"] == pytest.approx(68.75, abs=0.1)


# --- execution score on the athlete's own list -------------------------------------

_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "ride_2026_09_29_vo2_40_20.json"


def _seed_matched_ride(athletes_dir):
    """Saves the real 9/29 ride's planned session (in its ISO week) and the
    workout (with prescription-matched analytics) for athlete renee."""
    ride = json.loads(_FIXTURE.read_text())
    store = FileStore(base_dir=athletes_dir)
    profile = store.load_athlete("renee")
    session = Session.model_validate({**ride["planned_session"], "athlete_id": str(profile.id)})
    year, week, _ = session.date.isocalendar()
    store.save_week(
        "renee",
        WeekPlan(
            id=uuid.uuid4(), athlete_id=profile.id, iso_week=f"{year}-W{week:02d}",
            meso_block="build", focus="test", target_volume_m=0, sessions=[session],
        ),
    )
    laps = [WorkoutLap.model_validate(x) for x in ride["workout"]["laps"]]
    intervals = analyze(
        ride["series"], sport="bike", structure=session.structured, laps=laps, ftp_watts=276.0
    )
    raw = {**ride["workout"], "athlete_id": str(profile.id), "date": "2026-09-29"}
    raw["planned_session_id"] = str(session.id)
    workout = Workout.model_validate(raw)
    workout.analytics = workout.analytics.model_copy(update={"intervals": intervals})
    store.save_workout("renee", workout)
    return workout


def test_list_workouts_attaches_execution_score_for_a_matched_ride(client, athletes_dir) -> None:
    workout = _seed_matched_ride(athletes_dir)
    body = client.get("/api/workouts?athlete=renee", headers=auth_headers()).json()
    row = next(w for w in body if w["id"] == str(workout.id))
    assert row["quality"]["matched"] is True
    assert row["quality"]["intensity_match"] == "match"
    assert row["quality"]["execution"]["score"] >= 99.0
    assert {c["name"] for c in row["quality"]["execution"]["components"]} == {
        "intensity", "completion", "consistency",
    }


def test_list_workouts_has_no_quality_for_a_non_interval_workout(client) -> None:
    created = _create(client)
    body = client.get("/api/workouts?athlete=renee", headers=auth_headers()).json()
    assert "quality" not in next(w for w in body if w["id"] == created["id"])
