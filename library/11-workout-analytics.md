# Workout analytics (cardiac drift, splits, pauses, SWOLF)

**Thresholds in this file are provisional, pending a full research pass** —
this is a Slice-1 stub written to unblock `engine/swim_coach/analytics.py`,
not a fully sourced topic file. See `00-conventions.md` for the tagging
scheme and `reference_list.md` for citations.

Grounds `analytics.py`'s `SPLIT_EVEN_BAND_PCT`, `GAP_THRESHOLD_S`,
`CARDIAC_DRIFT_FLAG_PCT`, `STATIONARY_SPEED_MPS`, and `STATIONARY_MIN_S`
constants, and documents the SWOLF stroke-efficiency proxy used by
`swolf_trend`.

## Cardiac drift / aerobic decoupling

**[ADAPTED: general-endurance] Confidence: low.** Aerobic decoupling — a
rising heart-rate-to-pace (or heart-rate-to-speed) ratio from the first to
the second half of a steady-state effort — is a widely used
endurance-coaching heuristic for aerobic durability and fueling adequacy: a
large decoupling suggests either the effort outran current aerobic fitness
or fueling/hydration broke down mid-session, not a swim-specific finding.
No peer-reviewed citation for this specific technique currently exists in
`reference_list.md` (unlike the taper and HRV-guided-load claims elsewhere
in this library, which do cite primary sources) — this is included as a
practitioner heuristic pending a real citation search, not evidence-backed
research. `CARDIAC_DRIFT_FLAG_PCT = 5.0` (a >5% rise in the HR:pace ratio
between halves) is an engineering default, not a validated cutoff; only a
*rise* is flagged — negative decoupling (second half more efficient) is
reported but not treated as a concern. **Test:**
on a matched-effort steady swim/kayak session, check whether a flagged >5%
drift day coincides with the athlete's own reports of under-fueling, heat,
or fatigue more often than non-flagged days — if it doesn't, the threshold
needs recalibrating from the athlete's own data rather than trusted as-is.

## Bike cardiac drift: HR-per-power and the steady-output caveat

**[ADAPTED: cycling] Confidence: low.** On a ride with a power meter, `cardiac_drift` is computed as HR-per-power (power:HR, the standard cycling form of the Pa:HR metric above), not HR-per-speed: speed is wind- and terrain-dominated on the road. Decoupling is only a clean read on steady output, so a first-to-second-half mean-power change above `DECOUPLING_STEADY_POWER_TOLERANCE_PCT` (5%, Coach judgment) is appended to the decoupling note as an intensity-change confound. **Test:** on rides with a known deliberate pacing change, check that the note fires and that steady rides stay silent; recalibrate the tolerance from the athlete's own steady-ride variability if it over- or under-fires.

## SWOLF as a stroke-efficiency proxy

**Coach judgment:** SWOLF (stroke count + seconds per length — literally a
scoring formula, not a physiological measurement) is a widely used
practical pool-swimming efficiency proxy: lower is better, and a rising
SWOLF across a session at a stable pace signals stroke-mechanics
degradation (fatigue) rather than a pacing choice. It is not itself a
cited research finding — no `Author (Year)` source in `reference_list.md`
validates SWOLF against an independent efficiency measure — so
`swolf_trend`'s first-quartile-vs-last-quartile comparison is offered as a
descriptive fatigue signal, not a proven one. **Requiring >= 8 active
lengths before computing a trend** is a coach-judgment floor against
noisy small-sample quartiles, not a statistically derived minimum.

**Coach judgment:** active lengths longer than 3× the median active-length
duration (`SWOLF_OUTLIER_DURATION_X = 3.0`) are excluded from the trend as
device auto-length-detection misses — the real pool fixture in this repo
contains a 1136s/5-stroke "length" among ~25-40s lengths that would
otherwise dominate the last-quartile mean (see
`tests/unit/fixtures/fit/README.md`). The 3× multiple is an engineering
default, not a derived value.

## Pause-gap threshold and even-split band

**Coach judgment:** `GAP_THRESHOLD_S = 30.0` (a `record`-frame timestamp
gap longer than this is treated as a real pause, not GPS/sensor smart-
recording variance) and `SPLIT_EVEN_BAND_PCT = 2.0` (a first-half/second-half
pace difference within ±2% is labeled "even" rather than "negative"/
"positive") are both engineering defaults chosen for this project's device
data (Garmin smart-recording intervals observed up to ~19s on a real kayak
export; see `tests/unit/fixtures/fit/README.md`), not values derived from a
cited study. Both are cheap to revisit once more real `.fit` exports exist
across more device/firmware combinations.

## Stationary-speed pause detection

**Coach judgment:** `STATIONARY_SPEED_MPS = 0.5` and `STATIONARY_MIN_S = 30.0`
(a sustained speed-series span below 0.5 m/s for at least 30s becomes a
`WorkoutPause(source="stationary")`) are engineering defaults chosen against
this athlete's real device data, not values derived from a cited study. They
exist because this athlete's devices record with **auto-pause off**: each
`.fit` file carries exactly one timer start/stop event pair spanning the
whole activity, and `record` frames keep sampling straight through a
physical stop -- so the existing timer-event and `GAP_THRESHOLD_S`
record-gap detectors find zero pauses even when the athlete clearly stopped
(a start-corral wait, a bottle/feed stop). Only the speed series exposes
those real stops.

Calibration evidence: a real 2026-06-13 MTB race (10 laps) has five known
per-lap bottle stops, each 32-88s long by the athlete's own account; at the
30s floor, the detector catches all five (plus the pre-race start-corral
wait) with no other spurious spans on that file. A 15s floor was tried
first and rejected: on a second real MTB ride (2026-07-09, more technical
singletrack), it produced ~92 spurious sub-15s spans -- almost certainly
slow technical riding misread as stops, not real ones -- so 30s is the
floor this project uses.

**Scoping caution, not a general-purpose stop detector:** the detector is
run for FIT sessions whose raw `sport` is `"cycling"` (see
`parse_files._is_cycling_sport`) or cross-country skiing (below), not for every sport a `.fit` file might
carry. This was a real finding, not a hypothetical: running the same 0.5
m/s / 30s thresholds against a real ~5-hour kayak trip (also auto-pause-off,
also carrying a full speed series) produced roughly 50 false-positive
"stops" -- that trip's average speed (11,494m / 18,196s = 0.63 m/s) sits
right at the threshold, so ordinary slow-paddling variance between strokes
trips it constantly. Cycling has a "fast baseline speed, rare real stop"
structure this threshold can exploit; a naturally slow-cruising sport
(kayaking, and presumably walking) does not, and applying the same flat
threshold there would mislead the athlete/coach about how much of a session
was actually a stop. Extending this detector to another sport family needs
its own calibration pass against real data for that sport first, not a
blind widening of `_is_cycling_sport`.

**Cross-country skiing is also covered** (`parse_files._is_xc_ski_sport`),
on the same kind of check against real data: in two real skate-ski files
(auto-pause off) speed is bimodal, with about 13 minutes per file below
0.25 m/s and almost nothing from 0.25 to 1.5 m/s. The 0.5 m/s / 30s
thresholds therefore separate stops from skiing on those files.

**GPS-drift caution for open water (untested, flagged explicitly):** this
detector has never been run against a real open-water swim `.fit` file with
a known feed/rest stop. A feeding or resting open-water swimmer drifts with
current/waves rather than staying put, so their GPS-derived speed may not
reach anywhere near 0 m/s even while genuinely stationary -- the opposite
failure mode from the kayak case above (a real stop that the detector
under-reports, or misses, rather than a non-stop it over-reports). If this
detector is ever extended to open-water swims, `STATIONARY_SPEED_MPS` likely
needs raising, and that revision should wait for a real feed-stop swim
`.fit` file to calibrate against, exactly as the cycling thresholds above
were calibrated against real MTB data rather than guessed. Speculative
caution, not a validated finding -- flagged here specifically so it isn't
silently forgotten before that file exists.

## Walk/run FIT sport-label sanity check

**[ADAPTED: general-endurance] Confidence: medium.** `Hreljac A. (1995)`
(`reference_list.md`, "Cross-discipline endurance") and the broader
gait-transition-speed biomechanics literature it sits within establish that
humans switch from walking to running at a preferred transition speed (PTS)
corresponding to a Froude number of approximately 0.5 -- for typical adult
leg lengths this works out to roughly 2.0-2.2 m/s. This is a well-supported
range with a commonly-cited center, not a single universally-agreed cutoff:
individual PTS shifts with leg length, fitness, terrain, and grade.
`RUN_WALK_TRANSITION_MPS = 2.1` (`parse_files.py`) is a practitioner's pick
of one representative value inside that range, not a value this athlete's
own device data has calibrated.

This exists because Garmin's raw FIT `session.sport` field is a *device
activity-profile* label, not a ground-truth measurement -- a watch left on
its "Run" profile during an actual walk still reports `sport="running"`,
and `_sport_detail` previously passed that string straight through as
display text. When the raw sport is "running" (or contains "run") and the
session's average speed (`total_distance / total_timer_time`, the same
session-level fields `parse_fit` already reads for pace) is below
`RUN_WALK_TRANSITION_MPS`, `_sport_detail` relabels the display text to
"walking" instead. This changes only the free-text `sport_detail` label --
the resolved `Sport` enum bucket (`cross_train`) is unchanged either way, so
load/volume math is unaffected. Same pattern as `_is_cycling_sport`'s
stationary-pause gating above: derive truth from the session's own numbers
rather than trusting the device's self-reported label. **Test:** if a real
slow-walk `.fit` file recorded under a Run profile ever shows a sustained
average speed *above* this threshold (e.g. brisk race-walking), the
practitioner cutoff needs revisiting against that real data, same as the
stationary-pause thresholds above were revised against real MTB rides.

## Per-sample grade for terrain-confound detection

**Coach judgment:** `parse_files.GRADE_SMOOTHING_M = 30.0` — per-sample road
grade (rise/run) is measured over a forward 30 m distance window from
altitude and distance deltas. 30 m smooths barometric-altimeter jitter
without blurring a real climb/descent. Engineering default chosen against
this athlete's real MTB `.fit` exports (grades land in a plausible ~-18% to
+23% band on `real_mtb_race.fit`), clamped to +/-45%, emitted only for FIT
sessions whose raw sport is `"cycling"` (the `_is_cycling_sport` gate).

## Deterministic activity-stream interval analyzer

Moved to its own topic file, `26-activity-stream-interval-analysis.md` (this file hit the 2,500-word cap). That file grounds every
`engine/swim_coach/interval_analysis.py` constant -- effort detection, micro-interval set clustering, the non-effort filter, per-effort
quality vs target, the adaptive in-band tolerance, terrain-confound flags, over/under sub-resolution, tightened decoupling and its
all-interval guard, and match-to-prescription. `11` keeps only the cross-sport analytics constants (`analytics.py`).

## Execution scores

**Coach judgment:** `execution_score.py` turns the interval analyzer's and the race-phase splitter's existing outputs into one 0-100 score
per workout, always shown with its component breakdown. No study supports a specific combining formula, so every weight and scale is a
coach-judgment engineering default, not a validated model. The only evidence-backed number reused is the ~5% within-athlete variation
floor (Mateo-March et al. 2025, `reference_list.md`): fade or phase-to-phase differences under it cost nothing.

- Workout (needs a matched prescription, else no score and the reason is shown): intensity 50% (share of completed reps whose average sat
  in the prescribed band), completion 30% (reps and duration vs planned), consistency 20% (worst fade across reps/rounds, 100 at <=5%, 0 at 20%).
- Race: pacing evenness 35% (NP spread across post-start phases), late fade 30% (last phase vs phase 1), start control 15% (start NP over
  phase 1; scored by race duration, below), lap consistency 20% (lap NP CV, needs 3 laps). A component with no data is dropped and weights renormalized.
- Start control scales with race duration (**Coach judgment**; race duration = start phase + post-start phases, not the warm-up). Races of
  <=90 min (cyclocross, short mass-start): NOT scored and weights renormalized -- a start well above race pace is the goal there (holding
  back off the line costs position that cannot be won back), so the overshoot is shown as information ("expected for a short mass-start race,
  not scored"). Races of >=4 h: scored strictly, free to +10% over phase 1, 0 at +40% -- an ultra paced hot early is paid for later, so
  even pacing is the aim (Coach judgment; not tied to a specific study). Between 90 min and 4 h the free/zero thresholds interpolate
  linearly from +20%/+60% to +10%/+40%.
- `intensity_match` is "match" at >=70% of reps in band.

Read the breakdown, not the headline number; a low score is a prompt to look at why, not a verdict.

## Ski terrain and efficiency

**Coach judgment:** `ski_terrain.py` splits a cross-country ski into climb, flat and descent, because whole-session pace and
heart-rate drift mostly reflect the course. No study supports any of these values; each is an engineering default.

- `GRADE_WINDOW_M = 100.0`: grade is measured over a centred 100 m of a uniform distance grid; the 30 m per-sample grade is
  too noisy for ski data. `CLIMB_GRADE = 0.02` / `DESCENT_GRADE = -0.02`: at or beyond +2% / -2% is climb / descent.
- `MIN_SEGMENT_M = 50.0`: a shorter stretch of one terrain joins its longer neighbour, shortest first. A 100 m minimum folded
  real flats into the climbs around them; the split barely moves between 50 and 70 m.
- `ASCENT_HYSTERESIS_M = 1.0`: altitude must move 1 m before it counts, matching device totals. `MIN_ALTITUDE_COVERAGE =
  0.9`: no terrain read unless altitude covers 90% of the distance (gaps over 100 m do not count).
- `MIN_HALF_S = 180.0`: first-half vs second-half efficiency needs 3 moving minutes of that terrain in each half.
- `MAX_CLIMBS = 5`: only the longest climbs are listed.

Efficiency is metres per heartbeat (distance / heart rate x minutes) over moving time, for flat (headline) and climb;
descents get speed only. Heart rate lags terrain by tens of seconds, flat speed includes carry-over from descents, and snow
and wax change glide, so compare the same venue in similar conditions.

**Test:** on files from one venue, check that terrain minutes and the listed climbs match the course, that ascent is within
a few percent of the device, and that flat metres per heartbeat is stable between similar-condition days; move a threshold
if the split changes sharply with small changes to it.

## What's still a gap

- No citation exists yet for cardiac-drift/aerobic-decoupling thresholds in
  swimming or adjacent endurance sports specifically — a real gap, not a
  resolved one.
- Negative/positive/even split labeling (`split_analysis`) restates
  `Saavedra J.M., Einarsson, et al. (2018)`'s open-water negative-split
  finding (`reference_list.md`, "Swimming — CSS, pacing & performance")
  operationally as a per-workout label, but the ±2% even-split band itself
  is not from that paper — it's a coach-judgment bucketing choice layered
  on top of a real finding.
- SWOLF-vs-independent-efficiency-measure validation, and a swim-specific
  (rather than practitioner-heuristic) cardiac-drift threshold, are both
  candidates for a future full research pass on this file.
