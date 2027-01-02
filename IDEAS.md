# Ideas for Swim Coach App
## IDEA 001 - Dragon Fly as theme image
When designing and creating logos, use dragon flies as a theme inspiration

---

## IDEA 002 - Add Daily checkin to PWA.  Ask HRV or body battery, resting heart rate etc.
Expect future integration to source this data from Garmin or Oura
- RHR
- BB/HRV
- Sleep
- How you feel


## IDEA 003 - PWA layout
Tabbed view with these tabs:
- Daily Checkin: Morning stats (IDEA 002)
- Load workout: upload .fit or daily workout image
- Coach Chat: chat bot with coach 
- Plan: show training plan, daily, weekly, periodization, event specific (could merge swim crew features)
- Library: videos, research
- Athlete (may be settings from gear instead of tab): zones, pace, etc.

## IDEA 004 - expansion of research and validation
When new research data is added, agent takes the new data into account on answers

## IDEA 005 - chat agent "I don't know"
when questions asked don't have supporting data - answer clearly - I don't know.  But, record 
the question to trigger developer to do further research.  Ideally follow-up to athlete when further
research answers the question.  Related to this, have expert mode - allow physiologist or professional 
coach ask questions to train the research.

---

## IDEA 006 - RESOLVED (2026-08-25) - research and redesign "compliance" (per-workout vs weekly vs mesocycle)

**Resolution:** renamed the per-workout module/concept away from
"compliance" -- `engine/swim_coach/compliance.py` -> `quality.py`,
`WorkoutCompliance` -> `WorkoutQuality`, `workout_compliance()` ->
`workout_quality()`, and the coach-workouts API's nested JSON key
`"compliance"` -> `"quality"` (`backend/app/routes/coach.py`, consumed by
`web/src/views.js`'s roster tab). `engine/swim_coach/load.py`'s
`compliance()` -- the WEEKLY aggregate with the real 70%/90% thresholds
that drive `/adapt`'s repeat/hold/advance decision -- is untouched and
remains this codebase's sole authoritative "compliance." Naming collision
(problem 1 below) is fixed. Conflated-concepts (problem 2) is addressed by
the rename itself, per this idea's own recommended shape: the per-workout
bundle (distance/duration delta, intensity_match, quality-flag summary) is
kept as one "quality" concept rather than split further, matching the
"keep per-workout signals as quality/execution" recommendation below. No
thresholds, computations, or field semantics changed -- naming and
docstrings only.

Original problem statement, kept for context:

Coach-mode Phase 1 (2026-08) added `engine/swim_coach/compliance.py`'s
`WorkoutCompliance` -- a PER-WORKOUT distance/duration-delta + quality-signal
bundle -- without checking that `engine/swim_coach/load.py` already has an
authoritative, library-cited `compliance()`: a WEEKLY aggregate
(`completed swim distance / planned swim distance * 100`,
`library/03-periodization.md`'s "Compliance" section), with real 70%/90%
thresholds that drive `/adapt`'s actual repeat/hold/advance decision.

Two problems to research and fix, not just rename:
1. **Naming collision** -- two different things in this codebase are both
   called "compliance" today (the new per-workout one has no library
   citation of its own).
2. **Conflated concepts** -- the per-workout module bundles genuinely
   plan-matching fields (distance/duration delta, intensity_match) together
   with genuinely QUALITY fields (cardiac_drift_pct-derived, SWOLF
   degradation) under one name. Standard training-science usage treats these
   as different axes: quality = how well a single session was executed
   (legitimately per-workout); compliance/adherence = did the athlete do
   what was prescribed, normally measured as a PERIOD aggregate (weekly is
   the standard cadence in both research and applied coaching; sometimes
   rolled up to a mesocycle/block for periodization review) -- volume/load
   compliance, session-count adherence, and (less commonly implemented)
   intensity-distribution/time-in-zone compliance.

Before redesigning: research actual standard definitions/citations (Foster
sRPE, the periodization/monitoring literature `load.py`'s existing
monotony/ACWR machinery already draws on) rather than inventing thresholds
again. Likely shape: keep per-workout signals as "quality"/"execution", not
"compliance"; either surface the existing weekly `load.compliance()` in the
coach view as-is, or extend THAT one with intensity-distribution matching if
a richer weekly number is wanted -- don't add a third parallel definition.

---

## IDEA 007 - PAR-Q+ pre-participation health screening

The Physical Activity Readiness Questionnaire for Everyone (PAR-Q+
Collaboration, eparmedx.com): 7 general-health yes/no questions on page 1;
all-NO clears for unrestricted activity, any-YES routes to condition-specific
follow-up (pages 2-3) and potentially the ePARmed-X+ assessment or a
Qualified Exercise Professional referral. Sources: eparmedx.com, PMC
("Public Perceptions on the Use of the Physical Activity Readiness
Questionnaire"), Health & Fitness Journal of Canada's 2023 PAR-Q+ writeup.

Explicitly distinct from the existing `HealthStatus` model: PAR-Q+ is a
one-time (~12-month-valid) **pre-participation** screen done *before*
training starts; `HealthStatus` is the durable, append-only **ongoing**
injury/restriction log used *during* training. Complementary, not
overlapping.

Where it could plug in (options, not decided): onboarding (every new
athlete, any sport), and/or specifically for a true-beginner client (see
IDEA 008's equestrian use case, "middle-aged woman, no fitness base") where
a real pre-participation screen matters more than it does for an
already-training athlete like Renee/Tim.

**Bundles with IDEA 010a (goal-setting's feasibility half):** readiness-to-
train (PAR-Q+) and per-sport starting-state/goal-feasibility are the same
"where is this athlete actually starting from" question, asked from two
angles -- safety vs. capability. Worth building as one coherent "starting
state" capability rather than two unrelated features that happen to both
touch onboarding. See IDEA 008's "Agreed first build" note.

## IDEA 008 - Multi-sport expansion

Motivation: given the friction getting Renee comfortable with the app,
worth exploring other use cases rather than betting everything on one
athlete/one sport as the validation case. Came out of a long conversation
with Tim.

**Five use cases:**
1. **Tim: rucking + running as primary training focus, cycling as
   recreational mixing-in (not a focus).** Tim is already a live athlete
   (currently swim-tracked) -- real, motivated, immediately available test
   case for a second primary-sport discipline.
2. **General fitness support for a primary sport the engine doesn't itself
   manage** -- e.g. strength+mobility programming for a golfer or
   equestrian, where the golf/riding activity itself isn't planned by this
   system, only the supporting conditioning work.
3. **Horse-riding, skills-first**: amateur riders bring their horse to
   lessons with a human trainer, then follow a home training plan between
   lessons -- more skills-progression than fitness-progression, but could
   also serve a true fitness-beginner (a middle-aged woman with no fitness
   base) who needs a real strength/core-building progression to support
   riding mechanics (remounting, sitting a trot correctly).
4. **Expand the research agent** (already IDEA 004) -- becomes more
   necessary once multiple primary disciplines exist, since each needs its
   own evidence-grounded library content rather than everything flowing
   through swim's `[ADAPTED: cycling|running|tri|general-endurance]`
   one-directional tagging convention.
5. **Andrew himself, as a cyclist (mountain bike + cyclocross) + strength.**
   Real and time-sensitive, not hypothetical -- final stretch leading into
   cyclocross season, wants to tighten up his own plan soon, interest on par
   with Tim's. MTB/CX has its own intensity model (power/HR-anchored, not
   pace-anchored like swim or running) and its own injury/load concerns --
   a genuinely different test of "generalize the one engine" than Tim's
   case, not a duplicate.

**Hard constraint, motivated by a real, current trust problem:** an
athlete must only ever receive guidance matching their own sport(s).
Renee already doesn't trust the app because she perceives it to be cycling
specific -- notably while the system is still swim-only today, which is
worth a separate, small look independent of this roadmap (UI copy, a stray
reference, something in the coach persona). If she decides to use the app
and it ever surfaces cycling guidance to her, that misperception becomes
justified and trust gets worse, not better. Whatever multi-sport work
ships must scope guidance/grounding strictly to each athlete's own
configured sport(s) -- this is a first-class acceptance criterion, not a
nice-to-have, from the very first build, not retrofitted later.

**On the `mtb-skills` repo** (Andrew's other project, currently used only
as a template source for this project's Vite/CI scaffolding): it has
genuinely stronger infrastructure worth mining separately for swim-coach's
own roadmap -- a real ITG/prod environment split, RLS (swim-coach's own
Supabase setup currently defers this -- service-role-only from the backend
today), and magic-link email auth (swim-coach uses Google sign-in). More
directly relevant to use case 3 (horse-riding): `mtb-skills` is built
around **skills progression** -- tracking skill acquisition within a
progression and providing guidance for advancing further along it. A
strong candidate architectural template for a "skill session" concept this
codebase doesn't have yet (no existing session type distinct from
swim/strength/recovery/cross_train captures skill-acquisition progress).
Worth a real look at `mtb-skills`' design before inventing this from
scratch, whenever that use case is taken up.

**Architecture direction (confirmed):** generalize the *same* engine
rather than bolt on a separate simplified track for non-swim clients --
but with genuine per-discipline research grounding where the physiology
actually differs (rucking's load-carriage/connective-tissue progression is
its own evidence domain, the same *shape* of concern as swim
shoulder-loading but not the same research, not a copy-paste). By
contrast, generic strength+mobility work *supporting* a primary sport the
engine doesn't manage (golfer, equestrian) can be more genuinely
shared/reusable across disciplines -- though published strength-and-
conditioning research depth varies a lot by discipline (much more exists
for golf than for recreational riding), so a shared library file can't
pretend to equal evidentiary footing across every sport it covers.

**Technical grounding** (direct codebase investigation, so a future
reader doesn't have to re-derive it):
- *Already sport-agnostic, reusable as-is*: `load.py`'s sRPE/HR-TRIMP/
  duration-only load tiers, `daily_loads()`, `monotony()`,
  `acute_chronic_ratio()`/ACWR, `ctl_atl_tsb_series()` (pure math over
  `dict[date, float]`, no `Sport` references); the `WorkoutStructure`/
  `WorkoutStep`/`WorkoutRepeat` structured-workout IR mechanism;
  `adapt.py`'s top-level decision-table skeleton (wellness + load-ratio +
  compliance -> cut/repeat/hold/advance); `scaffold_macro`'s block-share/
  ramp-cap/taper-decay arithmetic; the `_pick_days` scheduling helper;
  `Athlete`'s pydantic model itself (CSS pace / pool_schedule already
  optional, nothing hard-required at the model level).
- *Swim-hardcoded, real work needed*: `Sport` is a closed
  `Literal["swim_pool","swim_ow","strength","recovery","cross_train"]`
  (`models.py`) -- `cross_train` is explicitly a logging-only catch-all
  ("the planner never schedules it"), not usable as a real second primary
  sport; `WorkoutStep.modality` is closed to `Literal["swim","strength"]`,
  an even harder constraint since it's per-step, not per-session;
  `zones.py` is 100% CSS-pace-anchored, no HR- or RPE-anchored zone table
  actually implemented (despite the schema already tolerating `"hr"`/
  `"rpe"` as valid anchor values); `plan.py`'s `generate_week` swim
  content (pool-day placeholders, CSS-driven session durations, the
  long-swim ladder) is swim-specific by *content*, not just parameter --
  needs a parallel implementation per discipline, not a config flag;
  `load.compliance()` and `weekly_volume_m()` are hardcoded to swim
  distance (`_SWIM_SPORTS` filter) -- a non-swim-primary athlete would
  show 0% compliance every week regardless of real training delivered;
  `provision.py` hard-raises `ValueError` on a missing CSS pace, blocking
  onboarding of any non-swim-primary athlete today; `Event.distance_m` is
  required (`gt=0`) and is `scaffold_macro`'s only entry point -- a
  non-distance goal (general fitness, riding skills) has no macro-plan
  path at all without inventing a fake distance; the library's
  `[ADAPTED: ...]` tag convention is directionally built assuming swim is
  always the discipline being adapted *to* (65x
  `[ADAPTED: general-endurance]`, all flowing into swim conclusions -- no
  reciprocal tag exists); the coach system prompt (`backend/app/
  context.py`'s `PERSONA_AND_RULES`) opens "You are the swim-coach AI
  coaching agent," and both `INDEX.md`'s routing table and `context.py`'s
  keyword router are 100% swim-vocabulary, including the *default*
  fallback grounding.
- *Closest existing analog for horse-riding*: the already-shipped
  `has_pool_coach`/`pool_coach`-source/`set_pool_coach_status` pattern -- a
  real external human (the pool coach) hands out content reactively, the
  engine plans the periodization around it. Conceptually exactly the shape
  needed for "trainer gives a lesson, engine plans the home training
  between lessons," but currently named and scoped entirely to pool
  swimming across `plan.py`/`models.py`/`backend/app/tools.py`/
  `library/06-long-swim-progression.md`.

**Rough relative sizing** (future prioritization, not a commitment):
- Smallest lift: general strength+mobility-only client (golfer/equestrian)
  -- most machinery already works; main blockers are `Event.distance_m`
  required and `compliance()`'s swim-distance hardcoding, both narrow.
- Largest lift: a second full primary-sport discipline with its own
  zones/pace system and periodization content (Tim's rucking+running) --
  touches `Sport`/`modality` enums, `zones.py`, `plan.py` content,
  `adapt.py`'s downstream, library, persona/routing. But real and live
  today, unlike a hypothetical.
- Different shape, not strictly bigger/smaller: horse-riding --
  generalizing the pool-coach pattern, but needs a new "skill session"
  concept and no distance-free progression model exists yet; pushes
  furthest from the current swim-only framing.

**Agreed first build:** relax `Event.distance_m`-required so
`scaffold_macro` has a path for a non-distance/per-discipline goal,
alongside generalizing `compliance()`/`weekly_volume_m()` beyond
swim-only. This is also where PAR-Q+ (IDEA 007) and goal-setting's
feasibility half (IDEA 010a) naturally bundle in -- per-sport starting
state, readiness-to-train, and a non-distance goal path are really one
"establish where this athlete actually is" capability, not three separate
ones. This is a confirmed starting point, not just the cheapest option on
a list.

**Ordering after that, confirmed (2026-09):** 2) **Andrew's own cyclist
case goes first**, deliberately, over Tim's rucking/running case --
Andrew's own reasoning: cycling is different enough from swim to expose
real multi-sport design limitations, but well-grounded enough (unlike
rucking) to build with confidence rather than guessing. A source-verifying
research pass this session (see IDEA 010's sibling research note, or ask
for it directly) confirmed this reasoning is sound: cycling has a real,
deep, well-established zone framework (Coggan/Allen power zones) and,
notably, the engine's OWN existing CTL/ATL/TSB machinery (Banister
model, adapted into TrainingPeaks' TSS by Andrew Coggan) is confirmed to
be genuinely cycling-native and well-grounded -- the code's existing
"unverified for swimming" flag on those constants is precisely accurate,
not overcautious. Rucking, by contrast, has a real, solid injury/
load-carriage literature (Knapik et al. 2004, *Military Medicine*,
confirmed) but **no validated zone framework or progression-rate research
at all** -- exactly the "library gap to fill" Andrew is deferring to
after cycling exposes the platform's general shape.
3) **Tim's rucking+running case follows**, explicitly expected to need
more original library work (no borrowed zone/progression framework to
lean on for rucking specifically -- running itself is well-grounded, Jack
Daniels' VDOT zones, real research on both sides of the "10% rule" debate).
4) horse-riding, once the platform is proven on a second real primary
sport. 5) research-agent expansion (IDEA 004), higher-value once 2/3
create real cross-discipline research need, though technically
independent and could be pulled forward earlier -- Tim's own app (IDEA
009) and any real training data he shares are direct inputs here.

**Cycling build's concrete technical requirements (Andrew, 2026-09), to
ground the next planning pass rather than re-derive them:**
- **Power-based training** -- Andrew trains with a power meter; the zone
  model should be FTP/Coggan-based, not HR/RPE-only (confirmed
  well-grounded research above), though HR/RPE-only must stay supported
  for other athletes (Tim has no outdoor power meter, only HR/RPE outdoors
  and power when on a trainer -- the zone model can't assume power is
  always available).
- **Two distinct structured-workout delivery paths, not one:**
  - **Indoor/trainer** -- workouts come from TrainerRoad or need to be
    delivered as a `.zwo` file for MyWhoosh (a smart-trainer app). A real,
    working, already-built skill for exactly this exists in a sibling repo:
    `workout-to-zwo` (`/home/ashaber/projects/workout-to-zwo`) --
    TrainerRoad-description-or-structured-block-list -> valid `.zwo` XML,
    with real parsing rules for repeats/ramps/steady-state/cadence and a
    worked example. Currently a prompt-driven Claude Code skill (SKILL.md
    parsing rules for an LLM to follow), not deterministic Python -- if
    reused inside swim-coach, matching this project's own "engine owns all
    plan math, never hand-compute in chat" standing rule would mean porting
    the parsing logic to deterministic Python (`engine/swim_coach/`,
    alongside `garmin_export.py`), not just invoking the skill as-is.
  - **Outdoor** -- must go to Garmin, which is exactly what this project's
    existing intervals.icu bulk-push pipeline already does for swim/
    strength (`garmin_export.to_garmin_fit_workout`, base64 + POST to
    intervals.icu's `events/bulk` endpoint, "Push to Garmin" button/tool --
    see ROADMAP.md's "Now/Next" section). Extending that existing pipeline
    to a new sport, not building a new one.

**Cross-cutting, applies regardless of order:** the guidance-scoping
constraint above must hold from the first build onward, not be retrofitted
later.

**Cross-cutting addendum (2026-09-12), confirmed with Andrew: bundle the
sports-registry refactor into whichever build adds the next real sport(s),
not before.** Live defect-round work this session found the same
"scattered per-sport facts, no single source of truth" pattern in the PWA
(`web/src/plan.js`'s dot-color map, `workouts.js`'s label/detail maps,
`views.js`'s distance-display check -- each maintained separately, and
`bike`'s dot color had already silently drifted when it was added
engine-side). Consolidated into a new `web/src/sports.js` registry
(PR #183) -- but a matching backend check found the pattern is smaller and
narrower there: most `sport == "bike"`-style branches in `plan.py`/
`adapt.py`/`tools.py` are legitimate algorithm dispatch (swim vs. bike
generate real different plans, not a data-driven variation), not
display-fact duplication. Only two genuine per-sport facts are actually
duplicated backend-side -- the FTP-vs-CSS threshold lookup (identical
`ftp_watts = athlete.ftp_watts if primary_sport == "bike" else None` at
`backend/app/tools.py:2018,3614,4133`) and the distance-vs-duration volume
unit (`tools.py:4749,4786`, `backend/app/context.py:1362`, all three
independently re-deriving the same "is this a swim-distance sport" fact).
`backend/app/routes/garmin.py`'s `_SESSION_SPORT_TO_GARMIN_SPORT` is
already the right shape for this -- a small, real per-sport table -- and is
the pattern to extend, not the full frontend registry's shape ported
verbatim.

Andrew's own framing for why this waits: *"It would have been ideal to
validate the refactor when adding two sports but will suffice doing
together"* -- swim+bike alone can't prove a registry design generalizes;
run/ruck (this idea's own item 3) actually adding two more real, different
sports is the right moment to build AND validate the backend registry at
once, not retrofit it onto two sports now and hope it holds for a third.
Also fold in then: the API-layer question of whether the Python and JS
registries need a shared source of truth (today they're two independently-
maintained copies that can only drift, not two views of one truth -- e.g.
`web/src/views.js`'s `SPORT_OPTIONS` array, the manual-log-workout form's
sport dropdown, is a FOURTH undiscovered copy PR #183 itself missed,
found only while writing this note) -- at minimum a contract test pinning
the Python `Sport` literal against the JS registry's keys, at most serving
sport metadata from the API so the frontend derives from backend truth
instead of mirroring it (a real architectural change: new/extended
endpoint, frontend refactor, and PWA offline-cache design since this app
is offline-first -- genuinely part of the same "add real sports" body of
work, not before it).

## IDEA 009 - Lessons from Tim's own AI coach app (not a document -- a real, running app)

**Correction (2026-09):** IDEA 009 originally assumed Tim would send an
updated panel-of-experts *plan document*. What actually arrived is
different and more interesting: the source of a real Claude-Code-based
training-coach app Tim built and is *currently using for his own live
training* (`AI Coach - Sharing Version`, a sibling project, not part of
this repo) -- general-purpose across endurance sports (intervals.icu-
integrated, not swim-specific), with an athlete-facing UX built around
slash commands (`/intake`, `/plan`, `/block`, `/checkin`, `/redteam`, ...)
and Claude Code skills/agents rather than a bespoke PWA. Reviewed
read-only this session; nothing copied in -- the concepts below are worth
learning from, not the code or prose itself.

**Architectural contrast worth naming plainly** (Andrew's own observation):
Tim's app has comparatively little of an explicit, curated research
library the way this project's `library/` does -- it leans instead on
"the data available to Claude" (the model's own latent sports-science
knowledge) wrapped in a set of behavioral constraints and review layers,
rather than pre-curated, cited evidence files. Two real, defensible
strategies for the same underlying goal (don't let the coach say something
ungrounded) -- worth being aware this project chose the more expensive,
more auditable path (explicit citations, `[EVIDENCE]`/`[ADAPTED]` tags,
`Confidence:`/`Test:` lines) rather than assuming it's the only reasonable
one. Not a recommendation to switch -- this project's evidence discipline
exists for good, already-documented reasons (see `library/00-conventions.md`'s
account of a past fabricated-citation incident) -- just an honest
comparison point.

**The "four experts including red team" turned out to be two different,
genuinely worth-noting things, not one:**

a. **The "four experts" (physiology, coaching craft, psychology, sports
   medicine) are NOT four separate model calls.** Tim's own `CLAUDE.md`
   is explicit: *"Speak as 'I'. You are one coach, not a team... The
   `coach` skill reasons from four perspectives... That is internal."*
   One model, one call, instructed to reason through four lenses --
   cheap, not a multi-agent fan-out. Directly answers the token-cost
   worry this idea originally raised.
b. **Red team IS a separate subagent call, but bounded by design to
   exactly the moment Andrew already guessed -- plan build/revision, not
   chat.** `.claude/agents/red-team.md`: a single Sonnet subagent,
   invoked only "before a macrocycle or training block is shown to the
   athlete, and before any significant plan adjustment," never
   per-message. Notably well-disciplined as a prompt: explicit
   anti-padding instruction ("a plan with one real problem and six padded
   ones is a bad review, because the coach learns to discount you"),
   capped at 6 objections, terse structured output (verdict, ranked
   objections with severity/evidence/consequence/suggested-fix, a
   "fragile points" closer). **This is the one genuinely transferable
   idea**: an adversarial review pass before a plan reaches the athlete,
   bounded to plan-build/revision moments -- maps cleanly onto this
   project's existing draft-then-confirm tools
   (`propose_injury_adapted_taper`, `draft_macro_plan`) as a real, new,
   cost-bounded capability, not replacing the coach's own reasoning.

**Independently valuable, separate from the panel/red-team question:**
Tim's `docs/lessons.md` (real, hard-won intervals.icu integration
findings, not athlete-specific) has at least one finding worth checking
against this project's own code directly: *"intervals.icu stores
`hr_zones` as absolute bpm but `power_zones`/`pace_zones` as percentages
of threshold. Treating them uniformly produced heart-rate zone tops well
above the athlete's actual maximum -- physiologically impossible, but
plausible-looking output... silent, looked plausible until checked against
physiology."* Also flagged there: inherited/estimated threshold values
silently masquerading as measured ones (directly relevant to CSS-pace and
any future FTP onboarding under IDEA 008), and CTL/ATL reading
artificially low for "today" while the day's data is still uploading.
Worth a real check whether this project's own intervals.icu sync
(`backend/app/sync.py`) has either latent bug, independent of anything
else in this idea.

**Original two uses, still real, once/if Tim shares actual training
content from his history rather than just the app's source:**

a. **Source identification** -- who are the real coaches/physiologists/
   methodologies behind Tim's training that this project's library should
   be citing and thinking like, for rucking/running -- direct input to
   IDEA 004 (research-agent expansion) and to any new discipline-specific
   library files under IDEA 008.
b. **Workout generation/validation** -- Tim's own real workouts (not the
   app's code) as a candidate source for enriching library session-
   template content or as a validation benchmark for this engine's own
   generated/ad-hoc workouts, same validate-don't-copy discipline already
   proven on Renee's taper.

## IDEA 010 - Goal-setting module

Motivating gap, concrete and real: Tim told the AI coach his goal was to
run a 3:45 mile by end of year, and the coach responded "great goal" -- no
grounding at all in whether that's realistic given his actual starting
state. Arguably a real instance of this project's own standing principle
being violated in spirit (deterministic engine owns all plan math, never
hand-compute/eyeball in chat) -- the coach made an implicit feasibility
judgment with zero engine backing.

Two distinct halves, worth keeping conceptually separate in any future
build:

a. **Feasibility grounding (deterministic, engine-side).** Given an
   athlete's actual starting state, assess whether a stated goal is
   realistic in the stated timeframe, the same way
   `propose_injury_adapted_taper` grounds a taper in real CTL/ATL math
   rather than vibes. Real data already available to draw from:
   `Athlete.dob` (age, already a model field), the athlete's real logged
   training history and current fitness trajectory
   (`load.ctl_atl_tsb_series`, `daily_loads`, `weekly_volume_m`/
   `monotony`), and whatever discipline-specific progression norms the
   library ends up holding once IDEA 008's multi-sport work lands.
   Extends "the engine owns plan math" to "the engine also owns
   goal-feasibility math," not just week-to-week planning. Bundles with
   IDEA 007 (PAR-Q+) -- see IDEA 008's "Agreed first build."
b. **Goal ideation (conversational, coach-side).** SMART goals are a
   *validation/structuring* framework for a goal you already have -- they
   don't help you find the right goal in the first place. E.g. "I want to
   podium at CX races this year" is a real aspiration but underspecified;
   before SMART-izing it there's a needed step of turning a vague
   aspiration into candidate concrete goals (which race, what field
   size/category is realistically competitive, what does "podium"
   actually require relative to current state) -- informed by (a)'s
   feasibility grounding -- and only then SMART-validating the result. A
   conversational "goal discovery" capability sitting *before*
   SMART-goal-setting, not instead of it.

### Update 2026-12-05 -- research, Jonathan/Derek interview, build plan

**Trigger:** Andrew wants to run goal setting for 2027 right after the CX
season ends (last race 2026-12-06). He doesn't arrive with an outcome that
just needs a SMART wrapper -- he wants to be *guided through reflection* to
the right goals, then optionally SMART-ify them, or skip SMART and keep the
goal open.

**Research (quick pass, abstracts only -- cite by title+author):**
- Swann et al., "The (over)use of SMART goals for physical activity
  promotion: A narrative review and critique" (Health Psychology Review):
  SMART has no theory behind it, is applied inconsistently, and may cause
  harm (pressure, then dropout). Swann's small walking study: open goals
  felt less pressured than SMART goals, and participants were more
  interested in repeating the session. Same author on both papers; small n.
  => "Skip SMART, keep the goal open" is a legitimate end state.
- Williamson, Swann & Bennett, sport goal-setting meta-analysis: process
  goals d≈1.36 on performance, performance goals d≈0.44, outcome goals
  d≈0.09. Specific goals did not beat non-specific ones.
  => The outcome goal sets the direction; process goals are what the weekly
  plan serves and tracks.
- Sheldon & Elliot, self-concordance model: goals that come from the
  athlete's own values get more sustained effort, and hitting them does more
  for wellbeing. Replicated in sport (210 athletes).
  => Find the "why" before choosing the goal.
- Also in scope: Oettingen's WOOP / mental contrasting plus Gollwitzer's
  implementation intentions (obstacles and if-then plans); motivational
  interviewing's evoke-don't-tell stance. Not verified in this pass.

**Jonathan & Derek Teel, Ask a Cycling Coach -- trusted source per Andrew
(tag `Coach judgment:`, not [EVIDENCE]):**
- *Is it really yours?* Are you choosing this because people expect someone
  like you to do it, or because you want it? (Jared feeling he "should" race
  MTB.)
- *Discovery prompts:* "What's the coolest thing I'm personally capable of?";
  break past races down into what you enjoyed most (prep, execution, what
  you remember fondly) and look for that mix in something new.
- *Real goal vs. announced number:* Derek's real goal was "how much vert can
  I ride in 24h", but he announced "double Everest", which made it pass/fail.
  Record the real goal alongside any number.
- *No race is a valid goal:* in TrainerRoad's data the median athlete has
  two races a season and ~80% have none, and they still improve.
- *Accountability vs. pressure:* real accountability is someone with a say
  in your life who knows why the goal matters (a spouse). Announcing it to
  an audience is pressure: it works until it breaks you. Ask first: "Is
  this for accountability, or for the dopamine hit?" For goals that run all
  day (nutrition), get the household's agreement before starting.
- *Plan for who you are now, not race-day you.* Something beats nothing;
  treat "I'm all in" as a red flag. Coming back from a layoff, start at 5h a
  week, not last year's 18.
- *Consistency beats volume* (TrainerRoad vendor data, no methods
  published): a steady 2-4 h/wk improved 20-minute power ~4x more than
  8-10 h/wk with big swings.
- *Setbacks:* when a new problem shows up, hold steady, fix it, then push
  again.
- *Self-worth is separate from results.* Post-race slump comes from saving
  all the gratification for race day. Count wins along the way, and plan
  the post-goal phase in advance: an intentional break, then maintenance,
  plus a deadline for choosing the next goal. Celebrate in line with your
  values, not with a rebound binge.
- *Don't set a big goal before the body is ready* (Derek's Everest attempt
  six weeks after his crash). Check the goal's timing against HealthStatus.
- Dropped: "10x more likely if written down" (pop statistic).

**Context for the first run (Andrew, 2026-12-05):** the CX season ends
12-06. In the off-season he'll mix rock climbing, swimming/gym and skate
skiing for mental freshness, so he's hungry to be back on the bike in
spring. This is the "intentional break" step the interview should
recognise. 2027 direction is ultra MTB (possibly 24h). Rock climbing has no
`Sport` value yet (today it would be cross_train); per the full-load-ingest
rule it must still count toward load.

**Build plan** (each phase its own PR, test-first; build delegated to Sonnet):

Phase 0 -- library card (no code). `library/50-goal-setting.md`: the
research above with the evidence tags, the Jonathan/Derek points as
`Coach judgment:`, and the question bank. One line each in INDEX and
reference_list (they are always loaded, so keep the token budget small).

Phase 1 -- data model + storage (engine).
- `Goal` pydantic model (`schema_version`):
  - id, athlete_id, created, status (draft / active / achieved / released /
    revised), season label
  - `level`: outcome | performance | process; `parent_id` links a process
    goal to its outcome
  - `statement` (the athlete's words) and `why` (the athlete's words,
    verbatim)
  - `real_goal` (the curiosity/aim behind any number)
  - optional `metric` / `target_value` / `target_date` / `event_id`:
    present means SMART-ified, absent means an open goal, and both are
    valid
  - `minimum_version` (what counts on a bad week)
  - `obstacles[]` + `if_then[]` (WOOP)
  - `shared_with` (free text: who knows and why; private by default)
  - `after_plan` (break / maintenance / decide-by date)
  - `review_on` date
- Never deleted: a change retires the old goal (same pattern as
  AthleteNote).
- Storage: YAML + DB, mirroring the AthleteNote path; a `cli validate`
  covering it; DB migration (applied manually -- see the
  db-migrations-are-manual memory).
- Replace the regex in `_check_goal_reality` with a structured read of a
  performance goal (keep the regex as a fallback for old plans).

Phase 2 -- engine reflection inputs (deterministic, no LLM).
- `season_review(athlete, start, end)`:
  - races and results/debriefs
  - CTL peak and its date
  - per-sport volume mix
  - consistency, as the week-to-week SD of hours and the number of zero
    weeks
  - key sessions done vs. skipped
  - injuries/health notes in the window
  - the coach cites these numbers, never computes them itself
- `goal_feasibility(goal, athlete, today)`: first slice of IDEA 010a:
  - W/kg and FTP, and CSS pace, using the existing progression and age
    constants
  - runway (weeks to the target date) vs. the established_base and
    return-from-layoff ramp rules
  - returns advisory findings (realistic / stretch / unlikely + why),
    never a block
- Unit tests on fixture athletes.

Phase 2b -- goal feasibility checker (Andrew, 2026-12-05; the core of IDEA
010a). Two independent limits; a goal is judged against BOTH:
1. **Sport ceiling (human limit).** Per sport/metric, a ceiling table from
   world and age-group records (marathon, 1500 m swim, 1 h power / W/kg,
   etc.), adjusted for age and sex. A goal at or beyond the ceiling is
   refused (e.g. a 2:00 marathon), UNLESS the athlete's own logged history
   is already near that ceiling (an elite case). This is a NEW HARD RAIL,
   explicitly requested by Andrew, alongside the existing safety rail -- the
   "goal to set a world record in 6 months" case from IDEA 018's design
   note.
2. **Athlete progression limiter (personal limit).** From the athlete's own
   history:
   - current value and season/lifetime best
   - realistic gain rate per year, by training age, age-related decline,
     and whether it's a rebuild to a previous best (faster) or a new
     high (slower)
   - runway to the target date
   - established_base and return-from-layoff ramp rules

   Output bands:
   - realistic
   - stretch
   - unlikely: the athlete must explicitly acknowledge it; recorded like a
     ConfirmationRecord
   - beyond-ceiling: refused, per rule 1
3. **Calibration anchors (Andrew, 2026-12-05, acceptance tests):**
   - season-best FTP 278 W → a 300 W goal for 2027 (+8%) must come back
     realistic or stretch
   - a 360 W goal (+29%) must come back unlikely (a sharp warning), not
     realistic
   - 2:00 marathon with no running history → refused
4. **Requirements:**
   - Every rate and ceiling cites a library file; this replaces the
     PROVISIONAL `MAX_REALISTIC_ANNUAL_GAIN_FRACTION`.
   - Needs a research card on trainability: annual FTP/VO2/CSS/run-pace
     gains by training age and masters decline, plus the record tables.
     Source-verifying research goes to Fable.
   - Uses the athlete's real data only (logged FTP/CSS history, races,
     results). With no history in a sport, assume a novice with high
     uncertainty and give a wide band, never "realistic" for an elite
     target.

Phase 3 -- `/goals` coach skill + backend tools (conversational).
- Flow:
  1. look back (season_review)
  2. why / values (self-concordance check)
  3. diverge: the coach proposes candidates at all three levels, including
     "no race"
  4. reality check (goal_feasibility)
  5. converge: one headline goal + supporting process goals, plus WOOP
     obstacles and if-then plans
  6. optional SMART pass; the athlete may decline
  7. accountability and the after-plan
- Coach style: ask, reflect back, evoke; one question at a time; save the
  athlete's words verbatim.
- Guardrails:
  - goal timing against HealthStatus / pain → stop-and-assess
  - identity/self-worth language → gentle probe
  - never "great goal!" without feasibility
- Backend tools: `get_season_review`, `check_goal_feasibility`,
  `save_goal`, `list_goals`, `revise_goal`. Add the routing keyword for
  goals.
- Hand-off: active goals feed the macro `architecture` / season-macro
  authoring; `/adapt` reads process goals and surfaces any that are due for
  review (`review_on`).

Phase 4 -- PWA (later, optional): a goals card on the plan view (headline,
process goals with streaks, minimum version). Read-only first; the
interview stays in chat.

**Definition of done (phases 0-3):** unit tests green; Andrew completes a
real 2027 goal interview in chat; the resulting Goal records validate, show
up in the next macro authoring session, and come back up at the first
review_on date.

**Open questions:** whether rock climbing gets its own Sport value (load
model, plus wellness questions such as finger/shoulder); whether
season_review should also run automatically when a season's last A-race
finishes.

## IDEA 011 - Goal-specific interval-structure research (the sharpen-phase content gap)

Found live, not speculated: the established-base "sharpening" macro shape
(built for Andrew's real cyclocross case -- `scaffold_sharpening_macro`,
`hold -> sharpen -> taper`) correctly recognizes *whether* an athlete needs
a base-building phase at all (a real, goal-independent signal derived from
logged training history), but the actual session CONTENT generated within
the sharpen phase is not goal-aware -- it's the four interval templates
built specifically for CX (sustained threshold, over/unders, short-short
VO2, race-pace), and would be wrong for a structurally different goal (e.g.
a hypothetical ultra-endurance event needing extended steady-state work and
fueling rehearsal instead of short high-intensity efforts). Andrew's own
framing: this needs real research into how interval STRUCTURE should map
to (a) the specific physiological adaptation being targeted and (b) how
that adaptation serves a given goal's actual demands -- not assumed to
generalize from one goal (CX) to a structurally different one.

Confirmed hypothetical for now (Andrew has no actual competing goal today)
-- captured so it's not lost, not because it's urgent. Natural next step
once a second, genuinely different goal type is real (a distance-endurance
event, a skills-based goal, etc.): research the interval taxonomy for THAT
goal type the same way `library/24-cycling-periodization-intervals.md` did
for CX, rather than assuming the existing four templates transfer.

## IDEA 012 - Autoregulation: adapting future workouts from real performance/RPE signal

Andrew's stretch-goal framing, verbatim in spirit: analyze the quality and
RPE of a completed workout to adapt FUTURE workouts to match what the
athlete is actually ready for -- and skepticism, also verbatim in spirit,
that TrainerRoad's marketing (positioning this as achievable only through
their proprietary ML) is overselling a simpler mechanism.

**That skepticism is well-founded, checked against real research this
session, not just asserted:** autoregulation (adjusting training load in
real time based on RPE, reps-in-reserve, or session performance) is a
real, peer-reviewed exercise-science concept -- used in BOTH strength and
endurance training, not ML-exclusive or proprietary. The core mechanism
(use a completed session's real performance/RPE signal to inform the next
prescription) is achievable with rule-based, deterministic methods, matching
this project's own "engine owns plan math, agent applies judgment"
architecture. Where ML *could* add real value -- large-scale pattern
detection across many athletes' data, fine-grained personalization -- swim
coach doesn't have that data volume and isn't claiming to compete on it;
the honest, achievable version here is a principled autoregulation rule,
not a marketing-scale claim.

**Real, already-existing foundation to build on, not a green field:**
`engine/swim_coach/quality.py`'s `workout_quality`/`session_target_load_au`
already compute a per-workout planned-vs-actual load delta (`load_delta_
pct`) -- but that module's own docstring states plainly it is "purely
informational... never wired into weekly rollups or adaptation decisions."
This is exactly the raw signal autoregulation needs, already built,
deliberately inert.

**The real precedent for how to wire it in safely already exists too, and
should be followed, not reinvented:** `library/17-wellness-load-integration.md`'s
own "Recommendation, not yet built" section (a different question --
wellness/HRV contradiction signals -- but the same underlying caution)
explicitly argues AGAINST auto-wiring an unvalidated signal into
`adapt_week`'s decision path, recommending instead a purely informational
flag (`"confirming"|"contradicting"|"insufficient-data"`-shaped) that a
human/coach reviews, never an automatic plan rewrite. Apply the same
posture here: a real autoregulation build should start as an informational
signal surfaced to the coach (e.g. "this athlete has consistently under/
over-performed prescribed RPE for N sessions -- consider adjusting"), not
an automatic engine decision from day one.

Not built here -- captured as a real, well-grounded stretch goal, with its
building block already in the codebase and its safe-wiring precedent
already proven correct once.

## IDEA 013 - The 5-session-slot ceiling on a generated bike-primary week

Found live, not speculated: building Andrew's real first cyclocross week
(2026-W38) through the coach, the generator produced exactly 5 sessions and
there was no mechanism to represent a 6th day. Root cause is two flat
constants plus a modify-only override path:

- `plan.BIKE_SESSIONS_PER_WEEK = 3` -- a hard cap on bike sessions per
  week, independent of how many days the athlete actually rides. Andrew
  rides 4-5 (Tue intervals, Wed MTB, Sat, Sun group ride) on top of Mon
  skills.
- `plan.STRENGTH_SESSIONS_PER_WEEK = 2` -- added on days the 3 bike
  sessions didn't use (`_bike_week_sessions_with_strength`).
- 3 + 2 = 5 is the whole week. `_apply_session_overrides` in
  `backend/app/tools.py` matches each override to exactly one *existing*
  session by date+sport and errors ("no session matching date ...") when
  none exists -- it can modify a generated slot but cannot append a new
  one. So the coach could not add Sunday 2026-09-20 (day 2 of the Season
  Opener race weekend); it had to be left for manual post-hoc logging.

Contributing gap: a bike-primary athlete has no `pool_schedule`-equivalent
field for weekly training-day pattern / frequency (the `_bike_week_sessions`
and `_spread_days_evenly` docstrings both note this explicitly). Without it
the engine can't know Andrew's Mon/Tue/Wed/Sat/Sun rhythm, so it both caps
the count and places days generically (`_spread_days_evenly` -- evenly
spaced, not the athlete's real pattern).

Related but distinct (same live session): generated skills/race days carry
the right `purpose` label but the wrong prescribed `structure` -- e.g. a CX
skills Monday still shows "3x10min threshold interval" content because
there is no skills-day content template, only the 4 CX interval templates
from `library/24`. A `structured` override can hand-author it, but there's
no generated starting point.

Natural fix direction (a "cleanup" build, per Andrew's own framing): an
athlete bike-frequency/day-pattern field feeding a non-flat
`BIKE_SESSIONS_PER_WEEK`, plus either an add-session path in
`session_overrides` or an explicit day-count parameter on
`create_week_plan`/`replace_week_plan`. Captured now so the concrete
repro (W38, the missing Sunday race day) isn't lost.


## IDEA 014 - Intervals as a progression rather than rotation

Intervals are made up of a zone target - e.g., VO2 where sets are made up of 
durations and repeats.  An athlete has to build the fitness and mental
fortitude to complete longer set durations.  Before prescribing a 5x2min VO2, 
the athlete should have worked up to it with 15x15, 30x30 float sets, 7x1min vo2 
and other shorter durations to be ready.  In addition, interval types can target
expected demands - like hard starts for short sprint racing demands.

## IDEA 015 - Challenges

The monotony of just doing intervals can take the fun out of training.  Mix 
it up with a challenge to inspire or keep it interesting.


## IDEA 016 - Coach mode - continued

There is a longer design and phasing somewhere.  Key next step is coach to athlete
chat.  If I have another athlete on this app, I want the more direct feedback
where they can ask questions and for adjustments.  I also see this as a 
compelling feature for a coach to augment their work instead of replace 
them.  

Status: Part 1 (per-workout three-party thread, PR #233) shipped. Part 2 -- the general
athlete<->coach conversation (athlete "My coach" pane in the Coach tab, roster Conversations
sub-tab, `conversation_messages`/`conversations` tables, polling, unread badges, email) built
on `feature/coach-athlete-conversation`. Not built: an AI tool to mute the thread from chat
(the workout thread has `set_workout_chat_muted`), per-coach labels when an athlete has several
coaches (the UI shows the first thread; the API supports one per coach).

## IDEA 017 - Trainer Road collaboration mode

TR has significant workout library and primary goal to give the right workout 
at the right level for the athlete.  If this app achieves that goal, good
enough.  But, if the workout targeting isn't dialed, continue with TR
as workout generator and this app as guidance coach.  Need to thoughtfully
know the TR training plan without stealing their workouts.  Possible model
is like the master swim model where on-deck coach provides the workout and
swim coach interprets the load and benefit and adapts around it.

## IDEA 018 - Season-macro chain aborts entirely on race 1's stale runway, instead of extending an already-built plan

Found live, real repro (2026-09-18, Andrew's own bike/CX season). He built
a season-spanning macro across three real races (Peak Weekend Oct 17 /
Halloween Weekend Oct 31 / Season Finale Nov 21) a few days earlier
(`start_date=2026-09-14`). That persist never actually landed (separate
issue, see feedback `0b02c780` and the diagnostics landed in PR #198) --
what's captured here is what happened when he asked the coach to just
retry the same build tonight: it failed outright, and the failure reveals
a real architecture gap, not just a persistence bug.

**Root cause, exact code (`engine/swim_coach/plan.py`,
`scaffold_season_macro`'s per-race loop, ~line 1804-1841):** for an
`"A"`-priority race, the runway-too-short case is a hard `raise
ValueError` that aborts the WHOLE chain -- races 2 and 3 (Halloween,
Season Finale), both with plenty of runway, never get scaffolded either,
even though nothing is wrong with either of them:

```python
if tier == "A":
    if weeks_available >= MIN_MACRO_WEEKS:                     # 8 weeks
        sub_macro = scaffold_macro(...)
    elif established_base and weeks_available >= SHARPENING_MIN_MACRO_WEEKS:  # 4 weeks
        sub_macro = scaffold_sharpening_macro(...)
    else:
        raise ValueError(...)   # kills the entire season build
```

Compare the `"B"`/`"C"` branches a few lines below: below their own
minimum runway, they degrade gracefully -- no dedicated block, folded
into whatever's already covering that race's date (exactly the mechanism
that correctly gives Halloween Weekend no dedicated cycle). The A-tier
branch's hard-refuse posture is inherited unchanged from the single-race
`draft_macro_plan` handler this whole season-macro feature (PR #192,
`multi-race-season-macro` build) was built to go beyond -- reasonable for
"build ONE race's cycle," wrong blast radius inside a multi-race chain.
The function's own docstring even states the posture deliberately: *"an
A-race this function cannot safely periodize into is a real refusal, not
silently downgraded to a lesser shape."* That sentence was written before
this function had to coexist with a race that was already mid-cycle.

**The deeper issue, in Andrew's own words:** *"me asking coach to fill in
the details for the race roster loaded a long time ago shouldn't trip
guardrails of going from couch to race in a few weeks."* Peak Weekend
already has a real, valid, currently-persisted sharpen->taper cycle (built
`start_date=2026-09-14`, still correct, still being followed this week --
confirmed directly against the DB). Recomputing race 1's shape from a
fresh `start=today` is the wrong operation entirely when a real cycle for
it already exists on file: the athlete isn't asking to cold-start a
macro for an imminent race, they're asking to EXTEND an already-built
plan forward to cover the rest of a roster that was loaded well in
advance. `MIN_MACRO_WEEKS`/`SHARPENING_MIN_MACRO_WEEKS` are the right
guardrail for "can I safely build a NEW cycle from scratch" -- they are
the wrong question when a cycle already exists and the real ask is "keep
what's there, add what's missing."

**Correction (2026-09-19, Andrew, morning before the race -- read this
before building):** the 12-week-vs-7-month point below was slightly off
target as originally written. The real defect isn't that the evidence
gate needs more credit for a longer history -- it's that the runway check
is the wrong check ENTIRELY for this call, because Andrew is editing an
ACTIVE plan this same coach is already running, not proving he trains.
Bullet 1 above (preserve race 1's existing coverage, don't re-derive it)
already correctly identifies this. History-length (12 weeks vs. ~7
months back to February) is a real, separate axis -- it only bears on RAMP
RATE (how fast volume can climb, the existing +8%/week progression caps
elsewhere in the engine), not on whether the runway-length gate should
apply at all here. Keep those two questions separate: don't loosen
`SHARPENING_MIN_MACRO_WEEKS` because of history length; fix WHEN the
runway check applies at all.

**Design philosophy for the fix, Andrew's own framing:** *"error on the
side of letting a good plan record vs 3 weeks of arguing with coach to
load the plan because of a technical nuance -- coach can raise concerns
and proceed vs hard blocks in instances like this. This differs from
[a] 2 week training plan from couch or [a] goal to set world record in 6
months."* Concretely: an athlete with a real `established_base` extending
an already-active plan should get a WARNING it can proceed past, not a
hard refusal, even when a race's runway is genuinely tight -- the couch-
to-5k / unrealistic-goal case (no established base, or a genuinely fresh
cold-start build) keeps today's hard-refuse behavior unchanged. The
discriminator is `established_base` (already computed, already the real
safety signal) combined with whether this is an extend-existing-plan call
vs. a fresh build -- not a new signal to invent.

**Natural fix direction (being built now, 2026-09-19 -- see the PR this
idea resolves into for the actual implementation):**
1. Give `scaffold_season_macro` (or its caller,
   `_handle_draft_season_macro_plan`) an "extend existing macro" mode:
   when `store.load_macro` already covers race 1 with real blocks, don't
   re-derive race 1's shape from `start` at all -- preserve its existing
   coverage as the season's first cycle, and chain races 2+ forward from
   wherever that existing macro's coverage actually ends (same cursor-
   continuity math the function already does between races, just seeded
   from real persisted data instead of a fresh `scaffold_macro` call).
2. When `established_base` is true AND this is an extend-existing-plan
   call (item 1's detection), a tier's runway-too-short case degrades to
   the SAME warn-and-fold-in posture the B/C tiers already have -- for
   every tier, not just B/C -- instead of a hard `raise`. The existing
   hard-refuse behavior is UNCHANGED for a fresh/cold-start build (no
   matching existing macro) or when `established_base` is false -- that's
   the real guardrail protecting the couch-to-race/unrealistic-goal case,
   and it must not get weaker.
3. ~~Revisit whether `established_base`'s binary gate should have a
   second, stronger tier for a materially longer real history~~ --
   **superseded by the correction above.** History length is a ramp-rate
   question, not a runway-gate question; not part of this fix.

## IDEA 019 - Race-week checklist content is broken for EVERY race in a season-spanning macro, not just intermediate ones (corrected 2026-09-19)

**Correction, same evening, after empirically verifying against the real
engine (not just reading the docstring the first time):** this idea's
original write-up undersold the real severity. Verified directly by
calling `generate_week` with Andrew's real, live, currently-persisted
season macro (`STORE_BACKEND=db`, real DB) for two different real weeks:

- Halloween Weekend's own week (folded in, no dedicated cycle) --
  `race_week_checklist` empty. Expected, per the original write-up below.
- **Peak Weekend's own real, dedicated taper week (Oct 5-11) -- the week
  a real A-priority race's real carb-load/bodywork/logistics content
  should obviously fire for -- ALSO empty.**

Root cause, precise: `generate_week`'s real callers
(`create_week_plan`/`replace_week_plan`, `backend/app/tools.py`) always
resolve `event = next(e for e in events if e.id == macro.event_id)` --
and `MacroPlan.event_id`'s own documented convention (`models.py`) is
"the LAST race in the season" for any season-spanning macro. So `event`
is ALWAYS Season Finale for every week generated inside this macro,
regardless of which block/race a given week actually belongs to.
`is_qualifying_race_week` (`plan.py`, `generate_week`) requires `event.id
== macro.event_id` (trivially true by construction -- it's checking the
same value against itself) AND `event.priority == "A"`. Andrew's real
season: Peak Weekend is "A", Season Finale is "B" -- so the priority gate
ALSO fails for Season Finale's own real taper week. Net result: **zero
weeks in this real, live season macro can ever get race-week checklist
content**, not "intermediate races don't get it" -- the ONE race
(Peak Weekend) that unambiguously should is silently skipped too, because
`event` is never actually about the block being generated.

**Corrected fix direction, cleaner than the original write-up's guess
(no need to thread anything through every caller):** `generate_week`
already resolves the covering `MacroBlock` for the week being generated
(`block`, in scope at the exact point `is_qualifying_race_week` is
computed) -- and `MacroBlock.race_event_id` already tags which race THAT
block is dedicated to (`None` for a single-race macro's blocks, a real
id for a season macro's dedicated blocks). Resolve the qualifying event
FROM the covering block, inside `generate_week` itself, instead of from
the single `event` parameter:

```python
qualifying_event = event
if events is not None and block.race_event_id is not None:
    qualifying_event = next((e for e in events if e.id == block.race_event_id), event)
```

Then use `qualifying_event` (not `event`) for both `is_qualifying_race_week`'s
checks and the `_race_week_checklist(qualifying_event, week_start)` call --
and drop the now-redundant `event.id == macro.event_id` comparison
(`qualifying_event` already IS this block's own target race by
construction). `None` (a single-race macro's untagged blocks) falls back
to today's exact existing behavior, byte-for-byte -- zero change for
every macro predating the season-macro build. No caller
(`create_week_plan`/`replace_week_plan`/anything else) needs to change at
all -- this lives entirely inside `generate_week`, using data it already
has in scope.

**Deliberately logged separately from IDEA 018's own build** (distinct
mechanism, distinct file region, avoids overlapping edits while that
build was in flight) -- IDEA 018 has since shipped (PR #199), so this is
now unblocked and ready to build on its own.

## IDEA 020 - The macro plan shows no marker for an imminent race outside its own scope

Found live (2026-09-19, Andrew, testing the freshly-persisted 3-race
season macro the night before his own actual race). His real race THIS
weekend (Sep 19-20) doesn't appear anywhere on the macro timeline -- the
first race marker after the current "NOW" block is "Peak Weekend Oct 17",
making it look like that's the next thing happening, when there's a real
race this weekend the view says nothing about. Andrew's own words: *"This
weekend is mislabeled Oct 17."*

**Root cause:** the season macro built via `draft_season_macro_plan` was
deliberately scoped to just the 3 forward-looking races Andrew named
(Peak Weekend / Halloween Weekend / Season Finale) -- `scaffold_season_
macro` explicitly refuses a race on or before `start` ("only plans
forward"), so this weekend's already-imminent race could never have been
one of the `event_names` in that call, and correctly isn't in
`macro.event_ids`. `macroRaceMarkers` (`web/src/plan.js`, IDEA 018's own
PR #197 sibling) only ever renders a marker for a race in `macro.event_ids`
-- exactly right for "which races is THIS macro periodizing around," but
it means any OTHER real, known event (already tracked in `events`, which
the renderer already receives) -- including one happening THIS weekend --
gets no marker at all, silently. The gap isn't a bug in either piece on
its own; it's that nothing plugs the space between "races this macro
scaffolds around" and "every real race the athlete has on the books."

**Natural fix direction (not built here):** render a marker for every
real, upcoming `Event` inside the visualized window, not only the ones in
`macro.event_ids` -- distinguished visually (e.g. a plain/muted marker,
vs. the existing dashed-red styling for a race this macro actually plans
around) so it's clear at a glance which races this specific macro's
blocks are built for and which are just nearby and real. `events` is
already threaded into `renderMacroSection` (PR #197) -- this is a
rendering-layer addition, no new data needed.

## IDEA 021 - Race-week checklist logistics text is swim-specific, even for a bike race

Found live (2026-09-19, verifying IDEA 019's real fix against Andrew's
real, live bike season macro): the checklist now correctly fires for Peak
Weekend's real taper week -- but its "logistics" items read "arrive with
enough days to spare to acclimatize to the local time zone **and water
conditions**", "confirm **on-water support (kayak/boat escort, sighting/
navigation plan)**" -- open-water-swim-specific language, for a
cyclocross race. `RACE_WEEK_LOGISTICS_LABELS` (`engine/swim_coach/
plan.py`) is a single hardcoded, athlete-agnostic tuple, documented in its
own comment as "GENERIC... not hardcoded to any one athlete's race" --
true for swim, never actually exercised for a bike race until IDEA 019's
fix, since the checklist never fired for any bike-primary season macro
before that (silently invisible, not previously wrong-and-unnoticed).

**Deliberately out of scope for IDEA 019's own fix** -- that build was
entirely about WHETHER the checklist fires (a real, severe bug: it never
fired for ANY race in a season macro, verified against production), not
WHAT it says once it does. Distinct problem, distinct fix.

**Natural fix direction (not built here):** `RACE_WEEK_LOGISTICS_LABELS`
needs a bike-primary variant (travel/timezone acclimatization stays
generic; fueling-plan rehearsal stays generic; the on-water-support item
needs a real bike-equivalent -- course recon, bike/equipment check,
support-crew or feed-zone logistics) -- same `event.primary_sport`
branch-point `_race_week_checklist`'s own caller already has access to
via `event`. `carb_load`/`bodywork` category labels/citations
(`CARB_LOAD_WINDOW_START_DAYS_OUT`/`BODYWORK_WINDOW_DAYS_OUT`) are sport-
agnostic exercise-physiology findings already -- likely fine unchanged;
only the `logistics` category's actual label TEXT is swim-specific.

## IDEA 022 - Coach API cost audit: ~$20/week, two real root causes found, execution deferred to next week

Andrew, 2026-09-20: *"coach burned through $20 in tokens in about a week.
Will need to audit usage and optimize."* This is the swim-coach app's OWN
Anthropic API billing for real athlete coach-chat conversations
(`backend/app/claude.py`, deployed Cloud Run) -- a separate cost meter
from Andrew's own Claude Code CLI usage. Audited real (not estimated)
data via `gcloud logging read` against the live `open-swim-coach-ashaber`
service; two real root causes identified with exact code citations.
**Explicit scope for tonight, per Andrew's own direction:** findings only,
no code changes -- execution deferred to next week.

**Real 7-day totals** (`"claude turn complete"` log lines,
`backend/app/claude.py:206-214`, 116 real logged turns, 2026-09-13
through 2026-09-20):

```
input_tokens               5,210,776   (fresh, full-price input)
output_tokens                140,550   (full-price output)
cache_read_input_tokens    9,921,123   (cheap, ~10% of input price)
cache_creation_input_tokens 4,846,759  (expensive -- writing NEW cache entries)
```

Per-day breakdown tracks real conversation activity closely (heaviest on
09-18/09-19, the two long coach-build sessions that week) -- not a
runaway process or a bug causing silent looping; the spend is real,
driven by real, long, tool-heavy conversations. **The headline concern:**
`cache_creation_input_tokens` (4.85M) is nearly as large as raw
`input_tokens` (5.21M) -- a cache mostly being CREATED rather than REUSED
provides little of its intended savings while adding real cost on top.

**Root cause #1 (high confidence) -- the conversation history's cache
prefix is broken by design, not by omission.** `backend/app/context.py`'s
`build_messages`:

```python
if history:
    first = history[0]
    messages.append(
        {"role": first["role"], "content": f"{context_text}\n\n---\n\n{first['content']}"}
    )
    for turn in history[1:]:
        messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": message})
```

`context_text` (`build_per_request_context`) is explicitly documented as
"the uncached, per-request text block" -- athlete profile, current+next
week plan, last ~28 days of logged sessions, events, load rollup --
genuinely live data the model needs accurate every turn. That design
intent is correct. **The problem is WHERE it's spliced in: `history[0]`,
the very FIRST message, rewritten fresh on every single turn.** Anthropic
prompt caching requires an exact, stable byte-prefix match from the
start of the request -- since message[0]'s content changes almost every
turn, the entire `messages` array is effectively never cacheable from
that point forward, not just message[0]. Also confirmed: no
`cache_control` breakpoint exists anywhere in the `messages` array today
at all (only the two `system` blocks attempt caching).

**Why this looks fixable without sacrificing freshness:** the code's own
docstring explains context is merged (not inserted as a separate leading
message) because the Messages API requires strictly alternating
user/assistant roles -- but that constraint is equally satisfied by
merging `context_text` into the LATEST message (the new `message`,
appended at the end) instead of `history[0]`. That would keep per-turn
freshness exactly as-is, while leaving the entire prior `history` array
byte-identical across calls -- a real, stable, cacheable prefix for the
first time. Arguably also improves answer quality (context immediately
before the question it supports, rather than buried at conversation
start). **Not implemented or tested -- flagged as the strongest
candidate for the next build, not a decision made here.**

**Root cause #2 (medium confidence) -- system block B's cache breakpoint
churns on topic changes.** `build_system` sends two cached blocks: block
A (`build_system_blocks` -- persona/rules/conventions/INDEX, stable per
athlete-sport-scope) and block B (`build_routed_block` --
`reference_list.md` + `route_library_files(message, ...)`, routed by
keyword-matching the CURRENT message). A conversation that shifts topic
(macro-planning, then fueling, then a bug report -- exactly this
session's own pattern, repeatedly) changes block B's text on nearly
every such shift. Per this file's own docstring ("a cache_control block
also implicitly caches everything before it"), a block B miss forces the
WHOLE combined system-prompt cache write to redo, even though block A
alone would still have matched -- contributing to the large
`cache_creation_input_tokens` total on top of root cause #1. Lower
confidence on relative sizing than #1 -- would need real before/after
data or per-block instrumentation to size precisely. Worth investigating
further, not concluded here.

**Secondary factor, already partly addressed for reliability (worth
noting the cost angle too):** `MAX_TOOL_ITERATIONS = 5` -- each iteration
is a full, separate API call with growing tool-result context appended.
Real log data confirms iterations up to 4 occurring in practice (matches
this session's own live incidents: `replace_week_plan` erroring and
retrying multiple times). PR #198 (merged) added real error/persisted
diagnostics for this pattern aimed at RELIABILITY -- worth remembering
every failed/retried tool call is also a full-price extra turn,
compounding whatever the caching issues above already cost.

**Verification, for whoever picks this up:** before/after comparison
using the SAME real log query this audit used (`gcloud logging read` on
`"claude turn complete"`, aggregating
`input_tokens`/`cache_read_input_tokens`/`cache_creation_input_tokens`
by day) -- a real fix should show `cache_read_input_tokens` rising
relative to `cache_creation_input_tokens`, and raw `input_tokens` falling
for turns beyond the first few in a conversation. Correctness matters at
least as much as cost here: confirm per-turn context freshness is
preserved exactly (a newly-logged workout, or a just-updated plan, must
still show up correctly in the very next turn) via real end-to-end chat
tests, not just token-count comparisons -- a caching change that
silently breaks context freshness would be a much worse outcome than the
cost problem it was meant to fix.

**Status (2026-09-20):** root cause #1 fixed in PR #209 (context now rides
the NEWEST message; history is byte-stable; one `cache_control` breakpoint
at the end of history). Still open: root cause #2 (block B churn on topic
change), the tool-iteration/retry cost, and the size of the cached system
prefix itself (~136k tokens per cold turn in the 09-20 logs -- worth a look
on its own). Measure #1 with the verification query above once it has run
for a few days.

### IDEA 022 -- refined build plan (Andrew + Claude, 2026-09-20 evening)

**Where the money goes** (7-day audit, standard multipliers: cache write
1.25x, cache read 0.1x, output ~5x input): cache writes ~47%, fresh input
~40%, cache reads ~8%, **output ~5%**. Cost is all INPUT -- shrink or
stabilize what each turn sends; shorter replies buy nothing.

**Per-turn anatomy (chars/4 estimates):** tool schemas ~24k tok (28 tools;
`replace_week_plan`+`patch_week_plan`+`merge_week_plan` alone ~9.4k);
system block A 17-21k; system block B ~42k EVEN FOR A GREETING (the router's
no-match default is `03-periodization` + `06-long-swim-progression` -- swim
files, served to a bike athlete); per-request context size UNKNOWN (the 43k
median uncached input in the logs included the whole history, which was
uncached before #209). Production runs `claude-sonnet-5` (deploy-backend.yml
sets it); the local `.env` says opus-4-8 and only affects local runs.
Prices (skill table, cached 2026-06-24): Sonnet 5 $2/$10 per MTok, Haiku 4.5
$1/$5 -- Haiku is 2x cheaper, not 3x, and caches are MODEL-SCOPED, so a
mid-conversation model switch pays a cold write of the whole prefix.

**Tool calls are not the waste.** ~60 tool calls in 116 turns; reads are not
spammed. The real tool-related costs are (a) every tool-loop ITERATION
re-bills everything after the last cache breakpoint at full price (41 of 134
API calls were iterations >= 1; iteration 1 re-billed ~64k fresh tokens on the
logged example) and (b) failed `replace_week_plan` retries, each a full extra
turn. TRAP for "narrow the tool list": tools are FIRST in the cached prefix,
so varying the tool set per message invalidates everything after it. Safe
forms: fixed sets per MODE (none in light mode / all in full), Anthropic tool
search (`defer_loading`, appends schemas, preserves cache), or a schema diet.

**Build order (approved; each item its own PR off main, behavior changes
behind an env flag default-OFF so a merge alone never changes production):**

1. **Instrument** -- log per-request segment sizes (tools, block A, block B,
   context, history, new message) so we stop guessing. Log-only.
2. **Moving cache breakpoint inside the tool loop** -- breakpoint budget is
   exactly 4: 2 system + 1 end-of-history (#209) + 1 loop. Estimated 10-15%
   of the bill (estimate, not measured).
3. **Router default + block B contents** -- why does a greeting cost 42k
   tokens; stop serving swim files to a bike athlete on no-match.
4. **Stable/volatile context split** -- slow-changing (profile, zones,
   events, macro) into a cached block; fast-changing (this week, last 7
   days, wellness, and the daily `Today:` line) uncached. Deterministic
   rendering; Anthropic's cache is content-addressed, so NO custom
   invalidation logic is needed -- it is a re-ordering job.
5. **Light mode + `need_more` escalation** -- greeting/debrief-building turns
   get no tools, no block B, trimmed context; one `need_more` tool re-runs in
   full mode. Deterministic first-pass routing (first turn, short, no
   plan/pace/fuel/change keywords). Stay on Sonnet first; Haiku is a config
   flip once quality is measured. Flag: default OFF.
6. **Athlete notes** -- see IDEA 023 (idea only, not scheduled).
7. **Tool schema diet / tool search** -- trim the three overlapping plan-edit
   tools; consider `defer_loading`.

**Deliberately NOT doing:** history compaction (assistant history is text
only, ~1k tok/exchange; #209 already makes old turns ~10% cost). If it ever
matters, write our own rolling summary -- Anthropic server-side compaction
needs compaction blocks round-tripped through `response.content` and the
client only keeps text. Server-side (DB/engine) result caching is a LATENCY
question, not a token one; if ever needed, TTL cache keyed on the athlete's
latest `updated_at`, not hand-written invalidation.

**Build status (2026-09-20 night, unattended build; nothing merged, nothing
deployed beyond #209):**

| Step | PR | Notes |
|---|---|---|
| 1 instrument | #211 | log-only `claude request sizes` line |
| 2 loop breakpoint | #212 (stacked on #211) | never exceeds 4 breakpoints |
| 3 reference_list -> block A | #213 | THE big finding, see below |
| 4 routed library in message | #214 (stacked on #213) | flag `COACH_ROUTED_LIBRARY_IN_MESSAGE`, default OFF |
| 5 light mode | #215 (stacked on #214) | flag `COACH_LIGHT_MODE`, default OFF |
| 7 tool schema diet | NOT BUILT | see verdict below |

**Merge order: #211 -> #212 -> #213 -> #214 -> #215** (#210 docs any time).
All five together were merged on a scratch branch and the full suite passed
(2867). Steps 1-3 are behaviour-neutral (log line / cache breakpoints / same
prompt text in the same order). Steps 4 and 5 change what the model sees and
are OFF until enabled on Cloud Run -- spot-check answers before leaving them on.

**Finding that changed the plan (step 3):** `library/reference_list.md` is
~35k tokens and was bundled into system block B with the message-routed topic
files (2-10k). B's text changes with each message's topic and a miss rewrites
the whole block, so ~35k tokens of never-changing text were re-written at
1.25x on nearly every turn -- the audit's ~42k average cache write per turn is
almost exactly B's size. Moving it into stable block A fixed most of the
writes with zero prompt change. **Second-order finding (step 4):** system
blocks sit BEFORE history in the prefix, so ANY topic-dependent system block
invalidates the whole conversation cache behind it; only moving the routed
files onto the newest message removes that.

**Step 7 verdict -- deprioritized, not built.** Tools are already cached (read
at ~10%). Tools never called in the 7-day window total ~8k tokens across 13,
but several are safety/always-needed (`record_health_status`,
`propose_adaptation`); realistically ~5k tokens are deferrable, i.e. ~0.5k
token-equivalents per warm turn. Anthropic tool search (`defer_loading`) is
available on the first-party API but changes the response blocks our loop
replays (server tool blocks + `model_dump(exclude_none)`), which can't be
verified offline. Trimming the three plan-edit tools' descriptions is
risky -- those descriptions encode rules from real incidents and this is
where the retry-heavy failures live. Revisit only if the size log (#211)
shows tools dominating.

**Deferred: the "stable/volatile context split"** (profile/zones/events/macro
in a cached block ahead of history). Its value depends on the stable part's
size, which is still unmeasured -- read `claude request sizes`.`context_chars`
after #211 deploys before deciding.

**Verify after deploying** (each PR body has its own): `claude turn complete`
-- `cache_creation_input_tokens` per iteration-0 turn should fall from ~76k
avg; iteration >= 1 turns should show the context in `cache_read_input_tokens`.

### IDEA 022 -- PR #215 (light mode) review conclusions (2026-09-20 late)

Merged: #211-#214. #215 (light mode, flag `COACH_LIGHT_MODE`, default OFF) is
open, retargeted to main, mergeable. **Verdict: safe to merge (flag off), NOT
ready to enable.** Sound: the `need_more` swap (tested, one-shot, never
replays the light turn), lazy full-request build, flag default, exclusions
(expert/focused/feedback route), composition with #214's cache layout.

**Brittleness, worst first:**
1. **Confirmations route light (probed, real).** "yes, go ahead", "ok do it",
   "sounds good, thanks", bare "yes" with 2-4 history messages all return
   LIGHT. If the full coach just proposed a plan change, the light coach has
   no tools and must notice the pending action and call `need_more`; if it
   says "Done!" instead that is a false claim of an action -- the worst
   failure (trust). The `history_len <= 8` gate covers exactly these moments.
2. **Safety/health detection is a keyword list with holes.** "I blacked out on
   the climb" went full only by accident ("climb" is a library topic word);
   "coming down with something", "headache", "scratchy throat" all went light.
   Full mode records illness via `record_health_status`; a light-mode miss
   silently loses that record. Only backstop is the light prompt telling the
   model to call `need_more` -- untested.
3. **Never run against the real model.** All 27 tests use fakes. Unknown:
   reliable `need_more` with no preamble, no advice, no claimed data access.
   Cheap to answer (~15 messages, pennies) but spends Andrew's API key --
   ask before running.
4. Preamble before `need_more` is shown, then the full answer follows.
5. No routing telemetry (only escalations logged): cannot measure light share
   or misroute rate.
6. Payoff unproven and probably modest: a chatty conversation that escalates
   pays a small light call + the same full call; only conversations that stay
   chatty save. #211's size log had zero lines at review time.
7. Maintainability: imports private `_KEYWORD_ROUTES`; second persona will
   drift; word lists English/typo-sensitive.

**Fixes to make before enabling:** invert the gate to an ALLOWLIST (light
only for greetings/thanks/"just finished / felt / went" openers; everything
else full); short affirmations/declines always full; if any history, require
every prior assistant turn to have been light (tag the mode in the SSE
response and have the client echo it); log mode + reason per request; run the
small live eval (incl. confirmation, illness, acute cases). Do NOT enable the
flag until then.

### IDEA 022 -- context-trim build, Phase 2 shipped (2026-09-28)

Phase 2 (`.claude/plans/context-trim-build.md`, follow-up to Phase 1/PR #235): the per-request
athlete context (profile, current/next week, recent sessions, rollup, drafts/notes/debriefs,
focused workout/session) moved off the newest user message and into its own cached system
block C, positioned `A -> C -> B` so a routed-topic change (block B) never evicts C's own cache
read. Root cause #1's original premise above -- "the context differs almost every turn" -- was
re-measured **FALSE** on 2026-09-23 (two renders of the same athlete's context a minute apart,
no data changed, came back byte-identical) once a real instability was fixed: `app.drafts`'
held-draft rendering used to show a `datetime.now()`-relative "%d min ago" figure that drifted
every 60 seconds regardless of data changes -- it now renders `drafted_at`'s own absolute
timestamp instead. Block C now changes only when the athlete's own data changes, so follow-up
turns in a conversation read it from cache instead of re-paying its full write cost every
message. New `PROMPT_CACHE_TTL_CONTEXT` env var (default 5m) controls C's own TTL, independent
of block A's `PROMPT_CACHE_TTL`. See the PR for the exact breakpoint-budget accounting (system
now carries up to 3 of the API's 4 allowed breakpoints) and how to verify cache reuse in logs
(the new `block_c_hash` field on the "context sizes" log line).

---

## IDEA 023 - Athlete notes: durable, structured facts the coach remembers

Andrew, 2026-09-20: *"separate out athlete preferences (I like to be called
Bob or God) or I have 3 bikes and like to ride flat pedals when I teach
skills. Extract these interesting items separate from raw history."*

**Today:** nothing like this exists. Structured profile fields go through
`update_athlete_profile`; there is no free-form durable-facts store. History
lives client-side (localStorage) and is re-sent in full, so a preference
stated in a chat six weeks ago is gone once the athlete clears the session.

**Proposal:** an `athlete_notes` table in Supabase (+ `Store` interface +
FileStore parity): `id`, `athlete_id`, `text`, `category` (preferred_name |
equipment | teaching_style | constraint | other), `source_date`, `active`,
timestamps. The coach writes via a `save_athlete_note` tool and SAYS SO in
its reply ("noted: you prefer flat pedals when teaching skills"); a
`retire_athlete_note` sets `active=false` (never delete, per the standing
never-delete rule). Active notes render into the per-request context (a few
hundred tokens; belongs in the STABLE half once IDEA 022 step 4 lands, since
notes change rarely). The PWA gets a small list view so the athlete can see
and retire what the coach believes about them.

**Why not Anthropic's memory tool (`memory_20250818`):** it is a
client-implemented file-style tool -- we would build the storage anyway, and
lose structure, the DB, and PWA visibility. Own store wins.

**Open questions / risks:** (a) PII -- notes are athlete-authored personal
facts; the logging rule ("never log PII") means log note ids and categories,
never text. (b) Prompt injection -- a note is model-written text re-injected
into every future prompt; render it as clearly delimited DATA, cap length
and count. (c) Migration -- needs a hand-applied Supabase migration (see the
db-migrations-are-manual memory); the store must tolerate the table being
absent until applied. (d) Debrief tie-in: post-race light-mode answers
(IDEA 022 step 5) are a natural source of notes.


### IDEA 023 -- refined design (Andrew, 2026-09-20 late; supersedes the notes-only framing)

**Why now:** Andrew spent ~8 iterations building two weeks of workouts; the
coach kept missing his scheduling preferences, and persisted plans reverted
to a prior iteration (defects catalogued in IDEA 024). **Success criteria
(Andrew's words):** (1) he can store "I prefer strength the same day after
intervals, to maximize recovery"; (2) he can store "standing group rides with
the Heinous club on Wednesday and Sunday -- treat these as my endurance days
unless there is a pressing different need like a taper or a race"; (3) when a
week's schedule is set, those preferences are taken into account -- by the
GENERATOR, not by the coach hand-editing overrides each time.

**Findings from reading the code (these reshape the plan):**
- The engine already owns most of the mechanism. `Athlete.training_days`
  maps "bike"/"strength"/"skills" to weekday lists; in a bike week the FIRST
  bike entry is the hard/interval day and the rest are Z2 endurance days
  (`plan._bike_week_sessions`). Entries may be `str | dict`, so a dict can
  carry extra keys (a label, a role) with no schema change.
- Strength-after-intervals is ALREADY the engine default ("Andrew's rule,
  Build A defect 4": strength after the hard session, same day or later,
  never the day before a hard/race day). What is missing is a preference for
  the SAME day: the fallback only picks free days, so same-day needs an
  explicit pattern or a placement option.
- The gap is wiring: NEITHER `update_athlete_profile` (coach chat) nor the
  PWA can set `training_days`. It is YAML/DB-only today, so the coach cannot
  persist a schedule preference at all.
- The Athlete row is stored as a full JSON blob (`store_db`: `data =
  athlete.model_dump`), so new Athlete fields need NO Supabase migration.
  Only the free-text notes table (below) does.
- `replace_week_plan` regenerates from scratch with no memory of what is
  persisted; preferences stored on the ATHLETE therefore survive every
  regeneration, which is exactly what iterating-8-times lacked.

**Design -- two tiers, structured first (it is the actual fix):**
1. **Structured scheduling preferences on the Athlete (engine-owned, no
   migration).** Extend `training_days` dict entries with `label` and
   `role` (`hard` | `endurance`), e.g. `{"day": "wed", "label": "Heinous club
   ride", "role": "endurance"}`; add `strength_placement:
   "same_day_as_hard" | "after_hard"` (default = today's rule). The generator
   places labelled endurance rides on their days, picks the hard day from the
   remaining days, and drops the standing commitment's claim in taper and
   race weeks (the taper/race generators' own placement wins; the plan notes
   the ride was skipped and why). Volume/ramp-cap math is untouched -- a
   preference never overrides the +8% / +15% safety rails. A `set_schedule_
   preferences` coach tool (draft-then-confirm, like `propose_adaptation`)
   validates and persists; it reports the resulting week layout so the
   athlete confirms what will actually happen.
2. **Free-text notes (IDEA 023 original).** `athlete_notes` table, `save_
   athlete_note` / `retire_athlete_note`, active notes rendered into context.
   For facts the engine cannot act on (preferred name, 3 bikes, flat pedals
   when teaching skills). Needs a hand-applied Supabase migration.
3. PWA view/edit of both tiers (later).

**Build order:** (1) engine: `training_days` roles/labels + `strength_
placement` + tests; (2) `set_schedule_preferences` tool; (3) `athlete_notes`
store/tools/context (+ migration file, applied by hand); (4) PWA. Phase 1-2
alone meet success criteria 1-3.

**Risks:** (a) preferences must not silently defeat safety rails -- ramp caps
stay authoritative (matches the coach's own point 9: a "treat me as in build"
override must still respect the ramp-cap math); (b) a preference on the
athlete applies to ALL future weeks -- needs an explicit per-week "ignore
this week" escape and a visible list; (c) verify the APPLIED week matches the
preference (defect 4 in IDEA 024: an override can silently fail to
propagate); (d) other athletes' schedules are per-athlete -- never global.

---

## IDEA 024 - Week-plan tooling defects reported by the coach while building two weeks (2026-09-20)

Source: the coach's own end-of-session error summary while Andrew built two
weeks (~8 iterations). Coach-logged ids: 62ea6d7d (multi-race season macro
-- since addressed by `draft_season_macro_plan`, verify), 971a4701 (macro
coverage range not discoverable before a week call). Grouped by root cause;
items marked (P) are fixed or reduced by IDEA 023's structured preferences.

1. **Full-regeneration risk (biggest).** `replace_week_plan` always calls
   `generate_week` from scratch with no knowledge of the persisted week; any
   session not re-listed in `session_overrides` reverts to generator defaults
   or vanishes (yoga add dropped 4 sessions incl. a race day, caught only by
   reading `dropped_sessions`). `patch_week_plan` (edits the persisted week)
   is safer for "change/add a session or two" and should be the default the
   coach reaches for. (P) partly: preferences survive regeneration.
2. **Granularity mismatch.** `template_preference` is whole-week, not
   per-day ("Tuesday intervals, Thursday technique" impossible); no
   interval-style or technique-purpose template in the base block, so those
   calls fail and content is hand-authored, losing library backing. (P)
3. **Validation quirks that cost retries** (undiscoverable before failing):
   `structure` (prose) requires `distance_m` in the same entry; setting
   `structure` without `structured` clears existing structured data; nested
   repeat-inside-repeat is rejected.
4. **Silent partial-apply -- a real defect.** A purpose override ("over/
   unders -- second interval day") did not propagate to `structured`/
   `intensity`: the workout kept steady-Z2 content and Z2 zone tag while the
   label said intervals, and the realism guardrail read the stale zone field
   (false negative). Applied content must be verified against intent.
5. **Single-active-macro slot** (replacing the Halloween macro orphaned the
   Season Opener macro). Likely fixed by `draft_season_macro_plan` -- verify
   before building anything.
6. **Macro/week coverage not discoverable** before `create_week_plan`/
   `replace_week_plan` refuse a week outside the macro range (971a4701).
7. **Compounding asks only ramp-cap-checked at the end** (stacked requests
   pushed weekly volume +14%; no incremental "budget remaining" per
   override).
8. **Tooling friction:** `get_workouts` exposed no id for `reanalyze_workout`
   / `pull_activity_stream` (FIXED by #207); cross_train mistagged bike rides
   (per-activity fix only, no bulk/policy fix); `update_athlete_profile`
   lacked `home_elevation_m` (appears fixed).
9. **Design tension, not a bug:** block labels are pure runway-math output
   with no "treat me as already in build" lever. Any override must still
   respect the ramp-cap math.


### IDEA 022 -- RESULTS: how much the cost optimizations actually helped (2026-09-21, from real Cloud Run logs)

Method: 164 `claude turn complete` calls (09-13 to 09-21), priced at Sonnet 5 rates ($2/$10 per MTok, cache
write 1.25x, read 0.1x), lined up against Cloud Run revision times. **Honest answer: less than hoped.**
Cost per call, by deploy period: baseline $0.227 -> #209 period $0.296 -> #211-#214 period $0.230 (flat;
usage mix differs, so this is not a controlled comparison).

- **#212 never reached main (my stacking error).** It was stacked on #211's branch, so merging it landed
  in that already-merged branch. `with_loop_breakpoint` was absent from main; the logs agree (15 of today's
  30 calls are tool-loop iterations that re-bill the ~28k-token context as fresh input). #209/#211/#213/
  #214 are on main. Re-applied in PR #227. **Lesson: after merging a stacked PR, grep main for its key
  symbol -- "merged" in the GitHub UI does not prove the code is on main.**
- **The 5-minute cache is the real cost driver.** Today: 60% of spend is cache WRITES, 20% fresh input, 8%
  reads, 12% output. The cached prefix (tools + persona + INDEX + reference list) is ~185k REAL tokens
  (chars/4 estimates run ~1.6x low), so a cold turn costs ~$0.46 before the model speaks. 9 of 14
  conversation starts today were cold (gaps 7-213 min: the athlete reads a draft, thinks, comes back).
  #209/#213 work when the cache is warm (a warm start writes ~38k instead of ~185k) but only 5 of 14
  starts were warm.
- **What the levers are worth (modeled on the real log, today's 30 calls $7.89):** restore #212 ~7%; a 1-hour
  TTL on the stable block ~18% (docs: "the only window where the 2x write pays off" for a user who
  replies after 5-60 min); both ~25% ($5.92). Real, not a step-change. Shipped in #227 (`PROMPT_CACHE_TTL`).
- **The step-change is the prefix itself.** ~58k real tokens of it is `reference_list.md` (needed only to
  cite) and ~45k is tool schemas; halving the prefix roughly halves the 60%. That is what routing (IDEA 025)
  could decide per turn. Also seen: 2 calls ran to the 16k output ceiling (adaptive thinking + long plan
  writes, ~$0.16 each) -- a lower thinking effort for routine plan writes is worth testing.

---

## IDEA 025 - Route every turn into a CALL TYPE with Jev: one battery of questions, a few fixed buckets, each with its own cache

**Step 1 shipped (2026-09-26): reference list on demand + miss logging (no classifier).**
`library/reference_list.md` (~58k tokens) no longer rides system block A whole on every cold
cache start -- `build_routed_library_text` now attaches only the entries the routed topic files
actually cite (reusing `engine.swim_coach.library_review`'s citation-resolution machinery), and a
new `lookup_reference` tool covers anything not cited by those files. New "library route" /
"route miss" structured logs (joined by a per-request `request_id`, also added to "claude turn
complete") make the miss rate and its extra cost measurable; `scripts/route_report.py` reports
both per day from Cloud Run logs. This is the prefix-trimming half of the plan below, done
without Jev or any classifier -- routing is still the existing deterministic keyword buckets.

Andrew, 2026-09-21: *"JEV is a new classifier with a skill by typesafe ... decide light vs heavy, could also
pre-decide tool calls, sport and library."* Corrected after review (my first framing -- a light/heavy gate with
tools and library as add-ons -- was too small): *"We can send the whole battery of questions -- is it a
greeting? is it a health concern? is the sport swim, bike, run, strength? does it need tool a, b, c, d? library
x, y, z? -- right off the bat. Then compress the classifications into call types that fit the same cache hit:
{haiku greeting, sonnet info-gather like 'what did you do well', sonnet plan-and-workout questions with tool
calls, plan create and adapt, research with library backing}. Jev decides the bucket; we do our best to get cache
hits within each. The hard part is we need more traffic to see testable patterns."*

**What Jev is (sourced; vendor claims are claims).** TypeSafe AI (SF lab, out of stealth 2026-09-15, $40M seed)
released Jev, a model that does not generate text: you send a state (text) and typed questions (Choice, Score,
yes/no checks) and get a calibrated probability for EVERY possible answer, all questions in ONE parallel pass.
Claims: 70-500 ms end to end, 40-200x faster and ~400x cheaper than a frontier LLM at classification, Choice
cardinality up to 255. Pricing on the launch blog: $0.042/MTok input, output free -- about $0.00003 a call.
Early access only (console.typesafe.ai, `TYPESAFE_API_KEY`), no self-hosting, text-only state. Reported
integrations: a Claude Code/Codex skill+tool (`jev-code`: classify/check/score/rank/ask), LiteLLM pass-through,
LangChain `TypeSafeClassifier`, a Bifrost router request, NeMo-Switchyard-style routing. Independent evidence is
thin: one routing test (DevelopersIO) got 10/10 on one easy sample per tier at 0.64-0.67 s vs 2.1 s (Gemini
Flash) but the author says it is not an accuracy test, medium-tier confidence was lower (0.57-0.67), and he
cites a 67.8% vs 74.1% benchmark. Sources: typesafe.ai/blog/introducing-system-one-models-and-jev ;
dev.classmethod.jp/en/articles/jev-for-llm-model-routing ; github.com/FrancoisChastel/jev-code.
Because the battery is one parallel call, asking 10 questions costs about the same as asking 1.

**The design: battery -> call type -> fixed prefix.**
1. **Battery (one Jev call, ~0.6 s, ~$0.00003):** greeting/chit-chat? health concern? confirming a pending draft?
   wants a plan created/changed? asking about their plan/workouts? reflecting on a session or race (debrief)?
   research/"why" question? sport {swim, bike, run, strength, yoga, other, none}? tool groups needed {plan-write,
   analysis, fueling, health-record, events/macro}? library topic {our ~30 files, none}?
2. **Compress to a call type with a DETERMINISTIC table of ours** (transparent, testable, the model only supplies
   typed probabilities). Precedence: pending-draft confirmation -> D; health concern -> at least C (never A/B);
   create/change -> D; research -> E; plan/workout question -> C; debrief -> B; greeting -> A. Low confidence,
   ambiguity, or Jev down -> go UP one bucket (the deterministic keyword rules stay as the fallback).
3. **Each call type = fixed (model, system prompt, tool set, whether the library is in the prefix)**, so each has
   ONE stable cached prefix. That is the answer to the cache worry: tools are first in the prefix so a per-turn
   tool choice would churn the cache, but a handful of fixed profiles does not.

| Call type | Model | Prefix (est. real tokens) | Est. cold cost/call (now: ~$0.52 all-in) | Est. warm |
|---|---|---|---|---|
| A greeting / social | Haiku 4.5 | ~2k (tiny prompt, no tools, name+today+next event) -- under the cache minimum, irrelevant | ~$0.003 (-99%) | -- |
| B info-gather / debrief ("what went well?") | Sonnet 5 | ~21k (light persona + safety + read-only tools + 7-14 day context + notes) | ~$0.05 (-90%) | ~$0.004 |
| C plan & workout questions, tool calls | Sonnet 5 | ~71k (full persona + read/edit tools, NO reference list) | ~$0.18 (-65%) | ~$0.014 |
| D plan create / adapt (writes) | Sonnet 5 | ~111k (full tools + persona + INDEX; library routed into the message, NO ref list) | ~$0.28 (-46%) | ~$0.022 |
| E research with library | Sonnet 5 | ~118k (persona + INDEX + reference list + routed files, minimal tools) | ~$0.30 (-42%) | ~$0.024 |
Token figures are ESTIMATES built from measured ratios (real tokens run ~1.65x the chars/4 estimate: tools ~45k,
persona ~15k, INDEX ~16k, reference list ~58k, per-request context ~31k); which tools/prompt pieces each bucket
carries is a design choice to be tuned. Prices at Sonnet 5 $2/$10 and Haiku 4.5 $1/$5 per MTok, cache write 1.25x
(2x for 1h), read 0.1x. Today's single fixed prefix (~185k + ~28k fresh) costs ~$0.52 cold.
**What it is worth (sensitivity, cold calls; the mix is the unknown):** a mix of 10% A / 20% B / 30% C / 30% D /
10% E averages ~$0.18 (about -66%); a plan-heavy mix (60% D / 30% C / 10% E) ~$0.25 (about -52%). These stack ON
TOP of the cache fixes (restore #212, 1h TTL) already in flight, and the bigger buckets (D, E) are exactly the
ones that want the 1-hour TTL, while A/B/C are small enough that a cold write barely matters.

**Cache mechanics per bucket.**
- Each bucket warms independently, so more buckets means more cold starts at low traffic. That is fine: the
  savings come from the prefixes being 2-100x smaller; only D and E stay big, and they take `PROMPT_CACHE_TTL=1h`.
- History and the loop marker sit AFTER the prefix, so switching buckets mid-conversation re-writes the history
  cache (~$0.05). Make switches rare: **move up, not sideways.** Once a conversation is in D it stays in D and gets
  library files routed into the newest message (`COACH_ROUTED_LIBRARY_IN_MESSAGE`) instead of hopping to E; A->B->C->D
  are escalations through the existing `need_more` mechanism (#215), never back down except a fresh greeting.
- Pending-draft turns ("yes, go ahead") must land in the bucket that owns the draft's tool -- the "Drafts waiting"
  context section already says which -- which also closes the #215 confirmation hole.

**The hard part, and how to get past "we need more traffic".** Today is ~15 coach calls a day, far too few to see
patterns. So do not wait for organic volume:
1. **Shadow mode first (no behaviour change):** per request log the battery probabilities, the bucket we WOULD
   choose, what actually ran (model, tools used, escalations, tool errors, tokens, cost). No message text.
2. **Seed labelled set offline:** ~100 realistic messages across buckets, taken from the real transcripts
   (Andrew's own week-planning and post-race chats, the coach's own report), labelled by Andrew; measure Jev's
   agreement, including a symptom set where a miss must be ZERO.
3. **Replay cost:** re-price every logged real call under its would-be bucket to get the actual mix and savings
   instead of the sensitivity guess above.
4. **Opt-in text capture on Andrew's own account** for a few weeks to grow the labelled set faster.
Decision gates before it drives anything: agreement vs Andrew's labels, zero safety misses, escalation rate low
enough that the savings survive (an escalation pays the cheap call PLUS the bigger one).

**Risks / open questions.** (a) **Privacy:** athlete messages include health information and would go to a
third party in early access -- needs a data-handling read and Andrew's OK; shadow mode on Andrew's own account
only. (b) Early access: availability, quotas, API stability, single vendor, no self-host. (c) Accuracy is
unverified for OUR domain; symptoms must never depend on a classifier alone -- keep the keyword rules as an OR.
(d) An unnecessarily-low bucket costs quality, so the table fails UP; the escalation path must be reliable
(#215's live behaviour on the real model is still unverified). (e) Whether Jev needs few-shot examples or works
zero-shot from natural-language definitions is unknown. (f) It routes; it does not replace the cache work
(#212/#227) or the prefix trimming that makes the bucket prefixes small in the first place.

**Laya (github.com/NandhaKishorM/laya)** -- a self-hosted, reportedly Jev-compatible classifier (same
battery-of-typed-questions shape) surfaced while scoping this build. Deferred until traffic justifies it:
hosting a 421M-parameter model likely costs more in always-on Cloud Run/GPU spend than it would save at this
app's current volume (~15 coach calls/day, per this section's own "hard part" note above) -- the whole point of
Jev-style routing is cutting COST, and a self-hosted model with real infra overhead could easily net negative at
this scale versus Jev's pay-per-call pricing. Revisit once real traffic grows enough to make the shadow-mode
replay in this section's step 1-3 plan meaningful; run that same offline shadow-eval against Laya before any
self-hosting decision, not instead of it.

### Update 2026-12-06 -- embeddings for retrieval (library + athlete history)

**Trigger:** Andrew questioned keyword routing ("all goal setting is intelligence based, why dumb it down to a
tiny list?"). He suspects that even a model-picked `read_library` stays bound to a hand-written INDEX.

**Step 1 (in flight, 2026-12-06):** a general `read_library(file, section?)` tool. The coach picks a card from
INDEX.md by meaning and fetches it. The keyword routes stay as a preload hint only. This removes the hard
keyword dependency, but retrieval is still only as good as INDEX's one-line descriptions.

**Sizes measured 2026-12-06:**
- library: 52 files / 294 H2 sections / ~800 KB (~200k tokens)
- INDEX.md: ~48 KB (~12k tokens)
- reference_list.md: ~180 KB (~45k tokens)
- INDEX and reference_list are in EVERY turn's prefix (see the library-always-loaded-token-budget note)

**Where embeddings earn their place (ranked):**
1. **Prefix cost:** a `search_library(query)` over embedded sections could replace most of the ~57k always-loaded
   INDEX + reference_list tokens. This is the biggest lever, and the same cost story as this IDEA's routing.
2. **Section-level retrieval:** return the 2-3 relevant `## ` sections, not whole cards.
3. **Athlete-history search:** coach texts, notes, debriefs, workout comments and goals grow for years and have
   no index. Semantic search over them ("when did my back last flare?", "what did I eat at the last 100-miler?").
- At 52 cards, model-picks-from-INDEX is roughly as good as embeddings for card *choice*; embeddings matter for
  cost and scale, not for small-library relevance.

**Shape (proposal, not decided):**
- pgvector in the existing Supabase DB; no new service (Supabase stays managed).
- Chunk the library by H2 section, with card title + section heading prepended.
- Re-embed in CI when library/ changes.
- Athlete-history chunks embedded on write.
- Hybrid search: vector + keyword (Postgres FTS).
- Embedding provider TBD. Privacy: athlete text sent to an embedding API needs the same data-handling review as
  Jev (risk (a) above).

**Evals + observability tie-in (Andrew, 2026-12-06):** build this alongside the eval/observability work
(IDEA 026 dashboard, IDEA 027 eval harness).
- Retrieval eval: a labelled set of real coach questions → expected card/section.
- Compare keyword routing vs read_library-from-INDEX vs embedding search on recall@3 and prefix tokens.
- Log every retrieval (query, hits, scores, chosen) to the same Cloud Logging → BigQuery pipe.
- Decision gate: only drop INDEX/reference_list from the prefix once search recall matches or beats
  INDEX-in-prompt on that set.

## IDEA 026 - Coach cost and router dashboard: Cloud Logging → BigQuery → Claude Dashboards

**Status:** idea only (2026-10-20). Andrew wants to build this hands-on, so it is written as a guided walkthrough rather than a build brief. Don't delegate it.

**Why.**
- What we can't see today:
  - whether the Haiku-first router (shadow mode, `router shadow` log lines) would answer safely
  - what each request costs (`claude turn complete` log lines: fresh, cache-read, cache-write and output tokens per model call)
  - whether the 1h cache and the Sonnet 5.5 switch paid off
- Today these numbers come from ad-hoc `gcloud logging read` scripts, and Cloud Run keeps logs for only ~30 days.
- Claude Dashboards (beta, paid plans, launched 2026-10-08) builds a live dashboard from a plain-language question over a data connector: BigQuery, Redshift, ClickHouse, Databricks, Snowflake or Salesforce. We are on Google Cloud already, so BigQuery is the natural bridge.
- The Claude Console's own usage and cost pages already cover spend per model. This idea covers what only our logs know: routing decisions, per-request cost, cache behaviour and prompt size against Haiku's 100k price step.

**The pieces, and what each one does.**
1. **Cloud Logging sink.** A standing rule in GCP that copies matching log entries somewhere else as they arrive. Ours would copy only the coach's structured lines:
   - filter: `jsonPayload.msg="claude turn complete" OR jsonPayload.msg="router shadow"`
   - destination: a BigQuery dataset
   - Log lines carry token counts and routing decisions, never message text (`router shadow` is built that way on purpose). Nothing sensitive lands in BigQuery.
2. **BigQuery dataset.** A table store Claude Dashboards can query.
   - The sink creates one table per log, per day, with `jsonPayload.*` as columns.
   - At our volume (tens of rows a day) this sits inside BigQuery's free tier.
   - It also fixes the 30-day log expiry for this history.
3. **Sink service account.** The sink writes as its own Google identity, which must be granted BigQuery Data Editor on the dataset. This is the step that's easiest to miss.
4. **claude.ai BigQuery connector.** Andrew connects it with his own Google sign-in, so Claude Dashboards can read the dataset.
5. **The dashboards themselves.** Plain-language questions, for example:
   - Haiku answer-vs-escalate share per day
   - Haiku confidence histogram
   - estimated $ saved at confidence thresholds 0.7, 0.8 and 0.9
   - turns where Haiku said "answer" but Sonnet called a write tool (the disagreements that matter)
   - cost per request per day, split by model
   - cache-read vs cache-write share, before and after the 1h TTL change
   - Haiku prompt size distribution against the 100k line

**Hands-on steps (project `open-swim-coach-ashaber`).**
```bash
# 1. dataset (US multi-region matches the default)
bq --project_id=open-swim-coach-ashaber mk --dataset coach_logs

# 2. sink: only the coach's structured lines
gcloud logging sinks create coach-logs-bq \
  bigquery.googleapis.com/projects/open-swim-coach-ashaber/datasets/coach_logs \
  --project=open-swim-coach-ashaber \
  --use-partitioned-tables \
  --log-filter='resource.type="cloud_run_revision" AND resource.labels.service_name="swim-coach-api" AND (jsonPayload.msg="claude turn complete" OR jsonPayload.msg="router shadow")'

# 3. let the sink write: copy the writerIdentity it prints, then grant it on the dataset
gcloud logging sinks describe coach-logs-bq --project=open-swim-coach-ashaber --format='value(writerIdentity)'
#    BigQuery console → coach_logs → Sharing → Permissions → add that identity as "BigQuery Data Editor"

# 4. check rows arrive after the next coach message
bq --project_id=open-swim-coach-ashaber query --use_legacy_sql=false \
  'SELECT timestamp, jsonPayload.msg FROM `coach_logs.*` ORDER BY timestamp DESC LIMIT 5'
```
Then connect BigQuery in claude.ai, point Claude Dashboards at `coach_logs`, and start asking.

**Gotchas.**
- The sink only captures lines from the moment it's created. Older history stays in Cloud Logging, about 30 days. A one-off backfill is possible with `gcloud logging read … --format=json`, then `bq load`.
- Column names come from the JSON keys. Renaming a log field later starts a new column; keep log keys stable.
- Cost estimates in a dashboard need the per-model prices, which aren't in the logs. Either add a small price table (model → $/MTok per token type) or log an estimated cost on each line.
- Router rows only start once the shadow-mode router PR merges and the backend deploys with `COACH_ROUTER_MODE=shadow`.
- Claude Dashboards is beta: expect changes.

**Related:** IDEA 022 (cost audit), IDEA 025 (routing), `scripts/route_report.py`, and the shadow report script from the router PR.

## IDEA 027 - Multi-agent red team, progress auditor, and evals (2026-11-10)

**Goal:** real separate-context agents, not personas in the coach's context, plus an eval harness that answers two questions: *did the agent do it right?* and *has it drifted?* Part of the point is resume depth, so building more than strictly needed is acceptable.

### What already exists
- **Rule-based red team:** `plan_check.check_macro` / `check_week` return `PlanCheckFinding` (id, severity, evidence, consequence, fix, authoring/judgment). Macro findings are saved on `MacroPlan.red_team` as `MacroRedTeamRecord`, with fix/keep_as_is decisions (`athlete_words` required for high severity). The shape was copied from Tim's `red-team.md` (IDEA 009b), so agent findings fit the same review flow with no new UX.
- **One-shot model call:** `ClaudeChat.run_once` (`backend/app/claude.py`), a non-streaming tool loop that returns one answer.
- **Tool groups:** `save_claims.WRITE_TOOLS` / `DRAFT_ONLY_TOOLS` / `SIDE_EFFECT_TOOLS`. A read-only red-team tool list = everything else.
- **Side-by-side pattern:** `router_shadow.py` runs a second model next to Sonnet on a background thread. The athlete never sees it, failures are caught, it logs one structured line, and `router_shadow_captures` stores paired outputs for a human to compare.
- **Insertion point:** plans are drafted then confirmed (`drafts.py`, `author_macro_plan` / `author_week_plan`). The red team runs between the two.
- **Progress data (use case 2):** `ctl_target` per macro week, `_project_ctl_atl_tsb`, `_check_goal_reality`, `execution_score`, `cardiac_drift`, `swolf_trend`, `adapt_week` long-swim progression.
- **Early eval pieces:** `save_claims` is already a deterministic grader. Tool traces are stored per conversation message. Cost and token logs feed BigQuery (IDEA 026). `DEFECTS.md` and dated incidents are a ready list of known failures.

### Use case 1 - plan red team (separate agent)
- **Separate context:** the red team never sees the coach's conversation or reasoning, which would pull it toward agreeing. Input is the draft plan, athlete profile and goals, recent actual load, the engine's findings, and relevant library cards (~10-20k tokens, not the ~166k coach context).
- **Instructions:** Tim's discipline: at most 6 objections, explicitly no padding. It is told what the engine already found and looks for what rules can't catch: fit to the goal, specificity gaps, life and logistics, sessions that interfere (e.g. strength the day before a key swim).
- **Output:** a forced JSON schema reusing `PlanCheckFinding`, plus `source: engine|agent` and an overall verdict.
- **Trigger:** runs automatically when a macro plan or significant week revision is drafted. Not a tool the coach chooses to call, because the agent shouldn't decide when its own work gets reviewed.
- **Rollout:** shadow mode first (log and capture, show the coach nothing). Then feed findings into the existing fix/keep_as_is flow.
- **Model:** a different model from the coach may give more varied objections. Evals decide whether it is worth the cost.
- **Optional:** `.claude/agents/red-team.md` sharing the same prompt file, for CLI agent sessions.

### Use case 2 - progress auditor
- **Engine (new, deterministic):** `progress_report()` compares plan with reality: actual vs. target CTL, long-swim progression planned vs. done, key-session completion, execution-score trend, threshold/CSS trend vs. what goal pace needs.
- **Agent:** classifies each gap as *plan wrong* (targets unrealistic), *athlete off track* (missed sessions, fatigue), *missing data* (unsynced files), or *normal noise*, and says what to change. This judgment is what makes it more than a dashboard.
- **Trigger:** open question: a step inside `/adapt`, or its own weekly schedule.

### Evals
| Question | Type | How |
|---|---|---|
| Did the agent do it right? | Offline eval | Curated cases + graders; run before any prompt or model change |
| Has it drifted? | Regression + online monitoring | Re-run the offline set on every model/prompt change; track production signals over time |

- **Graders, best first:** deterministic code checks, a model judging against a written rubric, human labels.
- **Seeded-flaw set for the red team:** real plans with planted flaws (taper too short, long swim +20%, no recovery week, untapered race, strength before a key swim), plus clean plans. Measure **recall** (caught the flaw), **precision** (didn't pad clean plans), and **stability** (same findings across N runs). Flaws the engine also catches give a free answer key.
- **Incident regression cases:** 2026-09-27 taper "decline" misread; 2026-10-10 false save claim.
- **The red team grades the coach:** its findings on real plans are a production signal; the seeded-flaw evals say whether the red team itself is trustworthy.
- **Drift signals, no labels needed:** `save_claims` hit rate, engine findings per authored plan, keep_as_is override rate, red-team high-severity rate, Haiku/Sonnet router agreement. Chart them on the IDEA 026 dashboard.
- **Infrastructure:** case format (YAML in a new `evals/`), live-API runner with a cost cap via `workflow_dispatch` (never in the unit suite: no-LLM rule), grader modules, results saved per run tagged with model + prompt version, and a diff report between runs.

### Suggested order
1. Eval harness + seeded-flaw set, scored against the existing engine checks (no LLM yet: proves the harness, gives a baseline).
2. Red-team agent in shadow mode, scored by the harness.
3. `progress_report()` in the engine, then the auditor agent.
4. Drift metrics on the dashboard.

### Engine revamp (added 2026-11-10)
Andrew: the deterministic engine's plan output "really isn't good enough to use currently": it is always overridden, and the AI coach writes better plans and workouts. This continues the direction already set (the coach authors plans; the engine supplies data, projections and advisory checks).
- Audit every engine piece and tag it **keep** (zones, load, CTL/ATL/TSB projection, parsers, analyzers), **fix** (checks that fire falsely), or **retire** (generators and templates the coach always overrides). Use real evidence: keep_as_is override rates per finding id, and engine output vs. what the coach actually authored.
- Checks that are overridden most often are noise and erode trust in the red team. Retune or delete them.

### Fable 5.2 window (limited time, billed against limits rather than tokens)
Spend Fable on work whose **output lasts** (evals, labels, designs, audits). Hand the code to Sonnet afterwards. Don't run it unattended (2026-08-27: a Fable run failed mid-task when credits ran out).
1. **Progress auditor:** design the gap classification and write the agent's instructions.
2. **Engine revamp audit:** keep/fix/retire across `engine/swim_coach/`, based on real override data.
3. **Writing the eval set:** seeded flaws, rubrics, expected findings. Highest leverage: it outlives the window and grades every cheaper model afterwards.
4. **Reference red team:** Fable red-teams current real plans (Renee's 33.3 km, Andrew's 2027 ultra MTB). Immediately useful, and its findings become reference answers to measure the Sonnet red team against. This also answers whether the red team needs a top model or whether Sonnet is enough.
5. **Coach context audit:** decide what in the ~166k prefix is dead weight (judgment over a large document; ties to cost, IDEA 022/025).
6. **2027 season macro (24h / ultra MTB):** one high-stakes plan. A Fable vs. Sonnet coach comparison is itself an eval case.
7. **Research verification** (the existing policy): taper/CTL rebuild research, library files awaiting human review.

**Resume angle:** separate-context agents, structured output contracts, deterministic + model-based review in layers, seeded-flaw evals with precision/recall, regression testing across model upgrades, and model-tiering decisions backed by eval scores.

**Related:** IDEA 009 (Tim's red team), 022/025/026 (cost, routing, dashboard), 012 (autoregulation).

## IDEA 028 - Intervals.icu ToS (effective 2026-12-01): move to OAuth, evaluate their MCP server, reduce Garmin dependency

Read 2026-12-06 against how `backend/app/sync.py` (activity pull) and `backend/app/garmin_push.py` (workout push)
use Intervals.icu today: a personal API key per athlete, held in the `INTERVALS_SYNC_CONFIG` secret. No diff
against the prior ToS was available; "new" below is inferred from wording.

**Findings that touch us:**
- **Cl. 2.5, holding other athletes' personal API keys:** "must not deliberately share a personal API key ... with
  an unauthorised person." Renee's and Tim's keys live in our backend config. This is a grey area; low risk for a
  family app.
  - Cl. 4.2/10.1 name OAuth with each user's authorisation as the route for an "independent operator".
- **Cl. 4.4/9.5, Garmin-sourced data:** data imported from Garmin may carry limits on onward export or use in
  third-party apps, and Intervals may disable a sync or field to honour the provider's licence. Our sync pulls
  mostly Garmin-originated activities, so the likely failure is silent loss of a field or sync, not a legal
  problem.
- **Cl. 5.7/6.3/10.8, operator duties:** as operator of an app holding other athletes' data, Andrew carries the
  consent, security, privacy-notice and deletion duties, and must notify Intervals of any credential compromise.
- **Cl. 10.2, separate API Terms + Developer Guidelines** now govern rate limits, scopes and onward use. NOT YET
  READ -- review them against sync.py/garmin_push.py.
- **Cl. 10.8/10.9:** commercial apps and AI model training are allowed without a separate agreement, subject to
  the API Terms, user authorisation and source licences.
- **Cl. 10.4, first-party Intervals MCP server** (OAuth plus a data-transfer notice).

**Work items:**
1. Read the API Terms (Andrew to paste or link) and check rate limits and onward-use rules against current usage.
2. Replace per-athlete personal keys with OAuth (each athlete authorises; they can revoke; no keys in our
   secret). Keep personal keys only as a fallback during migration.
3. Evaluate the Intervals MCP server, both for coach/agent sessions and as a possible replacement for parts of
   `sync.py`. Weigh data-handling and the cost of tool schemas in the prefix (IDEA 022/025).
4. **Garmin dependency risk (Andrew, 2026-12-06):** Garmin could block or narrow the integration, directly or
   via Intervals.icu's licence.
   - Andrew is checking the current Garmin developer-access status himself.
   - Mitigations: keep direct FIT upload as a first-class ingest path (already built); detect and alert when an
     expected field or sync goes missing instead of failing silently; keep the workout push path independent of
     any single route (see the garmin-intervals-push-architecture and step-loss bug notes).

**Related:** IDEA 022/025 (cost/prefix), the Garmin push architecture and intervals.icu step-loss bug notes.

## IDEA 029 - Crew feed log: bring swim-crew / pit-sync data into the coach, then maybe a Fenix app

Andrew, 2027-01-01. Several open-water events this year, crewed by kayak. Log each feed (what and when) on the
phone, and later maybe on the wrist. Andrew has a Fenix 8 on order. Not started.

**What already exists (two standalone offline PWAs, both localStorage only, nothing reaches the coach):**

| | `ashaber/swim-crew` (open water) | `ashaber/pit-sync` (9 to 5 MTB, 2026-06-13) |
|---|---|---|
| Trigger | feed about every 30 min, countdown restarts at each feed | lap |
| Given | sport drink, water, gel count | bottle size, water, gel, caffeinated gel, plus what came back |
| Also logged | stop time (15 s steps), condition 1-5, GPS pin, notes | signals, rider condition 1-5, notes |
| Athletes | two at once (swipe) | one |
| Export | JSON, epoch `timestamp` per feed | JSON, only an `HH:MM` string and lap duration |

**The gaps:**
- No link to the logged workout, so the coach cannot compare planned with actual fuelling.
- Items have no carb, sodium or caffeine amounts ("gel x1", "sport drink"), so carbs per hour cannot be computed.
- Crew and athlete are different people: the feed log belongs to the athlete's workout, not the crew's kayak file.

**Suggested order:**
1. **Import the swim-crew JSON into a logged workout.** Match by clock time against the workout's `started_at`, and
   have a person confirm the athlete and workout. Store feeds as an additive field on `Workout`. Smallest useful
   step, and every later source needs the same matching.
2. **Product amounts.** A short per-athlete list (name, carbs g, sodium mg, caffeine mg), so one tap logs known
   amounts. Until then an import reports counts, never guessed grams.
3. **Engine read (deterministic):** carbs/h actual vs planned, longest gap between feeds, stop length per feed (crew
   entry vs the watch's own pauses), pace before and after each feed. Constants cite `library/`.
4. **Decide where the logger lives:** keep swim-crew standalone and sync it, or move it into this PWA (IDEA 003
   already suggested merging swim-crew features). Must stay offline-first, with big targets for wet hands.
5. **pit-sync / bike:** same import, but laps need an epoch timestamp added first; its "returned bottle" scale is
   worth keeping, since what was given is not what was drunk.
6. **Connect IQ app for the Fenix 8, only if the phone proves awkward on the water.** Separate Monkey C toolchain
   (already noted as future work in swim-crew). Runs on the watch, not the phone. Sketch: records the kayak
   activity, one button logs the usual feed, a second picks the type (buttons over touch for wet or cold hands),
   and each feed is written to the FIT file as a custom field. Can be installed directly, without the store. Our
   FIT parser does not read custom fields today. To verify against the Connect IQ docs before building.

**Zero-build backup:** press lap at each feed on the kayak activity and add the details later.

**Open questions:**
- Is the 30-minute schedule fixed per event, or does the swimmer call for feeds?
- Are products the same few each time?
- No real test data yet: Andrew raced 2026-06-13 solo and self-supported, so pit-sync logged nothing that day. The
  first crewed swim is the first real test for 3.

**Related:** IDEA 003 (PWA layout), 010 (goals), 021 (race-week logistics), 028 (Garmin dependency), 030 (race bible).

## IDEA 030 - Race manager: a race bible per event, checked against the plan

Andrew, 2027-01-01. `pit-sync` ships a hand-written race bible for the 9 to 5 (`race-bible.md`: date, start and
finish, venue, parking, pit zone, packet pickup, categories, awards, course stats, links). Generalize it: load a
bible for any race, check details such as the start and logistics times, and keep it as a race-day reference.
Not started.

**What already exists here:** `RaceDayPlan` (start time, packing list, timeline relative to the start, notes), stored
on the athlete and cached on the phone with an offline queue. `Event` has the date, distance and priority. Neither
holds venue, pickup hours, parking, cutoffs, rules or links.

**Shape:** the bible is two things.
- **Reference text:** the organiser's guide as Markdown, shown as written.
- **A few structured facts the app can check:** start and finish or cutoff times, packet pickup windows, venue,
  distance or lap length, water temperature and wetsuit rule, mandatory gear, crew or kayak rules, registration
  deadline. Each carries its source and the date it was last checked. Unknown stays blank, never guessed.

**How it gets in:** paste the race page or athlete guide into chat. The coach proposes the facts, a person confirms
them, and the original text is saved unchanged first (same rule as pool-coach texts).

**Checks (deterministic, advisory):**
- Event date and the race-day plan's start time match the bible.
- The timeline fits: arrival falls inside a packet pickup window, staging is before the start, travel leaves room.
- Event distance matches; planned fuelling and lap count fit the cutoff.
- Mandatory gear is on the packing list.
- Facts not rechecked close to race day are flagged, since organisers change start times.

**Where to store it: in the database, with a copy on the phone.** Local-only was considered. It is simpler, but the
coach could not read it to check anything, the crew's phone would not have it, and a cleared browser or new phone
loses it. It fits the existing JSONB, so no migration. Offline reading comes from the same cache as the race-day plan.
Keep it out of the coach's always-loaded context and read it on demand (IDEA 022/025 cost).

**Keep race bibles out of this public repo:** they can hold organiser contacts and where the family will be and when.

**Suggested order:** (1) reference text on an event, readable offline; (2) structured facts and checks; (3) crew
view shared with the feed log (IDEA 029), which together make the race manager.

**Open questions:**
- Does the crew sign in, or get a read-only link?
- One bible per race reused each year (new date, same venue), or a fresh copy each time?

**Related:** IDEA 021 (race-week logistics wording), 022/025 (cost), 029 (crew feed log).

## IDEA 031 - Season planner: from a list of possible races to A/B/C picks that serve the goal

Andrew, 2027-01-01. The goal interview (IDEA 010) and the season macro both exist; nothing helps choose the races in
between. Not started. Tried by hand in a chat session first, and the notes below come from that.

**Andrew's answers:** he starts from a list of maybes; races come in three ways (told to the coach, found by a
research agent, repeated from past years); what decides it is family and crewing, travel/cost/work, and recovery
between races; the result he wants is a season calendar with the reason for each race.

**Flow:** collect candidates → fill in and verify facts → short goal talk → compare → pick A/B/C → save as events.

**What the manual run showed:**
- **Verify every date at the organiser's page.** Store the source link and date checked; say when a fact comes only
  from a listing. Some race sites block automated reads, so "could not verify" must be a normal result.
- **Deadlines matter as much as dates:** price steps, entry openings, sell-outs, lotteries.
- **Past races are the best evidence.** Race history and how each one felt changed the A race more than any fact
  about the events did.
- **Ask what the athlete enjoys, not only what they want to finish.** How a race must be paced ruled one out.
- **Compare demands, not distance:** climbing per mile against courses already raced, estimated time as a range,
  and cutoffs.
- **Blocked weekends** (work, family, other athletes' races) have to be first-class, with clashes shown.

**Pieces to build:**
1. A race candidate record: name, date, place, format, distance, climbing, cutoffs, entry dates and price, source,
   last checked, status (maybe / chosen / dropped, with the reason). Kept apart from `Event` until chosen.
2. Race history with the athlete's own words, reusing race debriefs.
3. Deterministic checks: clashes, weeks between races, demand comparison, time estimate against cutoffs.
4. A research agent that fills candidates within limits (region, months, sport, distance). It proposes; a person
   confirms.
5. On confirmation: create the events with priorities, link each to its goal, then hand over to the season macro.

**Open question:** a shared family view needs one athlete's dates visible in another's plan. Decide who can see what.

**Related:** IDEA 010 (goals), 018/020 (season macro, race markers), 029/030 (race manager).
