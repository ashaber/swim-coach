// Pure formatting/derivation helpers for rendering workout history (Slice 2:
// the Log tab's history section). Kept DOM-free so it's cheaply
// unit-testable without a jsdom environment -- see tests/unit/workouts.test.js.
// Mirrors plan.js's separation of pure logic from views.js's render functions.

import {
  formatDuration, formatPace, formatShortDate, parseIsoDate,
} from './plan.js';
import { SPORTS, sportHasDetail, sportDisciplines } from './sports.js';

/** How many most-recent workouts the Log tab's history section shows. */
export const HISTORY_DISPLAY_CAP = 20;

// Build I (2026-09-14): sportUsesPace/PACE_SPORTS used to live here as a
// one-off set, duplicating exactly the kind of scattered per-sport logic
// src/sports.js exists to prevent (see that file's own header comment --
// this is the plan.js dot-color drift happening again, caught before it
// shipped). Moved to sports.js's `usesPace` field; import it from there.
// `formatPower` stays here -- a generic number formatter, not a per-sport
// fact.

/** "195 W" -- rounds to the nearest whole watt. null for null/undefined
 * (never fabricates "0 W" for a sport/workout with no power data). */
export function formatPower(watts) {
  if (watts === null || watts === undefined) return null;
  return `${Math.round(watts)} W`;
}

const SOURCE_BADGES = {
  fit: 'fit',
  tcx: 'tcx',
  csv: 'csv',
  coach_text: 'coach',
};

// Pretty-print map for cross_train's sport_detail suffix (see
// parse_files._sport_detail on the engine side, e.g. "cycling/mountain"),
// keyed on the detail string's last segment (the sub_sport half) since
// that's the part that actually varies within a sport family. Anything not
// in this map falls back to the raw detail with underscores replaced by
// spaces, title-cased -- readable without needing every possible FIT
// sub_sport value enumerated here.
const SPORT_DETAIL_PRETTY = {
  mountain: 'MTB',
  road: 'Road ride',
  kayaking: 'Kayak',
  walking: 'Walk',
  cycling: 'Bike', // generic cycling, no useful sub-detail
};

function prettySportDetail(sportDetail) {
  const lastSegment = sportDetail.split('/').pop();
  if (SPORT_DETAIL_PRETTY[lastSegment]) return SPORT_DETAIL_PRETTY[lastSegment];
  return lastSegment
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

/** `sportDetail` is optional (undefined/null for every workout logged
 * before this feature, and always for swim_pool/swim_ow) -- when present
 * on a sport whose registry entry has `hasSportDetail` (cross_train, bike),
 * it's appended as "Cross-train · <pretty>" / "Bike · <pretty>" (e.g.
 * "Bike · MTB"). Every other sport, and a detail-eligible workout with no
 * detail, renders exactly as before. Base label comes from src/sports.js --
 * the one source of truth -- with the same raw-value fallback this
 * function always had for a genuinely unrecognized sport. */
export function sportLabel(sport, sportDetail) {
  const base = SPORTS[sport]?.label || sport;
  if (sportHasDetail(sport) && sportDetail) {
    return `${base} · ${prettySportDetail(sportDetail)}`;
  }
  return base;
}

/** The known discipline of a logged workout (or upload draft), as a `sportDisciplines` entry: the
 * athlete's choice, else the device's value. null when neither says. */
export function knownDiscipline(workout) {
  const value = workout.discipline_override || workout.discipline;
  return sportDisciplines(workout.sport).find((d) => d.value === value) || null;
}

/** Label for a logged workout: its discipline ("Classic ski"), the sport's first discipline when it
 * is unknown (wording only -- controls use `knownDiscipline`), or `sportLabel` for a sport without
 * disciplines. */
export function workoutLabel(workout) {
  const discipline = knownDiscipline(workout) || sportDisciplines(workout.sport)[0];
  return discipline?.label || sportLabel(workout.sport, workout.sport_detail);
}

/** Labels for the sports an athlete has declared: their disciplines ("Skate ski") where they named
 * any, else the sport. */
export function declaredSportLabels(sports, disciplines) {
  return sports.flatMap((sport) => {
    const named = sportDisciplines(sport).filter((d) => disciplines?.[sport]?.includes(d.value));
    return named.length > 0 ? named.map((d) => d.label) : [sportLabel(sport)];
  });
}

/** null for manual entries (no badge needed) -- a short label for anything
 * imported (.fit/.tcx/.csv or pasted pool-coach text). */
export function sourceBadge(source) {
  if (!source || source === 'manual') return null;
  return SOURCE_BADGES[source] || source;
}

/** "3200" -> "3.2 km" (one decimal place), "800" -> "800 m". Distinct from
 * plan.js's formatDistance (which always renders bare meters -- appropriate
 * for planned-session distances, which stay in the low thousands) since
 * logged history can span a single 400m recovery swim up to an 18km ultra
 * swim, where km reads far better once >= 1000m. */
export function formatWorkoutDistance(distanceM) {
  if (distanceM === null || distanceM === undefined) return null;
  if (distanceM >= 1000) {
    const km = Math.round(distanceM / 100) / 10;
    return `${km.toLocaleString('en-US', { maximumFractionDigits: 1 })} km`;
  }
  return `${Math.round(distanceM).toLocaleString('en-US')} m`;
}

/** Newest-first by ISO date string (works for both bare YYYY-MM-DD and full
 * timestamps, since ISO 8601 sorts lexicographically). Returns a new array. */
export function sortWorkoutsNewestFirst(workouts) {
  return [...workouts].sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
}

/** "+6.2% ⚠" / "-13.8%" -- the ⚠ only appears at/above +5% (the threshold
 * where cardiac drift starts to flag aerobic-decoupling concern; Coach
 * judgment, not sourced from a specific library citation). */
export function formatDrift(pct) {
  if (pct === null || pct === undefined) return null;
  const rounded = pct.toFixed(1);
  const signed = pct >= 0 ? `+${rounded}%` : `${rounded}%`;
  return `drift ${signed}${pct >= 5 ? ' ⚠' : ''}`;
}

const SPLIT_LABELS = { negative: 'negative split', even: 'even split', positive: 'positive split' };

/** "negative split (1:32 -> 1:28)" -- falls back to just the label text if
 * the half-paces aren't both present. */
export function formatSplit(analytics) {
  const splitLabel = analytics?.split_label;
  if (!splitLabel) return null;
  const labelText = SPLIT_LABELS[splitLabel] || splitLabel;
  const firstPace = formatPace(analytics.first_half_pace_s_per_100m);
  const secondPace = formatPace(analytics.second_half_pace_s_per_100m);
  if (firstPace && secondPace) return `${labelText} (${firstPace} → ${secondPace})`;
  return labelText;
}

/** "3 pauses · 12 min stopped" -- omitted entirely when there were no pauses. */
export function formatPauses(analytics) {
  const count = analytics?.pause_count;
  if (!count) return null;
  const totalMin = analytics.pause_total_min;
  const stoppedText = totalMin !== null && totalMin !== undefined ? ` · ${formatDuration(totalMin)} stopped` : '';
  return `${count} pause${count === 1 ? '' : 's'}${stoppedText}`;
}

/** "SWOLF 41.0->43.4 (+6.0%)" -- both quarter SWOLF values are required;
 * the degradation percentage is appended only when present. */
export function formatSwolf(analytics) {
  const first = analytics?.swolf_first_quarter;
  const last = analytics?.swolf_last_quarter;
  if (first === null || first === undefined || last === null || last === undefined) return null;
  const pct = analytics.swolf_degradation_pct;
  const pctText = pct !== null && pct !== undefined ? ` (${pct >= 0 ? '+' : ''}${pct.toFixed(1)}%)` : '';
  return `SWOLF ${first.toFixed(1)}→${last.toFixed(1)}${pctText}`;
}

/** "5 h moving of 5 h 20 min" -- only when moving and elapsed time actually
 * diverge by a meaningful margin (>= 1 min; otherwise it's noise, and
 * usually redundant with the pause summary above it anyway). */
export function formatMovingVsElapsed(analytics) {
  const moving = analytics?.moving_min;
  const elapsed = analytics?.elapsed_min;
  if (moving === null || moving === undefined || elapsed === null || elapsed === undefined) return null;
  if (Math.abs(elapsed - moving) < 1) return null;
  return `${formatDuration(moving)} moving of ${formatDuration(elapsed)}`;
}

/** Assembles the full compact analytics line for one workout, skipping any
 * null/absent sub-field cleanly. Returns null both when `analytics` itself
 * is absent and when it's present but every field on it is null (an older
 * manual workout, or a very short one with nothing worth summarizing). */
export function formatAnalyticsLine(analytics) {
  if (!analytics) return null;
  const parts = [
    formatDrift(analytics.cardiac_drift_pct),
    formatSplit(analytics),
    formatPauses(analytics),
    formatSwolf(analytics),
    formatMovingVsElapsed(analytics),
  ].filter(Boolean);
  return parts.length > 0 ? parts.join(' · ') : null;
}

// --- Workout detail view (Slice 2: tapping a history row) ------------------
// Pure formatters for the fields the compact history row/analytics line
// never surfaces: a pause's own start_offset_s/duration_s, a lap's own
// duration_s, and the lengths array reduced to a count-only summary (never
// a row-per-length table -- a long pool swim can have 70+ of them).

/** "0:12:34" -- always includes the hours component, even at zero, so a
 * pause's offset reads directly against the workout's own elapsed clock
 * (distinct from formatClock below, which omits a zero hours component). */
export function formatOffset(seconds) {
  if (seconds === null || seconds === undefined) return null;
  const total = Math.max(0, Math.round(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

/** "1:30", or "1:05:20" once the duration reaches an hour -- used for a
 * lap's or pause's own duration_s, where second-level precision matters
 * (unlike formatDuration's whole-minute rounding, which is appropriate for
 * a whole workout but would lose a short lap/pause entirely). */
export function formatClock(seconds) {
  if (seconds === null || seconds === undefined) return null;
  const total = Math.max(0, Math.round(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  return `${m}:${String(s).padStart(2, '0')}`;
}

/** "71 lengths logged" / "1 length logged" -- the lengths array reduced to
 * a count-only summary line. Returns null for a zero/null/undefined count
 * so the detail view can omit the whole section cleanly. */
export function formatLengthsSummary(count) {
  if (!count) return null;
  return `${count} length${count === 1 ? '' : 's'} logged`;
}

// --- Log tab: "Sync from watch" (Phase 3 primary action) --------------------

/** Formats the Log tab sync button's result line from `POST
 * /api/workouts/sync`'s `{listed, new, saved, failed}` counts (see
 * api.js's syncWorkouts). "new workouts synced" when at least one was
 * actually saved; "Everything up to date" when intervals.icu had nothing
 * new (or everything new was a probable duplicate, so nothing was saved);
 * a parenthetical failure count is appended whenever any activity failed
 * to download/parse, so a partial failure is never silently indistinguishable
 * from a clean "up to date" run. */
export function formatSyncResult({ saved, failed }) {
  const base = saved > 0 ? `${saved} new workout${saved === 1 ? '' : 's'} synced` : 'Everything up to date';
  return failed > 0 ? `${base} (${failed} failed)` : base;
}

// --- Embedded workout chat (detail view's "Ask your coach" section) ---------

/** "About: Jun 1 Open water swim" -- the scoped-chat label per the design
 * handoff's "Log tab -> Embedded workout chat" ("About: <workout>"). Same
 * short-date + sport-label building blocks the history rows already use, so
 * the label always names the workout the way the list did. */
export function formatWorkoutChatLabel(workout) {
  const date = formatShortDate(parseIsoDate(workout.date.slice(0, 10)));
  return `About: ${date} ${workoutLabel(workout)}`;
}
