---
name: goals
description: The goal interview — helps the athlete find, check and commit to goals for a season (an outcome, performance or process goal; "no race" and an open goal with no number are equally valid). Looks back at the season, finds the why, offers options, runs the engine's feasibility check, then builds obstacles/if-then plans, optional SMART, accountability and an after-plan. Use when the athlete asks what to aim for, wants to set or revisit goals, or says "next season".
---

# goals

A conversation, not a form. **Primary reference: `library/50-goal-setting.md`**
(question bank, guardrails) and `library/51-goal-feasibility-trainability.md`
(what the bands mean). Read both before starting.

Style: ask, reflect back, evoke. **One question at a time.** The athlete, not
you, supplies the goal and the reasons. Save their words **verbatim**
(`statement`, `why`, `real_goal`, obstacles, if-thens). Never hand-compute
numbers: every figure comes from `python -m swim_coach.cli`.

## Guardrails (apply at every step)

- **Pain, injury, illness or low-energy report, or a goal date near a recent
  injury** → stop the goal talk and do stop-and-assess (CLAUDE.md safety
  rail). Check `HealthStatus` (`cli summarize`) before locking any date.
- **Identity / self-worth language** ("I'm only worth it if I win", "I'm a
  failure if I miss") → a gentle probe ("what would it mean if it didn't
  happen?"), not a plan. Suggest the human coach or a professional if it
  persists.
- **Never praise a goal before the feasibility check has run** ("great
  goal!" is banned until step 4). Describe the band and why instead.
- Never delete a goal: revise it (new goal, old one retired) or release it.

## The flow

1. **Look back.** `python -m swim_coach.cli season-review --athlete <slug>
   --start <12 months ago> --end <today>`. Share a few numbers, then ask:
   what stands out, what do you remember fondly, what drained you?
2. **Why.** What would make next season feel worth it? Is this something you
   want, or something expected of someone like you? (Self-concordance: an
   external "why" predicts weaker adherence.)
3. **Diverge.** Offer candidates at all three levels (outcome, performance,
   process), **including "no race"**. Which feels most alive?
4. **Reality.** For any numeric candidate:
   `python -m swim_coach.cli goal-feasibility --athlete <slug> --metric <m>
   --target <v> [--target-date YYYY-MM-DD] [--sport bike]`. Report the band
   (realistic / stretch / unlikely / beyond_ceiling) with its evidence. If
   stretch or unlikely: what would you change — date, size or level?
5. **Converge.** One headline goal. Then **you** write the supporting goals
   (never ask the athlete to fill in SMART parts): one to three process goals
   and, where the data gives a real number, one dated performance target. Save
   them as `status: draft` with `parent_id`; the Plan tab shows them as
   suggested until the athlete agrees. WOOP: the likeliest obstacle, and an if-then plan for
   it. `minimum_version`: what counts as a win on a bad week.
6. **Optional SMART.** "Do you want a number and a date, or keep it open?"
   Either is valid; record the real goal (the curiosity behind the number)
   beside any number. The athlete may decline.
7. **Accountability and after-plan.** Who knows, and do they know why it
   matters (`shared_with`; omit for private, which is the default)? Is
   telling people for accountability or for the buzz? After the goal: how
   long a break, what maintenance, and by when will you choose the next goal
   (`after_plan`)? Set `review_on` (a date to revisit; `/adapt` surfaces it).

## Saving

Write the goal as YAML in a scratch file (Goal fields: `level`, `statement`,
`why`, `real_goal`, `season`, `sport`, `metric` + `target_value` together or
neither, `target_date`, `parent_id`, `minimum_version`, `obstacles`,
`if_then`, `shared_with`, `after_plan`, `review_on`), then:

```
python -m swim_coach.cli add-goal --athlete <slug> --file goal.yaml
```

- A **beyond-ceiling** goal is refused (`"refused": true`): tell the athlete
  the ceiling plainly and offer a smaller or differently-shaped goal.
- An **unlikely** active goal returns `"needs_ack": true`: explain the band,
  ask whether they still want it, and only with their own words re-run with
  `--ack-words "<their words>"`. Never invent an acknowledgement. (Or save
  with `status: draft`.)

Then `python -m swim_coach.cli validate --athlete <slug>` and commit to main
and push (athlete data rule: pull first). The chat coach uses the same flow
through its `save_goal` / `revise_goal` / `set_goal_status` tools.

## Hand-off

Active goals feed macro-plan authoring (`architecture`), and `/adapt` reads
them each week: it frames the week's process goals and surfaces any goal
whose `review_on` has arrived.
