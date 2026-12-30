import './fonts.js';
import { registerSW } from 'virtual:pwa-register';
import log from './log.js';
import { getDraft, setDraft, clearDraft } from './composerDrafts.js';
import { shouldRefreshOnResume } from './resumeRefresh.js';
import { ChatScroll, syncViewport, trackViewport } from './chatPanel.js';
import { getOpenSheetKey, setOpenSheetKey } from './threadSheet.js';
import { renderChatMarkdown } from './markdown.js';
import {
  renderApp, renderChatMessage, renderLoading, renderError, renderTabBar, renderCoachTab, renderSettingsTab,
  renderDashboardTab, renderBackendNeededNotice, renderUpdateBanner,
  renderRaceDayOverlay, renderSectorOverlay, renderRaceDrill, renderOnboardingForm, renderRosterTab, renderResourcesTab, cr10AnchorLabel, ROSTER_SUB_TABS as ROSTER_SUB_TAB_DEFS,
} from './views.js';
import { findSessionById, LOAD_CHART_WINDOW_DAYS, LOAD_CHART_WINDOW_OPTIONS } from './plan.js';
import { buildHistoryFeed } from './history.js';
import { loadLibrarySort, saveLibrarySort } from './librarySort.js';
import {
  removeItem, addItem, newItemId, MAX_ITEM_TEXT, loadOpenOverlay, saveOpenOverlay, loadCachedPlan, saveCachedPlan, loadQueue, saveQueue, enqueue,
  applyChecked, toggleTag, editTimelineEntry, removeTimelineEntry, addTimelineEntry,
} from './raceDay.js';
import {
  loadChatSession, saveChatSession, clearChatStorage, createChatSession,
  appendUserMessage, applyStreamEvent, isStreaming, setExpertMode, clearMessages, toApiHistory,
} from './chat.js';
import { loadSettings, saveSettings, isConfigured } from './settings.js';
import {
  streamChat, postWorkout, fetchPlan, fetchPlanLoad, getAthlete, patchAthlete, patchWorkout,
  listFeedback, uploadWorkoutFile, listWorkouts, syncWorkouts, logout, onboard,
  pushSessionToIntervals,
  fetchRaceDay, patchRaceDayItems, patchRaceDayChecklist, patchRaceDay, patchRaceDayTimeline, patchRaceWeekItem,
  downloadGarminFit,
  createGrant, listGrants, revokeGrant,
  listCoachedAthletes, fetchCoachWorkouts, fetchCoachFeedback, fetchCoachLoad, fetchCoachPlan, replyToCoachFeedback,
  fetchCoachHealthStatus, postCoachHealthStatus, resolveCoachHealthStatus,
  fetchHealthStatus, postHealthStatus, resolveHealthStatus,
  askAboutWorkout, fetchSessionThread, patchSessionThreadMuted,
  fetchWorkoutPacing, postWorkoutKind, postWorkoutRaceStart, fetchWorkoutSections, postWorkoutSectionSplits,
  postCoachWorkoutChatMessage, patchCoachWorkoutChatMuted,
  listConversations, fetchConversationMessages, patchConversationMuted, conversationMessagesPath,
  fetchCoachConversation, postCoachConversationMessage, patchCoachConversationMuted,
  listLibraryCards, fetchLibraryFile, submitLibraryReview,
  fetchMe,
  listBikeFit, saveBikeFit, compareBikeFit, retireBikeFit,
} from './api.js';
import {
  createBikeFitState, createBikeFitForm, setField as setBikeFitField, setBikeType, serializeBikeFit,
  saveDraft as saveBikeFitDraft, loadDraft as loadBikeFitDraft, clearDraft as clearBikeFitDraft, localIsoDate,
} from './bikeFit.js';
import { renderBikeFitView, refreshDiagram } from './bikeFitView.js';
import { shouldLoadPacing, parseRaceStartInput } from './analysis.js';
import { createSectorOverlay, openSectorOverlay, switchOverlaySector, closeSectorOverlay } from './sectorOverlay.js';
import { attachMapGestures } from './mapGestures.js';
import { classifySwipe, swipeTargetTab } from './raceOverlayNav.js';
import { attachChartProbes } from './chartProbe.js';
import { hasRaceView, nextSplits } from './raceView.js';
import {
  serializeWorkoutForm, profileFormFromAthlete, serializeProfileForm,
  logFormFromDraft,
} from './forms.js';
import {
  currentIdentity, signIn, signOut, saveIdentity, mergeMeIntoIdentity,
} from './identity.js';
import {
  createOnboardingState, validateOnboardForm, onboardPayloadFromForm,
  loadOnboardingActive, saveOnboardingActive, startOnboardingSession, identityFromOnboardSession,
} from './onboarding.js';
import { sortWorkoutsNewestFirst, formatSyncResult } from './workouts.js';
import { performSignOut } from './session.js';
import {
  createPwaUpdateState, markNeedRefresh, markOfflineReady,
  dismissNeedRefresh, dismissOfflineReady, triggerUpdate,
  startCheck, finishCheck, shouldCheckOnResume, checkForUpdate,
} from './pwaUpdate.js';
import {
  loadLastSeen, saveLastSeen, countUnread, loadThreadLastSeen, saveThreadLastSeen, countUnreadThread,
} from './unread.js';
import {
  createThreadState, mergeThreadMessages, threadCursor, shouldPoll, loadCachedThread, saveCachedThread,
  applyThreadPayload, CONVERSATION_POLL_INTERVAL_MS,
} from './conversation.js';

const appEl = document.getElementById('app');
const ACTIVE_TAB_KEY = 'swimcoach_active_tab';
// The training-load chart's selected window (web/two-panel-load-chart) --
// stored as the string 'season' or a decimal day count ('42'/'84'), since
// localStorage only holds strings; `null` (plan.js's "no slicing, full
// series" sentinel) can't round-trip through it directly. See
// loadLoadWindowDays/saveLoadWindowDays below.
const LOAD_WINDOW_DAYS_KEY = 'swimcoach_load_window_days';
// 'log' and 'history' merged into one 'dashboard' tab (Build 1 of the
// wellness-ingestion + training-dashboard plan) -- see views.js's
// renderDashboardTab/renderTrainingDashboardBody.
const KNOWN_TABS = ['plan', 'dashboard', 'coach', 'resources', 'roster', 'settings'];
// The roster tab's own sub-navigation (Build 2: Coach per-athlete sub-tab
// restructure; 'health' added in web/coach-health-nav-and-athlete-self-log)
// -- derived from views.js's own ROSTER_SUB_TABS (imported above as
// ROSTER_SUB_TAB_DEFS), not a second hand-maintained copy of the id list.
// Real review finding fixed before merge: this USED to be its own separate
// literal array, which is exactly how 'health' went missing here even
// after it was correctly added to views.js's copy -- the new sub-tab's
// button was a silent no-op (handleSelectRosterSubTab's validity check
// below rejected 'health' as an unknown id) despite the render side
// already working. One source of truth now.
const ROSTER_SUB_TABS = ROSTER_SUB_TAB_DEFS.map((t) => t.id);
// Chat sessions are keyed per-athlete in localStorage (see chat.js); this is
// just the storage key used before any real identity has ever signed in.
const SIGNED_OUT_CHAT_KEY = 'signed-out';

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function createLogForm() {
  return {
    date: todayIso(), sport: 'swim_pool', distance_m: '', duration_min: '', rpe: 5, notes: '',
    // Set by logFormFromDraft (forms.js) once a file has been parsed -- see
    // handleLogFileSelected. `source` (fit/tcx/csv) rides along to the
    // confirm-save POST /api/workouts call; `warnings` is read by
    // views.js's renderDashboardTab review card and never sent to the backend.
    source: null,
    warnings: [],
  };
}

function createLogIngest() {
  return { status: 'idle', fileName: null, error: null };
}

function createLogSync() {
  return { status: 'idle', message: null };
}

// The single source of truth for "which file extensions the Log tab's
// upload accepts," checked client-side before ever making a network call --
// the backend (see backend/app/routes/workouts.py's PARSERS_BY_EXTENSION)
// enforces the same allowlist independently, so a stale/bypassed client
// check can never let an unsupported file actually get ingested.
const SUPPORTED_INGEST_EXTENSIONS = ['.fit', '.tcx', '.csv'];

function createProfileForm() {
  return {
    name: '', dob: '', sex: '', heightFeet: '', heightInches: '', weightLb: '', cssPace: '', lthrBpm: '',
    poolDays: {
      monday: false, tuesday: false, wednesday: false, thursday: false, friday: false, saturday: false, sunday: false,
    },
    // B4: defaults true, matching Athlete.email_notifications_enabled's own
    // server-side default (engine/swim_coach/models.py) -- overwritten the
    // moment loadProfile's real GET /api/athlete response lands
    // (forms.js's profileFormFromAthlete).
    emailNotificationsEnabled: true,
  };
}

// --- Ask-the-coach Q&A (coach-mode Q&A build) -------------------------------
// The Plan tab's session detail and the Dashboard tab's workout detail share
// this one flat form/submit slice -- only one detail view (of either kind)
// is ever open at a time in the athlete's own tabs (same "one shared slot"
// convention state.workoutRpeEdit/state.workoutChat already use), so there's
// no need for two separate per-surface slices.

function createAskCoachForm() {
  return { body: '' };
}

function createAskCoachSubmit() {
  return { status: 'idle', error: null };
}

// Coach mode Phase 1 (roster/grants surface). See applyAthleteSession /
// resetToSignedOut for the reset call sites -- a fresh sign-in or sign-out
// must not carry over a previous identity's coached-athlete view or
// in-progress grant form.
function createRosterState() {
  return {
    actingAsAthlete: null,
    athletes: { status: 'idle', data: [], error: null },
    workouts: { status: 'idle', data: [], error: null },
    feedback: { status: 'idle', data: [], error: null },
    // The coach roster's CTL/ATL/TSB training-load chart for whichever
    // athlete is currently acted-as (views.js's renderLoadChart, fed by
    // GET /api/coach/athletes/<slug>/load -- see api.js's fetchCoachLoad).
    // Same {status, data, error} shape as `workouts`/`feedback` above.
    load: { status: 'idle', data: null, error: null },
    replyDrafts: {},
    replySubmit: { status: 'idle', error: null, feedbackId: null },
    // Slice: null shows the workouts/feedback lists for the acting-as
    // athlete; a workout id opens that workout's read-only detail view
    // instead (reuses renderWorkoutDetail -- see views.js's renderRosterTab).
    // Same convention as state.workoutDetailId (the Dashboard tab).
    workoutDetailId: null,
    // Whether the roster's own Training Dashboard feed (Build 1) is showing
    // the full completed-workout list or just the paginated recent slice --
    // same "Show more" convention as state.dashboardFeedExpanded below, its
    // own bit of state since the coach roster and the athlete's own
    // dashboard are two independent feeds. Reset whenever a different
    // athlete is selected (handleSelectCoachedAthlete) or the coach backs
    // out to the athlete list (handleBackToRoster).
    feedExpanded: false,
    // Whether the roster's own training-load chart narrative (views.js's
    // renderCtlAtlTsbNarrative, web/two-panel-load-chart's truncation) is
    // showing its full text or just the first line -- same one-way "Show
    // more" convention as `feedExpanded` just above, its own bit of state
    // for the same reason: the coach roster and the athlete's own dashboard
    // are two independent narratives. Reset alongside `feedExpanded`
    // wherever that resets.
    narrativeExpanded: false,
    // The acted-as athlete's plan export (Build 2's new
    // GET /api/coach/athletes/<slug>/plan route -- see api.js's
    // fetchCoachPlan) -- feeds the Training Plan sub-tab's weeks/macro
    // sections AND, via its `weeks`, the Workouts + Dashboard sub-tab's
    // skip-derivation (views.js's renderRosterTab, buildHistoryFeed). Same
    // {status, data, error} async-state shape as `workouts`/`feedback`/
    // `load` above.
    plan: { status: 'idle', data: null, error: null },
    // Which of the roster's four sub-tabs (Build 2: Conversations /
    // Workouts + Dashboard / Training Plan; Health added in
    // web/coach-health-nav-and-athlete-self-log) is currently showing for
    // the acted-as athlete -- see views.js's renderRosterTab/
    // renderRosterSubTabBar. Defaults to 'dashboard', the sub-tab that used
    // to be the entire acting-as-athlete view before this split. Reset
    // alongside the other per-athlete slices above.
    subTab: 'dashboard',
    // Slice: null shows the Training Plan sub-tab's weeks/macro lists; a
    // session id opens that session's in-tab detail view instead (see
    // views.js's renderRosterTrainingPlanBody). Its OWN slice, deliberately
    // separate from the athlete's own `state.planSessionDetailId` -- a coach
    // could plausibly have their own Plan tab's session open at the same
    // time as a coached athlete's, and the two must never collide. No
    // matching `state.roster.sessionPush`: the Garmin push action is
    // suppressed entirely in this view (see renderPlanSessionDetail's
    // `showGarminActions` param), so there is no coach-side push result to
    // track. Reset whenever a different athlete is selected
    // (handleSelectCoachedAthlete), the coach backs out to the athlete list
    // (handleBackToRoster), or the sub-tab is switched away from 'plan'
    // (handleSelectRosterSubTab) -- same conventions as workoutDetailId.
    sessionDetailId: null,
    // Durable health-status record (backend/health-status-record build):
    // the acted-as athlete's full health-status history (most-recent-first,
    // per GET .../health-status's ordering), same {status, data, error}
    // async-state shape as `workouts`/`feedback`/`load`/`plan` above.
    healthStatus: { status: 'idle', data: [], error: null },
    // Stale-response guard for loadCoachHealthStatus below (a real review
    // bug caught before merge): incremented every time a fresh load STARTS
    // and every time a local mutation (submit/resolve) patches `data`
    // directly. A slow in-flight GET's success handler only applies its
    // result if this counter hasn't moved since ITS OWN load started --
    // otherwise a slow GET completing after a coach's own submit/resolve
    // would silently clobber that already-durably-saved, just-applied
    // local change with a stale pre-mutation snapshot, potentially
    // prompting a confusing duplicate submission.
    healthStatusVersion: 0,
    // The coach's in-progress "log a new health status" form draft --
    // deliberately its own flat object (not per-row-keyed like
    // `replyDrafts`, since there's only ever one such form per athlete, not
    // one per list row). Reset whenever a different athlete is selected or
    // a submission succeeds.
    healthStatusForm: {
      description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
      body_region: '', onset: '', severity: '', related_status_id: '',
    },
    // Submitting the "log a new health status" form -- same {status, error}
    // shape convention as `replySubmit`, minus the per-row `feedbackId`
    // (there's only one form, not one per row).
    healthStatusSubmit: { status: 'idle', error: null },
    // Marking the CURRENT active entry resolved -- `id` pins the result to
    // the specific entry being resolved, same "which row is this about"
    // convention `replySubmit.feedbackId` already establishes.
    healthStatusResolve: { status: 'idle', error: null, id: null },
    // IDEA 016: the coach's own "sending a comment" status for whichever workout's chat
    // thread is currently open -- same {status, error} shape as replySubmit/healthStatusSubmit.
    // No draft text here (the composer's own textarea, read by id on submit, same convention
    // handleSendWorkoutChat's athlete-side composer already uses -- no per-keystroke state).
    workoutChatSubmit: { status: 'idle', error: null },
    // coach-ai-planning build: the roster Plan sub-tab's "Ask the AI coach" chat session --
    // same createChatSession()/loadChatSession()/saveChatSession() reducers/persistence as the
    // athlete's own Coach-tab `state.chat` (chat.js is athlete-agnostic; see
    // handleSelectCoachedAthlete's own load call for the distinct `coach:<slug>` storage key
    // this uses so it never collides with that athlete's own Coach-tab chat on the same device).
    chat: createChatSession(),
    // IDEA 016 Part 2: the coach's thread with the acted-as athlete (conversation.js slice) --
    // shown on the Conversations sub-tab, polled while visible. Reset with the other
    // per-athlete slices in handleSelectCoachedAthlete/handleBackToRoster.
    conversation: createThreadState(),
  };
}

function createGrantsState() {
  return {
    entries: { status: 'idle', data: [], error: null },
    createForm: { coachSlug: '' },
    createSubmit: { status: 'idle', error: null },
  };
}

const initialIdentity = currentIdentity();
const initialSettingsForm = loadSettings();
// True only when there's no resolved athlete identity, an onboarding
// session token is actually sitting in settings, AND the last thing this
// browser did was start (not finish) onboarding -- see src/onboarding.js's
// loadOnboardingActive doc comment for why this is a separate flag rather
// than folded into identity.js's own storage. All three must hold: a signed
// -out athlete with a stale flag (e.g. after a full sign-out cleared the
// token but somehow not this flag) must never show the onboarding form with
// no token to submit against.
const initialOnboardingActive = !initialIdentity && !!initialSettingsForm.token && loadOnboardingActive();

// Central app state. main.js owns this; views.js stays pure (data in,
// markup out) and chat.js/settings.js/onboarding.js own their own
// reducers/persistence so this object is mostly just "which slice is
// currently loaded".
//
// `identity` (see src/identity.js) is the signed-in Google account resolved
// to {name, athlete, role} -- it drives which athlete every API call
// targets. The backend resolves and enforces this (POST /api/auth/google
// mints a session bound to one athlete; require_auth/resolve_athlete 403 a
// session requesting a different athlete) -- identity here is just the
// frontend's copy of what the backend already decided. Signed out (identity
// === null), the app forces the Settings tab (the sign-in gate) instead of
// defaulting to any particular athlete.
//
// `onboarding` (see src/onboarding.js's createOnboardingState) is the third
// state alongside "signed out" and "signed in as an athlete": allowlisted,
// but no athlete exists yet. While `onboarding.active` is true, `identity`
// stays null (there IS no athlete yet) and render() shows the onboarding
// form instead of both the sign-in gate and the ordinary tabs -- see
// handleIdentityResolved's onboarding branch and handleOnboardSubmit below.
const state = {
  tab: initialIdentity ? loadActiveTab() : 'settings',
  identity: initialIdentity,
  identityError: null,
  onboarding: {
    ...createOnboardingState(),
    active: initialOnboardingActive,
    token: initialOnboardingActive ? initialSettingsForm.token : null,
  },
  plan: { status: 'idle', data: null, error: null },
  // The Dashboard tab's CTL/ATL/TSB training-load chart (views.js's
  // renderLoadChart, via renderTrainingDashboardBody -- Build 1 moved this
  // chart off the Plan tab and into the merged Log+History Dashboard tab) --
  // GET /api/plan/load, a minimal separate fetch from `plan` above since
  // it's the only consumer of this field (see api.js's fetchPlanLoad). Same
  // {status, data, error} async-state shape as `plan`. Keeps the `planLoad`
  // name despite moving tabs -- minimizes unrelated diff surface, and it's
  // still fetched from the same GET /api/plan/load endpoint either way.
  planLoad: { status: 'idle', data: null, error: null },
  // Slice: null shows the ordinary "This week"/"Next week" cards; a session
  // id opens that session's in-tab detail view instead (see views.js's
  // renderWeeksSection). Reset on leaving the Plan tab (setTab) and pruned
  // in loadPlan if a refresh's new weeks no longer contain the id -- same
  // conventions as workoutDetailId below.
  planSessionDetailId: null,
  chat: loadChatSession(initialIdentity?.athlete || SIGNED_OUT_CHAT_KEY),
  // IDEA 016 Part 2: the athlete's "My coach" thread (conversation.js slice; `coachId` stays null
  // when the athlete has no active coach, and the Coach tab is then just the AI chat) and which
  // Coach-tab pane is showing ('ai' | 'coach').
  myCoach: createThreadState(),
  coachView: 'ai',
  settingsForm: initialSettingsForm,
  online: navigator.onLine,
  // The "new version -- reload" prompt (see src/pwaUpdate.js / views.js's
  // renderUpdateBanner) -- fed by registerSW()'s onNeedRefresh/onOfflineReady
  // callbacks at the bottom of this file.
  pwaUpdate: createPwaUpdateState(),
  logForm: createLogForm(),
  logSubmit: { status: 'idle', message: null },
  logIngest: createLogIngest(),
  logSync: createLogSync(),
  // Result of the Plan tab's per-session "Push to Garmin" action. A single
  // { id, status, message } rather than a per-session map: only one session
  // detail is open at a time, and a push is a short-lived foreground action
  // (same shape and reasoning as logSync above). `id` scopes the message to
  // the session it belongs to -- see views.js's renderGarminPush. Cleared on
  // leaving the Plan tab / closing the detail, like planSessionDetailId.
  sessionPush: null,
  // Whether the Plan tab's all-weeks <details> accordion is expanded. Native
  // <details> keeps this in the DOM, but every render() rebuilds that DOM --
  // so without mirroring it here, any unrelated re-render silently snapped
  // the accordion shut while the athlete was reading it. Synced from the
  // element's own `toggle` event (see the listener near the bottom of this
  // file), never by intercepting the click, so the native behaviour stays
  // exactly as it was.
  allWeeksOpen: false,
  // Same "mirror the native <details> open state across re-renders"
  // reasoning as allWeeksOpen just above, for the Plan tab's collapsed
  // "Terms & zones" glossary (views.js's renderGlossaryPanel) -- a distinct
  // flag, not reused from allWeeksOpen, so toggling one accordion never
  // silently opens/closes the other on the next render.
  glossaryOpen: false,
  // Secondary manual-entry/upload section is collapsed by default (Phase 3:
  // "Sync from watch" is the Dashboard tab's primary action) -- reset on
  // leaving the Dashboard tab (setTab), same convention as workoutDetailId
  // below.
  logManualOpen: false,
  // Athlete self-service health-status logging (web/coach-health-nav-and-
  // athlete-self-log) -- a THIRD collapsed-by-default Dashboard-tab action
  // alongside sync/manual-entry, same disclosure mechanic as
  // logManualOpen just above (reset on leaving the Dashboard tab, same
  // convention). Before this build there was no direct athlete-facing UI
  // path to log a health status at all (only a coach via the roster, or
  // the AI via chat's record_health_status tool).
  healthStatusFormOpen: false,
  // The athlete's own in-progress "log a health status" form draft -- same
  // flat-object convention as state.roster.healthStatusForm, minus
  // related_status_id (see views.js's renderHealthStatusLogSection doc
  // comment for why this simpler self-service form skips it). Reset on a
  // successful submit, same as the roster's own form.
  healthStatusForm: {
    description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
    body_region: '', onset: '', severity: '',
  },
  // Submitting the athlete's own health-status form -- same {status, error}
  // shape as state.roster.healthStatusSubmit.
  healthStatusSubmit: { status: 'idle', error: null },
  // Marking one of her own entries resolved -- same shape as state.roster.healthStatusResolve.
  healthStatusResolve: { status: 'idle', error: null, id: null },
  // The athlete's own health-status history (GET /api/health-status),
  // fetched lazily the first time she opens the log form (see
  // maybeLoadHealthStatus) -- same {status, data, error} async-state shape
  // as state.roster.healthStatus, just self-scoped and read-only (no
  // resolve action on this surface).
  healthStatus: { status: 'idle', data: [], error: null },
  // Same stale-response guard as state.roster.healthStatusVersion (see its
  // own doc comment for the exact race it prevents): a slow-resolving GET
  // that started BEFORE a submit, but resolves AFTER it, must never
  // silently clobber the just-submitted entry with an older pre-submit
  // snapshot. Incremented on every submit success.
  healthStatusVersion: 0,
  // Whether the Dashboard tab's Training Dashboard feed (Build 1: the
  // merged Log+History tab) is showing the full completed+missed feed or
  // just the paginated recent slice, per views.js's
  // renderTrainingDashboardBody -- same "Show more" convention as
  // state.roster.feedExpanded. Reset on leaving the Dashboard tab (setTab).
  dashboardFeedExpanded: false,
  // The workout detail's "Raw analysis" panel (read-only, from the cached workout). Closed on
  // every open/close of a detail so it never carries over to another workout.
  rawAnalysisOpen: false,
  selectedSector: null,
  sectorOverlay: createSectorOverlay(), // full-screen course-sectors overlay (history entry, like the race-day checklist)
  mapView: null, // pinch/pan view of the course map; null = framed by the selection, else the whole lap
  // The workout detail's kind retag (POST /api/workouts/{id}/kind): null or {status, error}.
  workoutKindEdit: null,
  raceStartEdit: null,
  // The race view (views.js renderWorkoutDetail's race branch): map metric, "More numbers" toggle and the
  // section-split request. The drill-down is a full-screen history entry like the sector overlay.
  raceUi: { metric: 'loss', moreOpen: false, splitBusy: false, splitError: null },
  sectionDrill: { open: false, scrollY: 0, label: null, mode: 'loss', lap: null },
  sectionNote: { label: null, draft: null, status: 'idle', error: null },
  sectionsByWorkoutId: {}, // GET /sections per workout: {status, data, error}; cached for the session
  // The Dashboard tab's training-load chart narrative (views.js's
  // renderCtlAtlTsbNarrative, web/two-panel-load-chart's truncation) --
  // same one-way "Show more" convention as dashboardFeedExpanded just
  // above, its own bit of state since expanding the feed and expanding the
  // narrative are two independent affordances. Reset on leaving the
  // Dashboard tab (setTab), same as dashboardFeedExpanded.
  loadNarrativeExpanded: false,
  // The training-load chart's selected time window (plan.js's
  // LOAD_CHART_WINDOW_OPTIONS: 42/84/null days) -- persisted across
  // sessions (see loadLoadWindowDays/saveLoadWindowDays below), same
  // "remember a view preference" convention as ACTIVE_TAB_KEY/
  // loadActiveTab. Deliberately the SAME app-level flag the coach roster's
  // acting-as-athlete view uses too (not a separate
  // state.roster.loadWindowDays) -- a shared, low-stakes chart-window
  // preference, same "acceptable tradeoff" precedent allWeeksOpen already
  // establishes for page-level state shared between the athlete's own tabs
  // and the roster view (see views.js's renderRosterTab doc comment).
  loadWindowDays: loadLoadWindowDays(),
  workoutHistory: { status: 'idle', data: [], error: null },
  // Slice 2: null shows the history list; a workout id opens that
  // workout's in-tab detail view instead (see views.js's
  // renderTrainingDashboardBody). Reset on leaving the Dashboard tab
  // (setTab) and pruned in loadHistory if a refresh's new data no longer
  // contains the id.
  workoutDetailId: null,
  // The detail view's embedded scoped chat (Phase C slice 1):
  // {workoutId, messages} while a detail is open, null otherwise.
  // Deliberately EPHEMERAL -- in-memory only, never persisted, cleared
  // whenever the detail closes (closeWorkoutChat) -- a scoped thread about
  // one workout isn't a durable conversation worth carrying across
  // sessions the way the Coach tab's chat is (chat.js's localStorage).
  workoutChat: null,
  // A6b: the workout-detail RPE editor. `null` when no edit is in progress;
  // else `{workoutId, rpe, status, error}` (same async-state shape as
  // logSubmit above). Reset alongside workoutChat -- both are
  // per-detail-view-scoped and there's only ever one detail view open at a
  // time (handleOpenHistoryDetail, handleCloseHistoryDetail, setTab leaving
  // the Dashboard tab). Never populated on the coach roster's read-only
  // renderWorkoutDetail call site -- see renderTrainingDashboardBody's
  // `editable` doc comment for why (PATCH /api/workouts is self-access
  // only, a coach session could never save it anyway).
  workoutRpeEdit: null,
  // Coach-mode Q&A build: the Ask-the-coach draft/submit state shared by the
  // Plan tab's session detail and the Dashboard tab's workout detail (see
  // createAskCoachForm's doc comment for why one shared slice is enough).
  // Reset alongside workoutChat/workoutRpeEdit and planSessionDetailId's own
  // reset paths -- every open/close of either detail view.
  askCoachForm: createAskCoachForm(),
  askCoachSubmit: createAskCoachSubmit(),
  // The open planned session's scoped chat thread (conversation.js slice + the session it is for).
  sessionThread: { ...createThreadState(), sessionId: null },
  profileForm: createProfileForm(),
  bikeFit: createBikeFitState(),
  profileLoad: { status: 'idle', error: null },
  profileSubmit: { status: 'idle', message: null },
  feedbackEntries: { status: 'idle', data: [] },
  // Resources tab (web/resources-tab-library-review): the research-library
  // review cards (GET /api/library/cards, sport-scope-filtered server-side)
  // and, lazily, one opened topic file's markdown (GET /api/library/files/
  // {name}) for the "read full section" jump-to-anchor flow -- same
  // {status, data, error} async-state shape as `plan`/`feedbackEntries`.
  // `filter` is the card-list filter chip ('all' | 'needs_review' |
  // 'flagged'); `openFile` is {name, anchor} | null (null shows the card
  // grid, a value shows that file's rendered markdown instead -- same "null
  // shows the list, a value opens detail" convention as workoutDetailId).
  libraryCards: { status: 'idle', data: [], error: null },
  libraryFile: { status: 'idle', data: null, error: null },
  libraryFilter: 'all',
  librarySort: loadLibrarySort(),
  libraryOpenFile: null,
  // Approvals section (admin-only, `is_library_admin`): per-card accept/flag
  // submit state, keyed by `${file}#${section}` -- same per-row-keyed
  // convention as `roster.replyDrafts`/`roster.replySubmit`, since several
  // cards' actions could plausibly be in flight/just-completed at once.
  libraryReviewDrafts: {},
  libraryReviewSubmit: { status: 'idle', error: null, key: null },
  // Race-debrief history (RaceDebrief -- see loadRaceDebriefs/maybeLoadRaceDebriefs below): same
  // idle/loading/ready/error shape as feedbackEntries, read off the same GET /api/athlete response
  // getAthlete already serves (no separate endpoint -- see api.js's fetchWorkoutPacing docstring
  // for why pacing IS its own endpoint but this isn't).
  raceDebriefs: { status: 'idle', data: [] },
  // GPS-lap/race-phase pacing analysis, keyed by workout id, fetched lazily one workout at a time
  // (see maybeLoadPacing) -- never bulk-fetched with the workout list, it's real compute over a
  // full time-series. { [workoutId]: { status: 'loading'|'ready'|'error', data, error } }.
  pacingByWorkoutId: {},
  // Coach mode Phase 1 (roster/grants surface only -- direct-to-coach chat
  // and the workout-comment box are a separate follow-up piece).
  // `coachFor` mirrors `state.identity?.coachFor` once resolved -- copied
  // out to the top level (rather than reading through `identity` every
  // time) purely so render()/renderTabBar's "does this identity coach
  // anyone" check reads the same regardless of whether identity is null
  // (signed out) -- see handleIdentityResolved/applyAthleteSession/
  // resetToSignedOut for where this gets kept in sync.
  coachFor: initialIdentity?.coachFor || [],
  // `roster.actingAsAthlete`: the coached-athlete slug currently being
  // viewed (detail view), or null (list-of-athletes view) -- same "null
  // shows the list, an id opens detail" convention as
  // planSessionDetailId/workoutDetailId. `roster.replyDrafts`: in-progress
  // reply text per feedback row, keyed by feedback id -- a plain object
  // (not a Map) since it's read/written the same data-form/data-field way
  // onAppInput already handles every other form, just keyed per-row
  // instead of flat. `grants.entries` is MY grants (who can coach me) --
  // Settings tab, self-access.
  roster: createRosterState(),
  grants: createGrantsState(),
};

// Set once at boot by registerSW() (see the bottom of this file) -- the
// function it returns, which handleReloadForUpdate calls (via
// pwaUpdate.js's triggerUpdate) to activate a waiting service worker.
let updateSW = null;
// The ServiceWorkerRegistration, captured via registerSW's onRegisteredSW --
// what "Check for update" and the resume check call .update() on.
let swRegistration = null;
let lastUpdateCheckAt = 0;

function athleteSlug() {
  return state.identity?.athlete || null;
}

function loadActiveTab() {
  try {
    const stored = localStorage.getItem(ACTIVE_TAB_KEY);
    return KNOWN_TABS.includes(stored) ? stored : 'plan';
  } catch {
    return 'plan';
  }
}

function saveActiveTab(tab) {
  try {
    localStorage.setItem(ACTIVE_TAB_KEY, tab);
  } catch {
    // ignore
  }
}

/** Reads the persisted training-load chart window (`LOAD_WINDOW_DAYS_KEY`)
 * back into one of `LOAD_CHART_WINDOW_OPTIONS`' own `days` values (a number,
 * or `null` for "Season") -- falls back to `LOAD_CHART_WINDOW_DAYS` (the
 * default option) for a missing/corrupt/stale stored value, same
 * "known-good fallback, never trust storage blindly" convention as
 * loadActiveTab's KNOWN_TABS check. */
function loadLoadWindowDays() {
  try {
    const stored = localStorage.getItem(LOAD_WINDOW_DAYS_KEY);
    if (stored === 'season') return null;
    const days = Number(stored);
    if (LOAD_CHART_WINDOW_OPTIONS.some((o) => o.days === days)) return days;
    return LOAD_CHART_WINDOW_DAYS;
  } catch {
    return LOAD_CHART_WINDOW_DAYS;
  }
}

function saveLoadWindowDays(days) {
  try {
    localStorage.setItem(LOAD_WINDOW_DAYS_KEY, days === null ? 'season' : String(days));
  } catch {
    // ignore
  }
}

// --- Rendering ---------------------------------------------------------------

function renderTabContent() {
  // Folds both "backend URL + token saved" and "signed in" into one flag --
  // see settings.js's isConfigured. Every write/chat/plan feature needs both,
  // and either gap is fixed the same way (visit Settings), so one generic
  // notice covers both cases (see the message text in views.js).
  const backendConfigured = isConfigured(state.settingsForm, state.identity);
  switch (state.tab) {
    case 'dashboard':
      // Build 1 (Log+History merge): the feed needs BOTH sides -- completed
      // workouts (workoutHistory) and the plan's past sessions
      // (plan.data.weeks) to derive skips from. Both loads are kicked off
      // by setTab; until the plan lands, `weeks` is empty and the feed is
      // simply completed-only rather than wrongly reporting everything as
      // skipped.
      return renderDashboardTab({
        load: state.planLoad,
        feed: buildHistoryFeed({
          weeks: state.plan.data?.weeks || [],
          workouts: state.workoutHistory.data,
          now: new Date(),
        }),
        status: historyFeedStatus(),
        error: state.workoutHistory.error || state.plan.error,
        online: state.online,
        detailId: state.workoutDetailId,
        workoutChat: state.workoutChat,
        backendConfigured,
        form: state.logForm,
        submit: state.logSubmit,
        ingest: state.logIngest,
        sync: state.logSync,
        manualOpen: state.logManualOpen,
        feedExpanded: state.dashboardFeedExpanded,
        rpeEdit: state.workoutRpeEdit,
        // Coach-mode Q&A build: the athlete's own real Ask-the-coach
        // section, wired to a real submit action (`form` set) -- see
        // renderWorkoutDetail's `askCoach` doc comment. `feedback` is the
        // FULL already-fetched list; renderWorkoutDetail filters it down to
        // just the open workout by workout_id.
        askCoach: { feedback: state.feedbackEntries.data, form: state.askCoachForm, submit: state.askCoachSubmit },
        loadWindowDays: state.loadWindowDays,
        loadNarrativeExpanded: state.loadNarrativeExpanded,
        pacing: state.pacingByWorkoutId,
        raceDebriefs: state.raceDebriefs.data,
        detailExtras: {
          weeks: state.plan.data?.weeks || [],
          ftpWatts: state.plan.data?.athlete?.ftp_watts ?? null,
          rawAnalysisOpen: state.rawAnalysisOpen,
          selectedSector: state.selectedSector,
          mapView: state.mapView,
          kindEdit: state.workoutKindEdit,
          raceStartEdit: state.raceStartEdit,
          raceUi: state.raceUi,
        },
        healthStatusForm: state.healthStatusForm,
        healthStatusSubmit: state.healthStatusSubmit,
        healthStatusFormOpen: state.healthStatusFormOpen,
        healthStatusResolve: state.healthStatusResolve,
        healthStatus: state.healthStatus,
      });
    case 'coach':
      return renderCoachTab({
        messages: state.chat.messages,
        expertMode: state.chat.expertMode,
        sending: isStreaming(state.chat),
        backendConfigured,
        online: state.online,
        role: state.identity?.role,
        myCoach: state.myCoach,
        coachView: state.coachView,
        myCoachUnread: myCoachUnreadCount(),
      });
    case 'resources':
      if (state.bikeFit.open && backendConfigured && athleteHasBike()) {
        return renderBikeFitView({ bikeFit: state.bikeFit, online: state.online });
      }
      return renderResourcesTab({
        showBikeFit: athleteHasBike(),
        cards: state.libraryCards,
        filter: state.libraryFilter,
        sort: state.librarySort,
        openFile: state.libraryOpenFile,
        file: state.libraryFile,
        isAdmin: !!state.identity?.isLibraryAdmin,
        reviewDrafts: state.libraryReviewDrafts,
        reviewSubmit: state.libraryReviewSubmit,
        backendConfigured,
        online: state.online,
      });
    case 'roster':
      return renderRosterTab({
        athletes: state.roster.athletes,
        actingAsAthlete: state.roster.actingAsAthlete,
        workouts: state.roster.workouts,
        feedback: state.roster.feedback,
        replyDrafts: state.roster.replyDrafts,
        replySubmit: state.roster.replySubmit,
        workoutDetailId: state.roster.workoutDetailId,
        backendConfigured,
        online: state.online,
        load: state.roster.load,
        feedExpanded: state.roster.feedExpanded,
        plan: state.roster.plan,
        subTab: state.roster.subTab,
        // Shared with the athlete's own Plan tab (`case 'plan':` below) --
        // see views.js's renderRosterTrainingPlanBody doc comment for why
        // this deliberately isn't its own state.roster.allWeeksOpen slice.
        allWeeksOpen: state.allWeeksOpen,
        sessionDetailId: state.roster.sessionDetailId,
        // web/two-panel-load-chart: shared app-level window preference (see
        // views.js's renderRosterTab doc comment) plus the roster's own
        // per-surface narrative-expanded slice.
        loadWindowDays: state.loadWindowDays,
        loadNarrativeExpanded: state.roster.narrativeExpanded,
        // B3: unread count for the roster's own Feedback section heading --
        // see src/unread.js's countUnread doc comment. Only ever meaningful
        // once an athlete's own feedback has actually been fetched (0
        // beforehand -- no per-athlete data to count from yet, same
        // limitation the tab bar's own rosterUnread badge below accepts).
        feedbackUnread: countUnread(state.roster.feedback.data, loadLastSeen('coach'), 'coach'),
        healthStatus: state.roster.healthStatus,
        healthStatusForm: state.roster.healthStatusForm,
        healthStatusSubmit: state.roster.healthStatusSubmit,
        healthStatusResolve: state.roster.healthStatusResolve,
        workoutChatSubmit: state.roster.workoutChatSubmit,
        chat: state.roster.chat,
        chatSending: isStreaming(state.roster.chat),
        conversation: state.roster.conversation,
        conversationsUnread: rosterConversationUnreadCount(),
      });
    case 'settings':
      return renderSettingsTab({
        identity: state.identity,
        identityError: state.identityError,
        backendConfigured,
        profileForm: state.profileForm,
        profileLoad: state.profileLoad,
        profileSubmit: state.profileSubmit,
        grants: state.grants.entries,
        grantsForm: state.grants.createForm,
        grantsSubmit: state.grants.createSubmit,
        updateCheck: {
          check: state.pwaUpdate.check, online: state.online,
          registered: !!swRegistration, buildId: __BUILD_ID__,
        },
      });
    case 'plan':
    default:
      if (!backendConfigured) {
        return renderBackendNeededNotice('The Plan tab needs you to sign in and set a backend URL and token in Settings.');
      }
      if (state.plan.status === 'loading' || state.plan.status === 'idle') return renderLoading();
      if (state.plan.status === 'error') return renderError(state.plan.error);
      return renderApp(
        {
          ...state.plan.data,
          sessionPush: state.sessionPush,
          allWeeksOpen: state.allWeeksOpen,
          glossaryOpen: state.glossaryOpen,
          // Coach-mode Q&A build: same shape/rationale as the Dashboard
          // tab's own `askCoach` above, just scoped to a planned Session
          // instead of a completed Workout.
          askCoach: {
            feedback: state.feedbackEntries.data, form: state.askCoachForm, submit: state.askCoachSubmit,
            thread: sessionThreadFor(state.planSessionDetailId), online: state.online,
          },
        },
        state.planSessionDetailId,
      );
  }
}

// Scroll anchoring for the Coach tab's message list (chatPanel.js): follows a stream only while
// the reader is at the bottom, keeps their place across re-renders, shows a "new" pill otherwise.
const coachScroll = new ChatScroll({ listId: 'chat-messages', pillId: 'chat-new-pill' });
// The thread sheets' lists (workout, coach-roster workout, planned session) behave the same way.
const sheetScrolls = Object.fromEntries(
  ['workout-chat-messages', 'roster-workout-chat-messages', 'session-thread-messages']
    .map((id) => [id, new ChatScroll({ listId: id, pillId: `${id}-pill` })]),
);
const allScrolls = [coachScroll, ...Object.values(sheetScrolls)];

/** Every render rebuilds the DOM, so a focused chat composer (its text already lives in state /
 * composerDrafts and is re-emitted by the view) would lose focus and caret: put them back. */
function render() {
  const active = document.activeElement;
  const focusedId = active && COMPOSER_INPUT_IDS.includes(active.id) ? active.id : null;
  const start = focusedId ? active.selectionStart : null;
  const end = focusedId ? active.selectionEnd : null;
  renderAppDom();
  if (!focusedId) return;
  const next = document.getElementById(focusedId);
  if (!next || next.disabled) return;
  next.focus();
  if (start !== null) next.setSelectionRange(start, end);
}

function renderAppDom() {
  const overlayBody = document.getElementById('race-overlay-body');
  const overlayScroll = overlayBody ? overlayBody.scrollTop : 0;
  const sectorBody = document.getElementById('sector-overlay-body');
  const sectorScroll = sectorBody ? sectorBody.scrollTop : 0;
  const drillBody = document.getElementById('section-drill-body');
  const drillScroll = drillBody ? drillBody.scrollTop : 0;
  allScrolls.forEach((sc) => sc.beforeRender());
  renderAppDomInner();
  allScrolls.forEach((sc) => sc.afterRender());
  // The Coach tab's chat panel is a fixed, full-height layout: the page itself must not scroll
  // behind it, and its box follows the visual viewport (keyboard).
  document.body.classList.toggle('chat-locked', Boolean(document.querySelector('.chat-wrap.chat-panel')));
  document.body.classList.toggle('sheet-locked', Boolean(document.querySelector('.thread-sheet-root')));
  syncViewport();
  document.body.classList.toggle('cs-locked', sectorOverlayShown() || sectionDrillShown());
  const nextDrillBody = document.getElementById('section-drill-body');
  if (nextDrillBody && drillScroll) nextDrillBody.scrollTop = drillScroll;
  const nextSectorBody = document.getElementById('sector-overlay-body');
  if (nextSectorBody && sectorScroll) nextSectorBody.scrollTop = sectorScroll;
  const raceOverlayOpen = Boolean(state.raceDay.open && state.identity);
  document.body.classList.toggle('rd-locked', raceOverlayOpen);
  const nextBody = document.getElementById('race-overlay-body');
  if (nextBody && overlayScroll) nextBody.scrollTop = overlayScroll;
  syncRaceTimelineScroll();
}

// Timeline "follow": the row before the current event is pinned just under the sticky tabs when the
// timeline opens, and re-pinned as events pass -- until the athlete scrolls by hand (touchmove,
// wheel, scroll keys, or dragging the scrollbar; never the `scroll` event, which programmatic
// scrolls fire too). Leaving the tab, closing the overlay or entering edit mode resets it.
let timelineFollow = true;
let timelineLockedFor = null;

function resetTimelineFollow() {
  timelineFollow = true;
  timelineLockedFor = null;
}

function pinRowUnderTabs(body, row) {
  const tabs = document.getElementById('race-overlay-tabs');
  const tabsBottom = () => (tabs ? tabs.getBoundingClientRect().bottom : body.getBoundingClientRect().top);
  // Twice: the first scroll makes the sticky tabs stick, which changes where they end.
  for (let pass = 0; pass < 2; pass += 1) {
    const delta = row.getBoundingClientRect().top - tabsBottom();
    if (Math.abs(delta) < 1) return;
    body.scrollTop += delta;
  }
}

function syncRaceTimelineScroll() {
  const rd = state.raceDay;
  const body = document.getElementById('race-overlay-body');
  if (!body || !rd.open || rd.tab !== 'timeline' || rd.editTimeline) {
    resetTimelineFollow();
    return;
  }
  const row = body.querySelector('.rd-tl-row[data-anchor]');
  if (!row || !timelineFollow || row.dataset.tl === timelineLockedFor) return;
  const focused = document.activeElement;
  if (focused && body.contains(focused) && /^(INPUT|TEXTAREA|SELECT)$/.test(focused.tagName)) return;
  timelineLockedFor = row.dataset.tl;
  pinRowUnderTabs(body, row);
}

const SCROLL_KEYS = ['PageUp', 'PageDown', 'ArrowUp', 'ArrowDown', 'Home', 'End', ' '];

function onRaceBodyUserScrollIntent(e) {
  if (e.target.closest?.('#race-overlay-body')) timelineFollow = false;
}

function onRaceBodyPointerDown(e) {
  // A mouse press on the scroller itself (not a child) is the scrollbar being dragged.
  if (e.pointerType === 'mouse' && e.target.id === 'race-overlay-body') timelineFollow = false;
}

function renderAppDomInner() {
  // Onboarding is a full-screen gate, same spirit as the sign-in gate but
  // replacing the tab bar entirely rather than just one tab's content --
  // there's nothing else useful to navigate to yet (no athlete, so no plan/
  // log/checkin/coach/feedback/profile exists to show). See
  // src/onboarding.js's createOnboardingState / handleOnboardingSessionStarted.
  if (state.onboarding.active) {
    appEl.innerHTML = `${renderUpdateBanner(state.pwaUpdate)}${renderOnboardingForm({
      form: state.onboarding.form,
      submitting: state.onboarding.submitting,
      error: state.onboarding.error,
    })}`;
    return;
  }
  // `roster` (coach mode Phase 1) is hidden from the tab bar unless the
  // signed-in identity actually coaches someone -- an athlete with no coach
  // grants has nothing to see there. Every other tab always shows;
  // renderTabBar's `hideRoster` flag is the one visibility knob (see its
  // doc comment for why that's the chosen signature over a full allowlist).
  //
  // B3: rosterUnread badge -- see src/unread.js's countUnread doc comment.
  // Only ever reflects the CURRENTLY acted-as athlete's feedback
  // (state.roster.feedback is per-selected-athlete, not aggregated across
  // every coached athlete -- no new backend endpoint exists to aggregate
  // that, and this build doesn't add one); 0 before any athlete has been
  // selected, same accepted tradeoff as the roster's own section-level
  // badge (renderTabContent's 'roster' case).
  markVisibleThreadsSeen();
  appEl.innerHTML = `${renderUpdateBanner(state.pwaUpdate)}${renderTabContent()}${
    renderTabBar(state.tab, {
      hideRoster: !state.coachFor.length,
      rosterUnread: countUnread(state.roster.feedback.data, loadLastSeen('coach'), 'coach')
        + rosterConversationUnreadCount(),
      coachUnread: myCoachUnreadCount(),
    })}${state.identity ? renderRaceDayOverlay(state.raceDay, state.online) : ''}${sectorOverlayHtml()}${sectionDrillHtml()}`;
  if (state.tab === 'coach' && state.coachView === 'coach') scrollToBottomOf('my-coach-messages');
  if (state.tab === 'roster' && state.roster.subTab === 'conversations') scrollToBottomOf('roster-conversation-messages');
  if (state.tab === 'dashboard' && state.workoutChat) stickWorkoutChatScrollToBottom();
  if (state.tab === 'roster' && state.roster.subTab === 'plan') stickRosterChatScrollToBottom();
  if (state.tab === 'settings' && !state.identity) mountGoogleSignIn();
  if (state.tab === 'resources' && state.libraryOpenFile?.anchor && state.libraryFile.status === 'ready') {
    scrollToLibrarySectionAnchor(state.libraryOpenFile.anchor);
  }
}

/** Scrolls the "read full section" markdown view to the heading whose text
 * matches `headingText` exactly (the card's own verbatim heading, carried
 * as the click's `data-anchor`) -- marked doesn't generate heading `id`s by
 * default, so this matches by rendered text content instead of a
 * synthetic anchor slug, avoiding a second slugify implementation to keep
 * in sync with the backend's. Best-effort: a missing/renamed heading (the
 * file changed shape since the card was authored) just leaves the view
 * scrolled to the top rather than throwing. */
function scrollToLibrarySectionAnchor(headingText) {
  const panel = document.getElementById('library-file-content');
  if (!panel) return;
  const heading = [...panel.querySelectorAll('h1, h2, h3, h4, h5, h6')]
    .find((el) => el.textContent.trim() === headingText);
  heading?.scrollIntoView({ block: 'start' });
}

// Mounts (or re-mounts, on every Settings re-render while signed out) the
// real Google Sign-In button into the placeholder div views.js renders. This
// is the one bit of DOM glue identity.js's signIn() needs from main.js --
// see identity.js for why the actual GIS init/decode/resolve logic lives
// there instead, kept unit-testable and separate from this DOM wiring.
function mountGoogleSignIn() {
  const buttonEl = document.getElementById('google-signin-btn');
  if (!buttonEl) return;
  signIn({ buttonEl, baseUrl: state.settingsForm.baseUrl, onIdentity: handleIdentityResolved });
}

/** Shared tail of "we now have a brand-new athlete-bound session" --
 * fired from both an ordinary Google sign-in (handleIdentityResolved below)
 * and a just-completed onboarding submit (handleOnboardSubmit) since both
 * end up in the exact same place: a resolved {name, athlete, role} identity
 * plus a fresh athlete-bound session token. Persists the token into
 * settingsForm (not identity.js -- token storage is settings.js's job) so
 * every existing api.js call site keeps reading settingsForm.token exactly
 * as before; only *where* that token comes from differs between the two
 * callers. Every identity-scoped slice of state resets to idle/empty the
 * same way it does on any fresh sign-in -- a just-onboarded athlete has no
 * cached plan/profile/history/feedback from a previous session to carry
 * over. */
function applyAthleteSession(identity, token) {
  state.identity = identity;
  state.identityError = null;
  state.coachFor = identity.coachFor || [];
  state.settingsForm = saveSettings({ baseUrl: state.settingsForm.baseUrl, token });
  state.chat = loadChatSession(identity.athlete);
  // Left idle rather than eagerly fetched here -- setTab('plan') lazily
  // loads it (or retries) the moment the Plan tab is actually visited, which
  // is also what covers the "just saved settings, now ready" case, so there
  // isn't a second load-triggering path to keep in sync with this one.
  state.plan = { status: 'idle', data: null, error: null };
  state.planLoad = { status: 'idle', data: null, error: null };
  state.planSessionDetailId = null;
  state.sessionPush = null;
  state.askCoachForm = createAskCoachForm();
  state.askCoachSubmit = createAskCoachSubmit();
  state.profileForm = createProfileForm();
  state.bikeFit = createBikeFitState();
  state.profileLoad = { status: 'idle', error: null };
  state.profileSubmit = { status: 'idle', message: null };
  // Same lazy-load convention for the ask-coach feature's feedback list
  // (see maybeLoadFeedback).
  state.feedbackEntries = { status: 'idle', data: [] };
  // Resources tab: sport-scoped card list, so it must be re-fetched fresh
  // for the newly-signed-in athlete -- same "reset to idle, let setTab's
  // lazy-load re-fetch it" convention as feedbackEntries above.
  state.libraryCards = { status: 'idle', data: [], error: null };
  state.libraryFile = { status: 'idle', data: null, error: null };
  state.libraryFilter = 'all';
  state.libraryOpenFile = null;
  state.libraryReviewDrafts = {};
  state.libraryReviewSubmit = { status: 'idle', error: null, key: null };
  state.raceDebriefs = { status: 'idle', data: [] };
  state.pacingByWorkoutId = {};
  state.workoutHistory = { status: 'idle', data: [], error: null };
  state.workoutDetailId = null;
  state.dashboardFeedExpanded = false;
  state.loadNarrativeExpanded = false;
  // Real review bug fixed before merge: these five athlete self-service
  // health-status slices were never reset here (or in resetToSignedOut
  // below), unlike every other identity-scoped slice this function already
  // clears -- on a shared browser tab, signing in as a different athlete
  // after someone else used "Log health condition" left the PREVIOUS
  // athlete's health-status history (and any in-progress draft, injury/
  // medical free text included) visible under the new identity.
  // maybeLoadHealthStatus's own "already ready, don't refetch" guard made
  // this durable until some unrelated code path happened to reset status
  // away from 'ready' -- resetting explicitly here closes that gap.
  state.healthStatus = { status: 'idle', data: [], error: null };
  state.healthStatusForm = {
    description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
    body_region: '', onset: '', severity: '',
  };
  state.healthStatusSubmit = { status: 'idle', error: null };
  state.healthStatusFormOpen = false;
  state.healthStatusResolve = { status: 'idle', error: null, id: null };
  state.healthStatusVersion = 0;
  closeWorkoutChat();
  state.roster = createRosterState();
  state.grants = createGrantsState();
  state.myCoach = createThreadState();
  state.coachView = 'ai';
}

/** Fired once per real Google sign-in attempt with the outcome of the
 * exchange (see identity.js's signIn doc comment for the exact shape). */
function handleIdentityResolved(outcome) {
  if (!outcome?.ok) {
    state.identityError = outcome?.message
      || "Signed in, but that Google account isn't an authorized user of this app.";
    render();
    return;
  }
  if (outcome.onboarding) {
    handleOnboardingSessionStarted(outcome);
    return;
  }
  applyAthleteSession(outcome.identity, outcome.token);
  log.info('identity.resolved', { athlete: outcome.identity.athlete, role: outcome.identity.role });
  render();
  maybeLoadProfile();
  maybeLoadGrants();
  loadMyCoach();
}

/** Resets every identity-scoped slice of state back to signed-out and
 * routes to the Settings tab (the sign-in gate) -- the common tail shared by
 * an explicit sign-out (handleSignOut) and an involuntary one (a 401 from
 * any API call, see handleSessionExpired). Does NOT touch settingsForm or
 * call identity.js's signOut()/api.js's logout() -- callers do that
 * themselves first, since they differ (an expired session has nothing valid
 * left to revoke). */
function resetToSignedOut({ identityError = null } = {}) {
  state.identity = null;
  state.identityError = identityError;
  state.coachFor = [];
  state.roster = createRosterState();
  state.grants = createGrantsState();
  state.onboarding = createOnboardingState();
  saveOnboardingActive(false);
  state.chat = loadChatSession(SIGNED_OUT_CHAT_KEY);
  state.plan = { status: 'idle', data: null, error: null };
  state.planLoad = { status: 'idle', data: null, error: null };
  state.planSessionDetailId = null;
  state.sessionPush = null;
  state.askCoachForm = createAskCoachForm();
  state.askCoachSubmit = createAskCoachSubmit();
  state.profileForm = createProfileForm();
  state.bikeFit = createBikeFitState();
  state.profileLoad = { status: 'idle', error: null };
  state.profileSubmit = { status: 'idle', message: null };
  state.feedbackEntries = { status: 'idle', data: [] };
  state.libraryCards = { status: 'idle', data: [], error: null };
  state.libraryFile = { status: 'idle', data: null, error: null };
  state.libraryFilter = 'all';
  state.libraryOpenFile = null;
  state.libraryReviewDrafts = {};
  state.libraryReviewSubmit = { status: 'idle', error: null, key: null };
  state.raceDebriefs = { status: 'idle', data: [] };
  state.pacingByWorkoutId = {};
  state.workoutHistory = { status: 'idle', data: [], error: null };
  state.workoutDetailId = null;
  state.dashboardFeedExpanded = false;
  state.loadNarrativeExpanded = false;
  // Same real bug fix as applyAthleteSession above -- see its comment for
  // the full explanation (a signed-out session must not leave a previous
  // athlete's health-status data reachable either, e.g. via a stale render
  // before the tab switch below takes effect).
  state.healthStatus = { status: 'idle', data: [], error: null };
  state.healthStatusForm = {
    description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
    body_region: '', onset: '', severity: '',
  };
  state.healthStatusSubmit = { status: 'idle', error: null };
  state.healthStatusFormOpen = false;
  state.healthStatusVersion = 0;
  closeWorkoutChat();
  state.myCoach = createThreadState();
  state.coachView = 'ai';
  state.tab = 'settings';
  saveActiveTab('settings');
}

/** Revokes the server session (best-effort -- see api.js's `logout` doc
 * comment for why it never throws), clears the identity, and empties the
 * stored session token (see session.js's `performSignOut` for the pure,
 * unit-tested core of this) before resetting every identity-scoped slice of
 * state and routing back to the sign-in gate. Awaited by the click handler
 * (see onAppClick's `identity:signout` case) so the revoke call actually
 * fires before this function returns -- sign-out itself still feels
 * instant to the athlete since there's nothing else to wait on afterward. */
async function handleSignOut() {
  state.settingsForm = await performSignOut({
    settingsForm: state.settingsForm, logout, saveSettings, signOut,
  });
  resetToSignedOut();
  log.info('identity.signed_out', {});
  render();
}

/** Every api.js call site funnels its result through this before doing its
 * own ok/error branching -- a 401 means the session token is no longer
 * valid (expired, or revoked by a sign-out elsewhere), and there is no
 * refresh endpoint by design (see identity.js), so the only way forward is
 * a fresh Google sign-in. Returns true (caller should bail out, having
 * already rendered) when it handled a 401; false otherwise. */
function handleUnauthorized(result) {
  if (result?.status !== 401) return false;
  handleSessionExpired();
  return true;
}

function handleSessionExpired() {
  signOut();
  state.settingsForm = saveSettings({ baseUrl: state.settingsForm.baseUrl, token: '' });
  resetToSignedOut({ identityError: 'Your session expired -- sign in again.' });
  log.warn('identity.session_expired', {});
  render();
}

// --- Onboarding form (Slice 3 of self-service in-app onboarding) -----------
// Fired from identity.js's signIn() when the Google exchange resolves to an
// onboarding-scoped session (allowlisted, no athlete yet -- see that
// module's doc comment), and from the form's own submit handler below. See
// src/onboarding.js for the pure form-state/validation/payload logic this
// wiring delegates to, and views.js's renderOnboardingForm for the markup.

/** Enters onboarding mode: persists the onboarding-scoped token (settings.js
 * storage, same as an ordinary session token -- every api.js call already
 * reads settingsForm.token) and the "mid-onboarding" flag (see
 * onboarding.js's saveOnboardingActive doc comment for why that's a
 * separate flag from settingsForm/identity.js), then renders the form.
 * state.identity stays null throughout -- there is no athlete yet. */
function handleOnboardingSessionStarted(outcome) {
  state.identity = null;
  state.identityError = null;
  const next = startOnboardingSession({ outcome, settingsForm: state.settingsForm, saveSettings });
  state.settingsForm = next.settingsForm;
  state.onboarding = next.onboarding;
  saveOnboardingActive(true);
  log.info('onboard.session_started', {});
  render();
}

async function handleOnboardSubmit() {
  if (state.onboarding.submitting) return;

  const { valid, errors } = validateOnboardForm(state.onboarding.form);
  if (!valid) {
    state.onboarding = { ...state.onboarding, error: errors.join(' ') };
    log.warn('onboard.validation_failed', { error_count: errors.length });
    render();
    return;
  }

  const payload = onboardPayloadFromForm(state.onboarding.form);
  state.onboarding = { ...state.onboarding, submitting: true, error: null };
  render();
  log.info('onboard.submit', {});

  try {
    const session = await onboard({
      baseUrl: state.settingsForm.baseUrl, token: state.onboarding.token, payload,
    });
    const identity = identityFromOnboardSession(session);
    saveIdentity(identity);
    applyAthleteSession(identity, session.token);
    state.onboarding = createOnboardingState();
    saveOnboardingActive(false);
    // Unlike an ordinary Google sign-in (which happens FROM the Settings
    // tab and just stays there -- see handleIdentityResolved), onboarding
    // has no "tab" to fall back to: there was never a normal app underneath
    // it (render() replaced the whole tab bar while onboarding.active was
    // true). Land the newly-provisioned athlete straight on their plan
    // rather than an empty Settings tab -- that's the whole point of
    // finishing onboarding.
    state.tab = 'plan';
    saveActiveTab('plan');
    log.info('onboard.success', { athlete: identity.athlete });
    render();
    loadPlan(); // calls render() itself
    loadPlanLoad(); // calls render() itself
    maybeLoadProfile();
    maybeLoadGrants();
    loadMyCoach();
  } catch (err) {
    // A 401 here means the onboarding session itself expired/was revoked
    // mid-fill -- no amount of retrying the form will fix that, so route
    // back to the sign-in gate the same way any other 401 does
    // (handleUnauthorized/handleSessionExpired), rather than showing an
    // inline error the athlete can't act on. Every other failure (403/409
    // from api.js's onboard, 422 validation, network) is shown inline with
    // the form's entered data left exactly as-is, so the athlete can fix
    // the one field it complained about (e.g. a taken slug) and resubmit
    // without retyping everything.
    if (err.status === 401) {
      handleSessionExpired();
      return;
    }
    log.error('onboard.failed', { error: err.message, status: err.status });
    state.onboarding = { ...state.onboarding, submitting: false, error: err.message };
    render();
  }
}

// --- PWA update prompt ---------------------------------------------------
// Thin wiring around src/pwaUpdate.js's pure reducers/predicate -- see that
// module's doc comment for why the state logic lives there instead of here
// (unit-testable without importing this file's `virtual:pwa-register`
// import, a Vite build-time-only module). registerSW() itself is called
// once, at boot, at the bottom of this file.

function handleReloadForUpdate() {
  log.info('pwa.update_reload', {});
  triggerUpdate(updateSW);
}

// Manual (Settings button) or automatic (resume / back online) update check.
// Manual shows progress in the Settings panel; automatic stays silent unless a
// new worker is found, in which case onNeedRefresh shows the usual banner.
async function runUpdateCheck({ manual }) {
  lastUpdateCheckAt = Date.now();
  if (manual) { state.pwaUpdate = startCheck(state.pwaUpdate); render(); }
  const started = performance.now();
  const outcome = await checkForUpdate(swRegistration);
  log.info('pwa.update_check', {
    trigger: manual ? 'manual' : 'auto', outcome, duration_ms: Math.round(performance.now() - started),
  });
  if (manual) {
    state.pwaUpdate = finishCheck(state.pwaUpdate, outcome);
    render();
    if (outcome === 'update') triggerUpdate(updateSW);
  }
}

function handleCheckForUpdate() {
  if (!state.online || state.pwaUpdate.check === 'checking') return;
  runUpdateCheck({ manual: true });
}

function handleReloadAnyway() {
  log.info('pwa.reload_anyway', {});
  location.reload();
}

function maybeCheckOnResume() {
  if (document.visibilityState === 'hidden') return;
  const ok = shouldCheckOnResume({
    now: Date.now(), lastCheckAt: lastUpdateCheckAt, online: navigator.onLine, hasRegistration: !!swRegistration,
  });
  if (ok) runUpdateCheck({ manual: false });
}

function handleDismissNeedRefresh() {
  state.pwaUpdate = dismissNeedRefresh(state.pwaUpdate);
  render();
}

function handleDismissOfflineReady() {
  state.pwaUpdate = dismissOfflineReady(state.pwaUpdate);
  render();
}

/** Scrolls the page back to its top -- called right after a detail view
 * (session or workout) renders, so the athlete lands on the content they
 * just tapped instead of wherever the page happened to be scrolled before
 * (e.g. down near the macro section). The page body itself scrolls (no
 * dedicated scroll container on #app), so `window` is the right target. */
function scrollToTop() {
  window.scrollTo(0, 0);
}

function stickWorkoutChatScrollToBottom() {
  const list = document.getElementById('workout-chat-messages');
  if (list) list.scrollTop = list.scrollHeight;
}

function stickRosterChatScrollToBottom() {
  const list = document.getElementById('roster-chat-messages');
  if (list) list.scrollTop = list.scrollHeight;
}

// --- Plan tab ----------------------------------------------------------------
// Fetches the live GET /api/plan?athlete=<slug> from the backend (see
// api.js's fetchPlan) instead of the static baked data/<slug>.json, so each
// signed-in identity sees their own (live) plan. The service worker's
// NetworkFirst runtimeCaching entry for /api/plan (see vite.config.js) keeps
// this working offline after the first successful load.

async function loadPlan() {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) {
    state.plan = { status: 'idle', data: null, error: null };
    render();
    return;
  }

  state.plan = { status: 'loading', data: state.plan.data, error: null };
  render();

  const result = await fetchPlan({ baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('app.plan.loaded', {
      athlete_slug: result.data.slug,
      weeks: result.data.weeks?.length ?? 0,
      events: result.data.events?.length ?? 0,
    });
    state.plan = { status: 'ready', data: result.data, error: null };
    pruneSessionDetailIdIfMissing(result.data.weeks);
    if (state.workoutDetailId) maybeLoadPacing(state.workoutHistory.data.find((w) => w.id === state.workoutDetailId));
  } else {
    log.error('app.plan.load_failed', { error: result.error });
    state.plan = { status: 'error', data: null, error: result.error };
  }
  render();
}

/** Fetches GET /api/plan/load?athlete=<slug> for the Plan tab's CTL/ATL/TSB
 * training-load chart (views.js's renderLoadChart) -- a minimal, separate
 * fetch from loadPlan() above (see api.js's fetchPlanLoad doc comment for
 * why). Called alongside loadPlan() at every one of its own call sites
 * (initial load, tab-visit, History tab's shared Plan fetch) rather than
 * inventing a new refresh trigger -- the chart refreshes exactly when the
 * rest of the Plan tab's data does. */
async function loadPlanLoad() {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) {
    state.planLoad = { status: 'idle', data: null, error: null };
    render();
    return;
  }

  state.planLoad = { status: 'loading', data: state.planLoad.data, error: null };
  render();

  const result = await fetchPlanLoad({ baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('app.plan_load.loaded', { points: result.data.ctl_atl_tsb?.length ?? 0 });
    state.planLoad = { status: 'ready', data: result.data, error: null };
  } else {
    log.error('app.plan_load.load_failed', { error: result.error });
    state.planLoad = { status: 'error', data: null, error: result.error };
  }
  render();
}

// --- Plan session detail view (tapping a session row) ----------------------
// Renders from the plan's weeks already sitting in state.plan.data -- no
// second API call (see views.js's renderWeeksSection/renderPlanSessionDetail).
// Mirrors the workout-detail handlers (handleOpenHistoryDetail/
// handleCloseHistoryDetail above) exactly: history.pushState/popstate wiring
// for hardware/gesture back, closed on tab-leave, pruned if the id
// disappears after a plan refresh.

function handleOpenSessionDetail(id) {
  if (!id) return;
  // data-a="session:open" is shared verbatim between the athlete's own Plan
  // tab and the coach roster's Training Plan sub-tab (renderSession/
  // renderWeeksSection markup, Build 2). onAppClick's own 'session:open'
  // case branches on state.tab to route the click to this handler or to
  // handleOpenCoachSessionDetail below, so this should only ever be called
  // while state.tab === 'plan' -- the guard here is defense-in-depth against
  // ever setting the athlete's OWN state.planSessionDetailId from a stray
  // roster-context click (which would open a session under the wrong
  // identity's Garmin actions -- see renderPlanSessionDetail's
  // showGarminActions doc comment for why those two surfaces must never
  // share this piece of state).
  if (state.tab !== 'plan') return;
  state.planSessionDetailId = id;
  // Coach-mode Q&A build: a fresh Ask-the-coach draft for this session --
  // same "one shared slot, reset on every open" convention as
  // handleOpenHistoryDetail's own workoutChat/workoutRpeEdit reset below.
  state.askCoachForm = createAskCoachForm();
  state.askCoachSubmit = createAskCoachSubmit();
  // Pushes an in-app history entry so hardware/gesture back (a `popstate`,
  // handled by handlePopState) closes the detail instead of navigating the
  // PWA away entirely -- same reasoning as handleOpenHistoryDetail's own
  // pushState.
  history.pushState({ planSessionDetail: id }, '');
  log.info('plan.session_detail_opened', { athlete: athleteSlug(), session_id: id });
  openSessionThread(id);
  render();
  scrollToTop(); // land on the detail content -- was a gap in both this and
  // handleOpenHistoryDetail (neither scrolled), so the page previously
  // stayed wherever it was scrolled (e.g. down near the macro section).
  maybeLoadFeedback(); // so the section's past Q&A actually has data to show
  maybeLoadRaceDebriefs(); // so the race-debrief section has data to match against
}

/** Downloads a session's Garmin `.fit` file (see views.js's
 * renderGarminDownload / backend/app/routes/garmin.py) and saves it via a
 * synthetic, momentarily-appended `<a download>` -- the standard
 * Blob-to-file-save pattern, since a plain `<a href>` pointing straight at
 * the API can't carry the `Authorization` header the route requires. */
async function handleDownloadGarminFit(sessionId) {
  if (!sessionId) return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }

  log.info('plan.garmin_download_requested', { athlete: athleteSlug(), session_id: sessionId });
  const result = await downloadGarminFit({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), sessionId,
  });
  if (handleUnauthorized(result)) return;
  if (!result.ok) {
    log.error('plan.garmin_download_failed', { athlete: athleteSlug(), session_id: sessionId, error: result.error });
    window.alert(`Couldn't download the Garmin file: ${result.error}`);
    return;
  }

  const url = URL.createObjectURL(result.blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = result.filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  log.info('plan.garmin_download_completed', { athlete: athleteSlug(), session_id: sessionId });
}

/** Pushes a session's workout to the athlete's Garmin watch via her
 * intervals.icu calendar (see views.js's renderGarminPush /
 * backend/app/routes/garmin.py's push-intervals route). Mirrors
 * handleDownloadGarminFit's shape -- config gate, log, call, unauthorized
 * check -- but the result is an inline message rendered from state rather
 * than a file save, since there's nothing to hand the browser. */
async function handlePushSessionToGarmin(sessionId) {
  if (!sessionId) return;
  if (state.sessionPush?.id === sessionId && state.sessionPush.status === 'pushing') return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }

  state.sessionPush = { id: sessionId, status: 'pushing', message: null };
  render();
  log.info('plan.garmin_push_requested', { athlete: athleteSlug(), session_id: sessionId });

  const result = await pushSessionToIntervals({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), sessionId,
  });
  if (handleUnauthorized(result)) return;

  if (result.ok) {
    log.info('plan.garmin_push_completed', { athlete: athleteSlug(), session_id: sessionId });
    state.sessionPush = {
      id: sessionId,
      status: 'success',
      // Deliberately mentions the one-time setup: from here a push looks
      // identical whether or not the athlete has ticked "Upload planned
      // workouts" in intervals.icu, so the only honest thing we can claim
      // is that it reached the calendar.
      message: 'Sent to your Intervals.icu calendar — it syncs to your watch from there.',
    };
  } else {
    log.error('plan.garmin_push_failed', {
      athlete: athleteSlug(), session_id: sessionId, error: result.error,
    });
    state.sessionPush = { id: sessionId, status: 'error', message: result.error };
  }
  render();
}

function handleCloseSessionDetail() {
  if (!state.planSessionDetailId) return; // avoids a redundant render on popstate re-entrancy
  state.planSessionDetailId = null;
  state.sessionPush = null;
  state.askCoachForm = createAskCoachForm();
  state.askCoachSubmit = createAskCoachSubmit();
  render();
}

/** Clears a stale session-detail selection after a plan refresh whose new
 * weeks no longer contain that session id (e.g. the week rolled off the
 * "current"/"next" window) -- called from loadPlan right after
 * state.plan.data is replaced, mirrors pruneDetailIdIfMissing for workouts. */
function pruneSessionDetailIdIfMissing(weeks) {
  if (state.planSessionDetailId && !findSessionById(weeks || [], state.planSessionDetailId)) {
    state.planSessionDetailId = null;
    state.sessionPush = null;
  }
}

// --- Coach chat tab ----------------------------------------------------------

let chatAbortController = null;

/** A failed send must not cost the user their text: put it back in the composer's draft (unless
 * they've already typed something new). */
function restoreDraftAfterFailure(key, text) {
  if (key && !getDraft(key)) setDraft(key, text);
}

function handleSendChat() {
  if (isStreaming(state.chat)) return;
  const input = document.getElementById('chat-input');
  const text = input?.value.trim();
  const draftKey = input?.dataset.draftKey;
  if (!text) return;

  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }

  const history = toApiHistory(state.chat.messages);
  state.chat = appendUserMessage(state.chat, text);
  if (input) { input.value = ''; clearDraft(input.dataset.draftKey); }
  coachScroll.pinNext(); // sending scrolls to the bottom, once
  render();
  persistChat();

  chatAbortController = new AbortController();
  log.info('chat.send', { athlete: athleteSlug(), expert_mode: state.chat.expertMode });

  streamChat({
    baseUrl: settings.baseUrl,
    token: settings.token,
    athlete: athleteSlug(),
    message: text,
    history,
    expertMode: state.chat.expertMode,
    signal: chatAbortController.signal,
    onEvent: (event) => {
      if (event.type === 'error' && event.status === 401) {
        handleSessionExpired();
        return;
      }
      state.chat = applyStreamEvent(state.chat, event);
      if (event.type === 'error') restoreDraftAfterFailure(draftKey, text);
      if (event.type === 'done' || event.type === 'refusal' || event.type === 'error') {
        persistChat();
        log.info('chat.turn_complete', { type: event.type });
      }
      if (!patchStreamingBubble(event)) render();
    },
  });
}

/** A streamed delta only changes the in-flight assistant bubble, so patch that one row inside the
 * stable message list instead of rebuilding the whole app (which collapsed and re-grew the
 * document on every delta -- the bounce -- and reset the reader's scroll). Returns false when a
 * full render is needed (turn end, error, list not on screen, rows out of step). */
function patchStreamingBubble(event) {
  if (event.type !== 'text' && event.type !== 'status' && event.type !== 'tool_use') return false;
  if (state.tab !== 'coach' || state.coachView !== 'ai') return false;
  const list = document.getElementById('chat-messages');
  const messages = state.chat.messages;
  if (!list || list.children.length !== messages.length) return false;
  const row = list.lastElementChild;
  coachScroll.contentChanged(() => {
    row.outerHTML = renderChatMessage(messages[messages.length - 1]);
  });
  return true;
}

function handleClearChat() {
  if (isStreaming(state.chat)) chatAbortController?.abort();
  state.chat = clearMessages(state.chat);
  clearChatStorage(athleteSlug());
  clearDraft('chat-input');
  log.info('chat.cleared', { athlete: athleteSlug() });
  render();
}

function handleToggleExpertMode(checked) {
  state.chat = setExpertMode(state.chat, checked);
  persistChat();
  log.info('chat.expert_mode_toggled', { expert_mode: checked });
}

function persistChat() {
  saveChatSession(athleteSlug(), state.chat);
}

// --- Roster "Ask the AI coach" panel (coach-ai-planning build) --------------
// The coach-mode counterpart to the Coach chat tab just above -- same reducers/persistence
// (chat.js is athlete-agnostic), streaming the SAME SSE contract but against
// POST /api/coach/athletes/<slug>/chat (backend/app/routes/coach.py's `coach_chat`) instead of
// POST /api/chat, scoped to whichever athlete the coach is currently acting as
// (state.roster.actingAsAthlete), never the signed-in coach's own athleteSlug().

/** A storage key distinct from the coach's own Coach-tab chat (`athleteSlug()`) and from that
 * athlete's OWN Coach-tab chat on their own device (this key only ever exists in the COACH's
 * browser storage) -- see createRosterState's own comment. */
function rosterChatStorageKey(slug) {
  return `coach:${slug}`;
}

let rosterChatAbortController = null;

function handleSendRosterChat() {
  const slug = state.roster.actingAsAthlete;
  if (!slug || isStreaming(state.roster.chat)) return;
  const input = document.getElementById('roster-chat-input');
  const text = input?.value.trim();
  const draftKey = input?.dataset.draftKey;
  if (!text) return;

  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }

  const history = toApiHistory(state.roster.chat.messages);
  state.roster.chat = appendUserMessage(state.roster.chat, text);
  if (input) { input.value = ''; clearDraft(input.dataset.draftKey); }
  render();
  persistRosterChat(slug);

  rosterChatAbortController = new AbortController();
  log.info('roster.chat.send', { athlete: slug });

  streamChat({
    baseUrl: settings.baseUrl,
    token: settings.token,
    athlete: slug,
    endpoint: `/api/coach/athletes/${slug}/chat`,
    message: text,
    history,
    expertMode: true,
    signal: rosterChatAbortController.signal,
    onEvent: (event) => {
      if (event.type === 'error' && event.status === 401) {
        handleSessionExpired();
        return;
      }
      state.roster.chat = applyStreamEvent(state.roster.chat, event);
      if (event.type === 'error') restoreDraftAfterFailure(draftKey, text);
      if (event.type === 'done' || event.type === 'refusal' || event.type === 'error') {
        persistRosterChat(slug);
        log.info('roster.chat.turn_complete', { type: event.type });
        // A confirmed plan change (author_macro_plan/author_week_plan persisting) may have
        // just changed what GET /api/coach/athletes/<slug>/plan returns -- reload it so the
        // Training Plan sub-tab's week table/macro detail below the chat reflects it without
        // requiring a manual refresh. Harmless (one extra GET) when the turn touched nothing.
        if (event.type === 'done') loadCoachPlan(slug);
      }
      render();
    },
  });
}

function handleClearRosterChat() {
  const slug = state.roster.actingAsAthlete;
  if (!slug) return;
  if (isStreaming(state.roster.chat)) rosterChatAbortController?.abort();
  state.roster.chat = clearMessages(state.roster.chat);
  clearChatStorage(rosterChatStorageKey(slug));
  clearDraft(`roster-chat-input:${slug}`);
  log.info('roster.chat.cleared', { athlete: slug });
  render();
}

function persistRosterChat(slug) {
  saveChatSession(rosterChatStorageKey(slug), state.roster.chat);
}

// --- Athlete<->coach conversation (IDEA 016 Part 2) ---------------------------------------------
// One persisted three-party thread (athlete, AI coach, human coach) per athlete-coach pair --
// the athlete's "My coach" pane inside the Coach tab (`state.myCoach`) and the roster's
// Conversations sub-tab (`state.roster.conversation`). Both are conversation.js slices; the
// server is the source of truth, polled while the page is visible and online (CONVERSATION_
// POLL_INTERVAL_MS), with the newest messages cached in localStorage so the thread stays
// readable (send disabled) offline. Backend: backend/app/routes/conversation.py.

const COMPOSER_INPUT_IDS = [
  'race-section-note',
  'my-coach-input', 'roster-conversation-input', 'chat-input', 'workout-chat-input',
  'roster-chat-input', 'roster-workout-chat-input', 'session-thread-input', 'raceday-add-input',
];

function myCoachKey() {
  return `athlete:${state.myCoach.coachId}`;
}

function rosterConversationKey(slug) {
  return `coach:${slug}`;
}

function myCoachUnreadCount() {
  if (!state.myCoach.coachId) return 0;
  return countUnreadThread(state.myCoach.messages, loadThreadLastSeen(myCoachKey()), 'athlete');
}

function rosterConversationUnreadCount() {
  const slug = state.roster.actingAsAthlete;
  if (!slug) return 0;
  return countUnreadThread(state.roster.conversation.messages, loadThreadLastSeen(rosterConversationKey(slug)), 'coach');
}

/** A thread that is on screen counts as read: called at the top of every render(), so the badge
 * clears while looking at it and reappears for a message that lands when looking elsewhere. */
function markVisibleThreadsSeen() {
  if (state.tab === 'coach' && state.coachView === 'coach' && state.myCoach.coachId) {
    saveThreadLastSeen(myCoachKey(), threadCursor(state.myCoach.messages));
  }
  const slug = state.roster.actingAsAthlete;
  if (state.tab === 'roster' && slug && state.roster.subTab === 'conversations') {
    saveThreadLastSeen(rosterConversationKey(slug), threadCursor(state.roster.conversation.messages));
  }
}

function scrollToBottomOf(id) {
  const list = document.getElementById(id);
  if (list) list.scrollTop = list.scrollHeight;
}

/** render() for a background update (a poll landing, a reply streaming in): render() rebuilds the
 * whole DOM, so the composer's focus and caret are put back afterwards -- the draft text itself
 * already lives in state and is re-emitted by the view. */
function renderKeepingComposerFocus() {
  render();
}

function conversationRequestContext() {
  const settings = state.settingsForm;
  return isConfigured(settings, state.identity)
    ? { baseUrl: settings.baseUrl, token: settings.token }
    : null;
}

/** Finds the athlete's coach thread(s): GET /api/conversations (cached for offline) -> adopt the
 * first (the UI shows one "My coach" thread; the API supports one per coach) -> load it. */
async function loadMyCoach() {
  const athlete = athleteSlug();
  const ctx = conversationRequestContext();
  if (!athlete || !ctx) return;
  const listKey = `conversations:${athlete}`;
  const result = await listConversations({ ...ctx, athlete });
  if (handleUnauthorized(result)) return;
  let threads;
  if (result.ok) {
    threads = result.data;
    saveCachedThread(listKey, threads);
  } else {
    log.warn('my_coach.list_failed', { error: result.error });
    threads = loadCachedThread(listKey);
  }
  const first = threads[0];
  if (!first) {
    if (state.myCoach.coachId) {
      state.myCoach = createThreadState();
      render();
    }
    return;
  }
  if (state.myCoach.coachId !== first.coach_athlete_id) {
    state.myCoach = {
      ...createThreadState(), coachId: first.coach_athlete_id, muted: !!first.ai_muted,
      status: 'loading', messages: [],
    };
    state.myCoach.messages = loadCachedThread(myCoachKey());
  }
  render();
  await refreshMyCoach();
}

/** Fetches what's newer than the thread's cursor (all of it the first time) and merges it in;
 * only re-renders when something visible changed, so an idle poll is invisible. */
async function refreshMyCoach() {
  const athlete = athleteSlug();
  const ctx = conversationRequestContext();
  const coachId = state.myCoach.coachId;
  if (!athlete || !ctx || !coachId) return;
  const result = await fetchConversationMessages({
    ...ctx, athlete, coachId, since: threadCursor(state.myCoach.messages),
  });
  if (handleUnauthorized(result)) return;
  if (state.myCoach.coachId !== coachId) return; // signed out / switched while in flight
  if (!result.ok) {
    log.warn('my_coach.refresh_failed', { error: result.error });
    if (state.myCoach.status !== 'ready') {
      state.myCoach = { ...state.myCoach, status: state.myCoach.messages.length ? 'ready' : 'error', error: result.error };
      renderKeepingComposerFocus();
    }
    return;
  }
  const { thread, changed } = applyThreadPayload(state.myCoach, result.data);
  state.myCoach = thread;
  saveCachedThread(myCoachKey(), thread.messages);
  if (changed) renderKeepingComposerFocus();
}

async function handleSendMyCoach() {
  const thread = state.myCoach;
  const athlete = athleteSlug();
  if (!thread.coachId || thread.sending || !state.online || !athlete) return;
  const text = thread.draft.trim();
  if (!text) return;
  const ctx = conversationRequestContext();
  if (!ctx) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }

  state.myCoach = { ...thread, draft: '', sending: true, pending: text, stream: null, error: null };
  render();
  log.info('my_coach.send', { athlete });

  let failure = null;
  await streamChat({
    ...ctx, athlete, message: text, history: [], expertMode: false,
    endpoint: conversationMessagesPath(thread.coachId),
    onEvent: (event) => {
      if (event.type === 'error') {
        if (event.status === 401) {
          handleSessionExpired();
          return;
        }
        failure = event;
      } else if (event.type === 'text') {
        state.myCoach = { ...state.myCoach, stream: (state.myCoach.stream || '') + (event.text || '') };
        renderKeepingComposerFocus();
      }
    },
  });
  if (!state.identity) return; // the session expired mid-stream

  // An error WITH a status means the request was refused before anything was saved (cap, grant,
  // validation) -> give the text back to the composer. One without (a dropped stream) means the
  // message was already persisted -> the refetch below shows it; restoring would double-send.
  const unsent = failure && failure.status !== undefined;
  state.myCoach = {
    ...state.myCoach, sending: false, pending: null, stream: null,
    draft: unsent && !state.myCoach.draft ? text : state.myCoach.draft,
    error: failure ? failure.error : null,
  };
  if (failure) log.error('my_coach.send_failed', { athlete, error: failure.error });
  render();
  await refreshMyCoach();
}

async function handleToggleMyCoachMute() {
  const thread = state.myCoach;
  const athlete = athleteSlug();
  const ctx = conversationRequestContext();
  if (!thread.coachId || !athlete || !ctx) return;
  const result = await patchConversationMuted({ ...ctx, athlete, coachId: thread.coachId, muted: !thread.muted });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    state.myCoach = { ...state.myCoach, muted: result.data.ai_muted };
    log.info('my_coach.mute_toggled', { athlete, muted: result.data.ai_muted });
  } else {
    log.error('my_coach.mute_toggle_failed', { athlete, error: result.error });
    state.myCoach = { ...state.myCoach, error: result.error };
  }
  render();
}

function handleSelectCoachView(view) {
  if (view !== 'ai' && view !== 'coach') return;
  state.coachView = view;
  log.info('coach.view_switch', { view });
  render();
  if (view === 'coach') refreshMyCoach();
}

/** Coach side: opens the thread for the acted-as athlete (cached messages first, then a fetch). */
function loadRosterConversation(slug) {
  state.roster.conversation = {
    ...createThreadState(), status: 'loading', messages: loadCachedThread(rosterConversationKey(slug)),
  };
  refreshRosterConversation(slug);
}

async function refreshRosterConversation(slug) {
  const ctx = conversationRequestContext();
  if (!slug || !ctx) return;
  const result = await fetchCoachConversation({
    ...ctx, athlete: slug, since: threadCursor(state.roster.conversation.messages),
  });
  if (handleUnauthorized(result)) return;
  if (state.roster.actingAsAthlete !== slug) return; // a different athlete was selected meanwhile
  if (!result.ok) {
    log.warn('roster.conversation_refresh_failed', { athlete: slug, error: result.error });
    if (state.roster.conversation.status !== 'ready') {
      const messages = state.roster.conversation.messages;
      state.roster.conversation = {
        ...state.roster.conversation, status: messages.length ? 'ready' : 'error', error: result.error,
      };
      renderKeepingComposerFocus();
    }
    return;
  }
  const { thread, changed } = applyThreadPayload(state.roster.conversation, result.data);
  state.roster.conversation = thread;
  saveCachedThread(rosterConversationKey(slug), thread.messages);
  if (changed) renderKeepingComposerFocus();
}

async function handleSendRosterConversation() {
  const slug = state.roster.actingAsAthlete;
  const thread = state.roster.conversation;
  const ctx = conversationRequestContext();
  if (!slug || !ctx || thread.sending || !state.online) return;
  const text = thread.draft.trim();
  if (!text) return;

  state.roster.conversation = { ...thread, sending: true, error: null };
  render();
  log.info('roster.conversation_send', { athlete: slug });
  const result = await postCoachConversationMessage({ ...ctx, athlete: slug, body: text });
  if (handleUnauthorized(result)) return;
  if (state.roster.actingAsAthlete !== slug) return;
  const current = state.roster.conversation;
  if (result.ok) {
    const messages = mergeThreadMessages(current.messages, [result.data]);
    state.roster.conversation = {
      ...current, messages, sending: false, error: null, draft: current.draft === text ? '' : current.draft,
    };
    saveCachedThread(rosterConversationKey(slug), messages);
  } else {
    log.error('roster.conversation_send_failed', { athlete: slug, error: result.error });
    state.roster.conversation = { ...current, sending: false, error: result.error };
  }
  render();
}

async function handleToggleRosterConversationMute() {
  const slug = state.roster.actingAsAthlete;
  const ctx = conversationRequestContext();
  if (!slug || !ctx) return;
  const result = await patchCoachConversationMuted({
    ...ctx, athlete: slug, muted: !state.roster.conversation.muted,
  });
  if (handleUnauthorized(result)) return;
  if (state.roster.actingAsAthlete !== slug) return;
  if (result.ok) {
    state.roster.conversation = { ...state.roster.conversation, muted: result.data.ai_muted };
    log.info('roster.conversation_mute_toggled', { athlete: slug, muted: result.data.ai_muted });
  } else {
    log.error('roster.conversation_mute_toggle_failed', { athlete: slug, error: result.error });
    state.roster.conversation = { ...state.roster.conversation, error: result.error };
  }
  render();
}

/** One poll tick. The athlete's own thread is polled on every tab (it feeds the Coach tab's unread
 * badge); the coach's thread only while the roster is open on an athlete. Skips entirely when the
 * page is hidden or offline, and while a send is in flight. */
function conversationPollTick() {
  const base = {
    visible: document.visibilityState !== 'hidden',
    online: state.online,
    configured: isConfigured(state.settingsForm, state.identity),
  };
  if (shouldPoll({ ...base, hasThread: !!state.myCoach.coachId, busy: state.myCoach.sending })) {
    refreshMyCoach();
  }
  const slug = state.roster.actingAsAthlete;
  if (state.tab === 'roster' && slug
    && shouldPoll({ ...base, hasThread: true, busy: state.roster.conversation.sending })) {
    refreshRosterConversation(slug);
  }
}

// --- Log tab (workout logging) ------------------------------------------------

async function handleSubmitLog() {
  if (state.logSubmit.status === 'submitting') return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }

  const payload = serializeWorkoutForm(state.logForm);
  state.logSubmit = { status: 'submitting', message: null };
  render();
  log.info('log.submit', { athlete: athleteSlug(), sport: payload.sport });

  const result = await postWorkout({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), payload,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('log.submit_success', { athlete: athleteSlug(), source: payload.source || 'manual' });
    state.logForm = createLogForm();
    state.logIngest = createLogIngest();
    state.logSubmit = { status: 'success', message: 'Saved.' };
    loadHistory(); // refreshes the history list to include the just-logged workout; calls render() itself
  } else {
    log.error('log.submit_failed', { athlete: athleteSlug(), error: result.error });
    state.logSubmit = { status: 'error', message: result.error };
    render();
  }
}

// --- Log tab: sync from watch (Phase 3 primary action) -----------------------
// Calls POST /api/workouts/sync -- the same on-demand intervals.icu sync the
// coach chat's sync_workouts tool triggers server-side (see
// backend/app/sync.py's sync_on_demand, shared by both). Manual entry/upload
// (handleSubmitLog/handleLogFileSelected below) is the secondary path now,
// collapsed behind state.logManualOpen -- see handleToggleManualLog.

async function handleSyncWorkouts() {
  if (state.logSync.status === 'syncing') return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }

  state.logSync = { status: 'syncing', message: null };
  render();
  log.info('sync.requested', { athlete: athleteSlug() });

  const result = await syncWorkouts({ baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug() });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('sync.completed', {
      athlete: athleteSlug(),
      listed: result.data.listed,
      new: result.data.new,
      saved: result.data.saved,
      failed: result.data.failed,
    });
    state.logSync = { status: 'success', message: formatSyncResult(result.data) };
    if (result.data.saved > 0) {
      loadHistory(); // refreshes the history list to include the synced workout(s); calls render() itself
    } else {
      render();
    }
  } else {
    log.error('sync.failed', { athlete: athleteSlug(), error: result.error });
    state.logSync = { status: 'error', message: result.error };
    render();
  }
}

function handleToggleManualLog() {
  state.logManualOpen = !state.logManualOpen;
  log.info('log.manual_toggle', { open: state.logManualOpen });
  render();
}

// --- Athlete self-service health-status logging (web/coach-health-nav-and-
// athlete-self-log) ----------------------------------------------------------
// Same collapsed-by-default toggle + lazy-fetch-on-open pattern as
// handleToggleManualLog/loadHistory just above, applied to the athlete's own
// "Log health condition" Dashboard-tab action instead of the manual-entry
// section.

/** Fetches GET /api/health-status?athlete=<slug> -- the athlete's OWN
 * health-status history, shown read-only below the log form (see views.js's
 * renderHealthStatusOwnHistory). Same {status, data, error} fetch-lifecycle
 * shape AND the same stale-response guard (state.healthStatusVersion) as
 * loadCoachHealthStatus: without it, a submit completing WHILE this GET is
 * still in flight would have its freshly-added entry silently overwritten
 * the moment this GET's now-stale pre-submit snapshot lands. */
async function loadHealthStatus() {
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.healthStatus = { status: 'idle', data: [], error: null };
    render();
    return;
  }

  state.healthStatus = { status: 'loading', data: state.healthStatus.data, error: null };
  // Snapshot the version BEFORE awaiting -- see healthStatusVersion's own
  // doc comment above for the race this guards against.
  const startedAtVersion = state.healthStatusVersion;
  render();

  const result = await fetchHealthStatus({ baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug() });
  if (handleUnauthorized(result)) return;
  if (state.healthStatusVersion !== startedAtVersion) {
    // A submit mutated state.healthStatus.data while this GET was in
    // flight -- that local state is already more current (and already
    // durably saved server-side) than this response's snapshot, so
    // applying it now would silently undo a real, successful submission.
    log.info('health_status.load_discarded_stale', { athlete: athleteSlug() });
    return;
  }
  if (result.ok) {
    log.info('health_status.loaded', { athlete: athleteSlug(), count: result.data.length });
    state.healthStatus = { status: 'ready', data: result.data, error: null };
  } else {
    log.error('health_status.load_failed', { athlete: athleteSlug(), error: result.error });
    state.healthStatus = { status: 'error', data: [], error: result.error };
  }
  render();
}

/** Same "never loaded yet, or let's retry" idle/error gate as
 * maybeLoadProfile/maybeLoadFeedback above -- called only when the athlete
 * actually opens the log form (handleToggleHealthStatusForm), not eagerly
 * at boot, since most visits to the Dashboard tab never touch this
 * collapsed-by-default action at all. */
function maybeLoadHealthStatus() {
  if (!isConfigured(state.settingsForm, state.identity)) return;
  if (state.healthStatus.status === 'loading' || state.healthStatus.status === 'ready') return;
  loadHealthStatus(); // calls render() itself
}

function handleToggleHealthStatusForm() {
  state.healthStatusFormOpen = !state.healthStatusFormOpen;
  log.info('health_status.form_toggle', { open: state.healthStatusFormOpen });
  render();
  if (state.healthStatusFormOpen) maybeLoadHealthStatus();
}

/** Submits the athlete's own "log a health status" form (state.
 * healthStatusForm) via POST /api/health-status?athlete=<slug>. On success,
 * prepends the new entry to the loaded history (most-recent-first, matching
 * the GET route's own ordering) and clears the form draft -- same "patch
 * state.X.data locally instead of a full refetch" convention
 * handleSubmitHealthStatus (the roster's coach-side equivalent) uses. */
async function handleSubmitHealthStatusSelf() {
  if (state.healthStatusSubmit.status === 'submitting') return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  const form = state.healthStatusForm;
  const description = (form.description || '').trim();
  if (!description) {
    state.healthStatusSubmit = { status: 'error', error: 'Add a description first.' };
    render();
    return;
  }

  state.healthStatusSubmit = { status: 'submitting', error: null };
  render();
  log.info('health_status.submit', { athlete: athleteSlug(), restriction: form.restriction });

  const result = await postHealthStatus({
    baseUrl: settings.baseUrl,
    token: settings.token,
    athlete: athleteSlug(),
    description,
    restriction: form.restriction,
    source: form.source,
    expectedReviewDate: form.expected_review_date,
    bodyRegion: form.body_region,
    onset: form.onset,
    severity: form.severity,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('health_status.submit_success', { athlete: athleteSlug() });
    state.healthStatus = {
      ...state.healthStatus,
      status: 'ready',
      data: [result.data, ...state.healthStatus.data],
    };
    state.healthStatusVersion += 1; // see its own doc comment (stale-GET guard)
    state.healthStatusForm = {
      description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
      body_region: '', onset: '', severity: '',
    };
    state.healthStatusSubmit = { status: 'idle', error: null };
  } else {
    log.error('health_status.submit_failed', { athlete: athleteSlug(), error: result.error });
    state.healthStatusSubmit = { status: 'error', error: result.error };
  }
  render();
}

/** Marks one of the athlete's OWN health-status entries resolved (PATCH /api/health-status/<id>),
 * patching the loaded history locally on success -- same convention as handleResolveHealthStatus
 * (the roster's coach-side equivalent). */
async function handleResolveHealthStatusSelf(healthStatusId) {
  if (!healthStatusId || state.healthStatusResolve.status === 'submitting') return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  state.healthStatusResolve = { status: 'submitting', error: null, id: healthStatusId };
  render();
  log.info('health_status.resolve', { athlete: athleteSlug(), health_status_id: healthStatusId });

  const result = await resolveHealthStatus({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), healthStatusId,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    state.healthStatus = {
      ...state.healthStatus,
      data: state.healthStatus.data.map((entry) => (entry.id === result.data.id ? result.data : entry)),
    };
    state.healthStatusVersion += 1; // see its own doc comment (stale-GET guard)
    state.healthStatusResolve = { status: 'idle', error: null, id: null };
  } else {
    log.error('health_status.resolve_failed', { athlete: athleteSlug(), health_status_id: healthStatusId, error: result.error });
    state.healthStatusResolve = { status: 'error', error: result.error, id: healthStatusId };
  }
  render();
}

// --- Workout history (Log tab section) ------------------------------------------
// Fetches the same GET /api/workouts?athlete=<slug> that postWorkout has
// always POSTed to (see api.js's listWorkouts, which existed but nothing
// called it) -- so imported .fit/.tcx/.csv/coach-text workouts, previously
// invisible in the app, now show up alongside manually-logged ones. Lazy-
// loaded on Log-tab open the same way loadFeedback() is on Feedback-tab open
// (see setTab) -- not eagerly on every identity/settings change.

// --- Workout detail view (Slice 2: tap a history row) ----------------------
// Renders from the workout dump already sitting in state.workoutHistory.data
// -- no second API call (see views.js's renderTrainingDashboardBody/renderWorkoutDetail).

/** `rpeEdit`, when given, opens the detail straight into A6b's RPE-edit
 * mode (see handleOpenHistoryDetailForRating below, the A6c chip's
 * handler) -- `null` (the default, every other caller) leaves
 * `state.workoutRpeEdit` cleared, same "only one detail-scoped edit at a
 * time" convention as `workoutChat`. */
function handleOpenHistoryDetail(id, { rpeEdit = null } = {}) {
  if (!id) return;
  state.workoutDetailId = id;
  state.rawAnalysisOpen = false;
  state.selectedSector = null;
  state.mapView = null;
  state.sectorOverlay = createSectorOverlay();
  resetRaceView();
  state.workoutKindEdit = null;
  // A fresh, empty scoped chat thread for this workout (see
  // closeWorkoutChat for the matching teardown on every close path).
  state.workoutChat = { workoutId: id, messages: [] };
  state.workoutRpeEdit = rpeEdit;
  // Coach-mode Q&A build: same "fresh draft on every open" reset as
  // handleOpenSessionDetail's own.
  state.askCoachForm = createAskCoachForm();
  state.askCoachSubmit = createAskCoachSubmit();
  // Pushes an in-app history entry so hardware/gesture back (which fires a
  // `popstate`, handled below) closes the detail instead of navigating the
  // PWA away entirely -- see handlePopState and onAppClick's `history:back`
  // case, which now goes through `history.back()` rather than calling
  // handleCloseHistoryDetail() directly, keeping browser history and app
  // state symmetric either way the detail gets closed.
  history.pushState({ workoutDetail: id }, '');
  log.info('history.detail_opened', { athlete: athleteSlug(), workout_id: id });
  render();
  scrollToTop(); // see handleOpenSessionDetail's matching call -- was a gap
  // in both handlers, not just the Plan tab's.
  maybeLoadFeedback(); // so the section's past Q&A actually has data to show
  maybeLoadRaceDebriefs(); // so the race-debrief section has data to match against
  maybeLoadPacing(state.workoutHistory.data.find((w) => w.id === id)); // races and plan-matched rides only
}

/** A6c: the "Rate this workout" row chip's action -- opens the same detail
 * view as a normal row tap, but with the RPE editor already open. Looks up
 * the workout in the already-loaded history (no second fetch) purely to
 * seed the editor's initial value (an unrated workout has none, so `''`,
 * matching the manual-log form's own "unset" convention). */
function handleOpenHistoryDetailForRating(id) {
  if (!id) return;
  const workout = (state.workoutHistory.data || []).find((w) => w.id === id);
  handleOpenHistoryDetail(id, {
    rpeEdit: {
      workoutId: id, rpe: workout?.rpe ?? '', status: 'idle', error: null,
    },
  });
}

/** The workout-detail RPE editor's "Edit RPE"/"Rate this workout" toggle
 * (renderRpeEditSection's non-editing button) -- opens edit mode for the
 * workout ALREADY showing in the detail view, unlike
 * handleOpenHistoryDetailForRating above (which also opens the detail
 * itself from a list row). */
function handleEditWorkoutRpe(id) {
  if (!id) return;
  const workout = (state.workoutHistory.data || []).find((w) => w.id === id);
  state.workoutRpeEdit = {
    workoutId: id, rpe: workout?.rpe ?? '', status: 'idle', error: null,
  };
  render();
}

function handleCancelEditWorkoutRpe() {
  state.workoutRpeEdit = null;
  render();
}

/** Saves the RPE editor's current value via `PATCH /api/workouts/{id}` --
 * mirrors handleSubmitLog's exact submit/api-call/re-render shape. On
 * success, refetches via the existing `loadHistory()` (never a hand-rolled
 * optimistic merge -- the just-saved workout's `load_au`/`load_tier` are
 * server-computed and would otherwise go stale in state until the next
 * natural refresh). */
async function handleSaveWorkoutRpe(id) {
  if (!state.workoutRpeEdit || state.workoutRpeEdit.workoutId !== id) return;
  if (state.workoutRpeEdit.status === 'submitting') return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }
  const rpeValue = state.workoutRpeEdit.rpe;
  if (rpeValue === '' || rpeValue === null || rpeValue === undefined) return;

  state.workoutRpeEdit = { ...state.workoutRpeEdit, status: 'submitting', error: null };
  render();
  log.info('workout.rpe_edit_submit', { athlete: athleteSlug(), workout_id: id });

  const result = await patchWorkout({
    baseUrl: settings.baseUrl,
    token: settings.token,
    athlete: athleteSlug(),
    workoutId: id,
    payload: { rpe: Number(rpeValue) },
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('workout.rpe_edit_success', { athlete: athleteSlug(), workout_id: id });
    state.workoutRpeEdit = null;
    loadHistory(); // refreshes history so the detail reflects the corrected rpe/load_au/load_tier; calls render() itself
  } else {
    log.error('workout.rpe_edit_failed', { athlete: athleteSlug(), workout_id: id, error: result.error });
    state.workoutRpeEdit = { ...state.workoutRpeEdit, status: 'error', error: result.error };
    render();
  }
}

/** Tears down the detail view's EPHEMERAL scoped chat -- aborts any
 * in-flight stream (its onEvent guard also drops late events, see
 * handleSendWorkoutChat) and drops the thread. Called from every path that
 * closes/loses the detail view: explicit close, tab leave, and the
 * stale-id prune. */
function closeWorkoutChat() {
  if (isStreaming(state.workoutChat || { messages: [] })) workoutChatAbortController?.abort();
  state.workoutChat = null;
}

function handleCloseHistoryDetail() {
  if (!state.workoutDetailId) return; // avoids a redundant render on popstate re-entrancy
  state.workoutDetailId = null;
  state.rawAnalysisOpen = false;
  state.selectedSector = null;
  state.mapView = null;
  state.sectorOverlay = createSectorOverlay();
  resetRaceView();
  state.workoutKindEdit = null;
  state.raceStartEdit = null;
  closeWorkoutChat();
  state.workoutRpeEdit = null;
  state.askCoachForm = createAskCoachForm();
  state.askCoachSubmit = createAskCoachSubmit();
  render();
}

/** Retags the open workout's kind via POST /api/workouts/{id}/kind (override + re-analysis on
 * the backend), then swaps the returned workout into the cached history so the detail shows the
 * new kind, starts and (for a race) the pacing panel without a refetch. Also saves a ski
 * workout's `skiTechnique`. */
async function handleSetWorkoutKind({ kind, skiTechnique }) {
  const settings = state.settingsForm;
  const workoutId = state.workoutDetailId;
  if (!workoutId || !(kind || skiTechnique) || !isConfigured(settings, state.identity)) return;
  if (state.workoutKindEdit?.status === 'submitting') return;
  state.workoutKindEdit = { status: 'submitting', error: null, techniqueOnly: !kind };
  render();
  const result = await postWorkoutKind({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), workoutId, kind, skiTechnique,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('workout.kind_set', { athlete: athleteSlug(), workout_id: workoutId, kind, ski_technique: skiTechnique });
    state.workoutKindEdit = null;
    state.workoutHistory = {
      ...state.workoutHistory,
      data: state.workoutHistory.data.map((w) => (w.id === workoutId ? result.data : w)),
    };
    maybeLoadPacing(result.data);
  } else {
    log.error('workout.kind_set_failed', { athlete: athleteSlug(), workout_id: workoutId, error: result.error });
    state.workoutKindEdit = { status: 'error', error: result.error };
  }
  render();
}

/** Saves the typed race start (mm:ss) via POST /api/workouts/{id}/race-start, swaps the returned
 * workout into the cached history and re-fetches the pacing read measured from the new start. */
async function handleSaveRaceStart() {
  const settings = state.settingsForm;
  const workoutId = state.workoutDetailId;
  if (!workoutId || !isConfigured(settings, state.identity)) return;
  if (state.raceStartEdit?.status === 'submitting') return;
  const raceStartS = parseRaceStartInput(document.querySelector('[data-a="race-start:input"]')?.value);
  if (raceStartS === null) {
    state.raceStartEdit = { open: true, status: 'error', error: 'Enter the race start as mm:ss, e.g. 47:57.' };
    render();
    return;
  }
  state.raceStartEdit = { open: true, status: 'submitting', error: null };
  render();
  const result = await postWorkoutRaceStart({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), workoutId, raceStartS,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('workout.race_start_set', { athlete: athleteSlug(), workout_id: workoutId, race_start_s: raceStartS });
    state.raceStartEdit = null;
    state.workoutHistory = {
      ...state.workoutHistory,
      data: state.workoutHistory.data.map((w) => (w.id === workoutId ? result.data : w)),
    };
    await loadPacing(workoutId); // the cached read was measured from the old start
  } else {
    log.error('workout.race_start_failed', { athlete: athleteSlug(), workout_id: workoutId, error: result.error });
    state.raceStartEdit = { open: true, status: 'error', error: result.error };
  }
  render();
}

function openWorkout() {
  return (state.workoutHistory.data || []).find((w) => w.id === state.workoutDetailId) || null;
}

function sectorOverlayShown() {
  return Boolean(state.sectorOverlay.open && state.workoutDetailId);
}

function sectorOverlayHtml() {
  if (!sectorOverlayShown()) return '';
  return renderSectorOverlay(openWorkout(), state.selectedSector, state.mapView);
}

/** Opens the course-sectors overlay (a history entry, like the race-day checklist). `sector` null =
 * the in-page Expand button. Remembers the page scroll so closing lands back where the user was. */
function handleOpenSectorOverlay(sector) {
  if (!state.workoutDetailId || state.sectorOverlay.open) return;
  const next = openSectorOverlay(sector, window.scrollY);
  state.sectorOverlay = next.overlay;
  state.selectedSector = next.selectedSector;
  state.mapView = next.mapView;
  history.pushState({ sectorOverlay: true }, '');
  log.info('workout.sector_overlay_opened', { athlete: athleteSlug(), workout_id: state.workoutDetailId, sector: next.selectedSector });
  render();
}

function handleCloseSectorOverlay() {
  if (!state.sectorOverlay.open) return; // avoids a redundant render on popstate re-entrancy
  const next = closeSectorOverlay(state.sectorOverlay);
  state.sectorOverlay = next.overlay;
  state.selectedSector = next.selectedSector;
  state.mapView = next.mapView;
  render();
  window.scrollTo(0, next.overlay.scrollY);
}

/** Same history.back()-not-direct-close reasoning as requestCloseRaceDay. */
function requestCloseSectorOverlay() {
  if (history.state?.sectorOverlay) history.back();
  else handleCloseSectorOverlay();
}

/** Selects a course sector. In-page it highlights (or clears) the sector and the tap opens the
 * overlay; inside the overlay a tap switches the selection in place. */
function handleSelectSector(sector) {
  if (state.sectorOverlay.open) {
    state.selectedSector = switchOverlaySector(state.selectedSector, sector);
    state.mapView = null; // the selection frames the map again
    render();
    return;
  }
  handleOpenSectorOverlay(Number(sector));
}

// --- Race view ------------------------------------------------------------------------------

function resetRaceView() {
  state.raceUi = { metric: 'loss', moreOpen: false, splitBusy: false, splitError: null };
  state.sectionDrill = { open: false, scrollY: 0, label: null, mode: 'loss', lap: null };
  state.sectionNote = { label: null, draft: null, status: 'idle', error: null };
  state.mapView = null;
}

function sectionDrillShown() {
  return Boolean(state.sectionDrill.open && state.workoutDetailId);
}

function sectionDrillHtml() {
  const workout = openWorkout();
  if (!sectionDrillShown() || !workout) return '';
  return renderRaceDrill(workout, {
    drill: state.sectionDrill,
    fetched: state.sectionsByWorkoutId[workout.id],
    online: state.online,
    mapView: state.mapView,
    note: state.sectionNote.label === state.sectionDrill.label ? state.sectionNote : {},
  });
}

/** Lazy, cached GET /sections: the first drill-down open of a race fetches it, later opens reuse it.
 * Offline there is no request (the overlay falls back to the course map). `force` retries an error. */
async function loadSections(workoutId, { force = false } = {}) {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity) || !state.online) return;
  const existing = state.sectionsByWorkoutId[workoutId];
  if (existing && (existing.status === 'loading' || existing.status === 'ready')) return;
  if (existing && existing.status === 'error' && !force) return;
  state.sectionsByWorkoutId = { ...state.sectionsByWorkoutId, [workoutId]: { status: 'loading', data: null, error: null } };
  render();
  const started = Date.now();
  const result = await fetchWorkoutSections({
    baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete, workoutId,
  });
  if (handleUnauthorized(result)) return;
  const durationMs = Date.now() - started;
  if (result.ok) {
    log.info('sections.loaded', { athlete: identity.athlete, workout_id: workoutId, duration_ms: durationMs });
    state.sectionsByWorkoutId = { ...state.sectionsByWorkoutId, [workoutId]: { status: 'ready', data: result.data, error: null } };
  } else {
    log.warn('sections.load_failed', { athlete: identity.athlete, workout_id: workoutId, duration_ms: durationMs, error: result.error });
    state.sectionsByWorkoutId = { ...state.sectionsByWorkoutId, [workoutId]: { status: 'error', data: null, error: result.error } };
  }
  render();
}

function handleOpenSectionDrill(label) {
  const workout = openWorkout();
  if (!workout || !label || !hasRaceView(workout)) return;
  if (state.sectionDrill.open) {
    state.sectionDrill = { ...state.sectionDrill, label, lap: null };
  } else {
    state.sectionDrill = { open: true, scrollY: window.scrollY, label, mode: 'loss', lap: null };
    history.pushState({ sectionDrill: true }, '');
  }
  state.sectionNote = { label, draft: null, status: 'idle', error: null };
  state.mapView = null;
  log.info('race.section_opened', { athlete: athleteSlug(), workout_id: workout.id, section: label });
  render();
  loadSections(workout.id);
}

function handleCloseSectionDrill() {
  if (!state.sectionDrill.open) return; // avoids a redundant render on popstate re-entrancy
  const { scrollY } = state.sectionDrill;
  state.sectionDrill = { open: false, scrollY, label: null, mode: 'loss', lap: null };
  state.mapView = null;
  render();
  window.scrollTo(0, scrollY);
}

function requestCloseSectionDrill() {
  if (history.state?.sectionDrill) history.back();
  else handleCloseSectionDrill();
}

function handleDrillChoice(patch) {
  state.sectionDrill = { ...state.sectionDrill, ...patch };
  state.mapView = null;
  render();
}

/** Splits (or unsplits) a long section: POSTs the full desired splits map, then swaps the re-analysed
 * workout into the cache and drops the cached /sections trace (its sections changed). */
async function handleSectionSplit(label, isSplit) {
  const settings = state.settingsForm;
  const workout = openWorkout();
  if (!workout || !isConfigured(settings, state.identity) || state.raceUi.splitBusy) return;
  const splits = nextSplits(workout.analytics?.course_sectors?.splits ?? workout.section_splits, label, isSplit);
  state.raceUi = { ...state.raceUi, splitBusy: true, splitError: null };
  render();
  const result = await postWorkoutSectionSplits({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), workoutId: workout.id, splits,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('race.sections_split', { athlete: athleteSlug(), workout_id: workout.id, section: label, unsplit: isSplit });
    state.workoutHistory = {
      ...state.workoutHistory,
      data: state.workoutHistory.data.map((w) => (w.id === workout.id ? result.data : w)),
    };
    const rest = { ...state.sectionsByWorkoutId };
    delete rest[workout.id];
    state.sectionsByWorkoutId = rest;
    state.raceUi = { ...state.raceUi, splitBusy: false };
  } else {
    log.error('race.sections_split_failed', { athlete: athleteSlug(), workout_id: workout.id, section: label, error: result.error });
    state.raceUi = { ...state.raceUi, splitBusy: false, splitError: result.error };
  }
  render();
}

async function handleSaveSectionNote(label) {
  const settings = state.settingsForm;
  const workout = openWorkout();
  if (!workout || !isConfigured(settings, state.identity) || state.sectionNote.status === 'submitting') return;
  const text = (state.sectionNote.draft ?? workout.section_notes?.[label] ?? '').trim();
  state.sectionNote = { ...state.sectionNote, label, status: 'submitting', error: null };
  render();
  const result = await patchWorkout({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), workoutId: workout.id,
    payload: { section_notes: { [label]: text } },
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('race.section_note_saved', { athlete: athleteSlug(), workout_id: workout.id, section: label });
    state.workoutHistory = {
      ...state.workoutHistory,
      data: state.workoutHistory.data.map((w) => (w.id === workout.id
        ? { ...w, section_notes: { ...(w.section_notes || {}), [label]: text } } : w)),
    };
    state.sectionNote = { label, draft: null, status: 'saved', error: null };
  } else {
    log.error('race.section_note_failed', { athlete: athleteSlug(), workout_id: workout.id, section: label, error: result.error });
    state.sectionNote = { ...state.sectionNote, status: 'error', error: result.error };
  }
  render();
}

/** Back to the whole lap: clears the zoom and the sector selection. */
function resetCourseMap() {
  state.selectedSector = null;
  state.mapView = null;
  render();
}

/** Opens/closes the workout detail's read-only "Raw analysis" panel. Pure state flip -- the
 * panel renders from the workout already cached in state, so it needs no network. */
function handleToggleRawAnalysis() {
  state.rawAnalysisOpen = !state.rawAnalysisOpen;
  log.info('workout.raw_analysis_toggled', { athlete: athleteSlug(), workout_id: state.workoutDetailId, open: state.rawAnalysisOpen });
  render();
}

/** Expands the Training Dashboard feed's paginated "Show more" affordance
 * (Build 1's renderTrainingDashboardBody, shared by both surfaces) -- keyed
 * off which tab is actually visible so the one `dashboard:show-more`
 * action name works for both without either surface needing to know about
 * the other's state slice. One-way (sets true, never toggles back) -- see
 * the click-delegation comment at this action's case for why. */
function handleShowMoreDashboardFeed() {
  if (state.tab === 'roster') {
    state.roster.feedExpanded = true;
  } else {
    state.dashboardFeedExpanded = true;
  }
  log.info('dashboard.feed_show_more', { athlete: athleteSlug(), tab: state.tab });
  render();
}

/** Expands the training-load chart's narrative (views.js's
 * renderCtlAtlTsbNarrative, web/two-panel-load-chart's first-line
 * truncation) -- same "keyed off which tab is actually visible, one-way
 * expand" convention as handleShowMoreDashboardFeed just above. */
function handleShowMoreLoadNarrative() {
  if (state.tab === 'roster') {
    state.roster.narrativeExpanded = true;
  } else {
    state.loadNarrativeExpanded = true;
  }
  log.info('load_chart.narrative_show_more', { athlete: athleteSlug(), tab: state.tab });
  render();
}

/** Selects the training-load chart's time window (plan.js's
 * LOAD_CHART_WINDOW_OPTIONS) from one of the pill buttons' own `data-key`
 * ('season', or a decimal day count) -- see views.js's
 * renderLoadChartWindowControls for how each pill encodes its own option.
 * A shared app-level preference (see state.loadWindowDays's own doc
 * comment for why), so this one handler covers both the athlete's own
 * Dashboard tab and the coach roster's acting-as-athlete view without
 * needing to branch on state.tab the way the per-surface handlers above
 * do. */
function handleSelectLoadWindow(key) {
  const days = key === 'season' ? null : Number(key);
  if (!LOAD_CHART_WINDOW_OPTIONS.some((o) => o.days === days)) return;
  if (state.loadWindowDays === days) return;
  state.loadWindowDays = days;
  saveLoadWindowDays(days);
  log.info('load_chart.window_selected', { athlete: athleteSlug(), days: days ?? 'season' });
  render();
}

// Closes whichever detail view is open on a hardware/gesture back press.
// Deliberately does NOT call history.back()/pushState itself -- it's the
// *target* of a popstate that already happened, so doing either here would
// create a pushState/popstate loop. Each handler's own re-entrancy guard
// makes this safe to call unconditionally on every popstate, including ones
// unrelated to any detail view. These detail views live on different tabs
// (Log, Plan, roster, Resources) and are mutually exclusive in practice, but
// calling every closer unconditionally needs no extra bookkeeping to stay
// correct if that ever changes.
function handlePopState() {
  if (getOpenSheetKey()) {
    closeThreadSheetState();
    return;
  }
  if (state.sectionDrill.open) {
    handleCloseSectionDrill();
    return;
  }
  if (state.sectorOverlay.open) {
    handleCloseSectorOverlay();
    return;
  }
  handleCloseRaceDay();
  handleCloseHistoryDetail();
  handleCloseSessionDetail();
  handleCloseCoachWorkoutDetail();
  handleCloseCoachSessionDetail();
  handleCloseLibraryFile();
}

/** Clears a stale detail selection after a history refresh whose new data
 * no longer contains that workout id (e.g. it aged out past
 * HISTORY_DISPLAY_CAP) -- called from loadHistory right after
 * state.workoutHistory.data is replaced. */
function pruneDetailIdIfMissing(workouts) {
  if (state.workoutDetailId && !workouts.some((w) => w.id === state.workoutDetailId)) {
    state.workoutDetailId = null;
    closeWorkoutChat();
  }
}

// --- Embedded workout chat (detail view's "Ask your coach" section) --------
// Reuses the Coach tab's exact send/stream plumbing (chat.js reducers +
// api.js streamChat) against state.workoutChat instead of state.chat -- the
// reducers only touch `.messages` and spread the rest, so workoutId rides
// along untouched. Differences from the Coach tab, all deliberate:
// scoped via `workoutId` (backend injects that workout's full detail into
// context), never persisted (see state.workoutChat's comment), and no
// expert-mode toggle (a scoped "how did this workout go" thread is
// athlete-voice by definition).

let workoutChatAbortController = null;

function handleSendWorkoutChat() {
  const chat = state.workoutChat;
  if (!chat || isStreaming(chat)) return;
  const input = document.getElementById('workout-chat-input');
  const text = input?.value.trim();
  const draftKey = input?.dataset.draftKey;
  if (!text) return;

  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  const workoutId = chat.workoutId;
  const history = toApiHistory(chat.messages);
  state.workoutChat = appendUserMessage(chat, text);
  if (input) { input.value = ''; clearDraft(input.dataset.draftKey); }
  render();

  workoutChatAbortController = new AbortController();
  log.info('workout_chat.send', { athlete: athleteSlug(), workout_id: workoutId });

  streamChat({
    baseUrl: settings.baseUrl,
    token: settings.token,
    athlete: athleteSlug(),
    message: text,
    history,
    expertMode: false,
    workoutId,
    signal: workoutChatAbortController.signal,
    onEvent: (event) => {
      if (event.type === 'error' && event.status === 401) {
        handleSessionExpired();
        return;
      }
      // The detail (and its thread) may have closed mid-stream -- a late
      // event must not resurrect state or apply to a different workout's
      // fresh thread.
      if (!state.workoutChat || state.workoutChat.workoutId !== workoutId) return;
      state.workoutChat = applyStreamEvent(state.workoutChat, event);
      if (event.type === 'error') restoreDraftAfterFailure(draftKey, text);
      if (event.type === 'done' || event.type === 'refusal' || event.type === 'error') {
        log.info('workout_chat.turn_complete', { workout_id: workoutId, type: event.type });
      }
      // IDEA 016: ONLY on a clean 'done' -- the backend persisted the athlete's message and
      // the AI's reply onto Workout.chat_messages, so refetch and let the now-durable thread
      // replace this ephemeral overlay. Deliberately NOT done for 'refusal'/'error': the
      // athlete still needs to SEE that bubble (what went wrong), and refetching+clearing
      // here would wipe it the instant it appeared with nothing to show in its place -- a
      // real bug caught by this file's own e2e coverage (test_chat_error_response_shows_
      // error_bubble). The athlete's message may still have saved server-side even on an
      // error turn; that's picked up by the next ordinary refetch (reopening the detail, or
      // a poll tick), not urgent enough to risk clobbering the visible error.
      if (event.type === 'done') {
        loadHistory().then(() => {
          if (state.workoutChat && state.workoutChat.workoutId === workoutId) {
            state.workoutChat = { workoutId, messages: [] };
            render();
          }
        });
      }
      render();
    },
  });
}

/** IDEA 016: the athlete's own manual mute/unmute toggle for her workout's chat thread --
 * same underlying `Workout.chat_ai_muted` field the AI's own `set_workout_chat_muted` tool
 * and the coach's own toggle (`handleToggleRosterWorkoutChatMute` below) flip. Reuses the
 * existing `patchWorkout` (already allowlists `chat_ai_muted`, see routes/workouts.py). */
async function handleToggleWorkoutChatMute() {
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;
  const workoutId = state.workoutDetailId;
  const workout = state.workoutHistory.data.find((w) => w.id === workoutId);
  if (!workout) return;

  const muted = !workout.chat_ai_muted;
  const result = await patchWorkout({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), workoutId,
    payload: { chat_ai_muted: muted },
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('workout_chat.mute_toggled', { athlete: athleteSlug(), workout_id: workoutId, muted });
    loadHistory(); // refreshes so the toggle's own new state renders; calls render() itself
  } else {
    log.error('workout_chat.mute_toggle_failed', { athlete: athleteSlug(), workout_id: workoutId, error: result.error });
    render();
  }
}

/** The human coach's comment in one workout's chat thread (IDEA 016) -- no AI call, a plain
 * append via `postCoachWorkoutChatMessage`. Same "read the textarea by id, clear it, send"
 * shape as `handleSendWorkoutChat`'s athlete-side composer, but no streaming: the saved
 * message comes back directly in the response, so it's merged into local state immediately
 * rather than waiting on a refetch/poll tick. */
async function handleSendRosterWorkoutChatMessage() {
  if (state.roster.workoutChatSubmit.status === 'submitting') return;
  const input = document.getElementById('roster-workout-chat-input');
  const text = input?.value.trim();
  const draftKey = input?.dataset.draftKey;
  if (!text) return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;
  const athlete = state.roster.actingAsAthlete;
  const workoutId = state.roster.workoutDetailId;
  if (!athlete || !workoutId) return;

  state.roster.workoutChatSubmit = { status: 'submitting', error: null };
  if (input) { input.value = ''; clearDraft(input.dataset.draftKey); }
  render();
  log.info('roster.workout_chat_send', { athlete, workout_id: workoutId });

  const result = await postCoachWorkoutChatMessage({
    baseUrl: settings.baseUrl, token: settings.token, athlete, workoutId, body: text,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    const workout = state.roster.workouts.data.find((w) => w.id === workoutId);
    if (workout) workout.chat_messages = [...(workout.chat_messages || []), result.data];
    state.roster.workoutChatSubmit = { status: 'idle', error: null };
    log.info('roster.workout_chat_sent', { athlete, workout_id: workoutId });
  } else {
    log.error('roster.workout_chat_send_failed', { athlete, workout_id: workoutId, error: result.error });
    state.roster.workoutChatSubmit = { status: 'error', error: result.error };
    restoreDraftAfterFailure(draftKey, text);
  }
  render();
}

/** "Ask AI coach" in the coach's workout thread: runs the AI as the coach on this workout via the
 * coach chat route with a workout_id. The server persists the question and reply as coach-only;
 * `workout.coach_ask` is just the live overlay until the durable copy is refetched. */
let rosterWorkoutAskAbort = null;

function handleAskAiAboutRosterWorkout() {
  const input = document.getElementById('roster-workout-chat-input');
  const text = input?.value.trim();
  const draftKey = input?.dataset.draftKey;
  if (!text) return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;
  const athlete = state.roster.actingAsAthlete;
  const workoutId = state.roster.workoutDetailId;
  const workout = state.roster.workouts.data.find((w) => w.id === workoutId);
  if (!athlete || !workout || workout.coach_ask?.status === 'streaming') return;

  workout.coach_ask = { question: text, answer: '', status: 'streaming', error: null };
  if (input) { input.value = ''; clearDraft(input.dataset.draftKey); }
  render();
  log.info('roster.workout_ask_ai', { athlete, workout_id: workoutId });

  rosterWorkoutAskAbort = new AbortController();
  streamChat({
    baseUrl: settings.baseUrl,
    token: settings.token,
    athlete,
    endpoint: `/api/coach/athletes/${athlete}/chat`,
    message: text,
    history: [],
    expertMode: true,
    workoutId,
    signal: rosterWorkoutAskAbort.signal,
    onEvent: (event) => {
      if (event.type === 'error' && event.status === 401) {
        handleSessionExpired();
        return;
      }
      const ask = workout.coach_ask;
      if (!ask) return;
      if (event.type === 'text') ask.answer += event.text || '';
      if (event.type === 'refusal' || event.type === 'error') {
        workout.coach_ask = { ...ask, status: 'error', error: event.error || event.text || 'The AI coach could not answer.' };
        restoreDraftAfterFailure(draftKey, text);
        log.error('roster.workout_ask_ai_failed', { athlete, workout_id: workoutId, type: event.type });
      }
      if (event.type === 'done') {
        log.info('roster.workout_ask_ai_done', { athlete, workout_id: workoutId });
        // The server saved both sides as coach-only: refetch so the durable copy replaces the overlay.
        loadCoachWorkouts(athlete).then(() => {
          const fresh = state.roster.workouts.data.find((w) => w.id === workoutId);
          if (fresh) delete fresh.coach_ask;
          render();
        });
      }
      render();
    },
  });
}

/** The coach's own manual mute/unmute toggle -- immediate, deterministic, same underlying
 * field the athlete's own toggle and the AI tool flip (see `coach_set_workout_chat_muted`,
 * backend/app/routes/coach.py). */
async function handleToggleRosterWorkoutChatMute() {
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;
  const athlete = state.roster.actingAsAthlete;
  const workoutId = state.roster.workoutDetailId;
  if (!athlete || !workoutId) return;
  const workout = state.roster.workouts.data.find((w) => w.id === workoutId);
  if (!workout) return;

  const muted = !workout.chat_ai_muted;
  const result = await patchCoachWorkoutChatMuted({
    baseUrl: settings.baseUrl, token: settings.token, athlete, workoutId, muted,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    workout.chat_ai_muted = result.data.chat_ai_muted;
    log.info('roster.workout_chat_mute_toggled', { athlete, workout_id: workoutId, muted: workout.chat_ai_muted });
  } else {
    log.error('roster.workout_chat_mute_toggle_failed', { athlete, workout_id: workoutId, error: result.error });
  }
  render();
}

/** Shared "should loadHistory() fire right now?" check -- used both by
 * setTab's Log-tab branch (a real tab switch) and by the boot sequence at
 * the bottom of this file (the active tab already being 'log' on a fresh
 * page load, e.g. reopening the PWA -- see that call site's comment for
 * why setTab alone doesn't cover that case). Covers "never loaded yet"
 * (idle) and "let's retry" (a previous fetch errored), gated on `online`
 * too: history fetches only when configured *and* online -- offline just
 * shows whatever's already cached in state, or a quiet notice if nothing
 * is. */
/** The History tab's combined load status. It draws on two independent
 * fetches (workouts + plan), so it reports the worse of the two: an error in
 * either half means the feed on screen is incomplete and the athlete
 * deserves the retry affordance, and it's still "loading" while either is in
 * flight. Only "ready" once neither is pending or failed. */
function historyFeedStatus() {
  const statuses = [state.workoutHistory.status, state.plan.status];
  if (statuses.includes('error')) return 'error';
  if (statuses.includes('loading')) return 'loading';
  return 'ready';
}

// When the workout list last loaded successfully; read by refreshOnResume().
let historyLoadedAt = null;

/** Refetch workouts, plan and load when the app returns to the foreground with stale data. */
function refreshOnResume() {
  const configured = isConfigured(state.settingsForm, state.identity);
  if (!shouldRefreshOnResume({
    visible: document.visibilityState === 'visible', online: state.online, configured,
    lastLoadedAt: historyLoadedAt, now: Date.now(),
  })) return;
  log.info('app.resume_refresh', { athlete: state.identity?.athlete });
  historyLoadedAt = Date.now();  // claim the refresh now so focus + visibilitychange don't double-fire
  loadHistory();
  loadPlan();
  loadPlanLoad();
}

function shouldLoadHistoryNow() {
  return (state.workoutHistory.status === 'idle' || state.workoutHistory.status === 'error')
    && isConfigured(state.settingsForm, state.identity) && state.online;
}

async function loadHistory() {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) {
    state.workoutHistory = { status: 'idle', data: [], error: null };
    render();
    return;
  }

  state.workoutHistory = { status: 'loading', data: state.workoutHistory.data, error: null };
  render();

  const result = await listWorkouts({ baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete });
  if (handleUnauthorized(result)) return;
  if (result.ok && Array.isArray(result.data)) {
    // Keeps the FULL list in state; HISTORY_DISPLAY_CAP is applied at
    // render time by the Dashboard tab instead (see
    // renderTrainingDashboardBody). It used to be truncated here, which the
    // dashboard's skip derivation can't tolerate: matching a planned session
    // against a 20-workout window would report every older session as
    // skipped purely because its workout had fallen off the end (see
    // history.js's buildHistoryFeed note).
    const sorted = sortWorkoutsNewestFirst(result.data);
    log.info('history.loaded', { athlete: identity.athlete, count: sorted.length });
    state.workoutHistory = { status: 'ready', data: sorted, error: null };
    historyLoadedAt = Date.now();
    pruneDetailIdIfMissing(sorted);
  } else if (result.ok) {
    // Defensive: an unexpected (non-array) 2xx body shouldn't crash the
    // history section -- treat it the same as "nothing to show" rather than
    // throwing on the array-only helpers in workouts.js.
    log.warn('history.unexpected_response_shape', { athlete: identity.athlete });
    state.workoutHistory = { status: 'ready', data: [], error: null };
    pruneDetailIdIfMissing([]);
  } else {
    log.error('history.load_failed', { athlete: identity.athlete, error: result.error });
    state.workoutHistory = { status: 'error', data: state.workoutHistory.data, error: result.error };
  }
  render();
}

// --- Log tab: file upload (Phase 3 -- .fit/.tcx/.csv from the athlete's
// watch) -------------------------------------------------------------------
// Two-step design: this parses the file and pre-fills state.logForm as a
// *draft* (never saves); handleSubmitLog above does the actual save once
// the athlete has reviewed the fields, added RPE (never in the file), and
// clicked Save/Confirm. See api.js's uploadWorkoutFile and forms.js's
// logFormFromDraft for the two halves of that mapping.

async function handleLogFileSelected(file) {
  if (!file) return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }

  const lastDot = file.name.lastIndexOf('.');
  const ext = lastDot >= 0 ? file.name.slice(lastDot).toLowerCase() : '';
  if (!SUPPORTED_INGEST_EXTENSIONS.includes(ext)) {
    state.logIngest = {
      status: 'error',
      fileName: file.name,
      error: `Unsupported file type${ext ? ` "${ext}"` : ''} -- use .fit, .tcx, or .csv.`,
    };
    log.warn('log.file_unsupported_type', { athlete: athleteSlug(), ext });
    render();
    return;
  }

  state.logIngest = { status: 'uploading', fileName: file.name, error: null };
  render();
  // Filename isn't logged (an athlete-chosen filename can carry PII, e.g.
  // "Renee_swim.fit") -- only the extension and size, per the global
  // logging standard's "never log secrets or PII."
  log.info('log.file_upload_start', { athlete: athleteSlug(), ext, size_bytes: file.size });

  const result = await uploadWorkoutFile({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), file,
  });

  if (handleUnauthorized(result)) return;
  if (result.ok) {
    const draft = result.data;
    log.info('log.file_parsed', {
      athlete: athleteSlug(),
      source: draft.source,
      sport: draft.sport,
      distance_m: draft.distance_m,
      warning_count: (draft.warnings || []).length,
    });
    state.logForm = logFormFromDraft(draft, state.logForm);
    state.logIngest = { status: 'ready', fileName: file.name, error: null };
  } else {
    log.error('log.file_parse_failed', { athlete: athleteSlug(), error: result.error });
    state.logIngest = { status: 'error', fileName: file.name, error: result.error };
  }
  render();
}

// --- Profile edit (Settings tab section) --------------------------------------
// Self-service profile editing (Phase 2.5): GET /api/athlete prefills the
// form the moment the Settings tab is opened (or becomes configured), PATCH
// saves it. Lazy-loaded the same way loadPlan() is -- see setTab() below --
// rather than eagerly fetched on every identity/settings change.

async function loadProfile() {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) {
    state.profileLoad = { status: 'idle', error: null };
    render();
    return;
  }

  state.profileLoad = { status: 'loading', error: null };
  render();

  const result = await getAthlete({ baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('profile.loaded', { athlete: identity.athlete });
    state.profileForm = profileFormFromAthlete(result.data);
    state.profileLoad = { status: 'ready', error: null };
  } else {
    log.error('profile.load_failed', { athlete: identity.athlete, error: result.error });
    state.profileLoad = { status: 'error', error: result.error };
  }
  render();
}

// --- Feedback tab (durable feedback log) ---------------------------------------

async function loadFeedback() {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) {
    state.feedbackEntries = { status: 'idle', data: [] };
    render();
    return;
  }

  state.feedbackEntries = { status: 'loading', data: state.feedbackEntries.data };
  render();

  const result = await listFeedback({ baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('feedback.list_loaded', { athlete: identity.athlete, count: result.data.length });
    state.feedbackEntries = { status: 'ready', data: result.data };
  } else {
    log.error('feedback.list_load_failed', { error: result.error });
    state.feedbackEntries = { status: 'error', data: [] };
  }
  render();
}

/** Race-debrief history -- reads `race_debriefs` off the same full-profile
 * response `getAthlete` already serves for the Settings tab (see api.js),
 * so this needs no new endpoint. Same status shape/reasoning as
 * loadFeedback just above. */
async function loadRaceDebriefs() {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) {
    state.raceDebriefs = { status: 'idle', data: [] };
    render();
    return;
  }

  state.raceDebriefs = { status: 'loading', data: state.raceDebriefs.data };
  render();

  const result = await getAthlete({ baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    const debriefs = Array.isArray(result.data?.race_debriefs) ? result.data.race_debriefs : [];
    log.info('race_debriefs.loaded', { athlete: identity.athlete, count: debriefs.length });
    state.raceDebriefs = { status: 'ready', data: debriefs };
  } else {
    log.error('race_debriefs.load_failed', { athlete: identity.athlete, error: result.error });
    state.raceDebriefs = { status: 'error', data: [] };
  }
  render();
}

/** Same "not tab-gated, load on demand from whichever surface asks for it
 * first" convention as maybeLoadFeedback -- called from handleOpenHistoryDetail
 * (the race activity's own detail view) and handleOpenSessionDetail. */
function maybeLoadRaceDebriefs() {
  if (!isConfigured(state.settingsForm, state.identity)) return;
  if (state.raceDebriefs.status === 'loading' || state.raceDebriefs.status === 'ready') return;
  loadRaceDebriefs();
}

/** GPS-lap/race-phase pacing for one bike workout (Andrew, 2026-09-22: visible
 * directly on the race activity's own detail view). Lazy, per-workout, real
 * compute -- only fires for a bike race or a plan-matched ride (`shouldLoadPacing`), once per workout id (a
 * cached error is NOT retried automatically -- most "error" cases here are
 * "not actually analyzable", e.g. no series data, so refetching on every
 * open would just repeat the same 422 -- see renderRaceAnalysisSection's own
 * retry affordance for the athlete-initiated path back in). */
function maybeLoadPacing(workout) {
  if (!shouldLoadPacing(workout, state.plan.data?.weeks)) return;
  if (!isConfigured(state.settingsForm, state.identity)) return;
  const existing = state.pacingByWorkoutId[workout.id];
  if (existing && (existing.status === 'loading' || existing.status === 'ready' || existing.status === 'error')) return;
  loadPacing(workout.id);
}

async function loadPacing(workoutId) {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) return;

  state.pacingByWorkoutId = { ...state.pacingByWorkoutId, [workoutId]: { status: 'loading', data: null, error: null } };
  render();

  const result = await fetchWorkoutPacing({
    baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete, workoutId,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('pacing.loaded', { athlete: identity.athlete, workout_id: workoutId });
    state.pacingByWorkoutId = { ...state.pacingByWorkoutId, [workoutId]: { status: 'ready', data: result.data, error: null } };
  } else {
    log.warn('pacing.load_failed', { athlete: identity.athlete, workout_id: workoutId, error: result.error });
    state.pacingByWorkoutId = { ...state.pacingByWorkoutId, [workoutId]: { status: 'error', data: null, error: result.error } };
  }
  render();
}

// Triggers loadProfile() only when it's actually useful: on the Settings tab,
// backend+identity configured, and not already loading/loaded. Safe to call
// from anywhere (identity resolution, settings save, tab switch) without
// double-fetching or fetching while the athlete is looking at another tab.
function maybeLoadProfile() {
  // Resources needs the profile too: its Bike geometry entry shows only for athletes with bike as a sport.
  if (state.tab !== 'settings' && state.tab !== 'resources') return;
  if (!isConfigured(state.settingsForm, state.identity)) return;
  if (state.profileLoad.status === 'loading' || state.profileLoad.status === 'ready') return;
  loadProfile();
}

/** Coach-mode Q&A build: unlike `maybeLoadProfile`/`maybeLoadGrants` above,
 * this is NOT gated on which tab is active -- the athlete's own Feedback
 * list (`state.feedbackEntries`) now also backs the Ask-the-coach section on
 * BOTH the Plan tab's session detail and the Dashboard tab's workout detail
 * (views.js's renderAskCoachSection call sites), so it needs to load
 * lazily on demand from whichever of those two surfaces asks for it first.
 * Called from handleOpenSessionDetail/handleOpenHistoryDetail -- same
 * "never loaded yet, or let's retry" idle/error gate as every other
 * maybeLoad* helper in this file. */
function maybeLoadFeedback() {
  if (!isConfigured(state.settingsForm, state.identity)) return;
  if (state.feedbackEntries.status === 'loading' || state.feedbackEntries.status === 'ready') return;
  loadFeedback(); // calls render() itself
}

// --- Resources tab (research library review, web/resources-tab-library-review) ---
// Cards + one lazily-opened topic file, both cached in localStorage so the
// last-fetched content is still readable offline -- see loadLibraryCards/
// handleOpenLibraryFile below.

const LIBRARY_CARDS_CACHE_KEY = 'swimcoach_library_cards_cache';
const LIBRARY_FILES_CACHE_KEY = 'swimcoach_library_files_cache';

function loadCachedLibraryCards() {
  try {
    const raw = localStorage.getItem(LIBRARY_CARDS_CACHE_KEY);
    const parsed = raw ? JSON.parse(raw) : null;
    return Array.isArray(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function saveCachedLibraryCards(cards) {
  try {
    localStorage.setItem(LIBRARY_CARDS_CACHE_KEY, JSON.stringify(cards));
  } catch {
    // ignore -- localStorage unavailable (private mode quota, etc.)
  }
}

function loadCachedLibraryFile(name) {
  try {
    const raw = localStorage.getItem(LIBRARY_FILES_CACHE_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return typeof parsed?.[name] === 'string' ? parsed[name] : null;
  } catch {
    return null;
  }
}

function saveCachedLibraryFile(name, content) {
  try {
    const raw = localStorage.getItem(LIBRARY_FILES_CACHE_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    parsed[name] = content;
    localStorage.setItem(LIBRARY_FILES_CACHE_KEY, JSON.stringify(parsed));
  } catch {
    // ignore -- localStorage unavailable (private mode quota, etc.)
  }
}

/** Fetches the review-card list, falling back to whatever was cached from
 * the last successful fetch when offline -- offline shows the last-known
 * cards read-only rather than an empty/error state (see
 * renderResourcesTab's offline notice for the accompanying UI). */
async function loadLibraryCards() {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) {
    state.libraryCards = { status: 'idle', data: [], error: null };
    render();
    return;
  }

  if (!state.online) {
    const cached = loadCachedLibraryCards();
    state.libraryCards = cached
      ? { status: 'ready', data: cached, error: null }
      : { status: 'error', data: [], error: 'Offline, and nothing cached yet.' };
    render();
    return;
  }

  state.libraryCards = { status: 'loading', data: state.libraryCards.data, error: null };
  render();

  const result = await listLibraryCards({ baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('library.cards_loaded', { athlete: identity.athlete, count: result.data.length });
    state.libraryCards = { status: 'ready', data: result.data, error: null };
    saveCachedLibraryCards(result.data);
  } else {
    log.error('library.cards_load_failed', { error: result.error });
    const cached = loadCachedLibraryCards();
    state.libraryCards = cached
      ? { status: 'ready', data: cached, error: null }
      : { status: 'error', data: [], error: result.error };
  }
  render();
}

function handleSetLibrarySort(sort) {
  if (!sort || sort === state.librarySort) return;
  state.librarySort = sort;
  saveLibrarySort(sort);
  log.info('library.sort_changed', { sort });
  render();
}

function handleSetLibraryFilter(filter) {
  if (!filter || filter === state.libraryFilter) return;
  state.libraryFilter = filter;
  log.info('library.filter_changed', { filter });
  render();
}

/** Opens the "read full section" view for one topic file -- fetches it if
 * not already cached (offline: cache-only, same fallback posture as
 * loadLibraryCards). Two entry points, two scroll behaviors (web/
 * resources-hotfix fix 2 -- was a gap before this fix, the view just landed
 * wherever the window happened to be scrolled): the Research library list's
 * card (renderLibraryCard) never passes `anchor`, so this scrolls straight
 * to the top of the file, same as handleOpenSessionDetail's scrollToTop().
 * An Approvals card (renderApprovalCard) DOES pass `anchor` (its own
 * heading -- the specific to-be-reviewed section), so instead of jumping to
 * the top this waits for the file to finish loading and scrolls to that
 * heading -- see the anchor-gated effect in render() below
 * (scrollToLibrarySectionAnchor), which fires once state.libraryFile is
 * 'ready'. */
async function handleOpenLibraryFile(name, anchor) {
  if (!name) return;
  state.libraryOpenFile = { name, anchor: anchor || null };
  if (!anchor) scrollToTop();
  // Pushes an in-app history entry so hardware/gesture back (a `popstate`,
  // handled by handlePopState) closes the detail back to the Resources tile
  // list instead of navigating the PWA away entirely -- web/resources-hotfix
  // fix 3, exactly the same pushState/popstate/re-entrancy-guard shape as
  // handleOpenSessionDetail/handleOpenCoachWorkoutDetail (this view had no
  // history entry at all before this fix).
  history.pushState({ libraryDetail: name }, '');
  const settings = state.settingsForm;
  const identity = state.identity;

  if (!state.online) {
    const cached = loadCachedLibraryFile(name);
    state.libraryFile = cached
      ? { status: 'ready', data: { file: name, content: cached }, error: null }
      : { status: 'error', data: null, error: 'Offline, and this file is not cached yet.' };
    render();
    return;
  }

  state.libraryFile = { status: 'loading', data: null, error: null };
  render();

  const result = await fetchLibraryFile({ baseUrl: settings.baseUrl, token: settings.token, athlete: identity.athlete, name });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('library.file_loaded', { athlete: identity.athlete, file: name });
    state.libraryFile = { status: 'ready', data: result.data, error: null };
    saveCachedLibraryFile(name, result.data.content);
  } else {
    log.error('library.file_load_failed', { file: name, error: result.error });
    const cached = loadCachedLibraryFile(name);
    state.libraryFile = cached
      ? { status: 'ready', data: { file: name, content: cached }, error: null }
      : { status: 'error', data: null, error: result.error };
  }
  render();
}

function handleCloseLibraryFile() {
  if (!state.libraryOpenFile) return; // avoids a redundant render on popstate re-entrancy
  state.libraryOpenFile = null;
  state.libraryFile = { status: 'idle', data: null, error: null };
  render();
}

/** Accept/flag a card ("Needs review" filter, admin-only -- server-side
 * enforced regardless of what the client shows). Optimistic (web/
 * review-fixes-chart-scale fix 2): on success, the ONE affected card is
 * updated in place from the review response itself -- no refetch, so
 * there's nothing for a flaky connection to fail on right after a
 * decision that already succeeded. The response already carries
 * everything `review_state` needs: the decision, and the hash the server
 * computed it against (compared against this card's own `content_hash`,
 * fetched moments earlier in the same list). */
async function handleSubmitLibraryReview(decision, file, section, contentHash) {
  if (!file || !section) return;
  const key = `${file}#${section}`;
  if (state.libraryReviewSubmit.status === 'submitting') return;
  if (!state.online) return; // Approvals buttons are disabled offline; defensive no-op.

  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) return;

  const note = (state.libraryReviewDrafts[key] || '').trim();
  if (decision === 'flagged' && !note) {
    state.libraryReviewSubmit = { status: 'error', error: 'Add a note before flagging.', key };
    render();
    return;
  }

  state.libraryReviewSubmit = { status: 'submitting', error: null, key };
  render();
  log.info('library.review_submit', { athlete: identity.athlete, file, section, decision });

  const result = await submitLibraryReview({
    baseUrl: settings.baseUrl,
    token: settings.token,
    athlete: identity.athlete,
    file,
    section,
    contentHash,
    decision,
    note: decision === 'flagged' ? note : undefined,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('library.review_submit_success', { athlete: identity.athlete, file, section, decision });
    state.libraryReviewSubmit = { status: 'success', error: null, key };
    delete state.libraryReviewDrafts[key];
    const card = state.libraryCards.data.find((c) => c.file === file && c.section === section);
    if (card) {
      card.latest_review = result.data;
      if (decision === 'accepted' && result.data.content_hash === card.content_hash) {
        card.review_state = 'accepted';
      } else if (decision === 'flagged') {
        card.review_state = 'flagged';
      }
      // else: an accept whose hash no longer matches (section changed out
      // from under this submit) leaves review_state at its prior
      // marker-based value -- same fallback GET /api/library/cards itself
      // applies, never displayed as a false "accepted".
    }
    saveCachedLibraryCards(state.libraryCards.data);
    render();
  } else {
    log.error('library.review_submit_failed', { file, section, error: result.error });
    state.libraryReviewSubmit = { status: 'error', error: result.error, key };
    render();
  }
}

// --- Bike geometry (Resources > Bike geometry) -----------------------------------------------
// Typing never re-renders (it would drop the keyboard): inputs write into state.bikeFit.form and
// the local draft; focus swaps just the diagram panel. Only saving, comparing and the bike-type
// select (which changes the lateral defaults) call render().

// Bike geometry is for athletes with bike as a sport (profile.sports; unset means swim-only).
// Not gated by role or isLibraryAdmin: that flag only controls the Resources library section.
function athleteHasBike() {
  return !!state.profileForm.sports?.includes('bike');
}

function handleOpenBikeFit() {
  const slug = athleteSlug();
  const bf = state.bikeFit;
  bf.open = true;
  bf.form = loadBikeFitDraft(slug) || createBikeFitForm({ today: localIsoDate() });
  if (!bf.form.date) bf.form = setBikeFitField(bf.form, 'date', localIsoDate());
  bf.formErrors = [];
  bf.focus = null;
  bf.submit = { status: 'idle', message: null };
  log.info('bikefit.open', { athlete: slug });
  render();
  loadBikeFit();
}

async function loadBikeFit() {
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;
  const bf = state.bikeFit;
  bf.load = { status: 'loading', error: null };
  render();
  const result = await listBikeFit({ baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug() });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    bf.snapshots = result.data.snapshots;
    bf.setupNotes = result.data.setup_notes || [];
    bf.limits = result.data.limits;
    bf.load = { status: 'ready', error: null };
    log.info('bikefit.loaded', { athlete: athleteSlug(), count: bf.snapshots.length });
  } else {
    bf.load = { status: 'error', error: result.error };
    log.error('bikefit.load_failed', { athlete: athleteSlug(), error: result.error });
  }
  render();
}

function handleBikeFitInput(field, value) {
  const bf = state.bikeFit;
  if (field === 'bikeType') {
    bf.form = setBikeType(bf.form, value);
    saveBikeFitDraft(athleteSlug(), bf.form);
    render();
    return;
  }
  bf.form = setBikeFitField(bf.form, field, value);
  saveBikeFitDraft(athleteSlug(), bf.form);
}

function onBikeFitFocusIn(e) {
  const el = e.target;
  if (el?.dataset?.form !== 'bikefit' || !el.dataset.field) return;
  state.bikeFit.focus = el.dataset.field;
  refreshDiagram(appEl, state.bikeFit.form.bikeType, state.bikeFit.focus);
}

function handleResetBikeFitDraft() {
  const bf = state.bikeFit;
  clearBikeFitDraft(athleteSlug());
  bf.form = createBikeFitForm({ bikeType: bf.form.bikeType, today: localIsoDate() });
  bf.formErrors = [];
  bf.submit = { status: 'idle', message: null };
  render();
}

async function handleSaveBikeFit() {
  const bf = state.bikeFit;
  if (bf.submit.status === 'submitting') return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;
  const checked = serializeBikeFit(bf.form);
  if (!checked.ok) {
    bf.formErrors = checked.errors;
    render();
    return;
  }
  bf.formErrors = [];
  bf.submit = { status: 'submitting', message: null };
  render();
  log.info('bikefit.save', { athlete: athleteSlug(), bike_type: bf.form.bikeType });
  const result = await saveBikeFit({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), payload: checked.payload,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    clearBikeFitDraft(athleteSlug());
    bf.snapshots = [...bf.snapshots, result.data];
    bf.selectedId = result.data.id;
    bf.form = createBikeFitForm({ bikeType: bf.form.bikeType, today: localIsoDate() });
    bf.submit = { status: 'success', message: null };
    bf.compare = { ...bf.compare, status: 'idle', data: null, a: bf.compare.a || result.data.id, b: bf.compare.b || result.data.id };
    log.info('bikefit.saved', { athlete: athleteSlug(), snapshot_id: result.data.id });
  } else {
    bf.submit = { status: 'error', message: result.error };
    log.error('bikefit.save_failed', { athlete: athleteSlug(), error: result.error });
  }
  render();
  if (result.ok) document.querySelector('[data-results]')?.scrollIntoView({ block: 'start' });
}

async function handleRetireBikeFit(id, retired) {
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;
  const result = await retireBikeFit({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), id, retired,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    state.bikeFit.snapshots = state.bikeFit.snapshots.map((s) => (s.id === id ? result.data : s));
    log.info('bikefit.retire_set', { athlete: athleteSlug(), snapshot_id: id, retired });
  } else {
    log.error('bikefit.retire_failed', { athlete: athleteSlug(), error: result.error });
    state.bikeFit.load = { status: 'error', error: result.error };
  }
  render();
}

async function handleCompareBikeFit() {
  const bf = state.bikeFit;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;
  const { a, b } = bf.compare;
  if (!a || !b) return;
  bf.compare = { ...bf.compare, status: 'loading', error: null };
  render();
  const result = await compareBikeFit({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), a, b,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    bf.compare = { ...bf.compare, status: 'ready', data: result.data, error: null };
    log.info('bikefit.compared', { athlete: athleteSlug() });
  } else {
    bf.compare = { ...bf.compare, status: 'error', data: null, error: result.error };
    log.error('bikefit.compare_failed', { athlete: athleteSlug(), error: result.error });
  }
  render();
}

async function handleSubmitProfile() {
  if (state.profileSubmit.status === 'submitting') return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  const payload = serializeProfileForm(state.profileForm);
  state.profileSubmit = { status: 'submitting', message: null };
  render();
  log.info('profile.submit', { athlete: athleteSlug() });

  const result = await patchAthlete({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), payload,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('profile.submit_success', { athlete: athleteSlug() });
    state.profileForm = profileFormFromAthlete(result.data);
    state.profileSubmit = { status: 'success', message: 'Saved.' };
  } else {
    log.error('profile.submit_failed', { athlete: athleteSlug(), error: result.error });
    state.profileSubmit = { status: 'error', message: result.error };
  }
  render();
}

// --- Ask-the-coach Q&A (coach-mode Q&A build) -------------------------------
// The Plan tab's session detail and the Dashboard tab's workout detail each
// call POST /api/feedback/questions through a different linkage (session
// date+sport vs. workout_id -- see api.js's askAboutSession/askAboutWorkout),
// but otherwise share the exact same submit/render shape as
// handleSubmitFeedback above. `state.askCoachForm`/`state.askCoachSubmit`
// are shared across both call sites (see createAskCoachForm's doc comment)
// -- onAppClick's `ask-coach:submit` case branches on which detail view is
// actually open (state.tab + planSessionDetailId/workoutDetailId) to route
// to the right one of these two, same "branch on state, not a second action
// name" convention `session:open`'s click-dispatch case already uses.


// --- Thread sheet + planned-session thread -----------------------------------------------------
// A workout's or planned session's chat opens in a full-screen sheet (views.js
// renderThreadSheetShell). Opening pushes a history entry so the device back button closes the
// sheet (handlePopState); the page scroll is remembered and restored on close.

let sheetPageScrollY = 0;

function handleOpenThreadSheet(key) {
  if (!key || getOpenSheetKey()) return;
  sheetPageScrollY = window.scrollY;
  setOpenSheetKey(key);
  history.pushState({ threadSheet: key }, '');
  log.info('thread_sheet.opened', { athlete: athleteSlug(), key });
  render();
}

/** Back/Esc/x all arrive here via history.back() -> popstate. */
function closeThreadSheetState() {
  setOpenSheetKey(null);
  render();
  window.scrollTo(0, sheetPageScrollY);
  log.info('thread_sheet.closed', { athlete: athleteSlug() });
}

/** The thread slice to render for `sessionId` (an empty loading one until it is opened). */
function sessionThreadFor(sessionId) {
  return state.sessionThread.sessionId === sessionId
    ? state.sessionThread
    : { ...createThreadState(), sessionId, status: 'loading' };
}

function sessionThreadKey(id) {
  return `session:${id}`;
}

function openSessionThread(id) {
  state.sessionThread = {
    ...createThreadState(), sessionId: id, status: 'loading', messages: loadCachedThread(sessionThreadKey(id)),
  };
  refreshSessionThread();
}

async function refreshSessionThread() {
  const athlete = athleteSlug();
  const ctx = conversationRequestContext();
  const id = state.sessionThread.sessionId;
  if (!athlete || !ctx || !id) return;
  let result;
  try {
    result = await fetchSessionThread({ ...ctx, athlete, sessionId: id });
  } catch (err) {
    log.error('session_thread.refresh_threw', { error: err.message });
    result = { ok: false, error: "Couldn't load this chat." };
  }
  if (handleUnauthorized(result)) return;
  if (state.sessionThread.sessionId !== id) return; // another session was opened meanwhile
  if (!result.ok) {
    log.warn('session_thread.refresh_failed', { error: result.error });
    state.sessionThread = {
      ...state.sessionThread, status: state.sessionThread.messages.length ? 'ready' : 'error', error: result.error,
    };
    render();
    return;
  }
  const { thread, changed } = applyThreadPayload(state.sessionThread, result.data);
  state.sessionThread = thread;
  saveCachedThread(sessionThreadKey(id), thread.messages);
  if (changed) render();
}

async function handleSendSessionThread() {
  const thread = state.sessionThread;
  const id = state.planSessionDetailId;
  const athlete = athleteSlug();
  if (!id || thread.sessionId !== id || thread.sending || !state.online || !athlete) return;
  const text = thread.draft.trim();
  if (!text) return;
  const ctx = conversationRequestContext();
  if (!ctx) {
    state.tab = 'settings';
    saveActiveTab(state.tab);
    render();
    return;
  }
  const session = findSessionById(state.plan.data?.weeks || [], id);

  state.sessionThread = { ...thread, draft: '', sending: true, pending: text, stream: null, error: null };
  sheetScrolls['session-thread-messages'].pinNext();
  render();
  log.info('session_thread.send', { athlete, session_id: id });

  let failure = null;
  await streamChat({
    ...ctx, athlete, message: text, history: [], expertMode: false, sessionId: id,
    onEvent: (event) => {
      if (event.type === 'error') {
        if (event.status === 401) {
          handleSessionExpired();
          return;
        }
        failure = event;
      } else if (event.type === 'text') {
        const hadStream = Boolean(state.sessionThread.stream);
        state.sessionThread = { ...state.sessionThread, stream: (state.sessionThread.stream || '') + (event.text || '') };
        patchSessionStream(hadStream);
      }
    },
  });
  if (!state.identity) return; // the session expired mid-stream

  // An error WITH a status means nothing was saved (cap, validation): give the text back. One
  // without (a dropped stream) means the message already persisted; the refetch shows it.
  const unsent = failure && failure.status !== undefined;
  state.sessionThread = {
    ...state.sessionThread, sending: false, pending: null, stream: null,
    draft: unsent && !state.sessionThread.draft ? text : state.sessionThread.draft,
    error: failure ? failure.error : null,
  };
  if (failure) log.error('session_thread.send_failed', { athlete, error: failure.error });
  render();
  await refreshSessionThread();
  // The coach may have rewritten this very session while answering: reload the plan and keep the
  // detail open (a patch keeps session ids; a full regenerate does not, so re-find by date+sport).
  if (session) {
    await loadPlan();
    reopenSessionDetail(session);
  }
}

/** A streamed delta only changes the in-flight bubble: patch it in place (the first delta, which
 * creates the bubble, takes a full render) so the sheet is not rebuilt per delta. */
function patchSessionStream(hadStream) {
  const list = document.getElementById('session-thread-messages');
  const row = list && list.querySelector('[data-stream-row] .chat-md');
  if (!hadStream || !row) {
    render();
    return;
  }
  sheetScrolls['session-thread-messages'].contentChanged(() => {
    row.innerHTML = renderChatMarkdown(state.sessionThread.stream);
  });
}

async function handleToggleSessionThreadMute() {
  const thread = state.sessionThread;
  const athlete = athleteSlug();
  const ctx = conversationRequestContext();
  if (!thread.sessionId || !athlete || !ctx) return;
  const result = await patchSessionThreadMuted({ ...ctx, athlete, sessionId: thread.sessionId, muted: !thread.muted });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    state.sessionThread = { ...state.sessionThread, muted: result.data.ai_muted };
    log.info('session_thread.mute_toggled', { athlete, muted: result.data.ai_muted });
  } else {
    log.error('session_thread.mute_toggle_failed', { athlete, error: result.error });
    state.sessionThread = { ...state.sessionThread, error: result.error };
  }
  render();
}

/** After a plan reload, point the open session detail back at the same (date, sport, kind) session
 * if its id changed (pruneSessionDetailIdIfMissing clears the id when it vanished). */
function reopenSessionDetail(previous) {
  if (state.planSessionDetailId) return;
  for (const week of state.plan.data?.weeks || []) {
    const match = (week.sessions || []).find(
      (s) => s.date === previous.date && s.sport === previous.sport && (s.kind || null) === (previous.kind || null),
    );
    if (match) {
      state.planSessionDetailId = match.id;
      openSessionThread(match.id);
      render();
      return;
    }
  }
}

async function handleSubmitAskCoachForWorkout() {
  if (state.askCoachSubmit.status === 'submitting') return;
  const id = state.workoutDetailId;
  if (!id) return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  const body = (state.askCoachForm.body || '').trim();
  if (!body) {
    state.askCoachSubmit = { status: 'error', error: 'Ask something first.' };
    render();
    return;
  }

  state.askCoachSubmit = { status: 'submitting', error: null };
  render();
  log.info('ask_coach.submit', { athlete: athleteSlug(), scope: 'workout', workout_id: id });

  const result = await askAboutWorkout({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), workoutId: id, body,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('ask_coach.submit_success', { athlete: athleteSlug(), scope: 'workout' });
    state.askCoachForm = createAskCoachForm();
    state.askCoachSubmit = createAskCoachSubmit();
    // Same optimistic-prepend reasoning as handleSubmitAskCoachForSession.
    state.feedbackEntries = {
      ...state.feedbackEntries,
      data: [result.data, ...state.feedbackEntries.data],
    };
    loadPlan(); // the coach may have changed the plan while answering
  } else {
    log.error('ask_coach.submit_failed', { athlete: athleteSlug(), scope: 'workout', error: result.error });
    state.askCoachSubmit = { status: 'error', error: result.error };
  }
  render();
}

// --- Coach mode (Phase 1): roster (My Athletes tab) + grants (Settings) ---
// See backend/app/routes/coach.py & grants.py. Two wholly separate access
// modes: the roster loaders below hit the coach-side routes (path-segment-
// scoped, resolved server-side from the caller's own coach_for -- NEVER
// athleteSlug(), which is the SELF-access helper), while the grants loaders
// hit the athlete-self-access routes (?athlete=<own slug> via athleteSlug()
// -- the athlete-side "who can coach me" view surfaced in Settings).

async function loadCoachedAthletes() {
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) {
    state.roster.athletes = { status: 'idle', data: [], error: null };
    render();
    return;
  }

  state.roster.athletes = { status: 'loading', data: state.roster.athletes.data, error: null };
  render();

  const result = await listCoachedAthletes({ baseUrl: settings.baseUrl, token: settings.token });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('roster.athletes_loaded', { count: result.data.length });
    state.roster.athletes = { status: 'ready', data: result.data, error: null };
  } else {
    log.error('roster.athletes_load_failed', { error: result.error });
    state.roster.athletes = { status: 'error', data: [], error: result.error };
  }
  render();
}

async function loadCoachWorkouts(slug) {
  const settings = state.settingsForm;
  if (!slug || !isConfigured(settings, state.identity)) {
    state.roster.workouts = { status: 'idle', data: [], error: null };
    render();
    return;
  }

  state.roster.workouts = { status: 'loading', data: state.roster.workouts.data, error: null };
  render();

  const result = await fetchCoachWorkouts({ baseUrl: settings.baseUrl, token: settings.token, athlete: slug });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('roster.workouts_loaded', { athlete: slug, count: result.data.length });
    state.roster.workouts = { status: 'ready', data: result.data, error: null };
  } else {
    log.error('roster.workouts_load_failed', { athlete: slug, error: result.error });
    state.roster.workouts = { status: 'error', data: [], error: result.error };
  }
  render();
}

async function loadCoachFeedback(slug) {
  const settings = state.settingsForm;
  if (!slug || !isConfigured(settings, state.identity)) {
    state.roster.feedback = { status: 'idle', data: [], error: null };
    render();
    return;
  }

  state.roster.feedback = { status: 'loading', data: state.roster.feedback.data, error: null };
  render();

  const result = await fetchCoachFeedback({ baseUrl: settings.baseUrl, token: settings.token, athlete: slug });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('roster.feedback_loaded', { athlete: slug, count: result.data.length });
    state.roster.feedback = { status: 'ready', data: result.data, error: null };
  } else {
    log.error('roster.feedback_load_failed', { athlete: slug, error: result.error });
    state.roster.feedback = { status: 'error', data: [], error: result.error };
  }
  render();
}

/** Fetches GET /api/coach/athletes/<slug>/health-status -- the acted-as
 * athlete's full health-status history (backend/health-status-record
 * build). Same {status, data, error} fetch-lifecycle shape as
 * `loadCoachFeedback` just above. */
async function loadCoachHealthStatus(slug) {
  const settings = state.settingsForm;
  if (!slug || !isConfigured(settings, state.identity)) {
    state.roster.healthStatus = { status: 'idle', data: [], error: null };
    render();
    return;
  }

  state.roster.healthStatus = { status: 'loading', data: state.roster.healthStatus.data, error: null };
  // Snapshot the version BEFORE awaiting -- see healthStatusVersion's own
  // doc comment above for the race this guards against.
  const startedAtVersion = state.roster.healthStatusVersion;
  render();

  const result = await fetchCoachHealthStatus({ baseUrl: settings.baseUrl, token: settings.token, athlete: slug });
  if (handleUnauthorized(result)) return;
  if (state.roster.healthStatusVersion !== startedAtVersion) {
    // A submit/resolve mutated state.roster.healthStatus.data while this
    // GET was in flight -- that local state is already more current (and
    // already durably saved server-side) than this response's snapshot,
    // so applying it now would silently undo a real, successful action.
    log.info('roster.health_status_load_discarded_stale', { athlete: slug });
    return;
  }
  if (result.ok) {
    log.info('roster.health_status_loaded', { athlete: slug, count: result.data.length });
    state.roster.healthStatus = { status: 'ready', data: result.data, error: null };
  } else {
    log.error('roster.health_status_load_failed', { athlete: slug, error: result.error });
    state.roster.healthStatus = { status: 'error', data: [], error: result.error };
  }
  render();
}

/** Submits the coach's "log a new health status" form (state.roster.
 * healthStatusForm) via POST /api/coach/athletes/<slug>/health-status. On
 * success, prepends the new entry to the loaded history (most-recent-first,
 * matching the GET route's own ordering) and clears the form draft --
 * same "patch state.roster.X.data locally instead of a full refetch"
 * convention `handleSubmitCoachReply` already uses. */
async function handleSubmitHealthStatus() {
  if (state.roster.healthStatusSubmit.status === 'submitting') return;
  const slug = state.roster.actingAsAthlete;
  if (!slug) return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  const form = state.roster.healthStatusForm;
  const description = (form.description || '').trim();
  if (!description) {
    state.roster.healthStatusSubmit = { status: 'error', error: 'Add a description first.' };
    render();
    return;
  }

  state.roster.healthStatusSubmit = { status: 'submitting', error: null };
  render();
  log.info('roster.health_status_submit', { athlete: slug, restriction: form.restriction });

  const result = await postCoachHealthStatus({
    baseUrl: settings.baseUrl,
    token: settings.token,
    athlete: slug,
    description,
    restriction: form.restriction,
    source: form.source,
    expectedReviewDate: form.expected_review_date,
    bodyRegion: form.body_region,
    onset: form.onset,
    severity: form.severity,
    relatedStatusId: form.related_status_id,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('roster.health_status_submit_success', { athlete: slug });
    state.roster.healthStatus = {
      ...state.roster.healthStatus,
      data: [result.data, ...state.roster.healthStatus.data],
    };
    state.roster.healthStatusVersion += 1; // see its own doc comment (stale-GET guard)
    state.roster.healthStatusForm = {
      description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
      body_region: '', onset: '', severity: '', related_status_id: '',
    };
    state.roster.healthStatusSubmit = { status: 'idle', error: null };
  } else {
    log.error('roster.health_status_submit_failed', { athlete: slug, error: result.error });
    state.roster.healthStatusSubmit = { status: 'error', error: result.error };
  }
  render();
}

/** Marks the athlete's current active health status resolved via
 * PATCH .../health-status/<id>. Same local-patch-on-success convention as
 * `handleSubmitHealthStatus`/`handleSubmitCoachReply` above. */
async function handleResolveHealthStatus(healthStatusId) {
  if (!healthStatusId) return;
  if (state.roster.healthStatusResolve.status === 'submitting') return;
  const slug = state.roster.actingAsAthlete;
  if (!slug) return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  state.roster.healthStatusResolve = { status: 'submitting', error: null, id: healthStatusId };
  render();
  log.info('roster.health_status_resolve', { athlete: slug, health_status_id: healthStatusId });

  const result = await resolveCoachHealthStatus({
    baseUrl: settings.baseUrl, token: settings.token, athlete: slug, healthStatusId,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('roster.health_status_resolve_success', { athlete: slug, health_status_id: healthStatusId });
    state.roster.healthStatus = {
      ...state.roster.healthStatus,
      data: state.roster.healthStatus.data.map((entry) => (entry.id === result.data.id ? result.data : entry)),
    };
    state.roster.healthStatusVersion += 1; // see its own doc comment (stale-GET guard)
    state.roster.healthStatusResolve = { status: 'idle', error: null, id: null };
  } else {
    log.error('roster.health_status_resolve_failed', { athlete: slug, health_status_id: healthStatusId, error: result.error });
    state.roster.healthStatusResolve = { status: 'error', error: result.error, id: healthStatusId };
  }
  render();
}

/** Fetches GET /api/coach/athletes/<slug>/load for the roster tab's
 * CTL/ATL/TSB training-load chart (views.js's renderLoadChart) -- same
 * shape and pattern as loadCoachWorkouts/loadCoachFeedback above, just its
 * own state.roster.load slice (see api.js's fetchCoachLoad doc comment). */
async function loadCoachLoad(slug) {
  const settings = state.settingsForm;
  if (!slug || !isConfigured(settings, state.identity)) {
    state.roster.load = { status: 'idle', data: null, error: null };
    render();
    return;
  }

  state.roster.load = { status: 'loading', data: state.roster.load.data, error: null };
  render();

  const result = await fetchCoachLoad({ baseUrl: settings.baseUrl, token: settings.token, athlete: slug });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('roster.load_loaded', { athlete: slug, points: result.data.ctl_atl_tsb?.length ?? 0 });
    state.roster.load = { status: 'ready', data: result.data, error: null };
  } else {
    log.error('roster.load_load_failed', { athlete: slug, error: result.error });
    state.roster.load = { status: 'error', data: null, error: result.error };
  }
  render();
}

/** Fetches GET /api/coach/athletes/<slug>/plan (Build 2's new coach-plan
 * route) for the roster tab's Training Plan sub-tab (weeks/macro) and, via
 * its `weeks`, the Workouts + Dashboard sub-tab's skip-derivation -- same
 * shape/pattern as loadCoachWorkouts/loadCoachFeedback/loadCoachLoad above,
 * its own state.roster.plan slice (see api.js's fetchCoachPlan doc
 * comment). */
async function loadCoachPlan(slug) {
  const settings = state.settingsForm;
  if (!slug || !isConfigured(settings, state.identity)) {
    state.roster.plan = { status: 'idle', data: null, error: null };
    render();
    return;
  }

  state.roster.plan = { status: 'loading', data: state.roster.plan.data, error: null };
  render();

  const result = await fetchCoachPlan({ baseUrl: settings.baseUrl, token: settings.token, athlete: slug });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('roster.plan_loaded', { athlete: slug, weeks: result.data.weeks?.length ?? 0 });
    state.roster.plan = { status: 'ready', data: result.data, error: null };
    pruneRosterSessionDetailIdIfMissing(result.data.weeks);
  } else {
    log.error('roster.plan_load_failed', { athlete: slug, error: result.error });
    state.roster.plan = { status: 'error', data: null, error: result.error };
  }
  render();
}

/** Clears a stale coach-side session-detail selection after a plan refresh
 * whose new weeks no longer contain that session id (e.g. the week rolled
 * off the "current"/"next" window) -- mirrors pruneSessionDetailIdIfMissing
 * for the athlete's own Plan tab, scoped to state.roster.sessionDetailId. */
function pruneRosterSessionDetailIdIfMissing(weeks) {
  if (state.roster.sessionDetailId && !findSessionById(weeks || [], state.roster.sessionDetailId)) {
    state.roster.sessionDetailId = null;
  }
}

/** Opens one coached athlete's detail view (workouts + feedback + training
 * load + plan), fetching all four -- mirrors handleOpenHistoryDetail/
 * handleOpenSessionDetail's "set the selection, render, then fetch" shape,
 * minus the pushState/popstate wiring those two use (this is a tab-internal
 * list<->detail swap, not something a hardware back press needs to unwind
 * separately -- setTab already tears down every other tab's own detail view
 * the same way on tab-leave; there is no cross-tab back-button expectation
 * here). */
function handleSelectCoachedAthlete(slug) {
  if (!slug) return;
  state.roster.actingAsAthlete = slug;
  state.roster.workouts = { status: 'idle', data: [], error: null };
  state.roster.feedback = { status: 'idle', data: [], error: null };
  state.roster.load = { status: 'idle', data: null, error: null };
  state.roster.plan = { status: 'idle', data: null, error: null };
  state.roster.workoutDetailId = null;
  state.roster.sessionDetailId = null;
  state.roster.feedExpanded = false;
  state.roster.narrativeExpanded = false;
  state.roster.subTab = 'dashboard';
  state.roster.healthStatus = { status: 'idle', data: [], error: null };
  state.roster.healthStatusForm = {
    description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
    body_region: '', onset: '', severity: '', related_status_id: '',
  };
  state.roster.healthStatusSubmit = { status: 'idle', error: null };
  state.roster.healthStatusResolve = { status: 'idle', error: null, id: null };
  // coach-ai-planning build: this athlete's own "Ask the AI coach" conversation, keyed
  // separately from the coach's own Coach-tab chat (see createRosterState's own comment).
  state.roster.chat = loadChatSession(rosterChatStorageKey(slug));
  state.roster.conversation = createThreadState();
  log.info('roster.athlete_selected', { athlete: slug });
  render();
  loadCoachWorkouts(slug); // calls render() itself
  loadCoachFeedback(slug); // calls render() itself
  loadCoachLoad(slug); // calls render() itself
  loadCoachPlan(slug); // calls render() itself
  loadCoachHealthStatus(slug); // calls render() itself
  loadRosterConversation(slug); // renders itself once it lands
}

/** B3: leaving the roster's 'dashboard' sub-tab -- where the roster's own
 * Feedback section lives -- marks the coach role's unread badge seen.
 * Deliberately fired on LEAVE, not on entry/selection: marking seen the
 * instant the athlete is selected (before `loadCoachFeedback`'s fetch has
 * even resolved) would zero the badge before the coach ever actually saw
 * a nonzero count, defeating its whole purpose. Firing on leave instead
 * means the badge stays accurate (reflecting real unread state) for the
 * whole visit, only clearing once she's actually done looking and moves on
 * -- called from both ways out of the 'dashboard' sub-tab:
 * handleBackToRoster (closing the acted-as-athlete view entirely) and
 * handleSelectRosterSubTab (switching to a sibling sub-tab). A no-op if
 * `subTab` isn't (or wasn't) 'dashboard' -- e.g. backing out from the
 * Training Plan sub-tab never showed the Feedback section, so there's
 * nothing to mark seen. */
function markCoachFeedbackSeenIfLeavingDashboardSubTab(subTab) {
  if (subTab === 'dashboard') saveLastSeen('coach');
}

function handleBackToRoster() {
  markCoachFeedbackSeenIfLeavingDashboardSubTab(state.roster.subTab);
  state.roster.actingAsAthlete = null;
  state.roster.conversation = createThreadState();
  state.roster.workouts = { status: 'idle', data: [], error: null };
  state.roster.feedback = { status: 'idle', data: [], error: null };
  state.roster.load = { status: 'idle', data: null, error: null };
  state.roster.plan = { status: 'idle', data: null, error: null };
  state.roster.workoutDetailId = null;
  state.roster.sessionDetailId = null;
  state.roster.feedExpanded = false;
  state.roster.narrativeExpanded = false;
  state.roster.subTab = 'dashboard';
  state.roster.healthStatus = { status: 'idle', data: [], error: null };
  state.roster.healthStatusForm = {
    description: '', restriction: 'light_only', source: 'self_reported', expected_review_date: '',
    body_region: '', onset: '', severity: '', related_status_id: '',
  };
  state.roster.healthStatusSubmit = { status: 'idle', error: null };
  state.roster.healthStatusResolve = { status: 'idle', error: null, id: null };
  if (isStreaming(state.roster.chat)) rosterChatAbortController?.abort();
  state.roster.chat = createChatSession();
  render();
}

/** Switches the roster's acted-as-athlete view between its four sub-tabs
 * (Build 2: Conversations / Workouts + Dashboard / Training Plan; Health
 * added in web/coach-health-nav-and-athlete-self-log) -- same "no-op on
 * unknown id or already-active" guard as setTab, scoped to
 * state.roster.subTab instead of state.tab. Closes any open workout-detail
 * or session-detail view first (same teardown setTab already does when
 * leaving the Dashboard/roster tabs entirely) so switching sub-tabs never
 * leaves a detail view open under a sub-tab it doesn't belong to. */
function handleSelectRosterSubTab(subTab) {
  if (!ROSTER_SUB_TABS.includes(subTab) || subTab === state.roster.subTab) return;
  // B3: same "mark seen on leave, not entry" reasoning as
  // handleBackToRoster's own call -- checked against the OLD sub-tab,
  // before it's overwritten below.
  markCoachFeedbackSeenIfLeavingDashboardSubTab(state.roster.subTab);
  if (state.roster.workoutDetailId) {
    state.roster.workoutDetailId = null;
    // Consumes the pushState entry handleOpenCoachWorkoutDetail added --
    // see setTab's matching roster teardown for why this is safe.
    history.back();
  }
  if (state.roster.sessionDetailId) {
    state.roster.sessionDetailId = null;
    // Consumes the pushState entry handleOpenCoachSessionDetail added --
    // see setTab's matching roster teardown for why this is safe.
    history.back();
  }
  state.roster.feedExpanded = false;
  state.roster.narrativeExpanded = false;
  state.roster.subTab = subTab;
  log.info('roster.subtab_switch', { subtab: subTab });
  render();
  if (subTab === 'conversations') refreshRosterConversation(state.roster.actingAsAthlete);
}

/** Opens one coached athlete's workout detail view (read-only -- no
 * embedded chat, see views.js's renderRosterTab, which calls the same
 * renderWorkoutDetail the athlete's own History tab uses with `chat: null`
 * so the chat section renders as a no-op). */
function handleOpenCoachWorkoutDetail(id) {
  if (!id) return;
  state.roster.workoutDetailId = id;
  // Pushes an in-app history entry so hardware/gesture back (a `popstate`,
  // handled by handlePopState) closes the detail instead of navigating the
  // PWA away entirely -- same reasoning as handleOpenHistoryDetail's own
  // pushState.
  history.pushState({ rosterWorkoutDetail: id }, '');
  log.info('roster.workout_detail_opened', { athlete: state.roster.actingAsAthlete, workout: id });
  render();
}

function handleCloseCoachWorkoutDetail() {
  if (!state.roster.workoutDetailId) return; // avoids a redundant render on popstate re-entrancy
  state.roster.workoutDetailId = null;
  render();
}

/** Opens one coached athlete's session detail view from the Training Plan
 * sub-tab (fixing the reported "can't open workouts to see the detail" bug)
 * -- read-only, same real structure/targets/zone breakdown/rationale/purpose
 * content the athlete sees (views.js's renderPlanSessionDetail), but with
 * the two Garmin push/download actions suppressed (`showGarminActions:
 * false` -- see that function's doc comment for why: they'd act on the
 * SIGNED-IN coach's own athlete slug via athleteSlug(), not the coached
 * athlete's, and the backend routes have no resolve_coach_athlete support).
 * Sets state.roster.sessionDetailId, its OWN slice -- deliberately separate
 * from the athlete's own state.planSessionDetailId/state.sessionPush, so a
 * coach's own Plan tab session and a coached athlete's session can be open
 * independently without colliding. Mirrors handleOpenCoachWorkoutDetail's
 * pushState/popstate shape exactly, for the same hardware/gesture
 * back-button support. */
function handleOpenCoachSessionDetail(id) {
  if (!id) return;
  state.roster.sessionDetailId = id;
  // Pushes an in-app history entry so hardware/gesture back (a `popstate`,
  // handled by handlePopState) closes the detail instead of navigating the
  // PWA away entirely -- same reasoning as handleOpenCoachWorkoutDetail's
  // own pushState.
  history.pushState({ rosterSessionDetail: id }, '');
  log.info('roster.session_detail_opened', { athlete: state.roster.actingAsAthlete, session: id });
  render();
}

function handleCloseCoachSessionDetail() {
  if (!state.roster.sessionDetailId) return; // avoids a redundant render on popstate re-entrancy
  state.roster.sessionDetailId = null;
  render();
}

async function handleSubmitCoachReply(feedbackId) {
  if (!feedbackId) return;
  if (state.roster.replySubmit.status === 'submitting') return;
  const slug = state.roster.actingAsAthlete;
  if (!slug) return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  const draft = (state.roster.replyDrafts[feedbackId] || '').trim();
  if (!draft) {
    state.roster.replySubmit = { status: 'error', error: 'Write a reply first.', feedbackId };
    render();
    return;
  }

  state.roster.replySubmit = { status: 'submitting', error: null, feedbackId };
  render();
  log.info('roster.reply_submit', { athlete: slug, feedback_id: feedbackId });

  const result = await replyToCoachFeedback({
    baseUrl: settings.baseUrl, token: settings.token, athlete: slug, feedbackId, coachReply: draft,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('roster.reply_submit_success', { athlete: slug, feedback_id: feedbackId });
    state.roster.feedback = {
      ...state.roster.feedback,
      data: state.roster.feedback.data.map((entry) => (entry.id === result.data.id ? result.data : entry)),
    };
    delete state.roster.replyDrafts[feedbackId];
    state.roster.replySubmit = { status: 'idle', error: null, feedbackId: null };
  } else {
    log.error('roster.reply_submit_failed', { athlete: slug, feedback_id: feedbackId, error: result.error });
    state.roster.replySubmit = { status: 'error', error: result.error, feedbackId };
  }
  render();
}

// --- Grants (Settings tab: "who can coach me") ------------------------------

async function loadGrants() {
  const settings = state.settingsForm;
  const identity = state.identity;
  if (!isConfigured(settings, identity)) {
    state.grants.entries = { status: 'idle', data: [], error: null };
    render();
    return;
  }

  state.grants.entries = { status: 'loading', data: state.grants.entries.data, error: null };
  render();

  const result = await listGrants({ baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug() });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('grants.list_loaded', { count: result.data.length });
    state.grants.entries = { status: 'ready', data: result.data, error: null };
  } else {
    log.error('grants.list_load_failed', { error: result.error });
    state.grants.entries = { status: 'error', data: [], error: result.error };
  }
  render();
}

// Triggers loadGrants() only when it's actually useful -- same "on the
// right tab, configured, not already loading/loaded" gate as
// maybeLoadProfile(), which this is called alongside everywhere (see every
// maybeLoadProfile() call site below).
function maybeLoadGrants() {
  if (state.tab !== 'settings') return;
  if (!isConfigured(state.settingsForm, state.identity)) return;
  if (state.grants.entries.status === 'loading' || state.grants.entries.status === 'ready') return;
  loadGrants();
}

// web/resources-hotfix fix 1: a saved identity restored via currentIdentity()
// at the top of this file (a plain localStorage read, see initialIdentity)
// never picks up an admin-only entitlement that started existing/changing
// AFTER that identity was last saved (isLibraryAdmin is only ever written
// at Google sign-in -- see identity.js's signIn) -- e.g. an athlete promoted
// to library admin server-side stays stuck showing the gated Resources
// section until they explicitly sign out and back in. Called once at app
// boot (see the bottom of this file) to re-resolve those flags from a fresh
// GET /api/me, the same call signIn() already makes. Best-effort: offline
// or any request failure just leaves the saved identity as-is (logged) --
// this must never block app start or clobber a good cached identity with a
// failed refresh, see identity.js's mergeMeIntoIdentity doc comment.
async function maybeRefreshIdentityAdminFlags() {
  if (!state.identity || !state.settingsForm.token || !state.online) return;
  // api.js's fetchMe (-> apiRequest) already catches every fetch/network
  // failure internally and resolves {ok: false, error} rather than
  // rejecting -- this try/catch is pure belt-and-suspenders so a future
  // change to that contract can never turn this best-effort boot-time
  // refresh into an unhandled rejection (this fires on nearly every app
  // boot, unlike a user-triggered action, so there's no click handler
  // catching it either).
  try {
    const meResult = await fetchMe({ baseUrl: state.settingsForm.baseUrl, token: state.settingsForm.token });
    if (!meResult.ok) {
      log.warn('identity.refresh_admin_flags_failed', { error: meResult.error, status: meResult.status });
      return;
    }
    const merged = mergeMeIntoIdentity(state.identity, meResult);
    if (merged === state.identity) return;
    state.identity = merged;
    state.coachFor = merged.coachFor || [];
    saveIdentity(merged);
    log.info('identity.refresh_admin_flags_succeeded', { isLibraryAdmin: merged.isLibraryAdmin });
    render();
  } catch (err) {
    log.warn('identity.refresh_admin_flags_failed', { error: err.message });
  }
}

async function handleGrantSubmit() {
  if (state.grants.createSubmit.status === 'submitting') return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  const coachSlug = (state.grants.createForm.coachSlug || '').trim();
  if (!coachSlug) {
    state.grants.createSubmit = { status: 'error', error: 'Enter a coach slug first.' };
    render();
    return;
  }

  state.grants.createSubmit = { status: 'submitting', error: null };
  render();
  log.info('grants.create_submit', { athlete: athleteSlug() });

  const result = await createGrant({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), coachSlug,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('grants.create_submit_success', { athlete: athleteSlug() });
    state.grants.entries = { ...state.grants.entries, data: [...state.grants.entries.data, result.data] };
    state.grants.createForm = { coachSlug: '' };
    state.grants.createSubmit = { status: 'idle', error: null };
  } else {
    log.error('grants.create_submit_failed', { athlete: athleteSlug(), error: result.error });
    state.grants.createSubmit = { status: 'error', error: result.error };
  }
  render();
}

/** Fire-and-forget with logging, no dedicated submit-status slot -- a
 * revoke is a single small state flip on an already-visible row (same
 * spirit as the Plan tab's Garmin push not needing its own draft-form
 * state). On failure the row just stays as-is and the failure is logged;
 * the athlete can simply try again. */
async function handleRevokeGrant(grantId) {
  if (!grantId) return;
  const settings = state.settingsForm;
  if (!isConfigured(settings, state.identity)) return;

  log.info('grants.revoke', { athlete: athleteSlug(), grant_id: grantId });
  const result = await revokeGrant({
    baseUrl: settings.baseUrl, token: settings.token, athlete: athleteSlug(), grantId,
  });
  if (handleUnauthorized(result)) return;
  if (result.ok) {
    log.info('grants.revoke_success', { athlete: athleteSlug(), grant_id: grantId });
    state.grants.entries = {
      ...state.grants.entries,
      data: state.grants.entries.data.map((g) => (g.id === result.data.id ? result.data : g)),
    };
    render();
  } else {
    log.error('grants.revoke_failed', { athlete: athleteSlug(), grant_id: grantId, error: result.error });
  }
}

// --- Tab switching ------------------------------------------------------------

function setTab(tab) {
  if (!KNOWN_TABS.includes(tab) || tab === state.tab) return;
  // Leaving the Dashboard tab always collapses the secondary manual-entry/
  // upload section back down, and the paginated feed back to its default
  // recent slice -- coming back to the Dashboard should land on the primary
  // sync button and the short feed, not wherever the athlete last left
  // either secondary affordance.
  if (state.tab === 'dashboard') {
    state.logManualOpen = false;
    state.dashboardFeedExpanded = false;
  state.loadNarrativeExpanded = false;
    // Same collapse-on-leave convention as logManualOpen just above, for
    // the athlete's own "Log health condition" action (web/coach-health-
    // nav-and-athlete-self-log) -- coming back to the Dashboard should
    // land on the primary sync button, not a still-expanded third action.
    state.healthStatusFormOpen = false;
  }
  // Leaving the Dashboard tab always drops any open workout-detail view --
  // coming back should land on the feed, not wherever the athlete last was.
  if (state.tab === 'dashboard' && state.workoutDetailId) {
    state.workoutDetailId = null;
    closeWorkoutChat();
    state.workoutRpeEdit = null;
    state.askCoachForm = createAskCoachForm();
    state.askCoachSubmit = createAskCoachSubmit();
    // Consumes the pushState entry handleOpenHistoryDetail added (see
    // there), keeping browser history symmetric with app state -- without
    // this, a dangling entry would sit in the stack and silently swallow
    // the athlete's *next* hardware/gesture back press instead of doing
    // anything visible. Safe: handlePopState's handleCloseHistoryDetail()
    // call is a no-op once workoutDetailId is already null (set above), so
    // this can't re-trigger any state change when the resulting popstate
    // fires.
    history.back();
  }
  // Same teardown for the roster tab's workout-detail view -- coming back to
  // My Athletes should land on the acting-as athlete's lists, not wherever
  // the coach last was.
  if (state.tab === 'roster' && state.roster.workoutDetailId) {
    state.roster.workoutDetailId = null;
    // Consumes the pushState entry handleOpenCoachWorkoutDetail added, keeping
    // browser history symmetric with app state -- see the matching Log-tab
    // comment above for why this is safe (handlePopState's
    // handleCloseCoachWorkoutDetail() is a no-op once the id is already null).
    history.back();
  }
  // Same teardown for the roster's Training Plan sub-tab's session-detail
  // view -- coming back to My Athletes should land on the acted-as
  // athlete's lists, not a stale session detail from a sub-tab that isn't
  // even showing any more.
  if (state.tab === 'roster' && state.roster.sessionDetailId) {
    state.roster.sessionDetailId = null;
    // Consumes the pushState entry handleOpenCoachSessionDetail added,
    // keeping browser history symmetric with app state -- see the matching
    // Log-tab comment above for why this is safe (handlePopState's
    // handleCloseCoachSessionDetail() is a no-op once the id is already
    // null).
    history.back();
  }
  // Same teardown for the Plan tab's session-detail view -- coming back to
  // Plan should land on "This week"/"Next week", not wherever the athlete
  // last was.
  if (state.tab === 'plan' && state.planSessionDetailId) {
    state.planSessionDetailId = null;
    state.sessionPush = null;
    state.askCoachForm = createAskCoachForm();
    state.askCoachSubmit = createAskCoachSubmit();
    // Consumes the pushState entry handleOpenSessionDetail added, keeping
    // browser history symmetric with app state -- see the matching Log-tab
    // comment above for why this is safe (handlePopState's
    // handleCloseSessionDetail() is a no-op once the id is already null).
    history.back();
  }
  state.tab = tab;
  saveActiveTab(tab);
  log.info('tab.switch', { tab });
  // Lazily (re)loads the plan the moment the Plan tab is actually visited,
  // rather than eagerly on every settings-save / sign-in -- covers both
  // "never loaded yet" (idle) and "let's retry" (a previous fetch errored).
  if (tab === 'plan' && (state.plan.status === 'idle' || state.plan.status === 'error')
    && isConfigured(state.settingsForm, state.identity)) {
    loadPlan(); // calls render() itself
    return;
  }
  // Resources tab (web/resources-tab-library-review): same lazy-load
  // convention as Plan/Roster above -- fetch the card list the moment the
  // tab is actually opened, not eagerly. Falls back to whatever's cached in
  // localStorage while offline (see loadLibraryCards).
  //
  // web/resources-hotfix fix 4 (privacy stopgap): GET /api/library/cards is
  // now admin-only server-side (library topic files currently carry one
  // athlete's personal health details/name -- de-identifying them is a
  // separate follow-up build), so a non-admin never even attempts the
  // fetch -- it would just 403 and show an error banner for a section
  // renderResourcesTab already replaces with a "coming soon" note for
  // non-admins (see there).
  if (tab === 'resources' && state.identity?.isLibraryAdmin
    && (state.libraryCards.status === 'idle' || state.libraryCards.status === 'error')) {
    loadLibraryCards(); // calls render() itself
    return;
  }
  // Same lazy-load convention as Feedback above. Note: only the athletes
  // LIST is refetched on tab-entry -- entering with `actingAsAthlete` still
  // set (e.g. a re-render while already inside a coached athlete's detail
  // view) deliberately does NOT re-fetch that athlete's workouts/feedback
  // here; those loads happen once, from handleSelectCoachedAthlete, when
  // the athlete is first selected.
  if (tab === 'roster' && (state.roster.athletes.status === 'idle' || state.roster.athletes.status === 'error')
    && isConfigured(state.settingsForm, state.identity)) {
    loadCoachedAthletes(); // calls render() itself
    return;
  }
  // The merged Dashboard tab (Build 1: Log+History) needs THREE things:
  // the workouts it shows as completed (shouldLoadHistoryNow -- was Log's
  // own trigger), the plan weeks it derives skipped sessions from (was
  // History's own trigger), and the CTL/ATL/TSB chart's data (was the Plan
  // tab's own trigger, moved here since the chart moved off the Plan tab).
  // Any of the three may already be loaded (from a previous Plan/Dashboard
  // visit), so each is requested independently; all three call render()
  // themselves as they land, and the tab renders whatever's already in
  // state in the meantime rather than blocking on all three at once.
  if (tab === 'dashboard') {
    let requested = false;
    if ((state.plan.status === 'idle' || state.plan.status === 'error')
      && isConfigured(state.settingsForm, state.identity)) {
      loadPlan();
      requested = true;
    }
    if ((state.planLoad.status === 'idle' || state.planLoad.status === 'error')
      && isConfigured(state.settingsForm, state.identity)) {
      loadPlanLoad();
      requested = true;
    }
    if (shouldLoadHistoryNow()) {
      loadHistory();
      requested = true;
    }
    if (requested) return;
  }
  render();
  maybeLoadProfile();
  maybeLoadGrants();
  if (tab === 'coach') refreshMyCoach();
}

// --- Event delegation ---------------------------------------------------------
// A single click/change/keydown listener on #app handles every `data-a`
// action across all tabs -- the DOM under #app is fully replaced on every
// render(), so delegation (rather than per-element listeners) is what
// survives that.

async function onAppClick(e) {
  const el = e.target.closest('[data-a]');
  if (!el) return;
  const action = el.dataset.a;
  if (action.startsWith('tab:')) {
    setTab(action.slice(4));
    return;
  }
  if (action.startsWith('roster:subtab:')) {
    handleSelectRosterSubTab(action.slice('roster:subtab:'.length));
    return;
  }
  if (action.startsWith('load-chart:window:')) {
    handleSelectLoadWindow(action.slice('load-chart:window:'.length));
    return;
  }
  switch (action) {
    case 'chat:send': handleSendChat(); break;
    case 'chat:jump-bottom': (allScrolls.find((sc) => sc.listId === el.dataset.list) || coachScroll).jumpToBottom(); break;
    case 'thread-sheet:open': handleOpenThreadSheet(el.dataset.key); break;
    case 'thread-sheet:close': history.back(); break;
    case 'session-thread:send': await handleSendSessionThread(); break;
    case 'session-thread:mute-toggle': await handleToggleSessionThreadMute(); break;
    case 'coach:view:ai': handleSelectCoachView('ai'); break;
    case 'coach:view:coach': handleSelectCoachView('coach'); break;
    case 'my-coach:send': await handleSendMyCoach(); break;
    case 'my-coach:mute-toggle': await handleToggleMyCoachMute(); break;
    case 'roster:conversation:send': await handleSendRosterConversation(); break;
    case 'roster:conversation:mute-toggle': await handleToggleRosterConversationMute(); break;
    case 'chat:clear': handleClearChat(); break;
    case 'workout-chat:send': handleSendWorkoutChat(); break;
    case 'workout-chat:mute-toggle': await handleToggleWorkoutChatMute(); break;
    case 'roster:workout-chat:send': await handleSendRosterWorkoutChatMessage(); break;
    case 'roster:workout-chat:ask-ai': handleAskAiAboutRosterWorkout(); break;
    case 'roster:workout-chat:mute-toggle': await handleToggleRosterWorkoutChatMute(); break;
    case 'roster:chat:send': handleSendRosterChat(); break;
    case 'roster:chat:clear': handleClearRosterChat(); break;
    case 'log:submit': handleSubmitLog(); break;
    case 'sync:start': handleSyncWorkouts(); break;
    case 'log:toggle-manual': handleToggleManualLog(); break;
    case 'health-status:toggle': handleToggleHealthStatusForm(); break;
    case 'health-status:submit': handleSubmitHealthStatusSelf(); break;
    case 'health-status:resolve': handleResolveHealthStatusSelf(el.dataset.id); break;
    case 'profile:submit': handleSubmitProfile(); break;
    case 'bikefit:open': handleOpenBikeFit(); break;
    case 'bikefit:close': state.bikeFit.open = false; render(); break;
    case 'bikefit:save': await handleSaveBikeFit(); break;
    case 'bikefit:reset-draft': handleResetBikeFitDraft(); break;
    case 'bikefit:show': state.bikeFit.selectedId = el.dataset.id; render(); break;
    case 'bikefit:retire': await handleRetireBikeFit(el.dataset.id, el.dataset.retired !== '1'); break;
    case 'bikefit:compare': await handleCompareBikeFit(); break;
    case 'library:open-file': handleOpenLibraryFile(el.dataset.file, el.dataset.anchor); break;
    // Goes through history.back() (not handleCloseLibraryFile() directly) so
    // both the in-app back control and hardware/gesture back close the
    // detail via the exact same path -- see handlePopState. Same
    // history.back()-not-direct-close reasoning as history:back/session:back
    // above.
    case 'library:close-file': history.back(); break;
    case 'library:filter': handleSetLibraryFilter(el.dataset.filter); break;
    case 'library:sort': handleSetLibrarySort(el.dataset.sort); break;
    case 'library:review:accept':
      await handleSubmitLibraryReview('accepted', el.dataset.file, el.dataset.section, el.dataset.hash);
      break;
    case 'library:review:flag':
      await handleSubmitLibraryReview('flagged', el.dataset.file, el.dataset.section, el.dataset.hash);
      break;
    // Coach-mode Q&A build: one shared button action, routed to whichever
    // detail view is actually open -- same "branch on state, not a second
    // action name for the same shared markup" convention `session:open`'s
    // own case below already uses. A stray click while NEITHER detail view
    // is open (shouldn't happen -- the button only renders inside one of
    // them) is simply a no-op, since both handlers bail out when their own
    // detail id is unset.
    case 'ask-coach:submit':
      handleSubmitAskCoachForWorkout();
      break;
    case 'roster:select-athlete': handleSelectCoachedAthlete(el.dataset.slug); break;
    case 'roster:back': handleBackToRoster(); break;
    case 'roster:open-workout': handleOpenCoachWorkoutDetail(el.dataset.id); break;
    // Goes through history.back() (not handleCloseCoachWorkoutDetail()
    // directly) so the in-app "close" affordance and a hardware/gesture
    // back press close the detail via the exact same path -- see
    // handlePopState. Same reasoning as history:back/session:back below.
    case 'roster:close-workout': history.back(); break;
    case 'roster:reply-submit': handleSubmitCoachReply(el.dataset.id); break;
    case 'roster:health-status-submit': handleSubmitHealthStatus(); break;
    case 'roster:health-status-resolve': handleResolveHealthStatus(el.dataset.id); break;
    case 'grants:submit': handleGrantSubmit(); break;
    case 'grants:revoke': handleRevokeGrant(el.dataset.id); break;
    case 'onboard:submit': handleOnboardSubmit(); break;
    case 'history:retry': loadHistory(); break;
    case 'history:open': handleOpenHistoryDetail(el.dataset.id); break;
    // A6c: the "Rate this workout" row chip -- opens the same detail view
    // as a plain row tap, with the RPE editor already open.
    case 'history:open-rate': handleOpenHistoryDetailForRating(el.dataset.id); break;
    // A6b: the workout-detail RPE editor.
    case 'workout:edit-rpe': handleEditWorkoutRpe(el.dataset.id); break;
    case 'workout:cancel-edit-rpe': handleCancelEditWorkoutRpe(); break;
    case 'workout:save-rpe': await handleSaveWorkoutRpe(el.dataset.id); break;
    // Shared by both Training Dashboard surfaces (Build 1's
    // renderTrainingDashboardBody) -- expands the athlete's own dashboard
    // feed while on the Dashboard tab, or the coach roster's feed while
    // acting as an athlete on the roster tab. One-way expand (no collapse
    // control): "show everything" is the only direction a "Show more"
    // affordance needs.
    case 'dashboard:show-more': handleShowMoreDashboardFeed(); break;
    // Shared by both Training Dashboard surfaces the same way
    // 'dashboard:show-more' just above is -- expands the training-load
    // chart's narrative (web/two-panel-load-chart) on whichever surface is
    // currently visible.
    case 'load-chart:narrative-more': handleShowMoreLoadNarrative(); break;
    // Goes through history.back() (not handleCloseHistoryDetail() directly)
    // so the in-app "back" affordance and a hardware/gesture back press
    // close the detail via the exact same path -- see handlePopState.
    case 'history:back': history.back(); break;
    case 'raceday:open':
      handleOpenRaceDay({ sessionId: el.dataset.id, date: el.dataset.date, name: el.dataset.name });
      break;
    case 'raceday:close': requestCloseRaceDay(); break;
    case 'raceday:check': handleRaceDayCheck(el.dataset.id); break;
    case 'raceday:add': handleRaceDayAddItem(); break;
    case 'raceday:remove': handleRaceDayRemoveItem(el.dataset.id); break;
    case 'raceday:tag': handleRaceDayTag(el.dataset.tag); break;
    case 'raceday:tab': handleRaceDayTab(el.dataset.tab); break;
    case 'raceday:tl-edit': handleRaceDayTimelineEditToggle(); break;
    case 'raceday:tl-add': handleRaceDayTimelineAdd('race'); break;
    case 'raceday:tl-add-eve': handleRaceDayTimelineAdd('eve'); break;
    case 'raceday:tl-remove': handleRaceDayTimelineRemove(el.dataset.tl); break;
    case 'raceday:tl-reset': handleRaceDayTimelineReset(); break;
    case 'raceweek:toggle': handleRaceWeekToggle(el.dataset.week, el.dataset.id); break;
    case 'workout:raw-analysis-toggle': handleToggleRawAnalysis(); break;
    case 'race-start:edit': state.raceStartEdit = { open: true, status: 'idle', error: null }; render(); break;
    case 'race-start:cancel': state.raceStartEdit = null; render(); break;
    case 'race-start:save': await handleSaveRaceStart(); break;
    case 'race:more-toggle': state.raceUi = { ...state.raceUi, moreOpen: !state.raceUi.moreOpen }; render(); break;
    case 'race:metric': state.raceUi = { ...state.raceUi, metric: el.dataset.metric }; render(); break;
    case 'race:section-open':
    case 'race:section-tab': handleOpenSectionDrill(el.dataset.label); break;
    case 'race:drill-mode': handleDrillChoice({ mode: el.dataset.mode }); break;
    case 'race:drill-lap': handleDrillChoice({ lap: Number(el.dataset.lap) }); break;
    case 'race:drill-close': requestCloseSectionDrill(); break;
    case 'race:sections-retry': loadSections(state.workoutDetailId, { force: true }); break;
    case 'race:split': await handleSectionSplit(el.dataset.label, el.dataset.split === 'true'); break;
    case 'race:note-save': await handleSaveSectionNote(el.dataset.label); break;
    case 'workout:sector-select': handleSelectSector(el.dataset.sector); break;
    case 'workout:map-reset': resetCourseMap(); break;
    case 'sector-overlay:open': handleOpenSectorOverlay(null); break;
    case 'sector-overlay:close': requestCloseSectorOverlay(); break;
    // Shared data-a="session:open" markup between the athlete's own Plan tab
    // and the coach roster's Training Plan sub-tab (views.js's renderSession)
    // -- branch on state.tab to route the click to the right piece of state
    // rather than inventing a second, differently-named action for the same
    // row markup. See handleOpenSessionDetail's doc comment for why its own
    // internal guard still exists as defense-in-depth.
    case 'session:open':
      if (state.tab === 'roster') handleOpenCoachSessionDetail(el.dataset.id);
      else handleOpenSessionDetail(el.dataset.id);
      break;
    // Same history.back()-not-direct-close reasoning as history:back above.
    // Generic on purpose: whichever of handleCloseSessionDetail/
    // handleCloseCoachSessionDetail actually has an open id is the one
    // handlePopState's resulting popstate will close (each is a no-op when
    // its own id is already null), so this single case correctly closes
    // either the athlete's own Plan tab detail or the coach's, without
    // needing to know which one is open.
    case 'session:back': history.back(); break;
    case 'session:garmin-download': await handleDownloadGarminFit(el.dataset.id); break;
    case 'session:push-intervals': await handlePushSessionToGarmin(el.dataset.id); break;
    // Awaited (unlike every other handler above) so the server-side revoke
    // this now does (see performSignOut) actually fires before this handler
    // returns, rather than being fired-and-forgotten mid-click.
    case 'identity:signout': await handleSignOut(); break;
    case 'pwa:reload': handleReloadForUpdate(); break;
    case 'pwa:check': handleCheckForUpdate(); break;
    case 'pwa:reload-anyway': handleReloadAnyway(); break;
    case 'pwa:dismiss-update': handleDismissNeedRefresh(); break;
    case 'pwa:dismiss-offline-ready': handleDismissOfflineReady(); break;
    default: break;
  }
}

function onAppChange(e) {
  if (e.target.matches('[data-a="chat:expert-toggle"]')) {
    handleToggleExpertMode(e.target.checked);
  } else if (e.target.matches('[data-a="log:file-select"]')) {
    handleLogFileSelected(e.target.files?.[0]);
  } else if (e.target.matches('[data-a="workout:kind-select"]')) {
    handleSetWorkoutKind({ kind: e.target.value });
  } else if (e.target.matches('[data-a="workout:technique-select"]')) {
    handleSetWorkoutKind({ skiTechnique: e.target.value });
  } else if (e.target.matches('[data-form="raceday"][data-field="start_time"]')) {
    handleRaceDayStartTime(e.target.value);
  } else if (e.target.matches('[data-form="raceday-tl"]')) {
    handleRaceDayTimelineEdit(e.target.dataset.tl, e.target.dataset.field, e.target.value);
  }
}

// Form fields carry `data-form`/`data-field` instead of feeding through
// full state + render() on every keystroke -- a full re-render on every
// keystroke would tear out focus and slider drag position (the DOM under
// #app is fully replaced each render()). Instead this handler mutates
// `state.logForm`/etc. directly (read back on submit) and, for range
// sliders, updates their `data-slider-out` <output> label in place -- no
// render() call here.
function onAppInput(e) {
  const el = e.target;
  if (el.dataset.draftKey) {
    setDraft(el.dataset.draftKey, el.value);
    return;
  }
  const formName = el.dataset.form;
  const field = el.dataset.field;
  if (!formName || !field) return;

  if (formName === 'log') state.logForm[field] = el.value;
  else if (formName === 'bikefit') handleBikeFitInput(field, el.value);
  else if (formName === 'bikefit-compare') state.bikeFit.compare = { ...state.bikeFit.compare, [field]: el.value };
  else if (formName === 'profile') {
    if (field === 'pool_days') {
      // Each pool-day checkbox carries data-day (see views.js's
      // POOL_DAY_LABELS) instead of a distinct data-field, since they all
      // toggle keys within the same profileForm.poolDays map.
      const day = el.dataset.day;
      if (day) state.profileForm.poolDays[day] = el.checked;
    } else if (field === 'email_notifications_enabled') {
      // B4: a plain checkbox, not a text/select input -- read `.checked`,
      // same convention as the pool-day checkboxes just above.
      state.profileForm.emailNotificationsEnabled = el.checked;
    } else {
      state.profileForm[field] = el.value;
    }
  }
  // Resources tab Approvals: the per-card flag note, keyed by
  // `${file}#${section}` (data-key) -- same per-row-keyed convention as
  // `roster-reply` above (several cards' notes could plausibly be
  // in-progress at once).
  else if (formName === 'library-review') {
    const key = el.dataset.key;
    if (key) state.libraryReviewDrafts[key] = el.value;
  }
  // Coach-mode Q&A build: shared draft field for both Ask-the-coach call
  // sites (Plan tab session detail, Dashboard tab workout detail) -- see
  // createAskCoachForm's doc comment for why one flat slice covers both.
  else if (formName === 'askCoach') state.askCoachForm[field] = el.value;
  else if (formName === 'sectionNote') state.sectionNote = { ...state.sectionNote, draft: el.value, status: 'idle' };
  // IDEA 016 Part 2: the conversation composers' drafts live in state (not read off the DOM at
  // send time like the AI chat's), so a polling re-render can never wipe half-typed text.
  else if (formName === 'my-coach') state.myCoach.draft = el.value;
  else if (formName === 'session-thread') state.sessionThread.draft = el.value;
  else if (formName === 'roster-conversation') state.roster.conversation.draft = el.value;
  // Keyed by per-row feedback id (data-id), not a flat form field like every
  // other case here -- see state.roster.replyDrafts's doc comment at its
  // declaration for why a plain object keyed this way is enough.
  else if (formName === 'roster-reply') {
    const id = el.dataset.id;
    if (id) state.roster.replyDrafts[id] = el.value;
  }
  // The roster's "log a health status" form -- a plain flat draft object
  // (state.roster.healthStatusForm), same convention as `askCoachForm`
  // above (there is only ever one such form per athlete, not one per row,
  // unlike `roster-reply`'s per-feedback-id draft map).
  else if (formName === 'roster-health-status') state.roster.healthStatusForm[field] = el.value;
  // The athlete's own "log a health status" form (web/coach-health-nav-
  // and-athlete-self-log) -- same flat-draft-object convention as
  // 'roster-health-status' above, distinct data-form name so the two
  // independent forms (coach-on-roster vs. athlete-on-her-own-dashboard)
  // never collide.
  else if (formName === 'health-status') state.healthStatusForm[field] = el.value;
  else if (formName === 'grants') state.grants.createForm[field] = el.value;
  else if (formName === 'raceday-add') state.raceDay.addDraft = el.value;
  // A6b: the workout-detail RPE editor's own slider -- guarded on
  // workoutRpeEdit still being set (defensive against a stray late event
  // after Cancel/Save already cleared it).
  else if (formName === 'workoutRpe' && state.workoutRpeEdit) state.workoutRpeEdit[field] = el.value;
  else if (formName === 'onboard') {
    if (field === 'pool_days') {
      // Same data-day convention as the profile form's pool-day checkboxes
      // (see views.js's POOL_DAY_LABELS) -- every checkbox shares the
      // pool_days data-field and toggles its own key in the poolDays map.
      const day = el.dataset.day;
      if (day) state.onboarding.form.poolDays[day] = el.checked;
    } else {
      state.onboarding.form[field] = el.value;
    }
    // The CSS-mode select swaps which input(s) are visible (a CSS-pace
    // field vs. two time-trial fields, see views.js's renderOnboardingForm)
    // -- unlike every other field here, that's a structural change to the
    // DOM, not just a value to read back on submit, so it needs a real
    // render() rather than the direct-DOM-patch convention the rest of this
    // handler uses to avoid disrupting an in-progress edit elsewhere.
    if (field === 'cssMode') render();
  }

  const outId = el.dataset.sliderOut;
  if (outId) {
    const out = document.getElementById(outId);
    if (out) out.textContent = el.value;
  }
  // A6a: the CR-10 slider's live verbal-anchor caption (renderCr10SliderField's
  // `data-slider-anchor`, shared by both the manual-log form and the
  // workout-detail RPE editor) -- same direct-DOM-patch convention as
  // `data-slider-out` above, updated as one number-in/anchor-out pair.
  const anchorId = el.dataset.sliderAnchor;
  if (anchorId) {
    const anchorEl = document.getElementById(anchorId);
    if (anchorEl) anchorEl.textContent = cr10AnchorLabel(el.value) || '—';
  }

  // The Dashboard tab's manual-entry Save button is gated on RPE being set
  // (see views.js's renderManualLogSection `rpeMissing` -- a file upload
  // resets rpe to '' so the athlete must move the slider at least once). That gate has to
  // update live as the slider is dragged, but this handler deliberately
  // avoids a full render() on every input event (see comment above) to not
  // interrupt an in-progress drag -- so patch just the affected elements
  // directly instead.
  if (formName === 'log' && field === 'rpe') {
    const rpeMissing = state.logForm.rpe === '' || state.logForm.rpe === null || state.logForm.rpe === undefined;
    const saveBtn = document.querySelector('[data-a="log:submit"]');
    if (saveBtn) saveBtn.disabled = rpeMissing || state.logSubmit.status === 'submitting' || !state.online;
    document.getElementById('log-rpe-required-badge')?.toggleAttribute('hidden', !rpeMissing);
    document.getElementById('log-rpe-hint')?.toggleAttribute('hidden', !rpeMissing);
  }
  // Same live-gating convention for the workout-detail RPE editor's own
  // Save button (views.js's renderRpeEditSection).
  if (formName === 'workoutRpe' && field === 'rpe' && state.workoutRpeEdit) {
    const missing = state.workoutRpeEdit.rpe === '' || state.workoutRpeEdit.rpe === null || state.workoutRpeEdit.rpe === undefined;
    const saveBtn = document.querySelector('[data-a="workout:save-rpe"]');
    if (saveBtn) saveBtn.disabled = missing || state.workoutRpeEdit.status === 'submitting';
  }
}

function onAppKeydown(e) {
  const section = e.target.closest?.('g[data-a="race:section-open"]');
  if (section && (e.key === 'Enter' || e.key === ' ')) {
    e.preventDefault();
    handleOpenSectionDrill(section.dataset.label);
    return;
  }
  const sector = e.target.closest?.('[data-a="workout:sector-select"]');
  if (sector && (e.key === 'Enter' || e.key === ' ')) {
    e.preventDefault();
    handleSelectSector(sector.dataset.sector);
    return;
  }
  if (e.target.id === 'raceday-add-input' && e.key === 'Enter' && !e.isComposing) {
    e.preventDefault();
    handleRaceDayAddItem();
    return;
  }
  if (e.target.id === 'chat-input' && e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    handleSendChat();
  }
  if (e.target.id === 'workout-chat-input' && e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    handleSendWorkoutChat();
  }
  if (e.target.id === 'roster-chat-input' && e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    handleSendRosterChat();
  }
  if (e.target.id === 'my-coach-input' && e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    handleSendMyCoach();
  }
  if (e.target.id === 'session-thread-input' && e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    handleSendSessionThread();
  }
  if (e.target.id === 'roster-conversation-input' && e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    handleSendRosterConversation();
  }
}

// --- Race-day checklist overlay + race-week ticks ---------------------------------------------
// The overlay is state (state.raceDay), so render()'s innerHTML rebuild keeps it, and its identity
// (date/session/name/tab) is mirrored to localStorage so a reload reopens it. Every mutation is an
// absolute-state op written to a durable localStorage queue FIRST, then flushed; offline simply
// leaves the queue for the next 'online' event (raceDay.js documents the merge rules).

function createRaceDay() {
  return {
    open: false, status: 'idle', plan: null, error: null, tab: 'list', editTimeline: false, notice: null,
    date: null, sessionId: null, name: null, pending: 0, addDraft: '',
  };
}

function restoreRaceDay() {
  const saved = initialIdentity ? loadOpenOverlay(initialIdentity.athlete) : null;
  if (!saved) return createRaceDay();
  return {
    ...createRaceDay(), open: true, status: 'loading', tab: saved.tab === 'timeline' ? 'timeline' : 'list',
    date: saved.date, sessionId: saved.sessionId || null, name: saved.name || null,
  };
}

state.raceDay = restoreRaceDay();

function persistRaceDayOverlay() {
  const rd = state.raceDay;
  saveOpenOverlay(rd.open
    ? { athlete: athleteSlug(), date: rd.date, sessionId: rd.sessionId, name: rd.name, tab: rd.tab }
    : null);
}

function raceDayPendingCount() {
  const athlete = athleteSlug();
  return loadQueue().filter((q) => q.athlete === athlete).length;
}

function applyQueuedToPlan(plan) {
  let next = plan;
  loadQueue().filter((q) => q.athlete === athleteSlug() && q.planId === plan.id).forEach((q) => {
    if (q.kind === 'items') Object.entries(q.payload).forEach(([id, on]) => { next = applyChecked(next, id, on); });
    if (q.kind === 'checklist') {
      (q.payload.add || []).forEach((i) => { next = addItem(next, i.id, i.text) || next; });
      (q.payload.remove || []).forEach((id) => { next = removeItem(next, id); });
    }
    if (q.kind === 'meta') next = { ...next, ...q.payload };
    if (q.kind === 'timeline' && q.payload.timeline) next = { ...next, timeline: q.payload.timeline, timeline_edited: true };
  });
  return next;
}

function handleOpenRaceDay({ sessionId, date, name }) {
  if (!date || state.tab !== 'plan') return;
  state.raceDay = {
    ...createRaceDay(), open: true, status: 'loading', date, sessionId: sessionId || null, name: name || null,
  };
  persistRaceDayOverlay();
  history.pushState({ raceDay: true }, '');
  log.info('raceday.opened', { athlete: athleteSlug(), date, session_id: sessionId });
  render();
  loadRaceDay();
}

/** Called once at boot when the overlay was open at last unload: re-adds the history entry (the
 * browser keeps `history.state` across a reload, so only push when it is gone) and loads. */
function resumeRaceDay() {
  if (!state.raceDay.open) return;
  if (!history.state?.raceDay) history.pushState({ raceDay: true }, '');
  loadRaceDay();
}

async function loadRaceDay() {
  const { date, sessionId, name } = state.raceDay;
  const settings = state.settingsForm;
  const athlete = athleteSlug();
  if (!athlete || !isConfigured(settings, state.identity)) return;
  await flushRaceDayQueue();
  const result = await fetchRaceDay({
    baseUrl: settings.baseUrl, token: settings.token, athlete, date, sessionId, name,
  });
  if (handleUnauthorized(result)) return;
  if (!state.raceDay.open || state.raceDay.date !== date) return;
  const cached = loadCachedPlan(athlete, date);
  if (result.ok) {
    const plan = applyQueuedToPlan(result.data);
    saveCachedPlan(athlete, plan);
    state.raceDay = { ...state.raceDay, status: 'ready', plan, error: null, pending: raceDayPendingCount() };
  } else if (!result.status && cached) {
    state.raceDay = {
      ...state.raceDay, status: 'ready', plan: applyQueuedToPlan(cached), error: null, pending: raceDayPendingCount(),
    };
  } else {
    log.error('raceday.load_failed', { athlete, date, error: result.error });
    state.raceDay = { ...state.raceDay, status: 'error', error: result.error };
  }
  render();
}

function handleCloseRaceDay() {
  if (!state.raceDay.open) return; // avoids a redundant render on popstate re-entrancy
  state.raceDay = createRaceDay();
  persistRaceDayOverlay();
  render();
}

/** Same history.back()-not-direct-close reasoning as history:back: the in-app Back, the close
 * button, swipe-down and hardware back all close through the one popstate path. */
function requestCloseRaceDay() {
  if (history.state?.raceDay) history.back();
  else handleCloseRaceDay();
}

function mutateRaceDayPlan(nextPlan, op) {
  state.raceDay = { ...state.raceDay, plan: nextPlan };
  saveCachedPlan(athleteSlug(), nextPlan);
  enqueue({ athlete: athleteSlug(), planId: nextPlan.id, ...op });
  state.raceDay.pending = raceDayPendingCount();
  render();
  flushRaceDayQueue();
}

function handleRaceDayCheck(itemId) {
  const plan = state.raceDay.plan;
  if (!plan || !itemId) return;
  const on = !(plan.checked || []).includes(itemId);
  mutateRaceDayPlan(applyChecked(plan, itemId, on), { kind: 'items', payload: { [itemId]: on } });
}

function handleRaceDayRemoveItem(itemId) {
  const plan = state.raceDay.plan;
  if (!plan || !itemId) return;
  log.info('raceday.item_removed', { athlete: athleteSlug(), plan_id: plan.id, item_id: itemId });
  mutateRaceDayPlan(removeItem(plan, itemId), { kind: 'checklist', payload: { remove: [itemId] } });
}

function handleRaceDayAddItem() {
  const plan = state.raceDay.plan;
  if (!plan) return;
  const text = (state.raceDay.addDraft || '').trim();
  if (!text || text.length > MAX_ITEM_TEXT) return;
  const id = newItemId();
  const next = addItem(plan, id, text);
  if (!next) return;
  state.raceDay = { ...state.raceDay, addDraft: '' };
  log.info('raceday.item_added', { athlete: athleteSlug(), plan_id: plan.id, item_id: id });
  mutateRaceDayPlan(next, { kind: 'checklist', payload: { add: [{ id, text }] } });
  document.getElementById('raceday-add-input')?.focus();
}

function handleRaceDayTag(tag) {
  const plan = state.raceDay.plan;
  if (!plan || !tag) return;
  const next = toggleTag(plan, tag);
  mutateRaceDayPlan(next, { kind: 'meta', payload: { active_tags: next.active_tags } });
}

function handleRaceDayStartTime(value) {
  const plan = state.raceDay.plan;
  if (!plan) return;
  const startTime = value || null;
  mutateRaceDayPlan({ ...plan, start_time: startTime }, { kind: 'meta', payload: { start_time: startTime } });
}

function mutateRaceDayTimeline(plan, timeline) {
  mutateRaceDayPlan(
    { ...plan, timeline, timeline_edited: true },
    { kind: 'timeline', payload: { timeline } },
  );
}

function handleRaceDayTimelineEdit(id, field, value) {
  const plan = state.raceDay.plan;
  if (plan && id) mutateRaceDayTimeline(plan, editTimelineEntry(plan.timeline, id, field, value));
}

function handleRaceDayTimelineAdd(day) {
  const plan = state.raceDay.plan;
  if (plan) mutateRaceDayTimeline(plan, addTimelineEntry(plan.timeline, day));
}

function handleRaceDayTimelineRemove(id) {
  const plan = state.raceDay.plan;
  if (plan && id) mutateRaceDayTimeline(plan, removeTimelineEntry(plan.timeline, id));
}

function handleRaceDayTimelineEditToggle() {
  state.raceDay = { ...state.raceDay, editTimeline: !state.raceDay.editTimeline, notice: null };
  render();
}

/** Reset is online-only (the template's timeline lives on the server); once the server confirms
 * it drops any queued timeline edit for this plan. */
async function handleRaceDayTimelineReset() {
  const plan = state.raceDay.plan;
  const settings = state.settingsForm;
  const athlete = athleteSlug();
  if (!plan || !athlete) return;
  const result = await patchRaceDayTimeline({
    baseUrl: settings.baseUrl, token: settings.token, athlete, planId: plan.id, payload: { reset: true },
  });
  if (handleUnauthorized(result)) return;
  if (!result.ok) {
    log.warn('raceday.timeline_reset_failed', { athlete, plan_id: plan.id, error: result.error });
    state.raceDay = { ...state.raceDay, notice: result.status ? 'Could not reset the timeline.' : 'Reset needs a connection.' };
    render();
    return;
  }
  saveQueue(loadQueue().filter((q) => !(q.athlete === athlete && q.planId === plan.id && q.kind === 'timeline')));
  const next = applyQueuedToPlan(result.data);
  saveCachedPlan(athlete, next);
  state.raceDay = { ...state.raceDay, plan: next, notice: null, pending: raceDayPendingCount() };
  log.info('raceday.timeline_reset', { athlete, plan_id: plan.id });
  render();
}

function handleRaceDayTab(tab) {
  resetTimelineFollow();
  state.raceDay = { ...state.raceDay, tab: tab === 'timeline' ? 'timeline' : 'list' };
  persistRaceDayOverlay();
  render();
}

function handleRaceWeekToggle(isoWeek, itemId) {
  if (state.tab !== 'plan' || !isoWeek || !itemId) return;
  const week = (state.plan.data?.weeks || []).find((w) => w.iso_week === isoWeek);
  const item = week?.race_week_checklist?.find((i) => i.id === itemId);
  if (!item) return;
  item.done = !item.done;
  enqueue({ athlete: athleteSlug(), planId: isoWeek, kind: 'week', payload: { [itemId]: item.done } });
  log.info('raceweek.toggled', { athlete: athleteSlug(), iso_week: isoWeek, item_id: itemId, done: item.done });
  render();
  flushRaceDayQueue();
}

async function sendQueuedOp(op, settings) {
  const base = { baseUrl: settings.baseUrl, token: settings.token, athlete: op.athlete };
  if (op.kind === 'items') return patchRaceDayItems({ ...base, planId: op.planId, states: op.payload });
  if (op.kind === 'checklist') return patchRaceDayChecklist({ ...base, planId: op.planId, payload: op.payload });
  if (op.kind === 'meta') return patchRaceDay({ ...base, planId: op.planId, payload: op.payload });
  if (op.kind === 'timeline') return patchRaceDayTimeline({ ...base, planId: op.planId, payload: op.payload });
  let last = { ok: true };
  for (const [itemId, done] of Object.entries(op.payload)) {
    // eslint-disable-next-line no-await-in-loop
    last = await patchRaceWeekItem({ ...base, isoWeek: op.planId, itemId, done });
    if (!last.ok && !last.status) return last; // offline: stop, keep the op
  }
  return last;
}

let raceDayFlushing = false;

/** Sends queued ops oldest first. A network failure (no HTTP status) stops the flush and keeps the
 * op; any other failure drops it (a 404 for a deleted plan must not wedge the queue). An op that
 * was merged with a newer edit while in flight stays queued and re-sends (idempotent). */
async function flushRaceDayQueue() {
  const settings = state.settingsForm;
  const athlete = athleteSlug();
  if (raceDayFlushing || !athlete || !state.online || !isConfigured(settings, state.identity)) return;
  raceDayFlushing = true;
  try {
    for (;;) {
      const op = loadQueue().find((q) => q.athlete === athlete);
      if (!op) break;
      // eslint-disable-next-line no-await-in-loop
      const result = await sendQueuedOp(op, settings);
      if (handleUnauthorized(result)) break;
      if (!result.ok && !result.status) break;
      if (!result.ok) log.error('raceday.sync_dropped', { kind: op.kind, status: result.status, error: result.error });
      const current = loadQueue();
      const idx = current.findIndex((q) => q.athlete === op.athlete && q.planId === op.planId && q.kind === op.kind);
      if (idx >= 0 && JSON.stringify(current[idx].payload) === JSON.stringify(op.payload)) {
        current.splice(idx, 1);
        saveQueue(current);
      }
    }
  } finally {
    raceDayFlushing = false;
    if (state.raceDay.open) {
      state.raceDay.pending = raceDayPendingCount();
      render();
    }
  }
}

// Horizontal swipe on the overlay body switches Checklist <-> Timeline through the same handler as
// tapping the tab. Passive listeners only: vertical scrolling is never blocked. Edit mode, form
// controls and the edit rows are excluded so editing gestures keep working.
let raceSwipe = null;
let raceSwipeHandledAt = 0;
const SWIPE_IGNORE = 'input, textarea, select, label, [contenteditable], .rd-tl-edit, .rd-add';

function onRaceSwipeStart(e) {
  raceSwipe = null;
  const rd = state.raceDay;
  if (!rd.open || rd.editTimeline || e.touches.length !== 1) return;
  if (!e.target.closest?.('#race-overlay-body') || e.target.closest(SWIPE_IGNORE)) return;
  const t = e.touches[0];
  raceSwipe = { startX: t.clientX, startY: t.clientY };
}

function onRaceSwipeEnd(e) {
  const start = raceSwipe;
  raceSwipe = null;
  if (!start || !e.changedTouches.length) return;
  const t = e.changedTouches[0];
  const dir = classifySwipe({ ...start, endX: t.clientX, endY: t.clientY, width: window.innerWidth });
  const tab = swipeTargetTab(state.raceDay.tab === 'timeline' ? 'timeline' : 'list', dir);
  if (!tab) return;
  raceDaySwipeStart = null;
  raceSwipeHandledAt = Date.now();
  log.info('raceday.swipe', { direction: dir, tab });
  handleRaceDayTab(tab);
}

// A swipe must never also tick a checklist item: swallow a click that lands right after one.
function onRaceSwipeClick(e) {
  if (Date.now() - raceSwipeHandledAt < 400 && !e.target.closest?.('.rd-tab')) {
    e.stopPropagation();
    e.preventDefault();
  }
}

let raceDaySwipeStart = null;

function onRaceDayTouchStart(e) {
  const head = e.target.closest?.('#race-overlay-head');
  const body = document.getElementById('race-overlay-body');
  raceDaySwipeStart = head || (body && body.scrollTop === 0 && body.contains(e.target))
    ? e.touches[0].clientY : null;
}

function onRaceDayTouchEnd(e) {
  if (raceDaySwipeStart === null) return;
  const dy = e.changedTouches[0].clientY - raceDaySwipeStart;
  raceDaySwipeStart = null;
  if (dy > 120) requestCloseRaceDay();
}

// Swipe down from the header, or from the top of the body (but never from the map, which owns its
// own drags), closes the sector overlay.
let sectorSwipeStart = null;

function onSectorOverlayTouchStart(e) {
  const body = document.getElementById('sector-overlay-body');
  const inOverlay = e.target.closest?.('#sector-overlay');
  const onMap = e.target.closest?.('svg.cs-map');
  const fromHead = e.target.closest?.('#sector-overlay-head');
  sectorSwipeStart = inOverlay && !onMap && (fromHead || (body && body.scrollTop === 0))
    ? e.touches[0].clientY : null;
}

function onSectorOverlayTouchEnd(e) {
  if (sectorSwipeStart === null) return;
  const dy = e.changedTouches[0].clientY - sectorSwipeStart;
  sectorSwipeStart = null;
  if (dy > 120) requestCloseSectorOverlay();
}

// --- Offline (unchanged) -------------------------------------------------

function updateOfflineBanner() {
  const banner = document.getElementById('offline-banner');
  if (banner) banner.classList.toggle('show', !navigator.onLine);
}

// Tabs whose own tab-content markup depends on `online` (a `.chat-banner`
// notice, and inputs/buttons disabled while offline) -- re-rendered so that
// content actually reflects the new state rather than only the always-in-DOM
// #offline-banner updating. Every other tab either doesn't touch `online` in
// its render function or isn't worth a re-render on a background
// connectivity change (Plan/Settings keep whatever they last rendered until
// the athlete next interacts with them). `resources`: the Approvals
// section's Accept/Flag buttons disable while offline (nothing to
// optimistically apply against -- see renderResourcesTab).
const TABS_SENSITIVE_TO_ONLINE_STATE = ['coach', 'dashboard', 'resources', 'plan'];

function updateOnlineState() {
  state.online = navigator.onLine;
  updateOfflineBanner();
  if (TABS_SENSITIVE_TO_ONLINE_STATE.includes(state.tab) || state.tab === 'roster' || state.tab === 'settings') render();
  if (state.online) {
    maybeCheckOnResume();
    conversationPollTick();
    flushRaceDayQueue();
  }
}

coachScroll.attach();
trackViewport();
window.addEventListener('online', updateOnlineState);
window.addEventListener('offline', updateOnlineState);
// See handleOpenHistoryDetail/handleCloseHistoryDetail/setTab for the rest
// of the detail-view <-> browser-history wiring this closes the loop on.
window.addEventListener('popstate', handlePopState);

appEl.addEventListener('click', onAppClick);
// `toggle` does not bubble, so this listens in the capture phase rather than
// relying on the delegation onAppClick uses. Records the accordion's state
// WITHOUT re-rendering -- the DOM is already in the right shape; this only
// makes the NEXT render reproduce it.
appEl.addEventListener('toggle', (event) => {
  const details = event.target;
  if (!(details instanceof HTMLDetailsElement)) return;
  // Two independently-tracked accordions share this one listener (see each
  // flag's own doc comment at its state declaration) -- deliberately NOT an
  // else-if, though only one class is ever present on a given element, so
  // there's no ordering hazard either way. Every other <details> in the app
  // (e.g. a per-step coaching-cue expand, views.js's .struct-step-toggle)
  // is intentionally NOT tracked here -- its open/closed state resetting on
  // the next re-render is an acceptable, low-stakes tradeoff for a
  // step-level toggle, unlike these two page-level accordions.
  if (details.classList.contains('all-weeks')) state.allWeeksOpen = details.open;
  if (details.classList.contains('glossary')) state.glossaryOpen = details.open;
}, true);
appEl.addEventListener('change', onAppChange);
appEl.addEventListener('input', onAppInput);
appEl.addEventListener('focusin', onBikeFitFocusIn);
appEl.addEventListener('keydown', onAppKeydown);
attachChartProbes(appEl);
attachMapGestures(appEl, { commit: (view) => { state.mapView = view; }, reset: resetCourseMap });
appEl.addEventListener('touchstart', onRaceSwipeStart, { passive: true });
appEl.addEventListener('touchend', onRaceSwipeEnd, { passive: true });
appEl.addEventListener('touchcancel', () => { raceSwipe = null; }, { passive: true });
appEl.addEventListener('click', onRaceSwipeClick, true);
appEl.addEventListener('touchmove', onRaceBodyUserScrollIntent, { passive: true });
appEl.addEventListener('wheel', onRaceBodyUserScrollIntent, { passive: true });
appEl.addEventListener('pointerdown', onRaceBodyPointerDown, { passive: true });
appEl.addEventListener('keydown', (e) => { if (SCROLL_KEYS.includes(e.key)) onRaceBodyUserScrollIntent(e); });
appEl.addEventListener('touchstart', onRaceDayTouchStart, { passive: true });
appEl.addEventListener('touchend', onRaceDayTouchEnd, { passive: true });
appEl.addEventListener('touchstart', onSectorOverlayTouchStart, { passive: true });
appEl.addEventListener('touchend', onSectorOverlayTouchEnd, { passive: true });
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && getOpenSheetKey()) history.back();
  else if (e.key === 'Escape' && state.sectionDrill.open) requestCloseSectionDrill();
  else if (e.key === 'Escape' && state.sectorOverlay.open) requestCloseSectorOverlay();
});
// Re-render once a minute while the timeline is showing so the current/next highlight advances.
setInterval(() => {
  if (state.raceDay.open && state.raceDay.tab === 'timeline') render();
}, 60000);

log.info('app.init', { version: __APP_VERSION__ ?? 'dev' });
updateOfflineBanner();
render();
resumeRaceDay();
flushRaceDayQueue();
loadPlan();
loadPlanLoad();
maybeLoadProfile();
maybeLoadGrants();
maybeRefreshIdentityAdminFlags();
loadMyCoach();
setInterval(conversationPollTick, CONVERSATION_POLL_INTERVAL_MS);
document.addEventListener('visibilitychange', conversationPollTick);
document.addEventListener('visibilitychange', refreshOnResume);
document.addEventListener('visibilitychange', maybeCheckOnResume);
window.addEventListener('focus', refreshOnResume);
// loadPlan() above self-gates on isConfigured and is otherwise unconditional
// at boot; loadHistory() has no such caller-independent self-gate -- until
// now the only caller was setTab's Dashboard-tab branch, so history stayed
// stuck on 'idle' forever if the athlete reopened the PWA with the
// Dashboard already the persisted active tab (state.tab restores from
// localStorage without ever calling setTab, since no navigation happened).
// Covers that case the same way setTab does -- see shouldLoadHistoryNow().
// state.identity is already resolved synchronously above (identity.js's
// currentIdentity() is a plain localStorage read, no network round trip --
// see initialIdentity at the top of this file), so this reads the same
// populated state setTab would.
if (state.tab === 'dashboard' && shouldLoadHistoryNow()) {
  loadHistory();
}
// Same restored-active-tab gap for Resources: a reload while it is the
// persisted tab never goes through setTab, so the cards would never load.
if (state.tab === 'resources' && state.identity?.isLibraryAdmin
  && isConfigured(state.settingsForm, state.identity)) {
  loadLibraryCards();
}

// Registers the service worker with an explicit update *prompt* (see
// vite.config.js's `registerType: 'prompt'`) instead of vite-plugin-pwa's
// silent 'autoUpdate' -- onNeedRefresh fires once a new build has installed
// and is waiting to activate; onOfflineReady fires once the first install
// finishes precaching. Both just fold into state.pwaUpdate (src/pwaUpdate.js)
// and re-render -- see views.js's renderUpdateBanner for the actual banner,
// and handleReloadForUpdate/handleDismissNeedRefresh/
// handleDismissOfflineReady above for the click handlers.
updateSW = registerSW({
  onRegisteredSW(_swUrl, registration) {
    swRegistration = registration ?? null;
    if (state.tab === 'settings') render();
  },
  onNeedRefresh() {
    log.info('pwa.need_refresh', {});
    state.pwaUpdate = markNeedRefresh(state.pwaUpdate);
    render();
  },
  onOfflineReady() {
    log.info('pwa.offline_ready', {});
    state.pwaUpdate = markOfflineReady(state.pwaUpdate);
    render();
  },
});
