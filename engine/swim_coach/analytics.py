"""Derived workout analytics: cardiac drift, splits, pause accounting, SWOLF.

Pure functions over `WorkoutLap`/`WorkoutLength`/`WorkoutPause` (and an
optional in-memory series dict -- see `parse_files.parse_fit`'s
`WorkoutDraft.series`) -- no I/O, no LLM calls. `cli.py`'s `ingest` and
`analyze` commands are the only callers that turn these into a persisted
`WorkoutAnalytics` (via `compute_analytics`).

Every named constant below cites `library/11-workout-analytics.md`, which is
explicitly marked provisional pending a full research pass -- see that
file's header and "What's still a gap" section.
"""

from __future__ import annotations

import statistics
from typing import Literal

from swim_coach.models import WorkoutLap, WorkoutLength, WorkoutPause
from swim_coach.power_curve import _riding_timeline, power_curve

# --- constants (library/11-workout-analytics.md) --------------------------------------

SPLIT_EVEN_BAND_PCT = 2.0
# Coach judgment: a first-half/second-half pace difference within +/-2% is
# labeled "even" rather than "negative"/"positive". library/11-workout-
# analytics.md ("Pause-gap threshold and even-split band").

GAP_THRESHOLD_S = 30.0
# Coach judgment: a record-frame timestamp gap longer than this is treated
# as a real pause, not GPS/sensor smart-recording variance (observed real
# gaps up to ~19s on a real kayak .fit export). library/11-workout-
# analytics.md ("Pause-gap threshold and even-split band").

CARDIAC_DRIFT_FLAG_PCT = 5.0
# [ADAPTED: general-endurance] Confidence: low -- an engineering default,
# not a validated cutoff; no swim-specific citation exists yet.
# library/11-workout-analytics.md ("Cardiac drift / aerobic decoupling").

SWOLF_MIN_LENGTHS = 8
# Coach judgment: minimum active-length count before computing a SWOLF
# first-quartile-vs-last-quartile trend, a floor against noisy small-sample
# quartiles. library/11-workout-analytics.md ("SWOLF as a stroke-efficiency
# proxy").

SWOLF_OUTLIER_DURATION_X = 3.0
# Coach judgment: an "active" length whose duration exceeds this multiple of
# the median active-length duration is a device auto-length-detection miss
# (e.g. a 1136s length among ~30s lengths in a real pool export), not a swum
# length -- excluded from the SWOLF trend. library/11-workout-analytics.md
# ("SWOLF as a stroke-efficiency proxy").

STATIONARY_SPEED_MPS = 0.5
# Coach judgment: a speed-series sample below this is treated as "not
# moving" for the stationary-pause detector below. library/11-workout-
# analytics.md ("Stationary-speed pause detection").

STATIONARY_MIN_S = 30.0
# Coach judgment: a sub-STATIONARY_SPEED_MPS span must last at least this
# long to count as a real stop, not slow/technical-terrain riding.
# library/11-workout-analytics.md ("Stationary-speed pause detection").

POWER_ROLLING_WINDOW_S = 30.0
# `[EVIDENCE: cycling]` Normalized Power (NP)'s standard 4-step algorithm:
# (1) a rolling 30-second average of power across the ride, (2) each value
# raised to the 4th power, (3) the mean of those values taken, (4) the 4th
# root taken. Per `Allen H., Coggan A. (2010)`, *Training and Racing with a
# Power Meter* (2nd ed.), VeloPress -- verified and already cited in this
# repo at `library/23-cycling-training.md`'s "Training Stress Score,
# Normalized Power, Intensity Factor" section (Confidence: high -- same
# citation family this project already relies on for `load.py`'s
# `SWIM_TSS_INTENSITY_EXPONENT` and `library/28-bike-ftp-test-protocols.md`'s
# FTP-test 0.95-of-average convention), not re-derived here. **Test:** if a
# computed NP for a real ride diverges materially from what TrainingPeaks
# or intervals.icu computes for the same file, re-derive this rolling-
# window implementation step by step before trusting either number.
#
# Edge of ride: the standard algorithm's first rolling value is at 30 s, so
# only full 30 s windows are averaged (a partial window lets a 900 W start
# burst count as a 1-sample "average"; on a real race that overstated race NP
# by ~12%, first-5-min NP by ~57%). Gaps: the series is resampled to 1 Hz
# with dropouts as 0 W and timer pauses removed (Coach judgment, matching
# `power_curve` and intervals.icu; library/26).


# --- cardiac drift ----------------------------------------------------------------


def _series_halves_hr_per_speed(
    series: dict, pauses: list[WorkoutPause] | None
) -> tuple[float, float] | None:
    """Mean HR / mean speed for each half of the series' moving time,
    excluding samples that fall inside a pause span. Returns None if there's
    no usable HR or speed data."""
    t_s = series.get("t_s")
    hr = series.get("hr")
    speed = series.get("speed_mps")
    if not t_s or not hr or not speed:
        return None

    pauses = pauses or []

    def in_pause(t: float) -> bool:
        return any(p.start_offset_s <= t < p.start_offset_s + p.duration_s for p in pauses)

    samples = [
        (t, h, s)
        for t, h, s in zip(t_s, hr, speed)
        if h is not None and s is not None and s > 0 and not in_pause(t)
    ]
    if len(samples) < 4:
        return None

    mid_t = (samples[0][0] + samples[-1][0]) / 2
    first_half = [(h, s) for t, h, s in samples if t < mid_t]
    second_half = [(h, s) for t, h, s in samples if t >= mid_t]
    if not first_half or not second_half:
        return None

    def hr_per_speed(pairs: list[tuple[float, float]]) -> float:
        mean_hr = statistics.mean(h for h, _ in pairs)
        mean_speed = statistics.mean(s for _, s in pairs)
        return mean_hr / mean_speed

    return hr_per_speed(first_half), hr_per_speed(second_half)


def _series_halves_hr_per_power(
    series: dict, pauses: list[WorkoutPause] | None
) -> tuple[float, float] | None:
    """Mean HR / mean power for each half of the working samples (HR present,
    power above `interval_analysis.COASTING_FLOOR_W`, pause spans excluded).
    The cycling form of the same Pa:HR metric (power:HR). Returns None if
    there is no usable power or HR data. See library/11-workout-analytics.md."""
    from swim_coach.interval_analysis import COASTING_FLOOR_W

    t_s = series.get("t_s")
    hr = series.get("hr")
    power = series.get("power_w")
    if not t_s or not hr or not power:
        return None

    pauses = pauses or []

    def in_pause(t: float) -> bool:
        return any(p.start_offset_s <= t < p.start_offset_s + p.duration_s for p in pauses)

    samples = [
        (t, h, w)
        for t, h, w in zip(t_s, hr, power)
        if h is not None and w is not None and w > COASTING_FLOOR_W and not in_pause(t)
    ]
    if len(samples) < 4:
        return None

    mid_t = (samples[0][0] + samples[-1][0]) / 2
    first_half = [(h, w) for t, h, w in samples if t < mid_t]
    second_half = [(h, w) for t, h, w in samples if t >= mid_t]
    if not first_half or not second_half:
        return None

    def hr_per_power(pairs: list[tuple[float, float]]) -> float:
        return statistics.mean(h for h, _ in pairs) / statistics.mean(w for _, w in pairs)

    return hr_per_power(first_half), hr_per_power(second_half)


def _lap_pace_s_per_100m(lap: WorkoutLap) -> float | None:
    """`avg_pace_s_per_100m` when set, else derived from duration_s/distance_m."""
    if lap.avg_pace_s_per_100m is not None:
        return lap.avg_pace_s_per_100m
    if lap.distance_m:
        return lap.duration_s / (lap.distance_m / 100)
    return None


def _laps_halves_hr_per_pace(laps: list[WorkoutLap]) -> tuple[float, float] | None:
    """Mean HR / mean pace(s/100m) for each half of a lap list, only using
    laps that carry both avg_hr and a derivable pace. Returns None if fewer
    than 2 usable laps."""
    usable = [
        (lap.avg_hr, _lap_pace_s_per_100m(lap))
        for lap in laps
        if lap.avg_hr is not None and _lap_pace_s_per_100m(lap) is not None
    ]
    if len(usable) < 2:
        return None
    mid = len(usable) // 2
    first_half, second_half = usable[:mid] or usable[:1], usable[mid:]
    if not first_half or not second_half:
        return None

    def hr_per_pace(subset: list[tuple[int, float]]) -> float:
        mean_hr = statistics.mean(hr for hr, _ in subset)
        mean_pace = statistics.mean(pace for _, pace in subset)
        # Slower pace (higher s/100m) = lower speed, so use pace directly as
        # the "effort cost" denominator's inverse: HR * pace (not HR / pace)
        # keeps the ratio rising when HR rises OR pace gets slower (both bad).
        return mean_hr * mean_pace

    return hr_per_pace(first_half), hr_per_pace(second_half)


def cardiac_drift(
    series: dict | None,
    *,
    laps: list[WorkoutLap],
    pauses: list[WorkoutPause] | None = None,
) -> float | None:
    """Pa:HR aerobic decoupling between the first and second half of moving
    time. Positive = HR cost per unit output rose. With a usable power
    channel (bike) the series metric is HR-per-POWER (power:HR, the cycling
    form of Pa:HR -- speed is wind/terrain-dominated on a ride); otherwise
    HR-per-speed (swims/runs, and rides with no power). Pause spans are
    excluded either way. Falls back to falls back to per-lap avg_hr + avg_pace when at least 2 laps
    carry both. Returns None when no HR data exists at all.

    See library/11-workout-analytics.md ("Cardiac drift / aerobic
    decoupling") -- CARDIAC_DRIFT_FLAG_PCT is the suggested flag threshold,
    not applied inside this function.
    """
    if series:
        halves = _series_halves_hr_per_power(series, pauses)
        if halves is None:
            halves = _series_halves_hr_per_speed(series, pauses)
        if halves is not None:
            first, second = halves
            if first == 0:
                return None
            return (second / first - 1) * 100

    halves = _laps_halves_hr_per_pace(laps)
    if halves is None:
        return None
    first, second = halves
    if first == 0:
        return None
    return (second / first - 1) * 100


# --- stationary-speed pause detection ------------------------------------------------


def stationary_pauses(series: dict) -> list[WorkoutPause]:
    """Real stops a device with auto-pause off never records as a timer
    event or a `record`-frame timestamp gap (see library/11-workout-
    analytics.md, "Stationary-speed pause detection"): every sustained span
    where `speed_mps` stays below `STATIONARY_SPEED_MPS` for at least
    `STATIONARY_MIN_S` becomes a `WorkoutPause(source="stationary")`.

    Boundary conventions (both deliberate, not incidental):
    - A sample is "stationary" only when it is *strictly* below the
      threshold -- a sample sitting exactly at 0.5 m/s still counts as
      moving.
    - A span qualifies once its duration is `>= STATIONARY_MIN_S` -- a span
      lasting exactly 30.0s counts (mirrors the brief's own framing,
      "sustained >= 30s"; `GAP_THRESHOLD_S`'s check next door is a strict
      `>`, but that's a different kind of measurement -- a single gap
      between two samples, not a summed span -- so the two thresholds
      aren't required to share an operator).

    A `None` speed sample (a gap in the channel) ends any span in progress
    rather than being assumed stationary -- there's no signal to confirm it
    either way, and assuming the wrong direction either silently drops a
    real stop or silently invents one.

    Returns `[]` if the series carries no `speed_mps` channel at all (e.g.
    a pool swim with no GPS/speed record data). Deliberately does not know
    about, or drop, spans that duplicate a timer/gap/idle_length pause --
    that dedup happens one layer up in `parse_files._merge_pauses`, which
    treats `"stationary"` as the lowest-precedence source (see its
    docstring). Also deliberately does not know which *sport* it's being
    run against -- `parse_files.parse_fit` only calls this for sports
    calibrated against real data (cycling and xc skiing; see the pool/kayak reconciliation
    note in library/11-workout-analytics.md), keeping this function itself
    a plain, reusable scan over any speed series.
    """
    t_s = series.get("t_s")
    speed = series.get("speed_mps")
    if not t_s or not speed:
        return []

    pauses: list[WorkoutPause] = []
    span_start: float | None = None
    for t, s in zip(t_s, speed):
        is_stationary = s is not None and s < STATIONARY_SPEED_MPS
        if is_stationary and span_start is None:
            span_start = t
        elif not is_stationary and span_start is not None:
            _append_stationary_span(pauses, span_start, t)
            span_start = None
    if span_start is not None:
        _append_stationary_span(pauses, span_start, t_s[-1])
    return pauses


def _append_stationary_span(pauses: list[WorkoutPause], start: float, end: float) -> None:
    duration_s = end - start
    if duration_s >= STATIONARY_MIN_S:
        pauses.append(WorkoutPause(start_offset_s=start, duration_s=duration_s, source="stationary"))


# --- power (Build I: Normalized Power) -----------------------------------------------


def average_power_w(series: dict | None) -> float | None:
    """Plain mean of the `power_w` series channel, ignoring `None` samples
    (sensor dropouts). `None` when `series` is absent, carries no
    `power_w` channel at all, or every sample in it is `None` -- never a
    fabricated 0. `power_w` is only ever emitted by `parse_files.
    _build_series` for a cycling `.fit` (see its `extended=` gate), so this
    is effectively bike-only in practice without needing its own sport
    check here -- same "trust the data, not a sport label" shape as
    `cardiac_drift`/`split_analysis` above."""
    if not series:
        return None
    power = series.get("power_w")
    if not power:
        return None
    values = [p for p in power if p is not None]
    if not values:
        return None
    return statistics.fmean(values)


def _full_window_means(watts_1hz: list[float], window: int) -> list[float]:
    """Mean of each FULL `window`-sample trailing window of a 1 Hz series (the
    first value is at index `window - 1`); no partial windows."""
    cum = [0.0]
    for w in watts_1hz:
        cum.append(cum[-1] + w)
    return [(cum[i + window] - cum[i]) / window for i in range(len(watts_1hz) - window + 1)]


def normalized_power_w(series: dict | None) -> float | None:
    """Normalized Power (watts) -- see `POWER_ROLLING_WINDOW_S` for the citation
    and the 4-step algorithm. The ONE NP implementation: every caller (whole
    ride, race, phases, laps, reps) goes through here.

    The series is first resampled onto the 1 Hz riding timeline
    (`power_curve._riding_timeline`: null/short-gap samples are 0 W, timer
    pauses longer than `PAUSE_GAP_S` removed) so the rolling window is
    time-based, never a count of records. Only FULL 30 s windows enter the
    mean, as in the standard algorithm (the first rolling value is at 30 s);
    a shorter window at the start would let a race-start burst dominate the
    4th-power mean. `None` when `series` is absent, has no usable `power_w`,
    or covers less than one full window (`POWER_ROLLING_WINDOW_S`)."""
    if not series:
        return None
    power = series.get("power_w")
    t_s = series.get("t_s")
    if not power or not t_s or all(p is None for p in power):
        return None
    watts, _clock = _riding_timeline(t_s, power)
    window = int(POWER_ROLLING_WINDOW_S)
    if len(watts) < window:
        return None
    rolling = _full_window_means(watts, window)
    return statistics.fmean(v**4 for v in rolling) ** 0.25


# --- splits -------------------------------------------------------------------------


def split_analysis(
    laps: list[WorkoutLap],
) -> tuple[Literal["negative", "even", "positive"] | None, float | None, float | None]:
    """Distance-weighted first-half/second-half pace (s/100m) and a
    negative/even/positive label, from a list of laps in chronological
    order. Restates `Saavedra J.M., Einarsson, et al. (2018)`'s open-water
    negative-split finding operationally (library/11-workout-analytics.md);
    the +/-SPLIT_EVEN_BAND_PCT even-split band itself is coach judgment, not
    from that paper.

    Returns (None, None, None) if fewer than 2 laps carry distance_m.
    """
    usable = [lap for lap in laps if lap.distance_m]
    if len(usable) < 2:
        return None, None, None

    total_distance = sum(lap.distance_m for lap in usable)
    half_distance = total_distance / 2

    first_distance = 0.0
    first_time = 0.0
    second_distance = 0.0
    second_time = 0.0
    for lap in usable:
        if first_distance < half_distance:
            first_distance += lap.distance_m
            first_time += lap.duration_s
        else:
            second_distance += lap.distance_m
            second_time += lap.duration_s

    if first_distance == 0 or second_distance == 0:
        return None, None, None

    first_pace = first_time / (first_distance / 100)
    second_pace = second_time / (second_distance / 100)

    diff_pct = (second_pace - first_pace) / first_pace * 100
    if abs(diff_pct) <= SPLIT_EVEN_BAND_PCT:
        label: Literal["negative", "even", "positive"] = "even"
    elif diff_pct < 0:
        label = "negative"  # second half faster
    else:
        label = "positive"  # second half slower

    return label, first_pace, second_pace


# --- pauses ---------------------------------------------------------------------------


def pause_summary(
    pauses: list[WorkoutPause], *, elapsed_min: float | None, moving_min: float | None
) -> dict:
    """Totals/count for a pause list, plus the elapsed/moving minutes passed
    through unchanged (convenience for building WorkoutAnalytics)."""
    pause_total_min = sum(p.duration_s for p in pauses) / 60.0
    return {
        "pause_count": len(pauses),
        "pause_total_min": pause_total_min,
        "elapsed_min": elapsed_min,
        "moving_min": moving_min,
    }


def merged_pause_s(pauses: list[WorkoutPause]) -> float:
    """Total seconds covered by the pauses, overlapping spans (a timer stop that is also an idle
    length or a stationary stretch) counted once."""
    total = 0.0
    end = None
    for p in sorted(pauses, key=lambda p: p.start_offset_s):
        start, stop = p.start_offset_s, p.start_offset_s + p.duration_s
        if end is None or start > end:
            total += stop - start
            end = stop
        elif stop > end:
            total += stop - end
            end = stop
    return total


def true_moving_min(
    *,
    elapsed_min: float | None,
    duration_min: float,
    lengths: list[WorkoutLength],
    pauses: list[WorkoutPause],
) -> float:
    """Minutes actually moving: the sum of active pool-length durations when lengths exist, else
    elapsed minus merged pauses. `duration_min` is the device TIMER time, which still runs through
    rests the timer was not stopped for, so it is only the fallback when elapsed is unknown."""
    if lengths:
        return sum(length.duration_s for length in lengths) / 60.0
    if elapsed_min is None:
        return duration_min
    return max(0.0, elapsed_min - merged_pause_s(pauses) / 60.0)


def projected_stop_time_min(feed_every_min: float, feed_len_min: float, total_hours: float) -> float:
    """Total minutes of planned feed stops over `total_hours`, feeding every
    `feed_every_min` minutes for `feed_len_min` minutes each time.

    E.g. projected_stop_time_min(30, 2, 10) == 40.0 (2 min every 30 min over
    10h = 20 feeds x 2 min).
    """
    if feed_every_min <= 0 or total_hours <= 0:
        return 0.0
    total_min = total_hours * 60
    num_feeds = total_min / feed_every_min
    return num_feeds * feed_len_min


# --- SWOLF trend ------------------------------------------------------------------------


def swolf_trend(lengths: list[WorkoutLength]) -> tuple[float, float, float] | None:
    """Mean SWOLF of the first vs. last quartile of active lengths (in
    logged order) plus the percent degradation from first to last quartile.
    Active lengths whose duration exceeds SWOLF_OUTLIER_DURATION_X times the
    median duration are excluded first (device auto-length-detection misses).
    Returns None if fewer than SWOLF_MIN_LENGTHS lengths remain
    (library/11-workout-analytics.md's SWOLF_MIN_LENGTHS floor).
    """
    with_swolf = [length for length in lengths if length.swolf is not None]
    if len(with_swolf) >= 2:
        median_duration = statistics.median(length.duration_s for length in with_swolf)
        with_swolf = [
            length
            for length in with_swolf
            if length.duration_s <= median_duration * SWOLF_OUTLIER_DURATION_X
        ]
    usable = [length.swolf for length in with_swolf]
    if len(usable) < SWOLF_MIN_LENGTHS:
        return None

    quartile = max(1, len(usable) // 4)
    first_quartile = usable[:quartile]
    last_quartile = usable[-quartile:]

    first_mean = statistics.mean(first_quartile)
    last_mean = statistics.mean(last_quartile)
    degradation_pct = (last_mean / first_mean - 1) * 100 if first_mean else 0.0

    return first_mean, last_mean, degradation_pct


# --- orchestrator -----------------------------------------------------------------------


def compute_analytics(
    *,
    laps: list[WorkoutLap],
    lengths: list[WorkoutLength],
    pauses: list[WorkoutPause],
    series: dict | None,
    elapsed_min: float | None,
    moving_min: float | None,
    sport: str | None = None,
    interval_target_w: float | None = None,
    prescribed_structure=None,
    home_elevation_m: float | None = None,
    ftp_watts: float | None = None,
    planned_zone: str | None = None,
    lthr_bpm: float | None = None,
    race: bool = False,
    race_start_s: float | None = None,
    session_text: str | None = None,
    with_intervals: bool = True,
):
    """Build a swim_coach.models.WorkoutAnalytics from parsed workout parts.

    Internal numeric-args helper: the public path is `Workout.analyze(ctx)`
    (`swim_coach.analysis`), which owns the kind/threshold decisions and calls this.
    `with_intervals=False` skips the interval/verdict layer (base numbers only).

    Imports WorkoutAnalytics lazily (function-local) to avoid a circular
    import at module load time (models.py does not import analytics.py, but
    keeping the import local here keeps the dependency direction obvious:
    analytics depends on models, not the reverse).

    `sport`/`interval_target_w`/`prescribed_structure`/`home_elevation_m`
    (all optional, all additive -- every existing call site works
    unchanged) drive the deterministic interval analyzer
    (`swim_coach.interval_analysis`): for a `sport == "bike"` ride with a
    usable power/HR series it fills in `WorkoutAnalytics.intervals`; every
    other sport leaves it `None`. `interval_target_w` is a caller-supplied
    per-interval power target (the coach passing "2x12 at 91% of 263W" for
    a file that carried no structure); `prescribed_structure` is a
    `models.WorkoutStructure` when one is recoverable for the session, and
    its per-rep `power_w` targets win over `interval_target_w`.
    `ftp_watts` (the athlete's `Athlete.ftp_watts`) resolves a zone-based
    prescription (`Z5`) to watts for the prescription-aware rep analysis.
    `planned_zone` is the matched planned session's intensity zone (e.g.
    "Z2"), forwarded to the analyzer's all-interval guard.
    `lthr_bpm`, `race` and `session_text` (the matched session's purpose + structure text)
    are forwarded to the analyzer too: %LTHR for technical-course reps, the race-start
    read, and plan wording that names technical terrain (all optional).
    `home_elevation_m` is the athlete's own `Athlete.home_elevation_m`,
    when the caller has it -- anchors `interval_analysis`'s altitude-context
    signal to the athlete's real home elevation (see
    `library/30-altitude-power-adjustment.md`); `None` (every call site
    that hasn't been updated to pass it, and every athlete who hasn't set
    it) falls back to that analyzer's own session-relative heuristic.

    `WorkoutAnalytics.avg_power_w`/`normalized_power_w` (Build I) are
    filled in from `series["power_w"]` whenever that channel is present --
    see `average_power_w`/`normalized_power_w` above -- and stay `None`
    otherwise (every swim/kayak/strength workout, or a bike ride with no
    power meter).
    """
    from swim_coach import interval_analysis
    from swim_coach.models import WorkoutAnalytics

    drift = cardiac_drift(series, laps=laps, pauses=pauses)
    pauses_summary = pause_summary(pauses, elapsed_min=elapsed_min, moving_min=moving_min)
    if sport is None or sport.startswith("swim"):
        split_label, first_pace, second_pace = split_analysis(laps)
        swolf = swolf_trend(lengths)
    else:
        # Pace-per-100m splits and SWOLF are swim concepts; on a ride/run they
        # were nonsense numbers derived from speed (2026-09-29 bike showed a
        # "first_half_pace_s_per_100m" of 11 s).
        split_label, first_pace, second_pace, swolf = None, None, None, None
    intervals = None if not with_intervals else interval_analysis.analyze(
        series,
        sport=sport,
        target_w=interval_target_w,
        structure=prescribed_structure,
        home_elevation_m=home_elevation_m,
        laps=laps,
        ftp_watts=ftp_watts,
        planned_zone=planned_zone,
        lthr_bpm=lthr_bpm,
        race=race,
        race_start_s=race_start_s,
        session_text=session_text,
    )
    avg_power = average_power_w(series)
    norm_power = normalized_power_w(series)
    curve = power_curve(series)

    return WorkoutAnalytics(
        cardiac_drift_pct=drift,
        split_label=split_label,
        first_half_pace_s_per_100m=first_pace,
        second_half_pace_s_per_100m=second_pace,
        elapsed_min=elapsed_min,
        moving_min=moving_min,
        pause_total_min=pauses_summary["pause_total_min"],
        pause_count=pauses_summary["pause_count"],
        swolf_first_quarter=swolf[0] if swolf else None,
        swolf_last_quarter=swolf[1] if swolf else None,
        swolf_degradation_pct=swolf[2] if swolf else None,
        intervals=intervals,
        avg_power_w=avg_power,
        normalized_power_w=norm_power,
        power_curve=curve,
    )
