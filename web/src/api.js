// Network layer for the Phase-2 backend: coach chat plus the write/list
// endpoints for workouts and wellness check-ins. `streamChat` does real
// streaming I/O so it isn't unit-tested directly -- e2e tests mock `fetch`
// at the browser level instead; the one piece of its real logic (parsing
// the `text/event-stream` body) is factored out to sse.js's
// `feedSSEBuffer`, which *is* unit-tested. The non-streaming
// `apiRequest`-based functions below (`postWorkout`/`listWorkouts`/
// `postWellness`/`listWellness`) are simple enough (one fetch, one JSON
// body) to unit-test directly against a mocked `global.fetch` -- see
// tests/unit/api.test.js.
//
// Deliberately uses fetch + a streaming body reader for chat, not
// EventSource -- EventSource can't send a POST body or an Authorization
// header, and the chat endpoint needs both.

import log from './log.js';
import { feedSSEBuffer } from './sse.js';

const TERMINAL_EVENT_TYPES = new Set(['done', 'refusal', 'error']);

/**
 * Streams one /api/chat turn. Calls `onEvent(event)` for every parsed SSE
 * event in arrival order (see backend app/claude.py for the event union:
 * text / tool_use / done / refusal / error). Network failures and non-2xx
 * responses (auth failure, rate limit, 500s -- these come back as a plain
 * JSON `{error}` body, never as SSE, since the stream never starts) are
 * normalized into a single synthetic `{type:'error', error}` event so
 * callers only ever need one error-handling path.
 *
 * `workoutId`, when given (the workout detail view's embedded scoped chat),
 * rides along as `workout_id` -- the backend injects that workout's full
 * detail into the per-request context (see backend/app/routes/chat.py).
 * Omitted entirely for the ordinary Coach tab so its request body is
 * byte-identical to before this feature existed.
 *
 * `endpoint` (coach-ai-planning build) defaults to `/api/chat` -- the roster's "Ask the AI
 * coach" panel (main.js's handleSendRosterChat) passes `/api/coach/athletes/<slug>/chat`
 * instead, the coach-mode counterpart backend/app/routes/coach.py's `coach_chat` exposes,
 * sharing this exact same streaming contract (routes/chat.py's `stream_chat_response`).
 */
export async function streamChat({
  baseUrl, token, athlete, message, history, expertMode, workoutId, sessionId, endpoint = '/api/chat', onEvent, signal,
}) {
  let response;
  try {
    response = await fetch(`${baseUrl}${endpoint}`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        message, history, athlete, expert_mode: !!expertMode,
        ...(workoutId ? { workout_id: workoutId } : {}),
        ...(sessionId ? { session_id: sessionId } : {}),
      }),
      signal,
    });
  } catch (err) {
    log.error('chat.request_failed', { error: err.message });
    onEvent({ type: 'error', error: 'Could not reach the coach backend. Check your connection and Settings.' });
    return;
  }

  if (!response.ok) {
    const message2 = await safeErrorMessage(response);
    log.error('chat.response_not_ok', { status: response.status, error: message2 });
    // `status` rides along so main.js can tell a 401 (session token no
    // longer valid -- there's no refresh endpoint, see identity.js) apart
    // from every other failure and route back to the sign-in gate instead
    // of just showing an in-chat error bubble.
    onEvent({ type: 'error', error: message2, status: response.status });
    return;
  }

  if (!response.body) {
    // Environments without a streaming body reader (rare) -- fall back to
    // treating the whole response as unusable rather than hanging forever.
    onEvent({ type: 'error', error: 'Streaming is not supported in this browser.' });
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let terminal = false;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const chunk = decoder.decode(value, { stream: true });
      const fed = feedSSEBuffer(buffer, chunk);
      buffer = fed.remainder;
      for (const event of fed.events) {
        if (TERMINAL_EVENT_TYPES.has(event.type)) terminal = true;
        onEvent(event);
      }
    }
    if (!terminal) {
      log.warn('chat.stream_closed_without_terminal_event', {});
      onEvent({ type: 'error', error: 'Connection closed before the reply finished.' });
    }
  } catch (err) {
    if (err.name === 'AbortError') return;
    log.error('chat.stream_read_failed', { error: err.message });
    onEvent({ type: 'error', error: 'Lost connection mid-reply.' });
  }
}

async function safeErrorMessage(response) {
  try {
    const body = await response.json();
    if (typeof body?.error === 'string') return body.error;
  } catch {
    // non-JSON error body -- fall through to the generic status-based message
  }
  if (response.status === 401) return 'Backend rejected the token -- check Settings.';
  if (response.status === 429) return 'Too many messages -- wait a moment and try again.';
  return `Backend error (${response.status}).`;
}

/**
 * Shared plumbing for the (non-streaming) write/list endpoints below.
 * Normalizes every failure mode (network failure, non-2xx, unparsable body)
 * into `{ ok: false, error }` so callers only ever need one branch. Success
 * returns `{ ok: true, data }`.
 */
async function apiRequest({ baseUrl, token, path, method = 'GET', body }) {
  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
  } catch (err) {
    log.error('api.request_failed', { path, error: err.message });
    return { ok: false, error: 'Could not reach the coach backend. Check your connection and Settings.' };
  }

  if (!response.ok) {
    const message = await safeErrorMessage(response);
    log.error('api.response_not_ok', { path, status: response.status, error: message });
    // `status` rides along so main.js can single out a 401 (session token
    // no longer valid) and treat it as "session expired" -- see
    // handleUnauthorized in main.js.
    return { ok: false, error: message, status: response.status };
  }

  try {
    const data = await response.json();
    return { ok: true, data };
  } catch (err) {
    log.error('api.parse_failed', { path, error: err.message });
    return { ok: false, error: 'Unexpected response from backend.', status: response.status };
  }
}

/**
 * POST {baseUrl}/api/workouts/ingest?athlete=<slug> -- multipart upload of a
 * .fit/.tcx/.csv watch export. The backend parses it *in memory* and
 * returns the resulting WorkoutDraft (including `warnings`); it never saves
 * anything (see forms.js's `logFormFromDraft` and main.js's
 * `handleSubmitLog` for the separate confirm step that actually persists it
 * via `postWorkout`, with `source` carried through from the draft).
 *
 * Deliberately not built on the shared `apiRequest` helper above: that
 * helper always sends a JSON body with an explicit `Content-Type:
 * application/json` header, but a multipart upload needs the browser to set
 * `Content-Type: multipart/form-data; boundary=...` itself from the
 * FormData body -- setting it manually breaks the boundary. Error handling
 * (network failure / non-2xx / unparsable body) mirrors `apiRequest`'s same
 * three-branch normalization so callers get the same `{ok, error}` /
 * `{ok, data}` shape either way.
 */
export async function uploadWorkoutFile({ baseUrl, token, athlete = 'renee', file }) {
  const path = `/api/workouts/ingest?athlete=${encodeURIComponent(athlete)}`;
  const formData = new FormData();
  formData.append('file', file);

  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
    });
  } catch (err) {
    log.error('api.upload_failed', { path, error: err.message });
    return { ok: false, error: 'Could not reach the coach backend. Check your connection and Settings.' };
  }

  if (!response.ok) {
    const message = await safeErrorMessage(response);
    log.error('api.response_not_ok', { path, status: response.status, error: message });
    return { ok: false, error: message, status: response.status };
  }

  try {
    const data = await response.json();
    return { ok: true, data };
  } catch (err) {
    log.error('api.parse_failed', { path, error: err.message });
    return { ok: false, error: 'Unexpected response from backend.', status: response.status };
  }
}

/** POST {baseUrl}/api/workouts?athlete=<slug> -- logs a completed workout. */
export async function postWorkout({ baseUrl, token, athlete = 'renee', payload }) {
  return apiRequest({
    baseUrl, token, path: `/api/workouts?athlete=${encodeURIComponent(athlete)}`, method: 'POST', body: payload,
  });
}

/** GET {baseUrl}/api/workouts?athlete=<slug> -- lists logged workouts. */
export async function listWorkouts({ baseUrl, token, athlete = 'renee' }) {
  return apiRequest({ baseUrl, token, path: `/api/workouts?athlete=${encodeURIComponent(athlete)}` });
}

/** PATCH {baseUrl}/api/workouts/{workoutId}?athlete=<slug> -- corrects a
 * previously logged workout's rpe/notes after the fact (A6b's RPE editor;
 * see backend/app/routes/workouts.py's patch_workout, which only ever
 * accepts those two fields). Same shape as patchAthlete above. */
export async function patchWorkout({
  baseUrl, token, athlete, workoutId, payload,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/workouts/${encodeURIComponent(workoutId)}?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: payload,
  });
}

/** POST {baseUrl}/api/workouts/sync?athlete=<slug> -- the Log tab's primary
 * "Sync from watch" button. Runs an on-demand intervals.icu sync for the
 * athlete and returns `{ listed, new, saved, failed }` on success. If sync
 * isn't set up for this athlete, the backend returns 409 with a
 * `{error}` body -- surfaced through the same `{ ok: false, error }` shape
 * apiRequest already normalizes every other failure into, so main.js only
 * needs one branch. */
/** POST {baseUrl}/api/sessions/{id}/push-intervals?athlete=<slug> -- pushes
 * one planned session to the athlete's intervals.icu calendar, which
 * intervals.icu's own Garmin Connect integration then forwards to the watch
 * (see backend/app/garmin_push.py). Unlike `downloadGarminFit`, which needs
 * a bespoke blob fetch, this returns ordinary JSON, so it goes through the
 * shared `apiRequest` helper like `syncWorkouts` does -- including the 409
 * the backend returns when intervals.icu isn't configured for this athlete,
 * normalized into the same `{ ok: false, error }` shape as every other
 * failure so main.js needs only one branch. */
export async function pushSessionToIntervals({ baseUrl, token, athlete = 'renee', sessionId }) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/sessions/${encodeURIComponent(sessionId)}/push-intervals?athlete=${encodeURIComponent(athlete)}`,
    method: 'POST',
  });
}

export async function syncWorkouts({ baseUrl, token, athlete = 'renee' }) {
  return apiRequest({
    baseUrl, token, path: `/api/workouts/sync?athlete=${encodeURIComponent(athlete)}`, method: 'POST',
  });
}

/** GET {baseUrl}/api/wellness?athlete=<slug> -- lists logged check-ins
 * (wellness itself is auto-synced from intervals.icu; there's no manual-
 * entry UI in the PWA -- see ROADMAP.md's tab-consolidation note). */
export async function listWellness({ baseUrl, token, athlete = 'renee' }) {
  return apiRequest({ baseUrl, token, path: `/api/wellness?athlete=${encodeURIComponent(athlete)}` });
}

/** GET {baseUrl}/api/feedback?athlete=<slug> -- lists the durable feedback
 * log (most recent first), including the coach's auto-logged research
 * questions. */
export async function listFeedback({ baseUrl, token, athlete = 'renee' }) {
  return apiRequest({ baseUrl, token, path: `/api/feedback?athlete=${encodeURIComponent(athlete)}` });
}

// --- Resources tab: research-library review cards ---------------------------
// backend/app/routes/library.py. Card content (summary/recommendation) is
// authored YAML; everything else (confidence, tags, reviewed/stale flags,
// latest_review) is derived server-side -- see that route's own docstring.

/** GET {baseUrl}/api/library/cards?athlete=<slug> -- every review card the
 * athlete's own sport scope may see. */
export async function listLibraryCards({ baseUrl, token, athlete = 'renee' }) {
  return apiRequest({ baseUrl, token, path: `/api/library/cards?athlete=${encodeURIComponent(athlete)}` });
}

/** GET {baseUrl}/api/library/files/<name>?athlete=<slug> -- one topic file's
 * full markdown, for the "read full section" jump-to-anchor flow. */
export async function fetchLibraryFile({ baseUrl, token, athlete = 'renee', name }) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/library/files/${encodeURIComponent(name)}?athlete=${encodeURIComponent(athlete)}`,
  });
}

/** POST {baseUrl}/api/library/reviews?athlete=<slug> -- admin-only: records
 * an accept/flag decision on a review card (server-side-enforced; see
 * app/auth.py's require_library_admin). `note` is required when flagging. */
export async function submitLibraryReview({
  baseUrl, token, athlete = 'renee', file, section, contentHash, decision, note,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/library/reviews?athlete=${encodeURIComponent(athlete)}`,
    method: 'POST',
    body: {
      file,
      section,
      content_hash: contentHash,
      decision,
      ...(note ? { note } : {}),
    },
  });
}

// --- Coach-mode Q&A (session/workout-scoped "ask the coach") ---------------
// POST {baseUrl}/api/feedback/questions?athlete=<slug> -- the one-shot AI
// Q&A endpoint (backend/app/routes/feedback.py's ask_question), distinct
// from streamChat's ordinary multi-turn /api/chat: no `history`, no SSE, and
// the answer is persisted as a durable `Feedback` row (`type="question"`)
// rather than an ephemeral chat turn -- so it keeps showing up on this
// session/workout (views.js's renderAskCoachSection) and on the athlete's
// own Feedback tab (renderFeedbackTab) after she navigates away. The route
// requires EXACTLY one of `workout_id` or `session_date`+`session_sport`
// (422 on both-or-neither) -- these two functions are this file's two
// distinct callers of that one endpoint, one per linkage kind, mirroring
// `fetchCoachWorkouts`/`fetchCoachFeedback` being separate named functions
// over the same coach.py module rather than one generic call.

/** Asks a question about a specific completed Workout (the workout-detail
 * view's Ask-the-coach section -- replaces the old, explicitly non-
 * functional `renderCoachConversationPlaceholder` stub with the real thing
 * it was gesturing at). Same endpoint/shape as `askAboutSession` above,
 * just the other linkage kind. */
export async function askAboutWorkout({
  baseUrl, token, athlete = 'renee', workoutId, body,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/feedback/questions?athlete=${encodeURIComponent(athlete)}`,
    method: 'POST',
    body: { workout_id: workoutId, body },
  });
}

/** GET {baseUrl}/api/plan?athlete=<slug> -- the live per-athlete plan. Used
 * by the Plan tab instead of the static baked data/<slug>.json now that the
 * athlete comes from the signed-in identity (src/identity.js) rather than a
 * build-time default -- see main.js's loadPlan(). */
export async function fetchPlan({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/plan?athlete=${encodeURIComponent(athlete)}` });
}

/** GET {baseUrl}/api/plan/load?athlete=<slug> -- the athlete's own
 * CTL/ATL/TSB Banister training-load series (see
 * backend/app/routes/plan.py's `get_plan_load`, which calls straight into
 * `summarize_rollup`), for the Plan tab's training-load chart
 * (views.js's renderLoadChart). Self-access, same `?athlete=`/resolve_athlete
 * convention as `fetchPlan` above -- deliberately its own request rather
 * than folded into `fetchPlan`'s response, since the chart is the only
 * consumer of this field and the two are cached under this repo's
 * NetworkFirst service-worker strategy independently either way. */
export async function fetchPlanLoad({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/plan/load?athlete=${encodeURIComponent(athlete)}` });
}

/** GET {baseUrl}/api/athlete?athlete=<slug> -- fetches the athlete's own
 * profile, to prefill the Settings tab's profile-edit form. Also carries
 * `race_debriefs` (main.js's loadRaceDebriefs reads that field off this
 * same response -- no separate endpoint, see RaceDebrief in the engine). */
export async function getAthlete({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/athlete?athlete=${encodeURIComponent(athlete)}` });
}

/** POST {baseUrl}/api/workouts/{workoutId}/kind?athlete=<slug> -- retags a workout's kind
 * (workout / race / free_ride / opener / warmup); the backend stores the override and re-runs
 * the analysis under it (the same handler as the coach's `set_workout_kind` tool), then returns
 * the updated workout with its load. `skiTechnique` ('skate' | 'classic', xc_ski only) is a label
 * that can be sent alone and does not re-analyse. */
export async function postWorkoutKind({ baseUrl, token, athlete, workoutId, kind, skiTechnique }) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/workouts/${encodeURIComponent(workoutId)}/kind?athlete=${encodeURIComponent(athlete)}`,
    method: 'POST',
    body: { kind, ski_technique: skiTechnique },
  });
}

/** POST {baseUrl}/api/workouts/{workoutId}/race-start?athlete=<slug> -- sets (seconds on the
 * activity clock) or clears (null) the race-start override of a one-file warm-up + race ride;
 * the backend re-runs the analysis (the same handler as the coach's `set_race_start` tool) and
 * returns the updated workout with its load. */
export async function postWorkoutRaceStart({ baseUrl, token, athlete, workoutId, raceStartS }) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/workouts/${encodeURIComponent(workoutId)}/race-start?athlete=${encodeURIComponent(athlete)}`,
    method: 'POST',
    body: { race_start: raceStartS },
  });
}

/** GET {baseUrl}/api/workouts/{workoutId}/pacing?athlete=<slug> -- GPS-lap
 * detection + race-phase pacing split for one bike workout (Andrew,
 * 2026-09-22: the race activity's own detail view, not only through chat
 * -- see backend/app/routes/workouts.py's `get_workout_pacing`, which
 * reuses the coach's own `get_ride_pacing` tool). Real compute over the
 * full time-series, so main.js only calls this lazily, one workout at a
 * time, when a bike workout's detail view actually opens -- never folded
 * into the bulk workout list. A 404/422 (unknown id, wrong sport, no
 * series data) comes back as `{ ok: false, error }` like any other
 * apiRequest failure; the caller decides what "no pacing data" looks like. */
export async function fetchWorkoutPacing({ baseUrl, token, athlete, workoutId }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/workouts/${encodeURIComponent(workoutId)}/pacing?athlete=${encodeURIComponent(athlete)}`,
  });
}

/** GET {baseUrl}/api/workouts/{workoutId}/sections?athlete=<slug> -- the race view's section
 * drill-down data: the course outline plus, per section, its bounding box and every lap's
 * per-second points and pieces. Fetched lazily on the first drill-down open (never with the list). */
export async function fetchWorkoutSections({ baseUrl, token, athlete, workoutId }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/workouts/${encodeURIComponent(workoutId)}/sections?athlete=${encodeURIComponent(athlete)}`,
  });
}

/** POST {baseUrl}/api/workouts/{workoutId}/section-splits?athlete=<slug> -- splits long sections
 * into equal parts (`{ "C3": 3 }`); an empty map undoes every split. The backend re-runs the
 * analysis and returns the updated workout. */
export async function postWorkoutSectionSplits({
  baseUrl, token, athlete, workoutId, splits,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/workouts/${encodeURIComponent(workoutId)}/section-splits?athlete=${encodeURIComponent(athlete)}`,
    method: 'POST',
    body: { splits },
  });
}

/**
 * GET {baseUrl}/api/sessions/{sessionId}/garmin.fit?athlete=<slug> --
 * downloads a session's structured workout as a real Garmin .FIT file (see
 * backend/app/routes/garmin.py). Deliberately not built on the shared
 * `apiRequest` helper: that helper always parses the response body as JSON,
 * but a successful response here is binary (`application/vnd.ant.fit`), so
 * this calls `response.blob()` instead. A non-2xx response IS still JSON
 * either way (the backend's exception handlers always return `{error}`
 * bodies regardless of the route's own success content-type), so error
 * handling still normalizes to the same `{ok: false, error, status}` shape
 * every other function here uses -- `main.js`'s `handleUnauthorized` keeps
 * working unchanged against this function's result too.
 *
 * The filename on success comes from the response's `Content-Disposition`
 * header (the backend names it `<date>-<sport>.fit`) rather than being
 * constructed client-side, so the two never drift apart.
 */
export async function downloadGarminFit({ baseUrl, token, athlete = 'renee', sessionId }) {
  const path = `/api/sessions/${encodeURIComponent(sessionId)}/garmin.fit?athlete=${encodeURIComponent(athlete)}`;
  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch (err) {
    log.error('api.download_failed', { path, error: err.message });
    return { ok: false, error: 'Could not reach the coach backend. Check your connection and Settings.' };
  }

  if (!response.ok) {
    const message = await safeErrorMessage(response);
    log.error('api.response_not_ok', { path, status: response.status, error: message });
    return { ok: false, error: message, status: response.status };
  }

  try {
    const blob = await response.blob();
    const disposition = response.headers.get('content-disposition') || '';
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `${sessionId}.fit`;
    return { ok: true, blob, filename };
  } catch (err) {
    log.error('api.parse_failed', { path, error: err.message });
    return { ok: false, error: 'Unexpected response from backend.', status: response.status };
  }
}

// --- Bike geometry (backend/app/routes/bike_fit.py) ----------------------------------------
// Dated tape-measure snapshots; the engine computes every derived number and +/-.

/** GET {baseUrl}/api/bike-fit -- saved snapshots with derived values, defaults and the limits text. */
export async function listBikeFit({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/bike-fit?athlete=${encodeURIComponent(athlete)}` });
}

/** POST {baseUrl}/api/bike-fit -- saves a new snapshot (see bikeFit.js's serializeBikeFit). */
export async function saveBikeFit({ baseUrl, token, athlete, payload }) {
  return apiRequest({
    baseUrl, token, path: `/api/bike-fit?athlete=${encodeURIComponent(athlete)}`, method: 'POST', body: payload,
  });
}

/** GET {baseUrl}/api/bike-fit/compare -- difference table for two snapshots (ids). */
export async function compareBikeFit({ baseUrl, token, athlete, a, b }) {
  const q = `athlete=${encodeURIComponent(athlete)}&a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`;
  return apiRequest({ baseUrl, token, path: `/api/bike-fit/compare?${q}` });
}

/** PATCH {baseUrl}/api/bike-fit/{id} -- the only edit a snapshot allows: set or clear `retired`. */
export async function retireBikeFit({ baseUrl, token, athlete, id, retired }) {
  return apiRequest({
    baseUrl, token, path: `/api/bike-fit/${encodeURIComponent(id)}?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH', body: { retired },
  });
}

/** PATCH {baseUrl}/api/athlete?athlete=<slug> -- saves edited profile fields
 * (see forms.js's serializeProfileForm for the payload shape). */
export async function patchAthlete({ baseUrl, token, athlete, payload }) {
  return apiRequest({
    baseUrl, token, path: `/api/athlete?athlete=${encodeURIComponent(athlete)}`, method: 'PATCH', body: payload,
  });
}

// --- Coach mode (Phase 1): grants + coach-side roster view --------------
// See backend/app/routes/grants.py (athlete-side "who can coach me") and
// backend/app/routes/coach.py (coach-side "the athletes I coach"). Grants
// are self-access (?athlete=<slug>, resolve_athlete), the coach routes are
// path-segment-scoped with NO ?athlete= query param at all (resolved from
// the caller's own coach_for via resolve_coach_athlete) -- see coach.py's
// module doc comment for why those two access modes are kept separate.

/** GET {baseUrl}/api/me -- resolves the signed-in session's own identity,
 * including `coach_for` (the athlete slugs this session holds an active
 * coach grant for). Unlike POST /api/auth/google's response, this DOES
 * include coach_for -- see identity.js's signIn, which calls this once
 * right after exchanging the Google token to fill in that gap. */
export async function fetchMe({ baseUrl, token }) {
  return apiRequest({ baseUrl, token, path: '/api/me' });
}

/** POST {baseUrl}/api/grants?athlete=<athlete> -- grants coach access to
 * `coachSlug` over `athlete` (self-access: `athlete` must be the caller's
 * own slug, enforced server-side via resolve_athlete). */
export async function createGrant({
  baseUrl, token, athlete, coachSlug,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/grants?athlete=${encodeURIComponent(athlete)}`,
    method: 'POST',
    body: { coach_slug: coachSlug },
  });
}

/** GET {baseUrl}/api/grants?athlete=<athlete> -- lists the grants `athlete`
 * has made (i.e. who can coach them), self-access only. */
export async function listGrants({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/grants?athlete=${encodeURIComponent(athlete)}` });
}

/** PATCH {baseUrl}/api/grants/<grantId>?athlete=<athlete> -- revokes a grant
 * `athlete` previously made. The route only ever revokes (see grants.py),
 * but the body still carries `{status: 'revoked'}` for symmetry with the
 * general PATCH-body convention elsewhere. */
export async function revokeGrant({
  baseUrl, token, athlete, grantId,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/grants/${encodeURIComponent(grantId)}?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: { status: 'revoked' },
  });
}

/** GET {baseUrl}/api/coach/athletes -- lists the athletes the signed-in
 * session coaches (derived server-side from the session's own `coach_for`,
 * NOT an ?athlete= query -- see coach.py's `list_coached_athletes`). */
export async function listCoachedAthletes({ baseUrl, token }) {
  return apiRequest({ baseUrl, token, path: '/api/coach/athletes' });
}

/** GET {baseUrl}/api/coach/athletes/<athlete>/workouts -- the coach-side view
 * of one coached athlete's logged workouts, each with a nested `quality`
 * object (planned-vs-actual, see swim_coach.quality.workout_quality -- named
 * `quality`, not `compliance`, to avoid colliding with the engine's other,
 * authoritative weekly-aggregate `compliance` number; see IDEAS.md's
 * resolved IDEA 006). `athlete` here is a PATH segment (this route has no
 * `?athlete=` query
 * param at all, unlike every self-access route above) -- confirmed against
 * backend/app/routes/coach.py. */
export async function fetchCoachWorkouts({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/coach/athletes/${encodeURIComponent(athlete)}/workouts` });
}

/** POST {baseUrl}/api/coach/athletes/<athlete>/workouts/<workoutId>/chat-messages -- a human
 * coach's comment in one workout's persisted chat thread (IDEA 016). No AI call, a plain
 * append -- see backend/app/routes/coach.py's `coach_send_workout_chat_message`. Returns the
 * saved `WorkoutChatMessage` on success. */
export async function postCoachWorkoutChatMessage({ baseUrl, token, athlete, workoutId, body }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/coach/athletes/${encodeURIComponent(athlete)}/workouts/${encodeURIComponent(workoutId)}/chat-messages`,
    method: 'POST',
    body: { body },
  });
}

/** PATCH {baseUrl}/api/coach/athletes/<athlete>/workouts/<workoutId>/chat-mute -- the coach's
 * own manual mute/unmute toggle for that workout's chat thread (same underlying
 * `Workout.chat_ai_muted` field the athlete's own `patchWorkout` toggle and the AI's
 * `set_workout_chat_muted` tool flip -- see backend/app/routes/coach.py's
 * `coach_set_workout_chat_muted`). */
export async function patchCoachWorkoutChatMuted({ baseUrl, token, athlete, workoutId, muted }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/coach/athletes/${encodeURIComponent(athlete)}/workouts/${encodeURIComponent(workoutId)}/chat-mute`,
    method: 'PATCH',
    body: { chat_ai_muted: muted },
  });
}

// --- Athlete<->coach conversation (IDEA 016 Part 2) -- see backend/app/routes/conversation.py.
// The athlete's POST goes through `streamChat` (it answers with the same SSE contract as
// /api/chat) with `endpoint: conversationMessagesPath(coachId)`.

/** Path of one conversation thread's message collection, athlete side. */
export function conversationMessagesPath(coachId) {
  return `/api/conversations/${encodeURIComponent(coachId)}/messages`;
}

/** GET /api/conversations -- the athlete's threads, one per active coach. */
export async function listConversations({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/conversations?athlete=${encodeURIComponent(athlete)}` });
}

function sinceQuery(since) {
  return since ? `&since=${encodeURIComponent(since)}` : '';
}

/** GET /api/conversations/<coachId>/messages -- `since` (ISO, inclusive) is the polling cursor. */
export async function fetchConversationMessages({ baseUrl, token, athlete, coachId, since = null }) {
  return apiRequest({
    baseUrl, token,
    path: `${conversationMessagesPath(coachId)}?athlete=${encodeURIComponent(athlete)}${sinceQuery(since)}`,
  });
}

/** PATCH /api/conversations/<coachId> -- the athlete's mute/unmute of the AI in that thread. */
export async function patchConversationMuted({ baseUrl, token, athlete, coachId, muted }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/conversations/${encodeURIComponent(coachId)}?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: { ai_muted: muted },
  });
}

/** GET /api/coach/athletes/<athlete>/conversation -- the coach's view of the thread. */
export async function fetchCoachConversation({ baseUrl, token, athlete, since = null }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/coach/athletes/${encodeURIComponent(athlete)}/conversation${since ? `?since=${encodeURIComponent(since)}` : ''}`,
  });
}

/** POST /api/coach/athletes/<athlete>/conversation/messages -- the coach's comment (no AI call). */
export async function postCoachConversationMessage({ baseUrl, token, athlete, body }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/coach/athletes/${encodeURIComponent(athlete)}/conversation/messages`,
    method: 'POST',
    body: { body },
  });
}

/** PATCH /api/coach/athletes/<athlete>/conversation -- the coach's mute/unmute of the AI. */
export async function patchCoachConversationMuted({ baseUrl, token, athlete, muted }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/coach/athletes/${encodeURIComponent(athlete)}/conversation`,
    method: 'PATCH',
    body: { ai_muted: muted },
  });
}

/** GET {baseUrl}/api/coach/athletes/<athlete>/feedback -- the coach-side view
 * of one coached athlete's durable feedback log (full visibility, no
 * chat_visibility filtering in Phase 1). Path segment, same as
 * `fetchCoachWorkouts`. */
export async function fetchCoachFeedback({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/coach/athletes/${encodeURIComponent(athlete)}/feedback` });
}

/** GET {baseUrl}/api/coach/athletes/<athlete>/load -- the coach-side view of
 * one coached athlete's CTL/ATL/TSB Banister training-load series (see
 * backend/app/routes/coach.py's `coach_view_load`), for the roster tab's
 * training-load chart -- the exact same `views.js` `renderLoadChart`
 * `fetchPlanLoad` feeds, just gated via `resolve_coach_athlete` instead of
 * `resolve_athlete`. Path segment, same convention as `fetchCoachWorkouts`/
 * `fetchCoachFeedback`. */
export async function fetchCoachLoad({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/coach/athletes/${encodeURIComponent(athlete)}/load` });
}

/** GET {baseUrl}/api/coach/athletes/<athlete>/plan -- the coach-side view of
 * one coached athlete's plan export (see backend/app/routes/coach.py's
 * `coach_view_plan`), same `slug`/`name`/`athlete`/`events`/`macro`/`weeks`
 * shape `fetchPlan` returns for the athlete's own Plan tab, just gated via
 * `resolve_coach_athlete` instead of `resolve_athlete`. Feeds the roster
 * tab's Training Plan sub-tab and (via its `weeks`) the Workouts + Dashboard
 * sub-tab's skip-derivation. Path segment, same convention as
 * `fetchCoachWorkouts`/`fetchCoachFeedback`/`fetchCoachLoad`. */
export async function fetchCoachPlan({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/coach/athletes/${encodeURIComponent(athlete)}/plan` });
}

/** PATCH {baseUrl}/api/coach/athletes/<athlete>/feedback/<feedbackId> -- a
 * coach's reply to one of that athlete's feedback entries. Path segments,
 * same as `fetchCoachWorkouts`/`fetchCoachFeedback`. */
export async function replyToCoachFeedback({
  baseUrl, token, athlete, feedbackId, coachReply,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/coach/athletes/${encodeURIComponent(athlete)}/feedback/${encodeURIComponent(feedbackId)}`,
    method: 'PATCH',
    body: { coach_reply: coachReply },
  });
}

// --- Health status (durable injury/illness record) ---------------------

/** GET {baseUrl}/api/coach/athletes/<athlete>/health-status -- the coach-side
 * view of one coached athlete's full health-status history, most-recent-
 * first (see backend/app/routes/coach.py's `coach_view_health_status`).
 * Path segment, same convention as `fetchCoachWorkouts`/`fetchCoachFeedback`. */
export async function fetchCoachHealthStatus({ baseUrl, token, athlete }) {
  return apiRequest({ baseUrl, token, path: `/api/coach/athletes/${encodeURIComponent(athlete)}/health-status` });
}

/** POST {baseUrl}/api/coach/athletes/<athlete>/health-status -- lets a coach
 * log a health status directly (e.g. relaying what a physio said) without
 * going through an AI chat conversation. `expectedReviewDate` is optional
 * ('YYYY-MM-DD' or omitted/empty). */
export async function postCoachHealthStatus({
  baseUrl, token, athlete, description, restriction, source, expectedReviewDate,
  bodyRegion, onset, severity, relatedStatusId,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/coach/athletes/${encodeURIComponent(athlete)}/health-status`,
    method: 'POST',
    body: {
      description,
      restriction,
      source,
      ...(expectedReviewDate ? { expected_review_date: expectedReviewDate } : {}),
      // Second-iteration fields (industry-modeling evolution) -- all
      // optional, same "omit rather than send an empty string" convention
      // as expectedReviewDate above.
      ...(bodyRegion ? { body_region: bodyRegion } : {}),
      ...(onset ? { onset } : {}),
      ...(severity ? { severity } : {}),
      ...(relatedStatusId ? { related_status_id: relatedStatusId } : {}),
    },
  });
}

/** PATCH {baseUrl}/api/coach/athletes/<athlete>/health-status/<id> -- marks
 * one existing health-status entry resolved. Path segments, same convention
 * as `replyToCoachFeedback`. */
export async function resolveCoachHealthStatus({
  baseUrl, token, athlete, healthStatusId,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/coach/athletes/${encodeURIComponent(athlete)}/health-status/${encodeURIComponent(healthStatusId)}`,
    method: 'PATCH',
    body: { resolved: true },
  });
}

// --- Athlete self-service health-status logging (web/coach-health-nav-and-
// athlete-self-log) --------------------------------------------------------
// Self-scoped counterparts to fetchCoachHealthStatus/postCoachHealthStatus
// above -- hits /api/health-status (backend/app/routes/health_status.py's
// resolve_athlete-gated routes), never the coach-scoped
// /api/coach/athletes/<slug>/health-status path.

/** GET {baseUrl}/api/health-status?athlete=<slug> -- the athlete's own
 * health-status history, most-recent-first. Same `athlete = 'renee'`
 * legacy-default convention as `listWorkouts`/`listWellness` above (a real
 * session's own `resolve_athlete` scoping makes this a no-op for anyone
 * signed in; see backend/app/routes/health_status.py). */
export async function fetchHealthStatus({ baseUrl, token, athlete = 'renee' }) {
  return apiRequest({ baseUrl, token, path: `/api/health-status?athlete=${encodeURIComponent(athlete)}` });
}

/** PATCH {baseUrl}/api/health-status/<id>?athlete=<slug> -- the athlete marking one of her OWN
 * entries resolved (self-scoped mirror of `resolveCoachHealthStatus`). */
export async function resolveHealthStatus({
  baseUrl, token, athlete = 'renee', healthStatusId,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/health-status/${encodeURIComponent(healthStatusId)}?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: { resolved: true },
  });
}

/** POST {baseUrl}/api/health-status?athlete=<slug> -- the athlete logging
 * her own health status directly. Same optional-field shape as
 * `postCoachHealthStatus`, minus `relatedStatusId` (the athlete's own
 * simpler form has no related-entry picker -- see
 * views.js's renderHealthStatusLogSection doc comment). */
export async function postHealthStatus({
  baseUrl, token, athlete = 'renee', description, restriction, source, expectedReviewDate,
  bodyRegion, onset, severity,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/health-status?athlete=${encodeURIComponent(athlete)}`,
    method: 'POST',
    body: {
      description,
      restriction,
      source,
      ...(expectedReviewDate ? { expected_review_date: expectedReviewDate } : {}),
      ...(bodyRegion ? { body_region: bodyRegion } : {}),
      ...(onset ? { onset } : {}),
      ...(severity ? { severity } : {}),
    },
  });
}

// --- Google sign-in session exchange -----------------------------------------
// Unlike every function above, `exchangeGoogleToken` throws instead of
// returning `{ok, ...}` -- identity.js's GSI callback awaits it directly in
// a try/catch (see there), and a distinguishable error type is more useful
// than a status code at that call site: "this email isn't allowlisted yet"
// needs different UI copy than "the backend is unreachable," and `instanceof
// RequestAccessError` is a cleaner check than comparing strings.

/** Thrown by `exchangeGoogleToken` when the backend returns 403 -- the
 * signed-in Google account authenticated fine but isn't in the
 * `allowed_emails` allowlist yet (see backend/app/routes/auth.py). Callers
 * (identity.js) use `instanceof RequestAccessError` to show "request
 * access" copy instead of a generic failure message. */
export class RequestAccessError extends Error {}

/**
 * POST {baseUrl}/api/auth/google with the raw Google ID token from GSI's
 * credential callback. The backend verifies the token's signature/audience/
 * issuer/expiry server-side (see backend/app/google_auth.py) -- this is the
 * fix for identity.js's old "IDENTITY FOR UX, NOT A SECURITY BOUNDARY"
 * caveat: the token itself is never decoded client-side anymore, just
 * handed to the backend as-is.
 *
 * Resolves with the raw `{token, athlete, name, role, expires_at}` JSON on
 * success (the minted per-user session token plus the identity the backend
 * resolved it to). Throws `RequestAccessError` on a 403 (email not
 * allowlisted) and a plain `Error` for every other failure (bad/expired
 * token -> 401, network failure, unparsable response).
 */
export async function exchangeGoogleToken({ baseUrl, idToken }) {
  let response;
  try {
    response = await fetch(`${baseUrl}/api/auth/google`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id_token: idToken }),
    });
  } catch (err) {
    log.error('auth.exchange_request_failed', { error: err.message });
    throw new Error('Could not reach the coach backend. Check your connection and Settings.');
  }

  if (response.status === 403) {
    log.warn('auth.exchange_forbidden', {});
    throw new RequestAccessError('This Google account is not authorized yet -- request access from your coach.');
  }

  if (!response.ok) {
    const message = await safeErrorMessage(response);
    log.error('auth.exchange_rejected', { status: response.status, error: message });
    throw new Error(message);
  }

  try {
    return await response.json();
  } catch (err) {
    log.error('auth.exchange_parse_failed', { error: err.message });
    throw new Error('Unexpected response from backend.');
  }
}

// --- Self-service onboarding (Slice 3) --------------------------------------
// POST /api/onboard -- backend/app/routes/onboard.py. Only an ONBOARDING-
// scoped session (minted by exchangeGoogleToken's `{onboarding: true}`
// branch, see identity.js) can call this; it turns the onboarding form's
// hard-data payload into a brand-new athlete and, on success, upgrades the
// caller to an ordinary athlete-bound session token in one round trip.
//
// Throws instead of returning `{ok, ...}` -- same rationale as
// exchangeGoogleToken above: main.js's handleOnboardSubmit wants
// distinguishable failure modes (`instanceof OnboardForbiddenError` for a
// dead/invalid onboarding session, `instanceof OnboardConflictError` for a
// name/slug that's already taken) rather than just a status code to switch
// on. Every thrown error also carries a `.status` (mirroring apiRequest's
// `result.status`) so main.js can single out a 401 (session expired) the
// same way handleUnauthorized does for every other endpoint, without a
// fourth error subclass just for that one case.

/** Thrown by `onboard` on a 403 -- the bearer token isn't (or is no longer)
 * a live onboarding session: the invite backing it was revoked, or this
 * route was called with an already-athlete-bound token (see onboard.py's
 * two distinct 403 branches; both collapse to this one error class since
 * the frontend's response is the same either way -- the form can't proceed
 * with this session). */
export class OnboardForbiddenError extends Error {}

/** Thrown by `onboard` on a 409 -- either this invite already completed
 * onboarding (e.g. a second tab), or the chosen/derived athlete slug
 * collides with an existing athlete. The message (from the backend body)
 * tells them which. */
export class OnboardConflictError extends Error {}

/**
 * POST {baseUrl}/api/onboard with the onboarding form's payload (see
 * src/onboarding.js's `onboardPayloadFromForm`, which mirrors
 * backend/app/routes/onboard.py's `OnboardRequest` field-for-field).
 * Resolves with the raw `{token, athlete, name, role, expires_at}` JSON on
 * success -- the same athlete-bound session shape `exchangeGoogleToken`'s
 * ordinary branch returns, so main.js swaps tokens/identity the same way
 * either path produces one.
 */
export async function onboard({ baseUrl, token, payload }) {
  let response;
  try {
    response = await fetch(`${baseUrl}/api/onboard`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    });
  } catch (err) {
    log.error('onboard.request_failed', { error: err.message });
    throw new Error('Could not reach the coach backend. Check your connection and try again.');
  }

  if (response.status === 403) {
    const message = await safeErrorMessage(response);
    log.error('onboard.forbidden', { error: message });
    const err = new OnboardForbiddenError(message || 'This session can no longer complete onboarding.');
    err.status = 403;
    throw err;
  }

  if (response.status === 409) {
    const message = await safeErrorMessage(response);
    log.warn('onboard.conflict', { error: message });
    const err = new OnboardConflictError(message || 'That invite or athlete name is already in use.');
    err.status = 409;
    throw err;
  }

  if (!response.ok) {
    const message = await safeErrorMessage(response);
    log.error('onboard.rejected', { status: response.status, error: message });
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }

  try {
    return await response.json();
  } catch (err) {
    log.error('onboard.parse_failed', { error: err.message });
    throw new Error('Unexpected response from backend.');
  }
}

/**
 * POST {baseUrl}/api/auth/logout -- revokes the session token so it 401s on
 * every subsequent request (see backend/app/routes/auth.py's logout route).
 * Deliberately best-effort and never throws: sign-out is a local action
 * (clear identity + token, per identity.js) that must complete regardless of
 * whether the revoke call itself succeeds -- there is no refresh endpoint,
 * so a failed revoke just leaves a stale session that will 401 on its own
 * once it expires, not a security hole worth blocking the UI over.
 */
export async function logout({ baseUrl, token }) {
  try {
    const response = await fetch(`${baseUrl}/api/auth/logout`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      log.warn('auth.logout_failed', { status: response.status });
    }
  } catch (err) {
    log.error('auth.logout_request_failed', { error: err.message });
  }
}

// --- Race week + race-day checklist -------------------------------------------------------
// See backend/app/routes/race_day.py. Mutations are absolute state (idempotent), so the PWA's
// offline queue (raceDay.js) can replay them safely. A result with `ok: false` and NO `status`
// means the network was unreachable (apiRequest's catch branch) -- the caller queues those.

/** GET /api/race-day -- the race-day plan for a race, created from the template on first open. */
export async function fetchRaceDay({
  baseUrl, token, athlete, date, sessionId, name,
}) {
  const q = new URLSearchParams({ athlete, date });
  if (sessionId) q.set('session_id', sessionId);
  if (name) q.set('name', name);
  return apiRequest({ baseUrl, token, path: `/api/race-day?${q.toString()}` });
}

/** PATCH /api/race-day/{id}/items -- `states` is `{ itemId: boolean }`. */
export async function patchRaceDayItems({
  baseUrl, token, athlete, planId, states,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/race-day/${encodeURIComponent(planId)}/items?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: { states },
  });
}

/** PATCH /api/race-day/{id}/checklist -- `payload` is `{ add: [{id, text}], remove: [itemId, ...] }` (this race only). */
export async function patchRaceDayChecklist({
  baseUrl, token, athlete, planId, payload,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/race-day/${encodeURIComponent(planId)}/checklist?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: payload,
  });
}

/** PATCH /api/race-day/{id} -- `payload` holds any of start_time, active_tags, notes. */
export async function patchRaceDay({
  baseUrl, token, athlete, planId, payload,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/race-day/${encodeURIComponent(planId)}?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: payload,
  });
}

/** PATCH /api/race-day/{id}/timeline -- `payload` is `{ timeline: [...] }` (replace this race's list)
 * or `{ reset: true }` (restore the template's). */
export async function patchRaceDayTimeline({
  baseUrl, token, athlete, planId, payload,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/race-day/${encodeURIComponent(planId)}/timeline?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: payload,
  });
}

/** PATCH /api/plan/weeks/{isoWeek}/race-week-items/{itemId} -- tick/untick a race-week item. */
export async function patchRaceWeekItem({
  baseUrl, token, athlete, isoWeek, itemId, done,
}) {
  return apiRequest({
    baseUrl,
    token,
    path: `/api/plan/weeks/${encodeURIComponent(isoWeek)}/race-week-items/${encodeURIComponent(itemId)}`
      + `?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: { done },
  });
}

/** GET /api/sessions/<id>/thread -- a planned session's persisted chat thread (old single-turn Q&A
 * imported as earlier messages) and its AI mute state. */
export async function fetchSessionThread({ baseUrl, token, athlete, sessionId }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/sessions/${encodeURIComponent(sessionId)}/thread?athlete=${encodeURIComponent(athlete)}`,
  });
}

/** PATCH /api/sessions/<id>/thread -- mute/unmute the AI in that session's thread. */
export async function patchSessionThreadMuted({ baseUrl, token, athlete, sessionId, muted }) {
  return apiRequest({
    baseUrl, token,
    path: `/api/sessions/${encodeURIComponent(sessionId)}/thread?athlete=${encodeURIComponent(athlete)}`,
    method: 'PATCH',
    body: { ai_muted: muted },
  });
}
