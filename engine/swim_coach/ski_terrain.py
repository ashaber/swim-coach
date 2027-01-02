"""Cross-country ski terrain and efficiency: climb / flat / descent splits from the altitude profile.

Pure functions over the stored series (`t_s`, `dist_m`, `altitude_m`, `hr`) and the workout's
pauses. Terrain is read from a centred grade on a uniform distance grid, not from the series'
`grade` channel (a short forward window, too noisy for 3-4 s ski samples in 0.2 m altitude steps).
Paused time counts in no time, speed or heart-rate figure; distance covered while paused (GPS
drift) stays in the distance totals so they add up to the file's. Constants:
`library/11-workout-analytics.md` ("Ski terrain and efficiency").
"""

from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass
from typing import Sequence

from swim_coach.analytics import GAP_THRESHOLD_S
from swim_coach.models import SkiClimb, SkiTerrainAnalytics, SkiTerrainSplit, WorkoutPause

# Coach judgment, all of them: library/11-workout-analytics.md ("Ski terrain and efficiency").
GRADE_WINDOW_M = 100.0  # centred window the grade is measured over
CLIMB_GRADE = 0.02  # at or above: climb
DESCENT_GRADE = -0.02  # at or below: descent; between the two: flat
MIN_SEGMENT_M = 50.0  # a shorter stretch of one terrain joins its neighbour
MIN_HALF_S = 180.0  # a terrain needs this much moving time in each half for a half-to-half read
MAX_CLIMBS = 5
ASCENT_HYSTERESIS_M = 1.0  # altitude must move this far before it counts as ascent or descent
MIN_ALTITUDE_COVERAGE = 0.9  # share of the distance altitude must cover (gaps over GRADE_WINDOW_M do not count)

GRID_STEP_M = 10.0  # resolution of the distance grid (numerical, not a coaching threshold)

TERRAINS = ("climb", "flat", "descent")

NOTE_HR_LAG = "Heart rate lags terrain by tens of seconds, so short climbs and descents borrow from what came before."
NOTE_CARRY_OVER = "Flat speed includes speed carried over from descents."
NOTE_SNOW = "Snow and wax change glide: compare the same venue in similar conditions."


@dataclass(frozen=True)
class _Step:
    """The stretch between two consecutive samples."""

    t0: float
    moving_s: float
    d0: float
    d1: float
    hr: float | None


@dataclass
class _Totals:
    duration_s: float = 0.0
    distance_m: float = 0.0
    moving_distance_m: float = 0.0
    hr_s: float = 0.0  # seconds that carry a heart rate
    beats_x60: float = 0.0  # sum of hr * seconds
    hr_distance_m: float = 0.0  # moving distance over those seconds

    def add(self, step: _Step, share: float, distance_share: float) -> None:
        seconds = step.moving_s * share
        distance = (step.d1 - step.d0) * distance_share
        self.duration_s += seconds
        self.distance_m += distance
        if step.moving_s <= 0:
            return
        self.moving_distance_m += distance
        if step.hr is not None:
            self.hr_s += seconds
            self.beats_x60 += step.hr * seconds
            self.hr_distance_m += distance

    @property
    def speed_mps(self) -> float | None:
        return round(self.moving_distance_m / self.duration_s, 2) if self.duration_s > 0 else None

    @property
    def avg_hr(self) -> float | None:
        return round(self.beats_x60 / self.hr_s, 1) if self.hr_s > 0 else None

    @property
    def m_per_beat(self) -> float | None:
        return round(self.hr_distance_m / (self.beats_x60 / 60.0), 3) if self.beats_x60 > 0 else None


@dataclass(frozen=True)
class _Segment:
    start_m: float
    end_m: float
    terrain: str

    @property
    def length_m(self) -> float:
        return self.end_m - self.start_m


def _finite(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) and math.isfinite(value) else None


def _channel(series: dict, name: str, n: int) -> list:
    values = series.get(name) or []
    return [_finite(values[i]) if i < len(values) else None for i in range(n)]


def _paused_s(t0: float, t1: float, spans: Sequence[tuple[float, float]]) -> float:
    return sum(max(0.0, min(t1, stop) - max(t0, start)) for start, stop in spans)


def _merged_spans(pauses: Sequence[WorkoutPause]) -> list[tuple[float, float]]:
    spans: list[tuple[float, float]] = []
    for start, stop in sorted((p.start_offset_s, p.start_offset_s + p.duration_s) for p in pauses):
        if spans and start <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], stop))
        else:
            spans.append((start, stop))
    return spans


def _samples(series: dict) -> list[tuple[float, float, float | None, float | None]]:
    """(t, distance, altitude, hr) for the samples with a time and a distance, in time order,
    distance never going backwards."""
    times = series.get("t_s") or []
    n = len(times)
    out: list[tuple[float, float, float | None, float | None]] = []
    for t, d, a, h in zip(
        (_finite(t) for t in times),
        _channel(series, "dist_m", n),
        _channel(series, "altitude_m", n),
        _channel(series, "hr", n),
    ):
        if t is None or d is None or (out and t <= out[-1][0]):
            continue
        out.append((t, max(d, out[-1][1]) if out else d, a, h if h is not None and h > 0 else None))
    return out


def _steps(samples: list, spans: Sequence[tuple[float, float]]) -> list[_Step]:
    steps = []
    for (t0, d0, _, h0), (t1, d1, _, h1) in zip(samples, samples[1:]):
        moving = (t1 - t0) - _paused_s(t0, t1, spans)
        # An unflagged recording gap is a pause too (`analytics.GAP_THRESHOLD_S`).
        if moving > GAP_THRESHOLD_S:
            moving = 0.0
        rates = [h for h in (h0, h1) if h is not None]
        steps.append(_Step(t0, max(moving, 0.0), d0, d1, sum(rates) / len(rates) if rates else None))
    return steps


def _profile(samples: list, spans: Sequence[tuple[float, float]]) -> tuple[list[float], list[float]]:
    """Altitude against distance, from moving samples only (a barometer wanders while standing)."""
    dist: list[float] = []
    alt: list[float] = []
    for t, d, a, _ in samples:
        if a is None or any(start <= t < stop for start, stop in spans) or (dist and d <= dist[-1]):
            continue
        dist.append(d)
        alt.append(a)
    return dist, alt


def _altitude_covered_m(samples: list) -> float:
    """Distance between consecutive altitude samples, leaving out stretches too long to read a grade across."""
    dist = [d for _, d, a, _ in samples if a is not None]
    return sum(b - a for a, b in zip(dist, dist[1:]) if b - a <= GRADE_WINDOW_M)


def _altitude_at(d: float, dist: list[float], alt: list[float]) -> float:
    i = bisect_left(dist, d)
    if i <= 0:
        return alt[0]
    if i >= len(dist):
        return alt[-1]
    w = (d - dist[i - 1]) / (dist[i] - dist[i - 1])
    return alt[i - 1] + w * (alt[i] - alt[i - 1])


def _classify(grade: float) -> str:
    if grade >= CLIMB_GRADE - 1e-9:
        return "climb"
    return "descent" if grade <= DESCENT_GRADE + 1e-9 else "flat"


def _coalesce(segments: list[_Segment]) -> list[_Segment]:
    out: list[_Segment] = []
    for seg in segments:
        if out and out[-1].terrain == seg.terrain:
            out[-1] = _Segment(out[-1].start_m, seg.end_m, seg.terrain)
        else:
            out.append(seg)
    return out


def _segments(start_m: float, end_m: float, dist: list[float], alt: list[float]) -> list[_Segment]:
    cells = []
    x = start_m
    while x < end_m:
        stop = min(x + GRID_STEP_M, end_m)
        mid = (x + stop) / 2
        lo, hi = max(start_m, mid - GRADE_WINDOW_M / 2), min(end_m, mid + GRADE_WINDOW_M / 2)
        grade = (_altitude_at(hi, dist, alt) - _altitude_at(lo, dist, alt)) / (hi - lo)
        cells.append(_Segment(x, stop, _classify(grade)))
        x = stop
    segments = _coalesce(cells)
    while len(segments) > 1:
        i = min(range(len(segments)), key=lambda k: segments[k].length_m)
        if segments[i].length_m >= MIN_SEGMENT_M:
            break
        neighbours = [segments[k] for k in (i - 1, i + 1) if 0 <= k < len(segments)]
        terrain = max(neighbours, key=lambda s: s.length_m).terrain
        segments[i] = _Segment(segments[i].start_m, segments[i].end_m, terrain)
        segments = _coalesce(segments)
    return segments


def _shares(step: _Step, segments: list[_Segment], ends: list[float]):
    """(segment index, share of the step) for every segment the step's distance crosses."""
    first = min(bisect_left(ends, step.d0), len(segments) - 1)
    if step.d1 <= step.d0:
        yield first, 1.0
        return
    for i in range(first, len(segments)):
        overlap = min(step.d1, segments[i].end_m) - max(step.d0, segments[i].start_m)
        if overlap > 0:
            yield i, overlap / (step.d1 - step.d0)
        if segments[i].end_m >= step.d1:
            return


def _ascent_descent(dist: list[float], alt: list[float], segments: list[_Segment]) -> tuple[list[float], list[float]]:
    """Per-segment ascent and descent, counting a change once it passes `ASCENT_HYSTERESIS_M`."""
    ends = [s.end_m for s in segments]
    up, down = [0.0] * len(segments), [0.0] * len(segments)
    ref = alt[0]
    for d, a in zip(dist, alt):
        change = a - ref
        if abs(change) >= ASCENT_HYSTERESIS_M - 1e-9:
            i = min(bisect_left(ends, d), len(segments) - 1)
            (up if change > 0 else down)[i] += abs(change)
            ref = a
    return up, down


def build_ski_terrain(series: dict | None, pauses: Sequence[WorkoutPause]) -> SkiTerrainAnalytics | None:
    """The terrain block, or None without altitude or with too little moving data."""
    if not series:
        return None
    samples = _samples(series)
    if len(samples) < 2:
        return None
    spans = _merged_spans(pauses)
    dist, alt = _profile(samples, spans)
    start_m, end_m = samples[0][1], samples[-1][1]
    total_m = end_m - start_m
    if total_m < GRADE_WINDOW_M or len(dist) < 2 or _altitude_covered_m(samples) < MIN_ALTITUDE_COVERAGE * total_m:
        return None
    steps = _steps(samples, spans)
    moving_s = sum(s.moving_s for s in steps)
    if moving_s <= 0:
        return None

    segments = _segments(start_m, end_m, dist, alt)
    ends = [s.end_m for s in segments]
    by_terrain = {t: _Totals() for t in TERRAINS}
    halves = {t: (_Totals(), _Totals()) for t in TERRAINS}
    by_segment = [_Totals() for _ in segments]
    started: list[float | None] = [None] * len(segments)
    elapsed = 0.0
    for step in steps:
        half = 0 if elapsed + step.moving_s / 2 < moving_s / 2 else 1
        elapsed += step.moving_s
        for i, share in _shares(step, segments, ends):
            terrain = segments[i].terrain
            for totals in (by_terrain[terrain], halves[terrain][half], by_segment[i]):
                totals.add(step, share, share)
            if started[i] is None and step.moving_s > 0:
                started[i] = step.t0

    up, down = _ascent_descent(dist, alt, segments)

    def net_gain(seg: _Segment) -> float:
        return _altitude_at(seg.end_m, dist, alt) - _altitude_at(seg.start_m, dist, alt)

    splits = []
    for terrain in TERRAINS:
        totals = by_terrain[terrain]
        mine = [i for i, s in enumerate(segments) if s.terrain == terrain]
        split = SkiTerrainSplit(
            terrain=terrain,
            duration_s=round(totals.duration_s, 1),
            distance_m=round(totals.distance_m, 1),
            avg_speed_mps=totals.speed_mps,
            avg_hr=totals.avg_hr,
            ascent_m=round(sum(up[i] for i in mine), 1),
            descent_m=round(sum(down[i] for i in mine), 1),
        )
        if terrain != "descent":
            split.m_per_beat = totals.m_per_beat
            first, second = halves[terrain]
            if first.duration_s >= MIN_HALF_S and second.duration_s >= MIN_HALF_S:
                split.first_half_m_per_beat, split.second_half_m_per_beat = first.m_per_beat, second.m_per_beat
        if terrain == "climb" and totals.duration_s > 0:
            gain = sum(net_gain(segments[i]) for i in mine)
            length = sum(segments[i].length_m for i in mine)
            split.vertical_m_per_h = round(gain / totals.duration_s * 3600)
            split.mean_grade_pct = round(gain / length * 100, 1)
        splits.append(split)

    longest = sorted(
        (i for i, s in enumerate(segments) if s.terrain == "climb" and started[i] is not None),
        key=lambda i: segments[i].length_m,
        reverse=True,
    )[:MAX_CLIMBS]
    climbs = []
    for i in sorted(longest):
        seg, totals = segments[i], by_segment[i]
        gain = net_gain(seg)
        climbs.append(
            SkiClimb(
                start_offset_s=round(started[i], 1),
                duration_s=round(totals.duration_s, 1),
                distance_m=round(seg.length_m, 1),
                gain_m=round(gain, 1),
                mean_grade_pct=round(gain / seg.length_m * 100, 1),
                avg_speed_mps=totals.speed_mps,
                avg_hr=totals.avg_hr,
                vertical_m_per_h=round(gain / totals.duration_s * 3600) if totals.duration_s > 0 else None,
            )
        )

    has_hr = any(t.avg_hr is not None for t in by_terrain.values())
    return SkiTerrainAnalytics(
        duration_s=round(moving_s, 1),
        distance_m=round(total_m, 1),
        ascent_m=round(sum(up), 1),
        descent_m=round(sum(down), 1),
        terrain=splits,
        climbs=climbs,
        notes=([NOTE_HR_LAG] if has_hr else []) + [NOTE_CARRY_OVER, NOTE_SNOW],
    )
