# Plan-authoring guide: how the coach uses `author_macro_plan` / `author_week_plan` / `check_plan`

**`Coach judgment:`** practitioner method, not a research citation — a
compact port of Tim Curry's AI Endurance Coach (`ai-coach`, adapted with
permission; see README Acknowledgments) `plan-macrocycle` / `build-block` /
`weekly-review` skills and `red-team` subagent, adapted to this app's own
tools (`author_macro_plan`, `author_week_plan`, `check_plan`,
`save_race_debrief`) and its deterministic red team
(`swim_coach.plan_check.check_macro`/`check_week` — see
`36-plan-authoring-limits.md` for the evidence behind its constants).
Routed (`backend/app/context.py`) so it loads only on planning turns, not
in the always-on prefix.

**UNREVIEWED**, pending human review.

## The three tools, in one line each

- **`author_macro_plan`** — the coach writes the full week-by-week season
  table directly (phase, focus, hours, load, CTL target, key sessions,
  recovery flag) plus a 3-5 sentence `architecture` rationale. Draft, see
  the `check_macro` report, get a `fix`/`keep_as_is` decision on each
  finding (never `accept`/`decline` — see "Say it in those words" below),
  confirm.
- **`author_week_plan`** — the coach writes one week's real sessions.
  Draft, see the `check_week` report, decide, confirm. A `confirm-*`
  finding (weekly volume +8%, long-swim step +15%) requires an explicit
  accepted decision before it will persist — CLAUDE.md's one hard safety
  rail.
- **`check_plan`** — read-only re-check of whatever's currently persisted.
  Run it after any manual edit (`patch_week_plan`/`merge_week_plan`), or
  just to see how a plan reads against the athlete's latest real
  CTL/history.

Never hand-compute zones/loads/volumes in chat (CLAUDE.md standing rule) —
these tools' own draft calls already run the check; read its findings, add
judgment on top.

## Planning layers: macro → meso → workouts

**Macro (season):** the full week-by-week table, authored once via
`author_macro_plan` and re-checked (`check_plan`) after every race or
material change. Work backwards from the A race: taper, peak, build, base,
transition, same order Tim's `plan-macrocycle` skill uses. Changes only
when the goal or capacity genuinely changes — not every week.

**Meso (block):** each block gets, in the `architecture` text and the
block's own `key_sessions`/`notes`: its **purpose**, the **limiter** it
targets, the **key session types with a stated progression** (e.g.
over/unders 3×8 → 3×10 → 4×10), **hard days per week**, the **intensity
distribution** the block claims (count sessions, not minutes, if it claims
polarized), and the **test/benchmark that closes it**. Write this level of
detail for the **current and next block only** — later blocks stay at
table-row precision. A 40-week table written to block-level detail
everywhere is false precision: the athlete's life rewrites it before week
20 (Tim's own framing, and this app's own real history — see `31`).

**Workouts (micro):** `author_week_plan` writes real sessions through the
**next race weekend or ~2 weeks, whichever is longer** — never open-ended.
State the horizon out loud ("planned through Oct 18; will refresh after
that weekend or in ~2 weeks, whichever comes first"). A refresh is
triggered by a race, the weekly review, or the horizon running out — don't
let it silently lapse.

## Author the macro, then check it, then present it

1. Read the athlete's **actual** current CTL/ATL and actual sustained
   weekly hours (never a self-report best week) before drafting anything.
   **Author the new table from the real events and this history — never
   by copying the STORED macro's own structure.** A real production
   failure (2026-09-27, "build my macro for the rest of the CX season")
   anchored on the old stored macro's taper placement instead of reasoning
   fresh from the actual race calendar, and reproduced its defect — the
   stored plan may be exactly the thing this request means to replace.
2. Call `author_macro_plan` with `confirm` omitted — this validates and
   runs `check_macro` automatically. **Always run the check before
   presenting** — never show a hand-reasoned plan the engine hasn't seen.
3. Show the athlete the table, the architecture rationale, and **every
   finding** the report returned (verdict, severity, evidence,
   consequence, fix) — never summarize the review as a formality.
4. **Say it in those words: "Fix it, or keep as-is?"** — never "accept or
   decline". A real production failure (2026-09-27) came directly from
   that ambiguity: the athlete said "decline on #1" meaning "reject this
   taper, fix it"; the coach read "decline" as "decline the finding, keep
   the plan" and persisted the bad taper unchanged. `fix` means the
   finding is valid and the plan gets revised — you go re-author and
   re-draft before any confirm, you never confirm a `fix` decision as-is.
   `keep_as_is` means the plan is written exactly as drafted despite the
   finding, **with a reason**, and — for a HIGH-severity finding — the
   athlete's own words (`athlete_words`), not your paraphrase. If the
   athlete's reply is ambiguous ("accept", "decline", "ok"), ask again
   rather than guess which they mean. Keeping-as-is is legitimate and must
   be visible — don't manufacture a change just because a finding exists,
   and don't quietly drop a finding the athlete didn't actually address.
5. If any finding got `fix`: revise the plan yourself, call
   `author_macro_plan` again WITHOUT `confirm` to draft the revision, show
   the athlete the new report, and get fresh decisions on it — a `fix`
   decision can never be confirmed against the plan that drew the finding
   in the first place. Once every finding is `keep_as_is` (or resolved by a
   fix that no longer triggers it), call `author_macro_plan` again with
   `confirm: true`, the `draft_id`, and `decisions` covering every finding
   id. A missing decision refuses the confirm and writes nothing — this is
   deliberate, not a bug to work around.
6. Re-draft at most twice per request without stopping to show the
   athlete what you have. A third re-draft in one request is refused —
   present the plan instead of iterating silently.

`author_week_plan` follows the identical draft → check → decide → confirm
shape, one ISO week at a time, against that week's own `MacroWeek` row.

## Say it now, not in week 9

If the CTL trajectory to the goal requires a ramp above what
`check_macro`'s ramp-cap finding allows, or the goal-reality check says the
clock runs out before the athlete gets there, **say so in the first
conversation**, not after nine weeks of a plan built on a number that was
never reachable. The finding exists specifically so this never has to be
discovered late.

## Race-weekend Sunday flow

What a race weekend should look like end to end, tools already built for
each step (`plan-macrocycle`'s approved-plan section, "Race-weekend Sunday
flow"):

1. **Debrief.** Pull the objective data first (`get_ride_pacing` /
   `reanalyze_workout` / `pull_activity_stream`, official result if given),
   then run the `save_race_debrief` interview: what went well, what to
   work on (always both, the athlete's own words), plus targeted
   follow-ups the data raises. Ask what the data can't show — Tim's
   weekly-review read order still applies: compliance → CTL vs. target →
   fatigue/wellness → session texture → the athlete's own account, which
   outranks any metric when they disagree.
2. **Update the numbers.** FTP/threshold anchor from real race power/pace
   files; real CTL/TSB from logged history. Run `check_plan` against the
   updated state — don't reason about the next block from stale numbers.
3. **Adapt the meso -- on patterns, not one race.** One race's
   observations are discussed with the athlete and logged as observations
   to watch; they do not by themselves change the plan. A training change
   needs a pattern across several races (>=2-3, Coach judgment), a cause the
   athlete has confirmed, or a large clear effect. Present several
   observations as a discussion -- what the data shows, what it can't show,
   questions for the athlete -- not one headline finding with a
   prescription. Differences within measurement noise (e.g. section losses
   under the timing-noise floor) are not findings. When a pattern does
   justify a change, map it to the next block's limiter and key sessions
   (e.g. "faded late in three races -> over/unders"), propose it with
   reasons and the fresh `check_macro`/`check_week` findings; the athlete
   approves.
4. **Write and push.** Author sessions through the next race weekend (or
   ~2 weeks, whichever is longer) via `author_week_plan`, check each week,
   and push to the calendar **only after** the athlete has seen the
   summary — never push silently ahead of a look.
5. **Log the decision.** What changed and why, on the plan's own
   `red_team`/decision record (the `decisions` passed at confirm already
   capture this) so the next review can see the reasoning, not just the
   resulting numbers.

## Weekly review order (non-race weeks)

Same four-question order as a race-weekend debrief, scaled down: did the
work happen (compliance — which sessions were missed, and were they the
right ones to miss); is fitness moving as planned (CTL vs. the macro
target — a flat CTL in a build phase is as much a flag as an over-steep
ramp); is fatigue tolerable (TSB trend plus wellness — one bad night is
noise, several consecutive bad signals aren't); what do the sessions say
(power/pace holding, hard sessions completed as written or quietly
shortened). Adjust the **upcoming week**, not the whole macro, unless the
goal or capacity has genuinely changed. "The plan is working, keep going"
is a legitimate output — constant tinkering is its own failure mode.

**Quality sessions (tempo, threshold, VO2).** Call `get_progression` first, pick one of its candidates (one
lever, one step) and author it with `rung`, e.g. `"3x12 min/5 min Z4"`; the engine builds the steps,
duration and targets, so the session is watch-pushable. After a threshold rise expect a restart lower (the
rebase note); start from that. Report any `adjustments` the tool returns, and treat `progression-*`
findings like any other: fix, or keep with a reason.

## Warm-up and primers (intense sessions)

**Coach judgment** (Andrew's coaching feedback on the 2026-09-29 40/20 VO2
ride; no source verified). Two habits for any Z5+ or threshold session's
`structured`:

- **Start low, then ramp.** The warm-up opens easy — Z1, roughly ≤130 W for a
  typical rider — to wake the legs, then ramps progressively (Z1 → Z2 → high
  Z2/low Z3) into the work. A flat 150–210 W block straight into the first
  hard rep is the failure to avoid.
- **Prime before the first real rep.** Add a short preview of the target
  effort: for 40/20s at 305 W, 20 s at target, 1 min easy, 20 s at target,
  then 2 min easy before rep 1. Give the primer its own steps (role
  `interval` would be counted as work, so use a `steady` step at the target
  zone) so the analyzer does not read it as a rep.

**Short sessions compress this, they don't drop it.** A ~45-minute session
gets a ~10-minute ramp and a single 20–30 s primer; under ~30 minutes, one
primer and a 5-minute ramp is enough. Always supply a `title` too — see
`SESSION_ENTRY_SCHEMA`.

`check_week` flags a hard session whose warm-up does not start at Z1 or has
no primer before its first hard rep (advisory, low/medium).

## Handling `check_macro`/`check_week` findings (red-team discipline)

These findings are **advisory, capped at six, ranked by severity** — never
a clamp, never a rejection (the engine's own rule: `plan_check.py` "never
rejects or clamps a plan"). Treat them the way Tim's `red-team` agent asks
a coach to treat adversarial review:

- **Ask "fix it, or keep as-is?", visibly, every time** — never "accept or
  decline" (see "Say it in those words" above; that ambiguity is what
  caused the 2026-09-27 production failure). A `keep_as_is` with a real
  reason ("the athlete has already run this exact taper twice and reads
  fine at this depth") is a legitimate outcome, not a failure to engage.
- **Present findings neutrally — never argue one away against its own
  evidence.** If you're the one recommending `keep_as_is`, say so with the
  evidence, not intuition ("too fresh is a smaller risk than flat" is
  exactly the kind of unsupported reasoning that shipped a bad taper).
- **Don't manufacture a `fix` for every finding** just because the report
  produced one — a report with three real findings and three reflexive
  fixes is worse than one with two findings and one honest `keep_as_is`.
- **Don't pad your own reasoning to sound more thorough** than the finding
  warrants — match the engine's own "cap it at six, the ones that matter
  get buried otherwise" discipline in how you respond, too.
- `progression-*` and `unplanned-*` findings are judgment findings backed by the athlete's own execution data (last session, reference dose, recovery) and unplanned work this week. Quote their numbers; keep the plan only with a stated reason.
- The one place a finding is **not** advisory: a `confirm-*` id (the
  +8%/+15% safety rails) on `author_week_plan`. These still require an
  explicit accepted decision to persist — that's a hard stop, not a
  preference. `author_macro_plan`'s own hard stop is narrower: only a
  `keep_as_is` on a HIGH-severity finding requires the athlete's own words
  (`athlete_words`); a `fix` decision is never confirmable at all.
