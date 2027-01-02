"""Cross-country ski terrain and efficiency (`swim_coach.ski_terrain`, library/11-workout-analytics.md)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from swim_coach.models import WorkoutPause
from swim_coach.ski_terrain import MAX_CLIMBS, build_ski_terrain

SPEED = 4.0  # m/s in the synthetic profiles
DT = 4.0


def _series(legs: list[tuple[float, float]], *, hr: float | None = 140, speed: float = SPEED) -> dict:
    """`legs` of (length_m, grade) skied at `speed`, sampled every DT seconds."""
    total = sum(length for length, _ in legs)
    step = speed * DT
    n = int(round(total / step))

    def alt(d: float) -> float:
        a, x = 300.0, 0.0
        for length, grade in legs:
            a += grade * max(0.0, min(d - x, length))
            x += length
        return a

    out = {
        "t_s": [i * DT for i in range(n + 1)],
        "dist_m": [i * step for i in range(n + 1)],
        "altitude_m": [alt(i * step) for i in range(n + 1)],
        "speed_mps": [speed] * (n + 1),
    }
    if hr is not None:
        out["hr"] = [hr] * (n + 1)
    return out


def _by_terrain(result) -> dict:
    return {s.terrain: s for s in result.terrain}


@pytest.mark.parametrize("grade,terrain", [(0.05, "climb"), (0.0, "flat"), (-0.05, "descent")])
def test_constant_grade_is_one_terrain(grade: float, terrain: str) -> None:
    result = build_ski_terrain(_series([(2000, grade)]), [])
    splits = _by_terrain(result)
    assert [s.terrain for s in result.terrain] == ["climb", "flat", "descent"]
    assert splits[terrain].distance_m == pytest.approx(2000, abs=1)
    assert splits[terrain].duration_s == pytest.approx(500, abs=1)
    assert splits[terrain].avg_speed_mps == pytest.approx(SPEED, abs=0.01)
    assert splits[terrain].avg_hr == 140
    assert sum(s.duration_s for s in result.terrain) == pytest.approx(result.duration_s, abs=1)
    assert [s for s in result.terrain if s.terrain != terrain and (s.duration_s or s.distance_m)] == []


def test_efficiency_is_metres_per_heartbeat() -> None:
    flat = _by_terrain(build_ski_terrain(_series([(4000, 0.0)]), []))["flat"]
    assert flat.m_per_beat == pytest.approx(SPEED * 60 / 140, abs=0.002)
    assert flat.first_half_m_per_beat == flat.second_half_m_per_beat == flat.m_per_beat
    assert flat.vertical_m_per_h is None


def test_halves_need_three_minutes_in_each() -> None:
    short = _by_terrain(build_ski_terrain(_series([(1200, 0.0)]), []))["flat"]  # 300 s: 150 s a half
    assert short.m_per_beat is not None
    assert short.first_half_m_per_beat is None and short.second_half_m_per_beat is None


def test_halves_split_on_moving_time() -> None:
    series = _series([(4000, 0.0)])
    series["hr"] = [120 if t < 500 else 160 for t in series["t_s"]]
    flat = _by_terrain(build_ski_terrain(series, []))["flat"]
    assert flat.first_half_m_per_beat == pytest.approx(2.0, abs=0.02)
    assert flat.second_half_m_per_beat == pytest.approx(1.5, abs=0.02)


def test_climb_of_known_gain() -> None:
    result = build_ski_terrain(_series([(1000, 0.0), (800, 0.05), (1000, 0.0)]), [])
    assert result.ascent_m == pytest.approx(40, abs=1.5)
    assert result.descent_m == 0
    (climb,) = result.climbs
    assert climb.gain_m == pytest.approx(40, abs=2.5)
    assert climb.distance_m == pytest.approx(800, abs=60)
    assert climb.mean_grade_pct == pytest.approx(5, abs=0.4)
    assert climb.start_offset_s == pytest.approx(250, abs=12)
    assert climb.vertical_m_per_h == pytest.approx(climb.gain_m / climb.duration_s * 3600, abs=1)
    split = _by_terrain(result)["climb"]
    assert split.mean_grade_pct == pytest.approx(5, abs=0.4)
    assert split.vertical_m_per_h == pytest.approx(0.05 * SPEED * 3600, rel=0.07)


def test_climbs_are_the_longest_five_in_time_order() -> None:
    lengths = [200, 700, 300, 600, 400, 500, 150]
    legs = [leg for n in lengths for leg in ((500, 0.0), (n, 0.05))]
    climbs = build_ski_terrain(_series(legs), []).climbs
    assert len(climbs) == MAX_CLIMBS == 5
    assert [c.start_offset_s for c in climbs] == sorted(c.start_offset_s for c in climbs)
    assert [round(c.distance_m / 100) for c in climbs] == [7, 3, 6, 4, 5]


def test_a_segment_under_the_minimum_merges_into_its_neighbour(monkeypatch) -> None:
    series = _series([(1000, 0.0), (75, 0.03), (1000, 0.0)])  # about 40 m reads as climb
    result = build_ski_terrain(series, [])
    assert result.climbs == []
    assert _by_terrain(result)["flat"].distance_m == pytest.approx(2075, abs=20)
    monkeypatch.setattr("swim_coach.ski_terrain.MIN_SEGMENT_M", 10.0)
    assert len(build_ski_terrain(series, []).climbs) == 1  # it was the merge that removed it


def test_a_real_flat_between_two_climbs_is_not_swallowed() -> None:
    result = build_ski_terrain(_series([(600, 0.05), (150, 0.0), (600, 0.05)]), [])
    assert len(result.climbs) == 2


def test_a_stop_inside_a_climb_counts_in_no_time_speed_or_hr_figure() -> None:
    series = _series([(2000, 0.05)])
    at = 60  # sample index: stand 120 s here, watch still recording, GPS drifting 6 m, HR recovering
    for i in range(30):
        series["t_s"].insert(at + 1 + i, series["t_s"][at] + (i + 1) * DT)
        series["dist_m"].insert(at + 1 + i, series["dist_m"][at] + (i + 1) * 0.2)
        series["altitude_m"].insert(at + 1 + i, series["altitude_m"][at] + (0.4 if i % 2 else -0.4))
        series["speed_mps"].insert(at + 1 + i, 0.05)
        series["hr"].insert(at + 1 + i, 90 if i < 29 else 140)  # the last one is moving again
    for i in range(at + 31, len(series["t_s"])):
        series["t_s"][i] += 120
        series["dist_m"][i] += 6
    stop = WorkoutPause(start_offset_s=series["t_s"][at], duration_s=120, source="stationary")
    climb = _by_terrain(build_ski_terrain(series, [stop]))["climb"]
    assert climb.duration_s == pytest.approx(500, abs=1)
    assert climb.avg_hr == 140
    assert climb.avg_speed_mps == pytest.approx(SPEED, abs=0.01)
    assert climb.distance_m == pytest.approx(2006, abs=1)  # drift stays in the total


def test_without_hr_the_heart_based_figures_are_absent() -> None:
    result = build_ski_terrain(_series([(2000, 0.0), (800, 0.05)], hr=None), [])
    assert all(s.avg_hr is None and s.m_per_beat is None and s.first_half_m_per_beat is None for s in result.terrain)
    assert result.climbs[0].avg_hr is None
    assert not any("heart" in n.lower() for n in result.notes)


@pytest.mark.parametrize("change", [
    lambda s: s.pop("altitude_m"),
    lambda s: s.pop("dist_m"),
    lambda s: s.pop("t_s"),
    lambda s: s.update(altitude_m=[None] * len(s["t_s"])),
    lambda s: s.update(altitude_m=s["altitude_m"][:20] + [None] * (len(s["t_s"]) - 20)),
    lambda s: s.update(altitude_m=[a if i < 13 or i > 112 else None for i, a in enumerate(s["altitude_m"])]),
    lambda s: s.update(dist_m=[0.0] * len(s["t_s"])),
    lambda s: s.update({k: v[:5] for k, v in s.items()}),
])
def test_no_result_without_altitude_or_enough_data(change) -> None:
    series = _series([(2000, 0.0)])
    change(series)
    assert build_ski_terrain(series, []) is None


def test_no_series_is_no_result() -> None:
    assert build_ski_terrain(None, []) is None
    assert build_ski_terrain({}, []) is None


def test_a_fully_stopped_recording_is_no_result() -> None:
    stop = WorkoutPause(start_offset_s=0, duration_s=10_000, source="stationary")
    assert build_ski_terrain(_series([(2000, 0.0)]), [stop]) is None


def test_bad_samples_are_tolerated() -> None:
    series = _series([(2000, 0.0)])
    series["hr"][3] = float("nan")
    series["hr"][4] = 0
    series["altitude_m"][5] = float("nan")
    series["altitude_m"][6] = None
    series["dist_m"][7] = None
    series["dist_m"][9] = series["dist_m"][8] - 50  # distance going backwards
    series["t_s"][11] = None
    for key in series:
        del series[key][40:44]  # a 20 s gap
    result = build_ski_terrain(series, [])
    flat = _by_terrain(result)["flat"]
    assert flat.distance_m == pytest.approx(2000, abs=1)
    assert flat.duration_s == pytest.approx(500, abs=1)
    assert flat.avg_hr == 140
    assert all(math.isfinite(v) for v in (flat.avg_speed_mps, flat.m_per_beat, result.ascent_m))
