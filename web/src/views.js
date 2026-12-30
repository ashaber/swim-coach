// HTML-string view templates. Pure functions of data in, markup out --
// no DOM access here (that's main.js's job).

import {
  formatShortDate, formatLongDate, formatDuration, formatDistance, formatPace,
  parseIsoDate, sessionsByDay, classifySession, sessionDisplay, sessionDotColorVar,
  partitionPlanWeeks, sortedByIsoWeek, daysUntil, macroTargetEvent, eventGroup, currentBlockIndex,
  longSwimLadder,
  findSessionById, parseStructureBlocks, parseMainSetIntervals, renderStructuredWorkout,
  splitStructuredRationale, sessionZoneDistribution, formatZoneDistributionSummary,
  ZONE_GLOSSARY, TERM_GLOSSARY, ctlAtlTsbChartGeometry, raceWeekCategoryLabel,
  describeWellnessBaselineDeviation, describeCtlAtlTsbTrend, RACE_DAY_TSB_BAND,
  PRODUCTIVE_TRAINING_TSB_BAND, LOAD_CHART_WINDOW_DAYS, LOAD_CHART_WINDOW_OPTIONS,
  CTL_ATL_TREND_WINDOW_DAYS, formatMonthLabel, isFuelingPlanSession, parseFuelingSummary,
  sessionIconKey, dateKey,
} from './plan.js';
import {
  raceWeekCategoryIcon, groupRaceWeekItems, raceWeekSummary, checklistView, planProgress, allTags,
  timelineClock, timelinePosition, formatClockTime, MAX_ITEM_TEXT,
} from './raceDay.js';
import { timelineAnchorId } from './raceOverlayNav.js';
import { TOOL_LABELS } from './chat.js';
import { esc } from './html.js';
import { renderGoalsCard } from './goals.js';
import { buildDrill, buildRaceView } from './raceView.js';
import { renderRaceCards, renderSectionDrill } from './raceViewRender.js';
import { renderSessionIcon } from './icons.js';
import { renderChatMarkdown } from './markdown.js';
import { createThreadState } from './conversation.js';
import { getDraft } from './composerDrafts.js';
import { renderChatPanel } from './chatPanel.js';
import { renderBikeFitEntryPanel } from './bikeFitView.js';
import { isSheetOpen, sheetKeyFor } from './threadSheet.js';
import { buildHistoryFeed } from './history.js';
import {
  LIBRARY_SORTS, DEFAULT_LIBRARY_SORT, sortLibraryFiles, fileAddedDate, isNewFile, formatAddedLabel,
} from './librarySort.js';
import { expandStructure, actualPoints, sessionForWorkout, shapeChartGeometry } from './shape.js';
import { buildCourseSectors, buildRaceEfficiency, buildFreeRide, powerCurveView, raceCurveOf, buildMtbDynamics, buildRawAnalysis, buildPacingEffort, buildMasterLaps, showsMainLapsTable, effectiveKind, kindLabel, raceStartInfo, KIND_OPTIONS, buildSwimPace, buildSwimSets } from './analysis.js';
import { visibleThreadMessages, COACH_ONLY, COACH_ONLY_LABEL } from './threadVisibility.js';
import { sportHasPlannedDistance, sportCanPushToGarmin, sportUsesPace } from './sports.js';
import {
  sportLabel, sourceBadge, formatWorkoutDistance, formatAnalyticsLine,
  formatDrift, formatSplit, formatPauses, formatSwolf, formatMovingVsElapsed,
  formatOffset, formatClock, formatLengthsSummary, formatSyncResult,
  formatWorkoutChatLabel, HISTORY_DISPLAY_CAP, formatPower,
} from './workouts.js';

// D2: which of `session_load`'s four fidelity tiers produced a logged
// workout's `load_au` (see `engine/swim_coach/load.py`'s `SessionLoad.tier`
// docstring for what each tier means) -- one shared map instead of
// duplicating it at each of the three UI call sites (renderDetailStats,
// renderWorkoutRow, renderCoachWorkoutRow). `null` for an unrecognized/
// absent tier -- callers render nothing rather than a blank/broken chip.
const LOAD_TIER_LABELS = {
  srpe: 'from RPE',
  power_tss: 'from power',
  hr_trimp: 'from HR',
  pace_if: 'from pace',
  duration: 'estimated',
};

export function loadTierLabel(tier) {
  return LOAD_TIER_LABELS[tier] || null;
}

// `key` selects the icon (src/icons.js) shown next to each label -- `null`
// (race/milestone) falls back to the plain colored square, same as an
// unrecognized session's marker does, since "highlighted" is a cross-
// cutting override rather than its own session type/shape. Includes
// bike/cross_train (previously missing from this legend even though both
// are real Sport values with their own color -- see `renderPlanSessionDetail`'s/
// `sessionDotColorVar`'s docstrings for why that's the exact gap that let
// "bike" silently fall through to gray before src/sports.js existed) and
// the two new heuristic-detected kinds (`nutrition`, `yoga` -- see
// plan.js's `isFuelingPlanSession`/`isYogaSession`).
const SESSION_LEGEND = [
  { key: 'swim_pool', colorVar: '--c-pool', label: 'Coached pool (fixed)' },
  { key: 'swim_ow', colorVar: '--c-ow', label: 'Open water (AI-set)' },
  { key: 'bike', colorVar: '--c-bike', label: 'Bike' },
  { key: 'strength', colorVar: '--c-strength', label: 'Strength' },
  { key: 'recovery', colorVar: '--c-recovery', label: 'Recovery' },
  { key: 'xc_ski', colorVar: '--c-xc-ski', label: 'Cross-country ski' },
  { key: 'cross_train', colorVar: '--c-cross-train', label: 'Cross-train (synced)' },
  { key: 'nutrition', colorVar: '--c-nutrition', label: 'Fueling plan' },
  { key: 'yoga', colorVar: '--c-yoga', label: 'Yoga / mobility' },
  { key: null, colorVar: '--c-signal', label: 'Milestone / race' },
];

/** A multi-race event group as ONE item: its member races (dates) with the taper peak marked. */
function renderEventGroup(group) {
  const races = group.races.map((r) => {
    const peak = r.id === group.peak.id;
    return `<li class="eg-race${peak ? ' eg-peak' : ''}">${esc(formatShortDate(parseIsoDate(r.event_date)))} · ${esc(r.name)}${peak ? ' <span class="eg-flag">peak</span>' : ''}</li>`;
  }).join('');
  return `<div class="event-group" data-testid="event-group"><b>${esc(group.name)}</b><ul class="eg-races">${races}</ul></div>`;
}

function renderMasthead(athlete, event, events) {
  const days = event ? daysUntil(parseIsoDate(event.event_date)) : null;
  const group = eventGroup(event, events);

  return `
    <header class="mast">
      <div>
        <span class="mark">swim-coach · training plan</span>
        <h1>${esc(athlete.name)}'s plan</h1>
        <p class="sub">${
          event
            ? `Ultra-distance build toward <b>${esc(event.name)}</b>.`
            : 'No events scheduled yet.'
        }</p>
        ${group ? renderEventGroup(group) : ''}
      </div>
      ${event ? `
      <div class="count">
        <div class="n mono">${days}</div>
        <div class="l">days to ${esc(event.name.split(/[—(]/)[0].trim())}</div>
        <div class="d mono">${esc(formatLongDate(parseIsoDate(event.event_date)))}</div>
      </div>` : ''}
    </header>`;
}

/** The session-type marker shared by the compact day-row list
 * (`renderSession`) and the "Session types" legend (`renderLegendPanel`) --
 * a single-color icon glyph (`src/icons.js`) tinted via `colorVar` when one
 * exists for `iconKey`, else the original plain colored square (an
 * unrecognized sport, or `null` for a heuristic key with no icon defined
 * yet) -- same graceful degradation `sportColorVar`'s own `?? null`
 * already had, never a broken/missing marker. */
function renderSessionMarker(iconKey, colorVar) {
  const icon = renderSessionIcon(iconKey);
  if (icon) {
    return `<span class="dot dot-icon" style="color:var(${colorVar})">${icon}</span>`;
  }
  return `<span class="dot" style="background:var(${colorVar})"></span>`;
}

function renderSession(session, interactive = true) {
  const classification = classifySession(session);
  const { title, detail } = sessionDisplay(session);
  const dotVar = sessionDotColorVar(session, classification);
  // Shape still reflects the underlying session type even when highlighted
  // (a race/milestone) -- `dotVar` above already carries the highlight's
  // `--c-signal` override, so a race keeps its sport's icon (e.g. a
  // swimmer for an open-water race) just recolored, rather than losing the
  // shape information the "A Race"/"Milestone" tag alone doesn't convey
  // at a glance in the compact day-row list.
  const iconKey = sessionIconKey(session);

  const metaParts = [formatDuration(session.duration_min)];
  const distance = sportHasPlannedDistance(session.sport) ? formatDistance(session.distance_m) : null;
  if (distance) metaParts.push(`~${distance}`);
  if (session.intensity?.zone) metaParts.push(`<span class="pill">${esc(session.intensity.zone)}</span>`);
  if (session.source === 'pool_coach') metaParts.push('<span class="pill">coach-set</span>');

  return `
    <div class="sess${classification.highlight ? ' big' : ''}" data-a="session:open" data-id="${esc(session.id)}">
      ${renderSessionMarker(iconKey, dotVar)}
      <div class="body">
        <div class="title">${esc(title)}${classification.tag ? `<span class="tag">${esc(classification.tag)}</span>` : ''}</div>
        <div class="meta mono">${metaParts.join(' · ')}</div>
        ${detail ? `<div class="desc">${esc(detail)}</div>` : ''}
        ${interactive ? renderRaceChecklistButton(session) : ''}
      </div>
    </div>`;
}

/** "Checklist" button on a race session (kind === 'race'): opens the race-day overlay. Its own
 * data-a wins over the enclosing tile's session:open because the click handler uses closest(). */
function renderRaceChecklistButton(session) {
  if (session.kind !== 'race') return '';
  return `<button type="button" class="btn-ghost rd-open" data-a="raceday:open" data-id="${esc(session.id)}"`
    + ` data-date="${esc(session.date)}" data-name="${esc(sessionDisplay(session).title)}">Checklist</button>`;
}

// --- Ask-the-coach Q&A (shared component, coach-mode Q&A build) ------------
// Renders the durable, `Feedback`-backed Q&A thread for ONE specific planned
// session or completed workout -- the real component the workout-detail
// view's old `renderCoachConversationPlaceholder` stub ("coach conversation
// -- coming soon") was gesturing at, plus a brand-new call site on the Plan
// tab's session detail (which had no chat/placeholder at all before this).
// One shared function, three call sites:
//   - `renderPlanSessionDetail` (athlete's own Plan tab): `form` set, wired
//     to `askAboutSession` via a real submit action.
//   - `renderWorkoutDetail` (athlete's own Dashboard tab): `form` set, wired
//     to `askAboutWorkout`.
//   - Both of the above's coach-roster read-only mirrors (a coach viewing a
//     coached athlete's session/workout): `form: null` -- no input box, no
//     submit action. Coach replies stay centralized in the roster's own
//     Feedback section reply UI (renderCoachFeedbackEntry above/below),
//     never duplicated here.
// `questions` is the CALLER's job to have already filtered down to the one
// workout/session this section is scoped to (client-side, against the
// already-fetched GET /api/feedback / GET /api/coach/athletes/<slug>/feedback
// list -- see main.js's renderTabContent/renderRosterTab wiring) -- this
// function itself doesn't know about workout_id/session_date/session_sport
// at all, just renders whatever list it's handed.

/** Shared by `renderAskCoachEntry` below and the athlete's own Feedback tab
 * (`renderFeedbackEntry`) -- EXACTLY one of three answer states (per the
 * branch brief): an AI provisional answer, a human coach reply (which always
 * wins visually over the AI answer if both are present -- a human reply is
 * the more authoritative, final word), or -- when neither exists yet and the
 * question was flagged for human review -- an honest "waiting on your coach"
 * notice. A question that's neither answered nor flagged (freshly asked, AI
 * still running -- can't actually happen given `ask_question` answers
 * synchronously before saving, but defensive nonetheless) renders with no
 * answer section at all rather than a misleading state. */
function renderFeedbackAnswerBlock(entry) {
  if (entry.coach_reply) {
    return `
      <div class="detail-section">
        <h4>Your coach replied</h4>
        <p class="detail-notes">${esc(entry.coach_reply)}</p>
      </div>`;
  }
  if (entry.ai_provisional_answer) {
    return `
      <div class="detail-section">
        <h4>AI provisional answer</h4>
        <p class="detail-notes">${esc(entry.ai_provisional_answer)}</p>
      </div>`;
  }
  if (entry.needs_human_review) {
    return '<p class="sub">Waiting on your coach to reply.</p>';
  }
  return '';
}

/** One past question in the thread: the question body, then its answer
 * state (see `renderFeedbackAnswerBlock`). */
function renderAskCoachEntry(entry) {
  return `
    <div class="panel feedback-entry">
      <p class="feedback-entry-body">${esc(entry.body)}</p>
      ${renderFeedbackAnswerBlock(entry)}
    </div>`;
}

/** Filters a raw `Feedback` list (GET /api/feedback's response shape) down
 * to just the entries linked to one completed Workout, by `workout_id` --
 * see `renderWorkoutDetail`'s call site. */
function feedbackForWorkout(feedback, workoutId) {
  return (feedback || []).filter((entry) => entry.workout_id === workoutId);
}

/** Same idea as `feedbackForWorkout`, for a planned Session instead. A row stamped with a
 * `session_id` belongs to exactly that session (two same-sport sessions on one day stay apart); a
 * row without one -- older rows -- falls back to `(session_date, session_sport)`. */
export function feedbackForSession(feedback, session) {
  return (feedback || []).filter((entry) => (entry.session_id
    ? entry.session_id === session.id
    : entry.session_date === session.date && entry.session_sport === session.sport));
}

/** `questions`: the (already-filtered) list of past Q&A for this one
 * workout/session, most-recent-first (same order GET /api/feedback already
 * returns). `form`: `{ body }` (the in-progress draft) when this caller
 * wants a real input box, or `null`/`undefined` for a read-only render (the
 * coach's own view of a coached athlete's session/workout). `submit`:
 * `{ status, error }`, same async-state shape as every other form in this
 * app -- ignored when `form` is falsy. */
export function renderAskCoachSection({ questions, form, submit } = {}) {
  const list = (questions && questions.length > 0)
    ? questions.map(renderAskCoachEntry).join('')
    : '<p class="sub">Nothing asked yet.</p>';

  return `
    <section class="detail-section" id="ask-coach">
      <h4>Ask your coach</h4>
      ${list}
      ${form ? `
      <label class="field">
        <span>Ask a question about this</span>
        <textarea rows="3" data-form="askCoach" data-field="body" placeholder="What do you want to know?">${esc(form.body)}</textarea>
      </label>
      <div class="settings-actions">
        <button type="button" class="btn" data-a="ask-coach:submit" ${submit?.status === 'submitting' ? 'disabled' : ''}>${submit?.status === 'submitting' ? 'Asking…' : 'Ask'}</button>
      </div>
      ${submit?.status === 'error' ? `<div class="conn-result fail">${esc(submit.error)}</div>` : ''}` : ''}
    </section>`;
}

// --- Plan session detail view (tapping a session row) ---------------------
// Mirrors the workout-detail pattern (renderWorkoutDetail below) exactly:
// a full in-tab view swap driven by main.js's state.planSessionDetailId,
// rather than a modal/overlay (there's no such component anywhere in this
// app -- see renderWeeksSection's wiring, which swaps to this the same way
// renderTrainingDashboardBody swaps to renderWorkoutDetail).

function renderPlanSessionDetailStats(session) {
  const stats = [
    renderDetailStat('Duration', formatDuration(session.duration_min)),
    renderDetailStat('Distance', sportHasPlannedDistance(session.sport) ? formatDistance(session.distance_m) : null),
    renderDetailStat('Zone', session.intensity?.zone || null),
    renderDetailStat('Source', session.source === 'pool_coach' ? 'Coach-set' : null),
    // D1: pure display of `session_target_load_au`, computed server-side
    // and attached on-the-fly to every exported session (see
    // scripts/export_plan_json.py's export_athlete) -- no client
    // computation, no persisted field to be stale against.
    renderDetailStat('Target load (AU)', session.target_load_au),
  ].join('');
  return `<div class="detail-stats">${stats}</div>`;
}

/** "Where did the work actually go" -- plan.js's `sessionZoneDistribution`
 * pure aggregation, rendered as one compact line. Only meaningful for a
 * session carrying `structured` (a legacy prose-only session has no
 * per-step target data to bucket) -- callers gate on that the same way they
 * gate the Garmin export buttons. Renders nothing when the computed summary
 * has no entries (e.g. an all-reps/open-duration structure, or the
 * structured tree is empty). */
function renderZoneDistributionSummary(structured) {
  const entries = sessionZoneDistribution(structured);
  if (entries.length === 0) return '';
  return `
    <section class="detail-section">
      <h4>Zone breakdown</h4>
      <p class="detail-notes mono">${esc(formatZoneDistributionSummary(entries))}</p>
    </section>`;
}

/** Renders one `parseStructureBlocks` block as its own titled
 * `.detail-section` (same style as the workout-detail view's sections, see
 * renderWorkoutDetail, for visual consistency). The `Why:` block gets a
 * distinct heading ("Training rationale") -- visually separate from the
 * Warm-up/Main-set/Cool-down instruction blocks, since it's rationale/
 * citation text, not an instruction. The `Main set` block additionally
 * sub-parses its content into distinct numbered interval items via
 * parseMainSetIntervals (today's real engine output only ever produces one,
 * but this renders 2+ just as well the moment a future engine change emits
 * them -- see that function's own doc comment). A block with no recognized
 * label at all (parseStructureBlocks' graceful-degradation case) falls back
 * to the original flat "Structure" heading. */
function renderStructureBlock(block) {
  if (block.label === null) {
    return `
    <section class="detail-section">
      <h4>Structure</h4>
      <p class="detail-notes">${esc(block.content)}</p>
    </section>`;
  }
  if (block.label === 'Why') {
    return `
    <section class="detail-section">
      <h4>Training rationale</h4>
      <p class="detail-notes">${esc(block.content)}</p>
    </section>`;
  }
  if (block.label === 'Main set') {
    const items = parseMainSetIntervals(block.content).map((interval, i) => `
      <div class="detail-interval">
        <div class="detail-interval-label">Interval ${i + 1}</div>
        <p class="detail-notes">${esc(interval)}</p>
      </div>`).join('');
    return `
    <section class="detail-section">
      <h4>Main set</h4>
      ${items}
    </section>`;
  }
  return `
    <section class="detail-section">
      <h4>${esc(block.label)}</h4>
      <p class="detail-notes">${esc(block.content)}</p>
    </section>`;
}

/** A URL safe to put in an `href`, or null if it isn't one.
 *
 * `esc()` is NOT sufficient on its own here. Escaping defuses quote/angle-
 * bracket injection *into the attribute*, but `href="javascript:alert(1)"`
 * needs no escaping to be dangerous -- the browser executes it on tap
 * regardless. `WorkoutStep.reference_url` is a plain `str` with no
 * validation (models.py keeps optional fields loose on purpose) and is
 * reachable from a coach-authored `session_overrides.structured` payload,
 * so the scheme has to be rejected outright rather than merely escaped.
 *
 * Allow-list, not deny-list: only `http:`/`https:` pass. Parsed with `URL`
 * rather than a string prefix check, so casing, leading/trailing
 * whitespace, and percent-encoding tricks all normalize before the
 * comparison instead of slipping past a naive `startsWith`. A rejected or
 * unparseable URL returns null and the caller falls back to plain text --
 * the athlete still sees the exercise, just without a link. */
function safeHref(url) {
  if (!url) return null;
  try {
    const parsed = new URL(String(url).trim());
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? parsed.href : null;
  } catch {
    return null; // relative or malformed -- nothing safe to link to
  }
}

/** One `renderStructuredWorkout` line as its own indented div -- a repeat's
 * header (e.g. "3 x:", "EMOM x10 (every 60s):") or a step's label, each with
 * an optional secondary `.struct-detail` badge (duration/target/load) laid
 * out as its own small span rather than string-concatenated into `text`, so
 * CSS can style the two differently (see index.html's `.struct-*` rules).
 * Indentation is `line.depth` steps of 18px, inline (no new CSS class per
 * depth needed for what's expected to stay a small handful of levels).
 *
 * When `line.referenceUrl` is present (plan.js's `renderStructuredStep`
 * threading `WorkoutStep.reference_url` through -- a coach- or engine-set
 * technique/demo link), the step text renders as a real `<a>` instead of a
 * plain `<span>`, opening in a new tab (`target="_blank"`, with
 * `rel="noopener noreferrer"` since it's an external URL). Same
 * `.struct-text` class either way, so layout is unchanged. A URL that isn't
 * a safe http(s) link renders as the plain span instead -- see `safeHref`.
 *
 * When `line.cue` is present (plan.js's `stepCoachingCue` -- a real,
 * specific technique/coaching cue for this step's drill/set type, only set
 * when the vocabulary actually has one), the whole line becomes a native
 * `<details>`/`<summary>` -- collapsed by default (just the label/detail,
 * identical markup to the plain-line case), the cue text revealed on tap.
 * Native `<details>`, not a click handler, matching this app's only other
 * expand/collapse affordance (`renderPastWeeksAccordion`'s `.all-weeks`) --
 * works with no JS wiring, keyboard-accessible for free, and survives
 * offline. A line with no cue renders exactly as before (a plain `<div>`,
 * not wrapped in `<details>`) -- most lines (anything not matching the real
 * drill/set-type vocabulary) have nothing to expand into. */
function renderStructuredLine(line) {
  const cls = line.kind === 'repeat' ? 'struct-line struct-line-repeat' : 'struct-line struct-line-step';
  const detail = line.detail ? `<span class="struct-detail mono">${esc(line.detail)}</span>` : '';
  const href = safeHref(line.referenceUrl);
  const text = href
    ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer" class="struct-text">${esc(line.text)}</a>`
    : `<span class="struct-text">${esc(line.text)}</span>`;
  if (line.cue) {
    return `
      <details class="${cls} struct-step-toggle" style="padding-left:${line.depth * 18}px">
        <summary class="struct-summary">${text}${detail}</summary>
        <p class="struct-cue">${esc(line.cue)}</p>
      </details>`;
  }
  return `
      <div class="${cls}" style="padding-left:${line.depth * 18}px">
        ${text}${detail}
      </div>`;
}

/** Phase A's structured-IR rendering: a simple, generic tree-walk over
 * `session.structured` (see plan.js's `renderStructuredWorkout` for the
 * actual tree-walking logic -- this just lays its flat `{ depth, kind,
 * text, detail }` lines out as HTML). Deliberately NOT the polished
 * per-block Warm-up/Main-set/Cool-down design `renderStructureBlock` above
 * produces from prose -- that's Phase B's job, a separate follow-up pass.
 * Returns '' for an empty tree (defensive; `renderPlanSessionDetail` only
 * calls this once it's already confirmed `structured.items` is non-empty). */
function renderStructuredWorkoutSection(structured) {
  const lines = renderStructuredWorkout(structured);
  if (lines.length === 0) return '';
  return `
    <section class="detail-section">
      <h4>Workout</h4>
      <div class="struct-tree">${lines.map(renderStructuredLine).join('')}</div>
    </section>`;
}

/** Renders `structure`/`detail` as their own labeled sections. Two rendering
 * paths for the workout-content section, in priority order:
 *  - `session.structured` present (PR #91's `WorkoutStructure` IR, with at
 *    least one item): rendered via `renderStructuredWorkoutSection`'s
 *    generic tree-walk -- Phase A of the migration off prose-regex-parsing
 *    (see plan.js's tree-walk section doc comment for the phased rationale)
 *    -- MINUS its trailing "Why: ..." step, if it has one (split out by
 *    plan.js's `splitStructuredRationale`), which instead renders as its own
 *    "Training rationale" section via `renderStructureBlock({ label: 'Why',
 *    ... })` -- the exact same heading/markup the legacy prose path's own
 *    `Why:` block gets below, so the athlete sees consistent "Training
 *    rationale" treatment regardless of which representation a session
 *    uses (previously: only the legacy prose path got this heading at all).
 *  - Otherwise (legacy session predating `structured`, or a real `None`):
 *    falls back to today's `parseStructureBlocks`/`renderStructureBlock`
 *    prose rendering, unchanged.
 * `structure` (the prose string) is still used for the title/purpose logic
 * below regardless of which path renders the body -- the engine populates
 * both `structure=` and `structured=` at the same call site, so `structure`
 * keeps being a reliable signal for deriveSessionTitle/purpose-vs-detail
 * even on a session that also has `structured`. At least one of
 * `structure`/`detail` is present for every real session shape today, but a
 * pool-coach placeholder with neither still has a real, non-blank title in
 * the header above (deriveSessionTitle's fallback), so there is always
 * something sensible to show even when this whole block is empty.
 *
 * `showGarminActions` (default `true`, preserving the athlete's own Plan tab
 * behaviour unchanged) gates the two Garmin action sections below. The coach
 * roster's Training Plan sub-tab (`renderRosterTrainingPlanBody`) passes
 * `false`: both actions ultimately call backend routes
 * (`backend/app/routes/garmin.py`) gated via `resolve_athlete` (self-only --
 * no `resolve_coach_athlete` support), and the frontend calls
 * (`handleDownloadGarminFit`/`handlePushSessionToGarmin`) resolve the target
 * athlete via `athleteSlug()`, which is always the SIGNED-IN principal's own
 * slug -- for a coach that's the coach's own athlete record, never the
 * coached athlete's. Suppressing just these two sections (not the rest of
 * the detail) is what makes "same view as the athlete sees" honest here:
 * everything else below -- structure, targets, zone breakdown, training
 * rationale, purpose -- renders identically either way.
 *
 * `askCoach` (coach-mode Q&A build): `{ feedback, form, submit }` --
 * `feedback` is the raw, already-fetched Feedback list (filtered here, via
 * `feedbackForSession`, down to just this session's own questions);
 * `form`/`submit` thread straight through to `renderAskCoachSection` (see
 * its own doc comment -- `form: null`/absent renders read-only, the coach
 * roster's call site). `null`/absent entirely renders the section with an
 * empty question list and no input box, so a stale/legacy call site never
 * crashes on a missing prop. */
function renderPlanSessionDetail(session, sessionPush, showGarminActions = true, askCoach = null, ftpWatts = null) {
  const classification = classifySession(session);
  const { title, detail, structure } = sessionDisplay(session);
  const dateLabel = formatLongDate(parseIsoDate(session.date));
  const hasStructured = Boolean(session.structured?.items?.length);
  // Pull the trailing "Why: ..." step (plan.py's real shape, see
  // splitStructuredRationale's own doc comment) out of the generic
  // Workout tree-walk so it can get the exact same "Training rationale"
  // heading the legacy prose path's own `Why:` block gets below, instead of
  // rendering as just another undifferentiated line in the struct-tree.
  const { items: workoutItems, rationale } = hasStructured
    ? splitStructuredRationale(session.structured)
    : { items: [], rationale: null };

  // Whether to show the full, un-split `purpose` or just the post-em-dash
  // `detail` fragment here depends on where the header title (above) came
  // from -- deriveSessionTitle prefers a title derived from `structure`
  // (the "Main set:" line or first line), and only falls back to the
  // pre-em-dash half of `purpose` when `structure` is absent.
  //   - When `structure` is present, the header title never overlapped with
  //     `purpose` at all, so neither half of `purpose` has been shown yet.
  //     Newer purpose strings (engine's `_no_coach_pool_purpose`, the
  //     strength session's purpose=, e.g. "Continuous aerobic volume —
  //     base-block emphasis") are a SINGLE complete statement that merely
  //     contains an em-dash as internal punctuation; splitting those left
  //     only the post-dash half ("base-block emphasis"), a meaningless
  //     fragment. Show the whole sentence instead.
  //   - When `structure` is absent (e.g. the pool-coach placeholder, the
  //     long open-water swim, multi-day stage sessions), the header title
  //     IS the pre-dash half of `purpose` (deriveSessionTitle's
  //     purposeTitle() fallback) -- showing the full purpose here would
  //     literally repeat that title text as a prefix (e.g. title "Long
  //     open-water swim" followed by Purpose "long open-water swim --
  //     endurance and fueling-practice anchor of the week"). Keep the
  //     original post-dash `detail` fragment in that case, exactly as
  //     before this fix.
  // (renderSession's compact-row subtitle intentionally keeps using
  // `detail` unconditionally -- that terse one-line spot is correct for the
  // race-tagged shape and out of scope here.)
  const purpose = structure ? session.purpose : detail;

  return `
    <div class="detail-header">
      <h3>${esc(title)}${classification.tag ? `<span class="tag">${esc(classification.tag)}</span>` : ''}</h3>
      <div class="hist-meta mono">${esc(sportLabel(session.sport))} · ${esc(dateLabel)}</div>
    </div>
    ${renderPlanSessionDetailStats(session)}
    ${hasStructured ? renderZoneDistributionSummary(session.structured) : ''}
    ${hasStructured ? renderShapeSection({ structured: session.structured, ftpWatts, title: 'Workout shape' }) : ''}
    ${hasStructured
      ? renderStructuredWorkoutSection({ items: workoutItems })
        + (rationale ? renderStructureBlock({ label: 'Why', content: rationale }) : '')
      : (isFuelingPlanSession(session)
        ? renderFuelingPlanSection(session)
        : (structure ? parseStructureBlocks(structure).map(renderStructureBlock).join('') : ''))}
    ${showGarminActions && session.kind === 'race'
      ? `<section class="detail-section">${renderRaceChecklistButton(session)}</section>` : ''}
    ${session.structured && sportCanPushToGarmin(session.sport)
      ? (showGarminActions
        ? renderGarminDownload(session) + renderGarminPush(session, sessionPush)
        : renderGarminUnavailableNote())
      : ''}
    ${purpose ? `
    <section class="detail-section">
      <h4>Purpose</h4>
      <p class="detail-notes">${esc(purpose)}</p>
    </section>` : ''}
    ${askCoach?.thread
    ? renderSessionThread({ session, thread: askCoach.thread, online: askCoach.online !== false })
    : renderAskCoachSection({
      questions: feedbackForSession(askCoach?.feedback, session),
      form: askCoach?.form ?? null,
      submit: askCoach?.submit,
    })}`;
}

/** Stands in for the two Garmin action sections when `renderPlanSessionDetail`
 * is called with `showGarminActions: false` (the coach roster's Training
 * Plan sub-tab). Same restrained, honest "not available in this context"
 * tone as `renderCoachConversationPlaceholder`'s stripped-chat treatment on
 * the workout-detail view -- a small, real explanation rather than silently
 * omitting the buttons with no comment at all. */
function renderGarminUnavailableNote() {
  return `
    <section class="detail-section">
      <p class="sub">Garmin download/push is only available from the athlete's own device.</p>
    </section>`;
}

/** A plain download button for any session with `structured` populated --
 * triggers `main.js`'s `handleDownloadGarminFit` (via the same `data-a`
 * click-delegation convention every other action in this app uses), which
 * fetches `GET /api/sessions/{id}/garmin.fit` (backend/app/routes/garmin.py)
 * and saves the real Garmin workout-type `.FIT` file it returns. Deliberately
 * plain/undesigned -- see the plan this implements: "reachable from the app"
 * just means the athlete can get the file during/around a coaching
 * conversation, not a polished affordance. Absent entirely when
 * `structured` is `None` (a legacy, un-regenerated session -- there's
 * nothing to export yet). */
function renderGarminDownload(session) {
  return `
    <section class="detail-section">
      <button type="button" class="btn-garmin-download" data-a="session:garmin-download" data-id="${esc(session.id)}">
        Download for Garmin (.fit)
      </button>
    </section>`;
}

/** The wireless counterpart to `renderGarminDownload` above, and the thing
 * the athlete actually asked for: rather than saving a `.fit` to copy over
 * USB, this POSTs to `/api/sessions/{id}/push-intervals`
 * (backend/app/routes/garmin.py), which writes the workout to her
 * intervals.icu calendar for intervals.icu's own Garmin Connect integration
 * to forward to the watch.
 *
 * Gated on `structured` by the caller for the same reason the download
 * button is -- a prose-only session has no real workout to push, and
 * offering it would send garbage to a watch.
 *
 * `sessionPush` is main.js's `state.sessionPush` -- a SINGLE
 * `{ id, status, message }` rather than a per-session map, because only one
 * session detail is open at a time and a push is a short-lived foreground
 * action (same shape and reasoning as `state.logSync`). The `id` check
 * matters: without it, opening a different session right after a push would
 * show the previous session's result under the new one's button. */
function renderGarminPush(session, sessionPush) {
  const push = sessionPush && sessionPush.id === session.id ? sessionPush : null;
  const pushing = push?.status === 'pushing';
  const resultClass = push?.status === 'error' ? 'fail' : 'ok';

  return `
    <section class="detail-section">
      <button type="button" class="btn-garmin-push" data-a="session:push-intervals" data-id="${esc(session.id)}"${pushing ? ' disabled' : ''}>
        ${pushing ? 'Pushing to Garmin…' : 'Push to Garmin'}
      </button>
      ${push && push.message ? `<div class="conn-result ${resultClass}">${esc(push.message)}</div>` : ''}
    </section>`;
}

/** One race-week item as a compact chip. `showDate` adds the short date (used for items dated
 * outside the week). Tapping toggles `done` (raceweek:toggle) -- only when the item has an id and
 * the view is interactive. */
function renderRaceWeekChip(item, isoWeek, { showDate = false, interactive = true } = {}) {
  const label = raceWeekCategoryLabel(item.category);
  const toggle = interactive && item.id
    ? ` data-a="raceweek:toggle" data-week="${esc(isoWeek)}" data-id="${esc(item.id)}" aria-pressed="${item.done ? 'true' : 'false'}"`
    : ' disabled';
  return `
      <button type="button" class="rw-chip rw-chip-${esc(item.category)}${item.done ? ' done' : ''}"${toggle}>
        <span class="rw-ic" aria-hidden="true">${raceWeekCategoryIcon(item.category)}</span>
        <span class="rw-cat">${esc(label)}</span>
        ${showDate ? `<span class="rw-date mono">${esc(formatShortDate(parseIsoDate(item.date)))}</span>` : ''}
        <span class="rw-label">${esc(item.label)}</span>
        ${item.note ? `<span class="rw-note">${esc(item.note)}</span>` : ''}
      </button>`;
}

/** The week header's race-week summary: "Race week: N items, M done" plus any items dated outside
 * this week's own 7 days (a race that is not on a Monday pushes carb-loading etc. into the
 * following week). The in-week items render as per-day strips (renderRaceWeekDayStrip). Renders
 * nothing for an empty/missing list. */
function renderRaceWeekChecklist(week, interactive = true) {
  const checklist = week.race_week_checklist;
  if (!checklist || checklist.length === 0) return '';
  const dayKeys = sessionsByDay(week).map((d) => dateKey(d.date));
  const { outside } = groupRaceWeekItems(checklist, dayKeys);
  const { total, done } = raceWeekSummary(checklist);
  return `
    <div class="race-week-checklist" data-a="week:race-week-checklist">
      <h4>Race week: ${total} item${total === 1 ? '' : 's'}, ${done} done</h4>
      ${outside.length ? `<div class="rw-strip rw-outside">${outside.map((i) => renderRaceWeekChip(i, week.iso_week, { showDate: true, interactive })).join('')}</div>` : ''}
    </div>`;
}

/** One day's race-week items as a compact strip above that day's sessions. */
function renderRaceWeekDayStrip(items, isoWeek, interactive) {
  if (!items || items.length === 0) return '';
  return `<div class="rw-strip">${items.map((i) => renderRaceWeekChip(i, isoWeek, { interactive })).join('')}</div>`;
}

/** Renders a pre-event fueling-plan Session's `structure` text (see
 * `isFuelingPlanSession`/`parseFuelingSummary` in plan.js) as its own
 * structured `.detail-section`, in `renderPlanSessionDetail`'s generic-
 * structure branch in place of `parseStructureBlocks`' graceful-degradation
 * prose-blob fallback. That fallback is correct for genuinely unlabeled
 * text, but this specific shape is real, per-segment structured data (feed
 * timestamps, serving counts, warnings) -- it deserves a scannable list,
 * not one undifferentiated paragraph. */
function renderFuelingPlanSection(session) {
  const { header, segments, warnings } = parseFuelingSummary(session.structure);
  return `
    <section class="detail-section fueling-plan-section" data-a="session:fueling-plan">
      <h4>Fueling plan</h4>
      ${header.map((line) => `<p class="detail-notes">${esc(line)}</p>`).join('')}
      ${segments.length ? `
      <ol class="fueling-segments">
        ${segments.map((s) => `<li>${esc(s)}</li>`).join('')}
      </ol>` : ''}
      ${warnings.length ? `
      <div class="fueling-warnings">
        <strong>Warnings</strong>
        <ul>${warnings.map((w) => `<li>${esc(w)}</li>`).join('')}</ul>
      </div>` : ''}
    </section>`;
}

/** A week whose planned sessions are all bike/strength/other (no swim at
 * all) has no meaningful swim "distance target" -- `week.target_volume_m`
 * is integer metres, a swim concept, and rendering "503 m" on a bike week
 * is a leftover artifact. Such a week reports planned training TIME instead
 * (sum of session durations). A week with any swim session, or no sessions
 * at all, keeps the metres total byte-for-byte as before. */
function weekVolumeLabel(week) {
  const sessions = week.sessions || [];
  const hasSwim = sessions.some((s) => (s.sport || '').startsWith('swim'));
  if (hasSwim || sessions.length === 0) {
    return `total <b>${week.target_volume_m.toLocaleString('en-US')} m</b>`;
  }
  const totalMin = sessions.reduce((sum, s) => sum + (s.duration_min || 0), 0);
  return `total <b>${formatDuration(totalMin)}</b>`;
}

function renderWeekCard(week, label, interactive = true) {
  const days = sessionsByDay(week);
  const { byDay: raceWeekByDay } = groupRaceWeekItems(week.race_week_checklist, days.map((d) => dateKey(d.date)));
  const hasHighlight = (daySessions) => daySessions.some((s) => classifySession(s).highlight);

  const dayRows = days.map((day) => `
    <div class="day-row${hasHighlight(day.sessions) ? ' hi' : ''}">
      <div class="dlabel"><div class="dow">${day.dow}</div><div class="date mono">${esc(formatShortDate(day.date))}</div></div>
      <div>${renderRaceWeekDayStrip(raceWeekByDay[dateKey(day.date)], week.iso_week, interactive)}${
        day.sessions.length > 0
          ? day.sessions.map((sess) => renderSession(sess, interactive)).join('')
          : '<div class="sess"><div class="body"><div class="meta">—</div></div></div>'
      }</div>
    </div>`).join('');

  return `
    <div class="week">
      <div class="week-head">
        <h3>${esc(label)}</h3>
        <span class="focus">${esc(week.focus)}</span>
        <span class="vol mono">${weekVolumeLabel(week)}</span>
      </div>
      ${week.adaptation_rationale ? `<div class="rationale"><b>Why this shape:</b> ${esc(week.adaptation_rationale)}</div>` : ''}
      ${renderRaceWeekChecklist(week, interactive)}
      <div class="days">${dayRows}</div>
    </div>`;
}

/** `detailId` is main.js's state.planSessionDetailId (athlete's own Plan tab)
 * or state.roster.sessionDetailId (coach's Training Plan sub-tab) -- null
 * shows the ordinary "This week"/"Next week" cards, a session id swaps the
 * whole section to a back button + renderPlanSessionDetail(...) instead,
 * same convention as renderTrainingDashboardBody's `detailId` handling for
 * workouts. `showGarminActions` (default `true`) just threads through to
 * renderPlanSessionDetail -- see that function's doc comment; the coach's
 * call site (renderRosterTrainingPlanBody) passes `false`. */
function renderWeeksSection(weeks, detailId, sessionPush, allWeeksOpen, showGarminActions = true, askCoach = null, ftpWatts = null) {
  if (detailId) {
    const session = findSessionById(weeks, detailId);
    if (session) {
      return `
    <section>
      <div class="s-head"><button type="button" class="btn-ghost" data-a="session:back">&larr; Back to plan</button></div>
      ${renderPlanSessionDetail(session, sessionPush, showGarminActions, askCoach, ftpWatts)}
    </section>`;
    }
  }

  const { focus, focusIsCurrent, upcoming, past } = partitionPlanWeeks(weeks);
  const pastWeeks = renderPastWeeksAccordion(past, allWeeksOpen, showGarminActions);

  // No current or future week: an explicit empty state, never a past week
  // (the 2026-08-18 defect -- see plan.js's pickCurrentAndNextWeek). Past
  // weeks stay reachable behind the collapsed control.
  if (!focus) {
    const hint = showGarminActions
      ? 'Ask the coach to plan it.'
      : 'Use &ldquo;Ask the AI coach&rdquo; above to draft one.';
    return `
    <section>
      <div class="s-head"><h2>The plan, day by day</h2></div>
      <p class="sub">No current plan yet. ${hint}</p>
      ${pastWeeks}
    </section>`;
  }

  const cards = [renderWeekCard(focus, `${focusIsCurrent ? 'This week' : 'Upcoming'} · ${weekRangeLabel(focus)}`, showGarminActions)];
  upcoming.forEach((week, i) => {
    const label = i === 0 && focusIsCurrent ? 'Next week' : 'Upcoming';
    cards.push(renderWeekCard(week, `${label} · ${weekRangeLabel(week)}`, showGarminActions));
  });

  return `
    <section>
      <div class="s-head">
        <h2>The plan, day by day</h2>
        <span class="note">built around real fixed events</span>
      </div>
      ${cards.join('')}
      ${pastWeeks}
    </section>`;
}

/** Past weeks in a collapsed `<details>` at the bottom of the Plan view --
 * hidden by default so the plan opens on the active week, but never lost.
 * Native `<details>`; main.js mirrors its open state (`weeks:toggle-all`)
 * so re-renders don't snap it shut. Renders nothing when there are none. */
function renderPastWeeksAccordion(pastWeeks, allWeeksOpen, interactive = true) {
  if (pastWeeks.length === 0) return '';
  const cards = pastWeeks
    .map((week) => renderWeekCard(week, `${week.iso_week} · ${weekRangeLabel(week)}`, interactive))
    .join('');
  return `
      <details class="all-weeks past-weeks"${allWeeksOpen ? ' open' : ''}>
        <summary data-a="weeks:toggle-all">Past weeks (${pastWeeks.length})</summary>
        ${cards}
      </details>`;
}

function weekRangeLabel(week) {
  const days = sessionsByDay(week);
  const first = days[0].date;
  const last = days[6].date;
  return `${formatShortDate(first)}–${formatShortDate(last)}`;
}

/** One `.block.race` marker card -- the same markup `renderMacroSection`
 * always rendered for its single `event`, factored out so it can be
 * rendered once per race (see that function's own docstring for why there
 * can now be more than one). `flexWeight` controls the card's width via
 * CSS flex, same units (relative "weeks") every training block already
 * uses so a race card sits comparably sized among them. */
function renderRaceMarkerCard(race, flexWeight) {
  return `
      <div class="block race" style="flex:${Math.max(1, Math.round(flexWeight))}">
        <div class="rr"><span class="em">🏝️</span><span class="t">${esc(race.name.split(/[—(]/)[0].trim())}<br>${esc(formatShortDate(parseIsoDate(race.event_date)))}</span></div>
      </div>`;
}

/** All the season's races this macro should show markers for, chronological
 * order, real `Event` objects (never bare ids) -- `macro.event_ids`
 * (engine/swim_coach/models.py's `MacroPlan.event_ids`, multi-race-season-
 * macro build) when a season-spanning macro populated it, else the single
 * `fallbackEvent` (every macro predating that build, or a single-race
 * macro/`scaffold_macro`/`scaffold_sharpening_macro`) -- exactly today's
 * one-marker behavior, unchanged, for every macro that isn't season-
 * spanning. An id in `event_ids` with no matching `Event` (deleted/
 * unsynced data) is dropped rather than rendering a broken card. */
function macroRaceMarkers(macro, events, fallbackEvent) {
  if (macro.event_ids && macro.event_ids.length > 0) {
    const byId = new Map((events || []).map((e) => [e.id, e]));
    return macro.event_ids
      .map((id) => byId.get(id))
      .filter(Boolean)
      .sort((a, b) => (a.event_date < b.event_date ? -1 : a.event_date > b.event_date ? 1 : 0));
  }
  return fallbackEvent ? [fallbackEvent] : [];
}

function renderMacroSection(macro, event, weeks, events) {
  if (!macro || !macro.blocks || macro.blocks.length === 0) {
    return `
    <section>
      <div class="s-head"><h2>The macro plan</h2></div>
      <p class="sub">No macro plan scaffolded yet.</p>
    </section>`;
  }

  const nowIdx = currentBlockIndex(macro.blocks);
  const maxVolume = Math.max(...macro.blocks.map((b) => b.weekly_volume_target_m), 1);
  // `weekly_volume_target_m` is metres only for a swim (distance-target)
  // event; for a duration-target event (bike) the same field carries
  // minutes -- so the unit label follows the event, same signal
  // plan.js's longSwimLadder already keys off. `m/wk` stays byte-identical
  // for every existing swim macro.
  const swimMacro = !event
    || ((!event.primary_sport || event.primary_sport === 'swim')
      && (!event.target_metric || event.target_metric === 'distance_m'));
  const volUnit = swimMacro ? 'm/wk' : 'min/wk';
  // Inclusive day-span (end - start + 1) BEFORE dividing by 7, not after --
  // the previous formula divided the exclusive day-diff by 7 and THEN added
  // 1, double-counting the "+1 for inclusive dates" adjustment and
  // overcounting every block by exactly one week (a real production taper
  // block, start_date=2026-10-12/end_date=2026-10-25 -- an exact 14-day/
  // 2-week span -- was mislabeled "3 wk", a 50% overcount; see
  // coach-load-visibility-and-narrative-polish PR for the full hand-check
  // against four real macro blocks).
  const totalWeeks = macro.blocks.reduce(
    (sum, b) => sum + Math.max(1, Math.round(((parseIsoDate(b.end_date) - parseIsoDate(b.start_date)) / 86400000 + 1) / 7)),
    0,
  );

  const blockEls = macro.blocks.map((block, i) => {
    // Math.max(1, ...) guard -- same as totalWeeks above and the race-marker
    // block below -- a block spanning 3 calendar days or fewer would
    // otherwise round DOWN to 0 weeks (Math.round(4/86400000... /7) can
    // land below 0.5), producing a nonsensical `flex:0` (a zero/degenerate-
    // width block) and a literal "0 wk" label. Every real block in this
    // athlete's own macro plan is at least a week long, but a future
    // shorter block (or a bad/edge-case date pair) must never render as
    // "0 wk" -- 1 week is the floor, not zero.
    const weeksInBlock = Math.max(1, Math.round(((parseIsoDate(block.end_date) - parseIsoDate(block.start_date)) / 86400000 + 1) / 7));
    const heightPct = Math.round((block.weekly_volume_target_m / maxVolume) * 100);
    return `
      <div class="block${i === nowIdx ? ' is-now' : ''}" style="flex:${weeksInBlock}">
        <div class="cap">
          <div class="ph">${esc(block.name)}</div>
          <div class="vol mono">${block.weekly_volume_target_m.toLocaleString('en-US')} ${volUnit}</div>
          <div class="wk">${esc(formatShortDate(parseIsoDate(block.start_date)))} – ${esc(formatShortDate(parseIsoDate(block.end_date)))} · ${weeksInBlock} wk</div>
          ${i === nowIdx ? '<span class="nowtag">Now</span>' : ''}
        </div>
        <div class="fill" style="height:${heightPct}%"></div>
      </div>`;
  });

  // Interleave a marker card for EVERY race the macro is aware of, not just
  // one appended at the very end -- Andrew, live, 2026-09-17: a season-
  // spanning macro (a multi-race macro) only ever showed its single
  // final target race, even though every earlier race it plans around
  // (`macro.event_ids`) is real, known data. Each race's card goes right
  // after the last training block that has already STARTED by its date --
  // e.g. a B-priority race with no dedicated block of its own (raced on
  // residual form, folded into whatever block already covers its date)
  // still gets its own marker, positioned where it actually falls in the
  // season, not silently dropped. A race before every block (shouldn't
  // happen for a real plan, but handled rather than vanishing) goes first.
  //
  // Real bug, live 2026-09-19: the original predicate checked `end_date <
  // raceDate` (the block has already ENDED), which misses exactly the
  // folded-in case above -- a race whose date falls INSIDE a block's own
  // span (e.g. Halloween Weekend, Oct 31, folded into the Oct 19-Nov 8
  // Sharpen block that was built for a LATER race) never satisfied that
  // check, so it grouped at the SAME insertion point as the race before
  // it (Peak Weekend, Oct 17) even though two real training weeks sit
  // between them -- both cards rendered touching, looking like a same-
  // weekend double-header. `start_date <= raceDate` (the block has
  // already STARTED, whether or not it's ended yet) correctly finds the
  // Sharpen block itself as Halloween's true chronological position.
  const raceMarkers = macroRaceMarkers(macro, events, event);
  const insertAfter = (raceDate) => {
    let idx = -1;
    macro.blocks.forEach((block, i) => {
      if (parseIsoDate(block.start_date) <= raceDate) idx = i;
    });
    return idx;
  };
  const racesByInsertIdx = new Map();
  raceMarkers.forEach((race) => {
    const idx = insertAfter(parseIsoDate(race.event_date));
    if (!racesByInsertIdx.has(idx)) racesByInsertIdx.set(idx, []);
    racesByInsertIdx.get(idx).push(race);
  });
  const raceCardsAt = (idx) => (racesByInsertIdx.get(idx) || [])
    .map((race) => renderRaceMarkerCard(race, totalWeeks * 0.14));

  const interleaved = [
    ...raceCardsAt(-1),
    ...blockEls.flatMap((blockEl, i) => [blockEl, ...raceCardsAt(i)]),
  ];

  const ladder = longSwimLadder(weeks, macro, event);
  const ladderHtml = ladder.length > 0 ? `
      <div class="ladder">
        <span>Long-swim ladder:</span>
        ${ladder.map((rung, i) => `${i > 0 ? '<span class="arrow">→</span>' : ''}${
          rung.connective
            ? `<span class="rung">${esc(rung.connective)}</span>`
            : `<span class="rung"><span class="k">${esc(rung.km)} k</span> · ${esc(rung.label)}</span>`
        }`).join('')}
      </div>` : '';

  return `
    <section>
      <div class="s-head">
        <h2>The macro plan</h2>
        <span class="note">bar height = weekly swim volume</span>
      </div>
      <div class="macro">
        <div class="macro-scroll"><div class="blocks">${interleaved.join('')}</div></div>
        <p class="macro-note">Weekly volume is periodized base → build → peak → taper toward the event. For a single-day continuous swim, the real work isn't weekly volume — it's the <b>long-swim ladder</b>: escalating continuous swims toward a peak a few weeks out.</p>
        ${ladderHtml}
      </div>
    </section>`;
}

// --- Detailed plan view (coach-ai-planning build) ---------------------------
// The coach-authored `MacroPlan` fields `renderMacroSection` above never shows: the
// week-by-week `MacroWeek` table, the `architecture` rationale, per-block meso detail
// (`purpose`/`limiter`/`key_sessions`/`hard_days_per_week`/`intensity_distribution`/
// `closing_test`), and the persisted `red_team` review (severity, evidence, the coach's
// fix/keep_as_is decision, and -- Andrew's decision 1 -- WHO decided: the athlete, or their
// human coach confirming on the athlete's behalf, never indistinguishable from each other).
// Shared, verbatim, by the athlete's own Plan tab (renderApp) and the roster's Training Plan
// sub-tab (renderRosterTrainingPlanBody) below. Degrades gracefully for a legacy macro
// authored before these fields existed: each section renders nothing (not an empty shell)
// when its own data is absent, so an old blocks-only macro shows just renderMacroSection's
// existing block chart, with no dangling empty sections trailing it.

/** severity -> the app's existing status-badge classes (Settings/health-status already
 * establish badge-fail=attention-worthy/red, badge-warn=amber, badge-ok=green) -- no new
 * color vocabulary invented for this build. */
function findingSeverityBadgeClass(severity) {
  if (severity === 'high') return 'badge badge-fail';
  if (severity === 'medium') return 'badge badge-warn';
  return 'badge badge-ok';
}

/** "Athlete confirmed" / "Coach confirmed" (with the coach's own slug, when known) --
 * `confirmed_by_role` defaults to 'athlete' server-side (engine/swim_coach/models.py's
 * `MacroRedTeamRecord`) for every record persisted before the coach-ai-planning build, so an
 * old finding with no `confirmed_by_role` key at all still reads correctly here. */
function findingConfirmedByLabel(finding) {
  const role = finding.confirmed_by_role || 'athlete';
  if (role === 'coach') {
    return finding.confirmed_by_id ? `Confirmed by coach (${finding.confirmed_by_id})` : 'Confirmed by coach';
  }
  return 'Confirmed by athlete';
}

function renderRedTeamFinding(finding) {
  const decisionLabel = finding.decision === 'fix' ? 'Fixed'
    : finding.decision === 'keep_as_is' ? 'Kept as-is'
      : 'Undecided';
  return `
      <div class="finding-card">
        <div class="finding-head">
          <span class="${findingSeverityBadgeClass(finding.severity)}">${esc((finding.severity || '').toUpperCase())}</span>
          <span class="finding-decision">${esc(decisionLabel)}</span>
        </div>
        <p class="finding-row"><b>Evidence:</b> ${esc(finding.evidence || '')}</p>
        <p class="finding-row"><b>If unaddressed:</b> ${esc(finding.consequence || '')}</p>
        <p class="finding-row"><b>Suggested fix:</b> ${esc(finding.fix || '')}</p>
        ${finding.decision_reason ? `<p class="finding-row"><b>Reason:</b> ${esc(finding.decision_reason)}</p>` : ''}
        ${finding.athlete_words ? `<p class="finding-words">&ldquo;${esc(finding.athlete_words)}&rdquo;</p>` : ''}
        ${finding.decision ? `<p class="finding-confirmed-by">${esc(findingConfirmedByLabel(finding))}</p>` : ''}
      </div>`;
}

function renderRedTeamSection(redTeam) {
  if (!redTeam || redTeam.length === 0) return '';
  return `
      <details class="all-weeks plan-detail-section">
        <summary data-a="plan-detail:toggle-red-team">Red-team review (${redTeam.length})</summary>
        ${redTeam.map(renderRedTeamFinding).join('')}
      </details>`;
}

function renderMacroWeekRow(week) {
  const tss = week.load_tss != null ? Math.round(week.load_tss).toLocaleString('en-US') : '—';
  const ctl = week.ctl_target != null ? Math.round(week.ctl_target) : '—';
  const hours = week.hours != null ? week.hours : '—';
  return `
        <tr>
          <td>${esc(formatShortDate(parseIsoDate(week.week_start)))}</td>
          <td>${esc(week.phase || '')}</td>
          <td>${esc(week.focus || '')}</td>
          <td class="mono">${esc(String(hours))}</td>
          <td class="mono">${esc(String(tss))}</td>
          <td class="mono">${esc(String(ctl))}</td>
          <td>${esc((week.key_sessions || []).join('; '))}</td>
          <td>${week.recovery ? 'Recovery' : ''}</td>
        </tr>`;
}

/** The `MacroWeek` table -- week, phase, focus, hours, TSS, CTL target, key sessions,
 * recovery. `load_tss` renders "—" (never a fabricated number) for an hours-only week: the
 * engine's own draft-time `load_tss_estimate` (backend/app/tools.py's
 * `_handle_author_macro_plan`) is a response-only convenience for that one chat turn, never
 * persisted onto `MacroWeek` itself, so this exported view has no estimate to show -- the
 * table header's own `*` footnote says so rather than silently implying a real number. */
function renderMacroWeekTable(weeks) {
  if (!weeks || weeks.length === 0) return '';
  const sorted = weeks.slice().sort((a, b) => (a.week_start < b.week_start ? -1 : a.week_start > b.week_start ? 1 : 0));
  const rows = sorted.map(renderMacroWeekRow).join('');
  return `
      <details class="all-weeks plan-detail-section" open>
        <summary data-a="plan-detail:toggle-week-table">Macro week-by-week table (${sorted.length})</summary>
        <div class="laps-table-wrap">
          <table class="laps-table macro-week-table">
            <thead>
              <tr><th>Week</th><th>Phase</th><th>Focus</th><th>Hours</th><th>TSS*</th><th>CTL target</th><th>Key sessions</th><th>Recovery</th></tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
        <p class="sub">* TSS is shown exactly as authored -- a blank cell means only hours were authored for that week, not a zero-load week.</p>
      </details>`;
}

function renderMesoBlockCard(block) {
  const rows = [];
  if (block.purpose) rows.push(`<p class="meso-row"><b>Purpose:</b> ${esc(block.purpose)}</p>`);
  if (block.limiter) rows.push(`<p class="meso-row"><b>Limiter:</b> ${esc(block.limiter)}</p>`);
  if (block.key_sessions && block.key_sessions.length) {
    rows.push(`<p class="meso-row"><b>Key sessions / progression:</b> ${esc(block.key_sessions.join('; '))}</p>`);
  }
  if (block.hard_days_per_week != null) rows.push(`<p class="meso-row"><b>Hard days/week:</b> ${esc(String(block.hard_days_per_week))}</p>`);
  if (block.intensity_distribution) rows.push(`<p class="meso-row"><b>Intensity distribution:</b> ${esc(block.intensity_distribution)}</p>`);
  if (block.closing_test) rows.push(`<p class="meso-row"><b>Closing test:</b> ${esc(block.closing_test)}</p>`);
  if (rows.length === 0) return ''; // a block with no meso fields authored -- nothing to add here
  return `
      <div class="meso-card">
        <h4>${esc(block.name)} · ${esc(formatShortDate(parseIsoDate(block.start_date)))}–${esc(formatShortDate(parseIsoDate(block.end_date)))}</h4>
        ${rows.join('')}
      </div>`;
}

function renderMesoBlockSection(blocks) {
  const cards = (blocks || []).map(renderMesoBlockCard).filter(Boolean).join('');
  if (!cards) return '';
  return `
      <details class="all-weeks plan-detail-section">
        <summary data-a="plan-detail:toggle-meso">Block-by-block detail</summary>
        ${cards}
      </details>`;
}

function renderArchitectureSection(architecture) {
  if (!architecture) return '';
  return `
      <details class="all-weeks plan-detail-section" open>
        <summary data-a="plan-detail:toggle-architecture">Why this plan is shaped this way</summary>
        <p class="architecture-text">${esc(architecture)}</p>
      </details>`;
}

/** The detailed plan view -- exported for both call sites (renderApp / renderRosterTrainingPlanBody)
 * and for direct unit testing. `null`/blocks-only `macro` renders '' (see module comment above). */
export function renderMacroPlanDetail(macro) {
  if (!macro) return '';
  const sections = [
    renderArchitectureSection(macro.architecture),
    renderMacroWeekTable(macro.weeks),
    renderMesoBlockSection(macro.blocks),
    renderRedTeamSection(macro.red_team),
  ].filter(Boolean).join('');
  if (!sections) return '';
  return `
    <section class="plan-detail">
      <div class="s-head"><h2>Plan detail &amp; reasoning</h2></div>
      ${sections}
    </section>`;
}

// --- CTL/ATL/TSB training-load chart (Dashboard tab + coach roster) --------
// Shared, verbatim render function for both surfaces (see plan.js's
// ctlAtlTsbChartGeometry module comment for the geometry math this
// consumes) -- renderTrainingDashboardBody (both the athlete's own Dashboard
// tab and the coach roster's acting-as-athlete view, since Build 1 moved
// this chart off the Plan tab and into the merged Log+History Dashboard)
// calls this same function with different `load` state; only the data
// source differs (main.js's loadPlanLoad vs. loadCoachLoad).

const LOAD_CHART_LINE_COLOR_VAR = { ctl: '--accent-ink', atl: '--c-strength', tsb: '--c-form' };

function loadChartPointsAttr(points) {
  return points.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
}

const WELLNESS_STAT_STATUS_TEXT = {
  'no-data': 'Not enough data yet',
  good: 'Within normal range',
  concerning: 'worth a look',
};

/** Renders one compact stat callout (resting HR or HRV) from a
 * `describeWellnessBaselineDeviation` field (`{value, status}`). `label` is
 * the stat's name; `concerningWord` supplies the field-specific reason a
 * `concerning` status is bad (opposite for the two fields -- "Elevated" for
 * resting HR, "Suppressed" for HRV -- see plan.js's
 * `describeWellnessBaselineDeviation` module comment on why the sign
 * conventions are never unified). A `null` value (no `resting_hr`/`hrv`
 * logged recently, or not enough history) renders an honest "not enough
 * data yet" state -- never a hidden element, never a bare 0.0%. */
function renderWellnessDeviationStat(label, { value, status }, concerningWord) {
  const displayValue = value === null ? '—' : `${value >= 0 ? '+' : ''}${value.toFixed(1)}%`;
  const statusText = status === 'concerning'
    ? `${concerningWord} — ${WELLNESS_STAT_STATUS_TEXT.concerning}`
    : WELLNESS_STAT_STATUS_TEXT[status];
  return `
      <div class="wellness-stat wellness-stat--${status}">
        <span class="wellness-stat-label">${esc(label)}</span>
        <span class="wellness-stat-value mono">${esc(displayValue)}</span>
        <span class="wellness-stat-status">${esc(statusText)}</span>
      </div>`;
}

/** The resting-HR/HRV baseline-deviation cross-check -- deliberately its
 * own visually distinct block (own heading, own callout styling, a dashed
 * divider above it) rather than a fourth line blended into the CTL/ATL/TSB
 * chart above, per this project's "multiple independent signals, not one
 * master number" convention: it's a physiologically-measured corroboration
 * of the sRPE-derived trend, not a component of it. Renders unconditionally
 * whenever `renderLoadChart` has `load.data` at all (even when the
 * CTL/ATL/TSB series itself is empty) -- wellness history and workout
 * history are independent logs, so one being empty says nothing about the
 * other. `deviation` may be `undefined` (older/partial payload) as well as
 * individually-`null` fields; `describeWellnessBaselineDeviation` treats
 * both the same honest way. */
function renderWellnessBaselineDeviation(deviation) {
  const described = describeWellnessBaselineDeviation(deviation);
  return `
    <div class="wellness-baseline-deviation">
      <h4>Resting HR / HRV cross-check</h4>
      <div class="wellness-stats">
        ${renderWellnessDeviationStat('Resting HR vs. 28-day baseline', described.restingHr, 'Elevated')}
        ${renderWellnessDeviationStat('HRV vs. 28-day baseline', described.hrv, 'Suppressed')}
      </div>
      <p class="load-chart-note">Resting heart rate and HRV are physiologically measured, not self-reported like the RPE behind the CTL/ATL/TSB chart above -- an independent cross-check, not a replacement for it. Treat a mismatch between the two as a reason to look closer, not as a verdict on which one is "right".</p>
    </div>`;
}

/** One shaded reference-band `<rect>`, shared by both the race-ready and
 * productive-training bands in `renderLoadChartSvg` below -- same geometry
 * shape (full plot width, `band.top`..`band.bottom` in the TSB panel's own
 * pixel space), differing only in which band and CSS class they use.
 * `isActive` (the athlete's LATEST TSB actually falls in this band) adds
 * `load-chart-band-active`, bumping the CSS opacity from .22 to .34 --
 * see plan.js's `PRODUCTIVE_TRAINING_TSB_BAND`/`RACE_DAY_TSB_BAND` doc
 * comments and index.html's matching rule. */
function renderLoadChartBandRect(geo, band, className, isActive) {
  const cls = `load-chart-band ${className}${isActive ? ' load-chart-band-active' : ''}`;
  return `<rect class="${cls}" x="${geo.plotLeft}" y="${band.top.toFixed(1)}" width="${(geo.plotRight - geo.plotLeft).toFixed(1)}" height="${Math.max(0, band.bottom - band.top).toFixed(1)}" />`;
}

/** A band's name, set into the band's own left edge, vertically centered --
 * "productive"/"race-ready" per the design spec, so the band reads as
 * self-labeled rather than requiring a separate legend entry to identify
 * which shaded region is which. */
function renderLoadChartBandLabel(geo, band, text) {
  const y = (band.top + band.bottom) / 2;
  return `<text x="${(geo.plotLeft + 8).toFixed(1)}" y="${y.toFixed(1)}" class="load-chart-band-label" dominant-baseline="middle">${esc(text)}</text>`;
}

/** The two UNNAMED zones above/below the two shaded bands -- "transitional"
 * (fresher than race-day useful) above the race-ready band, "high risk"
 * (fatigue outrunning the productive-training convention) below the
 * productive band -- labeled as small edge text per the design spec, with
 * no shaded rect of their own. The grey zone between the two named bands is
 * deliberately left unlabeled (per spec: it reads as itself). */
function renderLoadChartEdgeLabels(geo) {
  const transitionalY = (geo.tsbPlot.top + geo.raceBand.top) / 2;
  const highRiskY = (geo.productiveBand.bottom + geo.tsbPlot.bottom) / 2;
  return `
      <text x="${(geo.plotLeft + 8).toFixed(1)}" y="${transitionalY.toFixed(1)}" class="load-chart-edge-label" dominant-baseline="middle">transitional</text>
      <text x="${(geo.plotLeft + 8).toFixed(1)}" y="${highRiskY.toFixed(1)}" class="load-chart-edge-label" dominant-baseline="middle">high risk</text>`;
}

/** Shared caret-triangle points for one clamped TSB point, pointing further
 * up/down (off the plot) depending on which edge it landed on -- factored
 * out so both the generic clamp-caret pass below AND
 * `renderLoadChartLatestTsbLabel` (when the LATEST point is itself the one
 * that's clamped) draw the identical shape rather than two near-duplicate
 * inline calculations drifting apart over time. */
function caretPolygonPoints(x, y, geo, size) {
  const clampedHigh = Math.abs(y - geo.tsbPlot.top) < Math.abs(y - geo.tsbPlot.bottom);
  return clampedHigh
    ? `${(x - size).toFixed(1)},${(y + size).toFixed(1)} ${(x + size).toFixed(1)},${(y + size).toFixed(1)} ${x.toFixed(1)},${(y - size).toFixed(1)}`
    : `${(x - size).toFixed(1)},${(y - size).toFixed(1)} ${(x + size).toFixed(1)},${(y - size).toFixed(1)} ${x.toFixed(1)},${(y + size).toFixed(1)}`;
}

/** A small caret at the TSB panel's top/bottom edge for every index
 * `ctlAtlTsbChartGeometry` had to clamp into its (now data-fit, not fixed --
 * web/review-fixes-chart-scale fix 4) TSB domain (plan.js's `tsbClamped`)
 * -- flags an out-of-range point as an alarm worth a second
 * look, rather than silently drawing it as if it were merely at the edge of
 * "normal". The LATEST point is excluded here even when clamped -- it gets
 * its own combined caret+value marker from `renderLoadChartLatestTsbLabel`
 * instead (drawing both would either duplicate the shape or have the
 * latest-point circle painted on top of it, hiding the very alarm it's
 * meant to show). */
function renderLoadChartClampCarets(geo) {
  const lastIndex = geo.tsbPoints.length - 1;
  return geo.tsbClamped.filter((i) => i !== lastIndex).map((i) => {
    const p = geo.tsbPoints[i];
    return `<polygon class="load-chart-clamp-caret" points="${caretPolygonPoints(p.x, p.y, geo, 4)}" />`;
  }).join('');
}

/** Minimum vertical gap (px) between the CTL/ATL inline end-labels' text
 * baselines before they're pushed further apart -- `TSB = CTL - ATL`, so a
 * TSB reading near 0 means CTL and ATL are numerically close, which means
 * their pixel y-positions on the shared 0-anchored load axis land close
 * together too. Both labels using the same small fixed above-the-point
 * offset would then overlap right when the two lines are hardest to tell
 * apart on the chart itself -- exactly the wrong moment to lose the
 * legend. 14px is comfortably more than one line of this chart's small
 * inline-label text. */
const LOAD_CHART_END_LABEL_MIN_GAP = 14;

/** CTL/ATL's inline end-of-line name labels (the "legend moves inline"
 * change, replacing the old separate `.load-chart-legend` row for these two
 * lines) -- small colored text just to the left of each line's own
 * right-hand (most recent) point, colored to match the line itself. TSB's
 * own end-of-line identity is carried by `renderLoadChartLatestTsbLabel`
 * below instead (it needs a value, not just a name, right at that same
 * point, so the two are combined there rather than duplicated here).
 *
 * When the two points land close together vertically (see
 * `LOAD_CHART_END_LABEL_MIN_GAP`), whichever line is higher on screen (a
 * smaller SVG y) gets pushed further up and whichever is lower gets pushed
 * further down, instead of both using the same small offset -- separating
 * them regardless of which line happens to currently sit on top. */
function renderLoadChartLineEndLabels(geo) {
  const ctlEnd = geo.ctlPoints.at(-1);
  const atlEnd = geo.atlPoints.at(-1);
  const closeTogether = Math.abs(ctlEnd.y - atlEnd.y) < LOAD_CHART_END_LABEL_MIN_GAP;
  const ctlHigher = ctlEnd.y <= atlEnd.y;
  const ctlOffset = closeTogether ? (ctlHigher ? -9 : 9) : -5;
  const atlOffset = closeTogether ? (ctlHigher ? 9 : -9) : -5;
  return `
      <text x="${(ctlEnd.x - 6).toFixed(1)}" y="${(ctlEnd.y + ctlOffset).toFixed(1)}" text-anchor="end" class="load-chart-inline-label" style="fill:var(${LOAD_CHART_LINE_COLOR_VAR.ctl})">CTL</text>
      <text x="${(atlEnd.x - 6).toFixed(1)}" y="${(atlEnd.y + atlOffset).toFixed(1)}" text-anchor="end" class="load-chart-inline-label" style="fill:var(${LOAD_CHART_LINE_COLOR_VAR.atl})">ATL</text>`;
}

/** The TSB panel's last point: a filled dot plus a combined "TSB {value}"
 * label (name and number together, since this one point has to carry both
 * jobs -- the inline legend entry AND the "what is it right now" reading) --
 * per the design spec, "the answer to 'which band am I in' should be
 * visible without reading an axis." Anchored to the LEFT of the dot
 * (`text-anchor="end"`) because the last point always sits at the plot's
 * right edge (`plotRight`) -- anchoring right would push the label outside
 * the viewBox.
 *
 * When the latest point is ITSELF one `ctlAtlTsbChartGeometry` had to clamp
 * (`geo.tsbClamped`), the plain filled circle is replaced by the same
 * caret shape `renderLoadChartClampCarets` draws for every other clamped
 * point (see that function's own doc comment for why it excludes this
 * index) -- a circle drawn on top of a caret at the identical coordinates
 * would hide most of it, silently dropping the one alarm this marker most
 * needs to show. */
function renderLoadChartLatestTsbLabel(geo) {
  const { x, y, value } = geo.latestTsb;
  const valueText = `${value >= 0 ? '+' : ''}${value.toFixed(1)}`;
  const lastIndex = geo.tsbPoints.length - 1;
  const isClamped = geo.tsbClamped.includes(lastIndex);
  const marker = isClamped
    ? `<polygon class="load-chart-clamp-caret load-chart-clamp-caret-latest" points="${caretPolygonPoints(x, y, geo, 5)}" style="fill:var(${LOAD_CHART_LINE_COLOR_VAR.tsb})" />`
    : `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.5" style="fill:var(${LOAD_CHART_LINE_COLOR_VAR.tsb})" />`;
  return `
      ${marker}
      <text x="${(x - 8).toFixed(1)}" y="${(y - 8).toFixed(1)}" text-anchor="end" class="load-chart-inline-label" style="fill:var(${LOAD_CHART_LINE_COLOR_VAR.tsb})">${esc(`TSB ${valueText}`)}</text>`;
}

/** Two stacked panels (top: CTL/ATL "fitness & fatigue" on one shared,
 * 0-anchored axis; bottom: TSB "form" on its own fixed-domain axis),
 * sharing one x-axis rendered once at the very bottom -- see plan.js's
 * `ctlAtlTsbChartGeometry` module comment for why this replaced an earlier
 * single-axis, then dual-y-axis, design. */
function renderLoadChartSvg(geo) {
  const loadGridlines = geo.yTicks.map((t) => `
      <line x1="${geo.plotLeft}" y1="${t.y.toFixed(1)}" x2="${geo.plotRight}" y2="${t.y.toFixed(1)}" class="load-chart-gridline" />
      <text x="${(geo.plotLeft - 6).toFixed(1)}" y="${t.y.toFixed(1)}" class="load-chart-axis-label" text-anchor="end" dominant-baseline="middle">${esc(t.value)}</text>`).join('');

  // Shared x-axis: rendered once, below the TSB (bottom) panel -- there is
  // only ever one row of date/month labels for the whole chart, not one per
  // panel. `xTickMode` ('date' vs 'month', see plan.js) picks the label
  // format; 'month' is used only for the full-history "Season" window,
  // where a date per tick would be unreadably dense.
  const xTickLabels = geo.xTicks.map((t) => {
    const label = geo.xTickMode === 'month'
      ? formatMonthLabel(parseIsoDate(t.label))
      : formatShortDate(parseIsoDate(t.label));
    return `<text x="${t.x.toFixed(1)}" y="${(geo.tsbPlot.bottom + 18).toFixed(1)}" class="load-chart-axis-label" text-anchor="middle">${esc(label)}</text>`;
  }).join('');

  const productiveActive = geo.latestTsb.band === 'productive';
  const raceActive = geo.latestTsb.band === 'race-ready';

  return `
    <svg class="load-chart-svg" viewBox="0 0 ${geo.width} ${geo.height}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Training load chart: fitness (CTL) and fatigue (ATL) on a shared axis in the top panel, form (TSB) on its own panel below with productive-training and race-day reference bands">
      ${renderLoadChartBandRect(geo, geo.productiveBand, 'load-chart-band-productive', productiveActive)}
      ${renderLoadChartBandRect(geo, geo.raceBand, 'load-chart-band-race', raceActive)}
      ${loadGridlines}
      <line x1="${geo.plotLeft}" y1="${geo.tsbZeroY.toFixed(1)}" x2="${geo.plotRight}" y2="${geo.tsbZeroY.toFixed(1)}" class="load-chart-zero-line" />
      ${renderLoadChartBandLabel(geo, geo.productiveBand, 'productive')}
      ${renderLoadChartBandLabel(geo, geo.raceBand, 'race-ready')}
      ${renderLoadChartEdgeLabels(geo)}
      ${xTickLabels}
      <polyline class="load-chart-line load-chart-line-ctl" points="${loadChartPointsAttr(geo.ctlPoints)}" style="stroke:var(${LOAD_CHART_LINE_COLOR_VAR.ctl})" />
      <polyline class="load-chart-line load-chart-line-atl" points="${loadChartPointsAttr(geo.atlPoints)}" style="stroke:var(${LOAD_CHART_LINE_COLOR_VAR.atl})" />
      <polyline class="load-chart-line load-chart-line-tsb" points="${loadChartPointsAttr(geo.tsbPoints)}" style="stroke:var(${LOAD_CHART_LINE_COLOR_VAR.tsb})" />
      ${renderLoadChartClampCarets(geo)}
      ${renderLoadChartLineEndLabels(geo)}
      ${renderLoadChartLatestTsbLabel(geo)}
    </svg>`;
}

/** The window-selector pills above the chart (6 weeks / 12 weeks / Season --
 * `plan.js`'s `LOAD_CHART_WINDOW_OPTIONS`), reusing the roster sub-tab bar's
 * own `.subtab-bar`/`.subtab-btn` look verbatim -- same "pill row selects
 * one of a few named views" pattern, just above a chart instead of above a
 * tab body. `windowDays` is the currently-selected option's `days` (a
 * number, or `null` for "Season") -- `main.js`'s persisted
 * `state.loadWindowDays`. Each pill's `data-a` encodes its own `days` value
 * (`'season'` standing in for `null`, since `data-` attributes are always
 * strings) for `main.js`'s click handler to parse back out. */
function renderLoadChartWindowControls(windowDays) {
  return `
    <nav class="subtab-bar load-chart-window-controls" aria-label="Chart time window">
      ${LOAD_CHART_WINDOW_OPTIONS.map((opt) => {
        const key = opt.days === null ? 'season' : String(opt.days);
        const active = opt.days === windowDays;
        return `<button type="button" class="subtab-btn${active ? ' active' : ''}" data-a="load-chart:window:${key}" aria-current="${active ? 'page' : 'false'}">${esc(opt.label)}</button>`;
      }).join('')}
    </nav>`;
}

/** Athlete-facing wording for each of `classifyTsbBand`'s five band names,
 * for the one-line verdict below -- must follow the constants' own doc
 * comments (plan.js's `PRODUCTIVE_TRAINING_TSB_BAND`/`RACE_DAY_TSB_BAND`):
 * "productive" mid-build is expected and good, never phrased as a warning. */
const TSB_VERDICT_BAND_LABEL = {
  'high-risk': 'high-risk band',
  productive: 'productive band',
  'grey-zone': 'grey zone',
  'race-ready': 'race-ready band',
  transition: 'transitional band',
};

/** The single most useful line on the panel (design spec 3.6): a one-line,
 * plain-text verdict directly under the chart -- "can I see at a glance
 * whether my TSB is in the productive band, over-trained, or tapering
 * toward race-ready?", answered in one sentence, before the athlete has to
 * read the narrative below or the chart's own axes. Derived from the same
 * `describeCtlAtlTsbTrend` structure the narrative already uses (never a
 * second, independently-computed source of truth for the same numbers).
 * Returns `''` when there's no TSB reading at all (`!trend.hasData`) --
 * same empty-series case the chart/narrative already handle their own way. */
function renderLoadChartVerdict(trend) {
  if (!trend.hasData || !trend.tsb) return '';
  const bandLabel = TSB_VERDICT_BAND_LABEL[trend.tsb.band];
  let fitnessPhrase = '';
  if (trend.ctlTrend && trend.ctlTrend.status !== 'insufficient-window') {
    const { status, fromValue, toValue } = trend.ctlTrend;
    const verb = { rising: 'Fitness rising', falling: 'Fitness falling', flat: 'Fitness holding flat' }[status];
    fitnessPhrase = ` ${verb}, ${formatTrendValue(fromValue)} → ${formatTrendValue(toValue)} over ${CTL_ATL_TREND_WINDOW_DAYS} days.`;
  }
  return `<p class="load-chart-verdict">${esc(`Form ${formatTrendValue(trend.tsb.value)} · ${bandLabel}.${fitnessPhrase}`)}</p>`;
}

/** Formats a raw CTL/ATL/TSB number to one decimal for narrative prose --
 * these values arrive already 1-decimal rounded from `summarize_rollup`
 * (see `ctlAtlTsbChartGeometry`'s `roundToTenth` comment), so this only
 * ever normalizes trailing zeros/sign, never adds precision that isn't
 * really there. */
function formatTrendValue(value) {
  return value.toFixed(1);
}

function formatTrendDate(iso) {
  return formatShortDate(parseIsoDate(iso));
}

/** Short, actionable clause appended to each `classifyTsbBand` band's
 * SHORT narrative line (see `renderCtlAtlTsbNarrative`) -- a real
 * recommendation grounded only in the current TSB reading itself, never a
 * claim about specific planned future sessions (this function has no
 * access to future plan/session data, and shouldn't reach for it here).
 * `productive`'s wording matches the athlete's own example verbatim in
 * spirit ("TSB is in the productive range, keep an eye on this to keep it
 * here"); the other four follow the same level of concreteness. */
const TSB_BAND_ACTIONABLE_CLAUSE = {
  productive: 'keep an eye on this to keep it here',
  'high-risk': 'worth easing off over the next few sessions to let fatigue clear',
  'grey-zone': 'not currently in either reference band -- worth watching which way this moves',
  'race-ready': 'in range for race-day freshness',
  transition: "fresher than useful for training -- likely time to pick load back up if there's no race imminent",
};

/** Fuller explanatory clause for each band -- the pre-existing, more
 * detailed text (unchanged from before this reorder), now shown only in
 * the narrative's LONG/expanded form rather than by default. */
const TSB_BAND_LONG_CLAUSE = {
  'productive': `inside the ${PRODUCTIVE_TRAINING_TSB_BAND.low} to ${PRODUCTIVE_TRAINING_TSB_BAND.high} productive-training band -- expected and good while building, not a warning sign. Reaching the +${RACE_DAY_TSB_BAND.low} to +${RACE_DAY_TSB_BAND.high} race-ready band from here is the taper's job, not something that should already be true mid-block`,
  'high-risk': `below the ${PRODUCTIVE_TRAINING_TSB_BAND.low} to ${PRODUCTIVE_TRAINING_TSB_BAND.high} productive-training band -- fatigue is accumulating faster than that convention recommends; worth a closer look at recent load and wellness together, not just this number alone`,
  'grey-zone': `between the productive-training and race-ready bands -- neither deep in a training block nor freshening for a race`,
  'race-ready': `inside the +${RACE_DAY_TSB_BAND.low} to +${RACE_DAY_TSB_BAND.high} race-day reference band`,
  'transition': `above the +${RACE_DAY_TSB_BAND.low} to +${RACE_DAY_TSB_BAND.high} race-day reference band -- fresher than race day calls for, likely losing fitness if held here long`,
};

/** Renders `describeCtlAtlTsbTrend`'s structured summary as the athlete-
 * facing "what the numbers say" prose -- the "useful coach guidance below
 * the load graph" this whole feature is for (an athlete's spouse's own
 * description of a hand-written narrative interpretation of this same
 * chart, judged more useful day-to-day than the generic methodology
 * caption that used to sit directly under it -- see `renderLoadChart`'s
 * own comment for where that caption moved).
 *
 * **Ordering (actionable-first, caveats-last)**: this used to lead with the
 * warmup/cold-start caveat, then CTL, then ATL, then TSB last -- and only
 * ever showed the FIRST of those by default, which meant the caveat (not
 * the actual guidance) was usually the only thing an athlete saw without
 * tapping "more". Direct athlete feedback: "the part shown 'this series
 * has 66 days blah blah blah' belongs at the bottom. Put the two or three
 * actionable sentences at top." This reorders to TSB (with a short
 * actionable clause) -> CTL trend -> ATL spike (when present/non-flat) ->
 * warmup caveat, and shows every one of those EXCEPT the caveat by
 * default -- the caveat is always last and always hidden behind "more",
 * regardless of how many other lines there are, since it's a
 * data-maturity disclaimer, not something to act on today.
 *
 * **Two-level short/long structure**: each fact is a `{ short, long }`
 * pair rather than one flat string. The TSB line specifically needs a
 * distinct short form (band + one actionable clause, e.g. "in the
 * productive band -- keep an eye on this to keep it here") versus its
 * long form (the fuller "expected and good while building..." explanation
 * that used to be the whole line) -- see `TSB_BAND_ACTIONABLE_CLAUSE`/
 * `TSB_BAND_LONG_CLAUSE`. CTL-trend and ATL-spike currently reuse the same
 * text for both short and long (already concise, factual sentences); the
 * warmup caveat only ever has a long form, since it never appears short.
 * Default (non-expanded) view renders every default-visible line's
 * `.short`; expanded view renders every line's `.long`, with the caveat
 * appended at the very end. The ATL-spike sentence keeps stating the real,
 * already-computed `atlSpike.fromDate`/`toDate`/values plainly (never a
 * vague "big training day" guess) -- per the athlete's explicit "not a
 * guess - must have been big training day, read the data" instruction.
 *
 * Returns `''` when `!trend.hasData` -- same empty-series case
 * `ctlAtlTsbChartGeometry` already renders its own "not enough data yet"
 * message for, so this narrative doesn't duplicate that.
 *
 * "More" toggle: same one-way, state-tracked "Show more" convention
 * `main.js`'s `state.dashboardFeedExpanded`/`state.roster.feedExpanded`
 * already use for the Training Dashboard feed (see
 * `handleShowMoreDashboardFeed`'s doc comment there), reused here via
 * `expanded` rather than inventing a second truncation mechanism.
 *
 * Takes the already-computed `trend` (`describeCtlAtlTsbTrend`'s result),
 * not the raw `series` -- `renderLoadChart` computes it once and passes it
 * to both this function and `renderLoadChartVerdict`, rather than each
 * independently re-deriving the identical structure from the same series
 * on every render. */
function renderCtlAtlTsbNarrative(trend, { expanded = false } = {}) {
  if (!trend.hasData) return '';

  // Default-visible facts, in actionable-first priority order: TSB (with
  // its short actionable clause) -> CTL trend -> ATL spike (when present
  // and non-flat). Each is a { short, long } pair.
  const lines = [];

  if (trend.tsb) {
    const { value, band, date } = trend.tsb;
    const bandLabel = TSB_VERDICT_BAND_LABEL[band];
    lines.push({
      short: `TSB (form) is ${formatTrendValue(value)}, in the ${bandLabel} -- ${TSB_BAND_ACTIONABLE_CLAUSE[band]}.`,
      long: `TSB (form) is currently ${formatTrendValue(value)} as of ${formatTrendDate(date)} -- ${TSB_BAND_LONG_CLAUSE[band]}.`,
    });
  }

  if (trend.ctlTrend) {
    let text;
    if (trend.ctlTrend.status === 'insufficient-window') {
      text = `Not enough history yet (${trend.ctlTrend.historyDays} day${trend.ctlTrend.historyDays === 1 ? '' : 's'}) to compare CTL over a ${trend.ctlTrend.requiredWindowDays}-day window.`;
    } else {
      const { status, fromDate, toDate, fromValue, toValue } = trend.ctlTrend;
      const verb = { rising: 'climbed', falling: 'dropped', flat: 'held roughly flat' }[status];
      text = `CTL (fitness) has ${verb}${status === 'flat' ? '' : ' steadily'} from ${formatTrendDate(fromDate)} to ${formatTrendDate(toDate)}: ${formatTrendValue(fromValue)} → ${formatTrendValue(toValue)}.`;
    }
    lines.push({ short: text, long: text });
  }

  if (trend.atlSpike && trend.atlSpike.direction !== 'flat') {
    const { fromDate, toDate, fromValue, toValue, direction } = trend.atlSpike;
    const verb = direction === 'up' ? 'jumped' : 'dropped';
    const dateRange = `${formatTrendDate(fromDate)}–${formatTrendDate(toDate)}`;
    lines.push({
      short: `ATL (fatigue) ${verb} from ${formatTrendValue(fromValue)} to ${formatTrendValue(toValue)} across ${dateRange} -- most likely a big training day; a few shorter days will shed the fatigue.`,
      long: `ATL (fatigue) ${verb} from ${formatTrendValue(fromValue)} to ${formatTrendValue(toValue)} across ${dateRange} -- the biggest recent swing, most likely tracking a big training day or block.`,
    });
  }

  // Warmup/cold-start caveat: ALWAYS last, and only ever rendered in the
  // expanded/"more" view, regardless of how many other lines exist above --
  // it's a data-maturity disclaimer, not something actionable today (the
  // athlete's own "put longer explanation and filling the pipeline in the
  // more^ section" instruction).
  let warmupLong = null;
  if (trend.warmup === 'cold-start') {
    warmupLong = `Only ${trend.historyDays} day${trend.historyDays === 1 ? '' : 's'} of logged history so far -- CTL and ATL are still climbing up from zero and don't yet reflect real fitness/fatigue levels. Read everything above as provisional until more history accumulates.`;
  } else if (trend.warmup === 'warming-up') {
    warmupLong = `This series has ${trend.historyDays} days of history -- past the point where CTL/ATL are pure zero-artifacts, but not yet "fully warmed up" by this model's own standard. Read the trend above as directionally useful, not yet a fully mature fitness estimate.`;
  }

  if (lines.length === 0 && !warmupLong) return '';

  const visibleLines = expanded
    ? [...lines.map((l) => l.long), ...(warmupLong ? [warmupLong] : [])]
    : lines.map((l) => l.short);
  // "More" is offered whenever there's more to show than the default view
  // already shows -- which is always true when reached: `trend.tsb` (and
  // therefore a TSB line whose `long` always differs from its `short`) is
  // guaranteed present here, since `describeCtlAtlTsbTrend` only ever
  // returns a null `tsb` alongside `!hasData`, which already returned early
  // above. So this reduces to simply "not already expanded" -- not, e.g.,
  // "only if the warmup caveat exists," which would wrongly suggest a case
  // (no lines differ AND no warmup caveat) that can't actually occur.
  const hasMore = !expanded;

  return `
    <div class="load-chart-narrative">
      <h4>What the numbers say</h4>
      ${visibleLines.map((line) => `<p>${esc(line)}</p>`).join('')}
      ${hasMore ? '<button type="button" class="btn-ghost load-chart-narrative-more" data-a="load-chart:narrative-more">more</button>' : ''}
    </div>`;
}

/**
 * Renders the CTL ("fitness") / ATL ("fatigue") / TSB ("form") training-load
 * chart -- shared verbatim by `renderTrainingDashboardBody` on both the
 * athlete's own Dashboard tab and the coach roster's acting-as-athlete
 * view; only the `load` state (and a couple of per-surface options, below)
 * differs between the two call sites.
 *
 * `load` follows this app's usual async-state shape (`{status, data, error}`
 * -- same convention as `state.plan`/`state.roster.workouts`), where
 * `data.ctl_atl_tsb` is the `[dateIso, ctl, atl, tsb]` series from
 * `GET /api/plan/load` / `GET /api/coach/athletes/{slug}/load`.
 *
 * **Two-panel rebuild (web/two-panel-load-chart):** CTL and ATL now share
 * one 0-anchored axis in a top panel; TSB gets its own fixed-domain panel
 * below, with the productive-training/race-day reference bands finally
 * living somewhere they can't be misread as applying to the CTL line
 * passing through them. See `ctlAtlTsbChartGeometry`'s module comment in
 * plan.js for the full history of why (single-axis, then dual-axis, then
 * this).
 *
 * Panel order, top to bottom (design spec 3.6 -- "chart panel density"):
 * window-selector pills, the two-panel SVG, a one-line plain-text VERDICT
 * (`renderLoadChartVerdict` -- the single most useful line on the panel),
 * the narrative (`renderCtlAtlTsbNarrative`, now truncated to its first
 * line by default), then the collapsed-by-default methodology `<details>`.
 * The old separate three-line legend row is gone -- CTL/ATL/TSB are now
 * named inline at each line's own right-hand end point instead (see
 * `renderLoadChartSvg`), and the two bands are named directly on their own
 * shaded rects.
 *
 * `options`:
 *   - `windowDays` (default `LOAD_CHART_WINDOW_DAYS`): which of
 *     `LOAD_CHART_WINDOW_OPTIONS` is active -- `null` means the full
 *     series ("Season"), rendered with month-labeled x-ticks instead of
 *     dates. Threaded down from `main.js`'s persisted `state.loadWindowDays`
 *     via `renderTrainingDashboardBody`.
 *   - `narrativeExpanded` (default `false`): whether the narrative's "more"
 *     toggle has been opened -- `main.js`'s
 *     `state.loadNarrativeExpanded`/`state.roster.narrativeExpanded`.
 *   - `showWellnessInline` (default `true`): whether the resting-HR/HRV
 *     baseline-deviation cross-check (`renderWellnessBaselineDeviation`)
 *     renders inline here. The coach roster's acting-as-athlete view keeps
 *     it here (its default); the athlete's OWN Dashboard call site passes
 *     `false` and renders it inside the Check-in tab instead (see
 *     `renderCheckinTab`) -- the coach has no Check-in-tab equivalent to
 *     move it to, and losing this signal there was never in scope.
 */
export function renderLoadChart(load, {
  windowDays = LOAD_CHART_WINDOW_DAYS, narrativeExpanded = false, showWellnessInline = true,
} = {}) {
  if (!load || load.status === 'idle') return '';
  if (load.status === 'loading' && !load.data) {
    return '<div class="panel load-chart-panel"><h3>Training load</h3><p class="sub">Loading training load&hellip;</p></div>';
  }
  if (load.status === 'error') {
    return `<div class="panel load-chart-panel"><h3>Training load</h3><div class="hist-error">Couldn't load training load: ${esc(load.error)}</div></div>`;
  }
  if (!load.data) return '';

  const series = load.data.ctl_atl_tsb || [];
  // Chart window: the selected LOAD_CHART_WINDOW_OPTIONS entry, not the
  // athlete's whole history by default -- for mobile readability (see
  // LOAD_CHART_WINDOW_DAYS's own doc comment in plan.js). `windowDays ===
  // null` ("Season") keeps the full series and switches the x-axis to
  // month labels. The narrative/verdict below intentionally keep using the
  // FULL `series`, not this slice, since their warmup/history-length read
  // needs the athlete's real full history, not just what fits on screen.
  const chartSeries = windowDays === null ? series : series.slice(-windowDays);
  const geo = ctlAtlTsbChartGeometry(chartSeries, { xTickMode: windowDays === null ? 'month' : 'date' });

  const trend = describeCtlAtlTsbTrend(series);

  const body = geo.isEmpty
    ? '<p class="sub">Not enough logged training yet to show a fitness/fatigue trend.</p>'
    : renderLoadChartSvg(geo);

  const verdict = geo.isEmpty ? '' : renderLoadChartVerdict(trend);
  const narrative = geo.isEmpty ? '' : renderCtlAtlTsbNarrative(trend, { expanded: narrativeExpanded });

  return `
    <div class="panel load-chart-panel">
      <h3>Training load (CTL / ATL / TSB)</h3>
      ${renderLoadChartWindowControls(windowDays)}
      ${body}
      ${verdict}
      ${narrative}
      <details class="load-chart-methodology">
        <summary>How this chart works</summary>
        <p class="load-chart-note">CTL ("fitness") and ATL ("fatigue") are 42-day/7-day exponentially weighted averages of daily training load; TSB ("form") is CTL minus ATL. These time constants are the standard cycling/TrainingPeaks convention, carried over as a starting point -- not yet verified for swimming specifically. The two shaded bands, in the panel below, are the same convention's other commonly-cited zones: the lower one (${PRODUCTIVE_TRAINING_TSB_BAND.low} to ${PRODUCTIVE_TRAINING_TSB_BAND.high} TSB) is where productive training typically happens; the upper one (+${RACE_DAY_TSB_BAND.low} to +${RACE_DAY_TSB_BAND.high} TSB) is a commonly-targeted range in cycling coaching practice on race day. Like the time constants above, this is not a swim-specific or peer-reviewed target for either band -- individual variation is large, so your own best-performance history is a better guide than either generic band. CTL and ATL share one axis in the top panel, scaled to fit your own recent numbers rather than a fixed range; TSB has its own panel below, similarly scaled to your own recent form (plus room for the productive-training band) so the line isn't squashed flat -- the race-day band is drawn wherever it falls on that scale, which means it may sit off-screen on a week your form never gets that fresh.</p>
      </details>
      ${showWellnessInline ? renderWellnessBaselineDeviation(load.data.wellness_baseline_deviation) : ''}
    </div>`;
}

function renderZonesPanel(athlete) {
  const zones = athlete.zones;
  if (!zones) return '<div class="panel"><h3>Pace anchors</h3><p class="sub">No zones set yet.</p></div>';

  const order = ['Z2', 'Z3', 'Z4', 'Z5'].filter((z) => zones[z]);
  const cssLabel = athlete.css_pace_s_per_100m ? formatPace(athlete.css_pace_s_per_100m) : null;

  const rows = order.map((zoneName, i) => {
    const zone = zones[zoneName];
    const lo = formatPace(zone.pace_lo_s);
    const hi = formatPace(zone.pace_hi_s);
    let paceText;
    if (lo && hi) paceText = `${lo}–${hi}`;
    else if (hi) paceText = `≤ ${hi}`;
    else if (lo) paceText = `${lo}+`;
    else paceText = '—';
    // Visual-only ramp (increasing intensity left→right); not derived from
    // the actual pace delta between zones.
    const widthPct = 55 + Math.round((i / Math.max(1, order.length - 1)) * 45);
    return `
      <div class="zrow">
        <span class="z">${esc(zoneName)}</span>
        <span class="zbar-track"><span class="zbar" style="width:${widthPct}%"></span></span>
        <span class="p mono">${esc(paceText)}</span>
      </div>`;
  }).join('');

  return `
    <div class="panel">
      <h3>Pace anchors${cssLabel ? ` · CSS ${esc(cssLabel)} /100m` : ''}</h3>
      <div class="zones">${rows}</div>
      <p style="font-size:12.5px; color:var(--ink-soft); margin-top:12px;">Pool pace is the intensity anchor (no power meter in the water). Open-water targets adjust for chop, sighting and wetsuit.</p>
    </div>`;
}

function renderLegendPanel() {
  const items = SESSION_LEGEND.map((item) => `
    <span class="li">${renderSessionMarker(item.key, item.colorVar)}${esc(item.label)}</span>`).join('');
  return `
    <div class="panel">
      <h3>Session types</h3>
      <div class="legend">${items}</div>
      <p style="font-size:12.5px; color:var(--ink-soft); margin-top:14px;">The AI coach plans <b>around</b> the coach-set pool sessions — it owns the open water, long swims, strength, and recovery.</p>
    </div>`;
}

/** A compact, collapsed-by-default zone/terms reference for the Plan tab --
 * "easy to ignore when not needed, easy to find when it is" (the athlete
 * feedback this whole pass responds to was about workouts not making
 * sense without a coach walking through them, so the terms/zones used
 * throughout this tab need to be reachable, but a wall of definitions
 * bolted permanently onto the page would be exactly the wrong fix).
 * Native `<details>`, matching `renderPastWeeksAccordion`'s own affordance
 * (works with no JS, keyboard-accessible, survives offline) -- deliberately
 * its own `.glossary` class rather than reusing `.all-weeks` so main.js's
 * capture-phase `toggle` listener can track this accordion's open state
 * independently (toggling the glossary must not also mark the unrelated
 * all-weeks accordion open, or vice versa). `ZONE_GLOSSARY`/`TERM_GLOSSARY`
 * (plan.js) are the actual data -- real CSS-relative offsets from
 * engine/swim_coach/zones.py, not invented numbers. */
function renderGlossaryPanel(open) {
  const zoneRows = ZONE_GLOSSARY.map((z) => `
        <div class="glossary-zone-row">
          <span class="z mono">${esc(z.zone)}</span>
          <span class="range mono">${esc(z.range)}</span>
          <span class="character">${esc(z.character)}</span>
        </div>`).join('');
  const termRows = TERM_GLOSSARY.map((t) => `
        <dt>${esc(t.term)}</dt>
        <dd>${esc(t.def)}</dd>`).join('');

  return `
      <details class="glossary"${open ? ' open' : ''}>
        <summary data-a="glossary:toggle">Terms &amp; zones</summary>
        <div class="glossary-content">
          <h4>Zones (CSS-anchored)</h4>
          <div class="glossary-zones">${zoneRows}</div>
          <h4>Terms</h4>
          <dl class="glossary-terms">${termRows}</dl>
        </div>
      </details>`;
}

export function renderApp(data, planSessionDetailId) {
  const { athlete, events, macro, weeks, sessionPush, allWeeksOpen, glossaryOpen, askCoach } = data;
  const event = macroTargetEvent(macro, events);

  return `
    <div class="wrap">
      ${renderMasthead(athlete, event, events)}
      ${renderGoalsCard(athlete?.goals)}
      ${renderWeeksSection(weeks, planSessionDetailId, sessionPush, allWeeksOpen, true, askCoach, athlete?.ftp_watts ?? null)}
      ${renderMacroSection(macro, event, weeks, events)}
      ${renderMacroPlanDetail(macro)}
      <div class="foot">
        ${renderLegendPanel()}
        ${renderZonesPanel(athlete)}
      </div>
      ${renderGlossaryPanel(glossaryOpen)}
      <p class="disc">Generated from ${esc(athlete.name)}'s live plan data on the swim-coach engine. Distances marked ~ are estimates until each session is logged.</p>
    </div>`;
}

// --- Race-day checklist overlay ----------------------------------------------------------
// Full-screen, state-driven (main.js state.raceDay), so it survives the innerHTML re-render and
// a reload. `rd` = { open, status: 'loading'|'ready'|'error', plan, error, tab, name, date,
// pending }.

function renderRaceDayItemRow(i) {
  const origin = i.sectionTitle ? `<span class="rd-origin">${esc(i.sectionTitle)}</span>` : '';
  return `
        <div class="rd-row">
          <button type="button" class="rd-item${i.checked ? ' checked' : ''}" data-a="raceday:check" data-id="${esc(i.id)}" aria-pressed="${i.checked ? 'true' : 'false'}">
            <span class="rd-box" aria-hidden="true">${i.checked ? '✓' : ''}</span>
            <span class="rd-text">${esc(i.text)}</span>
            ${origin}
            ${(i.tags || []).length ? `<span class="rd-tags">${i.tags.map((t) => esc(t)).join(' · ')}</span>` : ''}
          </button>
          <button type="button" class="rd-del" data-a="raceday:remove" data-id="${esc(i.id)}" aria-label="Remove ${esc(i.text)}"><span aria-hidden="true">✕</span></button>
        </div>`;
}

function renderRaceDayAddForm(draft) {
  return `
      <div class="rd-add">
        <input type="text" id="raceday-add-input" data-form="raceday-add" data-field="draft" maxlength="${MAX_ITEM_TEXT}" placeholder="Add an item" aria-label="New checklist item" value="${esc(draft || '')}" autocomplete="off" enterkeyhint="done">
        <button type="button" class="btn-ghost rd-add-btn" data-a="raceday:add">Add</button>
      </div>`;
}

function renderRaceDayChecklistBody(plan, draft = '') {
  const { sections, completed } = checklistView(plan);
  if (sections.length === 0 && completed.length === 0) return `<p class="sub">No items for the active weather tags.</p>${renderRaceDayAddForm(draft)}`;
  const open = sections.map((sec) => `
      <section class="rd-section">
        <h3>${esc(sec.title)} <span class="rd-count mono">${sec.done}/${sec.total}</span></h3>
        ${sec.items.map((i) => renderRaceDayItemRow(i)).join('')}
      </section>`).join('');
  const done = completed.length === 0 ? '' : `
      <section class="rd-section rd-completed">
        <h3>Completed <span class="rd-count mono">${completed.length}</span></h3>
        ${completed.map((i) => renderRaceDayItemRow(i)).join('')}
      </section>`;
  return open + done + renderRaceDayAddForm(draft);
}

const TL_RULE_INPUTS = [
  ['not_later_than', 'Not later than'],
  ['not_earlier_than', 'Not earlier than'],
  ['only_if_start_after', 'Only if start after'],
  ['only_if_start_before', 'Only if start before'],
];

function renderTimelineEditRows(plan) {
  const shown = new Map(timelineClock(plan).map((e) => [e.id, e]));
  const field = (e, name) => `data-form="raceday-tl" data-tl="${esc(e.id)}" data-field="${name}"`;
  return plan.timeline.map((e) => {
    const c = shown.get(e.id);
    const when = c ? (c.time ? formatClockTime(c.time) : 'no start time') : 'hidden at this start';
    const anchor = e.after ? (plan.timeline.find((t) => t.id === e.after)?.label || e.after) : '';
    const timing = e.day === 'eve'
      ? `<label class="rd-tl-f">At <input type="time" ${field(e, 'at')} value="${esc(e.at || '')}"></label>`
      : e.after
        ? `<label class="rd-tl-f">Min after ${esc(anchor)} <input type="number" inputmode="numeric" step="5" ${field(e, 'after_min')} value="${esc(e.after_min ?? 0)}"></label>`
        : `<label class="rd-tl-f">Min from start <input type="number" inputmode="numeric" step="5" ${field(e, 'offset_min')} value="${esc(e.offset_min ?? 0)}"></label>`;
    const rules = e.day === 'eve' ? '' : TL_RULE_INPUTS
      .map(([name, text]) => `<label class="rd-tl-f">${text} <input type="time" ${field(e, name)} value="${esc(e[name] || '')}"></label>`)
      .join('');
    return `
        <li class="rd-tl-edit${e.is_start ? ' start' : ''}" data-tl="${esc(e.id)}">
          <div class="rd-tl-edit-head"><span class="rd-tl-time mono">${esc(when)}</span>
            ${e.is_start ? '' : `<button type="button" class="btn-ghost rd-tl-rm" data-a="raceday:tl-remove" data-tl="${esc(e.id)}" aria-label="Remove ${esc(e.label)}">Remove</button>`}</div>
          <input type="text" class="rd-tl-name" aria-label="Name" ${field(e, 'label')} value="${esc(e.label)}" maxlength="80">
          <div class="rd-tl-fields">${timing}${rules}</div>
        </li>`;
  }).join('');
}

function renderRaceDayTimelineBody(plan, now, editing = false) {
  const hint = plan.start_time ? '' : '<p class="sub">Set a start time to see clock times.</p>';
  const toggle = `<div class="rd-tl-bar">
      <button type="button" class="btn-ghost" data-a="raceday:tl-edit" aria-pressed="${editing ? 'true' : 'false'}">${editing ? 'Done' : 'Edit timeline'}</button>
      ${editing ? '<button type="button" class="btn-ghost" data-a="raceday:tl-add">Add item</button><button type="button" class="btn-ghost" data-a="raceday:tl-add-eve">Add evening item</button>' : ''}
      ${editing && plan.timeline_edited ? '<button type="button" class="btn-ghost" data-a="raceday:tl-reset">Reset to template</button>' : ''}
    </div>`;
  if (editing) return `${hint}${toggle}<ol class="rd-timeline rd-timeline-edit">${renderTimelineEditRows(plan)}</ol>`;
  const clock = timelineClock(plan);
  const pos = timelinePosition(clock, plan.date, now);
  const anchorId = timelineAnchorId(clock, pos.currentId);
  const rows = clock.map((e) => {
    const cls = ['rd-tl-row', e.is_start ? 'start' : '', e.id === pos.currentId ? 'current' : '', e.id === pos.nextId ? 'next' : ''].filter(Boolean).join(' ');
    const when = e.time ? formatClockTime(e.time)
      : (e.after ? `+${e.after_min || 0} min after` : `${e.offset_min > 0 ? '+' : ''}${e.offset_min} min`);
    return `
        <li class="${cls}" data-tl="${esc(e.id)}"${e.id === anchorId ? ' data-anchor="1"' : ''}>
          <span class="rd-tl-time mono">${esc(when)}</span>
          <span class="rd-tl-label">${esc(e.label)}${e.day === 'eve' ? ' <span class="rd-tl-eve">evening before</span>' : ''}${e.id === pos.currentId ? ' <span class="rd-tl-now">now</span>' : ''}${e.id === pos.nextId ? ' <span class="rd-tl-now">next</span>' : ''}</span>
        </li>`;
  }).join('');
  return `${hint}${toggle}<ol class="rd-timeline">${rows}</ol><div class="rd-tl-spacer" aria-hidden="true"></div>`;
}

export function renderRaceDayOverlay(rd, online = true, now = new Date()) {
  if (!rd || !rd.open) return '';
  const plan = rd.status === 'ready' ? rd.plan : null;
  const tab = rd.tab === 'timeline' ? 'timeline' : 'list';
  const progress = plan ? planProgress(plan) : null;
  let body;
  if (rd.status === 'loading') body = '<p class="sub">Loading checklist…</p>';
  else if (!plan) body = `<div class="conn-result fail">${esc(rd.error || 'Could not load the checklist.')}</div>`;
  else {
    body = `
      <div class="rd-controls">
        <label class="rd-start">Start time
          <input type="time" id="raceday-start" data-form="raceday" data-field="start_time" value="${esc(plan.start_time || '')}">
        </label>
        <div class="rd-tags-row" role="group" aria-label="Weather and conditions">
          ${allTags(plan).map((t) => `<button type="button" class="rd-tag${(plan.active_tags || []).includes(t) ? ' on' : ''}" data-a="raceday:tag" data-tag="${esc(t)}" aria-pressed="${(plan.active_tags || []).includes(t) ? 'true' : 'false'}">${esc(t)}</button>`).join('')}
        </div>
      </div>
      <div class="rd-tabs-wrap" id="race-overlay-tabs">
        <div class="rd-tabs" role="tablist">
          <button type="button" role="tab" class="rd-tab${tab === 'list' ? ' on' : ''}" data-a="raceday:tab" data-tab="list" aria-selected="${tab === 'list'}">Checklist ${progress.done}/${progress.total}</button>
          <button type="button" role="tab" class="rd-tab${tab === 'timeline' ? ' on' : ''}" data-a="raceday:tab" data-tab="timeline" aria-selected="${tab === 'timeline'}">Timeline</button>
        </div>
      </div>
      ${tab === 'list' ? renderRaceDayChecklistBody(plan, rd.addDraft) : renderRaceDayTimelineBody(plan, now, Boolean(rd.editTimeline))}`;
  }
  const status = rd.notice || (!online ? 'Offline -- changes sync when you reconnect' : (rd.pending ? 'Syncing…' : ''));
  return `
    <div class="rd-overlay" id="race-overlay" role="dialog" aria-modal="true" aria-label="Race-day checklist">
      <div class="rd-head" id="race-overlay-head">
        <button type="button" class="btn-ghost" data-a="raceday:close">&larr; Back</button>
        <div class="rd-title"><strong>${esc(rd.name || (plan && plan.name) || 'Race day')}</strong>
          <span class="mono">${esc(formatShortDate(parseIsoDate(rd.date)))}</span></div>
        <button type="button" class="btn-ghost rd-x" data-a="raceday:close" aria-label="Close">✕</button>
      </div>
      ${status ? `<div class="rd-status">${esc(status)}</div>` : ''}
      <div class="rd-body" id="race-overlay-body">${body}</div>
    </div>`;
}

export function renderLoading() {
  return '<div class="wrap"><div class="loading">Loading plan…</div></div>';
}

export function renderError(message) {
  return `<div class="wrap"><div class="load-error">Couldn't load the plan: ${esc(message)}</div></div>`;
}

// --- Tab bar ---------------------------------------------------------------
// Log and History merged into one Dashboard tab (Build 1 of the wellness-
// ingestion + training-dashboard plan) -- they'd grown into near-duplicates
// (Log embedded a capped, completed-only history view; History showed the
// same data unbounded, plus derived skips) and the nav had grown "already
// very busy" across many builds. Adding a tab later is just another entry
// in TABS plus a case in main.js's tab-content switch -- nothing here needs
// to change.
const TABS = [
  { id: 'plan', label: 'Plan', icon: '📋' },
  { id: 'dashboard', label: 'Dashboard', icon: '📊' },
  { id: 'coach', label: 'Coach', icon: '💬' },
  { id: 'resources', label: 'Resources', icon: '📚' },
  { id: 'roster', label: 'My Athletes', icon: '🧑‍🤝‍🧑' },
  { id: 'settings', label: 'Settings', icon: '⚙️' },
];

/** B3 (coach-mode Q&A build): a small plain count chip -- new to this app
 * (no existing dot/count precedent anywhere to extend), kept deliberately
 * minimal to match this app's existing conventions rather than introducing
 * a new design system. Renders nothing for a falsy/zero count, so every
 * call site can pass a count unconditionally. */
function renderUnreadBadge(count) {
  if (!count) return '';
  return `<span class="badge-count">${count}</span>`;
}

/**
 * `activeTab` is unchanged. Second arg is an options bag: `{ hideRoster,
 * rosterUnread }`.
 * - `hideRoster`: when true, the 'roster' tab (coach mode Phase 1's "My
 *   Athletes") is left out of the bar entirely, since an identity with no
 *   coach grants has nothing to see there (see main.js's render(), which
 *   passes `hideRoster: !state.coachFor.length`). Chosen over a general
 *   allowlist-of-visible-ids because 'roster' is the only tab that's ever
 *   conditionally hidden today -- a single named flag says exactly that,
 *   rather than every call site having to enumerate every tab id just to
 *   hide one.
 * - `coachUnread` (IDEA 016 Part 2): unread human-coach messages in the athlete's "My coach"
 *   thread, badged on the Coach tab. Defaults to 0 (no badge).
 * - `rosterUnread` (B3): unread count (main.js's src/unread.js) rendered as
 *   a small badge (`renderUnreadBadge`) on the My Athletes tab (coach-
 *   facing: new athlete questions). Defaults to 0 (no badge) -- every
 *   existing call site outside main.js's real render() (e.g. tests) keeps
 *   the old "no badge" behavior unchanged. The athlete-facing Feedback-tab
 *   badge this used to also carry was retired along with that tab (web/
 *   resources-tab-library-review) -- the underlying feedback list still
 *   backs the Ask-the-coach sections, just with no tab-bar badge anymore.
 * Omitting the second arg entirely keeps the old "every tab always shows,
 * no badge" behavior.
 */
export function renderTabBar(activeTab, { hideRoster = false, rosterUnread = 0, coachUnread = 0 } = {}) {
  const tabs = hideRoster ? TABS.filter((tab) => tab.id !== 'roster') : TABS;
  const unreadByTabId = { roster: rosterUnread, coach: coachUnread };
  return `
    <nav class="tabbar" aria-label="Main">
      ${tabs.map((tab) => `
        <button type="button" class="tab-btn${tab.id === activeTab ? ' active' : ''}" data-a="tab:${tab.id}" aria-current="${tab.id === activeTab ? 'page' : 'false'}">
          <span class="tab-icon" aria-hidden="true">${tab.icon}</span>
          <span class="tab-label">${esc(tab.label)}</span>
          ${renderUnreadBadge(unreadByTabId[tab.id])}
        </button>`).join('')}
    </nav>`;
}

// --- Coach chat tab ----------------------------------------------------------

export function renderChatMessage(msg) {
  const roleClass = msg.role === 'user' ? 'me' : 'coach';
  const chips = (msg.toolCalls || [])
    .map((t) => `<span class="chat-chip">${esc(TOOL_LABELS[t.name] || t.name)}</span>`)
    .join('');

  let bubbleHtml;
  if (msg.status === 'error') {
    bubbleHtml = `<div class="chat-bubble is-error">${esc(msg.error || 'Something went wrong.')}</div>`;
  } else if (msg.status === 'refusal') {
    bubbleHtml = `<div class="chat-bubble is-refusal">${esc(msg.content)}</div>`;
  } else {
    // Build D: markdown rendering. renderChatMarkdown() (src/markdown.js)
    // replaces the old esc()-everything rendering for real coach prose --
    // bold/italic, headers, lists, and (since backend PR #173's
    // render_plan_table tool) GFM tables -- while keeping the same
    // never-execute-attacker-text security posture (see that module's
    // header comment). `msg.content` may be a partial mid-stream string;
    // renderChatMarkdown is best-effort and never throws on that.
    //
    // The streaming cursor is appended as a sibling after the parsed
    // markdown HTML rather than spliced inside it -- splicing into
    // arbitrary (possibly deeply nested, e.g. inside a half-open table)
    // parsed HTML risks producing invalid nesting; appending after is
    // always well-formed. It sits on its own line when the last streamed
    // block is a block-level element (a paragraph, list, table) rather
    // than trailing inline text, which is a cosmetic streaming-only
    // difference from the old plain-text behavior, not a defect.
    const cursor = msg.status === 'streaming' ? '<span class="chat-cursor">▍</span>' : '';
    const statusLine = msg.status === 'streaming' && msg.statusText
      ? `<div class="chat-status" role="status">${esc(msg.statusText)}</div>` : '';
    bubbleHtml = `<div class="chat-bubble"><div class="chat-md">${renderChatMarkdown(msg.content)}</div>${statusLine}${cursor}</div>`;
  }

  return `
    <div class="chat-row ${roleClass}">
      ${chips ? `<div class="chat-chips">${chips}</div>` : ''}
      ${bubbleHtml}
    </div>`;
}

function renderChatEmptyState(backendConfigured) {
  if (!backendConfigured) {
    return `
      <div class="chat-empty">
        <p>Coach Chat needs you to sign in and set a backend URL and token before it can talk to the AI coach.</p>
        <button type="button" class="btn" data-a="tab:settings">Go to Settings</button>
      </div>`;
  }
  return `
    <div class="chat-empty">
      <p>Ask anything about training, pacing, fueling, recovery, or how this week is shaped.</p>
    </div>`;
}

export function renderCoachTab({
  messages, expertMode, sending, backendConfigured, online, role,
  // IDEA 016 Part 2: the athlete's "My coach" thread. `myCoach` is a conversation.js slice
  // (null/absent, or `coachId` null, when the athlete has no active coach -- the tab is then
  // exactly the AI chat it always was); `coachView` is 'ai' | 'coach'; `myCoachUnread` badges
  // the "My coach" switch.
  myCoach = null, coachView = 'ai', myCoachUnread = 0,
}) {
  if (myCoach?.coachId) {
    const switcher = `
      <nav class="subtab-bar" aria-label="Coach chat">
        <button type="button" class="subtab-btn${coachView === 'ai' ? ' active' : ''}" data-a="coach:view:ai" aria-current="${coachView === 'ai' ? 'page' : 'false'}">AI coach</button>
        <button type="button" class="subtab-btn${coachView === 'coach' ? ' active' : ''}" data-a="coach:view:coach" aria-current="${coachView === 'coach' ? 'page' : 'false'}">My coach${renderUnreadBadge(myCoachUnread)}</button>
      </nav>`;
    if (coachView === 'coach') {
      return `
    <div class="wrap chat-wrap">
      <header class="mast chat-mast">
        <div>
          <span class="mark">swim-coach · my coach</span>
          <h1>My coach</h1>
          <p class="sub">A shared thread with your coach. The AI coach can chime in too, and you can mute it.</p>
        </div>
      </header>
      ${switcher}
      ${renderConversationThread({
        thread: myCoach, viewerRole: 'athlete', online,
        inputId: 'my-coach-input', sendAction: 'my-coach:send', muteAction: 'my-coach:mute-toggle',
        draftForm: 'my-coach', messagesId: 'my-coach-messages',
      })}
    </div>`;
    }
    return renderAiCoachTab({
      messages, expertMode, sending, backendConfigured, online, role, switcher,
    });
  }
  return renderAiCoachTab({ messages, expertMode, sending, backendConfigured, online, role, switcher: '' });
}

function renderAiCoachTab({
  messages, expertMode, sending, backendConfigured, online, role, switcher,
}) {
  const showComposer = backendConfigured;
  // Expert mode (physiologist/coach-facing detail) is gated to the coach
  // role -- it's not tied to a security boundary (see identity.js), just
  // keeps the athlete-facing UI from surfacing a toggle that isn't for them.
  const showExpertToggle = role === 'coach';
  // Full-height panel (chatPanel.js): header band, a list that is the only scroller, composer
  // fixed at the bottom. The list is a STABLE container -- main.js patches the streaming bubble
  // inside it rather than rebuilding it per delta.
  const header = `
      <div class="chat-panel-title">
        <span class="mark">swim-coach · coach chat</span>
        <h1>Ask your coach</h1>
        <p class="sub">Grounded in your plan and the research library.</p>
      </div>
      ${showExpertToggle ? `
      <label class="expert-toggle">
        <input type="checkbox" data-a="chat:expert-toggle" ${expertMode ? 'checked' : ''}>
        <span>Expert mode<small>physiologist / coach input</small></span>
      </label>` : ''}
      ${switcher}`;
  const banner = !online
    ? '<div class="chat-banner">Offline -- Coach Chat needs a connection. The Plan tab still works offline.</div>' : '';
  const body = !backendConfigured || messages.length === 0
    ? renderChatEmptyState(backendConfigured)
    : `
      <div class="chat-messages" id="chat-messages">
        ${messages.map(renderChatMessage).join('')}
      </div>`;
  const composer = showComposer ? `
      <div class="chat-composer">
        <textarea id="chat-input" class="chat-input" data-draft-key="chat-input" placeholder="Ask your coach…" rows="2" ${sending || !online ? 'disabled' : ''}>${esc(getDraft('chat-input'))}</textarea>
        <div class="chat-composer-row">
          <button type="button" class="btn-ghost" data-a="chat:clear" ${messages.length === 0 ? 'disabled' : ''}>New conversation</button>
          <button type="button" class="btn" data-a="chat:send" ${sending || !online ? 'disabled' : ''}>${sending ? 'Sending…' : 'Send'}</button>
        </div>
      </div>` : '';
  return `
    <div class="wrap chat-wrap chat-panel">
      ${renderChatPanel({
        header, banner, body, composer, pillId: 'chat-new-pill', pillAction: 'chat:jump-bottom', pillExtra: 'data-list="chat-messages"',
      })}
    </div>`;
}

// --- Log tab (workout logging) ------------------------------------------------

const SPORT_OPTIONS = [
  { value: 'swim_pool', label: 'Pool swim' },
  { value: 'swim_ow', label: 'Open water swim' },
  { value: 'strength', label: 'Strength' },
  { value: 'recovery', label: 'Recovery' },
  // Added for Phase 3 file upload: a non-swim FIT session (e.g. a kayak)
  // parses to this sport (see engine/swim_coach/parse_files.py's
  // _fit_sport) -- without this option, the <select> would silently fall
  // back to its first option (swim_pool) the moment a cross_train draft
  // pre-filled the form, corrupting exactly the swim-volume math the
  // two-step review/confirm design exists to protect.
  { value: 'cross_train', label: 'Cross-training' },
  // engine/cycling-coach Part 1: a real cycling FIT upload now parses to
  // this first-class "bike" sport instead of cross_train (see
  // parse_files._fit_sport) -- same silent-fallback-to-swim_pool corruption
  // risk the cross_train entry above already documents, now real for MTB/CX
  // uploads.
  { value: 'bike', label: 'Bike' },
  // Same fallback risk for ski uploads; technique is changed on the detail page.
  { value: 'xc_ski', label: 'Cross-country ski' },
];

export function renderBackendNeededNotice(message) {
  return `
    <div class="chat-empty">
      <p>${esc(message)}</p>
      <button type="button" class="btn" data-a="tab:settings">Go to Settings</button>
    </div>`;
}

function renderSubmitResult(submit) {
  return submit.message
    ? `<div class="conn-result ${submit.status === 'success' ? 'ok' : 'fail'}">${esc(submit.message)}</div>`
    : '';
}

const SOURCE_LABELS = { fit: '.fit', tcx: '.tcx', csv: '.csv' };

// Renders the "here's what the file said" review card that appears once a
// file upload has parsed successfully -- see main.js's handleLogFileSelected
// (sets state.logIngest) and forms.js's logFormFromDraft (pre-fills
// state.logForm from the same WorkoutDraft this reads `warnings` off of).
// Warnings are surfaced prominently (not buried) per the Phase 3 design:
// a parsed file can be wrong (a kayak mapped to cross_train; a bad date),
// so the athlete needs to actually see the parser's caveats before saving.
function renderIngestSummary(ingest, form) {
  const warnings = form.warnings || [];
  const parsedSport = form.sport === 'xc_ski'
    ? sportLabel(form.sport, null, form.ski_technique)
    : SPORT_OPTIONS.find((opt) => opt.value === form.sport)?.label || form.sport;
  return `
    <div class="conn-result ok">
      Parsed <b>${esc(ingest.fileName)}</b> (${esc(SOURCE_LABELS[form.source] || form.source)}) -- ${esc(parsedSport)}, ${esc(form.distance_m)} m, ${esc(form.duration_min)} min. Review the fields below, set your effort (RPE -- files never include it), then save.
    </div>
    ${warnings.length > 0 ? `
    <div class="conn-result fail">
      <b>${warnings.length === 1 ? 'Heads up' : `Heads up (${warnings.length})`}:</b>
      <ul style="margin:6px 0 0;padding-left:18px;">
        ${warnings.map((w) => `<li>${esc(w)}</li>`).join('')}
      </ul>
    </div>` : ''}`;
}

// --- Sync from watch (Phase 3 primary Log-tab action) -----------------------
// Calls POST /api/workouts/sync (main.js's handleSyncWorkouts) -- the same
// on-demand intervals.icu sync the coach chat's sync_workouts tool uses.
// Teal `.btn` primary treatment per the design handoff; manual entry/upload
// below is demoted to a secondary, collapsed-by-default action (see
// renderManualLogSection).
function renderSyncSection(sync, online) {
  const syncing = sync.status === 'syncing';
  return `
    <div class="panel settings-panel">
      <button type="button" class="btn" data-a="sync:start" style="width:100%;" ${syncing || !online ? 'disabled' : ''}>
        ${syncing ? 'Syncing…' : 'Sync from watch'}
      </button>
      ${sync.message ? `<div class="conn-result ${sync.status === 'error' ? 'fail' : 'ok'}">${esc(sync.message)}</div>` : ''}
    </div>`;
}

// --- CR-10 sRPE slider (A6a) -------------------------------------------------
// Shared component for BOTH the manual-log form's RPE field
// (renderManualLogSection below) and the workout-detail RPE editor
// (renderRpeEditSection) -- one slider, one anchor map, two call sites.
// Foster's modified Borg CR-10 scale (0-10, not 1-10) per
// `library/19-srpe-protocol.md` -- 6/8/9 are deliberately left unanchored in
// the original published instrument (not a gap in this table), rendered as
// an em-dash rather than fabricated text.
export const CR10_ANCHORS = {
  0: 'Rest / Nothing at all',
  1: 'Very Easy',
  2: 'Easy',
  3: 'Moderate',
  4: 'Somewhat Hard',
  5: 'Hard',
  7: 'Very Hard',
  10: 'Maximal / Exhausting',
};

/** The verbal anchor for one CR-10 value, or `null` for an unanchored rating
 * (6/8/9) or a missing/invalid value -- callers render `null` as an
 * em-dash. Exported so main.js's onAppInput can update the anchor caption
 * live as the slider is dragged, without a full render() (see that
 * handler's existing data-slider-out convention, which this mirrors via
 * `data-slider-anchor`). */
export function cr10AnchorLabel(value) {
  if (value === '' || value === null || value === undefined) return null;
  return CR10_ANCHORS[Number(value)] ?? null;
}

/** Renders just the `<input type="range">` + its live anchor caption --
 * callers wrap this in their own `<label class="field">`/`<span>` value
 * display (see renderManualLogSection and renderRpeEditSection), since the
 * two call sites format that surrounding markup slightly differently.
 * `value` follows the same "'' /null/undefined means unset" convention as
 * every other form field in this app (see renderManualLogSection's
 * `rpeMissing`) -- when unset, no `value` attribute is written so the
 * range input shows its native default (a mid-scale thumb position) until
 * the athlete actually drags it, exactly like the pre-existing bare
 * 1-10 slider did. */
export function renderCr10SliderField({
  value, formName, field, outId, disabled = false,
}) {
  const missing = value === '' || value === null || value === undefined;
  const anchorId = `${outId}-anchor`;
  const anchorText = cr10AnchorLabel(value);
  return `
    <input type="range" min="0" max="10" step="1" data-form="${esc(formName)}" data-field="${esc(field)}" data-slider-out="${esc(outId)}" data-slider-anchor="${esc(anchorId)}"${missing ? '' : ` value="${esc(value)}"`}${disabled ? ' disabled' : ''}>
    <p class="field-hint mono" id="${esc(anchorId)}">${anchorText ? esc(anchorText) : '&mdash;'}</p>`;
}

// --- Manual entry / file upload (Phase 3 secondary Log-tab action) ----------
// Demoted behind a collapsed-by-default toggle (state.logManualOpen, see
// main.js) -- the form/upload markup itself is unchanged from before this
// restructure once expanded.
function renderManualLogSection({
  form, submit, ingest, online, open,
}) {
  const toggleLabel = open ? 'Hide manual entry' : 'Log manually / upload a file';
  const toggleButton = `
    <div class="panel settings-panel">
      <button type="button" class="btn-ghost" data-a="log:toggle-manual" style="width:100%;" aria-expanded="${open ? 'true' : 'false'}">${toggleLabel}</button>
    </div>`;
  if (!open) return toggleButton;

  const rpeMissing = form.rpe === '' || form.rpe === null || form.rpe === undefined;
  const uploading = ingest.status === 'uploading';
  return `
    ${toggleButton}
    <div class="panel settings-panel">
      <label class="field">
        <span>Import from your watch (.fit, .tcx, .csv)</span>
        <input type="file" accept=".fit,.tcx,.csv" data-a="log:file-select" ${uploading || !online ? 'disabled' : ''}>
      </label>
      ${uploading ? '<p class="sub">Parsing&hellip;</p>' : ''}
      ${ingest.status === 'error' ? `<div class="conn-result fail">${esc(ingest.error)}</div>` : ''}
      ${ingest.status === 'ready' ? renderIngestSummary(ingest, form) : ''}
    </div>
    <div class="panel settings-panel">
      <label class="field">
        <span>Date</span>
        <input type="date" data-form="log" data-field="date" value="${esc(form.date)}">
      </label>
      <label class="field">
        <span>Sport</span>
        <select data-form="log" data-field="sport">
          ${SPORT_OPTIONS.map((opt) => `<option value="${opt.value}"${form.sport === opt.value ? ' selected' : ''}>${esc(opt.label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Distance (m)</span>
        <input type="number" min="0" step="1" inputmode="numeric" data-form="log" data-field="distance_m" value="${esc(form.distance_m)}">
      </label>
      <label class="field">
        <span>Duration (min)</span>
        <input type="number" min="0" step="0.5" inputmode="decimal" data-form="log" data-field="duration_min" value="${esc(form.duration_min)}">
      </label>
      <label class="field">
        <span>RPE (effort) &middot; <output id="log-rpe-out">${rpeMissing ? '&ndash;' : esc(form.rpe)}</output>/10 <b id="log-rpe-required-badge"${rpeMissing ? '' : ' hidden'}>(required)</b></span>
        ${renderCr10SliderField({
          value: form.rpe, formName: 'log', field: 'rpe', outId: 'log-rpe-out',
        })}
      </label>
      <label class="field">
        <span>Notes</span>
        <textarea rows="3" data-form="log" data-field="notes" placeholder="How did it feel?">${esc(form.notes)}</textarea>
      </label>
      <div class="settings-actions">
        <button type="button" class="btn" data-a="log:submit" ${submit.status === 'submitting' || !online || rpeMissing ? 'disabled' : ''}>${submit.status === 'submitting' ? 'Saving…' : (form.source ? 'Confirm & save' : 'Save')}</button>
      </div>
      <p class="field-hint" id="log-rpe-hint"${rpeMissing ? '' : ' hidden'}>Set an effort (RPE) before saving.</p>
      ${renderSubmitResult(submit)}
    </div>`;
}

// --- Workout history (dashboard feed rows) --------------------------------
// Renders whatever's already been logged/imported -- manual entries plus
// .fit/.tcx/.csv/coach-text imports, which previously had no UI at all (see
// api.js's listWorkouts, which existed but nothing called). Kept as its own
// row-render function (rather than folded into renderTrainingDashboardBody's
// markup inline) so it's cheaply unit-testable on its own -- see
// tests/unit/views.test.js.

// Bioluminescent Dusk treatment: pace-ish values read in the teal accent,
// HR/attention values in amber -- see highlightDrift below for the drift
// line's own warning-threshold coloring. Wrapping in a span here only adds
// markup around text that's already rendered as-is (see the module doc
// comment on renderWorkoutRow's metaParts, which were never esc()'d because
// they're system-formatted, not user input) -- it doesn't change what text
// ends up on the page, so it's safe alongside the exact-substring checks in
// tests/unit/views.test.js and tests/e2e/test_workout_history.py.
function highlightDrift(line) {
  if (!line) return esc(line);
  // formatAnalyticsLine always puts formatDrift's output first when present
  // (see workouts.js), so the drift token -- if this line has one -- is
  // always a prefix of the full string.
  const match = /^(drift [+-]\d+\.\d+%( ⚠)?)/.exec(line);
  if (!match) return esc(line);
  const driftText = match[1];
  const rest = line.slice(driftText.length);
  const warn = Boolean(match[2]);
  return `<span class="stat-drift${warn ? ' stat-drift--warn' : ''}">${esc(driftText)}</span>${esc(rest)}`;
}

/** D2: a compact "<value> AU · <tier label>" chip -- shared by
 * renderWorkoutRow and renderCoachWorkoutRow below. Defensive: renders
 * nothing when `load_au` is absent (old cached history data from before
 * this build, or any future code path that hasn't been updated to attach
 * it -- see backend/app/routes/workouts.py's module docstring) rather than
 * showing a broken half-chip; a recognized-but-unlabeled `load_tier`
 * (shouldn't happen, but defensive) still shows the bare number. */
function renderLoadChip(workout) {
  if (workout.load_au === null || workout.load_au === undefined) return '';
  const tierLabel = loadTierLabel(workout.load_tier);
  return `<span class="chat-chip">${esc(workout.load_au)} AU${tierLabel ? ` &middot; ${esc(tierLabel)}` : ''}</span>`;
}

/** RPE chip -- shared by renderWorkoutRow and renderCoachWorkoutRow. A real
 * `rpe` renders the existing "RPE {n}" chip unchanged. A missing `rpe`
 * (null/undefined -- common and expected for e.g. GPS-only swims, not an
 * error) now renders an explicit "No RPE" chip instead of nothing at all:
 * previously a missing RPE was silently omitted, so the athlete/coach
 * couldn't tell "this workout has no RPE" from "the row just hasn't
 * rendered it yet." This matters more now that the load narrative (see
 * renderCtlAtlTsbNarrative) can point at a workout's load number, and
 * whether RPE was present is part of how that number was derived. Reuses
 * the plain `.chat-chip` style (already the quiet/neutral default in this
 * file -- unlike the accent-colored `.chip-cta` or attention-colored
 * `.chip-skipped`) rather than an alarming one, since an absent RPE is
 * informational, not a problem. */
function renderRpeChip(workout) {
  if (workout.rpe !== null && workout.rpe !== undefined) {
    return `<span class="chat-chip">RPE ${esc(workout.rpe)}</span>`;
  }
  return '<span class="chat-chip">No RPE</span>';
}

// A6c: an in-app-only "rate this workout" nudge -- no push notification, no
// new fetch/timer plumbing (explicitly out of scope this build, see the
// plan doc). Evaluated purely from data already in the feed, only at
// render time (i.e. only while the app happens to be open) against an
// injected `now` (mirrors history.js's buildHistoryFeed({ now }) pattern)
// so this stays deterministically testable rather than reading
// `Date.now()` with no override.
const RPE_REMINDER_DELAY_MS = 30 * 60 * 1000; // library/19-srpe-protocol.md's ~30-min post-workout ask-timing convention.

/** Best estimate of when a workout ended -- prefers a real FIT-derived
 * `started_at` + `duration_min` (the true finish time), falls back to
 * `logged_at` (the record-saved/"upload" time), and returns `null` (never
 * a fabricated timestamp) when neither is present. */
function estimateWorkoutFinishMs(workout) {
  if (workout.started_at) {
    const startMs = new Date(workout.started_at).getTime();
    if (!Number.isNaN(startMs)) return startMs + (workout.duration_min || 0) * 60000;
  }
  if (workout.logged_at) {
    const loggedMs = new Date(workout.logged_at).getTime();
    if (!Number.isNaN(loggedMs)) return loggedMs;
  }
  return null;
}

/** Tapping this chip opens the workout detail with the RPE editor already
 * open (`history:open-rate`, handled by main.js's
 * handleOpenHistoryDetailForRating) -- distinct from the plain
 * `history:open` the rest of the row triggers. A `<span>`, not a nested
 * `<button>` (this whole row is already a `<button>`) -- `onAppClick`'s
 * `e.target.closest('[data-a]')` delegation finds this element first when
 * tapped, so only the rate action fires, never both. */
function renderRateChip(workout, now) {
  if (workout.rpe !== null && workout.rpe !== undefined) return '';
  const finishMs = estimateWorkoutFinishMs(workout);
  if (finishMs === null) return '';
  if (now - finishMs < RPE_REMINDER_DELAY_MS) return '';
  return `<span class="chat-chip chip-cta" data-a="history:open-rate" data-id="${esc(workout.id)}">Rate this workout</span>`;
}

export function renderWorkoutRow(workout, now = Date.now()) {
  const metaParts = [formatDuration(workout.duration_min)];
  const distance = formatWorkoutDistance(workout.distance_m);
  if (distance) metaParts.push(distance);
  const pace = formatPace(workout.avg_pace_s_per_100m);
  if (pace) metaParts.push(`<span class="stat-pace">${esc(pace)} /100m</span>`);

  const badge = sourceBadge(workout.source);
  const analyticsLine = formatAnalyticsLine(workout.analytics);

  return `
    <button type="button" class="hist-row" data-a="history:open" data-id="${esc(workout.id)}">
      <div class="hist-date mono">${esc(formatShortDate(parseIsoDate(workout.date.slice(0, 10))))}</div>
      <div class="hist-body">
        <div class="hist-title">
          <span>${esc(sportLabel(workout.sport, workout.sport_detail, workout.ski_technique))}</span>
          ${badge ? `<span class="chat-chip">${esc(badge)}</span>` : ''}
          ${renderRpeChip(workout)}
          ${renderLoadChip(workout)}
          ${renderRateChip(workout, now)}
        </div>
        <div class="hist-meta mono">${metaParts.join(' · ')}</div>
        ${analyticsLine ? `<div class="hist-analytics mono">${highlightDrift(analyticsLine)}</div>` : ''}
      </div>
    </button>`;
}

// --- Training dashboard feed (Log+History merge, Build 1) ------------------
// "History should show workouts completed with actual stats and planned
// workout skipped." One reverse-chronological feed of both, built by
// history.js's buildHistoryFeed (see that module on why "skipped" is
// derived rather than read from Session.status).
//
// Completed rows reuse renderWorkoutRow/renderWorkoutDetail verbatim -- the
// original Log tab's history section already rendered exactly the "actual
// stats" half correctly, and forking it would guarantee drift.

/** A planned-but-never-done session. Deliberately a `<div>`, not the
 * `<button>` a completed row is: there is no detail view to open, because
 * there is no logged data behind it -- everything known about a skipped
 * session is already on this row. Making it look tappable would promise a
 * screen that can't exist. */
function renderSkippedRow(session) {
  const metaParts = [];
  const duration = formatDuration(session.duration_min);
  if (duration) metaParts.push(duration);
  const distance = sportHasPlannedDistance(session.sport) ? formatDistance(session.distance_m) : null;
  if (distance) metaParts.push(`planned ~${distance}`);

  return `
    <div class="hist-row hist-row-skipped">
      <div class="hist-date mono">${esc(formatShortDate(parseIsoDate(session.date)))}</div>
      <div class="hist-body">
        <div class="hist-title">
          <span>${esc(sportLabel(session.sport))}</span>
          <span class="chat-chip chip-skipped">Skipped</span>
        </div>
        ${metaParts.length > 0 ? `<div class="hist-meta mono">${metaParts.join(' · ')}</div>` : ''}
        ${session.purpose ? `<div class="hist-analytics">${esc(session.purpose)}</div>` : ''}
      </div>
    </div>`;
}

/** One feed item (either kind) as a row -- `renderCompletedRow` lets each
 * surface plug in its own completed-row treatment (the athlete's own
 * `renderWorkoutRow`, or the coach roster's `renderCoachWorkoutRow` with its
 * planned-vs-actual quality line) while sharing this one mapping. `now`
 * threads through to `renderCompletedRow` for `renderWorkoutRow`'s A6c
 * rate-reminder chip (see that function); `renderCoachWorkoutRow` ignores
 * the extra argument. */
function renderFeedRow(item, renderCompletedRow, now) {
  return item.kind === 'completed' ? renderCompletedRow(item.workout, now) : renderSkippedRow(item.session);
}

/** The shared body of the merged Training Dashboard (Log+History merge,
 * Build 1 of the wellness-ingestion + training-dashboard plan): the
 * CTL/ATL/TSB load chart, then caller-supplied `actions` markup (the
 * athlete's own sync/manual-entry section -- `null` for the coach roster's
 * read-only view of someone else's training), then one paginated,
 * reverse-chronological feed of completed (and, for the athlete's own
 * dashboard, derived-skipped) sessions. Exactly one render function, called
 * from both `renderDashboardTab` (athlete) and `renderRosterTab` (coach) --
 * see each call site for how their `feed`/`actions`/row-rendering differ.
 *
 * Pagination: renders only the most recent `HISTORY_DISPLAY_CAP` feed items
 * by default, with a "Show more" control revealing the rest -- applies to
 * both surfaces since both funnel through this one function. `feedExpanded`
 * is the caller's own bit of state (main.js's `state.dashboardFeedExpanded`
 * / `state.roster.feedExpanded`); this stays a pure render like every other
 * view here.
 *
 * Tapping a completed row opens its detail view (`renderWorkoutDetail`,
 * verbatim) via `detailId` -- when it matches, this returns ONLY a back
 * button plus the detail (no chart, no actions, no feed list), same
 * convention the original History tab used: a focused detail view, not a
 * busier one. `chat: false` (roster) omits the embedded "ask your coach"
 * thread entirely -- that's an athlete-only AI feature, never shown on a
 * coach's read-only view of someone else's workout. */
function renderTrainingDashboardBody({
  load, feed, status, error, online, detailId, workoutChat, actions, feedExpanded,
  renderCompletedRow = renderWorkoutRow,
  backAction = 'history:back',
  chat = true,
  // A6b: only the athlete's own Dashboard tab call site opts into the RPE
  // editor (`editable: true` + a real `rpeEdit` state slice) -- the coach
  // roster's call site leaves both at their defaults, so `renderWorkoutDetail`
  // never renders an Edit affordance there. This isn't just a UI choice:
  // `PATCH /api/workouts/{id}` is self-access only (`resolve_athlete`, not
  // `resolve_coach_athlete` -- see backend/app/auth.py), so a coach session
  // could never actually save an edit there even if the button existed.
  rpeEdit = null,
  editable = false,
  now = Date.now(),
  emptyMessage = 'Nothing logged or missed yet. Once you log a session (or miss a planned one), it shows up here.',
  // IDEA 016: the coach's own "sending" state for a workout-thread comment, threaded straight
  // through to `renderWorkoutDetail` -- only the coach roster's call site (`chat: false`) ever
  // sets this to something other than the default; the athlete's own view has no use for it
  // (her sends go through the streaming `workoutChat` state instead).
  coachChatSubmitting = false,
  // Two-panel load chart (web/two-panel-load-chart): threaded straight
  // through to `renderLoadChart` -- see that function's own doc comment for
  // what each means. `showWellnessInline` stays at its `true` default for
  // every call site now (the Check-in tab it used to be moved into for the
  // athlete's own Dashboard is gone -- web/resources-tab-library-review).
  loadWindowDays,
  loadNarrativeExpanded = false,
  showWellnessInline = true,
  // See renderDashboardTab's own doc comment. Defaulted the same way (the
  // coach roster's call site doesn't pass these yet -- read-only info,
  // safe to add there later; not wired for coach-mode this build).
  pacing = {},
  raceDebriefs = [],
  // { weeks, ftpWatts, rawAnalysisOpen } -- the shape chart's matched-plan lookup and the
  // Raw analysis toggle; absent on call sites that don't wire them (chart/panel just omit).
  detailExtras = {},
}) {
  const items = feed || [];
  const hasData = items.length > 0;

  if (hasData && detailId) {
    const match = items.find((i) => i.kind === 'completed' && i.workout.id === detailId);
    if (match) {
      return `
        <section class="hist-section">
          <div class="s-head"><button type="button" class="btn-ghost" data-a="${backAction}">&larr; Back</button></div>
          ${renderWorkoutDetail(match.workout, {
            chat: chat ? workoutChat : null, viewerRole: chat ? 'athlete' : 'coach', online, rpeEdit, editable,
            pacing: pacing[match.workout.id], raceDebriefs, coachChatSubmitting, ...detailExtras,
          })}
        </section>`;
    }
  }

  const capped = feedExpanded ? items : items.slice(0, HISTORY_DISPLAY_CAP);
  const remaining = items.length - capped.length;

  const feedBody = (() => {
    if (status === 'error') {
      return `
        ${hasData ? `<div class="hist-list">${capped.map((item) => renderFeedRow(item, renderCompletedRow, now)).join('')}</div>` : ''}
        <div class="hist-error">Couldn't load your training history: ${esc(error)}</div>
        <div class="settings-actions"><button type="button" class="btn-ghost" data-a="history:retry">Retry</button></div>`;
    }
    if (status === 'loading' && !hasData) {
      return '<p class="sub">Loading history&hellip;</p>';
    }
    if (!hasData) {
      const notice = !online ? 'This needs a connection -- reconnect to load it.' : emptyMessage;
      return `<p class="sub">${esc(notice)}</p>`;
    }
    return `
      <div class="hist-list">${capped.map((item) => renderFeedRow(item, renderCompletedRow, now)).join('')}</div>
      ${remaining > 0 ? `
      <div class="settings-actions">
        <button type="button" class="btn-ghost" data-a="dashboard:show-more">Show ${remaining} more</button>
      </div>` : ''}`;
  })();

  return `
    ${renderLoadChart(load, { windowDays: loadWindowDays, narrativeExpanded: loadNarrativeExpanded, showWellnessInline })}
    ${actions || ''}
    <section class="hist-section">
      <div class="s-head"><h2>Workouts</h2></div>
      ${feedBody}
    </section>`;
}

function dashboardShell(body) {
  return `
    <div class="wrap settings-wrap">
      <header class="mast">
        <div>
          <span class="mark">swim-coach · dashboard</span>
          <h1>Training dashboard</h1>
          <p class="sub">Your fitness/fatigue trend, plus everything completed or missed.</p>
        </div>
      </header>
      ${body}
    </div>`;
}

/** The athlete's own merged Log+History tab (Build 1): sync-from-watch +
 * manual-entry actions (the original Log tab's own markup, unchanged --
 * `renderSyncSection`/`renderManualLogSection` above), stacked on top of
 * `renderTrainingDashboardBody`'s shared chart+feed. The full completed+
 * missed feed (built by main.js via `history.js`'s `buildHistoryFeed`) --
 * unlike the coach roster's completed-only view, see `renderRosterTab`. */
export function renderDashboardTab({
  load, feed, status, error, online, detailId, workoutChat, backendConfigured,
  form, submit, ingest, sync, manualOpen, feedExpanded, rpeEdit,
  loadWindowDays, loadNarrativeExpanded,
  // Race analysis/debrief (Andrew, 2026-09-22): threaded straight through
  // to renderWorkoutDetail -- see that function's own doc comments.
  // `pacing`: state.pacingByWorkoutId (keyed by workout id). `raceDebriefs`:
  // state.raceDebriefs.data. Defaulted so a stale test/call site that
  // predates this build renders the same as before rather than crashing.
  pacing = {},
  raceDebriefs = [],
  detailExtras = {},
  // Athlete self-service health-status logging (web/coach-health-nav-and-
  // athlete-self-log, fixing the reported "need another option, log health
  // condition" gap) -- defaulted so every existing call site/test that
  // predates this build keeps rendering the collapsed toggle rather than
  // crashing on an undefined prop, same convention renderRosterTab's own
  // healthStatus* defaults use.
  healthStatusForm = {
    description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
    body_region: '', onset: '', severity: '',
  },
  healthStatusSubmit = { status: 'idle', error: null },
  healthStatusFormOpen = false,
  healthStatus = { status: 'idle', data: [], error: null },
  healthStatusResolve = { status: 'idle', error: null, id: null },
}) {
  if (!backendConfigured) {
    return dashboardShell(renderBackendNeededNotice(
      'The dashboard needs you to sign in and set a backend URL and token in Settings.',
    ));
  }

  const actions = `
    ${renderSyncSection(sync, online)}
    ${renderManualLogSection({ form, submit, ingest, online, open: !!manualOpen })}
    ${renderHealthStatusLogSection({
      form: healthStatusForm, submit: healthStatusSubmit, open: !!healthStatusFormOpen, history: healthStatus,
      resolveAction: healthStatusResolve,
    })}`;

  return dashboardShell(`
    ${!online ? '<div class="chat-banner">Offline -- some data may be out of date.</div>' : ''}
    ${renderTrainingDashboardBody({
      load, feed, status, error, online, detailId, workoutChat, actions, feedExpanded, rpeEdit, editable: true,
      loadWindowDays, loadNarrativeExpanded, pacing, raceDebriefs, detailExtras,
      // web/resources-tab-library-review: the Check-in tab (which used to
      // hold this block instead, see its own now-removed renderCheckinTab)
      // is gone -- showWellnessInline now stays at its `true` default here
      // too, same as the coach roster's call site, so this signal keeps a
      // home in the app rather than losing it entirely.
    })}`);
}

// --- Workout detail view (tapping a history row) --------------------------
// Renders from the already-fetched full workout dump in state -- no second
// API call. Every section (summary stats, analytics, laps, pauses, lengths,
// notes) is conditional on its own field(s) being present, so an old
// manual-entry workout (none of laps/pauses/analytics) still renders a
// clean summary-stats-only view instead of a half-empty one.

// `kind` is a purely visual hook (Bioluminescent Dusk: pace-ish values in
// teal, HR/attention values in amber, see index.html's .stat-pace/.stat-hr)
// -- optional and additive, doesn't change the existing markup shape.
function renderDetailStat(label, value, kind) {
  if (value === null || value === undefined || value === '') return '';
  const valueClass = kind ? ` stat-${kind}` : '';
  return `<div class="detail-stat"><div class="l">${esc(label)}</div><div class="v${valueClass}">${esc(value)}</div></div>`;
}

/** D2's "Load (AU)" detail-view tile -- a `.detail-stat` like every other
 * tile `renderDetailStat` produces, but with a small reliability-tier chip
 * embedded in the value (so it needs its own markup rather than
 * `renderDetailStat`'s plain-text-only value). Defensive: renders nothing
 * when `load_au` is absent (old cached data, or a code path that hasn't
 * been updated -- see backend/app/routes/workouts.py) rather than crashing
 * or showing a chip with no number behind it. */
function renderLoadDetailStat(workout) {
  if (workout.load_au === null || workout.load_au === undefined) return '';
  const tierLabel = loadTierLabel(workout.load_tier);
  return `
    <div class="detail-stat">
      <div class="l">Load (AU)</div>
      <div class="v">${esc(workout.load_au)}${tierLabel ? ` <span class="chat-chip">${esc(tierLabel)}</span>` : ''}</div>
    </div>`;
}

// Build I: Pace vs. Power/NP summary stats, decided by sport (sportUsesPace
// -- workouts.js's own per-sport UI source of truth), not by whether this
// particular workout happens to carry pace/power data. Real bug fixed here
// (live report, 2026-09-12): a completed bike ride's summary showed
// "Pace: 0:20/100m" (a swim metric) and no power stat at all, even with a
// full clean power stream on the ride.
function renderDetailStats(workout) {
  const usesPace = sportUsesPace(workout.sport);
  const pace = formatPace(workout.avg_pace_s_per_100m);
  const swimPace = usesPace ? buildSwimPace(workout.analytics) : null;
  // The engine withheld paces (impossible pool length / turn count): don't fall back to the stored average.
  const suspectPace = usesPace && !!workout.analytics?.data_quality_note;
  const avgPower = formatPower(workout.analytics?.avg_power_w);
  const np = formatPower(workout.analytics?.normalized_power_w);
  const hasRpe = workout.rpe !== null && workout.rpe !== undefined;
  const hasAvgHr = workout.avg_hr !== null && workout.avg_hr !== undefined;
  const hasMaxHr = workout.max_hr !== null && workout.max_hr !== undefined;
  const stats = [
    renderDetailStat('Distance', formatWorkoutDistance(workout.distance_m)),
    renderDetailStat('Duration', formatDuration(workout.duration_min)),
    suspectPace
      ? ''
      : swimPace
      ? renderDetailStat('Pace · moving', swimPace.moving, 'pace')
        + renderDetailStat('Pace · elapsed', swimPace.elapsed, 'pace')
        + renderDetailStat('Rest', swimPace.rest)
      : usesPace
      ? renderDetailStat('Pace', pace ? `${pace} /100m` : null, 'pace')
      : renderDetailStat('Avg Power', avgPower, 'power') + renderDetailStat('NP', np, 'power'),
    renderDetailStat('RPE', hasRpe ? `${workout.rpe}/10` : null),
    renderDetailStat('Avg HR', hasAvgHr ? `${workout.avg_hr} bpm` : null, 'hr'),
    renderDetailStat('Max HR', hasMaxHr ? `${workout.max_hr} bpm` : null, 'hr'),
    renderLoadDetailStat(workout),
  ].join('');
  return `<div class="detail-stats">${stats}</div>`;
}

// --- A6b: editable RPE on the workout detail view --------------------------
// Only rendered when the caller opts in via `editable: true` (the athlete's
// own Dashboard tab -- see renderTrainingDashboardBody/renderDashboardTab).
// Mirrors the `state.logManualOpen` disclosure mechanic: a toggle button
// swaps in the CR-10 slider + Save/Cancel, driven entirely by main.js's
// `state.workoutRpeEdit` (null = not editing).

function renderRpeEditSection(workout, rpeEdit) {
  const isEditingThis = !!rpeEdit && rpeEdit.workoutId === workout.id;
  const hasRpe = workout.rpe !== null && workout.rpe !== undefined;

  if (!isEditingThis) {
    return `
      <div class="settings-actions">
        <button type="button" class="btn-ghost" data-a="workout:edit-rpe" data-id="${esc(workout.id)}">${hasRpe ? 'Edit RPE' : 'Rate this workout'}</button>
      </div>`;
  }

  const submitting = rpeEdit.status === 'submitting';
  const missing = rpeEdit.rpe === '' || rpeEdit.rpe === null || rpeEdit.rpe === undefined;
  return `
    <section class="detail-section" id="workout-rpe-edit">
      <h4>Rate this workout</h4>
      <label class="field">
        <span>RPE (effort) &middot; <output id="workout-rpe-edit-out">${missing ? '&ndash;' : esc(rpeEdit.rpe)}</output>/10</span>
        ${renderCr10SliderField({
          value: rpeEdit.rpe, formName: 'workoutRpe', field: 'rpe', outId: 'workout-rpe-edit-out', disabled: submitting,
        })}
      </label>
      ${rpeEdit.status === 'error' ? `<div class="conn-result fail">${esc(rpeEdit.error)}</div>` : ''}
      <div class="settings-actions">
        <button type="button" class="btn" data-a="workout:save-rpe" data-id="${esc(workout.id)}" ${submitting || missing ? 'disabled' : ''}>${submitting ? 'Saving…' : 'Save'}</button>
        <button type="button" class="btn-ghost" data-a="workout:cancel-edit-rpe" ${submitting ? 'disabled' : ''}>Cancel</button>
      </div>
    </section>`;
}

/** The full (not compact-line) analytics block -- each of the same five
 * sub-fields formatAnalyticsLine joins into one hist-row line, rendered
 * here as its own row instead, still each conditional on its own presence
 * (formatDrift/formatSplit/formatPauses/formatSwolf/formatMovingVsElapsed
 * all already return null cleanly when their field is absent). */
function renderDetailAnalytics(analytics) {
  if (!analytics) return '';
  const lines = [
    // drift and pauses live in the Raw analysis panel
    formatSplit(analytics),
    formatMovingVsElapsed(analytics),
    formatSwolf(analytics),
  ].filter(Boolean);
  if (lines.length === 0) return '';
  return `
    <section class="detail-section">
      <h4>Analytics</h4>
      <div class="detail-analytics-list">${lines.map((line) => `<div>${highlightDrift(line)}</div>`).join('')}</div>
    </section>`;
}

/** Pool-swim "Sets" section: one line per set (standard notation), each expandable to its reps
 * (native `<details>`, this app's collapsible convention), plus the segmentation note. Nothing
 * for a workout stored before the engine produced sets. */
function renderSwimSetsSection(analytics) {
  const view = buildSwimSets(analytics);
  if (!view && analytics?.data_quality_note) {
    return `
    <section class="detail-section" id="swim-sets">
      <h4>Pace and sets</h4>
      <p class="hist-meta swim-sets-note">${esc(analytics.data_quality_note)}</p>
    </section>`;
  }
  if (!view) return '';
  const rows = view.sets.map((set) => `
      <details class="swim-set">
        <summary class="mono">${esc(set.description)}</summary>
        <ol class="swim-reps mono">${set.reps.map((r) => `<li>${esc(r)}</li>`).join('')}</ol>
      </details>`).join('');
  return `
    <section class="detail-section" id="swim-sets">
      <h4>Sets <span class="hist-meta">(${esc(view.unit)})</span></h4>
      ${rows}
      ${view.note ? `<p class="hist-meta swim-sets-note">${esc(view.note)}</p>` : ''}
    </section>`;
}

/** Read-only "Intervals" section -- the compact deterministic interval-
 * analyzer block (`analytics.intervals`, a `WorkoutIntervals`), shown only
 * for bike rides that produced one. Renders nothing otherwise. Each row is
 * one detected effort: measured vs target watts, in-band %, within-effort
 * fade, and any terrain-confound verdict. Extends renderDetailAnalytics'
 * pattern (own `detail-section`, each field conditional on its presence). */
function renderIntervalsSection(intervals) {
  if (!intervals || !Number.isFinite(intervals.efforts_detected)) return '';
  const n = intervals.efforts_detected;
  const basis = intervals.detection_basis === 'hr' ? ' (HR-based, no power)' : '';
  const matchLine = intervals.matched_to_prescription
    ? `Matched to a prescribed ${intervals.prescribed_count}-interval session.`
    : (intervals.prescribed_count
      ? `${n} effort${n === 1 ? '' : 's'} detected vs ${intervals.prescribed_count} prescribed.`
      : '');
  const decoupLine = intervals.decoupling_tightened_pct !== null && intervals.decoupling_tightened_pct !== undefined
    ? `Aerobic decoupling (working portion only): ${intervals.decoupling_tightened_pct > 0 ? '+' : ''}${intervals.decoupling_tightened_pct}%${intervals.decoupling_note ? ` — ${esc(intervals.decoupling_note)}` : ''}`
    : (intervals.decoupling_note ? esc(intervals.decoupling_note) : '');

  const rows = (intervals.efforts || []).map((e) => {
    const mins = Math.round((e.duration_s || 0) / 6) / 10;
    const bits = [`${mins} min`];
    if (e.avg_w !== null && e.avg_w !== undefined) bits.push(`${Math.round(e.avg_w)} W`);
    if (e.target_w !== null && e.target_w !== undefined && e.pct_of_target !== null && e.pct_of_target !== undefined) {
      bits.push(`${Math.round(e.pct_of_target)}% of ${Math.round(e.target_w)} W`);
    }
    if (e.time_in_band_pct !== null && e.time_in_band_pct !== undefined) bits.push(`${Math.round(e.time_in_band_pct)}% in band`);
    if (e.fade_pct !== null && e.fade_pct !== undefined && Math.abs(e.fade_pct) >= 5) {
      bits.push(e.fade_pct > 0 ? `faded ${e.fade_pct}%` : `built +${-e.fade_pct}%`);
    }
    return `
      <div class="interval-row">
        <div class="interval-row-head mono">#${e.n} · ${bits.join(' · ')}</div>
        <div class="interval-row-verdict">${esc(e.verdict || '')}</div>
      </div>`;
  }).join('');

  return `
    <section class="detail-section">
      <h4>Intervals${basis}</h4>
      ${matchLine ? `<p class="sub">${esc(matchLine)}</p>` : ''}
      ${decoupLine ? `<div class="detail-analytics-list"><div>${decoupLine}</div></div>` : ''}
      ${rows ? `<div class="intervals-list">${rows}</div>` : '<p class="sub">No sustained efforts detected.</p>'}
    </section>`;
}

// Build I: `sport` decides whether the last data column is Pace (swim) or
// Power (every other sport, reading lap.avg_power_w) -- same sportUsesPace
// gate renderDetailStats uses above, and the same real bug it fixes: a
// bike ride's laps table used to show a Pace column full of nonsense
// numbers instead of the real per-lap power sitting right there in
// lap.avg_power_w.
function renderLapsTable(laps, sport) {
  if (!laps || laps.length === 0) return '';
  const usesPace = sportUsesPace(sport);
  const rows = laps.map((lap) => {
    const distance = formatWorkoutDistance(lap.distance_m);
    const duration = formatClock(lap.duration_s);
    const lastCol = usesPace ? formatPace(lap.avg_pace_s_per_100m) : formatPower(lap.avg_power_w);
    const hasHr = lap.avg_hr !== null && lap.avg_hr !== undefined;
    return `
      <tr>
        <td>${esc(lap.index)}</td>
        <td>${distance ? esc(distance) : '—'}</td>
        <td>${duration ? esc(duration) : '—'}</td>
        <td>${lastCol ? esc(lastCol) : '—'}</td>
        <td>${hasHr ? esc(lap.avg_hr) : '—'}</td>
      </tr>`;
  }).join('');
  const lastHeader = usesPace ? 'Pace' : 'Power';
  return `
    <section class="detail-section">
      <h4>Laps (${laps.length})</h4>
      <div class="laps-table-wrap">
        <table class="laps-table">
          <thead><tr><th>#</th><th>Dist</th><th>Time</th><th>${lastHeader}</th><th>HR</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </section>`;
}

/** The main view's lap table: the device laps unless the analysis has its own lap tables. Those keep the
 * full lap table in Raw analysis; where that panel is not wired (`rawOpen` null) the master table
 * stands in, so the laps are never lost. */
function renderMainLapsSection(workout, pacing, rawOpen) {
  if (showsMainLapsTable(workout)) return renderLapsTable(workout.laps, workout.sport);
  const master = rawOpen === null ? buildMasterLaps(workout, pacing) : null;
  if (master) {
    return `
    <section class="detail-section master-laps">
      <h4>Laps (${master.rows.length})</h4>
      ${renderRawTable(master.columns, master.rows, () => '', 'master-laps-table')}
      <p class="sub">${esc(master.note)}</p>
    </section>`;
  }
  return rawOpen === null ? renderLapsTable(workout.laps, workout.sport) : '';
}

function renderPauseRows(pauses) {
  const rows = pauses.map((pause) => {
    const offset = formatOffset(pause.start_offset_s);
    const duration = formatClock(pause.duration_s);
    return `<div class="pause-row mono">${esc(offset)} · ${esc(duration)} · ${esc(pause.source)}</div>`;
  }).join('');
  return `<h5>Pauses (${pauses.length})</h5><div class="pauses-list">${rows}</div>`;
}

/** GPS-lap detection + race-phase pacing split (Andrew, 2026-09-22: "visible
 * in the race activity in the PWA... it will be long so maybe collapsible
 * chunks" -- reading a transcript where a lap/NP/efficiency/coasting table
 * exactly like this one, from this app's own analyzer, made another
 * coaching tool's race read far more specific than ours). Bike-only, real
 * compute fetched lazily by main.js's maybeLoadPacing -- `pacing` is
 * `state.pacingByWorkoutId[workout.id]` (`undefined` before that fires).
 * Collapsed `<details>` (this app's only collapsible-section convention --
 * see renderPastWeeksAccordion/renderGlossaryPanel) rather than always-open:
 * a full lap table for a multi-hour ride is exactly the "long" content
 * Andrew flagged. Shown for any bike workout with something to say (laps,
 * phases, or an informative reason there's neither) -- never silently
 * absent, so an athlete who expects race analysis and doesn't see it isn't
 * left guessing why. */
function renderRaceStartControl(workout, pacing, edit, editable) {
  const info = raceStartInfo(workout, pacing);
  if (!info) return '';
  const busy = edit?.status === 'submitting';
  const error = edit?.error ? `<span class="hist-error">${esc(edit.error)}</span>` : '';
  if (edit?.open && editable) {
    return `
      <p class="sub race-start-line">Race start (mm:ss):
        <input type="text" class="race-start-input" data-a="race-start:input" inputmode="numeric" value="${esc(formatClock(info.seconds))}" aria-label="Race start, mm:ss" ${busy ? 'disabled' : ''}>
        <button type="button" class="btn-ghost" data-a="race-start:save" ${busy ? 'disabled' : ''}>Save</button>
        <button type="button" class="btn-ghost" data-a="race-start:cancel" ${busy ? 'disabled' : ''}>Cancel</button>
        ${busy ? 'Re-analysing…' : ''} ${error}
      </p>`;
  }
  const change = editable ? ' · <button type="button" class="btn-ghost" data-a="race-start:edit">Change</button>' : '';
  return `<p class="sub race-start-line">Race start: ${esc(formatClock(info.seconds))} (${info.source})${change} ${error}</p>`;
}

function renderRaceAnalysisSection(workout, pacing, raceStartEdit = null, editable = false) {
  if (workout.sport !== 'bike' || effectiveKind(workout) !== 'race' || !pacing || pacing.status === 'idle') return '';

  let body;
  if (pacing.status === 'loading') {
    body = '<p class="sub">Loading race analysis…</p>';
  } else if (pacing.status === 'error') {
    // The tool's own error text is already athlete-legible (e.g. "no
    // time-series data is available...") -- not a raw exception, see
    // get_ride_pacing's own error shapes.
    body = `<p class="sub">${esc(pacing.error || 'Race analysis is not available for this ride.')}</p>`;
  } else {
    const effort = buildPacingEffort(workout, pacing);
    const lapsTable = effort.laps.rows.length > 0
      ? renderRawTable(effort.laps.columns, effort.laps.rows)
      : `<p class="sub">${esc(effort.lapsNote || 'No laps detected.')}</p>`;
    const phasesTable = effort.phases.rows.length > 0 ? renderRawTable(effort.phases.columns, effort.phases.rows) : '';
    body = renderRaceStartControl(workout, pacing, raceStartEdit, editable) + lapsTable + phasesTable;
  }

  return `
    <section class="detail-section">
      <details class="race-analysis">
        <summary>Pacing &amp; effort</summary>
        ${body}
      </details>
    </section>`;
}

/** The matching post-race interview (see save_race_debrief/RaceDebrief),
 * matched to this workout by calendar date -- only rendered when one
 * actually exists, so most workouts show nothing here. `debriefs` is
 * `state.raceDebriefs.data` (empty until maybeLoadRaceDebriefs's fetch
 * lands). Same labels as context.py's render_race_debriefs, so what the
 * athlete sees here and what the coach reads every turn say the same
 * thing. */
function renderRaceDebriefSection(workout, debriefs) {
  const workoutDate = (workout.date || '').slice(0, 10);
  const debrief = (debriefs || []).find((d) => d.event_date === workoutDate);
  if (!debrief) return '';

  const findings = (debrief.data_findings || []).map((f) => `<li>${esc(f)}</li>`).join('');
  return `
    <section class="detail-section">
      <details class="race-debrief">
        <summary>Race debrief — ${esc(debrief.event_name)}</summary>
        <div class="detail-analytics-list">
          ${debrief.result ? `<div><strong>Result:</strong> ${esc(debrief.result)}</div>` : ''}
          ${debrief.went_well ? `<div><strong>Went well:</strong> ${esc(debrief.went_well)}</div>` : ''}
          ${debrief.work_on ? `<div><strong>Work on:</strong> ${esc(debrief.work_on)}</div>` : ''}
          ${findings ? `<div><strong>Findings:</strong><ul>${findings}</ul></div>` : ''}
          ${debrief.training_implication ? `<div><strong>Training implication:</strong> ${esc(debrief.training_implication)}</div>` : ''}
          ${debrief.tactical_note ? `<div><strong>Tactical proposal (unconfirmed):</strong> ${esc(debrief.tactical_note)}</div>` : ''}
        </div>
      </details>
    </section>`;
}

// --- Workout shape chart (time x watts) --------------------------------------
// Geometry lives in shape.js; this only turns it into SVG. Colours are the
// shared ZONE_COLORS so the planned bars and the ridden line agree.

function renderShapeSvg(g, { label }) {
  const bars = g.bars.map((b) => `
    <polygon points="${b.points}" fill="${b.color}" fill-opacity="0.55"><title>${esc(b.label)} ${b.lo}-${b.hi} W</title></polygon>
    <rect x="${b.x.toFixed(1)}" y="${b.bandTop.toFixed(1)}" width="${b.w.toFixed(1)}" height="${Math.max(b.bandBottom - b.bandTop, 1).toFixed(1)}" fill="${b.color}" fill-opacity="0.35" stroke="${b.color}" stroke-width="0.5"/>`).join('');
  const runs = g.actualRuns.map((r) => `
    <polyline points="${r.points}" fill="none" stroke="var(--chip-off)" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>
    <polyline points="${r.points}" fill="none" stroke="${r.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`).join('');
  const yTicks = g.yTicks.map((t) => `
    <line x1="${g.plotLeft}" x2="${g.plotRight}" y1="${t.y.toFixed(1)}" y2="${t.y.toFixed(1)}" stroke="var(--line-soft)" stroke-width="0.5"/>
    <text x="${g.plotLeft - 4}" y="${(t.y + 3).toFixed(1)}" text-anchor="end" class="shape-tick">${esc(t.label)}</text>`).join('');
  const xTicks = g.xTicks.map((t) => `
    <text x="${t.x.toFixed(1)}" y="${g.height - 8}" text-anchor="middle" class="shape-tick">${esc(t.label)}</text>`).join('');
  return `
    <svg class="shape-chart" viewBox="0 0 ${g.width} ${g.height}" role="img" aria-label="${esc(label)}" preserveAspectRatio="xMidYMid meet">
      ${yTicks}${xTicks}
      <line x1="${g.plotLeft}" x2="${g.plotRight}" y1="${g.ftpY.toFixed(1)}" y2="${g.ftpY.toFixed(1)}" stroke="var(--ink-soft)" stroke-width="0.75" stroke-dasharray="3 3"/>
      <text x="${g.plotRight}" y="${(g.ftpY - 3).toFixed(1)}" text-anchor="end" class="shape-tick">FTP</text>
      ${bars}${runs}
    </svg>`;
}

const SHAPE_LEGEND_MARK = 'data-zone-key';

function renderShapeLegend(g) {
  return `
    <div class="shape-legend" ${SHAPE_LEGEND_MARK}>
      ${g.legend.map((l) => `<span class="shape-legend-item"><i class="shape-swatch" style="background:${l.color}"></i>${esc(l.zone)} ${esc(l.name)} <span class="mono">${esc(l.range)}</span></span>`).join('')}
    </div>`;
}

function renderShapeSection({ structured, ftpWatts, title, actual = [], caption = null }) {
  if (!ftpWatts) {
    return `
    <section class="detail-section">
      <h4>${esc(title)}</h4>
      <p class="sub">Set your FTP in Settings to see this workout drawn in watts.</p>
    </section>`;
  }
  const plan = structured ? expandStructure(structured, ftpWatts) : { segments: [], total_s: 0 };
  const g = shapeChartGeometry({ ...plan, actual, ftp: ftpWatts });
  if (g.isEmpty) return '';
  const label = g.hasActual && g.hasPlan
    ? 'Planned power targets with the ridden power overlaid, watts over time'
    : (g.hasActual ? 'Ridden power, watts over time' : 'Planned power targets, watts over time');
  return `
    <section class="detail-section shape-section">
      <h4>${esc(title)}</h4>
      ${caption ? `<p class="sub">${esc(caption)}</p>` : ''}
      ${renderShapeSvg(g, { label })}
      ${renderShapeLegend(g)}
    </section>`;
}

/** Completed bike ride: the matched plan's shape with the ridden power on top.
 * Only shown when the ride is matched to a planned session (Andrew, 2026-09-29). */
function renderCompletedShapeSection(workout, pacing, weeks, ftpWatts) {
  if (workout.sport !== 'bike') return '';
  const session = sessionForWorkout(workout, weeks);
  if (!session) return '';
  const actual = actualPoints(pacing?.data?.power_profile, workout.laps);
  return renderShapeSection({
    structured: session.structured,
    ftpWatts,
    title: 'Plan vs ridden',
    actual,
    caption: actual.length ? null : 'Power detail is still loading or unavailable offline -- showing the plan only.',
  });
}

// --- Raw analysis (read-only, from the cached workout) -------------------------

function renderRawTable(columns, rows, rowAttrs = () => '', tableClass = '') {
  return `
      <div class="laps-table-wrap${tableClass ? ' scroll-wide' : ''}">
        <table class="laps-table raw-table${tableClass ? ` ${tableClass}` : ''}">
          <thead><tr>${columns.map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead>
          <tbody>${rows.map((r, i) => `<tr${rowAttrs(r, i)}>${r.map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody>
        </table>
      </div>`;
}

function renderScoreBreakdown(score) {
  if (!score) return '';
  return `
      <div class="raw-score">
        <h5>${esc(score.title)}: <span class="raw-score-headline">${esc(score.headline)}</span></h5>
        ${score.reason ? `<p class="sub">${esc(score.reason)}</p>` : ''}
        ${score.components.length ? renderRawTable(
    ['Component', 'Score', 'Weight', 'Detail'],
    score.components.map((c) => [c.name, c.score, c.weight, c.detail]),
  ) : ''}
      </div>`;
}

function renderStartTrace(t) {
  const g = t.geometry;
  const line = (x, color) => (x === null ? '' : `<line x1="${x}" x2="${x}" y1="0" y2="${g.height}" stroke="${color}" stroke-width="1" stroke-dasharray="2 2"/>`);
  return `
        <div class="start-trace">
          <svg class="start-trace-chart" viewBox="0 0 ${g.width} ${g.height}" role="img" aria-label="Start ${esc(t.n)} power, peak ${esc(g.peakW)} watts" preserveAspectRatio="none">
            ${line(g.plannedEndX, 'var(--ink-faint)')}${line(g.launchX, 'var(--ink-soft)')}${line(g.stopX, 'var(--c-signal)')}
            <polyline points="${g.points}" fill="none" stroke="var(--accent-ink)" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>
          </svg>
          <div class="start-trace-text"><strong>Start ${esc(t.n)}</strong> ${esc(t.verdict)}</div>
        </div>`;
}

function renderStartTraces(traces) {
  if (!traces || traces.length === 0) return '';
  return `<div class="start-traces" aria-label="Power traces of each start"><p class="sub">1 s power per start. Dashed: launch, intended end, stop.</p>${traces.map(renderStartTrace).join('')}</div>`;
}

const TECHNIQUE_OPTIONS = [['skate', 'Skate'], ['classic', 'Classic']];

function renderKindRow(workout, editable, kindEdit) {
  const kind = effectiveKind(workout);
  const label = kindLabel(kind);
  if (!label && !editable) return '';
  const busy = kindEdit?.status === 'submitting';
  const control = editable ? `
      <select class="kind-select" data-a="workout:kind-select" aria-label="Workout kind" ${busy ? 'disabled' : ''}>
        ${kind ? '' : '<option value="" selected>Not set</option>'}
        ${KIND_OPTIONS.map(([k, name]) => `<option value="${esc(k)}" ${k === kind ? 'selected' : ''}>${esc(name)}</option>`).join('')}
      </select>` : '';
  const technique = editable && workout.sport === 'xc_ski' ? `
      <select class="kind-select" data-a="workout:technique-select" aria-label="Ski technique" ${busy ? 'disabled' : ''}>
        ${TECHNIQUE_OPTIONS.map(([k, name]) => `<option value="${esc(k)}"${k === (workout.ski_technique || 'skate') ? ' selected' : ''}>${esc(name)}</option>`).join('')}
      </select>` : '';
  return `
    <div class="kind-row">
      <span class="chat-chip kind-label">${esc(label || 'Kind not set')}</span>${control}${technique}
      ${busy ? `<span class="sub">${kindEdit.techniqueOnly ? 'Saving…' : 'Re-analysing…'}</span>` : ''}
      ${kindEdit?.status === 'error' ? `<span class="hist-error">${esc(kindEdit.error)}</span>` : ''}
    </div>`;
}

function renderPowerCurveSvg(g, priorLabel = '') {
  const yTicks = g.yTicks.map((t) => `
    <line x1="${g.plotLeft}" x2="${g.plotRight}" y1="${t.y.toFixed(1)}" y2="${t.y.toFixed(1)}" stroke="var(--line-soft)" stroke-width="0.5"/>
    <text x="${g.plotLeft - 4}" y="${(t.y + 3).toFixed(1)}" text-anchor="end" class="shape-tick">${esc(t.label)}</text>`).join('');
  const xTicks = g.xTicks.map((t) => `
    <text x="${t.x.toFixed(1)}" y="${g.height - 8}" text-anchor="middle" class="shape-tick">${esc(t.label)}</text>`).join('');
  return `
      <svg class="shape-chart power-curve-chart" viewBox="0 0 ${g.width} ${g.height}" role="img" aria-label="Power curve: best average watts for each duration, ${g.race ? 'this race against the 42-day best and the average of prior races' : 'this ride against the 90-day best'}" preserveAspectRatio="xMidYMid meet">
        ${yTicks}${xTicks}
        ${g.hasBest ? `<polyline class="curve-best" points="${g.best}" fill="none" stroke="var(--ink-soft)" stroke-width="1.5" stroke-dasharray="${g.race ? '1 4' : '4 3'}" stroke-linecap="${g.race ? 'round' : 'butt'}"/>` : ''}
        ${g.hasPrior ? `<polyline class="curve-prior" points="${g.prior}" fill="none" stroke="var(--c-form)" stroke-width="2" stroke-dasharray="7 3"/>` : ''}
        ${g.priorDot ? `<circle class="curve-prior" cx="${g.priorDot.x.toFixed(1)}" cy="${g.priorDot.y.toFixed(1)}" r="3.5" fill="var(--c-form)"/>` : ''}
        <polyline class="curve-ride" points="${g.ride}" fill="none" stroke="var(--accent-ink)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
      </svg>
      <div class="shape-legend">
        ${curveKey('var(--accent-ink)', '', g.race ? 'This race' : 'This ride')}
        ${g.hasBest ? curveKey('var(--ink-soft)', g.race ? '1 4' : '4 3', g.bestLabel) : ''}
        ${g.hasPrior || g.priorDot ? curveKey('var(--c-form)', '7 3', priorLabel) : ''}
      </div>`;
}

/** A legend key drawn as a short line in the series' dash pattern, so the series do not rely on colour alone. */
function curveKey(colour, dash, label) {
  return `<span class="shape-legend-item"><svg class="curve-key" width="26" height="8" aria-hidden="true"><line x1="2" y1="4" x2="24" y2="4" stroke="${colour}" stroke-width="2" stroke-linecap="round"${dash ? ` stroke-dasharray="${dash}"` : ''}/></svg>${esc(label)}</span>`;
}

/** Who is in the prior-race average (a tap-to-open date list), the races left out, and the note
 * when there is no average. */
function renderPriorRaceInfo(prior) {
  if (!prior) return '';
  const dates = prior.dates.length
    ? `<details class="curve-prior-dates"><summary>Races in the average (${prior.dates.length})</summary><p class="sub">${prior.dates.map(esc).join(', ')}</p></details>`
    : '';
  const left = prior.leftOut.length ? `<p class="sub">Left out: ${prior.leftOut.map(esc).join('; ')}.</p>` : '';
  return `${prior.note ? `<p class="sub curve-prior-note">${esc(prior.note)}</p>` : ''}${dates}${left}`;
}

/** "Free ride" section: where the pedalling time went (stacked zone bar), the notable efforts,
 * matches burned and the cost note. Always shown for a ride that has `analytics.free_ride`. */
function renderFreeRideSection(workout, { zoneKeyShown = false } = {}) {
  const m = buildFreeRide(workout);
  if (!m) return '';
  const bar = m.zoneBar.filter((z) => z.drawn)
    .map((z) => `<i style="flex:${z.pct} 0 0;background:${z.color}" title="${esc(z.label)}"></i>`).join('');
  // The workout graph's key already names every zone colour; when it is on the page the bar lists
  // only the labels and percentages, without a second colour key.
  const legend = m.zoneBar.map((z) => `<li>${zoneKeyShown ? '' : `<i style="background:${z.color}"></i>`}${esc(z.label)}</li>`).join('');
  return `
    <section class="detail-section free-ride">
      <h4>Free ride</h4>
      ${m.quality.map((q) => `<p class="sub">${esc(q)}</p>`).join('')}
      ${m.cost ? `<div class="detail-analytics-list"><div><strong>Cost:</strong> ${esc(m.cost)}</div></div>` : ''}
      ${m.creep ? `<p class="sub">${esc(m.creep)}</p>` : ''}
      ${m.zoneBar.length ? `<h5>Time in power zones</h5><div class="free-ride-zonebar" role="img" aria-label="Pedalling time by power zone">${bar}</div><ul class="free-ride-legend">${legend}</ul><p class="sub">${esc(m.coasting)}</p>` : ''}
      ${m.efforts ? `<h5>Notable efforts</h5>${renderRawTable(m.efforts.columns, m.efforts.rows)}` : ''}
      ${m.matches ? `<h5>Matches burned</h5><p class="sub">${esc(m.matches.summary)}</p>${renderRawTable(m.matches.columns, m.matches.rows)}` : ''}
    </section>`;
}

/** Lap x sector grid: cells are seconds lost vs the best time through that sector, heat-tinted. The
 * first column sticks while the table scrolls sideways inside its own wrapper; tapping a sector
 * header selects that sector (same selection as the map). */
function renderSectorGrid(grid) {
  const sel = (on) => (on ? ' cs-col--selected' : '');
  const head = grid.sectors.map((s) => `
            <th class="cs-col${sel(s.selected)}${s.kind ? ` cs-col--${s.kind}` : ''}" scope="col" data-a="workout:sector-select" data-sector="${s.sector}" tabindex="0" role="button" aria-pressed="${s.selected}" aria-label="${esc(s.aria)}, best ${esc(s.best)} s">${esc(s.label)}<small>${esc(s.best)}</small></th>`).join('');
  const body = grid.rows.map((r) => `
          <tr><th scope="row" class="cs-lap">${esc(r.label)} <small>${esc(r.time)} · ${esc(r.gap)}</small></th>${r.cells.map((c) => `<td class="cs-cell cs-heat-${c.heat}${c.best ? ' cs-cell--best' : ''}${sel(c.selected)}">${esc(c.text)}</td>`).join('')}</tr>`).join('');
  const foot = (label, key) => `<tr><th scope="row" class="cs-lap">${label}</th>${grid.sectors.map((s) => `<td class="cs-cell${sel(s.selected)}">${esc(s[key])}</td>`).join('')}</tr>`;
  return `
      <p class="sub">${esc(grid.ideal)}</p>
      <div class="cs-grid-wrap">
        <table class="cs-grid">
          <thead><tr><th scope="col" class="cs-lap">Lap</th>${head}</tr></thead>
          <tbody>${body}</tbody>
          <tfoot>${foot('Lost (total)', 'total')}${foot('Spread', 'spread')}</tfoot>
        </table>
      </div>
      <p class="sub">${esc(grid.caption)}</p>`;
}

/** Inline SVG of the best lap (no tiles, no requests): each sector stroked by loss tone, numbered,
 * with a start/finish marker. Tapping a sector (or its table row) highlights both. */
export function renderCourseMap(map, { expand = true } = {}) {
  const segs = map.sectors.map((s) => `
        <g class="cs-seg cs-seg--${s.tone}${s.kind ? ` cs-seg--${s.kind}` : ''}${s.selected ? ' cs-seg--selected' : ''}${s.dim ? ' cs-seg--dim' : ''}" data-a="workout:sector-select" data-sector="${s.sector}" role="button" tabindex="0" aria-pressed="${s.selected}" aria-label="${esc(s.aria)}">
          <title>${esc(s.aria)}</title>
          <polyline class="cs-hit" points="${s.points}" fill="none"/>
          <polyline class="cs-line" points="${s.points}" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
          <text class="cs-num" x="${s.label.x}" y="${s.label.y}" text-anchor="middle" dominant-baseline="central">${esc(s.name)}</text>
        </g>`).join('');
  return `
      <div class="cs-map-wrap">
      <svg class="cs-map" viewBox="${map.viewBox}" data-w="${map.width}" data-h="${map.height}" style="--cs-k:${map.k}" preserveAspectRatio="xMidYMid meet" role="group" aria-label="Map of the best lap split into numbered sections (S straight, C corner sequence), north up. Warmer colour means more time lost. Pinch or scroll with ctrl to zoom, drag to pan when zoomed, double-tap to reset.">
        ${segs}
        <g class="cs-start"><title>Start / finish</title><circle cx="${map.start.x}" cy="${map.start.y}" r="5"/></g>
        <text class="cs-north" x="${map.width - 8}" y="14" text-anchor="end">N &#8593;</text>
      </svg>
      <button type="button" class="btn-ghost cs-reset" data-a="workout:map-reset" ${map.zoomed ? '' : 'hidden'}>Reset view</button>
      ${expand ? '<button type="button" class="btn-ghost cs-expand" data-a="sector-overlay:open" aria-label="Expand course map to full screen">Expand</button>' : ''}
      </div>
      <div class="shape-legend">
        <span class="shape-legend-item"><i class="shape-swatch cs-key--neutral"></i>little lost</span>
        <span class="shape-legend-item"><i class="shape-swatch cs-key--warm"></i>top-3 loss</span>
        <span class="shape-legend-item"><i class="shape-swatch cs-key--hot"></i>biggest loss</span>
        ${map.sectors.some((s) => s.kind) ? '<span class="shape-legend-item"><i class="shape-swatch cs-key--corners"></i>dashed = corner sequence (C)</span>' : ''}
        <span class="shape-legend-item"><i class="shape-swatch cs-key--start"></i>start / finish</span>
      </div>`;
}

/** Full-screen "Course sectors" overlay: just the map, the lap x sector grid, the selected-sector
 * summary and the ideal-lap line. Empty string when the workout has no course sectors. */
export function renderSectorOverlay(workout, selectedSector = null, mapView = null) {
  const cs = buildCourseSectors(workout, selectedSector, mapView);
  if (!cs) return '';
  return `
    <div class="rd-overlay cs-overlay" id="sector-overlay" role="dialog" aria-modal="true" aria-label="Course sectors">
      <div class="rd-head" id="sector-overlay-head">
        <button type="button" class="btn-ghost" data-a="sector-overlay:close">&larr; Back</button>
        <div class="rd-title"><strong>Course sectors</strong></div>
        <button type="button" class="btn-ghost rd-x" data-a="sector-overlay:close" aria-label="Close">✕</button>
      </div>
      <div class="rd-body" id="sector-overlay-body">
        ${cs.map ? renderCourseMap(cs.map, { expand: false }) : ''}
        <p class="cs-summary" aria-live="polite">${esc(cs.selected || 'Tap a sector on the map or a column in the grid.')}</p>
        ${cs.grid ? renderSectorGrid(cs.grid) : ''}
      </div>
    </div>`;
}

/** "Mountain bike dynamics" (Garmin Grit / Flow / jumps, per lap) and the lap-over-lap "Course
 * sectors" table. Each shows only when the ride has that analytics block. */
function renderMtbSections(workout, selectedSector = null, mapView = null) {
  const m = buildMtbDynamics(workout);
  const cs = buildCourseSectors(workout, selectedSector, mapView);
  const mtb = m ? `
    <section class="detail-section mtb-dynamics">
      <h4>Handling &amp; terrain</h4>
      ${m.summary.length ? `<p>${m.summary.map(esc).join(' · ')}</p>` : ''}
      <p class="sub">${esc(m.note)}</p>
      ${m.laps ? renderRawTable(m.laps.columns, m.laps.rows) : ''}
    </section>` : '';
  const sectors = cs ? `
    <section class="detail-section course-sectors">
      <h4>Where the time went</h4>
      <p>${esc(cs.trend)}</p>
      <p class="sub">${esc(cs.note)}</p>
      ${cs.map ? renderCourseMap(cs.map) : ''}
      ${cs.selected ? `<p class="sub">${esc(cs.selected)}</p>` : ''}
      ${cs.grid ? renderSectorGrid(cs.grid) : ''}
    </section>` : '';
  return mtb + sectors;
}

/** "Race efficiency": the lap-to-lap verdict and per-lap NP / HR / EF, first in the race analysis. */
function renderRaceEfficiencySection(workout) {
  const re = buildRaceEfficiency(workout);
  if (!re) return '';
  return `
    <section class="detail-section race-efficiency">
      <h4>Lap efficiency</h4>
      <p class="${re.decoupled ? 're-verdict re-decoupled' : 're-verdict'}"><strong>${esc(re.verdict)}</strong></p>
      ${renderRawTable(re.laps.columns, re.laps.rows)}
      ${re.slopes ? `<p class="sub">${esc(re.slopes)}</p>` : ''}
      <p class="sub">${esc(re.note)}</p>
    </section>`;
}

/** Mean-maximal power curve: this ride against the 90-day best. In the race view (`raceView`) it is this
 * race against the 42-day best and the average of prior same-discipline races instead (engine-computed). */
function renderPowerCurveSection(workout, { raceView = false } = {}) {
  const analytics = workout?.analytics;
  const curve = powerCurveView(raceView ? raceCurveOf(analytics) : analytics?.power_curve, raceView ? (analytics?.prior_race_curve ?? null) : undefined);
  if (!curve) return '';
  return `
    <section class="detail-section power-curve">
      <h4>Power curve</h4>
      ${curve.note ? `<p class="sub">${esc(curve.note)}</p>` : ''}
      ${curve.geometry ? renderPowerCurveSvg(curve.geometry, curve.prior?.label) : ''}
      ${curve.prior ? renderPriorRaceInfo(curve.prior) : ''}
      ${renderRawTable(curve.columns, curve.rows)}
    </section>`;
}

function renderDiagnostics(d) {
  if (!d) return '';
  return `
      <h5>Drift and pauses</h5>
      ${d.lines.length ? `<div class="detail-analytics-list">${d.lines.map((line) => `<div>${highlightDrift(line)}</div>`).join('')}</div>` : ''}
      ${d.steady.map((line) => `<p class="sub">${esc(line)}</p>`).join('')}
      ${d.pauses.length ? renderPauseRows(d.pauses) : ''}`;
}

function renderRawAnalysisSection(workout, pacing, open) {
  const model = buildRawAnalysis(workout, pacing);
  if (!model) return '';
  const button = `<button type="button" class="btn-ghost" data-a="workout:raw-analysis-toggle" aria-expanded="${open ? 'true' : 'false'}">${open ? 'Hide raw analysis' : 'Raw analysis'}</button>`;
  if (!open) {
    return `
    <section class="detail-section">
      ${button}
    </section>`;
  }
  const race = model.race;
  return `
    <section class="detail-section raw-analysis">
      <div class="chat-thread-head"><h4>Raw analysis</h4>${button}</div>
      <p class="sub">The analyzer's full deterministic output for this ride. Read-only. Score weights are coach judgment, not a validated formula -- read the breakdown, not just the number.</p>
      ${model.summary.length ? `<div class="detail-analytics-list">${model.summary.map(([k, v]) => `<div><strong>${esc(k)}:</strong> ${esc(v)}</div>`).join('')}</div>` : ''}
      ${renderScoreBreakdown(model.score)}
      ${model.efforts ? `<h5>Efforts (${model.efforts.rows.length})</h5>${model.efforts.rows.length ? renderRawTable(model.efforts.columns, model.efforts.rows) : '<p class="sub">No sustained efforts detected.</p>'}` : ''}
      ${model.rounds ? `<h5>Rounds</h5>${renderRawTable(model.rounds.columns, model.rounds.rows)}` : ''}
      ${model.starts ? `<div class="raw-starts"><h5>Starts</h5>${model.starts.flag ? `<p class="sub">${esc(model.starts.flag)}</p>` : ''}${renderRawTable(model.starts.columns, model.starts.rows)}${renderStartTraces(model.starts.traces)}</div>` : ''}
      ${renderDiagnostics(model.diagnostics)}
      ${race?.score ? `<h5>Race analysis</h5>${renderScoreBreakdown(race.score)}` : ''}
      ${model.masterLaps ? `<div class="master-laps"><h5>Laps (${model.masterLaps.rows.length})</h5>${renderRawTable(model.masterLaps.columns, model.masterLaps.rows, () => '', 'master-laps-table')}<p class="sub">${esc(model.masterLaps.note)}</p></div>` : ''}
      ${model.deviceLaps ? `<h5>Device laps (${model.deviceLaps.rows.length}, as recorded)</h5>${renderRawTable(model.deviceLaps.columns, model.deviceLaps.rows)}${model.deviceLaps.canonical ? "<p class=\"sub\">The watch's own laps: raw, before double-trigger fragments are merged, the race is cut at the gun and missed laps are filled. Nothing else in the analysis uses them.</p>" : ''}` : ''}
      ${model.racePending ? '<p class="sub">Loading race analysis…</p>' : ''}
      ${model.raceError ? `<p class="sub">${esc(model.raceError)}</p>` : ''}
    </section>`;
}

function renderLengthsSummarySection(lengths) {
  const summary = formatLengthsSummary(lengths?.length);
  if (!summary) return '';
  return `
    <section class="detail-section">
      <h4>Lengths</h4>
      <p class="sub">${esc(summary)}</p>
    </section>`;
}

function renderDetailNotes(notes) {
  if (!notes) return '';
  return `
    <section class="detail-section">
      <h4>Notes</h4>
      <p class="detail-notes">${esc(notes)}</p>
    </section>`;
}

// --- Embedded workout chat (Phase C slice 1, per the design handoff's
// "Log tab -> Embedded workout chat") ---------------------------------------
// A scoped chat tied to the ONE workout the detail view shows -- same bubble/
// composer classes as the Coach tab (PR #43's chat treatment), its own
// message thread (main.js's state.workoutChat, EPHEMERAL: in-memory only,
// cleared when the detail closes). `chat` is {workoutId, messages} or null
// (defensive: renders nothing if it doesn't match this workout).

/** One message in a workout's persisted three-party thread (IDEA 016) -- role styling is
 * PERSPECTIVE-based (the viewer's own words are always "me"/right-aligned, everyone else's
 * are "coach"/left-aligned with a small label so athlete/AI/human-coach are never confused),
 * not a fixed sender->style mapping. Reuses `renderChatMarkdown` (same as the streaming AI
 * chat) so a coach's or the AI's formatted prose renders identically everywhere. */
function renderWorkoutThreadMessage(msg, viewerRole) {
  const isMine = msg.sender_role === viewerRole;
  const roleClass = isMine ? 'me' : 'coach';
  const label = isMine ? '' : { athlete: 'Athlete', ai_coach: 'AI coach', coach: 'Coach' }[msg.sender_role] || '';
  const chips = [label, msg.visibility === COACH_ONLY ? COACH_ONLY_LABEL : ''].filter(Boolean);
  return `
    <div class="chat-row ${roleClass}">
      ${chips.length ? `<div class="chat-chips">${chips.map((c) => `<span class="chat-chip">${esc(c)}</span>`).join('')}</div>` : ''}
      <div class="chat-bubble"><div class="chat-md">${renderChatMarkdown(msg.body)}</div></div>
    </div>`;
}

/** Replaces the old ephemeral, AI-only `renderWorkoutChatSection` -- one persisted, three-party
 * thread (athlete + AI coach + human coach), shown identically on the athlete's own workout
 * detail view (`viewerRole: 'athlete'`) and the coach roster's view of that same workout
 * (`viewerRole: 'coach'`), which never had any write surface here before (IDEA 016).
 *
 * `streamingChat` (athlete view only): the ephemeral `state.workoutChat` overlay for an
 * in-flight AI reply that hasn't been persisted (and refetched into `workout.chat_messages`)
 * yet -- gives the athlete's own send the same live-typing feel as before; once the turn
 * completes, main.js refetches and this overlay stops rendering (the now-updated
 * `workout.chat_messages` carries the identical content persisted).
 *
 * `inputId`/`sendAction`/`muteAction` are threaded through rather than hardcoded so ONE
 * function serves both surfaces with their own distinct DOM ids/dispatch actions. */
function renderWorkoutThread({
  workout, viewerRole, streamingChat = null, online, inputId, sendAction, muteAction, askAction = '', submitting = false,
}) {
  const key = sheetKeyFor(viewerRole === 'coach' ? 'roster-workout' : 'workout', workout.id);
  const messages = visibleThreadMessages(workout.chat_messages, viewerRole);
  const button = renderThreadButton(key, messages.length);
  if (!isSheetOpen(key)) return button;

  const muted = workout.chat_ai_muted;
  const listId = `${inputId.replace(/-input$/, '')}-messages`;
  const rows = messages.map((m) => renderWorkoutThreadMessage(m, viewerRole)).join('');
  const isStreamingHere = viewerRole === 'athlete' && streamingChat && streamingChat.workoutId === workout.id;
  const streamingMessages = isStreamingHere ? streamingChat.messages || [] : [];
  const lastStreaming = streamingMessages[streamingMessages.length - 1];
  const sendingLive = submitting
    || (isStreamingHere && !!lastStreaming && lastStreaming.role === 'assistant' && lastStreaming.status === 'streaming');
  const streamingRows = isStreamingHere ? streamingMessages.map(renderChatMessage).join('') : '';
  const draftKey = `${inputId}:${workout.id}`;
  const ask = viewerRole === 'coach' ? workout.coach_ask || null : null;
  const askRows = ask ? renderCoachAskRows(ask) : '';
  const busy = sendingLive || !online || (ask && ask.status === 'streaming');

  return button + renderThreadSheetShell({
    label: 'This workout only',
    title: `${sportLabel(workout.sport, workout.sport_detail, workout.ski_technique)} · ${dayWord(workout.date)}`,
    listId,
    tools: `<button type="button" class="btn-ghost chat-mute-btn" data-a="${esc(muteAction)}">${muted ? 'Unmute AI' : 'Mute AI'}</button>`,
    notes: muted ? '<p class="sub thread-note">The AI coach is muted in this thread -- only you and your coach will reply.</p>' : '',
    banner: !online ? '<div class="chat-banner">Offline -- this needs a connection.</div>' : '',
    messagesHtml: rows || streamingRows || askRows ? `<div class="chat-messages" id="${esc(listId)}">${rows}${streamingRows}${askRows}</div>` : '',
    emptyHtml: '<p class="sub thread-note">No messages yet.</p>',
    composer: `
      <div class="chat-composer">
        <textarea id="${esc(inputId)}" class="chat-input" data-draft-key="${esc(draftKey)}" placeholder="${viewerRole === 'coach' ? 'Write to the athlete, or ask the AI coach…' : 'Ask about this workout…'}" rows="2" ${busy ? 'disabled' : ''}>${esc(getDraft(draftKey))}</textarea>
        ${viewerRole === 'coach' ? '<p class="sub thread-note">Send to athlete posts in her thread. Ask AI coach is private: only you see the question and the reply.</p>' : ''}
        <div class="chat-composer-row">
          ${viewerRole === 'coach' ? `<button type="button" class="btn-ghost" data-a="${esc(askAction)}" ${busy ? 'disabled' : ''}>Ask AI coach</button>` : '<span></span>'}
          <button type="button" class="btn" data-a="${esc(sendAction)}" ${busy ? 'disabled' : ''}>${sendingLive ? 'Sending…' : viewerRole === 'coach' ? 'Send to athlete' : 'Send'}</button>
        </div>
      </div>`,
  });
}

/** The coach's in-flight (or just-failed) "Ask AI coach" turn, shown under the persisted thread
 * until main.js refetches the durable copy (`workout.coach_ask`, a client-only overlay). */
function renderCoachAskRows(ask) {
  const question = renderWorkoutThreadMessage(
    { sender_role: 'coach', body: ask.question, visibility: COACH_ONLY }, 'coach',
  );
  const answer = ask.status === 'error'
    ? `<div class="chat-row coach"><div class="chat-bubble"><div class="chat-md">${esc(ask.error || 'The AI coach could not answer.')}</div></div></div>`
    : `<div class="chat-row coach" data-stream-row><div class="chat-chips"><span class="chat-chip">AI coach</span><span class="chat-chip">${esc(COACH_ONLY_LABEL)}</span></div>
        <div class="chat-bubble"><div class="chat-md">${ask.answer ? renderChatMarkdown(ask.answer) : '<span class="sub">Thinking…</span>'}</div>${ask.status === 'streaming' ? '<span class="chat-cursor">▍</span>' : ''}</div></div>`;
  return question + answer;
}

/** Short weekday for a sheet title ("Tue"). */
function dayWord(isoDate) {
  return new Date(`${String(isoDate).slice(0, 10)}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short' });
}

/** The "Chat with coach" button pinned above the tab bar, with the thread's message count, plus a
 * spacer so the page's last section is never hidden behind it. */
function renderThreadButton(key, count) {
  return `
    <div class="thread-btn-spacer" aria-hidden="true"></div>
    <button type="button" class="thread-btn" data-a="thread-sheet:open" data-key="${esc(key)}">Chat with coach <span class="thread-btn-count">${count}</span></button>`;
}

/** The full-screen bottom sheet (ThreadSheet design): dimmed page behind, a sheet starting ~36px
 * below the top with a drag handle, a light-teal header band (label, title, 44px close), and the
 * shared chat panel inside -- message list scrolls, composer pinned at the bottom above the
 * keyboard/safe area, "↓ New reply" pill when scrolled up (chatPanel.js behaviour). */
function renderThreadSheetShell({
  label, title, listId, tools = '', notes = '', banner = '', messagesHtml, emptyHtml, composer,
}) {
  const header = `
      <div class="thread-head-text">
        <span class="thread-label">${esc(label)}</span>
        <b>${esc(title)}</b>
      </div>
      ${tools}
      <button type="button" class="thread-close" data-a="thread-sheet:close" aria-label="Close chat">×</button>`;
  return `
    <div class="thread-sheet-root">
      <div class="thread-backdrop" data-a="thread-sheet:close"></div>
      <div class="thread-sheet" role="dialog" aria-modal="true" aria-label="Chat about ${esc(title)}">
        <div class="thread-handle" aria-hidden="true"><span></span></div>
        ${renderChatPanel({
    header, banner: banner + notes, body: messagesHtml || emptyHtml, composer,
    pillId: `${listId}-pill`, pillAction: 'chat:jump-bottom', pillLabel: '↓ New reply',
    pillExtra: `data-list="${esc(listId)}"`,
  })}
      </div>
    </div>`;
}

/** A PLANNED session's scoped thread (the Plan tab's session detail): the same button + sheet as a
 * workout's, over the persisted session thread (`thread` is a conversation.js slice). */
function renderSessionThread({ session, thread, online }) {
  const key = sheetKeyFor('session', session.id);
  const button = renderThreadButton(key, thread.messages.length);
  if (!isSheetOpen(key)) return button;
  const muted = thread.muted;
  const listId = 'session-thread-messages';
  const rows = thread.messages.map((m) => renderWorkoutThreadMessage(m, 'athlete')).join('');
  const pendingRow = thread.pending
    ? renderWorkoutThreadMessage({ sender_role: 'athlete', body: thread.pending }, 'athlete') : '';
  const streamRow = thread.stream && !muted
    ? `<div class="chat-row coach" data-stream-row><div class="chat-chips"><span class="chat-chip">AI coach</span></div>
        <div class="chat-bubble"><div class="chat-md">${renderChatMarkdown(thread.stream)}</div><span class="chat-cursor">▍</span></div></div>`
    : '';
  const blocked = thread.sending || !online;
  const hasAnything = rows || pendingRow || streamRow;
  return button + renderThreadSheetShell({
    label: 'This session only',
    title: `${sessionDisplay(session).title} · ${dayWord(session.date)}`,
    listId,
    tools: `<button type="button" class="btn-ghost chat-mute-btn" data-a="session-thread:mute-toggle" ${online ? '' : 'disabled'}>${muted ? 'Unmute AI' : 'Mute AI'}</button>`,
    notes: muted ? '<p class="sub thread-note">The AI coach is muted in this thread -- only you and your coach will reply.</p>' : '',
    banner: (!online ? '<div class="chat-banner">Offline -- showing saved messages. Sending needs a connection.</div>' : '')
      + (thread.error ? `<div class="hist-error">${esc(thread.error)}</div>` : ''),
    messagesHtml: hasAnything ? `<div class="chat-messages" id="${listId}">${rows}${pendingRow}${streamRow}</div>` : '',
    emptyHtml: thread.status === 'loading' ? '<p class="sub thread-note">Loading&hellip;</p>'
      : (thread.status === 'error' ? "<p class=\"sub thread-note\">Couldn't load this chat. Check your connection and reopen it.</p>" : '<p class="sub thread-note">No messages yet.</p>'),
    composer: `
      <div class="chat-composer">
        <textarea id="session-thread-input" class="chat-input" data-form="session-thread" data-field="draft" placeholder="Ask about this session…" rows="2" ${blocked ? 'disabled' : ''}>${esc(thread.draft || '')}</textarea>
        <div class="chat-composer-row">
          <span></span>
          <button type="button" class="btn" data-a="session-thread:send" ${blocked ? 'disabled' : ''}>${thread.sending ? 'Sending…' : 'Send'}</button>
        </div>
      </div>`,
  });
}

/** The general athlete<->coach conversation thread (IDEA 016 Part 2): the same three parties and
 * perspective-based bubbles as a workout's thread (`renderWorkoutThreadMessage`), shown as "My
 * coach" in the athlete's Coach tab (`viewerRole: 'athlete'`) and on the roster's Conversations
 * sub-tab (`viewerRole: 'coach'`). `thread` is a `conversation.js` slice: messages are rendered
 * as stored; `pending` (the athlete's just-sent message awaiting its persisted copy) and
 * `stream` (the AI reply still arriving) are transient overlays. Offline, the cached messages
 * stay readable but the composer is disabled. The draft lives in state (`data-form` /
 * `data-field="draft"`), so a polling re-render never wipes half-typed text. */
function renderConversationThread({
  thread, viewerRole, online, inputId, sendAction, muteAction, draftForm, messagesId,
}) {
  const muted = thread.muted;
  const rows = thread.messages.map((m) => renderWorkoutThreadMessage(m, viewerRole)).join('');
  const pendingRow = thread.pending
    ? renderWorkoutThreadMessage({ sender_role: 'athlete', body: thread.pending }, viewerRole) : '';
  const streamRow = thread.stream && !muted
    ? `<div class="chat-row coach"><div class="chat-chips"><span class="chat-chip">AI coach</span></div>
        <div class="chat-bubble"><div class="chat-md">${renderChatMarkdown(thread.stream)}</div><span class="chat-cursor">▍</span></div></div>`
    : '';
  const blocked = thread.sending || !online;
  const hasAnything = rows || pendingRow || streamRow;
  const mutedNote = viewerRole === 'coach'
    ? 'The AI coach is muted in this thread -- only you and the athlete will reply.'
    : 'The AI coach is muted in this thread -- only you and your coach will reply.';
  return `
    <section class="detail-section conversation-thread" data-thread="${esc(viewerRole)}">
      <div class="chat-thread-head">
        <h4>${viewerRole === 'coach' ? 'Chat with athlete' : 'My coach'}</h4>
        <button type="button" class="btn-ghost chat-mute-btn" data-a="${esc(muteAction)}" ${online ? '' : 'disabled'}>${muted ? 'Unmute AI' : 'Mute AI'}</button>
      </div>
      ${muted ? `<p class="sub">${mutedNote}</p>` : ''}
      ${!online ? '<div class="chat-banner">Offline -- showing saved messages. Sending needs a connection.</div>' : ''}
      ${thread.status === 'error' && !hasAnything ? `<div class="hist-error">Couldn't load the conversation: ${esc(thread.error)}</div>` : ''}
      ${thread.status === 'loading' && !hasAnything ? '<p class="sub">Loading&hellip;</p>' : ''}
      ${hasAnything ? `
      <div class="chat-messages" id="${esc(messagesId)}">
        ${rows}${pendingRow}${streamRow}
      </div>` : (thread.status === 'ready' ? '<p class="sub">No messages yet.</p>' : '')}
      ${thread.status === 'error' && hasAnything ? `<div class="hist-error">${esc(thread.error)}</div>` : ''}
      <div class="chat-composer">
        <textarea id="${esc(inputId)}" class="chat-input" data-form="${esc(draftForm)}" data-field="draft" placeholder="${viewerRole === 'coach' ? 'Message your athlete…' : 'Message your coach…'}" rows="2" ${blocked ? 'disabled' : ''}>${esc(thread.draft || '')}</textarea>
        <div class="chat-composer-row">
          <span></span>
          <button type="button" class="btn" data-a="${esc(sendAction)}" ${blocked ? 'disabled' : ''}>${thread.sending ? 'Sending…' : 'Send'}</button>
        </div>
      </div>
    </section>`;
}

/** The race view's folded extras: power curve, race-start adjust, ride details, then the raw analysis
 * (its own toggle, wired by main.js; hidden where that panel is not wired). */
function renderRaceFolds(workout, pacing, { raceStartEdit, editable, rawAnalysisOpen }) {
  const fold = (title, body) => (body ? `<details class="rv-fold"><summary>${title}</summary><div class="rv-fold-body">${body}</div></details>` : '');
  const startControl = renderRaceStartControl(workout, pacing, raceStartEdit, editable);
  return `
    ${fold('Power curve', renderPowerCurveSection(workout, { raceView: true }))}
    ${fold('Race start', startControl)}
    ${fold('Ride details', renderDetailStats(workout))}
    ${rawAnalysisOpen === null ? '' : renderRawAnalysisSection(workout, pacing, rawAnalysisOpen)}`;
}

/** Full-screen drill-down for one section of a race. `drill` is main.js's `{label, mode, lap}`. */
export function renderRaceDrill(workout, {
  drill, fetched, online, mapView, note,
}) {
  return renderSectionDrill(buildDrill(workout, {
    label: drill.label, mode: drill.mode, lap: drill.lap, fetched, online, mapView,
  }), note);
}

/** `askCoach` (coach-mode Q&A build): `{ feedback, form, submit }`, same
 * shape `renderPlanSessionDetail` takes -- `feedback` is filtered here (via
 * `feedbackForWorkout`) down to just this workout's own questions. This
 * REPLACES the old `renderCoachConversationPlaceholder` stub ("coach
 * conversation -- coming soon") with the real component that stub was
 * gesturing at -- shown on the workout detail view in BOTH the athlete's
 * own Dashboard tab (`form` set, wired to a real submit action) and the
 * coach's roster view of the same workout (`form: null`/absent, read-only;
 * `chat` stays `null` there too, so `renderWorkoutChatSection` still renders
 * nothing on that surface -- unchanged). */
export function renderWorkoutDetail(workout, {
  chat, online, rpeEdit = null, editable = false, pacing = null, raceDebriefs = [],
  viewerRole = 'athlete', coachChatSubmitting = false,
  weeks = [], ftpWatts = null, rawAnalysisOpen = null, kindEdit = null, selectedSector = null, mapView = null,
  raceStartEdit = null, raceUi = {},
} = {}) {
  const badge = sourceBadge(workout.source);
  const shapeSection = renderCompletedShapeSection(workout, pacing, weeks, ftpWatts);
  // `renderAskCoachSection` (the old single-turn Feedback-based Q&A) is gone from here
  // entirely -- superseded by the unified thread below (IDEA 016); it's still used,
  // unchanged, for PLAN SESSIONS (renderPlanSessionDetail).
  const thread = renderWorkoutThread(viewerRole === 'coach' ? {
    workout, viewerRole, online, submitting: coachChatSubmitting,
    inputId: 'roster-workout-chat-input', sendAction: 'roster:workout-chat:send', muteAction: 'roster:workout-chat:mute-toggle',
    askAction: 'roster:workout-chat:ask-ai',
  } : {
    workout, viewerRole, streamingChat: chat, online,
    inputId: 'workout-chat-input', sendAction: 'workout-chat:send', muteAction: 'workout-chat:mute-toggle',
  });
  const header = `
    <div class="detail-header">
      <h3>${esc(sportLabel(workout.sport, workout.sport_detail, workout.ski_technique))}</h3>
      <div class="hist-meta mono">${esc(formatLongDate(parseIsoDate(workout.date.slice(0, 10))))}${badge ? ` <span class="chat-chip">${esc(badge)}</span>` : ''}</div>
    </div>
    ${renderKindRow(workout, editable, kindEdit)}`;
  const raceModel = buildRaceView(workout, { metric: raceUi.metric });
  if (raceModel) {
    return `${header}
    ${renderRaceCards(raceModel, raceUi)}
    ${renderRaceFolds(workout, pacing, { raceStartEdit, editable, rawAnalysisOpen })}
    ${editable ? renderRpeEditSection(workout, rpeEdit) : ''}
    ${renderRaceDebriefSection(workout, raceDebriefs)}
    ${thread}`;
  }
  return `${header}
    ${renderDetailStats(workout)}
    ${shapeSection}
    ${editable ? renderRpeEditSection(workout, rpeEdit) : ''}
    ${renderRaceDebriefSection(workout, raceDebriefs)}
    ${renderRaceEfficiencySection(workout)}
    ${renderFreeRideSection(workout, { zoneKeyShown: shapeSection.includes(SHAPE_LEGEND_MARK) })}
    ${renderMtbSections(workout, selectedSector, mapView)}
    ${renderPowerCurveSection(workout)}
    ${renderDetailAnalytics(workout.analytics)}
    ${renderSwimSetsSection(workout.analytics)}
    ${renderIntervalsSection(workout.analytics?.intervals)}
    ${renderRaceAnalysisSection(workout, pacing, raceStartEdit, editable)}
    ${rawAnalysisOpen === null ? '' : renderRawAnalysisSection(workout, pacing, rawAnalysisOpen)}
    ${renderMainLapsSection(workout, pacing, rawAnalysisOpen)}
    ${renderLengthsSummarySection(workout.lengths)}
    ${renderDetailNotes(workout.notes)}
    ${thread}`;
}

// --- Profile edit (Settings tab section) --------------------------------------
// Self-service profile editing (Phase 2.5) -- an athlete edits name/dob/sex/
// height/weight/CSS pace/pool days themselves instead of Fable hand-loading
// YAML. Lives as a section within the Settings tab (rather than its own tab)
// to minimize nav churn -- see main.js's loadProfile/handleSubmitProfile and
// forms.js's profileFormFromAthlete/serializeProfileForm for the data side.

const SEX_OPTIONS = [
  { value: '', label: 'Prefer not to say' },
  { value: 'male', label: 'Male' },
  { value: 'female', label: 'Female' },
  { value: 'other', label: 'Other' },
];

const POOL_DAY_LABELS = [
  { value: 'monday', label: 'Mon' },
  { value: 'tuesday', label: 'Tue' },
  { value: 'wednesday', label: 'Wed' },
  { value: 'thursday', label: 'Thu' },
  { value: 'friday', label: 'Fri' },
  { value: 'saturday', label: 'Sat' },
  { value: 'sunday', label: 'Sun' },
];

// --- Sports & thresholds (Settings tab, threshold-history build) -----------
// Read-only display of the athlete's configured sports + current threshold
// values per sport/metric -- Andrew's own "at least show the sport
// settings (user's sports, thresholds) on profile/settings" request.
// Deliberately no edit inputs: profile changes for these fields still go
// through the coach's update_athlete_profile tool, not a form field on this
// tab (the whole point of that tool being coach-owned). Reuses the same
// `profileForm`/`profileLoad` state renderProfilePanel already fetches via
// GET /api/athlete -- no separate fetch pattern invented for this section.
function renderSportsThresholdsPanel({ form, load }) {
  if (load.status === 'loading' || load.status === 'idle') {
    return `
      <div class="panel settings-panel">
        <h3 style="margin:0 0 12px;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-faint);">Sports &amp; thresholds</h3>
        <p class="sub">Loading&hellip;</p>
      </div>`;
  }
  if (load.status === 'error') {
    // renderProfilePanel already shows the load-error message once on this
    // tab -- this section just quietly shows nothing rather than a second,
    // redundant error banner.
    return '';
  }

  const sportsHtml = form.sports && form.sports.length > 0
    ? `<div class="settings-actions">${form.sports.map((s) => `<span class="chat-chip">${esc(sportLabel(s))}</span>`).join('')}</div>`
    : '<p class="field-hint" style="margin:0;">Not yet set -- treated as swim-only until a coach configures it.</p>';

  const thresholdRows = [
    ['CSS pace (per 100m)', form.cssPace ? esc(form.cssPace) : 'not set'],
    ['Lactate-threshold heart rate', form.lthrBpm ? `${esc(form.lthrBpm)} bpm` : 'not set'],
    ['FTP (bike)', form.ftpWatts ? `${esc(form.ftpWatts)} W` : 'not set'],
  ];

  return `
    <div class="panel settings-panel">
      <h3 style="margin:0 0 12px;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-faint);">Sports &amp; thresholds</h3>
      <p class="field-hint" style="margin:0 0 8px;">Read-only -- ask your coach to update these.</p>
      <label class="field">
        <span>Sports</span>
        ${sportsHtml}
      </label>
      ${thresholdRows.map(([label, value]) => `
      <label class="field">
        <span>${esc(label)}</span>
        <p class="field-hint" style="margin:0;">${value}</p>
      </label>`).join('')}
    </div>`;
}

function renderProfilePanel({ form, load, submit }) {
  if (load.status === 'loading' || load.status === 'idle') {
    return `
      <div class="panel settings-panel">
        <h3 style="margin:0 0 12px;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-faint);">Your profile</h3>
        <p class="sub">Loading your profile&hellip;</p>
      </div>`;
  }

  const loadError = load.status === 'error'
    ? `<div class="conn-result fail">Couldn't load your profile: ${esc(load.error)}</div>` : '';

  return `
    <div class="panel settings-panel">
      <h3 style="margin:0 0 12px;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-faint);">Your profile</h3>
      ${loadError}
      <label class="field">
        <span>Name</span>
        <input type="text" data-form="profile" data-field="name" value="${esc(form.name)}">
      </label>
      <label class="field">
        <span>Date of birth</span>
        <input type="date" data-form="profile" data-field="dob" value="${esc(form.dob)}">
      </label>
      <label class="field">
        <span>Sex</span>
        <select data-form="profile" data-field="sex">
          ${SEX_OPTIONS.map((opt) => `<option value="${opt.value}"${form.sex === opt.value ? ' selected' : ''}>${esc(opt.label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Height</span>
        <div style="display:flex;gap:8px;">
          <input type="number" min="0" step="1" inputmode="numeric" placeholder="ft" style="width:5em;" data-form="profile" data-field="heightFeet" value="${esc(form.heightFeet)}">
          <input type="number" min="0" max="11" step="1" inputmode="numeric" placeholder="in" style="width:5em;" data-form="profile" data-field="heightInches" value="${esc(form.heightInches)}">
        </div>
      </label>
      <label class="field">
        <span>Weight (lb)</span>
        <input type="number" min="0" step="0.1" inputmode="decimal" data-form="profile" data-field="weightLb" value="${esc(form.weightLb)}">
      </label>
      <label class="field">
        <span>CSS pace (per 100m, mm:ss)</span>
        <input type="text" placeholder="1:40" data-form="profile" data-field="cssPace" value="${esc(form.cssPace)}">
      </label>
      <label class="field">
        <span>Lactate-threshold heart rate (bpm)</span>
        <input type="number" min="0" step="1" inputmode="numeric" placeholder="e.g. 172" data-form="profile" data-field="lthrBpm" value="${esc(form.lthrBpm)}">
      </label>
      <label class="field">
        <span>Pool days</span>
        <div class="pool-days">
          ${POOL_DAY_LABELS.map((day) => `
            <label class="pool-day">
              <input type="checkbox" data-form="profile" data-field="pool_days" data-day="${day.value}" ${form.poolDays?.[day.value] ? 'checked' : ''}>
              <span>${day.label}</span>
            </label>`).join('')}
        </div>
      </label>
      <label class="field pool-day" style="flex-direction:row;align-items:center;gap:8px;">
        <input type="checkbox" data-form="profile" data-field="email_notifications_enabled" ${form.emailNotificationsEnabled ? 'checked' : ''}>
        <span>Email notifications (a coach reply, or your own question reaching your coach)</span>
      </label>
      <div class="settings-actions">
        <button type="button" class="btn" data-a="profile:submit" ${submit.status === 'submitting' ? 'disabled' : ''}>${submit.status === 'submitting' ? 'Saving…' : 'Save'}</button>
      </div>
      ${renderSubmitResult(submit)}
    </div>`;
}

// --- Feedback (durable feedback log -- data paths still used by the
// Ask-the-coach sections and the coach roster; the athlete-facing Feedback
// TAB itself was retired, web/resources-tab-library-review) ---------------

const FEEDBACK_TYPE_LABELS = {
  research_question: 'Research question',
  feature_request: 'Feature request',
  comment: 'Comment',
  bug: 'Bug',
};

function formatFeedbackDate(isoString) {
  const d = new Date(isoString);
  return Number.isNaN(d.getTime()) ? isoString : d.toLocaleString();
}

// --- Resources tab (research library review, web/resources-tab-library-review) ---
// Structured as titled sections so a future one (e.g. favorite podcast
// links) slots in alongside "Research library" without restructuring the
// tab -- see renderResourcesTab's own top-level layout.
//
// Card fields: `summary`/`recommendation`/`heading` are authored content
// (`library/review-cards/*.yaml`); `confidence`/`tags`/`source_count`/
// `weak_source_count`/`dossier`/`reviewed`/`needs_judgment`/`stale` are all
// DERIVED server-side (GET /api/library/cards, backend/app/routes/
// library.py) -- never hand-typed, never recomputed here. `latest_review`
// (or null) is this card's most recent accept/flag decision.

const LIBRARY_FILTERS = [
  { id: 'all', label: 'All' },
  { id: 'needs_review', label: 'Needs review' },
  { id: 'flagged', label: 'Flagged' },
];

function libraryConfidenceBadgeClass(confidence) {
  if (confidence === 'high') return 'badge-ok';
  if (confidence === 'medium-high' || confidence === 'medium') return 'badge-warn';
  if (confidence) return 'badge-fail';
  return '';
}

/** web/review-fixes-chart-scale fix 2: filtering keys off the server-
 * derived `review_state`, not the raw `reviewed`/`stale` markers -- an
 * accepted-and-current card (`review_state === 'accepted'`) is done and
 * drops out of "Needs review" even while `stale`/`reviewed` still reflect
 * the pre-apply marker state (`library-review-apply` hasn't run yet). */
function matchesLibraryFilter(card, filter) {
  if (filter === 'needs_review') return card.review_state !== 'accepted';
  if (filter === 'flagged') return card.review_state === 'flagged';
  return true;
}

function renderLibrarySortControl(sort) {
  return `
    <div class="chip-row library-sort-row" role="group" aria-label="Sort files">
      <span class="library-sort-label">Sort</span>
      ${LIBRARY_SORTS.map((o) => `
        <button type="button" class="chip${o.id === sort ? ' active' : ''}" data-a="library:sort" data-sort="${o.id}" aria-pressed="${o.id === sort}">
          ${esc(o.label)}
        </button>`).join('')}
    </div>`;
}

function renderLibraryFilterChips(filter) {
  return `
    <div class="chip-row" role="group" aria-label="Filter cards">
      ${LIBRARY_FILTERS.map((f) => `
        <button type="button" class="chip${f.id === filter ? ' active' : ''}" data-a="library:filter" data-filter="${f.id}">
          ${esc(f.label)}
        </button>`).join('')}
    </div>`;
}

/** web/review-fixes-chart-scale fix 2: one status badge driven entirely by
 * the server-derived `review_state`, replacing the old always-marker-based
 * Reviewed/Unreviewed badge (which couldn't reflect a just-recorded
 * decision until `library-review-apply` ran) plus a separately-bolted-on
 * Flagged badge. "Stale" stays its own, separate badge -- it's about
 * whether the section's TEXT has drifted since the card was authored, an
 * orthogonal question to what decision (if any) was last recorded. */
const LIBRARY_REVIEW_STATE_BADGE = {
  accepted: { text: 'Accepted (pending apply)', cls: 'badge-ok' },
  flagged: { text: 'Flagged', cls: 'badge-fail' },
  reviewed: { text: 'Reviewed', cls: 'badge-ok' },
  unreviewed: { text: 'Unreviewed', cls: 'badge-warn' },
};

function renderLibraryCardBadges(card) {
  const confidenceClass = libraryConfidenceBadgeClass(card.confidence);
  const state = LIBRARY_REVIEW_STATE_BADGE[card.review_state] || LIBRARY_REVIEW_STATE_BADGE.unreviewed;
  return `
    <div class="library-card-badges">
      ${card.confidence ? `<span class="badge ${confidenceClass}">${esc(card.confidence)} confidence</span>` : ''}
      <span class="badge ${state.cls}">${esc(state.text)}</span>
      ${card.stale ? '<span class="badge badge-fail">Stale</span>' : ''}
    </div>`;
}

function renderLibraryCard(card) {
  return `
    <div class="panel library-card">
      ${renderLibraryCardBadges(card)}
      <h3 class="library-card-heading">${esc(card.heading)}</h3>
      <div class="library-card-file mono">${esc(card.file)}</div>
      <p class="library-card-summary">${esc(card.summary)}</p>
      <p class="library-card-recommendation"><strong>Coach's call:</strong> ${esc(card.recommendation)}</p>
      <div class="library-card-meta mono">${card.source_count} source${card.source_count === 1 ? '' : 's'}${card.weak_source_count ? ` (${card.weak_source_count} to weigh)` : ''}</div>
      <div class="settings-actions">
        <button type="button" class="btn-ghost" data-a="library:open-file" data-file="${esc(card.file)}">Read full section</button>
      </div>
    </div>`;
}

/** `actionable` (web/review-fixes-chart-scale fix 3) is `{ reviewDrafts,
 * reviewSubmit, online }` for the admin's "Needs review" filter, `null`
 * otherwise -- when set, cards render via `renderApprovalCard` (Accept/
 * Flag buttons, needs-judgment-first ordering), the SAME cards that used
 * to live in a separate "Approvals" section below this one. That section
 * is gone: "Needs review" already is exactly this list (see
 * `matchesLibraryFilter`), so showing it twice -- once here without
 * buttons, once again below with them -- was two lists for one job. */
function renderLibraryCardGrid(cardsState, filter, actionable, sort) {
  if (cardsState.status === 'loading' && !cardsState.data.length) {
    return '<p class="sub">Loading the research library&hellip;</p>';
  }
  if (cardsState.status === 'error' && !cardsState.data.length) {
    return `<div class="hist-error">Couldn't load the research library: ${esc(cardsState.error)}</div>`;
  }
  const filtered = (cardsState.data || []).filter((c) => matchesLibraryFilter(c, filter));
  if (filtered.length === 0) {
    return actionable
      ? '<p class="sub">Nothing waiting on review.</p>'
      : '<p class="sub">Nothing matches this filter.</p>';
  }

  const fileOrder = sortLibraryFiles(filtered, sort);
  const fileRank = new Map(fileOrder.map((f, i) => [f, i]));

  if (actionable) {
    // Needs-judgment-first -- same "the human most needs to weigh these"
    // ordering the old, now-removed Approvals section used; the chosen file
    // sort orders cards within each judgment group (Array.sort is stable).
    const sorted = [...filtered].sort((a, b) => fileRank.get(a.file) - fileRank.get(b.file)).sort(
      (a, b) => (a.needs_judgment === b.needs_judgment ? 0 : a.needs_judgment ? -1 : 1),
    );
    return sorted.map(
      (c) => renderApprovalCard(c, actionable.reviewDrafts, actionable.reviewSubmit, actionable.online),
    ).join('');
  }

  const byFile = new Map();
  filtered.forEach((card) => {
    if (!byFile.has(card.file)) byFile.set(card.file, []);
    byFile.get(card.file).push(card);
  });

  const now = new Date();
  return fileOrder.map((file) => {
    const cards = byFile.get(file);
    const added = fileAddedDate(cards, file);
    const addedLabel = formatAddedLabel(added);
    return `
    <div class="library-file-group">
      <h4 class="library-file-group-heading mono">${esc(file)}
        ${isNewFile(added, now) ? '<span class="badge badge-ok library-new-badge">New</span>' : ''}
        ${addedLabel ? `<span class="library-added-label">${esc(addedLabel)}</span>` : ''}
      </h4>
      ${cards.map(renderLibraryCard).join('')}
    </div>`;
  }).join('');
}

/** Approvals (admin-only): unreviewed + stale cards, needs-judgment first --
 * same "the human most needs to weigh these" ordering
 * `library_review.sort_for_review` uses server-side, applied here to the
 * card-level `needs_judgment` flag since a card, unlike a raw review item,
 * may bundle several claims. */
function renderApprovalCard(card, reviewDrafts, reviewSubmit, online) {
  const key = `${card.file}#${card.section}`;
  const draft = reviewDrafts[key] || '';
  const submitting = reviewSubmit.status === 'submitting' && reviewSubmit.key === key;
  const rowError = reviewSubmit.status === 'error' && reviewSubmit.key === key ? reviewSubmit.error : null;
  // Disabled offline (per this section's own banner, not just re-stated per
  // card) as well as while a submit for THIS card is already in flight --
  // there's nothing to optimistically apply against with no connection.
  const disabled = submitting || !online;

  return `
    <div class="panel library-card">
      ${renderLibraryCardBadges(card)}
      ${card.needs_judgment ? '<span class="badge badge-warn">Needs judgment</span>' : '<span class="badge">Mechanical</span>'}
      <h3 class="library-card-heading">${esc(card.heading)}</h3>
      <div class="library-card-file mono">${esc(card.file)}</div>
      <p class="library-card-summary">${esc(card.summary)}</p>
      <p class="library-card-recommendation"><strong>Coach's call:</strong> ${esc(card.recommendation)}</p>
      <div class="settings-actions">
        <button type="button" class="btn-ghost" data-a="library:open-file" data-file="${esc(card.file)}" data-anchor="${esc(card.heading)}">Read full section</button>
      </div>
      <label class="field">
        <span>Flag note (required to flag)</span>
        <textarea rows="2" data-form="library-review" data-field="note" data-key="${esc(key)}" placeholder="What needs a second look?" ${!online ? 'disabled' : ''}>${esc(draft)}</textarea>
      </label>
      <div class="settings-actions">
        <button type="button" class="btn" data-a="library:review:accept" data-file="${esc(card.file)}" data-section="${esc(card.section)}" data-hash="${esc(card.content_hash || '')}" ${disabled ? 'disabled' : ''}>Accept</button>
        <button type="button" class="btn-ghost" data-a="library:review:flag" data-file="${esc(card.file)}" data-section="${esc(card.section)}" data-hash="${esc(card.content_hash || '')}" ${disabled ? 'disabled' : ''}>Flag</button>
      </div>
      ${rowError ? `<div class="conn-result fail">${esc(rowError)}</div>` : ''}
    </div>`;
}

/** "Read full section": the topic file's markdown, rendered via the same
 * markdown pipeline chat replies use (marked, `<` neutralized before
 * parsing -- see markdown.js's own security-posture doc comment). Scrolling
 * to `openFile.anchor` (the card's verbatim heading text) is main.js's job
 * (scrollToLibrarySectionAnchor), since marked doesn't generate heading
 * `id`s to link to directly. */
function renderLibraryFileView({ openFile, file, online }) {
  const body = (() => {
    if (file.status === 'loading') return '<p class="sub">Loading&hellip;</p>';
    if (file.status === 'error') {
      return `<div class="hist-error">Couldn't load ${esc(openFile.name)}: ${esc(file.error)}</div>`;
    }
    if (!file.data) return '';
    return `<div id="library-file-content" class="library-file-content">${renderChatMarkdown(file.data.content)}</div>`;
  })();

  return `
    <div class="wrap settings-wrap">
      <header class="mast">
        <div class="s-head"><button type="button" class="btn-ghost" data-a="library:close-file">&larr; Back</button></div>
        <span class="mark mono">${esc(openFile.name)}</span>
      </header>
      ${!online ? '<div class="chat-banner">Offline -- showing the last-loaded copy.</div>' : ''}
      ${body}
    </div>`;
}

export function renderResourcesTab({
  cards, filter, sort = DEFAULT_LIBRARY_SORT, openFile, file, isAdmin, reviewDrafts, reviewSubmit, backendConfigured, online,
  showBikeFit = false,
}) {
  if (!backendConfigured) {
    return renderBackendNeededNotice('Resources needs you to sign in and set a backend URL and token first.');
  }
  if (openFile) {
    return renderLibraryFileView({ openFile, file, online });
  }
  // web/review-fixes-chart-scale fix 3: "Needs review" (admin-only) IS the
  // Approvals list now -- one actionable list, not this filtered-but-inert
  // view plus a separate "Approvals" section below duplicating the same
  // cards with buttons. `actionable` is null for every other filter (`all`/
  // `flagged`), which stay plain, non-actionable cards.
  const actionable = (isAdmin && filter === 'needs_review') ? { reviewDrafts, reviewSubmit, online } : null;
  return `
    <div class="wrap settings-wrap">
      <header class="mast">
        <div>
          <span class="mark">swim-coach · resources</span>
          <h1>Resources</h1>
          <p class="sub">The research library behind your plan.</p>
        </div>
      </header>
      ${!online ? '<div class="chat-banner">Offline -- showing the last-loaded cards.</div>' : ''}
      ${showBikeFit ? `
      <section>
        <div class="s-head"><h2>Bike geometry</h2></div>
        ${renderBikeFitEntryPanel()}
      </section>` : ''}
      ${isAdmin ? `
      <section>
        <div class="s-head"><h2>Research library</h2></div>
        ${renderLibraryFilterChips(filter)}
        ${renderLibrarySortControl(sort)}
        ${actionable && !online ? '<div class="chat-banner">Offline -- accept/flag needs a connection.</div>' : ''}
        ${renderLibraryCardGrid(cards, filter, actionable, sort)}
      </section>` : `
      <section>
        <div class="s-head"><h2>Research library</h2></div>
        <p class="sub">Research library coming soon.</p>
      </section>`}
    </div>`;
}

// --- Roster tab ("My Athletes" -- coach-mode Phase 1) ----------------------
// Coach-side view: the athletes who've granted this signed-in identity
// coach access (GET /api/coach/athletes), then -- once one is selected --
// that athlete's logged workouts (each with a nested planned-vs-actual
// `quality` object, see engine/swim_coach/quality.py -- named `quality`, not
// `compliance`, so it doesn't collide with the engine's other, authoritative
// weekly-aggregate `compliance` number; see IDEAS.md's resolved IDEA 006)
// and durable feedback log, with a reply box for entries that don't have
// one yet.
// Deliberately scoped to roster + grants only for this chunk -- the
// direct-to-coach chat UI and the workout-comment box are a separate,
// later piece (see the branch brief).

function renderCoachedAthleteRow(athlete) {
  return `
    <button type="button" class="hist-row" data-a="roster:select-athlete" data-slug="${esc(athlete.slug)}">
      <div class="hist-body">
        <div class="hist-title"><span>${esc(athlete.name || athlete.slug)}</span></div>
        <div class="hist-meta mono">${esc(athlete.slug)}</div>
      </div>
    </button>`;
}

function renderCoachedAthletesList(athletes) {
  if (athletes.status === 'loading' && athletes.data.length === 0) {
    return '<p class="sub">Loading your athletes&hellip;</p>';
  }
  if (athletes.status === 'error') {
    return `<div class="hist-error">Couldn't load your athletes: ${esc(athletes.error)}</div>`;
  }
  if (athletes.data.length === 0) {
    return '<p class="sub">No one has granted you coach access yet.</p>';
  }
  return `<div class="hist-list">${athletes.data.map(renderCoachedAthleteRow).join('')}</div>`;
}

/** One `WorkoutQuality` (planned-vs-actual for a single logged workout)
 * rendered as a plain, one-line summary -- `matched: false` (no planned
 * session lines up with this workout at all) short-circuits before the
 * delta/intensity/quality fields are even meaningful. */
function formatQualityLine(quality) {
  if (!quality) return null;
  if (!quality.matched) return 'No matching planned session';
  const parts = [];
  if (quality.distance_delta_pct !== null && quality.distance_delta_pct !== undefined) {
    const sign = quality.distance_delta_pct >= 0 ? '+' : '';
    parts.push(`${sign}${quality.distance_delta_pct.toFixed(1)}% distance`);
  }
  if (quality.duration_delta_pct !== null && quality.duration_delta_pct !== undefined) {
    const sign = quality.duration_delta_pct >= 0 ? '+' : '';
    parts.push(`${sign}${quality.duration_delta_pct.toFixed(1)}% duration`);
  }
  parts.push(`${quality.intensity_match} intensity`);
  return parts.join(', ');
}

// `now` is accepted (unused) so this matches renderCompletedRow's shared
// `(workout, now)` call shape (see renderFeedRow) -- no rate-reminder chip
// here, only D2's load chip: this is the coach's read-only view of someone
// else's training, and the reminder is an athlete-facing nudge to log their
// own effort, not something a coach acts on.
function renderCoachWorkoutRow(workout, now) {
  const metaParts = [formatDuration(workout.duration_min)];
  const distance = formatWorkoutDistance(workout.distance_m);
  if (distance) metaParts.push(distance);
  const qualityLine = formatQualityLine(workout.quality);
  const qualitySummary = workout.quality?.quality_summary;

  return `
    <button type="button" class="hist-row" data-a="roster:open-workout" data-id="${esc(workout.id)}">
      <div class="hist-date mono">${esc(formatShortDate(parseIsoDate(workout.date.slice(0, 10))))}</div>
      <div class="hist-body">
        <div class="hist-title">
          <span>${esc(sportLabel(workout.sport, workout.sport_detail, workout.ski_technique))}</span>
          ${renderRpeChip(workout)}
          ${renderLoadChip(workout)}
        </div>
        <div class="hist-meta mono">${metaParts.join(' · ')}</div>
        ${qualityLine ? `<div class="hist-analytics mono">${esc(qualityLine)}</div>` : ''}
        ${qualitySummary ? `<div class="hist-analytics">${esc(qualitySummary)}</div>` : ''}
      </div>
    </button>`;
}

/** Small "about" line describing which workout/session a Feedback entry is
 * linked to (coach-mode Q&A build) -- previously the coach's roster Feedback
 * list showed a bare question with no indication of what it was about.
 * `null` for an unlinked entry (a plain feature_request/comment/bug, or a
 * coach-logged research_question -- neither carries either field). Plain
 * text, unescaped -- callers `esc()` it same as any other interpolated
 * value. */
function formatFeedbackContext(entry) {
  if (entry.workout_id) return 'About a logged workout';
  if (entry.session_date) {
    return `About ${sportLabel(entry.session_sport)} on ${formatShortDate(parseIsoDate(entry.session_date))}`;
  }
  return null;
}

function renderCoachFeedbackEntry(entry, replyDraft, replySubmit) {
  const submitting = replySubmit.status === 'submitting' && replySubmit.feedbackId === entry.id;
  const submitError = replySubmit.status === 'error' && replySubmit.feedbackId === entry.id
    ? `<div class="conn-result fail">${esc(replySubmit.error)}</div>` : '';
  const context = formatFeedbackContext(entry);

  return `
    <div class="panel feedback-entry">
      <div class="feedback-entry-head">
        <span class="chat-chip">${esc(FEEDBACK_TYPE_LABELS[entry.type] || entry.type)}</span>
        ${entry.needs_human_review ? '<span class="chat-chip chip-skipped">Needs review</span>' : ''}
        <span class="feedback-entry-date mono">${esc(formatFeedbackDate(entry.created_at))}</span>
      </div>
      ${context ? `<div class="feedback-entry-context mono">${esc(context)}</div>` : ''}
      <p class="feedback-entry-body">${esc(entry.body)}</p>
      ${entry.ai_provisional_answer ? `
      <div class="detail-section">
        <h4>AI provisional answer</h4>
        <p class="detail-notes">${esc(entry.ai_provisional_answer)}</p>
      </div>` : ''}
      ${entry.coach_reply ? `
      <div class="detail-section">
        <h4>Your reply</h4>
        <p class="detail-notes">${esc(entry.coach_reply)}</p>
      </div>` : `
      <label class="field">
        <span>Reply as coach</span>
        <textarea rows="3" data-form="roster-reply" data-field="body" data-id="${esc(entry.id)}" placeholder="Write a reply&hellip;">${esc(replyDraft || '')}</textarea>
      </label>
      <div class="settings-actions">
        <button type="button" class="btn" data-a="roster:reply-submit" data-id="${esc(entry.id)}" ${submitting ? 'disabled' : ''}>${submitting ? 'Sending…' : 'Send reply'}</button>
      </div>
      ${submitError}`}
    </div>`;
}

function renderCoachFeedbackSection(feedback, replyDrafts, replySubmit) {
  if (feedback.status === 'loading' && feedback.data.length === 0) {
    return '<p class="sub">Loading feedback&hellip;</p>';
  }
  if (feedback.status === 'error') {
    return `<div class="hist-error">Couldn't load feedback: ${esc(feedback.error)}</div>`;
  }
  if (feedback.data.length === 0) {
    return '<p class="sub">Nothing logged yet.</p>';
  }
  return feedback.data.map((entry) => renderCoachFeedbackEntry(entry, replyDrafts[entry.id], replySubmit)).join('');
}

// --- Health status (durable injury/illness record, coach roster) -----------
// Built after a real, undetected athlete health incident exposed this system
// had NO durable record of health status anywhere -- see
// engine/swim_coach/models.HealthStatus's docstring for the full rationale.
// This section is deliberately the loudest thing on the coach roster's
// per-athlete view: an active (unresolved) status renders in the alarm-red
// `.health-status-active` box (same tokens `.wellness-stat--concerning`/
// `.chip-skipped` already use for "needs attention"), never the app's
// ordinary quiet `.panel` voice -- see index.html's CSS comment on that
// class for why. Absence of an active status is rendered as an EXPLICIT,
// honestly-worded "nothing on file" -- never silence, and never phrased as
// an all-clear (per HealthStatus's own docstring: no record is not the same
// as "definitely fine").

const HEALTH_RESTRICTION_LABELS = {
  none: 'No restriction',
  light_only: 'Light training only',
  no_training: 'No training',
};

const HEALTH_SOURCE_LABELS = {
  self_reported: 'Self-reported',
  practitioner: 'Practitioner guidance',
};

// Second-iteration fields (industry-modeling evolution, see engine/
// swim_coach/models.py's HealthStatus docstring for the full citations):
// coarse body-region/onset/severity labels for the coach's direct-entry
// form and the active-status/history chips below. All three stay optional
// everywhere they're rendered -- an unset value renders no chip at all,
// never a "Not specified" chip mixed in among real ones.
const HEALTH_BODY_REGION_LABELS = {
  shoulder: 'Shoulder',
  knee: 'Knee',
  back: 'Back',
  hip: 'Hip',
  ankle_foot: 'Ankle/foot',
  elbow_wrist: 'Elbow/wrist',
  illness_systemic: 'Illness/systemic',
  head_neck: 'Head/neck',
  other: 'Other',
};

const HEALTH_ONSET_LABELS = {
  acute: 'Acute (sudden)',
  gradual: 'Gradual (overuse)',
};

const HEALTH_SEVERITY_LABELS = {
  slight: 'Slight (<=1 day)',
  minimal: 'Minimal (2-3 days)',
  mild: 'Mild (4-7 days)',
  moderate: 'Moderate (8-28 days)',
  serious: 'Serious (>28 days-6mo)',
  long_term: 'Long-term (>6mo)',
};

/** Small chips for whichever of body_region/onset/severity are actually set
 * on this entry -- reused by both the active-status box and each history
 * entry. Omits a chip entirely for a field that's `None`/absent, same
 * "only show what's known" discipline as the backend context injection
 * (backend/app/context.py's `_render_active_health_status`) -- never a
 * "not specified" placeholder chip. */
function renderHealthStatusExtraChips(entry) {
  const chips = [];
  if (entry.body_region) {
    chips.push(esc(HEALTH_BODY_REGION_LABELS[entry.body_region] || entry.body_region));
  }
  if (entry.onset) {
    chips.push(esc(HEALTH_ONSET_LABELS[entry.onset] || entry.onset));
  }
  if (entry.severity) {
    chips.push(esc(HEALTH_SEVERITY_LABELS[entry.severity] || entry.severity));
  }
  if (chips.length === 0) return '';
  return `<div class="chat-chips">${chips.map((c) => `<span class="chat-chip">${c}</span>`).join('')}</div>`;
}

/** Short label for one history entry, used to populate the `related_status_id`
 * select below -- date + a truncated description so a coach can actually
 * tell entries apart, not just a bare id. */
function healthStatusOptionLabel(entry) {
  const desc = (entry.description || '').trim();
  const shortDesc = desc.length > 60 ? `${desc.slice(0, 57)}...` : desc;
  return `${formatFeedbackDate(entry.reported_at)} -- ${shortDesc}`;
}

// Severity ranking for findActiveHealthStatuses below -- mirrors
// backend/app/context.py's `_RESTRICTION_SEVERITY` exactly (kept in sync
// manually, same as this file's other JS-side duplicates of engine
// constants -- see e.g. CTL_COLD_START_DAYS's own comment in plan.js).
const HEALTH_RESTRICTION_SEVERITY = { no_training: 2, light_only: 1, none: 0 };

/** ALL entries with `resolved: false`, most-severe-restriction first (ties
 * broken by most-recent `reported_at`) -- mirrors backend/app/context.py's
 * `_active_health_statuses` exactly, including the same real bug fix: the
 * old version returned only the SINGLE most-recently-reported unresolved
 * entry, silently dropping an older (possibly more severe) still-open one
 * from view the moment a newer, unrelated one was logged. Nothing ever
 * auto-resolves an entry, so multiple can be genuinely active at once, and
 * hiding any of them behind another is exactly the kind of silent loss
 * this whole feature exists to prevent. */
function findActiveHealthStatuses(entries) {
  const unresolved = (entries || []).filter((e) => !e.resolved);
  return unresolved.slice().sort((a, b) => {
    const severityDiff = (HEALTH_RESTRICTION_SEVERITY[b.restriction] ?? 0)
      - (HEALTH_RESTRICTION_SEVERITY[a.restriction] ?? 0);
    if (severityDiff !== 0) return severityDiff;
    return new Date(b.reported_at) - new Date(a.reported_at);
  });
}

function renderOneActiveHealthStatus(active, resolveAction, label) {
  const resolving = resolveAction.status === 'submitting' && resolveAction.id === active.id;
  const resolveError = resolveAction.status === 'error' && resolveAction.id === active.id
    ? `<div class="conn-result fail">${esc(resolveAction.error)}</div>` : '';
  return `
    <div class="health-status-active">
      ${label ? `<h3>${esc(label)}</h3>` : ''}
      <span class="hs-restriction">${esc(HEALTH_RESTRICTION_LABELS[active.restriction] || active.restriction)}</span>
      ${renderHealthStatusExtraChips(active)}
      <p>${esc(active.description)}</p>
      <p class="hs-meta">Reported ${esc(formatFeedbackDate(active.reported_at))} by ${esc(active.reported_by)}
        &middot; ${esc(HEALTH_SOURCE_LABELS[active.source] || active.source)}
        ${active.expected_review_date ? ` &middot; review by ${esc(active.expected_review_date)}` : ''}</p>
      <div class="settings-actions">
        <button type="button" class="btn" data-a="roster:health-status-resolve" data-id="${esc(active.id)}" ${resolving ? 'disabled' : ''}>${resolving ? 'Marking resolved…' : 'Mark resolved'}</button>
      </div>
      ${resolveError}
    </div>`;
}

/** Renders EVERY currently-active status, not just the newest -- see
 * `findActiveHealthStatuses`'s own doc comment for the bug this fixes.
 * Zero, one, and multiple-active are three genuinely different states:
 * zero renders the explicit "nothing on file" (never silence, never an
 * all-clear); one renders a single unlabeled box exactly as before; two or
 * more renders each in its own numbered box so none is visually
 * subordinate to (or hidden behind) another. */
function renderHealthStatusActiveBox(activeList, resolveAction) {
  if (!activeList || activeList.length === 0) {
    return '<p class="health-status-empty">No active health status on file. This means nothing has '
      + "been recorded either way -- it is NOT a confirmation she's fine, just an absence of data.</p>";
  }
  if (activeList.length === 1) {
    return renderOneActiveHealthStatus(activeList[0], resolveAction, 'Active health status');
  }
  return activeList.map((active, i) => renderOneActiveHealthStatus(
    active, resolveAction, `Active health status (${i + 1} of ${activeList.length})`,
  )).join('');
}

function renderHealthStatusForm(form, submit, history) {
  const submitting = submit.status === 'submitting';
  const submitError = submit.status === 'error'
    ? `<div class="conn-result fail">${esc(submit.error)}</div>` : '';
  // related_status_id is deliberately populated from the FULL history list
  // (not just the active ones) -- a coach linking a recurrence needs to
  // pick the earlier entry regardless of whether it's since been resolved.
  // This select is the RIGHT place for related_status_id to actually get
  // set in practice: a human coach reviewing full history can consciously
  // link two entries far more reliably than the AI inferring it from a
  // chat snippet (see models.py's HealthStatus docstring).
  const relatedOptions = (history || [])
    .slice()
    .sort((a, b) => new Date(b.reported_at) - new Date(a.reported_at))
    .map((entry) => `
      <option value="${esc(entry.id)}" ${form.related_status_id === entry.id ? 'selected' : ''}>${esc(healthStatusOptionLabel(entry))}</option>`)
    .join('');
  return `
    <div class="panel">
      <h3>Log a health status</h3>
      <label class="field">
        <span>Description</span>
        <textarea rows="3" data-form="roster-health-status" data-field="description" placeholder="What did the athlete or a practitioner say?">${esc(form.description || '')}</textarea>
      </label>
      <label class="field">
        <span>Restriction</span>
        <select data-form="roster-health-status" data-field="restriction">
          ${Object.entries(HEALTH_RESTRICTION_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.restriction === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Source</span>
        <select data-form="roster-health-status" data-field="source">
          ${Object.entries(HEALTH_SOURCE_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.source === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Expected review date (optional)</span>
        <input type="date" data-form="roster-health-status" data-field="expected_review_date" value="${esc(form.expected_review_date || '')}">
      </label>
      <label class="field">
        <span>Body region (optional)</span>
        <select data-form="roster-health-status" data-field="body_region">
          <option value="" ${!form.body_region ? 'selected' : ''}>Not specified</option>
          ${Object.entries(HEALTH_BODY_REGION_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.body_region === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Onset (optional)</span>
        <select data-form="roster-health-status" data-field="onset">
          <option value="" ${!form.onset ? 'selected' : ''}>Not specified</option>
          ${Object.entries(HEALTH_ONSET_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.onset === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Severity (optional)</span>
        <select data-form="roster-health-status" data-field="severity">
          <option value="" ${!form.severity ? 'selected' : ''}>Not specified</option>
          ${Object.entries(HEALTH_SEVERITY_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.severity === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Related to a previous entry (optional)</span>
        <select data-form="roster-health-status" data-field="related_status_id">
          <option value="" ${!form.related_status_id ? 'selected' : ''}>Not related to a previous entry</option>
          ${relatedOptions}
        </select>
      </label>
      <div class="settings-actions">
        <button type="button" class="btn" data-a="roster:health-status-submit" ${submitting ? 'disabled' : ''}>${submitting ? 'Logging…' : 'Log status'}</button>
      </div>
      ${submitError}
    </div>`;
}

function renderOwnResolveButton(entry, resolveAction) {
  if (!resolveAction || entry.resolved) return '';
  const resolving = resolveAction.status === 'submitting' && resolveAction.id === entry.id;
  const error = resolveAction.status === 'error' && resolveAction.id === entry.id
    ? `<div class="conn-result fail">${esc(resolveAction.error)}</div>` : '';
  return `
      <div class="settings-actions">
        <button type="button" class="btn-ghost" data-a="health-status:resolve" data-id="${esc(entry.id)}" ${resolving ? 'disabled' : ''}>${resolving ? 'Marking resolved…' : 'Mark resolved'}</button>
      </div>${error}`;
}

function renderHealthStatusHistoryEntry(entry, resolveAction) {
  return `
    <div class="health-status-history-entry">
      <div class="feedback-entry-head">
        <span class="chat-chip">${esc(HEALTH_RESTRICTION_LABELS[entry.restriction] || entry.restriction)}</span>
        ${entry.resolved ? '<span class="chat-chip">Resolved</span>' : '<span class="chat-chip chip-skipped">Active</span>'}
        <span class="feedback-entry-date mono">${esc(formatFeedbackDate(entry.reported_at))}</span>
      </div>
      ${renderHealthStatusExtraChips(entry)}
      <p class="feedback-entry-body">${esc(entry.description)}</p>
      <p class="hs-meta">${esc(entry.reported_by)} &middot; ${esc(HEALTH_SOURCE_LABELS[entry.source] || entry.source)}</p>${renderOwnResolveButton(entry, resolveAction)}
    </div>`;
}

// --- Athlete self-service health-status logging (Fix 2, web/coach-health-
// nav-and-athlete-self-log) ---------------------------------------------
// Before this build, the ONLY ways to create a HealthStatus row were a
// coach typing directly into the roster's own form (renderHealthStatusForm
// above) or the AI chat tool calling record_health_status -- there was no
// direct athlete-facing UI path at all. This gives the athlete a third
// action alongside "Sync from watch"/"Log manually or upload a file" in
// the Dashboard tab's own actions area (renderDashboardTab below), posting
// to the new self-scoped POST /api/health-status route
// (backend/app/routes/health_status.py) rather than the coach-scoped one.

/** Read-only "your recent entries" list -- rendered inside the log
 * section below, using the already-fetched GET /api/health-status data
 * (main.js's state.healthStatus) so opening the form isn't a log-only dead
 * end with zero visibility into what's already on file. No active-status callout here (unlike the
 * coach roster's renderHealthStatusActiveBox); each unresolved entry just carries a "Mark resolved"
 * button (data-a="health-status:resolve"), so she can close out a stale one herself. */
function renderHealthStatusOwnHistory(history, resolveAction) {
  if (history.status === 'error') {
    return `<p class="sub">Couldn't load your health status history: ${esc(history.error)}</p>`;
  }
  if (history.status === 'loading' && history.data.length === 0) {
    return '<p class="sub">Loading&hellip;</p>';
  }
  if (history.data.length === 0) {
    return '<p class="sub">No health status entries logged yet.</p>';
  }
  return `
    <div class="detail-section">
      <h4>Your recent entries</h4>
      ${history.data.map((entry) => renderHealthStatusHistoryEntry(entry, resolveAction)).join('')}
    </div>`;
}

/** The athlete's own "Log health condition" action -- same collapsed-by-
 * default disclosure mechanic as renderManualLogSection just above it in
 * renderDashboardTab's actions (state.healthStatusFormOpen mirrors
 * state.logManualOpen exactly): a toggle button, collapsed by default so
 * this isn't something permanently visible taking up space, expanding to
 * the form plus the read-only history list. Fields mirror the coach
 * roster's renderHealthStatusForm (same enums/labels), minus
 * related_status_id -- linking a recurrence to a specific earlier entry is
 * a coach-reviewing-full-history judgment call, not something this
 * simpler self-service form needs to support. Posts through
 * data-form="health-status"/data-a="health-status:*", distinct from the
 * roster's "roster-health-status"/"roster:health-status-*" so main.js's
 * onAppInput/onAppClick dispatch never conflates the two independent
 * forms. */
function renderHealthStatusLogSection({
  form, submit, open, history, resolveAction,
}) {
  const toggleLabel = open ? 'Hide health condition log' : 'Log health condition';
  const toggleButton = `
    <div class="panel settings-panel">
      <button type="button" class="btn-ghost" data-a="health-status:toggle" style="width:100%;" aria-expanded="${open ? 'true' : 'false'}">${toggleLabel}</button>
    </div>`;
  if (!open) return toggleButton;

  const submitting = submit.status === 'submitting';
  const submitError = submit.status === 'error'
    ? `<div class="conn-result fail">${esc(submit.error)}</div>` : '';

  return `
    ${toggleButton}
    <div class="panel settings-panel">
      <label class="field">
        <span>Description</span>
        <textarea rows="3" data-form="health-status" data-field="description" placeholder="What's going on?">${esc(form.description || '')}</textarea>
      </label>
      <label class="field">
        <span>Restriction</span>
        <select data-form="health-status" data-field="restriction">
          ${Object.entries(HEALTH_RESTRICTION_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.restriction === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Source</span>
        <select data-form="health-status" data-field="source">
          ${Object.entries(HEALTH_SOURCE_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.source === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Expected review date (optional)</span>
        <input type="date" data-form="health-status" data-field="expected_review_date" value="${esc(form.expected_review_date || '')}">
      </label>
      <label class="field">
        <span>Body region (optional)</span>
        <select data-form="health-status" data-field="body_region">
          <option value="" ${!form.body_region ? 'selected' : ''}>Not specified</option>
          ${Object.entries(HEALTH_BODY_REGION_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.body_region === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Onset (optional)</span>
        <select data-form="health-status" data-field="onset">
          <option value="" ${!form.onset ? 'selected' : ''}>Not specified</option>
          ${Object.entries(HEALTH_ONSET_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.onset === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <label class="field">
        <span>Severity (optional)</span>
        <select data-form="health-status" data-field="severity">
          <option value="" ${!form.severity ? 'selected' : ''}>Not specified</option>
          ${Object.entries(HEALTH_SEVERITY_LABELS).map(([value, label]) => `
            <option value="${esc(value)}" ${form.severity === value ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select>
      </label>
      <div class="settings-actions">
        <button type="button" class="btn" data-a="health-status:submit" ${submitting ? 'disabled' : ''}>${submitting ? 'Logging…' : 'Log status'}</button>
      </div>
      ${submitError}
    </div>
    ${renderHealthStatusOwnHistory(history, resolveAction)}`;
}

/** The coach roster's health-status section: the active status (loud, see
 * `.health-status-active` above), a form for the coach to log a new one
 * directly (no AI chat required), and the full history below it -- nothing
 * is ever silently lost, per this log's own "never delete" rail. Rendered
 * only on the roster's own 'health' sub-tab (`renderRosterTab`'s call
 * site) -- it used to render unconditionally above the sub-tab bar on
 * every sub-tab, which a real reported bug called out as dominating the
 * dashboard/workouts view regardless of which was active; see
 * ROSTER_SUB_TABS' own doc comment for the fix. */
function renderRosterHealthStatusSection({
  healthStatus, form, submit, resolveAction,
}) {
  if (healthStatus.status === 'error') {
    return `<section class="hist-section"><div class="s-head"><h2>Health status</h2></div>
      <div class="hist-error">Couldn't load health status: ${esc(healthStatus.error)}</div></section>`;
  }
  if (healthStatus.status === 'loading' && healthStatus.data.length === 0) {
    return '<section class="hist-section"><div class="s-head"><h2>Health status</h2></div><p class="sub">Loading&hellip;</p></section>';
  }
  const active = findActiveHealthStatuses(healthStatus.data);
  const history = healthStatus.data;
  return `
    <section class="hist-section">
      <div class="s-head"><h2>Health status</h2></div>
      ${renderHealthStatusActiveBox(active, resolveAction)}
      ${renderHealthStatusForm(form, submit, history)}
      ${history.length > 0 ? `
      <div class="detail-section">
        <h4>History</h4>
        ${history.map(renderHealthStatusHistoryEntry).join('')}
      </div>` : ''}
    </section>`;
}

function rosterShell(body) {
  return `
    <div class="wrap settings-wrap">
      <header class="mast">
        <div>
          <span class="mark">swim-coach · my athletes</span>
          <h1>My Athletes</h1>
          <p class="sub">Athletes who've granted you coach access.</p>
        </div>
      </header>
      ${body}
    </div>`;
}

// --- Roster sub-tabs (Build 2: Conversations / Workouts + Dashboard /
// Training Plan) ------------------------------------------------------------
// The coach's "acting as athlete" view used to be one flat list (workouts +
// feedback). Build 2 splits it into three sub-tabs, nested inside the
// already-a-tab roster view -- same "which one is active" string-state
// convention the app's own top-level tab bar uses (main.js's state.tab /
// this file's TABS / renderTabBar), just scoped to state.roster.subTab
// instead of state.tab, since no existing multi-SECTION (as opposed to
// multi-tab) convention in this app fits mutually-exclusive navigation (the
// allWeeksOpen/glossaryOpen booleans are independent collapsible <details>,
// not a one-of-three switch).
// Exported (real review finding fixed before merge): main.js's click
// dispatch (setSelectRosterSubTab's validity check) used to keep its OWN
// independently-maintained copy of this array's id list -- exactly the
// kind of duplication that caused this PR's own bug (a missing 'health'
// entry there making the new tab's button a silent no-op even after this
// file's own render logic was fixed). One source of truth now; main.js
// derives its flat id list from THIS array instead of hand-copying it.
export const ROSTER_SUB_TABS = [
  { id: 'conversations', label: 'Conversations' },
  { id: 'dashboard', label: 'Workouts + Dashboard' },
  { id: 'plan', label: 'Training Plan' },
  // Fourth sub-tab (web/coach-health-nav-and-athlete-self-log): the
  // health-status section used to render unconditionally, ABOVE this bar,
  // on every one of the three sub-tabs above -- dominating the dashboard
  // and every other view regardless of which was active (a real reported
  // bug). Giving it its own sub-tab instead means it's visible exactly
  // when the coach actually wants it, same as the other three. See
  // renderRosterTab's call site for the matching conditional-render change.
  { id: 'health', label: 'Health' },
];

function renderRosterSubTabBar(activeSubTab, conversationsUnread = 0) {
  return `
    <nav class="subtab-bar" aria-label="Athlete view">
      ${ROSTER_SUB_TABS.map((t) => `
        <button type="button" class="subtab-btn${t.id === activeSubTab ? ' active' : ''}" data-a="roster:subtab:${t.id}" aria-current="${t.id === activeSubTab ? 'page' : 'false'}">${esc(t.label)}${t.id === 'conversations' ? renderUnreadBadge(conversationsUnread) : ''}</button>`).join('')}
    </nav>`;
}

/** The roster's Conversations sub-tab (IDEA 016 Part 2): the coach's view of the athlete<->coach
 * thread -- replaces the old "coming soon" placeholder. `conversation` is a conversation.js
 * slice (`state.roster.conversation`). */
function renderRosterConversationsBody({ conversation, online }) {
  return `
    <section class="hist-section">
      <div class="s-head"><h2>Conversations</h2></div>
      ${renderConversationThread({
        thread: conversation, viewerRole: 'coach', online,
        inputId: 'roster-conversation-input', sendAction: 'roster:conversation:send',
        muteAction: 'roster:conversation:mute-toggle', draftForm: 'roster-conversation',
        messagesId: 'roster-conversation-messages',
      })}
    </section>`;
}

/** The roster's Training Plan sub-tab: the same weeks/macro rendering logic
 * `renderApp` uses for the athlete's own Plan tab (`renderWeeksSection` +
 * `renderMacroSection`), fed by the new `GET /api/coach/athletes/<slug>/plan`
 * endpoint's data (main.js's `state.roster.plan`) instead. Deliberately NOT
 * the load chart -- that stays in the Workouts + Dashboard sub-tab via
 * `renderTrainingDashboardBody`, same "chart lives with the feed, not the
 * plan" split Build 1 already established for the athlete's own tabs.
 *
 * Session-detail drill-down IS supported (fixing the reported "can't open
 * workouts to see the detail" bug): `detailId` is main.js's
 * `state.roster.sessionDetailId` -- its own slice, separate from the
 * athlete's own `state.planSessionDetailId`/`state.sessionPush`, so a coach
 * can have their own Plan tab's session open at the same time as a coached
 * athlete's. `renderWeeksSection` handles the list<->detail branch exactly
 * as it does for the athlete's own Plan tab; the only difference is the
 * trailing `false` passed for `showGarminActions`. That suppresses just the
 * two Garmin push/download sections of `renderPlanSessionDetail` -- they act
 * on the SIGNED-IN coach's OWN athlete slug (`athleteSlug()`), not the
 * coached athlete's, and `backend/app/routes/garmin.py` has no
 * `resolve_coach_athlete` support at all, so wiring them here would either
 * silently act on the wrong athlete's data or 403/404. Everything else in
 * the detail view -- structure, targets, zone breakdown, training rationale,
 * purpose -- renders identically to what the athlete sees, per `sessionPush`
 * being irrelevant here (always `null`: there is no coach-side push action
 * to have a result). `allWeeksOpen` is deliberately the SAME app-level flag
 * the athlete's own Plan tab uses (not a separate `state.roster.allWeeksOpen`)
 * -- a shared, low-stakes accordion-open cosmetic, same "acceptable
 * tradeoff" precedent `allWeeksOpen`'s own doc comment (main.js) already
 * establishes for page-level `<details>` state.
 *
 * `askCoach` (coach-mode Q&A build): threaded straight through to
 * `renderWeeksSection`/`renderPlanSessionDetail` -- the roster's own call
 * site (`renderRosterTab`) always passes `form: null` (read-only: coach
 * replies stay in the roster's own Feedback section reply UI, not
 * duplicated here). */
/** The roster Plan sub-tab's "Ask the AI coach" panel (coach-ai-planning build, Andrew's
 * decision 2 -- this chat lives here, NOT the Conversations sub-tab, which is reserved for a
 * future coach<->athlete chat). Reuses the exact same chat-bubble/empty-state markup as the
 * athlete's own Coach tab (`renderChatMessage`) so the two look and behave identically; its own
 * `roster:chat:*` action/id namespace keeps it fully independent of the athlete's own Coach-tab
 * chat state, since (acting-as-athlete mode) both could theoretically be open in the same
 * browser session at once. No expert-mode toggle -- the backend forces `expert_mode` regardless
 * (routes/coach.py's `coach_chat`): the asker here is always the coach, never the athlete. */
function renderRosterAskCoachPanel({ messages, sending, online, athleteSlug }) {
  return `
    <section class="ask-ai-coach">
      <div class="s-head"><h2>Ask the AI coach</h2><span class="note">plans and confirms on this athlete's behalf</span></div>
      ${!online ? '<div class="chat-banner">Offline -- Ask the AI coach needs a connection.</div>' : ''}
      ${messages.length === 0
        ? '<div class="chat-empty"><p>Ask the AI coach to draft or revise this athlete&rsquo;s macro plan or an upcoming week.</p></div>'
        : `<div class="chat-messages" id="roster-chat-messages">${messages.map(renderChatMessage).join('')}</div>`}
      <div class="chat-composer">
        <textarea id="roster-chat-input" class="chat-input" data-draft-key="roster-chat-input:${esc(athleteSlug)}" placeholder="Ask the AI coach…" rows="2" ${sending || !online ? 'disabled' : ''}>${esc(getDraft(`roster-chat-input:${athleteSlug}`))}</textarea>
        <div class="chat-composer-row">
          <button type="button" class="btn-ghost" data-a="roster:chat:clear" ${messages.length === 0 ? 'disabled' : ''}>New conversation</button>
          <button type="button" class="btn" data-a="roster:chat:send" ${sending || !online ? 'disabled' : ''}>${sending ? 'Sending…' : 'Send'}</button>
        </div>
      </div>
    </section>`;
}

export function renderRosterTrainingPlanBody({
  plan, online, allWeeksOpen, detailId, askCoach, chat, chatSending, athleteSlug = '',
}) {
  const chatPanel = renderRosterAskCoachPanel({ messages: chat?.messages || [], sending: !!chatSending, online, athleteSlug });
  const status = plan?.status;
  if (status === 'error') {
    return `${chatPanel}<div class="hist-error">Couldn't load the training plan: ${esc(plan.error)}</div>`;
  }
  if (status === 'loading' && !plan?.data) {
    return `${chatPanel}<p class="sub">Loading plan&hellip;</p>`;
  }
  if (!plan?.data) {
    const notice = !online ? 'This needs a connection -- reconnect to load it.' : 'Nothing planned yet.';
    return `${chatPanel}<p class="sub">${esc(notice)}</p>`;
  }
  const { events, macro, weeks } = plan.data;
  const event = macroTargetEvent(macro, events);
  return `
    ${chatPanel}
    ${renderWeeksSection(weeks, detailId, null, allWeeksOpen, false, askCoach, plan.data.athlete?.ftp_watts ?? null)}
    ${renderMacroSection(macro, event, weeks, events)}
    ${renderMacroPlanDetail(macro)}`;
}

export function renderRosterTab({
  athletes, actingAsAthlete, workouts, feedback, replyDrafts, replySubmit, workoutDetailId,
  backendConfigured, online, load, feedExpanded, plan, subTab, allWeeksOpen, sessionDetailId,
  // B3 (coach-mode Q&A build): count of `feedback` entries newer than this
  // device's coach "last seen" timestamp (main.js's src/unread.js) -- 0/
  // absent renders no badge at all (see renderUnreadBadge).
  feedbackUnread = 0,
  // IDEA 016 Part 2: the coach's thread with the acted-as athlete (a conversation.js slice) and
  // its unread count (the athlete's messages newer than this device's last-seen for the thread).
  conversation = createThreadState(), conversationsUnread = 0,
  // Two-panel load chart (web/two-panel-load-chart): `loadWindowDays` is the
  // SAME app-level `state.loadWindowDays` the athlete's own Dashboard tab
  // uses (not a separate `state.roster.loadWindowDays`) -- a shared,
  // low-stakes chart-window preference, same "acceptable tradeoff"
  // precedent `allWeeksOpen` already establishes for page-level state
  // shared between the athlete's own tabs and this roster view.
  // `loadNarrativeExpanded` is the roster's OWN slice
  // (`state.roster.narrativeExpanded`), matching `feedExpanded` just above
  // it -- the coach roster and the athlete's own dashboard are two
  // independent feeds/narratives, so this one stays per-surface.
  loadWindowDays,
  loadNarrativeExpanded,
  // Durable health-status record (backend/health-status-record build): the
  // athlete's health-status log, the coach's in-progress "log a new one"
  // form draft, and the two independent submit statuses (logging a new
  // entry / marking the active one resolved). Defaulted so every existing
  // call site (and every existing test) that predates this build keeps
  // rendering an honest "nothing loaded yet" state rather than crashing on
  // an undefined prop.
  healthStatus = { status: 'idle', data: [], error: null },
  healthStatusForm = {
    description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
    body_region: '', onset: '', severity: '', related_status_id: '',
  },
  healthStatusSubmit = { status: 'idle', error: null },
  healthStatusResolve = { status: 'idle', error: null, id: null },
  // IDEA 016: the coach's own "sending a workout-thread comment" status
  // (`state.roster.workoutChatSubmit`) -- defaulted the same "predates this
  // build, render idle rather than crash" way as the health-status slices
  // just above.
  workoutChatSubmit = { status: 'idle', error: null },
  // coach-ai-planning build: the roster Plan sub-tab's "Ask the AI coach" chat session
  // (`state.roster.chat`, main.js's own `createChatSession()`/`loadChatSession` reuse) and
  // whether a turn is currently streaming -- same defaulting convention as the health-status/
  // workoutChatSubmit slices above, for any test/call site that predates this build.
  chat = { messages: [], expertMode: false },
  chatSending = false,
}) {
  if (!backendConfigured) {
    return rosterShell(renderBackendNeededNotice(
      'My Athletes needs you to sign in and set a backend URL and token in Settings.',
    ));
  }

  if (actingAsAthlete) {
    const match = (athletes.data || []).find((a) => a.slug === actingAsAthlete);
    const name = match?.name || actingAsAthlete;

    // Full completed+missed parity (Build 2, upgraded from Build 1's
    // deliberately completed-only scope): the new coach-plan endpoint means
    // `plan?.data?.weeks` now exists to derive skips from, same
    // `buildHistoryFeed` the athlete's own dashboard uses (main.js's
    // history.js import) -- before that endpoint existed there was nothing
    // to derive a skip from on the coach side at all. `renderCoachWorkoutRow`
    // (planned-vs-actual quality line, no embedded chat) still stands in for
    // the athlete-side completed-row treatment.
    const feed = buildHistoryFeed({
      weeks: plan?.data?.weeks || [],
      workouts: workouts.data || [],
      now: new Date(),
    });
    // Coach-mode Q&A build: read-only (`form: null`) -- coach replies stay
    // centralized in `renderCoachFeedbackSection`'s own reply UI below, not
    // duplicated inside the shared Ask-the-coach component. Shared verbatim
    // between the workout-detail view (via `renderTrainingDashboardBody`)
    // and the Training Plan sub-tab's session-detail view (via
    // `renderRosterTrainingPlanBody`) below -- both filter this same raw
    // list down to their own one workout/session.
    const askCoach = { feedback: feedback.data, form: null };

    const dashboardBody = renderTrainingDashboardBody({
      load,
      feed,
      status: workouts.status,
      error: workouts.error,
      online,
      detailId: workoutDetailId,
      workoutChat: null,
      actions: null,
      feedExpanded,
      renderCompletedRow: renderCoachWorkoutRow,
      backAction: 'roster:close-workout',
      chat: false,
      emptyMessage: 'Nothing logged or missed yet.',
      coachChatSubmitting: workoutChatSubmit.status === 'submitting',
      loadWindowDays,
      loadNarrativeExpanded,
      // showWellnessInline left at its `true` default -- see
      // renderTrainingDashboardBody's own doc comment.
    });

    // Read-only workout detail (no embedded chat -- that's an athlete-only
    // AI feature). When workoutDetailId matches a loaded workout,
    // `dashboardBody` above is ALREADY just the back button + detail (see
    // renderTrainingDashboardBody's own detailId branch) -- rendered alone,
    // with none of the "Coaching <name>"/Back-to-My-Athletes/sub-tab bar
    // chrome below, same "focused detail view" convention the original
    // History tab used, regardless of which sub-tab was active when it was
    // opened (a workout row only ever renders from the Workouts + Dashboard
    // sub-tab, so this is unambiguous). Falls through to the normal sub-tab
    // view if the id no longer matches anything already loaded (e.g. a stale
    // id after a refresh), same "just show the list" fallback as before.
    const detailWorkout = workoutDetailId
      ? feed.find((i) => i.kind === 'completed' && i.workout.id === workoutDetailId)
      : null;
    if (detailWorkout) {
      return rosterShell(dashboardBody);
    }

    const activeSubTab = subTab || 'dashboard';
    const subTabBody = (() => {
      if (activeSubTab === 'conversations') return renderRosterConversationsBody({ conversation, online });
      if (activeSubTab === 'plan') return renderRosterTrainingPlanBody({
        plan, online, allWeeksOpen, detailId: sessionDetailId, askCoach, chat, chatSending, athleteSlug: actingAsAthlete,
      });
      // Fourth sub-tab (web/coach-health-nav-and-athlete-self-log, fixing
      // the reported "injury form dominates the dashboard and workouts and
      // is placed above the navigation" bug): the health-status section
      // used to render unconditionally above renderRosterSubTabBar, on
      // every sub-tab regardless of which was active. Now it renders ONLY
      // here, same conditional-render shape as 'conversations'/'plan'
      // above.
      if (activeSubTab === 'health') return renderRosterHealthStatusSection({
        healthStatus, form: healthStatusForm, submit: healthStatusSubmit, resolveAction: healthStatusResolve,
      });
      return `
        ${!online ? '<div class="chat-banner">Offline -- some data may be out of date.</div>' : ''}
        ${dashboardBody}
        <section class="hist-section">
          <div class="s-head"><h2>Feedback${renderUnreadBadge(feedbackUnread)}</h2></div>
          ${renderCoachFeedbackSection(feedback, replyDrafts, replySubmit)}
        </section>`;
    })();

    return rosterShell(`
      <div class="s-head"><button type="button" class="btn-ghost" data-a="roster:back">&larr; Back to My Athletes</button></div>
      <p class="sub">Coaching <b>${esc(name)}</b> (${esc(actingAsAthlete)}).</p>
      ${renderRosterSubTabBar(activeSubTab, conversationsUnread)}
      ${subTabBody}`);
  }

  return rosterShell(`
    ${!online ? '<div class="chat-banner">Offline -- your athlete list may be out of date.</div>' : ''}
    <section class="hist-section">
      ${renderCoachedAthletesList(athletes)}
    </section>`);
}

// --- Onboarding form (Slice 3 of self-service in-app onboarding) -----------
// Full-screen, rendered instead of the tab bar + tab content entirely (see
// main.js's render()) while state.onboarding.active is true -- there's
// nothing else useful to navigate to yet (no athlete, no plan, no profile).
// Reuses the exact panel/field/pool-days markup and CSS classes the
// Settings tab's profile-edit form and the Log/Check-in tabs already use, so
// this looks and behaves like the rest of the app rather than a bespoke
// wizard screen. Every field maps 1:1 to backend/app/routes/onboard.py's
// OnboardRequest via src/onboarding.js's onboardPayloadFromForm -- see that
// module's doc comment for the exact mapping and which fields are optional.

const CSS_MODE_OPTIONS = [
  { value: 'pace', label: 'I know my CSS pace' },
  { value: 'test', label: 'Time me (400m + 200m test)' },
];

const EVENT_FORMAT_OPTIONS = [
  { value: 'single_day', label: 'Single day' },
  { value: 'multi_day_stage', label: 'Multi-day / staged' },
];

function panelHeading(text) {
  return `<h3 style="margin:0 0 12px;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-faint);">${esc(text)}</h3>`;
}

export function renderOnboardingForm({ form, submitting, error }) {
  const cssModeIsTest = form.cssMode === 'test';

  return `
    <div class="wrap settings-wrap">
      <header class="mast">
        <div>
          <span class="mark">swim-coach · welcome</span>
          <h1>Let's set up your plan</h1>
          <p class="sub">A few hard-data questions, then your coach builds your first week.</p>
        </div>
      </header>

      <div class="panel settings-panel">
        ${panelHeading('About you')}
        <label class="field">
          <span>Name</span>
          <input type="text" required data-form="onboard" data-field="name" value="${esc(form.name)}">
        </label>
        <label class="field">
          <span>Date of birth (optional)</span>
          <input type="date" data-form="onboard" data-field="dob" value="${esc(form.dob)}">
        </label>
        <label class="field">
          <span>Sex (optional)</span>
          <select data-form="onboard" data-field="sex">
            ${SEX_OPTIONS.map((opt) => `<option value="${opt.value}"${form.sex === opt.value ? ' selected' : ''}>${esc(opt.label)}</option>`).join('')}
          </select>
        </label>
        <label class="field">
          <span>Height (optional)</span>
          <div style="display:flex;gap:8px;">
            <input type="number" min="0" step="1" inputmode="numeric" placeholder="ft" style="width:5em;" data-form="onboard" data-field="heightFeet" value="${esc(form.heightFeet)}">
            <input type="number" min="0" max="11" step="1" inputmode="numeric" placeholder="in" style="width:5em;" data-form="onboard" data-field="heightInches" value="${esc(form.heightInches)}">
          </div>
        </label>
        <label class="field">
          <span>Weight in lb (optional)</span>
          <input type="number" min="0" step="0.1" inputmode="decimal" data-form="onboard" data-field="weightLb" value="${esc(form.weightLb)}">
        </label>
      </div>

      <div class="panel settings-panel">
        ${panelHeading('Your swim fitness')}
        <label class="field">
          <span>How should we get your CSS pace?</span>
          <select data-form="onboard" data-field="cssMode">
            ${CSS_MODE_OPTIONS.map((opt) => `<option value="${opt.value}"${form.cssMode === opt.value ? ' selected' : ''}>${esc(opt.label)}</option>`).join('')}
          </select>
        </label>
        ${cssModeIsTest ? `
        <label class="field">
          <span>400m time trial (mm:ss)</span>
          <input type="text" placeholder="7:20" required data-form="onboard" data-field="test400" value="${esc(form.test400)}">
        </label>
        <label class="field">
          <span>200m time trial (mm:ss)</span>
          <input type="text" placeholder="3:20" required data-form="onboard" data-field="test200" value="${esc(form.test200)}">
        </label>` : `
        <label class="field">
          <span>CSS pace (per 100m, mm:ss)</span>
          <input type="text" placeholder="1:40" required data-form="onboard" data-field="cssPace" value="${esc(form.cssPace)}">
        </label>`}
      </div>

      <div class="panel settings-panel">
        ${panelHeading('Pool schedule')}
        <label class="field">
          <span>Which days do you swim with your pool coach? (optional)</span>
          <div class="pool-days">
            ${POOL_DAY_LABELS.map((day) => `
              <label class="pool-day">
                <input type="checkbox" data-form="onboard" data-field="pool_days" data-day="${day.value}" ${form.poolDays?.[day.value] ? 'checked' : ''}>
                <span>${day.label}</span>
              </label>`).join('')}
          </div>
        </label>
      </div>

      <div class="panel settings-panel">
        ${panelHeading('Target event')}
        <label class="field">
          <span>Event name</span>
          <input type="text" required data-form="onboard" data-field="eventName" value="${esc(form.eventName)}">
        </label>
        <label class="field">
          <span>Event date</span>
          <input type="date" required data-form="onboard" data-field="eventDate" value="${esc(form.eventDate)}">
        </label>
        <label class="field">
          <span>Distance (m)</span>
          <input type="number" min="1" step="1" inputmode="numeric" required data-form="onboard" data-field="eventDistanceM" value="${esc(form.eventDistanceM)}">
        </label>
        <label class="field">
          <span>Format</span>
          <select data-form="onboard" data-field="eventFormat">
            ${EVENT_FORMAT_OPTIONS.map((opt) => `<option value="${opt.value}"${form.eventFormat === opt.value ? ' selected' : ''}>${esc(opt.label)}</option>`).join('')}
          </select>
        </label>
      </div>

      <div class="panel settings-panel">
        ${panelHeading('Training volume')}
        <label class="field">
          <span>Current weekly volume, meters (optional)</span>
          <input type="number" min="0" step="100" inputmode="numeric" data-form="onboard" data-field="currentVolumeM" value="${esc(form.currentVolumeM)}">
        </label>
        <label class="field">
          <span>Peak weekly volume target, meters (optional)</span>
          <input type="number" min="0" step="100" inputmode="numeric" data-form="onboard" data-field="peakVolumeM" value="${esc(form.peakVolumeM)}">
        </label>
        <label class="field">
          <span>Plan start date (optional)</span>
          <input type="date" data-form="onboard" data-field="macroStart" value="${esc(form.macroStart)}">
        </label>
      </div>

      <div class="panel settings-panel">
        <details>
          <summary style="cursor:pointer;font-size:13px;font-weight:600;">Advanced</summary>
          <label class="field" style="margin-top:12px;">
            <span>Custom URL slug (optional)</span>
            <input type="text" data-form="onboard" data-field="slug" value="${esc(form.slug)}">
          </label>
        </details>
      </div>

      <div class="panel settings-panel">
        ${error ? `<div class="conn-result fail">${esc(error)}</div>` : ''}
        <div class="settings-actions">
          <button type="button" class="btn" data-a="onboard:submit" ${submitting ? 'disabled' : ''}>${submitting ? 'Setting up…' : 'Create my plan'}</button>
        </div>
        <div class="settings-actions" style="margin-top:8px;">
          <button type="button" class="btn-ghost" data-a="identity:signout">Not you? Sign out</button>
        </div>
      </div>
    </div>`;
}

// --- Settings tab ------------------------------------------------------------

// --- Coach access panel (Settings tab: "who can coach me") -----------------
// Athlete-self-access grants (POST/GET/PATCH /api/grants -- see
// backend/app/routes/grants.py), NOT the coach-side roster above.

function formatGrantDate(isoString) {
  if (!isoString) return null;
  const d = new Date(isoString);
  return Number.isNaN(d.getTime()) ? isoString : d.toLocaleDateString();
}

/** The `CoachGrant` response (engine/swim_coach/models.py) carries
 * `coach_athlete_id` -- a UUID foreign key -- not the coach's slug; this
 * route has no slug-resolving join today. Shown as a short id prefix
 * rather than a name until a future backend slice enriches the response --
 * still enough to tell rows apart and to revoke the right one. */
function renderGrantRow(grant) {
  const shortId = String(grant.coach_athlete_id || '').slice(0, 8);
  const granted = formatGrantDate(grant.granted_at);
  const revoked = grant.status === 'revoked';
  return `
    <div class="hist-row hist-row-skipped">
      <div class="hist-body">
        <div class="hist-title">
          <span>Coach ${esc(shortId)}</span>
          <span class="chat-chip${revoked ? ' chip-skipped' : ''}">${esc(grant.status)}</span>
        </div>
        ${granted ? `<div class="hist-meta mono">Granted ${esc(granted)}</div>` : ''}
      </div>
      ${!revoked ? `<button type="button" class="btn-ghost" data-a="grants:revoke" data-id="${esc(grant.id)}">Revoke</button>` : ''}
    </div>`;
}

function renderGrantsList(entries) {
  if (!entries || entries.length === 0) {
    return "<p class=\"sub\">You haven't granted anyone coach access yet.</p>";
  }
  return `<div class="hist-list">${entries.map(renderGrantRow).join('')}</div>`;
}

function renderGrantsPanel({ grants, form, submit }) {
  return `
    <div class="panel settings-panel">
      <h3 style="margin:0 0 12px;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-faint);">Coach access</h3>
      ${grants.status === 'loading' && grants.data.length === 0 ? '<p class="sub">Loading&hellip;</p>' : renderGrantsList(grants.data)}
      ${grants.status === 'error' ? `<div class="conn-result fail">Couldn't load your grants: ${esc(grants.error)}</div>` : ''}
      <label class="field" style="margin-top:14px;">
        <span>Grant a coach access (their athlete slug)</span>
        <input type="text" data-form="grants" data-field="coachSlug" placeholder="e.g. tim" value="${esc(form.coachSlug)}">
      </label>
      <div class="settings-actions">
        <button type="button" class="btn" data-a="grants:submit" ${submit.status === 'submitting' ? 'disabled' : ''}>${submit.status === 'submitting' ? 'Granting…' : 'Grant access'}</button>
      </div>
      ${submit.status === 'error' ? `<div class="conn-result fail">${esc(submit.error)}</div>` : ''}
    </div>`;
}

export function renderUpdateCheckPanel({ check = 'idle', online = true, registered = false, buildId = '' } = {}) {
  const heading = '<h3 style="margin:0 0 12px;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-faint);">App version</h3>';
  if (!registered) {
    return `
    <div class="panel settings-panel" data-update-check="unsupported">
      ${heading}
      <p class="field-hint" style="margin:0;">Updates aren't available here -- the app isn't installed as a PWA in this browser.</p>
    </div>`;
  }
  const busy = check === 'checking' || check === 'updating';
  const label = check === 'checking' ? 'Checking…' : 'Check for update';
  let message = '';
  if (!online) message = '<p class="field-hint" style="margin:10px 0 0;">Needs a connection.</p>';
  else if (check === 'updating') message = '<p class="field-hint" style="margin:10px 0 0;">New version found -- reloading…</p>';
  else if (check === 'error') message = '<div class="conn-result fail">Couldn\'t check for updates. Try again.</div>';
  else if (check === 'latest') {
    message = `<p class="field-hint" style="margin:10px 0 0;">You're on the latest version${buildId ? ` <span class="mono">(${esc(buildId)})</span>` : ''}.</p>`;
  }
  return `
    <div class="panel settings-panel" data-update-check="${esc(check)}">
      ${heading}
      <div class="settings-actions">
        <button type="button" class="btn" data-a="pwa:check" ${busy || !online ? 'disabled' : ''}>${label}</button>
        ${check === 'latest' ? '<button type="button" class="btn-ghost" data-a="pwa:reload-anyway">Reload anyway</button>' : ''}
      </div>
      ${message}
    </div>`;
}

export function renderSettingsTab({
  identity, identityError, backendConfigured, profileForm, profileLoad, profileSubmit,
  grants, grantsForm, grantsSubmit, updateCheck,
}) {
  return `
    <div class="wrap settings-wrap">
      <header class="mast">
        <div>
          <span class="mark">swim-coach · settings</span>
          <h1>Settings</h1>
          <p class="sub">Sign in with your Google account to load your plan.</p>
        </div>
      </header>
      <div class="panel settings-panel">
        <h3 style="margin:0 0 12px;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-faint);">Sign in</h3>
        ${identity ? `
        <p class="field-hint" style="margin:0 0 14px;">Signed in as <b>${esc(identity.name || identity.athlete)}</b> &rarr; athlete <b>${esc(identity.athlete)}</b> (role <b>${esc(identity.role)}</b>).</p>
        <div class="settings-actions">
          <button type="button" class="btn-ghost" data-a="identity:signout">Sign out</button>
        </div>` : `
        <p class="field-hint" style="margin:0 0 14px;">Sign in with Google to load your own plan. The backend verifies your Google account and mints a session for it -- there's no token to paste.</p>
        <div id="google-signin-btn"></div>
        ${identityError ? `<div class="conn-result fail">${esc(identityError)}</div>` : ''}`}
      </div>
      ${backendConfigured ? renderGrantsPanel({ grants, form: grantsForm, submit: grantsSubmit }) : ''}
      ${backendConfigured ? renderSportsThresholdsPanel({ form: profileForm, load: profileLoad }) : ''}
      ${backendConfigured ? renderProfilePanel({ form: profileForm, load: profileLoad, submit: profileSubmit }) : ''}
      ${updateCheck ? renderUpdateCheckPanel(updateCheck) : ''}
    </div>`;
}

// --- PWA update prompt -------------------------------------------------------
// Renders from state.pwaUpdate (see src/pwaUpdate.js's pure reducers/
// predicates, which main.js's thin `virtual:pwa-register` wiring feeds) --
// prepended to every render() regardless of the active tab, same convention
// as the always-present #offline-banner in index.html, except this one goes
// through the normal state->render pipeline (so it's unit-testable here)
// instead of a static DOM node toggled by class.

export function renderUpdateBanner({ needRefresh, needRefreshDismissed, offlineReady, offlineReadyDismissed } = {}) {
  const showReload = !!needRefresh && !needRefreshDismissed;
  if (showReload) {
    return `
      <div class="update-banner" role="status">
        <span>New version available.</span>
        <div class="update-banner-actions">
          <button type="button" class="btn" data-a="pwa:reload">Reload</button>
          <button type="button" class="update-banner-dismiss" data-a="pwa:dismiss-update" aria-label="Dismiss">&times;</button>
        </div>
      </div>`;
  }
  const showOfflineReady = !!offlineReady && !offlineReadyDismissed;
  if (showOfflineReady) {
    return `
      <div class="update-banner update-banner-subtle" role="status">
        <span>Ready to work offline.</span>
        <button type="button" class="update-banner-dismiss" data-a="pwa:dismiss-offline-ready" aria-label="Dismiss">&times;</button>
      </div>`;
  }
  return '';
}
