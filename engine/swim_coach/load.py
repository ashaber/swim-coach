"""Training-load math: tiered session load, weekly volume, monotony, ACWR,
wellness composite, and plan compliance.

Every load number this module produces (``SessionLoad.value``, and anything
derived from it -- daily/weekly totals, monotony, ACWR) is in **AU**
(arbitrary units): a nominal, project-internal scale, not a physical unit
with external meaning. See `library/15-tiered-session-load.md`'s "Unit: AU
(arbitrary units)" section -- this is a naming clarification only, it
changes no formula or constant.

Pure functions over ``list[Workout]`` / ``list[Wellness]`` / ``list[Session]``
-- no I/O, no LLM calls. `cli.py`'s ``summarize`` command is the only caller
that turns these into a printed rollup; `adapt.py` calls straight into this
module for its rule table.

Every named constant below cites its source file per CLAUDE.md's "every
engine constant must cite its library/ file" rule. Two citation classes
appear, same convention as `plan.py` and `zones.py`:
  * `library/reference_list.md` entries that are already curated and
    verified (cited by author/year).
  * PROVISIONAL citations to `library/03-periodization.md` (load-monitoring
    conventions), authored alongside this module on Day 4.

**Design principle (added when the tiered session-load fallback was built,
see `library/03-periodization.md`'s "Load monitoring" section for the full
writeup): a workout's real training load does not depend on whether the
athlete bothered to survey it.** RPE adds fidelity on top of a real,
objective load number -- it does not gate whether a load number exists at
all. Confirmed against the athlete's real logged history: 63 workouts synced from
her watch via intervals.icu, but only 1 carries an RPE (the other 62 are
pure device telemetry -- HR, pace -- with no subjective survey attached). The
old behavior (`session_load` returning ``None`` for a missing RPE, and
`daily_loads` excluding that ``None`` from the day's total) made 62 of her 63
real workouts invisible to every load-monitoring signal built on
`daily_loads` (CTL/ATL/TSB, ACWR, monotony). `session_load` now falls
through five tiers of decreasing fidelity -- sRPE, power-based TSS (bike,
Build I), HR-based TRIMP, swim pace-based intensity, duration-only -- and
only reaches the last tier (which still returns a real number, never
``None``) when literally none of RPE, power+FTP, HR, or (for a swim with a
known CSS) pace are available. We never fabricate a survey answer the
athlete didn't give (the old `assume_default_rpe`/
`DEFAULT_RPE_WHEN_MISSING` escape hatch did exactly that, and has been
removed as dead code now that a real physiologically-grounded fallback
exists at every tier below sRPE).

**Known limitation, flagged honestly rather than silently smoothed over:**
these tiers are NOT on a common numeric scale. sRPE (`duration_min *
rpe`, RPE on a 1-10 scale) and HR-based TRIMP (Banister's exponential
weighting, see below) are both real, cited training-load formulas, but they
were never designed to be summed interchangeably within the same athlete's
history -- a training session scored by TRIMP typically comes out to
roughly a third to a half of what the *same* effort would score via sRPE
(see the worked examples in `tests/unit/test_load.py`). `daily_loads` sums
whatever tier each individual workout resolves to, because that is still
strictly better than the old behavior (a real, lower-fidelity number beats
a silently-excluded workout), but a day mixing an sRPE-scored strength
session with a TRIMP-scored swim will under-represent the swim's relative
contribution compared to two sRPE-scored sessions. This is a real,
documented gap, not a solved problem -- a future pass could calibrate
TRIMP/pace-IF against this athlete's own historical sRPE-vs-HR data once
enough dual-logged sessions exist to fit a personal scaling factor, but
inventing an uncited scaling constant now would trade one silent
distortion for another. Revisit once the athlete logs more RPE alongside her
watch data.

**Partial fix, for whichever athlete has one:** when `Athlete.lthr_bpm`
(a real, self-reported/measured lactate-threshold heart rate) is set,
tier 2's raw TRIMP is additionally rescaled -- see
`_normalize_trimp_to_lthr_hour` and `HR_LOAD_NORMALIZED_SCALE` below --
onto the same "100 = one hour at threshold" unit TSS already uses for
power. This narrows, but does not eliminate, the scale mismatch above: it
brings TRIMP roughly onto TSS's own convention (and TSS/sRPE are still two
different, never-reconciled scales in the broader field, not a solved
mapping this project invented), and it only applies to whichever athlete
has actually entered an `lthr_bpm` -- an athlete with none set still gets
the exact same raw, un-normalized TRIMP as before.

**Second, orthogonal fix -- summing per-lap TRIMP instead of weighting one
whole-session average (confirmed against real data, Aug 2026):** the
"known limitation" above is about tiers never sharing a common scale with
each other. This is a different problem, entirely WITHIN tier 2, and it's
a real property of the math, not a tuning knob: the Banister weighting
function `weight(x) = coefficient * e^(exponent * x)` is convex on
`x >= 0` (a scaled exponential), and so is `x * weight(x)` -- the term
`_trimp_weighting_factor`'s caller actually multiplies by duration to get
TRIMP. By Jensen's inequality, for a convex `f`, `avg(f(x_i)) >= f(avg
(x_i))` -- computing the weighting from one SESSION-AVERAGED HRR fraction
systematically UNDER-counts load relative to computing it from each
smaller time-slice's own HRR fraction and summing, whenever HR varies
within the session. The gap is exactly zero for a steady-state effort
(every lap's HR equals the session average) and grows with how much HR
varies -- exactly why this surfaces on interval/VO2 workouts, not steady
continuous swims/rides. Confirmed against a real over/under bike ride
logged 2026-08-29: 121.67 raw TRIMP from the workout's single whole-session
`avg_hr`, vs. 139.52 raw TRIMP summing the identical formula over the
ride's own 46 device-captured laps -- ~15% higher for the exact same ride.
Independently, TrainingPeaks' own hrTSS documentation (already cited above
`HR_LOAD_NORMALIZED_SCALE`) separately notes HR-based training-stress
metrics "struggle with intense efforts ... because the cardiovascular
system cannot respond rapidly enough to sudden intensity changes" when
computed from session-level HR -- a distinct mechanism, but consistent
with the same conclusion.

`_trimp_from_laps` implements the summed version and is used ONLY when
`workout.laps` is non-empty, every lap has `avg_hr` set (a single lap
missing HR data invalidates the whole approach for that workout -- never
silently treated as zero, which would under-count, the opposite of this
fix's purpose), and the laps' total duration falls within
`TRIMP_LAP_COVERAGE_TOLERANCE` of the workout's own total duration (an
incomplete lap set -- e.g. a few manual laps mid-ride with the rest
unlapped -- can't honestly stand in for the whole session's load). Falls
back to the pre-existing whole-session-average computation, completely
unchanged, whenever any of those conditions fails -- a strict, safe
refinement that changes nothing for the vast majority of existing
workouts (zero or one lap, or incomplete lap HR data). No `TRIMP_*`
constant changes; only the time-resolution the already-cited formula is
evaluated at does.

**Third, orthogonal fix -- putting tier 1 (sRPE) on tier 2's own normalized
scale, when there's enough context to (confirmed against real production
data, Aug 2026):** the "known limitation" above and the LTHR-normalization
fix both describe/narrow the sRPE-vs-TRIMP scale mismatch, but neither
actually TOUCHES tier 1's own output -- LTHR-normalization only rescales
tier 2. Confirmed against two of Andrew's own consecutive real rides: a
2026-08-30 mountain-bike ride logged `rpe=5`, `duration_min=158.5` -- tier 1
fires, raw sRPE = 792.5 AU (unnormalized; sRPE never gets rescaled) against
TrainingPeaks' own power-based TSS of 155 for the same ride. The very next
day (2026-08-29), an over/under ride with no RPE logged fell to tier 2
(HR-TRIMP), landing at 78.6 AU after LTHR-normalization, against
TrainingPeaks' own TSS of 85. TrainingPeaks shows these two days ~1.8x
apart; this engine showed them ~10x apart -- not because either tier's
formula is wrong on its own terms, but because which tier a workout lands
on depends only on whether the athlete happened to log an RPE that day, not
on how hard the workout actually was.

The fix: when `workout.rpe` is set AND the same four preconditions tier 2's
own HR-TRIMP + LTHR-normalization path already requires are ALSO met
(`hr_max`, `hr_rest` with `hr_max > hr_rest`, and `lthr_bpm`), the RPE is
converted to an estimated %HRR fraction (Arney 2019 piecewise-linear
interpolation, `RPE_TO_HRR_POINTS`) and run through the *exact
same* already-cited Banister weighting + LTHR-normalization pipeline tier 2
uses -- no new formula, only a new input feeding the existing one.
(2026-10 update: measured signals -- power TSS, then HR-TRIMP, then swim
pace -- now outrank sRPE, which only sets load when none exists; and
the figures quoted next are from the original linear `rpe / 10` mapping,
since replaced by the interpolation above.) Recomputing the 2026-08-30 ride through
this refined path (real profile: `hr_max=190`, `hr_rest=52`,
`lthr_bpm=172`) gives ~78.5 AU -- versus recomputing that same ride through
tier 2 instead (using its own real `avg_hr=138`, not RPE) at ~121.9 AU, a
~1.55x spread against the RPE-based estimate, the same order of magnitude
as TrainingPeaks' own 1.8x day-to-day spread, not the old ~10x scale
mismatch. Some divergence between the RPE-based estimate and the HR-based
figure for the same ride is expected and legitimate (RPE is subjective, HR
is measured), not a bug to chase to zero.

Honest about the RPE-to-%HRR mapping's own limits: it's a Coach judgment /
PROVISIONAL, low-to-medium-confidence linear approximation, not a validated
personal regression -- see the citation comment above
`_srpe_via_hrr_normalization` for the corroborating (but not
precisely-pinned-down) correlational literature. Like the LTHR-
normalization fix above, this is a no-op -- byte-identical `duration_min *
rpe` output -- for whichever athlete/workout is missing any of the four
preconditions (most profiles have no `lthr_bpm` set).
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from swim_coach.models import Athlete, Session, Wellness, Workout

_SWIM_SPORTS = {"swim_pool", "swim_ow"}

# --- tiered session load --------------------------------------------------------

LoadTier = Literal["srpe", "power_tss", "hr_trimp", "pace_if", "duration"]


@dataclass(frozen=True)
class SessionLoad:
    """One workout's training-load estimate plus which tier produced it --
    callers that only need the number can read ``.value``; callers/debugging
    that need to know the estimate's fidelity (e.g. "is this day's total
    real sRPE or a lower-fidelity fallback?") read ``.tier``. Never silently
    dropped the way a bare ``None`` return used to be -- see module
    docstring.

    ``.value`` is in **AU** (arbitrary units) -- see the module docstring
    and `library/15-tiered-session-load.md`'s "Unit: AU" section. Naming
    only: this does not change what ``.value`` computes to for any tier.
    """

    value: float
    tier: LoadTier


# Power-based TSS (bike, Build I) -- highest priority when reachable -----
# Real, confirmed gap (2026-09-12 live report): an athlete's real UNRATED
# bike ride with a full clean power stream fell all the way to tier 2
# (HR-based TRIMP), completely ignoring the power data sitting right
# there -- "if power is listed, normalized power is best single power
# number" (the athlete's own words). This tier fires whenever `workout.
# analytics.normalized_power_w` (see `analytics.normalized_power_w`,
# Build I) and a positive `ftp_watts` are both available, checked
# first -- BEFORE sRPE and tier 2. Measured power beats self-report for load
# even when the athlete rated the ride (RPE stays stored/displayed; real
# 2026-10 data showed sRPE cutting rides' load roughly in half; see
# `session_load`'s docstring and `test_session_load_power_tss_wins_over_
# srpe_when_athlete_rated_it`).

BIKE_TSS_INTENSITY_EXPONENT = 2.0
# `[EVIDENCE: cycling]` Training Stress Score (TSS), Coggan's standard,
# un-adapted formula: `IF = Normalized Power / FTP`, `TSS = duration_hours
# * IF^2 * 100` -- one hour exactly at FTP (IF = 1.0) scores 100. Per
# `Allen H., Coggan A. (2010)`, *Training and Racing with a Power Meter*
# (2nd ed.), VeloPress -- the SAME source `SWIM_TSS_INTENSITY_EXPONENT`
# below (Tier 3's own constant) already cites (that comment documents this
# exact un-adapted squared-exponent cycling form before applying its own
# deliberate swim-specific cubing) and `library/23-cycling-training.md`'s
# "Training Stress Score, Normalized Power, Intensity Factor" section cites
# in full (Confidence: high -- same citation family as `28-bike-ftp-test-
# protocols.md`'s FTP-test 0.95-of-average convention). Not re-derived
# here, reused directly -- this is cycling's OWN native use of the formula,
# not an adaptation. **Test:** if a computed TSS for a real ride diverges
# materially from what TrainingPeaks or intervals.icu computes for the
# same file, re-derive the NP/IF calculation step by step before trusting
# either number.


# Tier 2: HR-based TRIMP (Banister heart-rate-reserve training impulse) ----------

TRIMP_MALE_COEFFICIENT = 0.64
TRIMP_MALE_EXPONENT = 1.92
TRIMP_FEMALE_COEFFICIENT = 0.86
TRIMP_FEMALE_EXPONENT = 1.67
# ✓ Verified by direct web search this session (title/authors/publisher/
# pages confirmed). Primary source: **Banister EW (1991)**, "Modeling Elite
# Athletic Performance," in *Physiological Testing of Elite Athletes* (Green
# HJ, McDougall JD, Wenger HA, eds), Human Kinetics, Champaign IL, pp.
# 403-424 -- the original TRIMP exponential heart-rate-reserve weighting,
# derived separately for men and women from each group's own blood-lactate
# profile as exercise intensity rises. Corroborated by **Morton RH,
# Fitz-Clarke JR, Banister EW (1990)**, "Modeling human performance in
# running," *Journal of Applied Physiology*, 69(3):1171-1177 -- same
# TRIMP family, running application, same author. `[ADAPTED:
# general-endurance]` -- not swim-specific, but this predates sRPE as the
# field's own original training-load method, applied here as the physio-
# logically-grounded fallback when sRPE isn't available. See
# `library/reference_list.md`'s "Injury & training load" section for the
# full citation entry and `library/15-tiered-session-load.md` for the
# full tiered-load writeup.
# ⚠ **Get this right**: several popular training-log/calculator sites
# reproduce this with the MALE 0.64 coefficient applied to both sexes and
# only the exponent swapped for women (i.e. "0.64 * e^(1.67*x)" for women).
# That does **not** match the primary source -- the coefficient AND the
# exponent both differ by sex. Confirmed via this session's own search
# before hardcoding either number.
#
# TRIMP = duration_min * HRR_fraction * weight(HRR_fraction), where
# HRR_fraction = (avg_hr - HRrest) / (HRmax - HRrest) and weight(x) =
# TRIMP_MALE_COEFFICIENT * e^(TRIMP_MALE_EXPONENT * x) for men,
# TRIMP_FEMALE_COEFFICIENT * e^(TRIMP_FEMALE_EXPONENT * x) for women.

# `estimate_hr_max` below has no dedicated constant -- HRmax is estimated
# as the highest `Workout.max_hr` ever logged in this athlete's own
# history, a Coach judgment / practitioner convention, NOT itself a
# peer-reviewed formula (there is no lab-tested HRmax on file, no fixed
# HRmax field on `Athlete`). The closest corroborating citation found this
# session is **~ Ausland Å., Kelemen B., Seiler S. (2026)**, "An
# Exploratory Study of Maximal Heart Rate Determination in Endurance
# Athletes: Laboratory Testing Versus Field Based," *Frontiers in Sports
# and Active Living*, 8:1806303 -- found real athlete-reported field-effort
# HRmax exceeded standard age-based formulas (Fox 220-age, Tanaka
# 208-0.7*age) by ~5-6 bpm on average, supporting field-observed data over
# generic formulas. Not an exact match for this convention (that paper
# compares self-reported *maximal-effort* HR against lab tests/formulas,
# not "highest incidentally observed HR across ordinary training
# sessions" -- this athlete's logged workouts are training, not
# standardized max-effort tests, so this proxy is a floor that can only
# rise as more history accumulates, never a confirmed ceiling). Flagged
# honestly as PROVISIONAL, not `[EVIDENCE]`.

HR_REST_LOOKBACK_READINGS = 5
# Coach judgment / PROVISIONAL: a short rolling average of the athlete's
# own most-recently-logged `Wellness.resting_hr` readings (most-recent-N,
# not a calendar-day window) -- recent enough to reflect a genuine change
# in resting fitness quickly, less noisy than a single reading. No
# swim-specific or general-endurance citation for this specific choice of
# N=5; library/03-periodization.md.

HR_REST_GENERIC_FALLBACK_BPM = 60.0
# Coach judgment / PROVISIONAL, not swim-specific: the commonly-cited
# normal adult resting-heart-rate range is ~60-100 bpm (American Heart
# Association patient-education material, "All About Heart Rate"), with
# trained endurance athletes often running at or below the bottom of that
# range. 60.0 is used ONLY when the athlete has never logged a single
# `resting_hr` wellness check-in -- deliberately the top of the commonly-
# cited "normal" range rather than a lower elite-athlete-typical value,
# because a HIGHER assumed HRrest *understates* the HRR fraction and
# therefore *understates* TRIMP -- the safer direction to be wrong in for
# an assumed number feeding a training-load estimate.
#
# Explicitly considered and rejected: deriving HRrest from the athlete's
# own lowest-ever *in-workout* avg_hr instead of a population default.
# Even an easy recovery swim's average HR sits well above true resting HR
# (measured supine/seated, not mid-exercise) -- that proxy would
# systematically UNDERSTATE HRrest, inflate the HRR fraction, and
# overestimate load, which is worse (both less accurate AND wrong in the
# less-safe direction) than the population fallback above.

# Tier 3: swim pace-based intensity (TSS-family formula) -------------------------

SWIM_TSS_INTENSITY_EXPONENT = 3.0
# ✓ Verified by direct web search this session. The general TSS-family
# shape (Coggan/TrainingPeaks cycling "Training Stress Score": `TSS =
# duration_hours * IF^2 * 100`, IF = Normalized Power / FTP -- a 1-hour
# ride exactly at FTP scores 100) comes from **Allen H., Coggan A. (2010)**,
# *Training and Racing with a Power Meter* (2nd ed.), VeloPress -- the
# originating practitioner text for TSS/IF, not a peer-reviewed journal
# source, same footing as this project's other TrainingPeaks-convention
# citations (see `CTL_TIME_CONSTANT_DAYS` below). TrainingPeaks' own
# swim-specific documentation ("Calculating Swimming TSS Score," confirmed
# by direct fetch this session) explicitly CUBES the intensity factor
# instead of squaring it: "because water presents more resistance than
# air, the physiological stress of swimming increases with increasing swim
# speed faster than ... running" -- i.e. this is a deliberate, documented
# swim-specific adaptation of the generic cycling formula, not an
# unexamined carry-over. `[ADAPTED: cycling]`, Confidence: medium (a
# widely-used practitioner convention with a stated physical rationale,
# not an independently validated exponent). Test: if this tier's swim
# loads consistently feel out of proportion to sRPE-scored swims of
# similar perceived effort once more dual-logged data exists, revisit the
# exponent before the HR-TRIMP tier's scale (see module docstring).
#
# IF = css_pace_s_per_100m / avg_pace_s_per_100m -- inverted from the
# power-based IF above because pace is a TIME value (lower = faster), so a
# faster (lower) avg_pace_s_per_100m must produce a HIGHER IF, not lower.
# swim_tss = duration_hours * IF^SWIM_TSS_INTENSITY_EXPONENT * 100.

# Tier 4: duration-only fallback --------------------------------------------------

DURATION_ONLY_ASSUMED_INTENSITY = 5
# Coach judgment, last resort only: the 1-10 RPE scale's "somewhat hard"
# midpoint, applied as `duration_min * DURATION_ONLY_ASSUMED_INTENSITY` ONLY
# when a workout has no RPE, no HR (or no usable HRmax/HRrest context), and
# is either not a swim or has no pace/CSS data -- i.e. every richer signal
# this module knows how to use has already been checked and failed.
# Deliberately kept on the same numeric scale as tier 1 (duration * a
# 1-10 value) purely so a duration-only fallback day doesn't create an
# even bigger scale discontinuity in the mixed-tier daily sum than tiers
# 2/3 already do (see module docstring's "known limitation" -- this is a
# scale-compatibility choice, not a claim about this specific workout's
# actual effort). This is NOT the old `assume_default_rpe` escape hatch --
# that let a caller *opt into* faking an RPE for exclusion purposes; this
# fires unconditionally as the guaranteed final tier so a workout is never
# simply absent from a load total for lack of one specific signal.
# library/03-periodization.md.


ZONE_ASSUMED_RPE = {"Z1": 2, "Z2": 4, "Z3": 6, "Z4": 8, "Z5": 9}
# Coach judgment: a provisional Z1-Z5 -> assumed-CR-10-RPE translation
# authored for this build (`session_target_load_au` below), NOT an
# [EVIDENCE]/[ADAPTED] research citation -- there is no library source that
# says "a Z3 swim session feels like a 6 out of 10." The mapping is chosen
# to line up with two things this codebase already commits to: `library/
# 19-srpe-protocol.md`'s Foster CR-10 modified Borg scale (0=Rest/Nothing
# at all ... 10=Maximal/Exhausting, with 3=Moderate/4=Somewhat Hard/
# 5=Hard/7=Very Hard as the nearest anchored points), and `library/
# 04-css-intensity-anchors.md`'s existing qualitative Z1 ("easy aerobic") ..
# Z5 ("max effort / race pace") zone labels. It exists purely so a PLANNED
# session (which has a zone, never an RPE -- nobody has done it yet) can get
# a projected load number in the same AU unit `session_load`'s tier-1 sRPE
# path produces for a COMPLETED workout, so planned-vs-actual comparisons
# (see `session_target_load_au` and `quality.workout_quality`'s
# `load_delta_pct`) are on a common scale. This is explicitly a rough,
# revisitable guess, not a validated intensity-to-effort model -- library/
# 03-periodization.md.
#
# Reuses the existing `DURATION_ONLY_ASSUMED_INTENSITY` constant (Tier 4,
# below) as `session_target_load_au`'s own fallback for a planned session
# with no `intensity.zone` set at all -- same "last-resort flat constant,
# never a missing number" convention as that tier, just applied to a
# projection instead of an actual. Not redefined here.


def session_target_load_au(session: Session, athlete: Athlete) -> float:
    """Projected training-load estimate (AU) for a PLANNED `Session`, before
    it's ever been swum -- the planned-side counterpart to `session_load`'s
    actual-side estimate.

    `value = session.duration_min * ZONE_ASSUMED_RPE.get(zone,
    DURATION_ONLY_ASSUMED_INTENSITY)`, where `zone` is
    `session.intensity.get("zone")`. A session with no recognized zone (or
    no zone at all -- e.g. an `anchor: "rpe"` session with no `zone` key)
    falls back to the same flat `DURATION_ONLY_ASSUMED_INTENSITY` constant
    `session_load`'s tier 4 uses, for the same reason: a real number beats a
    missing one. Always `> 0` -- `Session.duration_min` is itself
    constrained `gt=0`, and every value in `ZONE_ASSUMED_RPE` plus the
    fallback constant is positive.

    Coach judgment: this is a provisional zone -> assumed-RPE translation
    (see `ZONE_ASSUMED_RPE` above), not an `[EVIDENCE]`/`[ADAPTED]` research
    citation -- no library source calibrates "what RPE does a Z3 swim feel
    like" for this athlete population. `athlete` is accepted (not just
    `session`) for signature symmetry with `session_load` and to leave room
    for a future per-athlete calibration (e.g. adjusting the zone->RPE
    mapping from that athlete's own logged sRPE-vs-zone history once enough
    dual-logged sessions exist) -- unused for now, deliberately not
    faked-into-use just to justify the parameter.
    """
    zone = session.intensity.get("zone")
    assumed_rpe = ZONE_ASSUMED_RPE.get(zone, DURATION_ONLY_ASSUMED_INTENSITY)
    return session.duration_min * assumed_rpe


def estimate_hr_max(workouts: list[Workout]) -> float | None:
    """Working HRmax estimate: the highest `Workout.max_hr` ever logged
    across this athlete's own workout history (see the comment above this
    function for the practitioner-convention citation and its honest
    limits).

    Returns ``None`` if no workout in `workouts` has `max_hr` logged at all
    -- callers must treat that as "tier 2 (HR-based TRIMP) unavailable,"
    not as a 0 bpm HRmax.

    Deliberately computed from the FULL workout history every time, not
    truncated to "as of" some earlier date: a higher HR observed later
    still reflects the athlete's real physiological ceiling, and the
    estimate is meant to keep improving as more history accumulates, the
    same way a coach's own working estimate of an athlete's max would.
    """
    values = [w.max_hr for w in workouts if w.max_hr is not None]
    return float(max(values)) if values else None


def estimate_hr_rest(
    wellness: list[Wellness], as_of: date, *, lookback_readings: int = HR_REST_LOOKBACK_READINGS
) -> float:
    """Working HRrest estimate as of `as_of`: the mean of the athlete's most
    recent (up to `lookback_readings`) logged `Wellness.resting_hr` values
    dated on or before `as_of` -- see `HR_REST_LOOKBACK_READINGS` above.

    Always returns a real float, never ``None`` -- falls back to
    `HR_REST_GENERIC_FALLBACK_BPM` when the athlete has no `resting_hr`
    reading on or before `as_of` at all (including "never logged one").
    Readings *after* `as_of` are never used, so scoring an older workout
    doesn't borrow from resting-HR data that didn't exist yet at the time.
    """
    values = _daily_field_values(wellness, "resting_hr")
    recent_dates = sorted((d for d in values if d <= as_of), reverse=True)[:lookback_readings]
    if not recent_dates:
        return HR_REST_GENERIC_FALLBACK_BPM
    return statistics.mean(values[d] for d in recent_dates)


def _trimp_weighting_factor(hrr_fraction: float, sex: Literal["male", "female", "other"] | None) -> float:
    """Banister exponential weighting factor for one HRR fraction -- see
    the `TRIMP_*` constants' citation above. `sex` selects the coefficient
    pair; when unknown (`None`, e.g. this athlete's profile has no `sex`
    field set, or `"other"`, which the underlying research does not
    itself distinguish a curve for), this averages the male and female
    weighting curves rather than silently defaulting to one -- a deliberate
    neutral choice, not a resolved citation. Documented here, not just in
    a comment on the constants, because this is the one place the choice
    actually gets made.
    """
    male_weight = TRIMP_MALE_COEFFICIENT * math.exp(TRIMP_MALE_EXPONENT * hrr_fraction)
    if sex == "male":
        return male_weight
    female_weight = TRIMP_FEMALE_COEFFICIENT * math.exp(TRIMP_FEMALE_EXPONENT * hrr_fraction)
    if sex == "female":
        return female_weight
    return (male_weight + female_weight) / 2


TRIMP_LAP_COVERAGE_TOLERANCE = 0.10
# Coach judgment / PROVISIONAL engineering tolerance, NOT research-backed --
# library/15-tiered-session-load.md. Real device lap data won't perfectly
# reconstruct a whole session (a lap-boundary rounding here or there, an
# unlapped few seconds at the very start/end), so `_trimp_from_laps` below
# accepts the laps' total duration as a stand-in for the whole session only
# when it falls within +/-10% of `workout.duration_min * 60`. Chosen the
# same way `HR_REST_LOOKBACK_READINGS` above was: a reasonable, honestly-
# labeled default with no dedicated citation behind the specific number,
# revisitable once more real lap-vs-session-duration data exists across
# this athlete's logged history. Deliberately NOT looser than this: a
# workout where the laps only cover roughly half the session (the athlete
# manually pressed lap a few times but the device didn't auto-lap the
# rest) must fall back to whole-session `avg_hr` rather than silently
# treating the unlapped minutes as if they didn't happen.


def _trimp_from_laps(
    workout: Workout,
    *,
    hr_max: float,
    hr_rest: float,
    sex: Literal["male", "female", "other"] | None,
) -> float | None:
    """Raw (pre-LTHR-normalization) TRIMP summed over `workout.laps`'
    individual laps, or ``None`` if the laps can't safely stand in for the
    whole session -- see the module docstring's "Second, orthogonal fix"
    paragraph for the Jensen's-inequality reasoning this implements
    (summing the convex Banister weighting per lap is mathematically >= the
    single whole-session-average result, never a mere alternative estimate).

    Deliberately reads the RAW device laps, not `WorkoutAnalytics.laps` (the canonical laps): load
    covers the whole recording, warm-up and wait on the line included, and the per-lap HR weighting
    needs laps that tile the session (`TRIMP_LAP_COVERAGE_TOLERANCE`), which a race trimmed to the
    gun does not. Pinned by `test_load_trimp_still_reads_the_raw_device_laps`.

    Applies the *exact same* per-slice formula `session_load`'s
    whole-session tier-2 branch already uses -- `duration_min *
    hrr_fraction * weight(hrr_fraction)`, HRR fraction clamped to
    `[0.0, 1.0]` for the same reason it's clamped there (a lap's own
    `avg_hr` can exceed the current `hr_max` estimate, or dip below the
    assumed `hr_rest`) -- just evaluated once per lap and summed, instead
    of once for the whole session.

    Returns ``None`` (the caller's signal to fall back to the pre-existing
    whole-session-`avg_hr` computation, unchanged) when:
      * `workout.laps` is empty (the overwhelming majority case today).
      * any lap is missing `avg_hr` -- a single lap without HR data
        invalidates the whole sum for this workout. Never silently treated
        as a zero-HR lap or skipped: either would UNDER-count, the opposite
        of this fix's purpose.
      * the laps' total duration isn't within `TRIMP_LAP_COVERAGE_TOLERANCE`
        of the workout's own `duration_min * 60` -- an incomplete lap set
        (e.g. a few manually-pressed laps mid-session with the rest
        unlapped) can't honestly represent the full session's load, so
        those unlapped minutes must not be silently treated as if they
        never happened.

    `hr_max`/`hr_rest`/`sex` are the same single values `session_load`
    already resolved for the whole workout -- this fix is only about the
    time-resolution the HR input is evaluated at, not about deriving a
    different `hr_max`/`hr_rest`/`sex` per lap.
    """
    laps = workout.laps
    if not laps:
        return None
    if any(lap.avg_hr is None for lap in laps):
        return None
    laps_total_s = sum(lap.duration_s for lap in laps)
    session_total_s = workout.duration_min * 60.0
    coverage_ratio = laps_total_s / session_total_s
    if abs(coverage_ratio - 1.0) > TRIMP_LAP_COVERAGE_TOLERANCE:
        return None

    total = 0.0
    for lap in laps:
        lap_duration_min = lap.duration_s / 60.0
        hrr_fraction = (lap.avg_hr - hr_rest) / (hr_max - hr_rest)
        hrr_fraction = max(0.0, min(1.0, hrr_fraction))
        weight = _trimp_weighting_factor(hrr_fraction, sex)
        total += lap_duration_min * hrr_fraction * weight
    return total


HR_LOAD_NORMALIZED_SCALE = 100.0
# Optional tier-2 refinement: rescale a raw Banister TRIMP value so that one
# hour spent exactly at the athlete's own measured lactate-threshold heart
# rate (`Athlete.lthr_bpm`) reads as HR_LOAD_NORMALIZED_SCALE (100) AU --
# the same "100 = one hour at threshold" convention power-based TSS already
# uses in this module (see `SWIM_TSS_INTENSITY_EXPONENT` above: "one hour
# exactly at FTP scores 100"). **✓ Verified by direct fetch this session**:
# TrainingPeaks' own help documentation ("Training with TSS vs. hrTSS:
# What's the Difference?") confirms hrTSS is "based on time in heart rate
# training zones derived from an athlete's lactate threshold heart rate"
# and is normalized against "an estimate of the amount of accumulated TSS
# in an hour" at threshold effort -- i.e. the same threshold-hour=100
# calibration point, just applied to HR instead of power. Separately,
# intervals.icu's own creator ("david," intervals.icu forum, "HRSS
# (normalized TRIMP) training load," confirmed by direct fetch this
# session) describes their "HRSS" heart-rate load option as literally
# Banister TRIMP -- the exact formula this tier already implements --
# "normalized in a similar way to TSS (100 = 1h max effort)," requiring
# only a resting HR and a threshold HR as inputs. Both sources converge on
# the same technique: no new exponential-weighting formula is introduced
# here, only a linear rescale of the existing, already-cited
# `TRIMP_MALE_COEFFICIENT`/`TRIMP_FEMALE_COEFFICIENT` output. `[ADAPTED:
# cycling]` (TSS's own "100=1hr@FTP" convention, borrowed for HR).
# **Confidence: medium** (both practitioner sources independently converge
# on rescaling TRIMP to a threshold-hour=100 unit; the exact interpolation
# a commercial tool like intervals.icu's HRSS uses internally to derive
# HRmax from LTHR when a lab-tested max isn't on file was not published in
# either source consulted, so this implementation keeps using this
# project's own existing `estimate_hr_max` -- see that function's own
# citation/limits above -- as the %HRR denominator rather than inventing an
# unverified LTHR->HRmax ratio). **Test:** if this athlete's own lab- or
# field-tested HRmax ever becomes known, compare it against
# `estimate_hr_max`'s "highest observed" floor and revisit if they diverge
# materially -- a wrong `hr_max` still distorts the %HRR fraction this
# normalization is built on top of.
#
# Deliberately a no-op (returns `trimp` unchanged) whenever `lthr_bpm` is
# `None` -- most athletes/profiles have never set one, and tier 2's
# pre-existing raw-TRIMP behavior is the correct, unchanged default for
# them, not an error condition.


def _normalize_trimp_to_lthr_hour(
    trimp: float,
    *,
    hr_max: float,
    hr_rest: float,
    lthr_bpm: float | None,
    sex: Literal["male", "female", "other"] | None,
) -> float:
    """Rescale a raw Banister TRIMP value (see `HR_LOAD_NORMALIZED_SCALE`
    above for the citations) so one hour at the athlete's own `lthr_bpm`
    reads as 100 AU, directly addressing this module's documented
    "known limitation" (TRIMP and sRPE were never on a common scale) for
    whichever athlete has actually set a threshold HR -- without touching
    sRPE, pace-IF, or duration-only, and without changing tier 2's output
    at all for an athlete who hasn't.

    Returns `trimp` unchanged (the pre-normalization behavior) when
    `lthr_bpm` is `None`, or when it can't be sensibly related to this
    athlete's own `hr_max`/`hr_rest` (`lthr_bpm <= hr_rest` would make the
    reference fraction zero or negative) -- same "don't fabricate a number
    you can't support" posture the rest of this tier already follows.
    Callers are expected to have already confirmed `hr_max > hr_rest`
    (`session_load`'s own tier-2 guard), so that is not re-checked here.
    """
    if lthr_bpm is None or lthr_bpm <= hr_rest:
        return trimp
    lthr_hrr_fraction = max(0.0, min(1.0, (lthr_bpm - hr_rest) / (hr_max - hr_rest)))
    lthr_weight = _trimp_weighting_factor(lthr_hrr_fraction, sex)
    trimp_per_hour_at_lthr = 60.0 * lthr_hrr_fraction * lthr_weight
    if trimp_per_hour_at_lthr <= 0:
        return trimp
    return trimp / trimp_per_hour_at_lthr * HR_LOAD_NORMALIZED_SCALE


# RPE (CR-10) -> estimated %HRR mapping, used ONLY to place sRPE (and the
# duration-only fallback's assumed RPE) onto tier 2's own normalized scale
# when enough HR context exists (see `_srpe_via_hrr_normalization` below).
#
# Piecewise-linear INTERPOLATION through real points -- not a fitted or
# extrapolated regression: CR-10's own definitional endpoints (0 = "Rest /
# Nothing at all" -> 0% HRR; 10 = "Maximal / Exhausting" -> 100%, see
# `library/19-srpe-protocol.md`) plus the three measured (CR-10, %HRR)
# pairs in **Arney B.E., Glover R., Fusco A., Cortis C., de Koning J.J.,
# van Erp T., Jaime S., Mikat R.P., Porcari J.P., Foster C. (2019)**,
# "Comparison of Rating of Perceived Exertion Scales During Incremental and
# Interval Exercise," *Kinesiology*, 51(2):150-157, Table 2 (easy/moderate/
# hard 30-min intervals). The earlier linear `rpe / 10.0` systematically
# undercounted: it called CR-10 3.1 ~31% HRR where the paper measured 63.8%,
# and 6.5 ~65% where it measured 90.0%. A least-squares line through the
# three points is still rejected (it extrapolates to ~47% HRR at RPE 0; the
# table only spans moderate-to-hard efforts); interpolating between the
# points and the endpoints invents no coefficients. `[ADAPTED:
# general-endurance]` (cycle-ergometer subjects), Confidence: low-medium --
# see `library/19-srpe-protocol.md`. **Test:** once an athlete has enough
# workouts with BOTH a logged RPE and real HR, fit a personal RPE-to-%HRR
# relationship instead.
RPE_TO_HRR_POINTS: tuple[tuple[float, float], ...] = (
    (0.0, 0.0),
    (3.1, 0.638),
    (6.5, 0.900),
    (8.9, 0.974),
    (10.0, 1.0),
)


def _rpe_to_hrr_fraction(rpe: float) -> float:
    """Piecewise-linear CR-10 -> %HRR fraction through `RPE_TO_HRR_POINTS`."""
    if rpe <= RPE_TO_HRR_POINTS[0][0]:
        return RPE_TO_HRR_POINTS[0][1]
    for (x0, y0), (x1, y1) in zip(RPE_TO_HRR_POINTS, RPE_TO_HRR_POINTS[1:]):
        if rpe <= x1:
            return y0 + (y1 - y0) * (rpe - x0) / (x1 - x0)
    return RPE_TO_HRR_POINTS[-1][1]


def _srpe_via_hrr_normalization(
    workout: Workout,
    *,
    rpe: float | None = None,
    hr_max: float,
    hr_rest: float,
    lthr_bpm: float,
    sex: Literal["male", "female", "other"] | None,
) -> float:
    """Tier-1 sRPE, refined onto the same numeric scale tier 2 (HR-TRIMP)
    already uses, when enough HR context exists to place it there -- see
    the RPE-to-%HRR citation comment directly above this function and the
    module docstring's third "orthogonal fix" paragraph for the full
    scale-mismatch rationale and the real 2026-08-29/2026-08-30 numbers
    this closes the gap between.

    `estimated_hrr_fraction = _rpe_to_hrr_fraction(rpe)` (piecewise-linear
    through the Arney 2019 points, see `RPE_TO_HRR_POINTS`; `rpe` defaults
    to `workout.rpe`, and the duration-only tier passes its assumed RPE),
    then the *exact same* Banister weighting
    (`_trimp_weighting_factor`) and LTHR-hour normalization
    (`_normalize_trimp_to_lthr_hour`) tier 2 already uses and already cites
    -- no new formula, only a new input (the interpolated fraction standing in
    for a measured HRR fraction) feeding the same pipeline. Callers are expected
    to have already confirmed `hr_max > hr_rest` and `lthr_bpm is not
    None` (`session_load`'s own guard, mirroring tier 2's), so those are
    not re-checked here; `_normalize_trimp_to_lthr_hour` still guards
    `lthr_bpm <= hr_rest` internally, same as it does for tier 2.
    """
    effective_rpe = workout.rpe if rpe is None else rpe
    estimated_hrr_fraction = max(0.0, min(1.0, _rpe_to_hrr_fraction(effective_rpe)))
    weight = _trimp_weighting_factor(estimated_hrr_fraction, sex)
    raw = workout.duration_min * estimated_hrr_fraction * weight
    return _normalize_trimp_to_lthr_hour(
        raw, hr_max=hr_max, hr_rest=hr_rest, lthr_bpm=lthr_bpm, sex=sex
    )


def _has_lthr_context(
    hr_max: float | None, hr_rest: float | None, lthr_bpm: float | None
) -> bool:
    return (
        hr_max is not None and hr_rest is not None and hr_max > hr_rest and lthr_bpm is not None
    )


def session_load(
    workout: Workout,
    *,
    hr_max: float | None = None,
    hr_rest: float | None = None,
    sex: Literal["male", "female", "other"] | None = None,
    css_pace_s_per_100m: float | None = None,
    lthr_bpm: float | None = None,
    ftp_watts: float | None = None,
) -> SessionLoad:
    """One workout's training-load estimate, falling through five tiers of
    decreasing fidelity until one applies -- see module docstring for the
    design principle this replaces (missing RPE used to mean "excluded,"
    not "estimated from the next-best signal"). Always returns a real
    `SessionLoad`, never ``None`` -- the last tier is unconditional.

    **Measured beats self-report (Andrew, 2026-10, "Option A").** Actual
    order: power TSS, HR-TRIMP, swim pace-IF, then sRPE, then duration-only.
    RPE stays stored and displayed (and is the internal-load signal for a
    later internal-vs-external comparison), but sets the load only when no
    measured signal exists. Rationale: Foster 2001 validates sRPE as a
    correlate of / stand-in for HR-based load; it does not show a rating
    should override a measurement. Replayed on real rides, sRPE-with-HR
    overshot HR-TRIMP ~2x (RPE rates overall difficulty, but the mapping
    applies it as the mean %HRR of every minute). Numbering below is
    historical.

    1. **sRPE** (`duration_min * rpe`) when `workout.rpe` is set and no
       measured tier (power, HR, swim pace) is reachable -- the original
       Foster session-RPE model. When `hr_max`, `hr_rest` (`hr_max >
       hr_rest`) and `lthr_bpm` are all known (but no avg HR, else tier 3
       would have fired), the value is refined onto the normalized scale
       via `_srpe_via_hrr_normalization` (RPE -> %HRR through
       `RPE_TO_HRR_POINTS`); otherwise raw `duration_min * rpe`.
    2. **Power-based TSS** (bike, Build I -- see `BIKE_TSS_INTENSITY_
       EXPONENT`'s own citation comment above) when `workout.analytics.
       normalized_power_w` and a positive `ftp_watts` are both available.
       `IF = normalized_power_w / ftp_watts`, `TSS = duration_hours * IF^2
       * 100`. Checked before everything else -- power is higher-fidelity
       than both HR and self-report for a bike ride with a real power
       meter, so it must win whenever reachable (see
       `test_session_load_power_tss_wins_over_hr_trimp_when_both_
       available`).
    3. **HR-based TRIMP** when `workout.avg_hr`, `hr_max`, and `hr_rest`
       are all available (`hr_max > hr_rest`, so a real HRR range exists).
       HRR_fraction is clamped to `[0.0, 1.0]`: a value below 0 would mean
       `avg_hr` sits below the assumed resting baseline (only possible if
       `hr_rest`'s estimate is itself too high) and a value above 1 would
       mean the athlete exceeded the current `hr_max` estimate (expected
       to happen occasionally -- `estimate_hr_max` is a floor, not a
       confirmed ceiling) -- letting either case go unclamped would feed
       an out-of-domain input into the exponential weighting and produce
       a nonsensical (negative or runaway) load.
       When `workout.laps` gives full-coverage, full-HR-data lap detail,
       the raw TRIMP is summed per-lap instead of computed once from the
       whole-session average -- see `_trimp_from_laps` for the exact
       conditions and the module docstring's "Second, orthogonal fix"
       paragraph for why that's more correct, not just an alternative.
       When `lthr_bpm` is also known, the raw TRIMP value is additionally
       rescaled so one hour at threshold reads as
       `HR_LOAD_NORMALIZED_SCALE` (100) AU -- see
       `_normalize_trimp_to_lthr_hour`'s docstring and the citations above
       `HR_LOAD_NORMALIZED_SCALE`. A no-op when `lthr_bpm` is `None`.
       (This is "tier 2" throughout the rest of this module's comments/
       tests -- its own historical numbering is left unrenumbered even
       though it's now the third check in reading order here, to avoid
       churning every existing cross-reference to it; the power-based tier
       above has no such legacy number to preserve.)
    4. **Swim pace-based intensity** (a TSS-family formula, "tier 3"
       elsewhere in this module) when tier 2 isn't available, the workout
       is a swim (`swim_pool`/`swim_ow`), and both `workout.
       avg_pace_s_per_100m` and `css_pace_s_per_100m` are known and
       positive.
    5. **Duration-only** fallback (`DURATION_ONLY_ASSUMED_INTENSITY`,
       "tier 4" elsewhere in this module) -- unconditional, so a workout is
       never simply absent from a load total for lack of one specific
       signal. When `hr_max`/`hr_rest`/`lthr_bpm` context exists the assumed
       RPE is normalized onto the 100-per-threshold-hour scale like the
       other tiers; otherwise raw `duration_min * 5` (unchanged).
    """
    if (
        workout.analytics is not None
        and workout.analytics.normalized_power_w is not None
        and ftp_watts is not None
        and ftp_watts > 0
    ):
        intensity_factor = workout.analytics.normalized_power_w / ftp_watts
        duration_hours = workout.duration_min / 60.0
        power_tss = duration_hours * (intensity_factor**BIKE_TSS_INTENSITY_EXPONENT) * 100.0
        return SessionLoad(value=power_tss, tier="power_tss")

    if (
        workout.avg_hr is not None
        and hr_max is not None
        and hr_rest is not None
        and hr_max > hr_rest
    ):
        trimp = _trimp_from_laps(workout, hr_max=hr_max, hr_rest=hr_rest, sex=sex)
        if trimp is None:
            hrr_fraction = (workout.avg_hr - hr_rest) / (hr_max - hr_rest)
            hrr_fraction = max(0.0, min(1.0, hrr_fraction))
            weight = _trimp_weighting_factor(hrr_fraction, sex)
            trimp = workout.duration_min * hrr_fraction * weight
        trimp = _normalize_trimp_to_lthr_hour(
            trimp, hr_max=hr_max, hr_rest=hr_rest, lthr_bpm=lthr_bpm, sex=sex
        )
        return SessionLoad(value=trimp, tier="hr_trimp")

    if (
        workout.sport in _SWIM_SPORTS
        and workout.avg_pace_s_per_100m is not None
        and workout.avg_pace_s_per_100m > 0
        and css_pace_s_per_100m is not None
        and css_pace_s_per_100m > 0
    ):
        intensity_factor = css_pace_s_per_100m / workout.avg_pace_s_per_100m
        duration_hours = workout.duration_min / 60.0
        swim_tss = duration_hours * (intensity_factor**SWIM_TSS_INTENSITY_EXPONENT) * 100.0
        return SessionLoad(value=swim_tss, tier="pace_if")

    if workout.rpe is not None:
        if _has_lthr_context(hr_max, hr_rest, lthr_bpm):
            return SessionLoad(
                value=_srpe_via_hrr_normalization(
                    workout, hr_max=hr_max, hr_rest=hr_rest, lthr_bpm=lthr_bpm, sex=sex
                ),
                tier="srpe",
            )
        return SessionLoad(value=workout.duration_min * workout.rpe, tier="srpe")

    if _has_lthr_context(hr_max, hr_rest, lthr_bpm):
        # Same normalized scale as the other tiers (100 = one hour at
        # threshold) instead of raw ~5 AU/min, which scored 20 min as 100.
        return SessionLoad(
            value=_srpe_via_hrr_normalization(
                workout,
                rpe=DURATION_ONLY_ASSUMED_INTENSITY,
                hr_max=hr_max,
                hr_rest=hr_rest,
                lthr_bpm=lthr_bpm,
                sex=sex,
            ),
            tier="duration",
        )
    return SessionLoad(
        value=workout.duration_min * DURATION_ONLY_ASSUMED_INTENSITY, tier="duration"
    )


# --- volume & daily load series -----------------------------------------------


def _in_week(d: date, week_start: date) -> bool:
    return week_start <= d < week_start + timedelta(days=7)


def weekly_volume_m(workouts: list[Workout], week_start: date) -> int:
    """Total logged swim distance (meters) in the 7-day window starting
    ``week_start`` (inclusive) through ``week_start + 6 days``.

    Only swim sports (`swim_pool`, `swim_ow`) count toward volume --
    strength/recovery sessions have no `distance_m`. This is the "completed"
    counterpart to `WeekPlan.target_volume_m`.
    """
    return sum(
        w.distance_m
        for w in workouts
        if w.sport in _SWIM_SPORTS and _in_week(w.date, week_start)
    )


def daily_loads(
    workouts: list[Workout],
    *,
    athlete: Athlete | None = None,
    wellness: list[Wellness] | None = None,
) -> dict[date, float]:
    """Total tiered training load per calendar date, across *all* sports.

    Unlike ``weekly_volume_m``, every sport counts here -- training load is
    sport-agnostic total stress (a strength or recovery session still costs
    something), not swim-specific volume.

    Every workout now contributes a real number -- `session_load`'s tier-4
    fallback is unconditional, so (unlike the pre-tiered-fallback behavior)
    a day is never silently absent from the returned dict just because none
    of its workouts had a logged RPE; a day only stays out of the dict if it
    has no workouts logged at all (equivalent to zero for lookup purposes
    via ``.get(day, 0.0)``, same convention as before).

    `athlete` (for `sex`/`css_pace_s_per_100m`/`lthr_bpm`/`ftp_watts`) and
    `wellness` (for `resting_hr` history) feed the power/HR/pace tiers'
    context -- both optional so existing callers that only have workouts on
    hand still get the sRPE and duration-only tiers' behavior unchanged;
    passing them in is what unlocks the richer tiers for RPE-less workouts.
    `estimate_hr_max` is computed once from the full `workouts` list (not
    per-workout) since it's a single working ceiling for the whole history,
    not a per-day figure -- see that function's docstring. `estimate_hr_rest`
    IS evaluated per-workout, anchored to each workout's own date, so
    scoring an old workout never borrows from resting-HR data logged after
    it.
    """
    wellness = wellness if wellness is not None else []
    hr_max = estimate_hr_max(workouts)
    sex = athlete.sex if athlete is not None else None
    css_pace_s_per_100m = athlete.css_pace_s_per_100m if athlete is not None else None
    lthr_bpm = athlete.lthr_bpm if athlete is not None else None
    ftp_watts = athlete.ftp_watts if athlete is not None else None

    totals: dict[date, float] = {}
    for workout in workouts:
        load = session_load(
            workout,
            hr_max=hr_max,
            hr_rest=estimate_hr_rest(wellness, workout.date),
            sex=sex,
            css_pace_s_per_100m=css_pace_s_per_100m,
            lthr_bpm=lthr_bpm,
            ftp_watts=ftp_watts,
        ).value
        totals[workout.date] = totals.get(workout.date, 0.0) + load
    return totals


# --- monotony ------------------------------------------------------------------


def monotony(daily_load_values: dict[date, float]) -> float | None:
    """Foster daily-load monotony = mean(daily loads) / stdev(daily loads).

    Coach-judgment application of the standard monotony bookkeeping method
    (not itself an [EVIDENCE: swim-ultra] claim) -- library/03-periodization.md.
    High monotony (little day-to-day variation) is associated with
    overtraining risk in the broader load-monitoring literature even at
    moderate absolute loads.

    Guards the degenerate cases -- fewer than 2 days of data, or zero
    variation (stdev == 0, e.g. every day identical or only one non-zero
    day) -- by returning ``None`` rather than raising ZeroDivisionError or
    reporting a misleading monotony of 0.
    """
    values = list(daily_load_values.values())
    if len(values) < 2:
        return None
    stdev = statistics.stdev(values)
    if stdev == 0:
        return None
    return statistics.mean(values) / stdev


# --- acute:chronic workload ratio (ACWR) --------------------------------------

ACWR_ACUTE_WINDOW_DAYS = 7
ACWR_CHRONIC_WINDOW_DAYS = 28
# Simple/"coupled" rolling-average ACWR (7-day load sum vs. a 28-day average
# rescaled to weekly units), chosen over an exponentially-weighted moving
# average for transparency and because this project's most actionable
# injury-risk signal for long-swim progression -- "don't exceed the prior
# 30-day longest single swim by >10%" (Garmin-RunSafe cohort,
# library/reference_list.md) -- is implemented directly in `adapt.py`'s
# long-swim ladder, not through ACWR. library/03-periodization.md.
#
# ACWR caveat (library/reference_list.md, Feijen S. et al. 2021): elevated
# ACWR was associated with shoulder pain in *youth* swimmers, but the odds-
# ratio confidence interval's lower bound sits near 1.0 (marginal), and
# "ACWR methodology is broadly criticized" -- the Garmin-RunSafe cohort
# separately found week-to-week ratio/ACWR to be weak predictors compared to
# the single-session-vs-30-day-longest check. Confidence: low. Treat this
# ratio as a coarse secondary signal (used only for the wellness/volume
# "cut volume" rule in adapt.py), not a precise injury forecast.


def acute_chronic_ratio(
    workouts: list[Workout],
    as_of: date,
    *,
    athlete: Athlete | None = None,
    wellness: list[Wellness] | None = None,
) -> float | None:
    """7-day load sum divided by a 28-day average load, rescaled to weekly
    units so both sides are directly comparable (a ratio of ~1.0 means
    "training like a normal week"; see module-level ACWR caveat above).

    ``as_of`` is the last day included in both windows (inclusive). Returns
    ``None`` if the 28-day chronic window has zero total load (nothing to
    compare the acute window against). `athlete`/`wellness` are forwarded
    straight to `daily_loads` -- see that function's docstring for what
    they unlock.
    """
    loads = daily_loads(workouts, athlete=athlete, wellness=wellness)
    acute = sum(
        loads.get(as_of - timedelta(days=i), 0.0) for i in range(ACWR_ACUTE_WINDOW_DAYS)
    )
    chronic_sum = sum(
        loads.get(as_of - timedelta(days=i), 0.0) for i in range(ACWR_CHRONIC_WINDOW_DAYS)
    )
    chronic_weekly_avg = chronic_sum / (ACWR_CHRONIC_WINDOW_DAYS / ACWR_ACUTE_WINDOW_DAYS)
    if chronic_weekly_avg == 0:
        return None
    return acute / chronic_weekly_avg


# --- CTL / ATL / TSB (Banister impulse-response) --------------------------------

CTL_TIME_CONSTANT_DAYS = 42
ATL_TIME_CONSTANT_DAYS = 7
# PROVISIONAL -- library/03-periodization.md (load-monitoring conventions).
# These are the standard cycling/TrainingPeaks Banister-model time constants
# (42-day "Chronic Training Load"/fitness, 7-day "Acute Training Load"/
# fatigue), NOT yet verified for swimming specifically -- they're carried
# over from endurance-cycling load-monitoring practice as Coach judgment,
# the same way `acute_chronic_ratio`'s windows above are `[ADAPTED: running]`.
#
# Specific, flagged citation debt: Thomas, Mujika & Busso (2008), "A model
# study of optimal training reduction during pre-event taper in elite
# swimmers" -- *Journal of Sports Sciences*, 26(6):643-652 -- is real and
# verified by direct web search this session (title/authors/journal/volume/
# pages confirmed), and comes from the same body of taper/fatigue-modeling
# research this constant should eventually be checked against. Elite
# swimmers training 45-50 km/week have reportedly shown a measured fatigue
# time constant around **19 days**, not the 7-day cycling convention used
# here -- but that specific number is sourced only from a secondary summary
# of the paper found this session, not from reading the paper's own primary
# text (it's paywalled; not yet accessible). The citation itself is trusted;
# the number attached to it is not yet independently confirmed the way this
# project's evidence discipline requires -- see `reference_list.md`'s entry
# for the same caveat.
#
# Practical consequence: using ATL_TIME_CONSTANT_DAYS = 7 here may
# materially misjudge how fast this athlete's fatigue actually clears --
# a true ~19-day time constant would make ATL rise and fall much more
# slowly than this module currently models, softening apparent TSB swings
# considerably. Revisit both this constant and the citation above once
# direct access to Thomas, Mujika & Busso (2008)'s primary text is
# available to confirm (or correct) the 19-day figure.


def ctl_atl_tsb_series(
    daily_load_values: dict[date, float],
    *,
    ctl_tau_days: float = CTL_TIME_CONSTANT_DAYS,
    atl_tau_days: float = ATL_TIME_CONSTANT_DAYS,
) -> list[tuple[date, float, float, float]]:
    """CTL ("fitness"), ATL ("fatigue"), and TSB ("form" = CTL - ATL) as
    exponentially-weighted moving averages of daily sRPE load -- the
    standard Banister impulse-response model, in contrast to
    ``acute_chronic_ratio``'s rolling-window ACWR above.

    Walks every calendar day from the earliest to the latest date present
    in ``daily_load_values`` (inclusive), same "day with no logged load
    counts as zero" convention ``daily_loads``/``monotony`` already use --
    a day missing from the dict is treated as a zero-load day, not skipped.
    Seeded at ``CTL = ATL = 0`` immediately before the first day in range,
    then for each day: ``CTL_t = CTL_{t-1} + (load_t - CTL_{t-1}) /
    ctl_tau_days``, ``ATL_t = ATL_{t-1} + (load_t - ATL_{t-1}) /
    atl_tau_days``, ``TSB_t = CTL_t - ATL_t``.

    Returns one ``(date, ctl, atl, tsb)`` tuple per calendar day in range,
    sorted ascending -- same "full series, not a single point-in-time
    number" philosophy as ``wellness_trend`` above, since a trend is what's
    actually useful for spotting a slide.

    Read-only/informational: this feeds athlete-facing context and
    ``get_plan_summary``, not ``plan.py``'s periodization or taper math.

    **Known limitation -- cold start:** seeding both series at 0 means
    early values in a short history aren't meaningful CTL/ATL estimates yet
    -- they're still climbing from zero, not reflecting genuine fitness/
    fatigue. Treat the series as warmed up only after roughly a few
    multiples of the longer time constant (``ctl_tau_days``) worth of days
    have accumulated; don't read early-series values as real fitness/
    fatigue levels.
    """
    if not daily_load_values:
        return []
    start = min(daily_load_values)
    end = max(daily_load_values)
    ctl = 0.0
    atl = 0.0
    series: list[tuple[date, float, float, float]] = []
    day = start
    while day <= end:
        load = daily_load_values.get(day, 0.0)
        ctl = ctl + (load - ctl) / ctl_tau_days
        atl = atl + (load - atl) / atl_tau_days
        series.append((day, ctl, atl, ctl - atl))
        day += timedelta(days=1)
    return series


def recent_weekly_hours(workouts: list[Workout], as_of: date, *, weeks: int = 12) -> list[float]:
    """Total logged hours per calendar week over the trailing `weeks` weeks
    (Monday-start, ending at the Monday-start week containing `as_of`) --
    `plan_check.check_macro`'s `recent_weekly_hours` input (the "max
    sustained recent hours" check, `plan_check.py`). Every sport counts
    (unlike `weekly_volume_m` above, which is swim-distance-only) -- hours
    spent training is sport-agnostic, matching `daily_loads`'s own
    "every sport counts" convention for total training stress.

    Moved here (engine/plan-check-red-team PR 2) from `cli.py`'s own
    private `_recent_weekly_hours` so both `cli.py`'s `check-macro` command
    and `backend/app/tools.py`'s `author_macro_plan`/`check_plan` handlers
    share one implementation rather than two copies drifting apart.
    """
    as_of_monday = as_of - timedelta(days=as_of.weekday())
    week_starts = [as_of_monday - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    totals = {ws: 0.0 for ws in week_starts}
    for workout in workouts:
        ws = workout.date - timedelta(days=workout.date.weekday())
        if ws in totals:
            totals[ws] += workout.duration_min / 60.0
    return [totals[ws] for ws in week_starts]


def recent_tss_per_hour(
    workouts: list[Workout],
    as_of: date,
    *,
    athlete: Athlete | None = None,
    wellness: list[Wellness] | None = None,
    weeks: int = 12,
) -> float | None:
    """Median real training-load-per-hour (AU/hour -- the same tiered
    `session_load` scale `daily_loads` totals; this codebase already treats
    that scale as directly comparable to a coach-authored `MacroWeek.
    load_tss` figure -- e.g. `tools._handle_author_week_plan`'s own
    projected-AU-vs-macro-TSS check) over the trailing `weeks` (default 12,
    6 is also a reasonable lookback per the same caller's own docstring)
    weeks of REAL logged workouts with a real `duration_min > 0`. `None`
    when there's no usable logged history in the window at all -- never a
    fabricated ratio.

    Fixes a real production failure (engine/red-team-taper-gate): a
    coach-authored macro week that sets `hours` but not `load_tss` was
    silently projected as ZERO load in `plan_check`'s CTL/ATL/TSB
    projection (`_spread_weekly_tss_to_daily` had nothing else to spread
    for that week) -- a 1-week and a 2-week hours-only taper both decayed
    to the identical fake TSB regardless of taper length, masking the real
    defect the taper-too-long check exists to catch. This gives
    `plan_check.check_macro` the athlete's own recent logged intensity as
    a real, athlete-specific rate to estimate an hours-only week's load
    from, rather than silently treating unlogged hours as untrained rest.
    """
    as_of_monday = as_of - timedelta(days=as_of.weekday())
    window_start = as_of_monday - timedelta(weeks=weeks)
    window_end_exclusive = as_of_monday + timedelta(days=7)
    wellness = wellness if wellness is not None else []
    hr_max = estimate_hr_max(workouts)
    sex = athlete.sex if athlete is not None else None
    css_pace_s_per_100m = athlete.css_pace_s_per_100m if athlete is not None else None
    lthr_bpm = athlete.lthr_bpm if athlete is not None else None
    ftp_watts = athlete.ftp_watts if athlete is not None else None

    ratios: list[float] = []
    for workout in workouts:
        if not (window_start <= workout.date < window_end_exclusive):
            continue
        if not workout.duration_min or workout.duration_min <= 0:
            continue
        load = session_load(
            workout,
            hr_max=hr_max,
            hr_rest=estimate_hr_rest(wellness, workout.date),
            sex=sex,
            css_pace_s_per_100m=css_pace_s_per_100m,
            lthr_bpm=lthr_bpm,
            ftp_watts=ftp_watts,
        ).value
        ratios.append(load / (workout.duration_min / 60.0))
    if not ratios:
        return None
    return statistics.median(ratios)


def _ctl_as_of(daily_load_values: dict[date, float], as_of: date) -> float:
    """CTL on exactly `as_of`, from the real `ctl_atl_tsb_series` walk --
    not a new load-computation, just a single-date read of it, handling the
    two cases that function's own return shape doesn't answer directly:
    `as_of` before any logged day (no fitness has accrued yet -- 0.0), and
    `as_of` after the last logged day (the series stops at the last real
    day; fitness since then is assumed to keep decaying under zero load,
    same recursion, continued by hand for the gap -- `has_established_
    training_base` below is the only caller, and it always evaluates
    "today," which is routinely after the athlete's most recent logged
    workout).
    """
    series = ctl_atl_tsb_series(daily_load_values)
    if not series:
        return 0.0
    ctl_by_date = {d: ctl for d, ctl, _atl, _tsb in series}
    if as_of in ctl_by_date:
        return ctl_by_date[as_of]
    last_date, ctl, _atl, _tsb = series[-1]
    if as_of < last_date:
        # Before the very first logged day (series starts at min(daily_load_
        # values)) -- no real history exists yet as of this date.
        return 0.0
    days_since = (as_of - last_date).days
    for _ in range(days_since):
        ctl = ctl + (0.0 - ctl) / CTL_TIME_CONSTANT_DAYS
    return ctl


BASE_DETECTION_LOOKBACK_MULTIPLE = 2
BASE_DETECTION_LOOKBACK_DAYS = BASE_DETECTION_LOOKBACK_MULTIPLE * CTL_TIME_CONSTANT_DAYS
BASE_DETECTION_LOOKBACK_WEEKS = BASE_DETECTION_LOOKBACK_DAYS // 7
# PROVISIONAL, Coach judgment -- library/03-periodization.md, no primary
# literature pins an exact "how many weeks of history makes a training base
# established" threshold (confirmed absent by direct search this session,
# alongside the real Issurin block-periodization search that grounds
# `plan.scaffold_sharpening_macro` -- neither Issurin 2008 nor the sources
# already cited in library/24-cycling-periodization-intervals.md specify
# one). This constant is a real, DERIVED number, not an arbitrary round
# one: `ctl_atl_tsb_series`'s own module docstring already states its CTL
# series is only meaningful "after roughly a few multiples of [CTL_TIME_
# CONSTANT_DAYS]" -- an exponential moving average with time constant tau
# closes ~63% of the gap to its steady-state value after 1 tau, ~86% after
# 2 tau, ~95% after 3 tau (standard EWMA-to-steady-state math, not a swim-
# specific claim). BASE_DETECTION_LOOKBACK_MULTIPLE=2 takes the low end of
# that module's own "a few multiples" language -- 2 x CTL_TIME_CONSTANT_
# DAYS (42) = 84 days = exactly 12 whole weeks -- as the shortest window
# this engine's own CTL math would already call "warmed up" rather than
# "still climbing from a cold start." Test: if a real athlete with a
# genuinely short (<12-week) but clearly-consistent training history keeps
# getting refused established-base status while a coach would obviously
# call them base-trained, revisit the multiple (3 tau=95% is the more
# conservative alternative already implied by the same docstring) rather
# than inventing an unrelated number.

BASE_DETECTION_MIN_WEEKS_WITH_LOAD_FRACTION = 0.75
# PROVISIONAL, Coach judgment -- library/03-periodization.md. Requires real
# logged load (any nonzero `daily_loads` total) in at least this fraction of
# the trailing `BASE_DETECTION_LOOKBACK_WEEKS` (9 of 12) -- this is the part
# of `has_established_training_base` that directly answers this build's own
# design brief ("not just one big week skewing a mean"): a single spike week
# amid an otherwise-empty lookback window fails this breadth check even
# though it could inflate a naive mean or a raw CTL reading on its own. No
# citation grounds 0.75 specifically -- it is a deliberately generous
# majority threshold (allows real missed/cutback weeks, e.g. a taper, a
# minor illness, a travel week) without allowing a base to be "established"
# by training in only a small minority of the window.


@dataclass(frozen=True)
class TrainingBaseEvidence:
    """The real, evidence-based numbers behind one `has_established_
    training_base` call -- `established` is the exact same boolean that
    function returns (computed here, once, so the two can never disagree),
    the rest are the underlying evidence a caller can surface HONESTLY to
    an athlete/coach instead of just asserting the boolean (matching
    `taper_search.TaperCandidate`'s own `fits_available_runway`/`ramp_cap_
    fraction_applied` precedent for never letting a consequential engine
    decision happen invisibly -- see `backend/app/tools.py`'s
    `draft_macro_plan` handler, the one real caller that surfaces this).
    """

    established: bool
    lookback_start: date
    lookback_weeks: int
    earliest_logged_day: date | None
    weeks_with_load: int
    min_weeks_with_load_fraction: float
    ctl_at_as_of: float


# Windows for `training_trend`. Coach judgment (library/35-return-from-layoff.md, "Reduced training
# is not a layoff"): half a year holds a season's main build; four-week blocks smooth out one
# missed or huge week. The sustained window reuses BASE_DETECTION_LOOKBACK_WEEKS (library/03).
TREND_WEEKS = 26
TREND_BLOCK_WEEKS = 4


@dataclass(frozen=True)
class TrendBlock:
    """Weekly averages over up to `TREND_BLOCK_WEEKS` complete weeks."""

    start: date
    end: date
    hours_per_week: float
    load_per_week: float
    hours_by_sport: dict[str, float]


@dataclass(frozen=True)
class TrainingTrend:
    """What the athlete has really trained over the past half year, so a few light weeks are
    never mistaken for having no history. `sustained_*` is the best run of
    `BASE_DETECTION_LOOKBACK_WEEKS` weeks by MEDIAN hours (one huge week can't lift it), `None`
    when the history is shorter than that."""

    blocks: list[TrendBlock]
    sustained_hours_per_week: float | None
    sustained_start: date | None
    sustained_end: date | None
    peak_ctl: float
    peak_ctl_date: date
    current_ctl: float


def training_trend(
    workouts: list[Workout], daily_load_values: dict[date, float], as_of: date
) -> TrainingTrend | None:
    """Half-year training trend from COMPLETE weeks only (the week holding `as_of` is left out,
    it would read as a drop). `recovery` entries (sauna, compression...) are not training hours.
    `None` without a complete week of logged training."""
    trained = [w for w in workouts if w.sport != "recovery" and w.date <= as_of]
    this_monday = as_of - timedelta(days=as_of.weekday())
    past = [w.date for w in trained if w.date < this_monday]
    if not past:
        return None
    first = min(past)
    start = max(first - timedelta(days=first.weekday()), this_monday - timedelta(weeks=TREND_WEEKS))
    weeks = [start + timedelta(weeks=i) for i in range((this_monday - start).days // 7)]
    by_week: dict[date, dict[str, float]] = {ws: {} for ws in weeks}
    for w in trained:
        sports = by_week.get(w.date - timedelta(days=w.date.weekday()))
        if sports is not None:
            sports[w.sport] = sports.get(w.sport, 0.0) + w.duration_min / 60.0
    hours = [sum(by_week[ws].values()) for ws in weeks]

    blocks: list[TrendBlock] = []
    for stop in range(len(weeks), 0, -TREND_BLOCK_WEEKS):
        chunk = weeks[max(stop - TREND_BLOCK_WEEKS, 0):stop]
        end = chunk[-1] + timedelta(days=6)
        totals: dict[str, float] = {}
        for ws in chunk:
            for sport, value in by_week[ws].items():
                totals[sport] = totals.get(sport, 0.0) + value
        load = sum(v for d, v in daily_load_values.items() if chunk[0] <= d <= end)
        blocks.append(TrendBlock(
            start=chunk[0], end=end, hours_per_week=sum(totals.values()) / len(chunk),
            load_per_week=load / len(chunk), hours_by_sport={s: v / len(chunk) for s, v in totals.items()},
        ))
    blocks.reverse()

    span = BASE_DETECTION_LOOKBACK_WEEKS
    runs = [(statistics.median(hours[i:i + span]), weeks[i]) for i in range(len(weeks) - span + 1)]
    best = max(runs, default=None)
    series = [(ctl, d) for d, ctl, _atl, _tsb in ctl_atl_tsb_series(daily_load_values) if start <= d <= as_of]
    peak_ctl, peak_date = max(series, default=(0.0, start))
    return TrainingTrend(
        blocks=blocks,
        sustained_hours_per_week=None if best is None else best[0],
        sustained_start=None if best is None else best[1],
        sustained_end=None if best is None else best[1] + timedelta(weeks=span, days=-1),
        peak_ctl=peak_ctl, peak_ctl_date=peak_date, current_ctl=_ctl_as_of(daily_load_values, as_of),
    )


def _training_base_evidence(daily_load_values: dict[date, float], as_of: date) -> TrainingBaseEvidence:
    """Shared implementation behind `has_established_training_base` (the
    bare boolean) and `TrainingBaseEvidence` (the same result plus the real
    numbers behind it) -- see `has_established_training_base`'s own
    docstring for the full three-condition design and citations; this is
    just where the arithmetic actually lives, so the two public entry
    points can never compute a different answer from each other.
    """
    lookback_start = as_of - timedelta(days=BASE_DETECTION_LOOKBACK_DAYS - 1)

    if not daily_load_values:
        return TrainingBaseEvidence(
            established=False,
            lookback_start=lookback_start,
            lookback_weeks=BASE_DETECTION_LOOKBACK_WEEKS,
            earliest_logged_day=None,
            weeks_with_load=0,
            min_weeks_with_load_fraction=BASE_DETECTION_MIN_WEEKS_WITH_LOAD_FRACTION,
            ctl_at_as_of=0.0,
        )

    logged_days_on_or_before_as_of = [d for d in daily_load_values if d <= as_of]
    earliest_logged_day = min(logged_days_on_or_before_as_of) if logged_days_on_or_before_as_of else None

    weeks_with_load = 0
    for week_index in range(BASE_DETECTION_LOOKBACK_WEEKS):
        week_start = lookback_start + timedelta(days=week_index * 7)
        week_total = sum(
            daily_load_values.get(week_start + timedelta(days=offset), 0.0)
            for offset in range(7)
        )
        if week_total > 0:
            weeks_with_load += 1

    ctl_at_as_of = _ctl_as_of(daily_load_values, as_of)

    established = (
        earliest_logged_day is not None
        and earliest_logged_day <= lookback_start
        and weeks_with_load / BASE_DETECTION_LOOKBACK_WEEKS >= BASE_DETECTION_MIN_WEEKS_WITH_LOAD_FRACTION
        and ctl_at_as_of > 0.0
    )
    return TrainingBaseEvidence(
        established=established,
        lookback_start=lookback_start,
        lookback_weeks=BASE_DETECTION_LOOKBACK_WEEKS,
        earliest_logged_day=earliest_logged_day,
        weeks_with_load=weeks_with_load,
        min_weeks_with_load_fraction=BASE_DETECTION_MIN_WEEKS_WITH_LOAD_FRACTION,
        ctl_at_as_of=ctl_at_as_of,
    )


def has_established_training_base(daily_load_values: dict[date, float], as_of: date) -> bool:
    """Whether this athlete already has a real, evidence-based training base
    as of `as_of` -- deliberately takes ONLY the athlete's own real logged
    daily training-load history (the exact `daily_loads(...)` output any
    caller already has on hand) and a date. No `Event`, no `Athlete`, no
    `MacroPlan`, no goal/macro/sport of any kind: this is the whole point
    -- see `plan.scaffold_sharpening_macro`'s own docstring and this
    build's design brief. The same real logged history, evaluated at the
    same `as_of`, MUST return the same answer no matter which event/macro a
    caller is about to plan -- the function signature itself makes this
    structurally impossible to violate, since there is nothing
    event/macro-shaped to even pass in.

    Three conditions, all required, all derived only from `daily_load_values`
    (never inferred from conversation/prose -- see this build's own second
    mandatory correctness property):

    1. **Real history reaches back far enough.** The earliest day with any
       logged load must be on or before `as_of -
       (BASE_DETECTION_LOOKBACK_DAYS - 1)` -- i.e. training was already
       under way before the trailing lookback window even began, not just
       started somewhere inside it. See `BASE_DETECTION_LOOKBACK_DAYS`'s own
       comment for why that specific window length (84 days / 12 weeks) is a
       real, derived number, not an arbitrary one.
    2. **That history is broadly, not sparsely, present.** At least
       `BASE_DETECTION_MIN_WEEKS_WITH_LOAD_FRACTION` of the
       `BASE_DETECTION_LOOKBACK_WEEKS` calendar weeks inside the lookback
       window must contain at least one day of real nonzero logged load --
       see `BASE_DETECTION_MIN_WEEKS_WITH_LOAD_FRACTION`'s own comment for
       why this, not a raw mean, is what guards against one big week
       skewing the read.
    3. **Fitness hasn't fully decayed away by `as_of`.** `_ctl_as_of` (the
       real `ctl_atl_tsb_series` CTL reading, continued forward under zero
       load if `as_of` is after the last logged day) must be `> 0`. Nearly
       always true once (1)/(2) pass -- CTL only reaches exactly zero after
       an extremely long gap since the last logged day -- but a genuine,
       free guard against a real edge case (1)/(2) alone would miss
       nonetheless: a long-ago consistent history that has since gone
       completely quiet for long enough that a coach would no longer call
       it a live "base" today.

    Days in `daily_load_values` dated AFTER `as_of` are never consulted --
    same "don't borrow from data that didn't exist yet" convention
    `estimate_hr_rest` already uses -- so this can be safely evaluated for a
    macro being planned starting today even if the athlete's log already has
    later entries synced in from elsewhere.

    Deliberately does NOT gate on an absolute CTL magnitude (e.g. "CTL must
    exceed N AU") -- this module's own documented "known limitation" (the
    module docstring's tiered sRPE/HR-TRIMP/pace-IF/duration scale mismatch)
    means a single AU threshold could not be trusted the same way across two
    athletes, or even across one athlete's own history if which tier a given
    day happened to resolve to changes over time. The breadth-of-weeks check
    (condition 2) is the real base-detection signal; `_ctl_as_of` (condition
    3) is used only as a cheap, free sanity floor on top of it, not as the
    primary criterion.

    See `TrainingBaseEvidence`/`_training_base_evidence` for the same
    result plus the real numbers behind it, for a caller (e.g. `backend/
    app/tools.py`'s `draft_macro_plan` handler) that needs to surface HOW
    this was decided, not just what.
    """
    return _training_base_evidence(daily_load_values, as_of).established


# --- wellness composite ---------------------------------------------------------


def wellness_composite(entry: Wellness) -> float | None:
    """Daily wellness composite, scaled 1-5 (higher = better recovered).

    mean(sleep_quality, 6-stress, 6-soreness, motivation) -- each term is
    already on the `Wellness` model's native 1-5 scale; stress and soreness
    are inverted (6-x) so every term points the same direction (higher =
    better) before averaging. Coach judgment: this specific weighting/
    composite is Andrew's own scoring of standard wellness-questionnaire
    fields, not an [EVIDENCE] claim -- library/03-periodization.md.

    Returns `None` if any of the four subjective fields is missing (e.g. a
    sync-only row populated by backend/app/sync.py from intervals.icu, which
    only ever carries resting_hr/hrv) -- never derive a fabricated composite
    from a partial subjective set or from objective data alone, same "honest
    None over fabricated number" convention as `monotony()`/
    `wellness_baseline_deviation()` above.
    """
    fields = (entry.sleep_quality, entry.stress, entry.soreness, entry.motivation)
    if any(f is None for f in fields):
        return None
    sleep_quality, stress, soreness, motivation = fields
    return (sleep_quality + (6 - stress) + (6 - soreness) + motivation) / 4


def wellness_trend(entries: list[Wellness]) -> list[tuple[date, float]]:
    """Date-sorted (date, wellness_composite) series, one point per entry
    that has a usable composite.

    Convenience wrapper for the CLI's ``summarize`` command ("wellness
    trend") and for `/adapt`'s judgment review -- a raw series is more
    useful for spotting a slide than a single averaged number.

    Entries with no usable composite (e.g. sync-only rows -- see
    `wellness_composite`) are silently excluded, same "day with nothing to
    report doesn't appear" convention `daily_loads` already uses, rather than
    emitting a `None`-valued point.
    """
    return sorted(
        (entry.date, composite)
        for entry in entries
        if (composite := wellness_composite(entry)) is not None
    )


# --- wellness baseline deviation (RHR / HRV fatigue cross-check) --------------

WELLNESS_BASELINE_ACUTE_WINDOW_DAYS = 7
WELLNESS_BASELINE_CHRONIC_WINDOW_DAYS = 28
# PROVISIONAL -- library/03-periodization.md (load-monitoring conventions).
# Reuses acute_chronic_ratio's 7-day/28-day *coupled* window shape (the
# chronic window includes the acute window, same as ACWR above) purely for
# consistency across this module's rolling-baseline signals -- not because
# 7/28 has been independently validated for daily wellness metrics the way
# it's carried for training load.
#
# The closest swim-specific data point found this session --
# **Kamandulis et al. (2020)**, 22 national-level adolescent swimmers over
# 11 weeks -- found day-to-day HRV alone had *limited* value for estimating
# an athlete's load/tolerance balance, but a consistent ~4.5% HRV
# *reduction* emerged after 3-5 **consecutive** high-volume (>6 km/day)
# days, and HRV correlated inversely (r=-0.35, p<0.05) with large
# (>7 km/day) week-to-week training-load shifts. That's evidence for a
# shorter acute window (~3-5 days) arguably mattering more than a 7-day
# one for HRV specifically -- but "3-5 consecutive high-volume days" is a
# different measurement than "mean of the last N calendar days" (this
# function's shape), so it isn't a direct swap-in citation for
# WELLNESS_BASELINE_ACUTE_WINDOW_DAYS. Treat 7/28 as a defensible,
# consistency-driven default, not a resolved citation the way
# `reference_list.md`'s verification legend expects for an `[EVIDENCE]`
# claim -- same citation-debt posture as `CTL_TIME_CONSTANT_DAYS`/
# `ATL_TIME_CONSTANT_DAYS` above.


def _daily_field_values(entries: list[Wellness], field: str) -> dict[date, float]:
    """Date -> value map for one optional `Wellness` field, skipping entries
    where it's `None` -- both `resting_hr` and `hrv` are optional fields an
    athlete may not log every day (or at all)."""
    values: dict[date, float] = {}
    for entry in entries:
        value = getattr(entry, field)
        if value is None:
            continue
        values[entry.date] = float(value)
    return values


def _window_mean(values: dict[date, float], as_of: date, window_days: int) -> float | None:
    """Mean of whatever values fall in the ``window_days`` ending at
    ``as_of`` (inclusive) -- unlike ``daily_loads``' "missing day counts as
    zero" convention, a day with no logged wellness entry is *skipped*
    here, not treated as zero (a missing resting_hr reading is not a
    resting_hr of zero). Returns ``None`` if the window contains no values
    at all.
    """
    present = [values[d] for i in range(window_days) if (d := as_of - timedelta(days=i)) in values]
    if not present:
        return None
    return statistics.mean(present)


def _pct_deviation(
    values: dict[date, float], as_of: date, acute_window_days: int, chronic_window_days: int
) -> float | None:
    acute_mean = _window_mean(values, as_of, acute_window_days)
    chronic_mean = _window_mean(values, as_of, chronic_window_days)
    if acute_mean is None or chronic_mean is None or chronic_mean == 0:
        return None
    return (acute_mean - chronic_mean) / chronic_mean * 100.0


def wellness_baseline_deviation(
    entries: list[Wellness],
    as_of: date,
    *,
    acute_window_days: int = WELLNESS_BASELINE_ACUTE_WINDOW_DAYS,
    chronic_window_days: int = WELLNESS_BASELINE_CHRONIC_WINDOW_DAYS,
) -> dict[str, float | None]:
    """Percent deviation of the recent (acute-window) average from the
    athlete's own longer-term (chronic-window) average, computed
    independently for `resting_hr` and `hrv` -- the same acute-vs-chronic
    rolling-window shape as `acute_chronic_ratio` above (coupled: the
    chronic window includes the acute window), applied to two wellness
    fields instead of training load.

    Returns ``{"resting_hr_pct_deviation": ..., "hrv_pct_deviation": ...}``,
    each ``float | None``. A field is ``None`` whenever there isn't enough
    data to trust the number -- no logged values for that field at all, or
    (critically) no logged value inside the *acute* window even if older
    chronic-window history exists, since a deviation computed only from
    stale history would misrepresent "right now" as "computed as of
    now". `_window_mean`'s missing-day-is-skipped (not zero) convention
    keeps a single missed check-in from distorting either average.

    **Why this exists, and why it's a separate field from
    `ctl_atl_tsb_series` rather than folded into it:** `ctl_atl_tsb_series`
    is built entirely from sRPE training load, whose *validity* as a
    training-load signal is well-supported (`Wallace, Slattery & Coutts
    2009` -- swim-specific `[EVIDENCE: swim]` support for session-RPE as a
    training-load measure) but whose *reliability* (consistency of the
    same effort producing the same reported RPE) is more mixed:
    `Haddad et al. (2017)`'s review of the session-RPE literature reports
    ICC values for session-RPE ranging from ~0.55 (Scott et al. 2013,
    Australian football, "fair"/borderline-"good") to ~0.95 (excellent) in
    other sports/protocols -- no swim-specific *reliability* number was
    found (only the swim-specific *validity* study above), consistent with
    this project's existing citation-debt pattern of "validity is better
    evidenced than reliability" for this method. `resting_hr`/`hrv` are
    physiologically measured, not self-reported, so they corroborate (or
    fail to corroborate) the sRPE-derived TSB trend from an independent
    measurement channel -- `Bosquet et al. (2008)`'s systematic review
    found resting-HR elevation during overreach real but small-to-moderate
    in magnitude (may fall within day-to-day variability read as a single
    number, hence this function reports a *trend-relative* percentage
    rather than a raw value), and `Kamandulis et al. (2020)` (above) is
    the swim-specific citation that HRV suppression under sustained load is
    real but easy to miss without comparing against the athlete's own
    rolling baseline, exactly what this function does. Per this project's
    "multiple independent signals, not one master number" convention
    (ACWR/monotony/wellness-composite/CTL-ATL-TSB already coexist rather
    than merge), this stays its own clearly-labeled field -- a
    corroborating cross-check for `ctl_atl_tsb_series`'s TSB, not a
    replacement or a blend into it. See `library/10-recovery-hrv.md`'s
    "Oura device trust" section for the separate question of *how much to
    trust the underlying device reading itself* (not addressed here).

    Sign convention (deliberately asymmetric, since "worse" points opposite
    ways for these two fields): a positive `resting_hr_pct_deviation` means
    recent RHR sits *above* baseline (elevated = a fatigue signal); a
    negative `hrv_pct_deviation` means recent HRV sits *below* baseline
    (suppressed = a fatigue signal). Neither field is inverted/rescaled to
    force "higher = worse" onto both -- read each field's own sign in light
    of its own direction.
    """
    rhr_values = _daily_field_values(entries, "resting_hr")
    hrv_values = _daily_field_values(entries, "hrv")
    return {
        "resting_hr_pct_deviation": _pct_deviation(
            rhr_values, as_of, acute_window_days, chronic_window_days
        ),
        "hrv_pct_deviation": _pct_deviation(
            hrv_values, as_of, acute_window_days, chronic_window_days
        ),
    }


# --- compliance ------------------------------------------------------------------


def compliance(planned_sessions: list[Session], workouts: list[Workout]) -> float | None:
    """Percentage of planned swim volume actually completed.

    planned_m = sum of `distance_m` across `planned_sessions` with sport in
    {swim_pool, swim_ow} (strength/recovery sessions have no `distance_m`
    and aren't volume-comparable, so they're excluded rather than coerced to
    zero). completed_m = sum of `distance_m` across `workouts` with sport in
    {swim_pool, swim_ow}, over whatever period the caller already filtered
    both lists to (e.g. one week).

    Returns ``completed_m / planned_m * 100``. Can exceed 100 (over-
    delivered). Returns ``None`` if nothing swim-related was planned (can't
    be "non-compliant" with an empty plan) -- changed from the original
    ``0.0`` (multi-sport-unlock build): a cyclist/lifter's week has no
    swim-distance plan at all, and the old ``0.0`` would have read as
    "perpetually 0% compliant" the moment compliance is ever surfaced for a
    non-swim athlete. Every caller must treat this as Optional now, same
    convention `compliance_by_load` below shares.
    """
    planned_m = sum(
        s.distance_m or 0 for s in planned_sessions if s.sport in _SWIM_SPORTS
    )
    if planned_m == 0:
        return None
    completed_m = sum(w.distance_m for w in workouts if w.sport in _SWIM_SPORTS)
    return completed_m / planned_m * 100


def compliance_by_load(
    planned_sessions: list[Session], workouts: list[Workout], athlete: Athlete
) -> float | None:
    """Percentage of planned training LOAD (AU) actually completed -- the
    sport-agnostic counterpart to `compliance()` above, for an athlete/week
    where summing `distance_m` doesn't make sense (multi-sport-unlock
    build): no single universal target metric exists across sports --
    distance is the right universal unit for swimming, but a cyclist is
    better measured by duration+intensity and a lifter by cumulative work
    (see `models.Event.target_metric`'s docstring for the full framing).
    Load (AU) is the one number `session_target_load_au`/`session_load`
    already compute for every sport, so it's the natural first cross-sport
    compliance signal -- see this PR's design notes / ROADMAP.md IDEA
    007-010.

    planned_au = sum of `session_target_load_au(s, athlete)` across ALL
    `planned_sessions` -- no sport filter (unlike `compliance()`'s
    {swim_pool, swim_ow} allowlist): every session, of any sport, gets a
    load projection, so there's no "not comparable" case to exclude.
    completed_au = sum of `session_load(w, sex=athlete.sex,
    css_pace_s_per_100m=athlete.css_pace_s_per_100m,
    ftp_watts=athlete.ftp_watts).value` across ALL `workouts`. Deliberately
    the same simplified `session_load` call `quality.workout_quality`
    already uses (not the full `hr_max`/`hr_rest`-aware call `daily_loads`
    makes) -- this function, like that one, has no access to the athlete's
    full workout history to derive those, so tier 2 (HR-based TRIMP) is
    unreachable from here even when a workout has HR data; falls through
    to tier 3 (pace, swim only) or tier 4 (duration-only) instead. The
    power-based TSS tier (Build I) needs no such history-derived context
    (just the workout's own `normalized_power_w` and the athlete's
    `ftp_watts`), so it IS reachable here for a bike workout with a power
    stream. Good enough for a compliance PERCENTAGE (both sides use the
    same tiering, so a systematic tier bias mostly cancels between planned
    and actual); callers needing full-fidelity load for other purposes
    should call `session_load`/`daily_loads` directly with real history.

    Returns ``completed_au / planned_au * 100``, or ``None`` if nothing was
    planned (``planned_sessions`` is empty -- `session_target_load_au` is
    always > 0 for any real session, so `planned_au == 0` only when there
    were no sessions at all) -- same "can't be non-compliant with an empty
    plan" convention `compliance()` uses.

    Known, deliberate limitation (explicitly NOT solved here -- a real,
    documented future gap, not an oversight): this compares aggregate load
    only, not whether PRESCRIBED INTERVALS were actually matched. For
    prescribed-interval/HIIT work, matching the intervals is what actually
    drives the intended adaptation, not just hitting the aggregate load
    number for the session/week. intervals.icu already computes its own
    overall workout-compliance percentage with automatic interval detection
    -- a cheap near-term option to pull in later, rather than building
    custom interval-matching logic here.
    """
    planned_au = sum(session_target_load_au(s, athlete) for s in planned_sessions)
    if planned_au == 0:
        return None
    completed_au = sum(
        session_load(
            w,
            sex=athlete.sex,
            css_pace_s_per_100m=athlete.css_pace_s_per_100m,
            ftp_watts=athlete.ftp_watts,
        ).value
        for w in workouts
    )
    return completed_au / planned_au * 100


def compute_compliance(
    planned_sessions: list[Session], workouts: list[Workout], athlete: Athlete
) -> float | None:
    """Dispatches to `compliance()` (distance-based) when `planned_sessions`
    is swim-primary, else to `compliance_by_load()` (AU-load-based) --
    multi-sport-unlock's cross-sport-guidance-isolation constraint: an
    athlete must only ever be affected by generalization work relevant to
    their own sport. "Swim-primary" = any planned session with sport in
    {swim_pool, swim_ow} -- every real swim athlete's week has one, so this
    is byte-identical to calling `compliance()` directly for the athlete (or any
    other swim athlete) today; this function is purely an additive
    selection layer on top, never a behavior change for swim.

    A non-swim-primary week (e.g. a cycling/strength macro, once one
    exists) has no comparable `distance_m` to sum, so it gets the AU-load
    comparison instead. See `compliance_by_load`'s docstring for that path's
    own known limitations.
    """
    swim_primary = any(s.sport in _SWIM_SPORTS for s in planned_sessions)
    if swim_primary:
        return compliance(planned_sessions, workouts)
    return compliance_by_load(planned_sessions, workouts, athlete)
