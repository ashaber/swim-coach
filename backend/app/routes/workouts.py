"""POST/GET /api/workouts -- logging and listing completed workouts, plus
POST /api/workouts/ingest -- parsing a `.fit`/`.tcx`/`.csv` watch export, and
POST /api/workouts/sync -- an on-demand intervals.icu sync for the Log tab's
primary "Sync from watch" button (see `sync_workouts` below and
`app.sync.sync_on_demand`, shared with the coach chat's own `sync_workouts`
tool in `app.tools`).

This is the write half of the seam `plan.py` reads through: everything goes
via `make_store(settings)` (`FileStore` locally, `DbStore` in prod behind
`STORE_BACKEND=db`) so a workout logged here reaches the live coach with no
redeploy. The server assigns `id` (uuid4), `athlete_id` (from the athlete's
own profile) and `schema_version`. Input is validated by constructing the
pydantic `Workout` model directly (never hand-computed) -- a
`pydantic.ValidationError` becomes a 422 with the app's standard
`{"error": ...}` shape (same `HTTPException` -> `StarletteHTTPException`
handler `app.main` already installs for every other route).

Two-step upload (Phase 3, "make .fit upload actually reachable by the
athlete"): `POST /api/workouts/ingest` parses an uploaded file **in memory**
and returns the resulting `WorkoutDraft` (including `warnings`) WITHOUT
saving a `Workout` record -- a parsed file can be wrong (a kayak mapped to
cross_train; a bad date) and RPE is never knowable from the file, so
auto-saving would risk silently corrupting the athlete's training log. The
PWA renders the draft as a review card, the athlete adds RPE/notes and
confirms, and only THEN does it call this same `POST /api/workouts` below --
with `source` set to the draft's real source (`fit`/`tcx`/`csv`), not a
fabricated "manual". `source` is therefore no longer server-hardcoded; it's
client-settable but restricted to `_CLIENT_SETTABLE_SOURCES` (excludes
`coach_text`, which is still CLI/skill-only -- see `_cmd_ingest` in
`engine/swim_coach/cli.py`).

Even though the ingest step itself doesn't save a `Workout`, it DOES run the
same enrichment `swim_coach.cli`'s `ingest --save` does -- a durable raw-file
copy (`FileStore.save_raw_file`), a time-series sidecar when the parser
produced one (`FileStore.save_series`), and `swim_coach.analytics.
compute_analytics` -- and folds `raw_ref`/`series_ref`/`analytics` into the
returned draft. `web/src/forms.js`'s `logFormFromDraft` carries those fields
through the review form, so the confirm-time `POST /api/workouts` call below
(which passes arbitrary draft fields straight into the `Workout` model)
persists a workout with the exact same laps/pauses/analytics an equivalent
CLI ingest would have produced -- a web-uploaded .fit is never a
second-class citizen next to one ingested on Andrew's machine.
"""

from __future__ import annotations

import shutil
import tempfile
import time
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from pydantic import ValidationError
from swim_coach.load import estimate_hr_max
from swim_coach.models import Session, Workout, visible_workout_chat
from swim_coach.quality import match_workout_to_session, workout_quality
from swim_coach.parse_files import PARSERS_BY_EXTENSION

from app.auth import Principal, require_auth, resolve_athlete
from app.load_helpers import workout_load_au
from app.routes.coach import _iso_week_date_range
from app.enrich import enrich_draft
from app.etag import make_etag, respond_with_etag
from app.logging_config import get_logger
from app.store_factory import make_store
from app.sync import ON_DEMAND_SYNC_WINDOW_DAYS, sync_on_demand
from app.tools import build_tool_handlers

router = APIRouter()
log = get_logger("app.routes.workouts")

# Fields the server assigns itself -- stripped from the client payload before
# constructing the model so a client-supplied value can never collide with
# (or spoof) an id/athlete_id/schema_version.
_SERVER_ASSIGNED_FIELDS = {"id", "athlete_id", "schema_version"}

# `source` isn't server-assigned any more (see module docstring) but it also
# isn't a free-for-all -- "coach_text" is only ever produced by the
# CLI/skill ingest path, never by a client of this JSON endpoint, so it's
# deliberately excluded here even though `Workout.source` accepts it as a
# valid Literal value.
_CLIENT_SETTABLE_SOURCES = {"manual", "fit", "tcx", "csv"}

# Module constant so it's a one-line change if a real .fit ever needs more --
# Garmin/watch exports for a single session are typically well under 1 MB;
# 10 MB is generous headroom while still bounding memory use per upload
# (the whole file is read into memory -- see ingest_workout below).
_MAX_UPLOAD_BYTES = 10 * 1024 * 1024

# A5: PATCH /api/workouts/{workout_id} is a narrow after-the-fact correction
# surface, not a general update endpoint -- only these fields are ever
# accepted from the client, everything else in the payload is silently
# dropped. Same allowlist style as _CLIENT_SETTABLE_SOURCES above (accept a
# named set, not "everything except a denylist" like routes/athlete.py's
# _SERVER_OWNED_FIELDS -- Workout has far more fields where a stray
# client-supplied value would be far more consequential than on Athlete).
# `chat_ai_muted` (IDEA 016): the athlete's own manual mute/unmute toggle for
# her workout's chat thread -- a plain boolean flip, same "deterministic
# switch, not a field the client can otherwise corrupt" reasoning as
# rpe/notes. `chat_messages` itself is deliberately NOT here: it's an
# append-only log with its own dedicated write path (app.routes.chat's
# persistence hook, app.routes.coach's human-coach send route), never a
# bulk client overwrite.
# `section_notes`: label -> text (<= 280 chars each, enforced by the Workout model), REPLACING the
# stored map; a blank text deletes that section's note.
_PATCHABLE_WORKOUT_FIELDS = {"rpe", "notes", "chat_ai_muted", "section_notes"}


def athlete_view_dump(workout: Workout) -> dict:
    """`workout` as JSON for the athlete: coach-only chat messages (a human coach's private "Ask AI
    coach" exchange) are stripped. EVERY athlete-facing serialization of a Workout goes through here."""
    return {
        **workout.model_dump(mode="json", exclude={"chat_messages"}),
        "chat_messages": [m.model_dump(mode="json") for m in visible_workout_chat(workout.chat_messages)],
    }


def _attach_load(
    workout: Workout, *, profile: Any, hr_max: float | None, wellness: list[Any]
) -> dict:
    """D2, HR-TRIMP follow-up: attach `load_au`/`load_tier` to `workout`'s
    JSON representation via `app.load_helpers.workout_load_au` -- the same
    shared computation `tools.py`'s `get_workouts` tool and `context.py`'s
    `render_focused_workout` use, so every surface reports the identical
    number for a given workout. `hr_max` is passed in (callers compute it
    once from the athlete's FULL workout history, not per-workout -- it's
    the same estimate regardless of which workout is being scored);
    `hr_rest`/`lthr_bpm`-driven normalization happen inside
    `workout_load_au`/`session_load` themselves. Never persisted on the
    `Workout` model -- response-only, computed fresh every call.
    """
    load_au, load_tier = workout_load_au(workout, athlete=profile, hr_max=hr_max, wellness=wellness)
    return {**athlete_view_dump(workout), "load_au": load_au, "load_tier": load_tier}


def _scored_quality(store: Any, slug: str, profile: Any, workouts: list[Workout]) -> dict[str, dict]:
    """`workout_quality` (incl. the execution score) for each workout whose interval analysis was
    matched to its prescription -- the only ones with something to score. Loads only the plan weeks
    overlapping those workouts' dates. Keyed by workout id (str)."""
    scorable = [
        w for w in workouts
        if w.analytics is not None and w.analytics.intervals is not None
        and w.analytics.intervals.matched_to_prescription
    ]
    if not scorable:
        return {}
    lo = min(w.date for w in scorable) - timedelta(days=1)
    hi = max(w.date for w in scorable) + timedelta(days=1)
    sessions: list[Session] = []
    for iso_week in store.list_week_ids(slug):
        start, end = _iso_week_date_range(iso_week)
        if end < lo or start > hi:
            continue
        week = store.load_week(slug, iso_week)
        if week is not None:
            sessions.extend(week.sessions)
    return {
        str(w.id): workout_quality(
            w, match_workout_to_session(w, sessions, other_workouts=workouts), athlete=profile
        ).model_dump(mode="json")
        for w in scorable
    }


@router.post("/api/workouts")
async def create_workout(
    payload: dict[str, Any],
    request: Request,
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> dict:
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    try:
        profile = store.load_athlete(athlete)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"no such athlete: {athlete}") from exc

    client_fields = {k: v for k, v in payload.items() if k not in _SERVER_ASSIGNED_FIELDS}
    source = client_fields.pop("source", None) or "manual"
    if source not in _CLIENT_SETTABLE_SOURCES:
        raise HTTPException(
            status_code=422,
            detail=f"source must be one of {sorted(_CLIENT_SETTABLE_SOURCES)}",
        )

    try:
        workout = Workout(
            id=uuid4(),
            athlete_id=profile.id,
            schema_version=1,
            source=source,
            **client_fields,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    store.save_workout(athlete, workout)
    # D2: attach the same load_au/load_tier every GET /api/workouts row gets
    # (see list_workouts below) so a freshly-saved workout's response is
    # never missing the field a subsequent list fetch would show. One extra
    # list_workouts/list_wellness call per save (needed for hr_max/hr_rest,
    # see _attach_load) -- an accepted, small added cost on every single
    # workout save, same "one connection per operation" cost profile
    # store_db.py's own module docstring already accepts for this
    # single-athlete-app design.
    return _workout_with_load(store, athlete, profile, workout)


def _workout_with_load(store: Any, athlete: str, profile: Any, workout: Workout) -> dict:
    """`workout` as JSON with `load_au`/`load_tier` (hr_max from the athlete's full history)."""
    hr_max = estimate_hr_max(store.list_workouts(athlete))
    return _attach_load(workout, profile=profile, hr_max=hr_max, wellness=store.list_wellness(athlete))


@router.patch("/api/workouts/{workout_id}")
async def patch_workout(
    workout_id: UUID,
    payload: dict[str, Any],
    request: Request,
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> dict:
    """Correct a previously logged workout's `rpe`/`notes` -- the two fields
    an athlete realistically edits after the fact (a forgotten sRPE survey
    answered late, a typo in notes). Same slug-scoped
    load-merge-revalidate-save shape as routes/athlete.py's `PATCH
    /api/athlete`, but an allowlist (only `rpe`/`notes` accepted) rather
    than that route's denylist -- see `_PATCHABLE_WORKOUT_FIELDS`'s comment
    for why. Reuses `store.save_workout` (no narrow `update_workout_rpe`
    method) -- see that method's own docstring, which already documents
    this exact "correcting a previously logged workout's notes/rpe" use.
    """
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    try:
        store.load_athlete(athlete)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"no such athlete: {athlete}") from exc

    current = store.get_workout(athlete, workout_id)
    if current is None:
        raise HTTPException(status_code=404, detail=f"no such workout: {workout_id}")

    client_fields = {k: v for k, v in payload.items() if k in _PATCHABLE_WORKOUT_FIELDS}
    merged = {**current.model_dump(mode="json"), **client_fields}

    try:
        updated = Workout(**merged)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    store.save_workout(athlete, updated)
    return athlete_view_dump(updated)


@router.post("/api/workouts/{workout_id}/kind")
async def set_workout_kind(
    workout_id: UUID,
    payload: dict[str, Any],
    request: Request,
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> dict:
    """Retag a workout's kind (workout / race / free_ride / opener / warmup): sets
    `kind_override` and re-runs the analysis under it; `discipline` (stored as
    `discipline_override`) may be sent with
    or instead of `kind` -- the `set_workout_kind` chat tool's own
    handler, so the PWA control and the coach behave identically. Returns the updated workout
    (with load), like `POST /api/workouts`."""
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    try:
        profile = store.load_athlete(athlete)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"no such athlete: {athlete}") from exc
    if store.get_workout(athlete, workout_id) is None:
        raise HTTPException(status_code=404, detail=f"no such workout: {workout_id}")

    handlers = build_tool_handlers(store, slug=athlete, expert_mode=False)
    result = handlers["set_workout_kind"](
        {"workout_id": str(workout_id), "kind": payload.get("kind"), "discipline": payload.get("discipline")}
    )
    if "error" in result:
        raise HTTPException(status_code=422, detail=result["error"])
    updated = store.get_workout(athlete, workout_id)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"no such workout: {workout_id}")
    return _workout_with_load(store, athlete, profile, updated)


@router.post("/api/workouts/{workout_id}/race-start")
async def set_workout_race_start(
    workout_id: UUID,
    payload: dict[str, Any],
    request: Request,
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> dict:
    """Set (or clear, with a null `race_start`) the race-start override of a one-file warm-up +
    race ride and re-run its analysis -- the `set_race_start` chat tool's own handler, so the PWA
    control and the coach behave identically. Returns the updated workout (with load)."""
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    try:
        profile = store.load_athlete(athlete)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"no such athlete: {athlete}") from exc
    if store.get_workout(athlete, workout_id) is None:
        raise HTTPException(status_code=404, detail=f"no such workout: {workout_id}")

    handlers = build_tool_handlers(store, slug=athlete, expert_mode=False)
    result = handlers["set_race_start"]({"workout_id": str(workout_id), "race_start": payload.get("race_start")})
    if "error" in result:
        raise HTTPException(status_code=422, detail=result["error"])
    updated = store.get_workout(athlete, workout_id)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"no such workout: {workout_id}")
    return _workout_with_load(store, athlete, profile, updated)


@router.post("/api/workouts/{workout_id}/section-splits")
async def set_workout_section_splits(
    workout_id: UUID,
    payload: dict[str, Any],
    request: Request,
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> dict:
    """Split course sections into 2..4 equal-distance parts and re-run the analysis -- the
    `set_section_splits` handler. The body's `splits` map REPLACES the stored one (the PWA always sends
    the full desired map; `{}` clears it). Returns the updated workout (with load)."""
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    try:
        profile = store.load_athlete(athlete)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"no such athlete: {athlete}") from exc
    if store.get_workout(athlete, workout_id) is None:
        raise HTTPException(status_code=404, detail=f"no such workout: {workout_id}")

    handlers = build_tool_handlers(store, slug=athlete, expert_mode=False)
    result = handlers["set_section_splits"]({"workout_id": str(workout_id), "splits": payload.get("splits", {})})
    if "error" in result:
        raise HTTPException(status_code=422, detail=result["error"])
    updated = store.get_workout(athlete, workout_id)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"no such workout: {workout_id}")
    return _workout_with_load(store, athlete, profile, updated)


@router.get("/api/workouts/{workout_id}/sections")
async def get_workout_sections(
    workout_id: UUID,
    request: Request,
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> dict:
    """The drill-down map data for a race's course sections (`section_detail`): the lap outline and,
    per section label, every lap's 1 Hz points and graded pieces. Lazy like `/pacing`: computed from
    the stored series on request, never part of the list payload. Same error shape as `/pacing`."""
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    handlers = build_tool_handlers(store, slug=athlete, expert_mode=False)
    result = handlers["get_section_detail"]({"workout_id": str(workout_id)})
    if "error" in result:
        status = 404 if "no workout matching id" in result["error"] else 422
        raise HTTPException(status_code=status, detail=result["error"])
    return result


@router.get("/api/workouts/{workout_id}/pacing")
async def get_workout_pacing(
    workout_id: UUID,
    request: Request,
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> dict:
    """Bike-only GPS-lap/race-phase analysis for one workout -- the same
    `analyze_laps` (over the canonical laps) and `split_race_phases` output the coach's own
    `get_ride_pacing` chat tool returns, exposed as a plain REST read so the
    PWA can show it directly on a race activity's detail view (Andrew,
    2026-09-22) rather than the athlete having to ask the coach for it.

    Deliberately NOT folded into `GET /api/workouts`'s list response: this
    is real compute over a workout's full time-series (not a stored field),
    so it's fetched lazily, one workout at a time, only when its detail
    view actually needs it. Reuses `build_tool_handlers`'s `get_ride_pacing`
    handler verbatim (same convention as routes/feedback.py's own reuse of
    `build_tool_handlers`) rather than re-implementing its lookup/error
    shape a second time -- an error result (unknown id, wrong sport, no
    series) comes back with the SAME `{"error": ...}` shape whether the
    coach or the PWA asked for it.
    """
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    handlers = build_tool_handlers(store, slug=athlete, expert_mode=False)
    result = handlers["get_ride_pacing"]({"workout_id": str(workout_id)})
    if "error" in result:
        # "no such workout" is a real 404; a wrong sport or no series data is a real workout that
        # just can't be analyzed this way -- 422, same "row exists, request is what's invalid" split
        # patch_workout already uses above.
        status = 404 if "no workout matching id" in result["error"] else 422
        raise HTTPException(status_code=status, detail=result["error"])
    return result


@router.post("/api/workouts/sync")
async def sync_workouts(
    request: Request,
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> dict:
    """The Log tab's primary "Sync from watch" button: runs the same
    on-demand intervals.icu sync the coach chat's `sync_workouts` tool uses
    (`app.sync.sync_on_demand`, a small 2-day trailing window -- see that
    function's docstring) for the given athlete right now, rather than
    waiting for the scheduled sync job.

    Returns plain counts: `{"listed", "new", "saved", "failed"}`. If
    `INTERVALS_SYNC_CONFIG` is absent, malformed, or simply doesn't list this
    athlete, returns 409 with a clear `{"error": ...}` -- never a 500, since
    "sync isn't set up yet" is an expected, athlete-facing state, not a
    server fault.
    """
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    try:
        store.load_athlete(athlete)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"no such athlete: {athlete}") from exc

    result = sync_on_demand(store, athlete, window_days=ON_DEMAND_SYNC_WINDOW_DAYS)
    if "error" in result:
        log.warn("workouts.sync_not_configured", athlete=athlete)
        raise HTTPException(status_code=409, detail=result["error"])

    log.info(
        "workouts.sync_completed",
        athlete=athlete,
        listed=result["listed"],
        new=result["new"],
        saved=result["saved"],
        failed=result["failed"],
    )
    return result


@router.post("/api/workouts/ingest")
async def ingest_workout(
    request: Request,
    file: UploadFile = File(...),
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> dict:
    """Parses an uploaded `.fit`/`.tcx`/`.csv` file, enriches it exactly like
    `swim_coach.cli`'s `ingest` command does, and returns the resulting
    `WorkoutDraft` as JSON. Never saves a `Workout` record -- see module
    docstring for the two-step upload/review/confirm rationale, and for why
    the enrichment (raw-file copy, series sidecar, analytics) still happens
    here rather than waiting for confirm.

    Validation at the boundary, in order: auth -> known athlete -> extension
    allowlist (case-insensitive, matched off the client-supplied filename --
    never used as a filesystem path, only to look up an extension) -> size
    cap -> non-empty -> parse. The raw file is written into a dedicated temp
    directory (rather than `NamedTemporaryFile`) under its own basename --
    `parse_fit`/`parse_tcx`/`parse_csv` need a real path (fitdecode in
    particular seeks), and `store.save_raw_file` copies by path too, so
    giving the temp file the athlete's own (sanitized) filename means the
    durable copy under `athletes/<slug>/logs/files/` is one a human can
    recognize, the same way a CLI ingest's copy is. The temp directory is
    always removed in a `finally`, even on parse/enrichment failure.
    """
    start = time.monotonic()
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    try:
        store.load_athlete(athlete)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"no such athlete: {athlete}") from exc

    filename = file.filename or ""
    ext = Path(filename).suffix.lower()
    parser_fn = PARSERS_BY_EXTENSION.get(ext)
    if parser_fn is None:
        raise HTTPException(
            status_code=415,
            detail=f"unsupported file extension {ext!r}; expected one of {sorted(PARSERS_BY_EXTENSION)}",
        )

    contents = await file.read()
    if len(contents) > _MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"file too large; max {_MAX_UPLOAD_BYTES // (1024 * 1024)} MB",
        )
    if not contents:
        raise HTTPException(status_code=400, detail="uploaded file is empty")

    # `Path(...).name` drops any directory components a hostile filename
    # might carry, matching the "never used as a filesystem path" property
    # the extension lookup above already relies on.
    safe_name = Path(filename).name or f"upload{ext}"
    tmp_dir = Path(tempfile.mkdtemp(prefix="swimcoach-ingest-"))
    tmp_path = tmp_dir / safe_name
    try:
        tmp_path.write_bytes(contents)
        try:
            draft = parser_fn(tmp_path)
        except Exception as exc:  # noqa: BLE001 - parse_files' parsers are best-effort
            # against real-world exports and have only ever been validated
            # against two real files (see parse_files.py's module docstring and
            # the PR that added this route) -- a malformed/unexpected file must
            # come back as a clean, specific 4xx, never a raw traceback and
            # never a generic 500. File contents/GPS data are never logged, only
            # the failure and the extension.
            log.warn(
                "workouts.ingest_parse_failed",
                athlete=athlete,
                ext=ext,
                error=str(exc),
            )
            raise HTTPException(status_code=422, detail=f"could not parse {filename or 'file'}: {exc}") from exc

        # Mirror `_cmd_ingest`'s save path (engine/swim_coach/cli.py) so an
        # uploaded .fit gets the same durable raw-file copy, series sidecar,
        # and derived analytics a CLI ingest gets -- computed once here so
        # `POST /api/workouts` (confirm) doesn't need the original bytes
        # again, since the browser's file input can't hand them back.
        # `enrich_draft` (app/enrich.py) is shared with backend/app/sync.py
        # (the intervals.icu auto-sync job) so both paths enrich identically.
        try:
            enrich_draft(draft, store=store, athlete=athlete, tmp_path=tmp_path)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    draft_dump = draft.model_dump(mode="json")
    # `series` (a per-record time-series payload -- thousands of samples for
    # a multi-hour .fit) is never returned over the wire, same convention as
    # cli.py's `ingest` command -- it's already been persisted to the series
    # sidecar above (series_ref) and would otherwise dwarf every other field
    # in this response.
    draft_dump.pop("series", None)

    duration_ms = round((time.monotonic() - start) * 1000, 2)
    log.info(
        "workouts.ingest_parsed",
        athlete=athlete,
        ext=ext,
        sport=draft.sport,
        distance_m=draft.distance_m,
        duration_min=draft.duration_min,
        warning_count=len(draft.warnings),
        has_analytics=draft.analytics is not None,
        duration_ms=duration_ms,
    )
    return draft_dump


@router.get("/api/workouts")
async def list_workouts(
    request: Request,
    athlete: str | None = Query(None),
    principal: Principal = Depends(require_auth),
) -> Response:
    settings = request.app.state.settings
    athlete = resolve_athlete(principal, athlete)
    store = make_store(settings)
    etag = make_etag(store, principal, athlete, "workouts")
    return respond_with_etag(request, etag, lambda: _build_workout_list(store, athlete))


def _build_workout_list(store: Any, athlete: str) -> list[dict]:
    try:
        profile = store.load_athlete(athlete)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"no such athlete: {athlete}") from exc

    workouts = store.list_workouts(athlete)
    # D2: attach load_au/load_tier per workout via _attach_load (see its
    # docstring) -- hr_max is computed once from this same already-fetched
    # `workouts` list (it's one estimate for the whole athlete, not
    # per-workout), so this route pays no extra store round-trip beyond
    # the wellness fetch tier 2 needs.
    wellness = store.list_wellness(athlete)
    hr_max = estimate_hr_max(workouts)
    quality = _scored_quality(store, athlete, profile, workouts)
    rows = [_attach_load(w, profile=profile, hr_max=hr_max, wellness=wellness) for w in workouts]
    for row in rows:
        if row["id"] in quality:
            row["quality"] = quality[row["id"]]
    return rows
