"""Tests for swim_coach.load: tiered session load (sRPE / HR-TRIMP /
swim pace-IF / duration-only), volume, monotony, ACWR, wellness composite,
and compliance.

No LLM calls, no network access -- pure arithmetic + model validation.
"""

import math
import uuid
from datetime import date, timedelta

import pytest

import swim_coach.load as load_module
from swim_coach.load import (
    ATL_TIME_CONSTANT_DAYS,
    BASE_DETECTION_LOOKBACK_DAYS,
    BASE_DETECTION_LOOKBACK_WEEKS,
    BASE_DETECTION_MIN_WEEKS_WITH_LOAD_FRACTION,
    BIKE_TSS_INTENSITY_EXPONENT,
    CTL_TIME_CONSTANT_DAYS,
    DURATION_ONLY_ASSUMED_INTENSITY,
    _rpe_to_hrr_fraction,
    HR_REST_GENERIC_FALLBACK_BPM,
    SWIM_TSS_INTENSITY_EXPONENT,
    TRIMP_FEMALE_COEFFICIENT,
    TRIMP_FEMALE_EXPONENT,
    TRIMP_LAP_COVERAGE_TOLERANCE,
    TRIMP_MALE_COEFFICIENT,
    TRIMP_MALE_EXPONENT,
    WELLNESS_BASELINE_ACUTE_WINDOW_DAYS,
    WELLNESS_BASELINE_CHRONIC_WINDOW_DAYS,
    ZONE_ASSUMED_RPE,
    acute_chronic_ratio,
    compliance,
    compliance_by_load,
    compute_compliance,
    ctl_atl_tsb_series,
    daily_loads,
    estimate_hr_max,
    estimate_hr_rest,
    has_established_training_base,
    monotony,
    recent_tss_per_hour,
    session_load,
    session_target_load_au,
    weekly_volume_m,
    wellness_baseline_deviation,
    wellness_composite,
    wellness_trend,
)
from swim_coach.models import Athlete, Session, Wellness, Workout, WorkoutAnalytics, WorkoutLap

ATHLETE_ID = uuid.uuid4()


def make_workout(**overrides):
    data = dict(
        id=uuid.uuid4(),
        athlete_id=ATHLETE_ID,
        date=date(2026, 7, 6),
        sport="swim_pool",
        source="manual",
        distance_m=3000,
        duration_min=60.0,
        rpe=6,
    )
    data.update(overrides)
    return Workout(**data)


def make_athlete(**overrides):
    data = dict(
        id=ATHLETE_ID,
        slug="renee",
        name="Renee",
        css_pace_s_per_100m=90.0,
    )
    data.update(overrides)
    return Athlete(**data)


def make_wellness(**overrides):
    data = dict(
        id=uuid.uuid4(),
        athlete_id=ATHLETE_ID,
        date=date(2026, 7, 6),
        sleep_quality=4,
        sleep_hours=7.5,
        stress=2,
        soreness=2,
        motivation=4,
    )
    data.update(overrides)
    return Wellness(**data)


def make_session(**overrides):
    data = dict(
        id=uuid.uuid4(),
        athlete_id=ATHLETE_ID,
        date=date(2026, 7, 6),
        sport="swim_pool",
        source="pool_coach",
        duration_min=60.0,
        distance_m=3000,
        intensity={"anchor": "rpe"},
        purpose="test",
    )
    data.update(overrides)
    return Session(**data)


# --- session_load: tier 1 (sRPE) --------------------------------------------------


def test_session_load_is_duration_times_rpe():
    workout = make_workout(duration_min=60.0, rpe=7)
    result = session_load(workout)
    assert result.tier == "srpe"
    assert result.value == 420.0


def test_session_load_hr_trimp_wins_over_srpe_when_both_available():
    # Option A (Andrew, 2026-10): measured load beats self-report. RPE stays
    # stored/displayed; real rated rides with HR scored ~2x too high via sRPE.
    workout = make_workout(rpe=7, duration_min=60.0, avg_hr=150, avg_pace_s_per_100m=85.0)
    result = session_load(
        workout, hr_max=190.0, hr_rest=50.0, sex="female", css_pace_s_per_100m=90.0
    )
    assert result.tier == "hr_trimp"


def test_session_load_pace_wins_over_srpe_when_no_hr():
    workout = make_workout(rpe=7, duration_min=60.0, avg_pace_s_per_100m=85.0)
    result = session_load(workout, css_pace_s_per_100m=90.0)
    assert result.tier == "pace_if"


# --- session_load: power-based TSS (bike, Build I) -----------------------------------
# New tier, inserted in priority between sRPE (unchanged, still highest) and
# HR-based TRIMP (tier 2, below) -- real, confirmed gap: an athlete's real
# UNRATED bike ride with a full clean power stream fell all the way to
# tier 2 (HR-TRIMP), ignoring the power data sitting right there (2026-09-12
# live report). `IF = normalized_power_w / athlete.ftp_watts`, `TSS =
# duration_hours * IF^2 * 100` -- Coggan's standard, un-adapted TSS formula
# (the SAME citation `SWIM_TSS_INTENSITY_EXPONENT` above already documents
# before cubing it for swim) -- see `BIKE_TSS_INTENSITY_EXPONENT`'s own
# citation comment and `library/23-cycling-training.md`.


def test_session_load_power_tss_worked_example():
    # NP=200W, FTP=250W -> IF=0.8; 60 min -> TSS = 1.0 * 0.8^2 * 100 = 64.0.
    workout = make_workout(
        sport="bike",
        rpe=None,
        duration_min=60.0,
        avg_hr=None,
        distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=200.0),
    )
    result = session_load(workout, ftp_watts=250.0)
    assert result.tier == "power_tss"
    intensity_factor = 200.0 / 250.0
    expected = 1.0 * intensity_factor**BIKE_TSS_INTENSITY_EXPONENT * 100.0
    assert result.value == pytest.approx(expected)
    assert result.value == pytest.approx(64.0)


def test_session_load_power_tss_one_hour_at_ftp_scores_100():
    # IF=1.0 at exactly FTP -> TSS = 100, the defining anchor point of the
    # TSS scale (same "100 = one hour at threshold" convention tier 2's own
    # LTHR normalization already uses).
    workout = make_workout(
        sport="bike",
        rpe=None,
        duration_min=60.0,
        avg_hr=None,
        distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=250.0),
    )
    result = session_load(workout, ftp_watts=250.0)
    assert result.tier == "power_tss"
    assert result.value == pytest.approx(100.0)


def test_session_load_power_tss_wins_over_hr_trimp_when_both_available():
    # Power is higher-fidelity than HR for a bike ride with a real power
    # meter -- must win over tier 2 even when full HR context is ALSO
    # available and would otherwise be reachable.
    workout = make_workout(
        sport="bike",
        rpe=None,
        duration_min=60.0,
        avg_hr=140,
        distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=200.0),
    )
    result = session_load(workout, ftp_watts=250.0, hr_max=180.0, hr_rest=50.0, sex="male")
    assert result.tier == "power_tss"
    assert result.value == pytest.approx(64.0)


def test_session_load_power_tss_wins_over_srpe_when_athlete_rated_it():
    # Measured power beats self-report for LOAD (RPE stays stored/displayed).
    # Real 2026-10 prod data: RPE 5 on a 124-min NP 200 / FTP 276 ride scored
    # ~50 by sRPE vs ~109 by power TSS.
    workout = make_workout(
        sport="bike",
        rpe=7,
        duration_min=60.0,
        distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=200.0),
    )
    result = session_load(workout, ftp_watts=250.0)
    assert result.tier == "power_tss"
    assert result.value == pytest.approx(64.0)


def test_session_load_srpe_used_when_rated_bike_has_no_ftp():
    workout = make_workout(
        sport="bike", rpe=7, duration_min=60.0, distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=200.0),
    )
    result = session_load(workout)
    assert result.tier == "srpe"
    assert result.value == 420.0


def test_session_load_srpe_used_when_nothing_measured():
    workout = make_workout(sport="bike", rpe=7, duration_min=60.0, distance_m=0)
    result = session_load(workout, hr_max=180.0, hr_rest=50.0, sex="male")
    assert result.tier == "srpe"
    assert result.value == 420.0


def test_rpe_to_hrr_fraction_matches_arney_points_and_endpoints():
    from swim_coach.load import _rpe_to_hrr_fraction

    assert _rpe_to_hrr_fraction(0) == pytest.approx(0.0)
    assert _rpe_to_hrr_fraction(3.1) == pytest.approx(0.638)
    assert _rpe_to_hrr_fraction(6.5) == pytest.approx(0.900)
    assert _rpe_to_hrr_fraction(8.9) == pytest.approx(0.974)
    assert _rpe_to_hrr_fraction(10) == pytest.approx(1.0)
    # interpolation: monotonic and well above the old linear rpe/10 mid-range
    assert _rpe_to_hrr_fraction(5) > 0.5
    assert _rpe_to_hrr_fraction(4) < _rpe_to_hrr_fraction(5) < _rpe_to_hrr_fraction(6)


def test_session_load_duration_only_normalized_when_lthr_context_present():
    # 20-min unrated no-signal session: raw 5 AU/min scored 100 (= one hour at
    # threshold) -- must land on the normalized scale, well under 100.
    workout = make_workout(
        rpe=None, duration_min=20.0, avg_hr=None, avg_pace_s_per_100m=None,
        sport="bike", distance_m=0,
    )
    raw = session_load(workout)
    assert raw.value == pytest.approx(100.0)
    normalized = session_load(workout, hr_max=182.0, hr_rest=50.0, lthr_bpm=172.0)
    assert normalized.tier == "duration"
    assert 0 < normalized.value < 50.0


def test_session_load_power_tss_requires_ftp_watts():
    # NP is known but the caller didn't pass ftp_watts (athlete hasn't set
    # one) -- falls through to the next tier, not a divide-by-unknown.
    workout = make_workout(
        sport="bike",
        rpe=None,
        duration_min=60.0,
        avg_hr=140,
        distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=200.0),
    )
    result = session_load(workout, hr_max=180.0, hr_rest=50.0, sex="male")
    assert result.tier == "hr_trimp"


def test_session_load_power_tss_requires_normalized_power():
    # ftp_watts is known but this workout has no analytics/normalized_power_w
    # (e.g. no power meter on this ride) -- falls through, no crash.
    workout = make_workout(sport="bike", rpe=None, duration_min=60.0, avg_hr=None, distance_m=0)
    result = session_load(workout, ftp_watts=250.0)
    assert result.tier == "duration"


def test_session_load_power_tss_ignores_non_positive_ftp_watts():
    workout = make_workout(
        sport="bike",
        rpe=None,
        duration_min=60.0,
        avg_hr=None,
        distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=200.0),
    )
    result = session_load(workout, ftp_watts=0.0)
    assert result.tier == "duration"
    result_negative = session_load(workout, ftp_watts=-10.0)
    assert result_negative.tier == "duration"


def test_session_load_power_tss_higher_np_produces_higher_load():
    easy = make_workout(
        sport="bike", rpe=None, duration_min=60.0, avg_hr=None, distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=150.0),
    )
    hard = make_workout(
        sport="bike", rpe=None, duration_min=60.0, avg_hr=None, distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=250.0),
    )
    easy_result = session_load(easy, ftp_watts=250.0)
    hard_result = session_load(hard, ftp_watts=250.0)
    assert easy_result.tier == hard_result.tier == "power_tss"
    assert hard_result.value > easy_result.value


def test_session_load_power_tss_real_andrew_ride_regression():
    # Real 2026-09-12 bike ride (workout id 656e6e84-4cdf-49cf-a888-
    # 01a38144a73a): normalized_power_w computed by analytics.
    # normalized_power_w against the real saved series this session ==
    # 194.7944811418727 W, duration 117.25 min. Andrew has no ftp_watts on
    # file yet (real, current state of his profile.yaml) -- this test uses
    # an illustrative 250W FTP to prove the end-to-end wiring against real
    # NP, not a claim about his actual threshold.
    workout = make_workout(
        sport="bike",
        rpe=None,
        duration_min=117.25,
        avg_hr=None,
        distance_m=0,
        analytics=WorkoutAnalytics(normalized_power_w=194.7944811418727),
    )
    result = session_load(workout, ftp_watts=250.0)
    assert result.tier == "power_tss"
    assert result.value == pytest.approx(118.64, abs=0.01)


# --- session_load: tier 2 (HR-based TRIMP) ------------------------------------------


def test_session_load_hr_trimp_worked_example_female():
    # Banister HRR-fraction TRIMP, female coefficients: weight(x) =
    # 0.86 * e^(1.67*x). avg_hr=150, hr_rest=50, hr_max=190 ->
    # HRR_fraction = 100/140 = 0.714285...
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=150, avg_pace_s_per_100m=None)
    result = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="female")
    hrr_fraction = (150 - 50) / (190 - 50)
    weight = TRIMP_FEMALE_COEFFICIENT * math.exp(TRIMP_FEMALE_EXPONENT * hrr_fraction)
    expected = 60.0 * hrr_fraction * weight
    assert result.tier == "hr_trimp"
    assert result.value == pytest.approx(expected)
    assert result.value == pytest.approx(121.499, abs=0.01)


def test_session_load_hr_trimp_worked_example_male():
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=150, avg_pace_s_per_100m=None)
    result = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="male")
    hrr_fraction = (150 - 50) / (190 - 50)
    weight = TRIMP_MALE_COEFFICIENT * math.exp(TRIMP_MALE_EXPONENT * hrr_fraction)
    expected = 60.0 * hrr_fraction * weight
    assert result.tier == "hr_trimp"
    assert result.value == pytest.approx(expected)
    assert result.value == pytest.approx(108.095, abs=0.01)


def test_session_load_hr_trimp_male_and_female_coefficients_differ():
    # Guards against the common bug this project explicitly flagged: some
    # sites apply the MALE 0.64 coefficient to both sexes and only swap the
    # exponent. If that bug crept in here, the male and female results
    # would use the same coefficient and this pair would only differ via
    # the exponent -- assert the actual constants themselves are distinct.
    assert TRIMP_MALE_COEFFICIENT != TRIMP_FEMALE_COEFFICIENT
    assert TRIMP_MALE_EXPONENT != TRIMP_FEMALE_EXPONENT
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=150)
    male = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="male")
    female = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="female")
    assert male.value != pytest.approx(female.value)


def test_session_load_hr_trimp_defaults_to_averaged_weighting_when_sex_unknown():
    # No sex on file (Athlete.sex is None) must not silently assume one --
    # average the two sex-specific curves as a documented neutral default.
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=150)
    result = session_load(workout, hr_max=190.0, hr_rest=50.0, sex=None)
    hrr_fraction = (150 - 50) / (190 - 50)
    male_weight = TRIMP_MALE_COEFFICIENT * math.exp(TRIMP_MALE_EXPONENT * hrr_fraction)
    female_weight = TRIMP_FEMALE_COEFFICIENT * math.exp(TRIMP_FEMALE_EXPONENT * hrr_fraction)
    expected = 60.0 * hrr_fraction * (male_weight + female_weight) / 2
    assert result.tier == "hr_trimp"
    assert result.value == pytest.approx(expected)


def test_session_load_hr_trimp_higher_effort_produces_higher_load():
    easy = make_workout(rpe=None, duration_min=60.0, avg_hr=120)
    hard = make_workout(rpe=None, duration_min=60.0, avg_hr=170)
    easy_result = session_load(easy, hr_max=190.0, hr_rest=50.0, sex="female")
    hard_result = session_load(hard, hr_max=190.0, hr_rest=50.0, sex="female")
    assert hard_result.value > easy_result.value


def test_session_load_hr_present_but_no_hrmax_context_falls_through_to_next_tier():
    # avg_hr alone isn't enough -- without a usable hr_max/hr_rest, tier 2
    # can't fire, so this must fall through (here: to tier 3, pace+CSS).
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=150, avg_pace_s_per_100m=85.0)
    result = session_load(workout, css_pace_s_per_100m=90.0)
    assert result.tier == "pace_if"


def test_session_load_hr_trimp_preferred_over_pace_when_both_available():
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=150, avg_pace_s_per_100m=85.0)
    result = session_load(
        workout, hr_max=190.0, hr_rest=50.0, sex="female", css_pace_s_per_100m=90.0
    )
    assert result.tier == "hr_trimp"


# --- session_load: tier 2, lap-based TRIMP summation (Jensen's-inequality fix) ------


def _hrr(hr, hr_rest, hr_max):
    return max(0.0, min(1.0, (hr - hr_rest) / (hr_max - hr_rest)))


def _lap_weight(hrr_fraction, sex):
    male_weight = TRIMP_MALE_COEFFICIENT * math.exp(TRIMP_MALE_EXPONENT * hrr_fraction)
    if sex == "male":
        return male_weight
    female_weight = TRIMP_FEMALE_COEFFICIENT * math.exp(TRIMP_FEMALE_EXPONENT * hrr_fraction)
    if sex == "female":
        return female_weight
    return (male_weight + female_weight) / 2


def _hand_trimp(hr, duration_min, hr_rest, hr_max, sex):
    x = _hrr(hr, hr_rest, hr_max)
    return duration_min * x * _lap_weight(x, sex)


def test_session_load_hr_trimp_sums_over_laps_when_full_coverage_available():
    # Two 30-minute laps, one a real HR spike (170) and one steady-low (110)
    # -- device-reported whole-session avg_hr (140) is their plain mean
    # since the laps are equal-length. Summing the Banister weighting per
    # lap (convex in HRR fraction, so Jensen's inequality guarantees
    # avg(f(x_i)) >= f(avg(x_i))) must produce a STRICTLY higher raw TRIMP
    # than weighting the single whole-session average once.
    hr_max, hr_rest, sex = 190.0, 50.0, "female"
    laps = [
        WorkoutLap(index=0, duration_s=1800.0, avg_hr=170),
        WorkoutLap(index=1, duration_s=1800.0, avg_hr=110),
    ]
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=140, laps=laps)
    result = session_load(workout, hr_max=hr_max, hr_rest=hr_rest, sex=sex)

    expected_sum_of_laps = _hand_trimp(170, 30.0, hr_rest, hr_max, sex) + _hand_trimp(
        110, 30.0, hr_rest, hr_max, sex
    )
    expected_whole_session = _hand_trimp(140, 60.0, hr_rest, hr_max, sex)

    assert result.tier == "hr_trimp"
    assert result.value == pytest.approx(expected_sum_of_laps)
    assert result.value > expected_whole_session


def test_session_load_hr_trimp_lap_missing_avg_hr_falls_back_to_whole_session():
    # One lap missing avg_hr invalidates the whole sum-of-laps approach for
    # this workout -- never treat the missing lap as zero or skip it (that
    # would under-count, the opposite of this fix's purpose). Falls back to
    # the exact pre-existing whole-session-avg_hr computation.
    hr_max, hr_rest, sex = 190.0, 50.0, "female"
    laps = [
        WorkoutLap(index=0, duration_s=1800.0, avg_hr=170),
        WorkoutLap(index=1, duration_s=1800.0, avg_hr=None),
    ]
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=140, laps=laps)
    result = session_load(workout, hr_max=hr_max, hr_rest=hr_rest, sex=sex)

    no_laps_workout = make_workout(rpe=None, duration_min=60.0, avg_hr=140, laps=[])
    expected = session_load(no_laps_workout, hr_max=hr_max, hr_rest=hr_rest, sex=sex)

    assert result.tier == "hr_trimp"
    assert result.value == pytest.approx(expected.value)


def test_session_load_hr_trimp_incomplete_lap_coverage_falls_back_to_whole_session():
    # Laps only cover half the session (e.g. the athlete manually lapped a
    # few times but the device didn't auto-lap the rest) -- an incomplete
    # lap set can't honestly represent the full session's load, so this
    # must fall back to whole-session avg_hr, same as the missing-avg_hr
    # case above.
    hr_max, hr_rest, sex = 190.0, 50.0, "female"
    laps = [
        WorkoutLap(index=0, duration_s=900.0, avg_hr=170),
        WorkoutLap(index=1, duration_s=900.0, avg_hr=110),
    ]  # 1800s of laps vs. a 3600s (60-min) session -- 50% coverage, way
    # outside TRIMP_LAP_COVERAGE_TOLERANCE.
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=140, laps=laps)
    result = session_load(workout, hr_max=hr_max, hr_rest=hr_rest, sex=sex)

    no_laps_workout = make_workout(rpe=None, duration_min=60.0, avg_hr=140, laps=[])
    expected = session_load(no_laps_workout, hr_max=hr_max, hr_rest=hr_rest, sex=sex)

    assert result.tier == "hr_trimp"
    assert result.value == pytest.approx(expected.value)


def test_session_load_hr_trimp_no_laps_is_byte_identical_to_before_this_change():
    # The overwhelming majority case across this athlete's real logged
    # history (zero or one lap) -- must never regress.
    hr_max, hr_rest, sex = 190.0, 50.0, "female"
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=150, laps=[])
    result = session_load(workout, hr_max=hr_max, hr_rest=hr_rest, sex=sex)
    expected = _hand_trimp(150, 60.0, hr_rest, hr_max, sex)
    assert result.tier == "hr_trimp"
    assert result.value == pytest.approx(expected)
    assert result.value == pytest.approx(121.499, abs=0.01)


def test_session_load_hr_trimp_lap_summation_tolerance_is_documented_default():
    # Coach-judgment default, revisitable -- see load.py's own doc comment.
    assert TRIMP_LAP_COVERAGE_TOLERANCE == pytest.approx(0.10)


def test_session_load_hr_trimp_real_over_under_ride_regression():
    # Synthetic reproduction of the real 2026-08-29 over/under bike ride
    # that surfaced this bug: 48 alternating 1-minute laps (24 hard reps
    # ~168bpm / 24 recovery reps ~122bpm -- a smaller stand-in for the real
    # ride's 46 device-captured laps, same qualitative over/under shape).
    # Whole-session avg_hr is the laps' own duration-weighted mean (145.0),
    # matching how a real device reports one session-level average. Summing
    # per-lap TRIMP instead must land in the same ~15% uplift ballpark the
    # real ride showed (121.67 -> 139.52 raw TRIMP, ~+14.7%) -- direction
    # and rough magnitude, not false precision from a fabricated exact
    # match.
    hr_max, hr_rest, sex = 185.0, 55.0, "male"
    laps = []
    for i in range(24):
        laps.append(WorkoutLap(index=2 * i, duration_s=60.0, avg_hr=168))
        laps.append(WorkoutLap(index=2 * i + 1, duration_s=60.0, avg_hr=122))
    total_dur_min = sum(lap.duration_s for lap in laps) / 60.0
    assert total_dur_min == pytest.approx(48.0)
    whole_session_avg_hr = sum(lap.avg_hr * lap.duration_s for lap in laps) / sum(
        lap.duration_s for lap in laps
    )

    workout = make_workout(
        rpe=None, duration_min=total_dur_min, avg_hr=round(whole_session_avg_hr), laps=laps
    )
    result = session_load(workout, hr_max=hr_max, hr_rest=hr_rest, sex=sex)

    expected_sum_of_laps = sum(
        _hand_trimp(lap.avg_hr, lap.duration_s / 60.0, hr_rest, hr_max, sex) for lap in laps
    )
    expected_whole_session = _hand_trimp(
        round(whole_session_avg_hr), total_dur_min, hr_rest, hr_max, sex
    )

    assert result.tier == "hr_trimp"
    assert result.value == pytest.approx(expected_sum_of_laps)
    uplift_pct = (result.value / expected_whole_session - 1.0) * 100.0
    assert 8.0 < uplift_pct < 22.0


# --- session_load: tier 2, LTHR normalization (HRSS-style, Andrew's own real numbers) ---


def test_session_load_hr_trimp_lthr_none_is_unchanged():
    # Default behavior (no lthr_bpm passed) must be byte-for-byte identical
    # to every hr_trimp test above -- this is a no-op unless an athlete has
    # actually set a threshold HR.
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=150)
    with_none = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="female", lthr_bpm=None)
    without_param = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="female")
    assert with_none.value == without_param.value == pytest.approx(121.499, abs=0.01)


def test_session_load_hr_trimp_normalizes_one_hour_at_lthr_to_100():
    # The whole point of the normalization: a workout spent exactly at the
    # athlete's own lactate-threshold HR, for exactly one hour, must read
    # as HR_LOAD_NORMALIZED_SCALE (100) AU -- the same "100 = 1h @
    # threshold" convention this module's swim pace-IF tier already uses
    # for FTP (see HR_LOAD_NORMALIZED_SCALE's citations).
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=172)
    result = session_load(workout, hr_max=190.0, hr_rest=60.0, sex=None, lthr_bpm=172)
    assert result.tier == "hr_trimp"
    assert result.value == pytest.approx(100.0)


def test_session_load_hr_trimp_normalization_preserves_relative_ordering():
    # A harder effort must still score higher than an easier one after
    # normalization -- rescaling by a constant factor must not flip order.
    easy = make_workout(rpe=None, duration_min=60.0, avg_hr=110)
    hard = make_workout(rpe=None, duration_min=60.0, avg_hr=165)
    easy_result = session_load(easy, hr_max=190.0, hr_rest=60.0, sex=None, lthr_bpm=172)
    hard_result = session_load(hard, hr_max=190.0, hr_rest=60.0, sex=None, lthr_bpm=172)
    assert hard_result.value > easy_result.value


def test_session_load_hr_trimp_long_easy_walk_still_counts_meaningfully():
    # Andrew's real-world concern (Aug 2026 coach-chat thread): a 2-5 hour
    # low-HR walk at an "interesting destination" should NOT collapse to
    # ~0 AU under an HRSS-style exponential model, the way a 60-minute
    # low-HR walk correctly does (see the next test). Duration dominating
    # a small-but-nonzero intensity term is exactly what TRIMP's own
    # `duration_min * hrr_fraction * weight(hrr_fraction)` shape already
    # gives -- normalizing by a constant factor doesn't change that shape,
    # only its units.
    workout = make_workout(rpe=None, duration_min=180.0, avg_hr=95)
    result = session_load(workout, hr_max=190.0, hr_rest=60.0, sex=None, lthr_bpm=172)
    hrr_fraction = (95 - 60) / (190 - 60)
    male_weight = TRIMP_MALE_COEFFICIENT * math.exp(TRIMP_MALE_EXPONENT * hrr_fraction)
    female_weight = TRIMP_FEMALE_COEFFICIENT * math.exp(TRIMP_FEMALE_EXPONENT * hrr_fraction)
    raw_trimp = 180.0 * hrr_fraction * (male_weight + female_weight) / 2
    lthr_fraction = (172 - 60) / (190 - 60)
    lthr_male_weight = TRIMP_MALE_COEFFICIENT * math.exp(TRIMP_MALE_EXPONENT * lthr_fraction)
    lthr_female_weight = TRIMP_FEMALE_COEFFICIENT * math.exp(TRIMP_FEMALE_EXPONENT * lthr_fraction)
    trimp_per_hour_at_lthr = 60.0 * lthr_fraction * (lthr_male_weight + lthr_female_weight) / 2
    expected = raw_trimp / trimp_per_hour_at_lthr * 100.0
    assert result.value == pytest.approx(expected)
    # Sanity: a meaningful, clearly-nonzero number for a multi-hour walk --
    # not the near-zero result a naive exponential-decay reading might fear.
    assert 20.0 < result.value < 60.0


def test_session_load_hr_trimp_short_very_easy_walk_scores_low():
    # The other half of Andrew's ask: a 60-minute low-HR walk should
    # correctly read as small (his own quoted expectation: "5-10 points").
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=85)
    result = session_load(workout, hr_max=190.0, hr_rest=60.0, sex=None, lthr_bpm=172)
    assert 0.0 < result.value < 10.0


def test_session_load_hr_trimp_lthr_at_or_below_hr_rest_is_noop():
    # A nonsensical lthr_bpm (at/below the resting-HR estimate) can't be
    # related to a real %HRR fraction -- fall back to the raw, unnormalized
    # TRIMP rather than dividing by a zero/negative reference.
    workout = make_workout(rpe=None, duration_min=60.0, avg_hr=150)
    result = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="female", lthr_bpm=50)
    without_lthr = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="female")
    assert result.value == without_lthr.value


def test_daily_loads_threads_lthr_bpm_from_athlete():
    athlete = make_athlete(sex=None, lthr_bpm=172)
    workout = make_workout(
        rpe=None, duration_min=60.0, avg_hr=172, max_hr=190, avg_pace_s_per_100m=None
    )
    totals = daily_loads([workout], athlete=athlete, wellness=[])
    assert totals[workout.date] == pytest.approx(100.0, abs=1.0)


# --- session_load: tier 1, sRPE-via-HRR normalization (scale-mismatch fix) ---------


def test_session_load_srpe_with_full_hr_context_uses_hrr_normalized_value():
    # RPE=7 estimates HRR_fraction via the Arney-2019 piecewise-linear
    # mapping (`_rpe_to_hrr_fraction`), run through the exact
    # same Banister-weighting + LTHR-normalization pipeline tier 2 uses --
    # NOT simply duration_min * rpe any more. tier stays "srpe".
    workout = make_workout(rpe=7, duration_min=60.0)
    result = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="female", lthr_bpm=165.0)
    hrr_fraction = _rpe_to_hrr_fraction(7)
    weight = TRIMP_FEMALE_COEFFICIENT * math.exp(TRIMP_FEMALE_EXPONENT * hrr_fraction)
    raw = 60.0 * hrr_fraction * weight
    lthr_fraction = (165.0 - 50.0) / (190.0 - 50.0)
    lthr_weight = TRIMP_FEMALE_COEFFICIENT * math.exp(TRIMP_FEMALE_EXPONENT * lthr_fraction)
    trimp_per_hour_at_lthr = 60.0 * lthr_fraction * lthr_weight
    expected = raw / trimp_per_hour_at_lthr * 100.0
    assert result.tier == "srpe"
    assert result.value != pytest.approx(60.0 * 7)  # not the old duration*rpe value
    assert result.value == pytest.approx(expected)
    assert result.value == pytest.approx(130.381, abs=0.01)


def test_session_load_srpe_falls_back_to_duration_times_rpe_when_lthr_bpm_missing():
    # Same workout/context as above but no lthr_bpm -- must be byte-identical
    # to the pre-existing sRPE behavior, since one of the four preconditions
    # (lthr_bpm is not None) isn't met.
    workout = make_workout(rpe=7, duration_min=60.0)
    result = session_load(workout, hr_max=190.0, hr_rest=50.0, sex="female", lthr_bpm=None)
    assert result.tier == "srpe"
    assert result.value == pytest.approx(60.0 * 7)


@pytest.mark.parametrize(
    "hr_max,hr_rest",
    [
        (None, 50.0),  # no hr_max
        (190.0, None),  # no hr_rest
        (50.0, 190.0),  # hr_max <= hr_rest (nonsensical range)
    ],
)
def test_session_load_srpe_falls_back_to_duration_times_rpe_when_hr_context_missing(
    hr_max, hr_rest
):
    # Any missing/invalid piece of the four-precondition guard (same guard
    # shape as tier 2's own HR-TRIMP path) must fall back to the exact
    # unchanged duration_min * rpe behavior, even with lthr_bpm set.
    workout = make_workout(rpe=7, duration_min=60.0)
    result = session_load(
        workout, hr_max=hr_max, hr_rest=hr_rest, sex="female", lthr_bpm=165.0
    )
    assert result.tier == "srpe"
    assert result.value == pytest.approx(60.0 * 7)


def test_session_load_srpe_real_mtb_ride_regression_closes_scale_gap():
    # Real 2026-08-30 MTB ride that surfaced this bug: rpe=5, duration_min=
    # 158.5 -> old raw sRPE = 158.5*5 = 792.5 AU, ~10x TrainingPeaks' own
    # 155 TSS for the same ride and ~10x the 78.6 AU tier-2 scored for the
    # very next day's ride (2026-08-29, TrainingPeaks TSS 85 -- an ~1.8x
    # day-to-day spread, not ~10x). Andrew's real profile: hr_max=190,
    # hr_rest=52, lthr_bpm=172, sex unset (None, same convention as this
    # module's other "Andrew's own numbers" tests above).
    #
    # (Superseded numbers below: the original linear rpe/10 mapping gave
    # 78.468 AU, ~2x UNDER TrainingPeaks' 155. With the Arney-2019
    # interpolated mapping the same ride is ~204.6 AU, ~1.3x over TP's 155
    # and ~1.7x the 121.9 AU HR-TRIMP figure -- no longer systematically low.)
    #
    # Original path: HRR_fraction = 5/10.0 = 0.5, run through the same
    # Banister-weighting + LTHR-normalization tier 2 already uses. Hand-
    # computed (and confirmed via the module's own formula): raw HRR-based
    # TRIMP = 144.775, normalized to the LTHR-hour=100 scale = 78.468 AU --
    # a ~10x reduction from the old 792.5, and now landing almost exactly
    # on the SAME scale as the 78.6 AU tier-2 score for the adjacent
    # 2026-08-29 ride (a coincidence of these particular numbers, not a
    # claim the two methods always converge this closely -- RPE is
    # subjective, HR is measured, some divergence is real signal, not a
    # bug). Separately, recomputing this SAME 8/30 ride through tier 2 using
    # its own real avg_hr=138 (not RPE) gives ~121.86 AU here (close to the
    # ~117.7 the brief's own hand-check found with slightly different
    # rounding) -- a ~1.55x spread against this test's 78.468, the same
    # order of magnitude as TrainingPeaks' own 1.8x day-to-day spread, not
    # the old ~10x scale mismatch.
    workout = make_workout(rpe=5, duration_min=158.5)
    result = session_load(workout, hr_max=190.0, hr_rest=52.0, sex=None, lthr_bpm=172.0)
    old_raw_srpe = 158.5 * 5
    assert result.tier == "srpe"
    assert result.value == pytest.approx(204.617, abs=0.01)
    assert result.value < old_raw_srpe / 3  # meaningfully lower, not a token reduction

    # Tier-2 equivalent for the SAME ride, using its own real avg_hr=138
    # instead of the RPE estimate -- confirms the RPE-based estimate lands
    # in the same sane order of magnitude as the HR-measured alternative,
    # not 10x off from it.
    hr_workout = make_workout(rpe=None, duration_min=158.5, avg_hr=138)
    hr_equivalent = session_load(
        hr_workout, hr_max=190.0, hr_rest=52.0, sex=None, lthr_bpm=172.0
    )
    assert hr_equivalent.tier == "hr_trimp"
    ratio = hr_equivalent.value / result.value
    assert 0.3 < ratio < 3.0  # same order of magnitude, not the old ~10x gap


# --- session_load: tier 3 (swim pace-based intensity) -------------------------------


def test_session_load_pace_tier_worked_example():
    # IF = css_pace / avg_pace = 90/85 (a *lower* pace value is faster);
    # swim_tss = duration_hours * IF^3 * 100.
    workout = make_workout(
        rpe=None, duration_min=60.0, avg_hr=None, avg_pace_s_per_100m=85.0, sport="swim_pool"
    )
    result = session_load(workout, css_pace_s_per_100m=90.0)
    intensity_factor = 90.0 / 85.0
    expected = (60.0 / 60.0) * intensity_factor**SWIM_TSS_INTENSITY_EXPONENT * 100.0
    assert result.tier == "pace_if"
    assert result.value == pytest.approx(expected)
    assert result.value == pytest.approx(118.705, abs=0.01)


def test_session_load_pace_tier_faster_swim_produces_higher_load_than_slower():
    # Direction check: pace_s_per_100m is a TIME value, so LOWER = FASTER.
    # A faster swim of the same duration must score a HIGHER load, not
    # lower -- this is the exact bug the IF direction could get backwards.
    fast = make_workout(
        rpe=None, duration_min=60.0, avg_hr=None, avg_pace_s_per_100m=80.0, sport="swim_pool"
    )
    slow = make_workout(
        rpe=None, duration_min=60.0, avg_hr=None, avg_pace_s_per_100m=100.0, sport="swim_pool"
    )
    fast_result = session_load(fast, css_pace_s_per_100m=90.0)
    slow_result = session_load(slow, css_pace_s_per_100m=90.0)
    assert fast_result.tier == slow_result.tier == "pace_if"
    assert fast_result.value > slow_result.value


def test_session_load_pace_tier_requires_swim_sport():
    # A non-swim sport with a (meaningless) avg_pace_s_per_100m must not
    # use tier 3 -- falls through to duration-only instead.
    workout = make_workout(
        rpe=None,
        duration_min=45.0,
        avg_hr=None,
        avg_pace_s_per_100m=85.0,
        sport="strength",
        distance_m=0,
    )
    result = session_load(workout, css_pace_s_per_100m=90.0)
    assert result.tier == "duration"


def test_session_load_pace_tier_requires_known_css():
    workout = make_workout(
        rpe=None, duration_min=60.0, avg_hr=None, avg_pace_s_per_100m=85.0, sport="swim_pool"
    )
    result = session_load(workout)  # no css_pace_s_per_100m passed
    assert result.tier == "duration"


# --- session_load: tier 4 (duration-only fallback) -----------------------------------


def test_session_load_duration_only_fallback_when_no_signal_available():
    workout = make_workout(
        rpe=None,
        duration_min=45.0,
        avg_hr=None,
        avg_pace_s_per_100m=None,
        sport="strength",
        distance_m=0,
    )
    result = session_load(workout)
    assert result.tier == "duration"
    assert result.value == pytest.approx(45.0 * DURATION_ONLY_ASSUMED_INTENSITY)


def test_session_load_never_returns_none():
    # The core bug being fixed: every tier -- including the last one --
    # must produce a real number, never None.
    workout = make_workout(
        rpe=None,
        avg_hr=None,
        avg_pace_s_per_100m=None,
        sport="recovery",
        distance_m=0,
    )
    result = session_load(workout)
    assert result.value is not None
    assert result.value > 0.0


# --- session_load: "bike" sport (engine/cycling-coach's new Sport value) -----
# Confirms that the existing tiered fallback -- already documented as
# sport-agnostic for tiers 1/2/4 -- really does still behave that way now
# that "bike" is a real Sport value. Power-based load scoring for bike now
# exists (see "session_load: power-based TSS" above) -- these tests cover
# the workouts that DON'T have normalized_power_w/ftp_watts available, so
# they still fall through the pre-existing tiers exactly as before.


def test_session_load_bike_srpe_tier_unchanged():
    # Tier 1 (sRPE) is sport-agnostic -- a bike workout with RPE logged
    # scores exactly like any other sport's.
    workout = make_workout(sport="bike", duration_min=90.0, rpe=6, distance_m=0)
    result = session_load(workout)
    assert result.tier == "srpe"
    assert result.value == pytest.approx(90.0 * 6)


def test_session_load_bike_hr_trimp_tier_reachable():
    # Tier 2 (HR-based TRIMP) is sport-agnostic too -- no `workout.sport`
    # check gates it, so a bike ride with HR data but no RPE still reaches
    # it (unlike tier 3, which is swim-only by design).
    workout = make_workout(
        sport="bike", rpe=None, avg_hr=140, duration_min=60.0, distance_m=0
    )
    result = session_load(workout, hr_max=180.0, hr_rest=50.0, sex="male")
    assert result.tier == "hr_trimp"
    assert result.value > 0.0


def test_session_load_bike_skips_pace_tier_falls_to_duration_only():
    # Tier 3 (swim pace-based intensity) explicitly only fires for
    # {swim_pool, swim_ow} -- a bike workout with no RPE/HR must skip
    # straight to tier 4 (duration-only), never attempt a pace-IF
    # computation (bike has no CSS-pace analog).
    workout = make_workout(
        sport="bike",
        rpe=None,
        avg_hr=None,
        avg_pace_s_per_100m=None,
        duration_min=45.0,
        distance_m=0,
    )
    result = session_load(workout, css_pace_s_per_100m=90.0)
    assert result.tier == "duration"
    assert result.value == pytest.approx(45.0 * DURATION_ONLY_ASSUMED_INTENSITY)


def test_weekly_volume_m_still_excludes_bike():
    # bike has no swim distance -- confirms _SWIM_SPORTS wasn't accidentally
    # widened when "bike" was added to the Sport enum.
    week_start = date(2026, 7, 6)
    workouts = [
        make_workout(date=week_start, sport="swim_pool", distance_m=3000),
        make_workout(date=week_start, sport="bike", distance_m=0, duration_min=90.0),
    ]
    assert weekly_volume_m(workouts, week_start) == 3000


# --- estimate_hr_max / estimate_hr_rest -----------------------------------------------


def test_estimate_hr_max_returns_highest_observed_across_history():
    workouts = [
        make_workout(max_hr=165),
        make_workout(max_hr=182),
        make_workout(max_hr=170),
    ]
    assert estimate_hr_max(workouts) == 182.0


def test_estimate_hr_max_none_when_never_logged():
    workouts = [make_workout(max_hr=None)]
    assert estimate_hr_max(workouts) is None


def test_estimate_hr_rest_averages_recent_readings():
    as_of = date(2026, 7, 10)
    wellness = [
        make_wellness(date=as_of - timedelta(days=1), resting_hr=48),
        make_wellness(date=as_of - timedelta(days=2), resting_hr=50),
    ]
    assert estimate_hr_rest(wellness, as_of) == pytest.approx((48 + 50) / 2)


def test_estimate_hr_rest_falls_back_to_generic_when_never_logged():
    assert estimate_hr_rest([], date(2026, 7, 10)) == HR_REST_GENERIC_FALLBACK_BPM


def test_estimate_hr_rest_ignores_readings_after_as_of():
    as_of = date(2026, 7, 10)
    wellness = [make_wellness(date=as_of + timedelta(days=1), resting_hr=40)]
    assert estimate_hr_rest(wellness, as_of) == HR_REST_GENERIC_FALLBACK_BPM


def test_estimate_hr_rest_limits_to_lookback_readings():
    as_of = date(2026, 7, 20)
    # 6 readings available, lookback default is 5 -- the oldest (offset 6,
    # resting_hr=100 -- a deliberate outlier) must NOT be included.
    wellness = [make_wellness(date=as_of - timedelta(days=i), resting_hr=50) for i in range(5)]
    wellness.append(make_wellness(date=as_of - timedelta(days=6), resting_hr=100))
    assert estimate_hr_rest(wellness, as_of, lookback_readings=5) == pytest.approx(50.0)


# --- weekly_volume_m ---------------------------------------------------------------


def test_weekly_volume_m_sums_swim_distance_in_window():
    week_start = date(2026, 7, 6)  # Monday
    workouts = [
        make_workout(date=week_start, distance_m=3000, sport="swim_pool"),
        make_workout(date=week_start + timedelta(days=3), distance_m=15000, sport="swim_ow"),
        make_workout(date=week_start + timedelta(days=7), distance_m=9999, sport="swim_pool"),  # next week
    ]
    assert weekly_volume_m(workouts, week_start) == 18000


def test_weekly_volume_m_excludes_non_swim_sports():
    week_start = date(2026, 7, 6)
    workouts = [
        make_workout(date=week_start, sport="swim_pool", distance_m=3000),
        make_workout(date=week_start, sport="strength", distance_m=0, duration_min=45.0),
    ]
    assert weekly_volume_m(workouts, week_start) == 3000


def test_weekly_volume_m_excludes_cross_train_distance():
    # A cross_train session (kayak, run, ride) may carry a real distance_m
    # from a .fit import; that distance must never count as swim volume.
    week_start = date(2026, 7, 6)
    workouts = [
        make_workout(date=week_start, sport="swim_pool", distance_m=3000),
        make_workout(date=week_start, sport="cross_train", distance_m=11494, duration_min=303.0),
    ]
    assert weekly_volume_m(workouts, week_start) == 3000


def test_daily_loads_includes_cross_train_srpe():
    # sRPE load is sport-agnostic: a 5-hour paddle at RPE 4 is real stress
    # the load math must see even though it adds no swim volume.
    d = date(2026, 7, 6)
    workouts = [
        make_workout(date=d, duration_min=60.0, rpe=5),
        make_workout(date=d, duration_min=303.0, rpe=4, sport="cross_train", distance_m=11494),
    ]
    loads = daily_loads(workouts)
    assert loads[d] == 60.0 * 5 + 303.0 * 4


# --- daily_loads -------------------------------------------------------------------


def test_daily_loads_sums_multiple_workouts_same_day():
    d = date(2026, 7, 6)
    workouts = [
        make_workout(date=d, duration_min=60.0, rpe=5),
        make_workout(date=d, duration_min=30.0, rpe=8, sport="strength"),
    ]
    loads = daily_loads(workouts)
    assert loads[d] == 60.0 * 5 + 30.0 * 8


def test_daily_loads_no_longer_excludes_missing_rpe_workouts():
    # This is the core bug this task fixes: an RPE-less workout used to be
    # silently excluded from the day's total (equivalent to zero). It now
    # falls through to a real tiered estimate instead of vanishing.
    d = date(2026, 7, 6)
    workouts = [
        make_workout(
            date=d, rpe=None, duration_min=45.0, avg_hr=None, avg_pace_s_per_100m=None, sport="strength"
        )
    ]
    loads = daily_loads(workouts)
    assert d in loads
    assert loads[d] == pytest.approx(45.0 * DURATION_ONLY_ASSUMED_INTENSITY)


def test_daily_loads_regression_renee_hr_only_workouts_no_longer_total_zero():
    # Matches Renee's real, confirmed situation: 62 of 63 real logged
    # workouts have no RPE but do have avg_hr from device telemetry. Under
    # the old behavior, a day with only such workouts totaled 0 (excluded
    # entirely from CTL/ATL/TSB, ACWR, monotony). It must now total a real,
    # positive number reflecting the actual HR-based tiered load.
    d = date(2026, 7, 6)
    athlete = make_athlete(sex="female")
    workouts = [
        make_workout(
            date=d, rpe=None, duration_min=60.0, avg_hr=150, max_hr=185, sport="swim_pool"
        ),
        make_workout(
            date=d, rpe=None, duration_min=30.0, avg_hr=120, max_hr=160, sport="strength", distance_m=0
        ),
    ]
    wellness = [make_wellness(date=d, resting_hr=50)]

    old_behavior_total = 0.0  # what daily_loads used to report for this day
    loads = daily_loads(workouts, athlete=athlete, wellness=wellness)

    assert d in loads
    assert loads[d] > old_behavior_total
    # Sanity: both workouts should have actually resolved via HR-based
    # TRIMP (real HR + a derivable hr_max from history + a logged
    # resting_hr), not silently dropped to duration-only.
    hr_max = estimate_hr_max(workouts)
    hr_rest = estimate_hr_rest(wellness, d)
    expected = sum(
        session_load(
            w, hr_max=hr_max, hr_rest=hr_rest, sex=athlete.sex, css_pace_s_per_100m=athlete.css_pace_s_per_100m
        ).value
        for w in workouts
    )
    assert loads[d] == pytest.approx(expected)
    for w in workouts:
        assert (
            session_load(
                w,
                hr_max=hr_max,
                hr_rest=hr_rest,
                sex=athlete.sex,
                css_pace_s_per_100m=athlete.css_pace_s_per_100m,
            ).tier
            == "hr_trimp"
        )


def test_daily_loads_without_athlete_or_wellness_still_uses_srpe_and_duration_tiers():
    # Backward-compatible default: a caller with only workouts on hand
    # (no athlete/wellness) still gets tier 1 and tier 4 correctly -- it
    # just can't unlock tiers 2/3 for RPE-less workouts without that
    # context.
    d = date(2026, 7, 6)
    workouts = [
        make_workout(date=d, duration_min=60.0, rpe=5),
        make_workout(date=d, duration_min=30.0, rpe=8, sport="strength"),
    ]
    loads = daily_loads(workouts)
    assert loads[d] == 60.0 * 5 + 30.0 * 8


# --- monotony ------------------------------------------------------------------------


def test_monotony_is_mean_over_stdev():
    daily = {
        date(2026, 7, 6): 300.0,
        date(2026, 7, 7): 400.0,
        date(2026, 7, 8): 200.0,
    }
    import statistics

    expected = statistics.mean(daily.values()) / statistics.stdev(daily.values())
    assert monotony(daily) == pytest.approx(expected)


def test_monotony_none_when_fewer_than_two_days():
    assert monotony({date(2026, 7, 6): 300.0}) is None
    assert monotony({}) is None


def test_monotony_none_when_zero_variation():
    daily = {date(2026, 7, 6): 300.0, date(2026, 7, 7): 300.0}
    assert monotony(daily) is None


# --- acute_chronic_ratio -------------------------------------------------------------


def test_acute_chronic_ratio_one_when_load_is_steady():
    as_of = date(2026, 7, 28)
    workouts = [
        make_workout(date=as_of - timedelta(days=i), duration_min=60.0, rpe=5)
        for i in range(28)
    ]
    ratio = acute_chronic_ratio(workouts, as_of)
    assert ratio == pytest.approx(1.0)


def test_acute_chronic_ratio_above_one_on_load_spike():
    as_of = date(2026, 7, 28)
    # quiet chronic window, big acute week
    workouts = [
        make_workout(date=as_of - timedelta(days=i), duration_min=30.0, rpe=3)
        for i in range(28)
    ]
    workouts += [
        make_workout(date=as_of - timedelta(days=i), duration_min=90.0, rpe=8)
        for i in range(7)
    ]
    ratio = acute_chronic_ratio(workouts, as_of)
    assert ratio > 1.4


def test_acute_chronic_ratio_none_when_no_chronic_load():
    assert acute_chronic_ratio([], date(2026, 7, 28)) is None


def test_acute_chronic_ratio_forwards_athlete_and_wellness_context():
    # Plumbing/call-site correctness: acute_chronic_ratio must forward
    # athlete/wellness through to daily_loads unchanged, not silently drop
    # them on the floor (the exact bug this task's audit is checking for).
    as_of = date(2026, 7, 28)
    athlete = make_athlete(sex="male")
    workouts = [
        make_workout(
            date=as_of - timedelta(days=i), rpe=None, duration_min=60.0, avg_hr=140, max_hr=185
        )
        for i in range(28)
    ]
    wellness = [make_wellness(date=as_of - timedelta(days=i), resting_hr=48) for i in range(28)]

    ratio = acute_chronic_ratio(workouts, as_of, athlete=athlete, wellness=wellness)
    loads = daily_loads(workouts, athlete=athlete, wellness=wellness)
    acute = sum(loads.get(as_of - timedelta(days=i), 0.0) for i in range(7))
    chronic_sum = sum(loads.get(as_of - timedelta(days=i), 0.0) for i in range(28))
    expected = acute / (chronic_sum / 4)
    assert ratio == pytest.approx(expected)

    # sex="male" + a real logged resting_hr=48 must actually reach the
    # HR-TRIMP formula through this call path (not just when daily_loads is
    # called directly) -- proven by the per-day load differing from the
    # no-athlete/no-wellness default (sex=None averaged weighting,
    # hr_rest falling back to HR_REST_GENERIC_FALLBACK_BPM=60).
    loads_no_context = daily_loads(workouts)
    assert loads[as_of] != pytest.approx(loads_no_context[as_of])


# --- wellness_composite / wellness_trend --------------------------------------------


def test_wellness_composite_all_good_scores_five():
    w = make_wellness(sleep_quality=5, stress=1, soreness=1, motivation=5)
    assert wellness_composite(w) == 5.0


def test_wellness_composite_all_bad_scores_one():
    w = make_wellness(sleep_quality=1, stress=5, soreness=5, motivation=1)
    assert wellness_composite(w) == 1.0


def test_wellness_composite_in_range():
    w = make_wellness(sleep_quality=3, stress=3, soreness=3, motivation=3)
    assert 1.0 <= wellness_composite(w) <= 5.0


def test_wellness_trend_sorted_by_date():
    entries = [
        make_wellness(date=date(2026, 7, 8)),
        make_wellness(date=date(2026, 7, 6)),
        make_wellness(date=date(2026, 7, 7)),
    ]
    trend = wellness_trend(entries)
    assert [d for d, _ in trend] == [date(2026, 7, 6), date(2026, 7, 7), date(2026, 7, 8)]


@pytest.mark.parametrize("missing_field", ["sleep_quality", "stress", "soreness", "motivation"])
def test_wellness_composite_none_when_any_subjective_field_missing(missing_field):
    # Never derive a fabricated composite from a partial subjective set --
    # same "honest None over fabricated number" convention as monotony()/
    # wellness_baseline_deviation().
    w = make_wellness(**{missing_field: None})
    assert wellness_composite(w) is None


def test_wellness_composite_none_even_with_objective_data_present():
    # A sync-only row (resting_hr/hrv populated, no subjective fields at all)
    # must not produce a composite -- objective data cannot substitute for a
    # subjective rating.
    w = make_wellness(
        sleep_quality=None,
        stress=None,
        soreness=None,
        motivation=None,
        resting_hr=52,
        hrv=61.0,
    )
    assert wellness_composite(w) is None


def test_wellness_trend_excludes_sync_only_entries():
    entries = [
        make_wellness(date=date(2026, 7, 6)),
        make_wellness(
            date=date(2026, 7, 7),
            sleep_quality=None,
            stress=None,
            soreness=None,
            motivation=None,
            resting_hr=50,
        ),
        make_wellness(date=date(2026, 7, 8)),
    ]
    trend = wellness_trend(entries)
    assert [d for d, _ in trend] == [date(2026, 7, 6), date(2026, 7, 8)]


def test_wellness_trend_stays_sorted_with_entries_filtered():
    entries = [
        make_wellness(date=date(2026, 7, 9)),
        make_wellness(
            date=date(2026, 7, 6),
            sleep_quality=None,
            stress=None,
            soreness=None,
            motivation=None,
        ),
        make_wellness(date=date(2026, 7, 8)),
        make_wellness(
            date=date(2026, 7, 7),
            sleep_quality=None,
            stress=None,
            soreness=None,
            motivation=None,
        ),
    ]
    trend = wellness_trend(entries)
    assert [d for d, _ in trend] == [date(2026, 7, 8), date(2026, 7, 9)]


# --- ctl_atl_tsb_series ----------------------------------------------------------------


def test_ctl_atl_tsb_series_empty_input_returns_empty_series():
    assert ctl_atl_tsb_series({}) == []


def test_ctl_atl_tsb_series_single_day_matches_recursion_with_zero_seed():
    # CTL_0 = ATL_0 = 0 seeded *before* the range, so the first returned
    # point already reflects one recursion step against that zero seed:
    # ctl = 0 + (load - 0) / tau, same for atl. Uses non-default taus to
    # confirm the function isn't hardcoded to the module constants.
    d = date(2026, 7, 6)
    series = ctl_atl_tsb_series({d: 50.0}, ctl_tau_days=10, atl_tau_days=2)
    assert series == [(d, pytest.approx(5.0), pytest.approx(25.0), pytest.approx(-20.0))]


def test_ctl_atl_tsb_series_covers_full_date_range_including_zero_days():
    # A day with no logged load counts as zero, same convention as
    # daily_loads/monotony elsewhere in this module -- the series must
    # include every calendar day spanned, not just the days with an entry.
    start = date(2026, 7, 1)
    end = date(2026, 7, 5)
    daily = {start: 100.0, end: 100.0}
    series = ctl_atl_tsb_series(daily)
    assert [d for d, _, _, _ in series] == [start + timedelta(days=i) for i in range(5)]


def test_ctl_atl_tsb_series_constant_load_converges_ctl_and_atl_with_tsb_near_zero():
    d0 = date(2026, 1, 1)
    load = 300.0
    days = 400  # several multiples of the longer (42-day) time constant
    daily = {d0 + timedelta(days=i): load for i in range(days)}
    series = ctl_atl_tsb_series(daily)
    last_date, ctl, atl, tsb = series[-1]
    assert last_date == d0 + timedelta(days=days - 1)
    assert ctl == pytest.approx(load, abs=0.5)
    assert atl == pytest.approx(load, abs=0.01)
    assert tsb == pytest.approx(0.0, abs=0.5)


def test_ctl_atl_tsb_series_load_spike_after_quiet_period_dips_tsb_negative():
    # ATL's shorter time constant should respond to a sudden spike much
    # faster than CTL's -- TSB should dip clearly negative right after it.
    start = date(2026, 1, 1)
    spike_day = start + timedelta(days=60)
    daily = {start: 0.0, spike_day: 500.0}
    series = ctl_atl_tsb_series(daily)
    spike_date, ctl, atl, tsb = series[-1]
    assert spike_date == spike_day
    # Both CTL/ATL were ~0 going into the spike day (60 quiet days first),
    # so this reduces to one recursion step from a zero seed.
    assert ctl == pytest.approx(500.0 / CTL_TIME_CONSTANT_DAYS)
    assert atl == pytest.approx(500.0 / ATL_TIME_CONSTANT_DAYS)
    assert atl > ctl
    assert tsb < 0


# --- has_established_training_base ----------------------------------------------------


AS_OF = date(2026, 9, 7)


def _consistent_daily_loads(*, weeks: int, as_of: date = AS_OF, sessions_per_week=(0, 2, 4)) -> dict:
    """A real, evidence-shaped daily-load history: `weeks` trailing weeks of
    consistent (not single-spike) training ending at `as_of`, load on the
    given Monday-relative offsets each week."""
    values = {}
    for w in range(weeks):
        for offset in sessions_per_week:
            values[as_of - timedelta(days=w * 7 + offset)] = 80.0
    return values


def test_has_established_training_base_empty_history_is_false():
    assert has_established_training_base({}, AS_OF) is False


def test_has_established_training_base_sparse_single_recent_workout_is_false():
    sparse = {AS_OF - timedelta(days=1): 50.0}
    assert has_established_training_base(sparse, AS_OF) is False


def test_has_established_training_base_true_for_months_of_consistent_real_training():
    # Andrew's real scenario: several months of consistent training, not a
    # single spike week.
    values = _consistent_daily_loads(weeks=20)
    assert has_established_training_base(values, AS_OF) is True


def test_has_established_training_base_false_when_history_too_short_even_if_dense():
    # Dense, consistent training that started only 6 weeks ago (well inside
    # BASE_DETECTION_LOOKBACK_WEEKS=12) is real signal, but not enough
    # elapsed time for this engine's own CTL math to call it "established"
    # yet -- condition 1 (earliest logged day reaches back far enough).
    values = _consistent_daily_loads(weeks=6)
    assert has_established_training_base(values, AS_OF) is False


def test_has_established_training_base_false_for_one_big_spike_week_amid_silence():
    # The exact case this build's design brief calls out by name: "not just
    # one big week skewing a mean." A single, very large week of load,
    # positioned exactly at the start of the lookback window (so it alone
    # already satisfies condition 1's "reaches back far enough" check),
    # with nothing else logged anywhere in the other 11 of 12 trailing
    # weeks, must not read as an established base -- a raw CTL reading or a
    # naive mean over the window could be inflated by this one week; the
    # breadth-of-weeks check (condition 2) is exactly what catches it.
    lookback_start = AS_OF - timedelta(days=BASE_DETECTION_LOOKBACK_DAYS - 1)
    values = {lookback_start + timedelta(days=d): 500.0 for d in range(7)}
    evidence_weeks_with_load = 1
    assert evidence_weeks_with_load / BASE_DETECTION_LOOKBACK_WEEKS < BASE_DETECTION_MIN_WEEKS_WITH_LOAD_FRACTION
    assert has_established_training_base(values, AS_OF) is False


def test_has_established_training_base_false_for_long_dormant_history():
    # A real, once-consistent history that has since gone completely quiet
    # long enough that none of it falls inside the trailing lookback window
    # any more -- condition 2's breadth check (no logged load in ANY of the
    # trailing BASE_DETECTION_LOOKBACK_WEEKS weeks) correctly refuses this,
    # matching a coach's own read: training that stopped over a year ago is
    # not a live "base" today, no matter how consistent it once was.
    old_training = _consistent_daily_loads(weeks=20, as_of=AS_OF - timedelta(days=400))
    assert has_established_training_base(old_training, AS_OF) is False


def test_has_established_training_base_ignores_days_after_as_of():
    # A future-dated entry (e.g. synced in from elsewhere) must not count
    # toward "real history reaching back far enough" or the breadth check --
    # same "don't borrow from data that doesn't exist yet" convention
    # estimate_hr_rest already uses.
    values = _consistent_daily_loads(weeks=20)
    values[AS_OF + timedelta(days=30)] = 999.0
    assert has_established_training_base(values, AS_OF) is True
    # And evaluated at a point BEFORE that real history existed, it's False --
    # proves the future entry isn't silently pulling the "established" read
    # earlier than the athlete's real history actually supports.
    assert has_established_training_base(values, AS_OF - timedelta(weeks=25)) is False


def test_has_established_training_base_lookback_window_is_derived_from_ctl_time_constant():
    # BASE_DETECTION_LOOKBACK_DAYS must be a real, derived number (per this
    # build's brief), not an arbitrary one -- pin the derivation itself so a
    # future edit can't silently detach the two constants.
    assert BASE_DETECTION_LOOKBACK_DAYS == 2 * CTL_TIME_CONSTANT_DAYS
    assert BASE_DETECTION_LOOKBACK_WEEKS == BASE_DETECTION_LOOKBACK_DAYS // 7
    assert 0.0 < BASE_DETECTION_MIN_WEEKS_WITH_LOAD_FRACTION <= 1.0


# --- Mandatory correctness property #2: event/goal independence -----------------------
#
# has_established_training_base's signature takes ONLY (daily_load_values,
# as_of) -- there is no Event/MacroPlan/goal parameter to even pass in, so
# this property is structurally guaranteed by the function's own shape, not
# merely true by coincidence in one test case. This test proves it directly
# against Andrew's own real test case: the same real athlete history must
# give the same answer whether he's planning toward his cyclocross goal or
# an unrelated December MTB event instead.


def test_has_established_training_base_is_independent_of_which_event_is_being_planned():
    real_history = _consistent_daily_loads(weeks=20)

    # Two structurally different hypothetical goals -- a near-term
    # cyclocross race vs. an unrelated December MTB event -- represented
    # here the only way this function *can* represent them: by calling it
    # from two separate call sites that know nothing about each other, with
    # nothing event-shaped passed through. If the function accepted an
    # event/macro parameter, these two calls could diverge; because it
    # doesn't, they structurally cannot.
    def decide_for_cyclocross_goal():
        # Pretend caller is about to scaffold a macro toward "CX Nationals."
        return has_established_training_base(real_history, AS_OF)

    def decide_for_december_mtb_goal():
        # Pretend caller is about to scaffold a macro toward an unrelated
        # "December MTB Enduro" instead -- same real athlete, same as_of.
        return has_established_training_base(real_history, AS_OF)

    result_cyclocross = decide_for_cyclocross_goal()
    result_december_mtb = decide_for_december_mtb_goal()

    assert result_cyclocross is True
    assert result_december_mtb is True
    assert result_cyclocross == result_december_mtb

    # Same invariant holds when the base is genuinely NOT established --
    # both hypothetical goals must be refused identically, not just agree
    # when the answer happens to be True.
    no_history = {}
    assert has_established_training_base(no_history, AS_OF) == has_established_training_base(
        no_history, AS_OF
    )
    assert has_established_training_base(no_history, AS_OF) is False


# --- wellness_baseline_deviation ------------------------------------------------------


def test_wellness_baseline_deviation_none_when_no_data_at_all():
    result = wellness_baseline_deviation([], date(2026, 7, 28))
    assert result == {"resting_hr_pct_deviation": None, "hrv_pct_deviation": None}


def test_wellness_baseline_deviation_none_when_only_chronic_data_no_recent_acute():
    # Entries exist inside the 28-day chronic window (offsets 10-20 days
    # back) but none inside the most recent 7-day acute window -- must not
    # report a stale/misleading deviation number just because *some*
    # baseline history exists.
    as_of = date(2026, 7, 28)
    entries = [
        make_wellness(date=as_of - timedelta(days=i), resting_hr=50, hrv=60.0)
        for i in range(10, 21)
    ]
    result = wellness_baseline_deviation(entries, as_of)
    assert result == {"resting_hr_pct_deviation": None, "hrv_pct_deviation": None}


def test_wellness_baseline_deviation_resting_hr_elevation_is_positive():
    # 21 older days (offsets 7-27) at RHR=44, most recent 7 days
    # (offsets 0-6) at RHR=60. Chronic window is coupled (includes the
    # acute days), same shape as acute_chronic_ratio:
    #   chronic_mean = (21*44 + 7*60) / 28 = 48
    #   acute_mean = 60
    #   pct_deviation = (60 - 48) / 48 * 100 = +25.0
    as_of = date(2026, 7, 28)
    entries = [
        make_wellness(date=as_of - timedelta(days=i), resting_hr=44, hrv=None)
        for i in range(7, 28)
    ] + [
        make_wellness(date=as_of - timedelta(days=i), resting_hr=60, hrv=None)
        for i in range(0, 7)
    ]
    result = wellness_baseline_deviation(entries, as_of)
    assert result["resting_hr_pct_deviation"] == pytest.approx(25.0)
    # No hrv logged at all -- must stay None independently of resting_hr.
    assert result["hrv_pct_deviation"] is None


def test_wellness_baseline_deviation_hrv_suppression_is_negative():
    # 21 older days (offsets 7-27) at HRV=52.0, most recent 7 days
    # (offsets 0-6) at HRV=36.0:
    #   chronic_mean = (21*52 + 7*36) / 28 = 48
    #   acute_mean = 36
    #   pct_deviation = (36 - 48) / 48 * 100 = -25.0
    as_of = date(2026, 7, 28)
    entries = [
        make_wellness(date=as_of - timedelta(days=i), resting_hr=None, hrv=52.0)
        for i in range(7, 28)
    ] + [
        make_wellness(date=as_of - timedelta(days=i), resting_hr=None, hrv=36.0)
        for i in range(0, 7)
    ]
    result = wellness_baseline_deviation(entries, as_of)
    assert result["hrv_pct_deviation"] == pytest.approx(-25.0)
    assert result["resting_hr_pct_deviation"] is None


def test_wellness_baseline_deviation_near_zero_when_stable():
    as_of = date(2026, 7, 28)
    entries = [
        make_wellness(date=as_of - timedelta(days=i), resting_hr=50, hrv=60.0)
        for i in range(0, 28)
    ]
    result = wellness_baseline_deviation(entries, as_of)
    assert result["resting_hr_pct_deviation"] == pytest.approx(0.0, abs=1e-9)
    assert result["hrv_pct_deviation"] == pytest.approx(0.0, abs=1e-9)


def test_wellness_baseline_deviation_custom_windows_are_respected():
    # Non-default window sizes are honored, not hardcoded to the module
    # constants -- same convention ctl_atl_tsb_series's tests use.
    as_of = date(2026, 7, 10)
    entries = [
        make_wellness(date=as_of - timedelta(days=i), resting_hr=40, hrv=None)
        for i in range(1, 9)
    ] + [
        make_wellness(date=as_of, resting_hr=50, hrv=None),
    ]
    result = wellness_baseline_deviation(entries, as_of, acute_window_days=1, chronic_window_days=9)
    # chronic_mean = (8*40 + 50) / 9 = 41.111...; acute_mean = 50.
    expected_chronic = (8 * 40 + 50) / 9
    expected = (50 - expected_chronic) / expected_chronic * 100
    assert result["resting_hr_pct_deviation"] == pytest.approx(expected)


def test_wellness_baseline_deviation_default_windows_match_acwr_windows():
    # Documented as a deliberate consistency choice with acute_chronic_ratio,
    # not independent tuning -- see load.py's module comment.
    assert WELLNESS_BASELINE_ACUTE_WINDOW_DAYS == 7
    assert WELLNESS_BASELINE_CHRONIC_WINDOW_DAYS == 28


# --- compliance ----------------------------------------------------------------------


def test_compliance_100_pct_when_exact_match():
    planned = [make_session(distance_m=5000)]
    workouts = [make_workout(distance_m=5000)]
    assert compliance(planned, workouts) == pytest.approx(100.0)


def test_compliance_below_100_when_under_delivered():
    planned = [make_session(distance_m=10000)]
    workouts = [make_workout(distance_m=5000)]
    assert compliance(planned, workouts) == pytest.approx(50.0)


def test_compliance_can_exceed_100_when_over_delivered():
    planned = [make_session(distance_m=5000)]
    workouts = [make_workout(distance_m=7500)]
    assert compliance(planned, workouts) == pytest.approx(150.0)


def test_compliance_none_when_nothing_planned():
    # Changed from the original 0.0 (multi-sport-unlock build): "nothing
    # swim-related planned" must not read as "0% compliant" -- that reading
    # is what breaks a non-swim athlete the moment compliance is surfaced.
    assert compliance([], [make_workout(distance_m=5000)]) is None


def test_compliance_none_when_only_non_swim_sessions_planned():
    planned = [make_session(distance_m=None, sport="strength", duration_min=45.0)]
    workouts = [make_workout(distance_m=5000)]
    assert compliance(planned, workouts) is None


def test_compliance_ignores_non_swim_sessions_and_workouts():
    planned = [
        make_session(distance_m=5000, sport="swim_pool"),
        make_session(distance_m=None, sport="strength", duration_min=45.0),
    ]
    workouts = [
        make_workout(distance_m=5000, sport="swim_pool"),
        make_workout(distance_m=0, sport="strength", duration_min=45.0),
    ]
    assert compliance(planned, workouts) == pytest.approx(100.0)


# --- compliance_by_load ----------------------------------------------------------


def test_compliance_by_load_100_pct_when_exact_match():
    athlete = make_athlete()
    planned = [make_session(intensity={"zone": "Z2", "anchor": "css_pace"}, duration_min=60.0)]
    workouts = [make_workout(sport="strength", rpe=5, duration_min=60.0)]
    # planned: 60 * ZONE_ASSUMED_RPE["Z2"]; actual (sRPE, rpe set): 60 * 5.
    # Only equal if ZONE_ASSUMED_RPE["Z2"] == 5 -- assert against the real
    # target function instead of hardcoding that coincidence.
    target_au = session_target_load_au(planned[0], athlete)
    actual_au = session_load(workouts[0]).value
    result = compliance_by_load(planned, workouts, athlete)
    assert result == pytest.approx(actual_au / target_au * 100)


def test_compliance_by_load_below_100_when_under_delivered():
    athlete = make_athlete()
    planned = [
        make_session(intensity={"zone": "Z3", "anchor": "css_pace"}, duration_min=120.0),
    ]
    workouts = [make_workout(sport="strength", rpe=3, duration_min=30.0)]
    target_au = session_target_load_au(planned[0], athlete)
    actual_au = session_load(workouts[0]).value
    assert actual_au < target_au
    result = compliance_by_load(planned, workouts, athlete)
    assert result == pytest.approx(actual_au / target_au * 100)
    assert result < 100.0


def test_compliance_by_load_none_when_nothing_planned():
    athlete = make_athlete()
    assert compliance_by_load([], [make_workout(rpe=5)], athlete) is None


def test_compliance_by_load_includes_non_swim_sessions_unlike_distance_compliance():
    # Unlike compliance()'s {swim_pool, swim_ow} allowlist, load-based
    # compliance has no sport filter -- every session/workout carries a real
    # load projection regardless of sport.
    athlete = make_athlete()
    planned = [make_session(sport="strength", intensity={}, duration_min=45.0)]
    workouts = [make_workout(sport="strength", rpe=6, duration_min=45.0)]
    target_au = session_target_load_au(planned[0], athlete)
    actual_au = session_load(workouts[0]).value
    result = compliance_by_load(planned, workouts, athlete)
    assert result == pytest.approx(actual_au / target_au * 100)


# --- compute_compliance (swim vs. non-swim dispatch) ------------------------------


def test_compute_compliance_dispatches_to_distance_compliance_when_swim_primary():
    athlete = make_athlete()
    planned = [make_session(distance_m=5000, sport="swim_pool")]
    workouts = [make_workout(distance_m=5000, sport="swim_pool")]
    assert compute_compliance(planned, workouts, athlete) == pytest.approx(
        compliance(planned, workouts)
    )


def test_compute_compliance_dispatches_to_load_compliance_when_not_swim_primary():
    athlete = make_athlete()
    planned = [make_session(sport="strength", intensity={}, duration_min=45.0)]
    workouts = [make_workout(sport="strength", rpe=6, duration_min=45.0)]
    assert compute_compliance(planned, workouts, athlete) == pytest.approx(
        compliance_by_load(planned, workouts, athlete)
    )


def test_compute_compliance_none_when_nothing_planned_either_path():
    athlete = make_athlete()
    assert compute_compliance([], [make_workout(distance_m=5000)], athlete) is None


# --- session_target_load_au ------------------------------------------------------


@pytest.mark.parametrize(
    "zone,expected_rpe",
    [
        ("Z1", 2),
        ("Z2", 4),
        ("Z3", 6),
        ("Z4", 8),
        ("Z5", 9),
    ],
)
def test_session_target_load_au_uses_zone_assumed_rpe(zone, expected_rpe):
    athlete = make_athlete()
    session = make_session(duration_min=60.0, intensity={"zone": zone, "anchor": "css_pace"})
    assert ZONE_ASSUMED_RPE[zone] == expected_rpe
    result = session_target_load_au(session, athlete)
    assert result == pytest.approx(60.0 * expected_rpe)


def test_session_target_load_au_no_zone_falls_back_to_flat_constant():
    athlete = make_athlete()
    session = make_session(duration_min=45.0, intensity={"anchor": "rpe"})
    result = session_target_load_au(session, athlete)
    assert result == pytest.approx(45.0 * DURATION_ONLY_ASSUMED_INTENSITY)


def test_session_target_load_au_unrecognized_zone_falls_back_to_flat_constant():
    athlete = make_athlete()
    # Not a real zone label -- defensive, shouldn't happen given Session's
    # own `_validate_intensity` validator, but the .get() fallback should
    # still hold rather than raising a KeyError.
    session = make_session(duration_min=30.0, intensity={"anchor": "rpe"})
    session.intensity["zone"] = None
    result = session_target_load_au(session, athlete)
    assert result == pytest.approx(30.0 * DURATION_ONLY_ASSUMED_INTENSITY)


def test_session_target_load_au_always_positive():
    athlete = make_athlete()
    for zone in ("Z1", "Z2", "Z3", "Z4", "Z5", None):
        intensity = {"anchor": "rpe"}
        if zone is not None:
            intensity["zone"] = zone
        session = make_session(duration_min=20.0, intensity=intensity)
        assert session_target_load_au(session, athlete) > 0


# --- threshold-history build: load.py behavior is completely unchanged -----


def test_recent_tss_per_hour_computes_median_ratio_over_the_trailing_window():
    # engine/red-team-taper-gate: plan_check.check_macro's estimate for an
    # hours-only MacroWeek. sRPE tier (`duration_min * rpe`) with no
    # lthr_bpm set is a no-op refinement, so the ratio is exactly
    # `60 * rpe` AU/hour -- deterministic, easy to hand-verify.
    as_of = date(2026, 7, 20)  # a Monday
    workouts = [
        make_workout(date=date(2026, 7, 6), duration_min=60.0, rpe=6),  # 360 AU/h
        make_workout(date=date(2026, 7, 13), duration_min=30.0, rpe=4),  # 240 AU/h
        make_workout(date=date(2026, 7, 20), duration_min=90.0, rpe=8),  # 480 AU/h
    ]
    rate = recent_tss_per_hour(workouts, as_of, athlete=make_athlete())
    assert rate == pytest.approx(360.0)  # median of [240, 360, 480]


def test_recent_tss_per_hour_ignores_workouts_outside_the_lookback_window():
    as_of = date(2026, 7, 20)
    in_window = make_workout(date=date(2026, 7, 20), duration_min=60.0, rpe=6)  # 360 AU/h
    long_ago = make_workout(date=date(2024, 1, 1), duration_min=60.0, rpe=2)  # 120 AU/h, outside 12wk window
    rate = recent_tss_per_hour([in_window, long_ago], as_of, athlete=make_athlete(), weeks=12)
    assert rate == pytest.approx(360.0)


def test_recent_tss_per_hour_returns_none_with_no_usable_workouts():
    as_of = date(2026, 7, 20)
    assert recent_tss_per_hour([], as_of, athlete=make_athlete()) is None
    outside_window = make_workout(date=date(2020, 1, 1), duration_min=60.0, rpe=6)
    assert recent_tss_per_hour([outside_window], as_of, athlete=make_athlete()) is None


def test_load_module_has_no_threshold_record_dependency():
    # Same regression guard as test_zones.py's own -- load.py's TRIMP/TSS
    # math reads Athlete.lthr_bpm/ftp_watts (the already-existing resolved
    # fields) directly, never ThresholdRecord history. This build is
    # additive-only: an athlete with zero ThresholdRecord entries on file
    # (every real athlete's state immediately after this ships) must
    # compute identical load numbers to before this build existed.
    import inspect

    import swim_coach.load as load_mod

    source = inspect.getsource(load_mod)
    assert "ThresholdRecord" not in source
    assert "threshold_record" not in source


# --- training_trend ----------------------------------------------------------

TREND_TODAY = date(2027, 1, 2)  # a Saturday; its Monday is 2026-12-28


def _trend_workouts(weekly_hours: list[float], sport: str = "bike") -> list:
    """One workout per week, oldest first, the last entry being the last COMPLETE week."""
    last = date(2026, 12, 21)
    return [
        make_workout(date=last - timedelta(weeks=len(weekly_hours) - 1 - i), sport=sport, distance_m=0, duration_min=h * 60)
        for i, h in enumerate(weekly_hours) if h > 0
    ]


def _trend(workouts):
    return load_module.training_trend(workouts, load_module.daily_loads(workouts), TREND_TODAY)


def test_training_trend_keeps_the_season_level_through_a_light_spell():
    trend = _trend(_trend_workouts([7.0] * 14 + [2.0] * 5))
    assert trend.sustained_hours_per_week == pytest.approx(7.0)
    assert trend.blocks[-1].hours_per_week == pytest.approx(2.0)
    assert trend.peak_ctl > trend.current_ctl


def test_training_trend_sustained_level_ignores_one_huge_week():
    assert _trend(_trend_workouts([7.0] * 6 + [21.0] + [7.0] * 6)).sustained_hours_per_week == pytest.approx(7.0)


def test_training_trend_leaves_out_the_current_week_and_recovery():
    workouts = _trend_workouts([6.0] * 12)
    workouts.append(make_workout(date=TREND_TODAY, sport="bike", distance_m=0, duration_min=600))
    workouts.append(make_workout(date=date(2026, 12, 22), sport="recovery", distance_m=0, duration_min=600))
    trend = _trend(workouts)
    assert trend.blocks[-1].hours_per_week == pytest.approx(6.0)
    assert trend.blocks[-1].end == date(2026, 12, 27)


def test_training_trend_short_or_empty_history_is_honest():
    assert _trend([]) is None
    short = _trend(_trend_workouts([5.0] * 3))
    assert short.sustained_hours_per_week is None and len(short.blocks) == 1


def test_training_trend_counts_empty_weeks_as_zero():
    assert _trend(_trend_workouts([8.0, 0.0, 0.0, 0.0])).blocks[-1].hours_per_week == pytest.approx(2.0)
