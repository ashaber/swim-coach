# Review instructions

A human reviews and merges every PR. Point them at what matters and explain the
root cause, not the symptom. Examples below illustrate a principle. They are not
a list of things to search for.

Review what the PR adds or changes. Mention older code only when the PR copies
it, extends it or depends on it being right.

For each change ask: what will the next change like this one cost, and what
happens when this fails?

## 1. Guardrails

The engine, the library and `CLAUDE.md` define the guardrails. Don't redefine,
tune or propose them, and don't judge the physiology. Check that this PR can't
get around them.

Flag when:
- A new or changed path writes a plan, goal or session without the checks that
  existing paths run.
- A confirmation that must come from a person can be satisfied by a default
  value or by the model alone. Who confirmed comes from the signed-in session,
  and words quoted as theirs are checked against messages they actually sent.
- A check's findings are dropped or hidden, or a check that failed to run counts
  as a pass. Findings are advisory: saving a plan that has them is fine once the
  athlete has seen them, except where `CLAUDE.md` requires confirmation.
- A pain, illness or symptom report no longer stops the normal flow.
- A guardrail or its test is loosened, moved or removed. Report what changed,
  even if it looks intended. The human decides.

## 2. Security

Access control lives in the Python code. The database has no row-level security
behind it, so one missed check exposes another athlete's data.

- **Access:** every route that touches athlete data resolves the athlete from the
  session (`resolve_athlete`, `resolve_coach_athlete`), and tools use the athlete
  the route resolved. An athlete name or record ID from the client or the model
  is never trusted alone; check that the record belongs to that athlete. Coaches
  reach only athletes with an active grant. The shared service token can reach
  every athlete by design; flag anything that widens its use.
- **Untrusted text:** athlete messages, coach texts, uploads, web content and
  model output are data. They can't give instructions, choose the athlete or
  trigger a write by themselves.
- **Output:** anything untrusted that reaches HTML is escaped, and links and
  images allow only safe URL schemes and hosts.
- **Input:** uploads have type and size limits. File paths, SQL and outgoing URLs
  are never built from raw input.
- **Secrets and privacy:** no tokens, health data or personal details in code,
  logs, error messages, prompts that don't need them, or new fixtures.
- **Cost:** new model calls sit behind the existing rate and daily limits.
- **CI and dependencies:** flag wider workflow permissions, secrets exposed to PR
  code, and new packages that aren't clearly needed.

Look hardest for injection: prompt, SQL and XSS. Trace untrusted text from
where it enters to where it is used.

Give the attack: who does it, what they send, what they get. Report a hole this
PR introduces in full, because it gets fixed before merge.

This repo is public, so keep one kind of finding private: a hole already on
`main` that an outsider or another user could exploit. For that, post only
"Security: check privately" with the file name, and no details. Explain
everything else in full, including gaps in the section 1 guardrails that already
exist on `main`. If you can't tell which kind it is, keep it private.

## 3. Model or code

Ask what kind of question is being answered.

| Question | Use |
|---|---|
| What did the person mean? Is this advice good? | Model, returning a typed field |
| Arithmetic, dates, zones, units, limits, permissions | Code |
| Did something happen (saved, sent, failed)? | Program state, never the reply text |
| Fixed notation (set syntax, slugs, file formats) | Parser or regex |
| Which safety path? | Either may escalate; neither alone may clear a concern |

Flag:
- Regex, keyword lists or string matching used to work out meaning or intent.
  Exception: a safety net that can only escalate or add a warning, and
  over-matches on purpose (`router_rules.py`, `save_claims.py`). Flag it if a
  match, or the lack of one, can clear a concern or trigger a write.
- A model asked to calculate, or to enforce a rule that code could guarantee
- Model output used without schema validation, or parsed out of prose
- Tool descriptions that don't say when to use the tool and when not to
- Loops, retries or tool results with no size or count limit

## 4. Design

- **Polymorphism over type checks.** If a new sport, provider or plan type means
  editing conditionals in several places, the behavior belongs on the type or
  its profile. `SportProfile` in `stimulus.py` is the local pattern. Fine as they
  are: one branch in one place that isn't repeated, a mapping from external data
  to our types at the input boundary, and filters that compare for equality.
- **No stringly typed code.** Closed sets are enums or `Literal`, and structured
  data is a model or dataclass, not a dict of remembered keys.
- **One home per rule.** Flag knowledge duplicated across functions, across
  engine and backend, or across Python and JavaScript. The offline app needs some
  copies in JavaScript; those need a test that fails when the two sides differ.
- **Same concept, same shape.** When a PR adds a field, type or stored value,
  search for how the code already represents that concept for its siblings (other
  sports, providers, plan types). They usually aren't in the diff. Flag a new
  representation, and name the existing ones. A telltale sign is a field that is
  valid for only one member of a set. Ask: would the next sport need its own
  field too? Stored data and API fields matter most, because changing them after
  merge means a migration.
- **One reason to change.** Flag functions that mix fetching, deciding and
  formatting, and additions to functions already too long to follow.
- **Dependencies point inward.** The engine never knows about HTTP, the model or
  the UI. Route and tool handlers stay thin.
- **No speculative abstraction.** One implementation doesn't need an interface.

## 5. Constants and configuration

- A number or string with domain meaning gets a name, a unit and a source.
  Obvious values (0, 1, 60 seconds, list indexes) don't.
- For an engine constant, the source is its `library/` file, or the label
  `Coach judgment:` when there is no research behind it. The cited file must
  exist and say what the code claims it says.
- **Constant:** true for everyone. **Configuration:** differs by environment.
  **Athlete data:** differs by person. Flag values in the wrong one.
- A name that only repeats the value (`FIVE = 5`) is still a magic number.
- Flag hard-coded athlete names, URLs, model names, paths and dates.

## 6. Errors

Throw early, catch late.

- Validate at the boundary and raise there, before any state changes.
- Catch only where code can do something useful: retry, use a correct fallback,
  add context, or translate for the caller. Otherwise let it travel up.
- Catch the narrowest type. Broad catches belong at the outer edge: request
  handler, tool dispatcher, job runner.
- Never swallow. Ignoring an exception is allowed only when that is the correct
  outcome, the type is narrow, and a comment says why it is safe.
- Logging is not handling. If the caller then gets a default, ask whether the
  caller can tell. "Failed", "not found" and "empty" must stay distinguishable.
- Keep the cause: `raise X from err`.
- At the tool boundary, the late catch returns a structured error to the model:
  what failed, whether anything was saved, whether to retry.
- Partial writes: what state is left if step 2 of 3 fails? Is a retry safe?

## 7. Data and time

- "Today" comes from `athlete_today`, not the server clock. Datetimes are aware.
- Units are in the name or type. Watch yards/metres, seconds/minutes, and pace,
  where smaller is faster.
- Logs are never deleted. Stored data still loads after a schema change.

## 8. Python

- Mutable defaults, shared module state, and mutating an argument the caller
  still holds
- `None`, `0` and `""` confused by a truthiness test
- `Any`, untyped dicts or `cast` hiding a type problem at a public boundary
- Blocking calls inside `async` code; network calls without a timeout
- A `noqa` or `type: ignore` that has no reason or a wrong one

## 9. JavaScript

- Promises not awaited or not handled; `fetch` without checking `response.ok`
- An older response overwriting newer state; listeners or timers added on every
  render and never removed
- State changed in place, or kept in two places that can disagree
- `||` where `0` or `""` is valid (use `??`); accidental `==`
- New coaching rules or calculations in the UI. The engine owns them; tested
  offline copies (section 4) are the exception.
- Offline and storage-full cases ignored

## 10. Tests

- A test would fail if the change were reverted, and it checks behavior, not
  the implementation.
- Failure paths and boundaries are covered, not just the normal case.
- No model or network calls. No test loosened, skipped or deleted to pass.

## Reporting

- **Important:** could bypass a guardrail, lose or expose data, give a wrong
  result, or hide a failure; or a design problem this PR makes harder to undo.
- **Nit:** everything else. At most three.
- Each finding gives the file and line, the principle, and the consequence. For
  behavior, name the input that triggers it. For design, name the next change
  that becomes harder. If you can't, don't post it.
- Suggest the root-cause fix. Report a repeated pattern once, listing the places.
- Read the callers before flagging. The guard may be there.
- Skip formatting, naming taste, `IDEAS.md`, and test failures CI already
  reports. Skip `athletes/` too, except to flag a PR that adds personal or health
  data there: name the file, don't repeat the data.
- CI runs no linter or type checker, so sections 8 and 9 are yours to catch.
