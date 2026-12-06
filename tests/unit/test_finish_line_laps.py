"""Race laps for a course with a separate start chute: the lap mark is the finish line
(library/32-gps-lap-detection.md, "Finish-line fallback for a separate start chute")."""

from __future__ import annotations

import json
import math
from pathlib import Path

from swim_coach.canonical_laps import build_canonical_laps
from swim_coach.models import WorkoutLap

CHUTE_FIXTURE = Path(__file__).parent / "fixtures" / "streams" / "race_separate_chute_1lap.json"


def _chute_fixture() -> tuple[list[WorkoutLap], dict, float]:
    data = json.loads(CHUTE_FIXTURE.read_text())
    return [WorkoutLap(**l) for l in data["device_laps"]], data["series"], data["race_start_s"]


def _chute_course(laps_n: int, *, finish_on_loop: bool = True) -> dict:
    """1 Hz, 3 m/s. A chute east along y=-200 from x=-600 to x=0, up to the loop's (0, 0) corner,
    then `laps_n` anticlockwise 150 m squares from that corner (the finish line). The rider stops
    30 m past the line, or, when not `finish_on_loop`, rides off the loop instead."""
    pts: list[tuple[float, float]] = [(-600.0 + 3 * k, -200.0) for k in range(200)]
    pts += [(0.0, -200.0 + 3 * k) for k in range(67)]
    for _ in range(laps_n):
        pts += [(3.0 * k, 0.0) for k in range(50)]
        pts += [(150.0, 3.0 * k) for k in range(50)]
        pts += [(150.0 - 3.0 * k, 150.0) for k in range(50)]
        pts += [(0.0, 150.0 - 3.0 * k) for k in range(50)]
    pts += [(3.0 * k, 0.0) for k in range(11)] if finish_on_loop else [(-3.0 * k, -100.0 - 3.0 * k) for k in range(40)]
    lat0, lng0, m = 45.0, -122.0, 111_320.0
    return {
        "t_s": [float(i) for i in range(len(pts))],
        "lat": [lat0 + y / m for _, y in pts],
        "lng": [lng0 + x / (m * math.cos(math.radians(lat0))) for x, _ in pts],
        "dist_m": [3.0 * i for i in range(len(pts))],
    }


def test_real_chute_race_with_one_device_lap_is_cut_at_the_finish_line():
    device, series, start = _chute_fixture()
    laps = build_canonical_laps(device, series, race_start_s=start)
    assert len(laps) == 7
    assert laps[0].start_lap and not laps[0].comparable and laps[0].start_s == start
    assert [l.comparable for l in laps[1:]] == [True] * 6
    assert all(380 <= l.duration_s <= 440 for l in laps[1:])  # six consistent ~7 minute laps
    assert laps[-1].end_s == series["t_s"][-1] + 1


def test_synthetic_separate_chute_loop_is_cut_at_the_finish_line():
    series = _chute_course(4)
    laps = build_canonical_laps([], series, race_start_s=100.0)
    assert [l.start_lap for l in laps] == [True, False, False, False, False]
    assert [l.comparable for l in laps] == [False, True, True, True, True]
    assert [round(l.duration_s) for l in laps[1:4]] == [200, 200, 200]
    assert laps[0].start_s == 100.0 and laps[-1].end_s == series["t_s"][-1] + 1


def test_a_single_huge_device_lap_is_cut_at_the_finish_line_too():
    series = _chute_course(4)
    only = [WorkoutLap(index=0, start_offset_s=0.0, duration_s=series["t_s"][-1], distance_m=series["dist_m"][-1])]
    laps = build_canonical_laps(only, series, race_start_s=100.0)
    assert sum(l.comparable for l in laps) == 4 and laps[0].start_lap


def test_end_point_off_the_loop_invents_no_laps():
    laps = build_canonical_laps([], _chute_course(4, finish_on_loop=False), race_start_s=100.0)
    assert len(laps) == 1 and laps[0].source == "split_at_start"  # today's behaviour: the one race span, uncut


def test_a_single_pass_of_the_finish_line_is_not_a_loop():
    laps = build_canonical_laps([], _chute_course(1), race_start_s=100.0)
    assert len(laps) == 1
