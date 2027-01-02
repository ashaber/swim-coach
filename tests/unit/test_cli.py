"""Tests for swim_coach.cli.

Drives `main([...])` directly against a tmp_path base dir. No LLM calls, no
network, no subprocess -- just argparse + FileStore + models.
"""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
import yaml

from swim_coach.cli import main, parse_time_to_s
from swim_coach.load import ZONE_ASSUMED_RPE
from swim_coach.models import (
    AllowedEmail,
    HealthStatus,
    Session,
    ThresholdRecord,
    Wellness,
    WeekPlan,
    Workout,
)
from pathlib import Path
FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _no_database_url_env(monkeypatch):
    """Guarantee every CLI test is isolated from any real DATABASE_URL/
    STORE_BACKEND exported in the host/CI shell -- otherwise a dev machine
    or runner with Supabase creds set in the environment would silently
    route these tests at a real database instead of the tmp_path FileStore
    they're built around."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("STORE_BACKEND", raising=False)


def _run(base_dir, *args):
    return main(["--base-dir", str(base_dir), *args])


def _out(capsys):
    return json.loads(capsys.readouterr().out.strip())


# --- parse_time_to_s -----------------------------------------------------------


def test_parse_time_to_s_mm_ss():
    assert parse_time_to_s("5:40") == 340.0


def test_parse_time_to_s_plain_seconds():
    assert parse_time_to_s("340") == 340.0


def test_parse_time_to_s_mm_ss_fractional():
    assert parse_time_to_s("1:05.5") == 65.5


# --- validate --------------------------------------------------------------------


def test_validate_success_reports_counts(athlete_tree, capsys):
    code = _run(athlete_tree["base_dir"], "validate", "--athlete", athlete_tree["slug"])
    assert code == 0
    result = _out(capsys)
    assert result["athlete"] == athlete_tree["slug"]
    assert result["counts"]["events"] == 1
    assert result["counts"]["macro"] == 0
    assert result["counts"]["weeks"] == 0
    assert result["counts"]["workouts"] == 0
    assert result["counts"]["wellness"] == 0
    assert result["counts"]["health_status"] == 0


def test_validate_missing_athlete_returns_1(tmp_path, capsys):
    code = _run(tmp_path, "validate", "--athlete", "nobody")
    assert code == 1
    result = _out(capsys)
    assert "error" in result
    assert "file" in result


def test_validate_reports_bad_workout_file_with_path(athlete_tree, capsys):
    workouts_dir = athlete_tree["base_dir"] / athlete_tree["slug"] / "logs" / "workouts"
    workouts_dir.mkdir(parents=True, exist_ok=True)
    bad_path = workouts_dir / "2026-01-01-swim_pool-badbad12.yaml"
    bad_path.write_text(yaml.safe_dump({"not": "a valid workout"}), encoding="utf-8")

    code = _run(athlete_tree["base_dir"], "validate", "--athlete", athlete_tree["slug"])
    assert code == 1
    result = _out(capsys)
    assert "error" in result
    assert str(bad_path) == result["file"]


def test_validate_counts_workouts_and_wellness(athlete_tree, capsys):
    store = athlete_tree["store"]
    slug = athlete_tree["slug"]
    workout = Workout(
        id=uuid.uuid4(),
        athlete_id=athlete_tree["athlete"].id,
        date=date(2026, 1, 6),
        sport="swim_pool",
        source="manual",
        distance_m=3000,
        duration_min=60.0,
    )
    store.save_workout(slug, workout)

    code = _run(athlete_tree["base_dir"], "validate", "--athlete", slug)
    assert code == 0
    result = _out(capsys)
    assert result["counts"]["workouts"] == 1


def test_validate_counts_health_status(athlete_tree, capsys):
    store = athlete_tree["store"]
    slug = athlete_tree["slug"]
    entry = HealthStatus(
        id=uuid.uuid4(),
        athlete_id=athlete_tree["athlete"].id,
        reported_at=datetime(2026, 1, 6, tzinfo=timezone.utc),
        reported_by="athlete",
        source="self_reported",
        description="shoulder pain",
        restriction="light_only",
    )
    store.save_health_status(slug, entry)

    code = _run(athlete_tree["base_dir"], "validate", "--athlete", slug)
    assert code == 0
    result = _out(capsys)
    assert result["counts"]["health_status"] == 1


def test_validate_reports_bad_health_status_file_with_path(athlete_tree, capsys):
    directory = athlete_tree["base_dir"] / athlete_tree["slug"] / "logs" / "health-status"
    directory.mkdir(parents=True, exist_ok=True)
    bad_path = directory / "2026-01-01-badbad12.yaml"
    bad_path.write_text(yaml.safe_dump({"not": "a valid health status"}), encoding="utf-8")

    code = _run(athlete_tree["base_dir"], "validate", "--athlete", athlete_tree["slug"])
    assert code == 1
    result = _out(capsys)
    assert "error" in result
    assert str(bad_path) == result["file"]


def test_validate_counts_threshold_records(athlete_tree, capsys):
    store = athlete_tree["store"]
    slug = athlete_tree["slug"]
    entry = ThresholdRecord(
        id=uuid.uuid4(),
        athlete_id=athlete_tree["athlete"].id,
        sport="bike",
        metric="ftp_watts",
        value=263.0,
        measured_at=date(2026, 9, 1),
        source="ramp_test",
    )
    store.save_threshold_record(slug, entry)

    code = _run(athlete_tree["base_dir"], "validate", "--athlete", slug)
    assert code == 0
    result = _out(capsys)
    assert result["counts"]["threshold_records"] == 1


def test_validate_reports_bad_threshold_record_file_with_path(athlete_tree, capsys):
    directory = athlete_tree["base_dir"] / athlete_tree["slug"] / "logs" / "threshold-records"
    directory.mkdir(parents=True, exist_ok=True)
    bad_path = directory / "2026-01-01-badbad12.yaml"
    bad_path.write_text(yaml.safe_dump({"not": "a valid threshold record"}), encoding="utf-8")

    code = _run(athlete_tree["base_dir"], "validate", "--athlete", athlete_tree["slug"])
    assert code == 1
    result = _out(capsys)
    assert "error" in result
    assert str(bad_path) == result["file"]


# --- zones -----------------------------------------------------------------------


def test_zones_without_test_times_uses_profile_css(athlete_tree, capsys):
    code = _run(athlete_tree["base_dir"], "zones", "--athlete", athlete_tree["slug"])
    assert code == 0
    result = _out(capsys)
    assert result["css_pace_s_per_100m"] == 95.0
    assert set(result["zones"].keys()) == {"Z1", "Z2", "Z3", "Z4", "Z5"}


def test_zones_with_test_times_computes_css(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "zones",
        "--athlete",
        athlete_tree["slug"],
        "--test-400",
        "6:40",
        "--test-200",
        "2:55",
    )
    assert code == 0
    result = _out(capsys)
    assert result["css_pace_s_per_100m"] == 112.5


def test_zones_requires_both_test_times_together(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"], "zones", "--athlete", athlete_tree["slug"], "--test-400", "6:40"
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_zones_write_persists_to_profile(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "zones",
        "--athlete",
        athlete_tree["slug"],
        "--test-400",
        "6:40",
        "--test-200",
        "2:55",
        "--write",
    )
    assert code == 0
    reloaded = athlete_tree["store"].load_athlete(athlete_tree["slug"])
    assert reloaded.css_pace_s_per_100m == 112.5
    assert reloaded.zones is not None
    assert set(reloaded.zones.keys()) == {"Z1", "Z2", "Z3", "Z4", "Z5"}


# --- scaffold-macro ----------------------------------------------------------------


def test_scaffold_macro_creates_macro_file_matching_by_name(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "scaffold-macro",
        "--athlete",
        athlete_tree["slug"],
        "--event",
        "catalina channel",
        "--current-volume",
        "6000",
    )
    assert code == 0
    result = _out(capsys)
    assert len(result["blocks"]) == 4
    macro_path = athlete_tree["base_dir"] / athlete_tree["slug"] / "plan" / "macro.yaml"
    assert macro_path.exists()


def test_scaffold_macro_matches_event_by_id_prefix(athlete_tree, capsys):
    id_prefix = str(athlete_tree["event"].id)[:8]
    code = _run(
        athlete_tree["base_dir"],
        "scaffold-macro",
        "--athlete",
        athlete_tree["slug"],
        "--event",
        id_prefix,
        "--current-volume",
        "6000",
    )
    assert code == 0


def test_scaffold_macro_missing_current_volume_errors(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "scaffold-macro",
        "--athlete",
        athlete_tree["slug"],
        "--event",
        "catalina channel",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_scaffold_macro_unknown_event_errors(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "scaffold-macro",
        "--athlete",
        athlete_tree["slug"],
        "--event",
        "does not exist",
        "--current-volume",
        "6000",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_scaffold_macro_too_short_runway_errors(athlete_tree, capsys):
    store = athlete_tree["store"]
    slug = athlete_tree["slug"]
    events = store.load_events(slug)
    events[0].event_date = date.today() + timedelta(weeks=5)
    store.save_events(slug, events)

    code = _run(
        athlete_tree["base_dir"],
        "scaffold-macro",
        "--athlete",
        slug,
        "--event",
        "catalina channel",
        "--current-volume",
        "6000",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


# --- plan-week ---------------------------------------------------------------------


def _scaffold(athlete_tree, capsys):
    _run(
        athlete_tree["base_dir"],
        "scaffold-macro",
        "--athlete",
        athlete_tree["slug"],
        "--event",
        "catalina channel",
        "--current-volume",
        "6000",
    )
    capsys.readouterr()  # drain
    macro = athlete_tree["store"].load_macro(athlete_tree["slug"])
    return macro


def _iso_week(d: date) -> str:
    year, week, _ = d.isocalendar()
    return f"{year}-W{week:02d}"


def test_plan_week_without_macro_errors(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "plan-week",
        "--athlete",
        athlete_tree["slug"],
        "--week",
        "2026-W01",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_plan_week_generates_and_saves(athlete_tree, capsys):
    macro = _scaffold(athlete_tree, capsys)
    week_start = macro.blocks[0].start_date
    iso_week = _iso_week(week_start)

    code = _run(
        athlete_tree["base_dir"], "plan-week", "--athlete", athlete_tree["slug"], "--week", iso_week
    )
    assert code == 0
    result = _out(capsys)
    assert result["iso_week"] == iso_week
    assert len(result["sessions"]) > 0

    week_path = (
        athlete_tree["base_dir"] / athlete_tree["slug"] / "plan" / "weeks" / f"{iso_week}.yaml"
    )
    assert week_path.exists()


def test_plan_week_invalid_iso_week_format_errors(athlete_tree, capsys):
    _scaffold(athlete_tree, capsys)
    code = _run(
        athlete_tree["base_dir"], "plan-week", "--athlete", athlete_tree["slug"], "--week", "nope"
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_plan_week_refuses_overwrite_without_force(athlete_tree, capsys):
    macro = _scaffold(athlete_tree, capsys)
    week_start = macro.blocks[0].start_date
    iso_week = _iso_week(week_start)

    _run(athlete_tree["base_dir"], "plan-week", "--athlete", athlete_tree["slug"], "--week", iso_week)
    capsys.readouterr()

    code = _run(
        athlete_tree["base_dir"], "plan-week", "--athlete", athlete_tree["slug"], "--week", iso_week
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result

    code = _run(
        athlete_tree["base_dir"],
        "plan-week",
        "--athlete",
        athlete_tree["slug"],
        "--week",
        iso_week,
        "--force",
    )
    assert code == 0


# --- summarize ---------------------------------------------------------------------


def test_summarize_reports_compact_rollup(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    store = athlete_tree["store"]
    athlete = athlete_tree["athlete"]
    as_of = date(2026, 2, 2)  # a Monday

    store.save_workout(
        slug,
        Workout(
            id=uuid.uuid4(),
            athlete_id=athlete.id,
            date=as_of - timedelta(days=1),
            sport="swim_pool",
            source="manual",
            distance_m=3000,
            duration_min=60.0,
            rpe=5,
        ),
    )
    store.save_wellness(
        slug,
        Wellness(
            id=uuid.uuid4(),
            athlete_id=athlete.id,
            date=as_of - timedelta(days=1),
            sleep_quality=4,
            sleep_hours=7.5,
            stress=2,
            soreness=2,
            motivation=4,
        ),
    )

    code = _run(
        athlete_tree["base_dir"],
        "summarize",
        "--athlete",
        slug,
        "--weeks",
        "4",
        "--as-of",
        as_of.isoformat(),
    )
    assert code == 0
    result = _out(capsys)
    assert result["athlete"] == slug
    assert result["as_of"] == as_of.isoformat()
    assert result["weeks"] == 4
    assert len(result["volume_m"]) == 4
    assert result["srpe_load_by_day"]
    assert "load_ratio_7d_28d" in result
    assert "monotony" in result
    assert len(result["wellness_trend"]) == 1
    assert result["wellness_trend"][0][0] == (as_of - timedelta(days=1)).isoformat()


def test_summarize_missing_athlete_returns_1(tmp_path, capsys):
    code = _run(tmp_path, "summarize", "--athlete", "nobody")
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_summarize_defaults_weeks_to_four(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "summarize",
        "--athlete",
        athlete_tree["slug"],
        "--as-of",
        "2026-02-02",
    )
    assert code == 0
    result = _out(capsys)
    assert result["weeks"] == 4


# --- adapt ---------------------------------------------------------------------------


def test_adapt_generates_draft_week_and_saves(athlete_tree, capsys):
    macro = _scaffold(athlete_tree, capsys)
    slug = athlete_tree["slug"]
    week1_start = macro.blocks[0].start_date
    week1_iso = _iso_week(week1_start)

    code = _run(athlete_tree["base_dir"], "plan-week", "--athlete", slug, "--week", week1_iso)
    assert code == 0
    capsys.readouterr()

    week2_start = week1_start + timedelta(weeks=1)
    week2_iso = _iso_week(week2_start)

    code = _run(athlete_tree["base_dir"], "adapt", "--athlete", slug, "--week", week2_iso)
    assert code == 0
    result = _out(capsys)
    assert result["athlete"] == slug
    assert result["iso_week"] == week2_iso
    assert result["draft"] is True
    assert result["rationale"]["action"] in ("cut", "repeat", "hold", "advance")

    saved = athlete_tree["store"].load_week(slug, week2_iso)
    assert saved.draft is True
    assert saved.adaptation_rationale is not None


def test_adapt_without_macro_errors(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"], "adapt", "--athlete", athlete_tree["slug"], "--week", "2026-W02"
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_adapt_without_current_week_errors(athlete_tree, capsys):
    macro = _scaffold(athlete_tree, capsys)
    week1_start = macro.blocks[0].start_date
    week2_start = week1_start + timedelta(weeks=1)
    week2_iso = _iso_week(week2_start)

    # No plan-week was ever run for week1 -- adapt has nothing to adapt from.
    code = _run(athlete_tree["base_dir"], "adapt", "--athlete", athlete_tree["slug"], "--week", week2_iso)
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_adapt_refuses_overwrite_without_force(athlete_tree, capsys):
    macro = _scaffold(athlete_tree, capsys)
    slug = athlete_tree["slug"]
    week1_start = macro.blocks[0].start_date
    week1_iso = _iso_week(week1_start)
    _run(athlete_tree["base_dir"], "plan-week", "--athlete", slug, "--week", week1_iso)
    capsys.readouterr()

    week2_start = week1_start + timedelta(weeks=1)
    week2_iso = _iso_week(week2_start)

    # First adapt run creates a draft week2.
    code = _run(athlete_tree["base_dir"], "adapt", "--athlete", slug, "--week", week2_iso)
    assert code == 0
    capsys.readouterr()

    # Finalize it (non-draft) by running plan-week --force over it.
    _run(athlete_tree["base_dir"], "plan-week", "--athlete", slug, "--week", week2_iso, "--force")
    capsys.readouterr()

    code = _run(athlete_tree["base_dir"], "adapt", "--athlete", slug, "--week", week2_iso)
    assert code == 1
    result = _out(capsys)
    assert "error" in result

    code = _run(
        athlete_tree["base_dir"], "adapt", "--athlete", slug, "--week", week2_iso, "--force"
    )
    assert code == 0


def test_plan_week_uses_event_format_from_events_yaml(athlete_tree, capsys):
    # The fixture event defaults to event_format="single_day"; flip it to
    # multi_day_stage and confirm plan-week picks that up from events.yaml
    # (via the macro's event_id) rather than hard-defaulting to single_day.
    store = athlete_tree["store"]
    slug = athlete_tree["slug"]
    events = store.load_events(slug)
    events[0].event_format = "multi_day_stage"
    store.save_events(slug, events)

    macro = _scaffold(athlete_tree, capsys)
    week_start = macro.blocks[0].start_date
    iso_week = _iso_week(week_start)

    code = _run(
        athlete_tree["base_dir"], "plan-week", "--athlete", slug, "--week", iso_week
    )
    assert code == 0
    capsys.readouterr()
    week = store.load_week(slug, iso_week)
    long_swims = [s for s in week.sessions if s.sport == "swim_ow"]
    assert {s.date.weekday() for s in long_swims} == {5, 6}


# --- parse-coach-text ----------------------------------------------------------------


def test_parse_coach_text_saves_verbatim_and_prints_parse(athlete_tree, capsys, tmp_path):
    coach_text_file = tmp_path / "coach_text.txt"
    coach_text_file.write_text("8x100 @ 1:40\n300 warm up\n", encoding="utf-8")

    code = _run(
        athlete_tree["base_dir"],
        "parse-coach-text",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(coach_text_file),
        "--date",
        "2026-02-01",
    )
    assert code == 0
    result = _out(capsys)
    assert result["athlete"] == athlete_tree["slug"]
    assert result["total_distance_m"] == 1100
    assert result["unparsed_lines"] == []
    assert len(result["sets"]) == 2

    saved_path = (
        athlete_tree["base_dir"] / athlete_tree["slug"] / "logs" / "coach-texts" / "2026-02-01.md"
    )
    assert saved_path.exists()
    assert saved_path.read_text(encoding="utf-8") == "8x100 @ 1:40\n300 warm up\n"


def test_parse_coach_text_refuses_silent_overwrite(athlete_tree, capsys, tmp_path):
    coach_text_file = tmp_path / "coach_text.txt"
    coach_text_file.write_text("8x100 @ 1:40\n", encoding="utf-8")

    _run(
        athlete_tree["base_dir"],
        "parse-coach-text",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(coach_text_file),
        "--date",
        "2026-02-01",
    )
    capsys.readouterr()

    code = _run(
        athlete_tree["base_dir"],
        "parse-coach-text",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(coach_text_file),
        "--date",
        "2026-02-01",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result

    code = _run(
        athlete_tree["base_dir"],
        "parse-coach-text",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(coach_text_file),
        "--date",
        "2026-02-01",
        "--force",
    )
    assert code == 0


def test_parse_coach_text_missing_file_errors(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "parse-coach-text",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        "/no/such/file.txt",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_parse_coach_text_defaults_date_to_today(athlete_tree, capsys, tmp_path):
    coach_text_file = tmp_path / "coach_text.txt"
    coach_text_file.write_text("1 x 100 Freestyle\n", encoding="utf-8")

    code = _run(
        athlete_tree["base_dir"],
        "parse-coach-text",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(coach_text_file),
    )
    assert code == 0
    saved_path = (
        athlete_tree["base_dir"]
        / athlete_tree["slug"]
        / "logs"
        / "coach-texts"
        / f"{date.today().isoformat()}.md"
    )
    assert saved_path.exists()


# --- ingest ------------------------------------------------------------------------------


def test_ingest_tcx_prints_draft_without_saving(athlete_tree, capsys):
    tcx_path = FIXTURES_DIR / "tcx" / "sample_pool_swim.tcx"
    code = _run(
        athlete_tree["base_dir"], "ingest", "--athlete", athlete_tree["slug"], "--file", str(tcx_path)
    )
    assert code == 0
    result = _out(capsys)
    assert result["source"] == "tcx"
    assert result["distance_m"] == 600
    assert result["saved"] is False

    workouts_dir = athlete_tree["base_dir"] / athlete_tree["slug"] / "logs" / "workouts"
    assert not workouts_dir.exists() or list(workouts_dir.glob("*.yaml")) == []


def test_ingest_csv_with_save_persists_workout(athlete_tree, capsys):
    csv_path = FIXTURES_DIR / "csv" / "sample_garmin_export.csv"
    code = _run(
        athlete_tree["base_dir"],
        "ingest",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(csv_path),
        "--rpe",
        "6",
        "--save",
    )
    assert code == 0
    result = _out(capsys)
    assert result["saved"] is True
    assert "workout_id" in result

    workouts = athlete_tree["store"].list_workouts(athlete_tree["slug"])
    assert len(workouts) == 1
    assert workouts[0].source == "csv"
    assert workouts[0].distance_m == 2500
    assert workouts[0].rpe == 6
    assert workouts[0].athlete_id == athlete_tree["athlete"].id


def test_ingest_save_fills_the_athletes_usual_discipline(athlete_tree, capsys):
    store, slug = athlete_tree["store"], athlete_tree["slug"]
    athlete = store.load_athlete(slug)
    athlete.sports, athlete.disciplines = ["xc_ski"], {"xc_ski": ["skate"]}
    store.save_athlete(athlete)
    fit = FIXTURES_DIR / "fit" / "real_xc_ski_flat.fit"  # the device did not say skate or classic

    assert _run(athlete_tree["base_dir"], "ingest", "--athlete", slug, "--file", str(fit), "--save") == 0

    assert _out(capsys)["discipline"] == "skate"
    assert [w.discipline for w in store.list_workouts(slug)] == ["skate"]


def test_ingest_overrides_date_and_sport(athlete_tree, capsys):
    csv_path = FIXTURES_DIR / "csv" / "sample_garmin_export.csv"
    code = _run(
        athlete_tree["base_dir"],
        "ingest",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(csv_path),
        "--date",
        "2026-05-05",
        "--sport",
        "swim_ow",
    )
    assert code == 0
    result = _out(capsys)
    assert result["date"] == "2026-05-05"
    assert result["sport"] == "swim_ow"


def test_ingest_unsupported_extension_errors(athlete_tree, capsys, tmp_path):
    bogus = tmp_path / "workout.json"
    bogus.write_text("{}", encoding="utf-8")
    code = _run(
        athlete_tree["base_dir"], "ingest", "--athlete", athlete_tree["slug"], "--file", str(bogus)
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_ingest_missing_file_errors(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "ingest",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        "/no/such/file.tcx",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_ingest_invalid_rpe_errors_on_save(athlete_tree, capsys):
    csv_path = FIXTURES_DIR / "csv" / "sample_garmin_export.csv"
    code = _run(
        athlete_tree["base_dir"],
        "ingest",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(csv_path),
        "--rpe",
        "99",
        "--save",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result

    # No orphaned raw-file copy or files/ dir left behind on a failed save.
    files_dir = athlete_tree["base_dir"] / athlete_tree["slug"] / "logs" / "files"
    assert not files_dir.exists() or list(files_dir.glob("*")) == []


# --- ingest .fit + analyze (.fit workout-analytics Slice 1) --------------------------

FIT_KAYAK = FIXTURES_DIR / "fit" / "real_kayak.fit"
FIT_POOL = FIXTURES_DIR / "fit" / "real_swim.fit"


def test_ingest_fit_with_save_copies_raw_file_and_computes_analytics(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "ingest",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(FIT_KAYAK),
        "--save",
    )
    assert code == 0
    result = _out(capsys)
    assert result["saved"] is True
    assert "series" not in result  # never dumped to stdout

    raw_ref = Path(result["raw_ref"])
    assert raw_ref.exists()
    assert raw_ref == (
        athlete_tree["base_dir"] / athlete_tree["slug"] / "logs" / "files" / FIT_KAYAK.name
    )

    series_ref = Path(result["series_ref"])
    assert series_ref.exists()
    import json as _json

    series = _json.loads(series_ref.read_text(encoding="utf-8"))
    assert "hr" in series
    assert len(series["t_s"]) > 4000

    assert result["analytics"]["pause_count"] == 0
    assert "summary" in result

    workouts = athlete_tree["store"].list_workouts(athlete_tree["slug"])
    assert len(workouts) == 1
    saved = workouts[0]
    assert saved.sport == "cross_train"
    assert saved.avg_hr is not None
    assert saved.series_ref == result["series_ref"]
    assert saved.analytics is not None


def test_ingest_fit_pool_swim_has_lengths_and_no_sidecar(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "ingest",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(FIT_POOL),
        "--save",
    )
    assert code == 0
    result = _out(capsys)
    assert result["saved"] is True
    assert result["series_ref"] is None

    workouts = athlete_tree["store"].list_workouts(athlete_tree["slug"])
    assert len(workouts) == 1
    saved = workouts[0]
    assert len(saved.lengths) == 71
    assert saved.avg_hr is None
    assert saved.series_ref is None


def test_ingest_fit_without_save_does_not_copy_raw_file(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "ingest",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(FIT_KAYAK),
    )
    assert code == 0
    result = _out(capsys)
    assert result["saved"] is False
    assert "series" not in result

    files_dir = athlete_tree["base_dir"] / athlete_tree["slug"] / "logs" / "files"
    assert not files_dir.exists()


def _ingest_fit(athlete_tree, capsys, fit_path):
    code = _run(
        athlete_tree["base_dir"],
        "ingest",
        "--athlete",
        athlete_tree["slug"],
        "--file",
        str(fit_path),
        "--save",
    )
    assert code == 0
    result = _out(capsys)
    return result["workout_id"]


def test_analyze_all_recomputes_and_updates_existing_workout(athlete_tree, capsys):
    workout_id = _ingest_fit(athlete_tree, capsys, FIT_KAYAK)
    capsys.readouterr()

    # Blow away the analytics-derived fields to prove --all actually
    # recomputes rather than trivially matching what's already there.
    store = athlete_tree["store"]
    slug = athlete_tree["slug"]
    workout = next(w for w in store.list_workouts(slug) if str(w.id) == workout_id)
    workout.analytics = None
    workout.laps = []
    store.save_workout(slug, workout)

    code = _run(athlete_tree["base_dir"], "analyze", "--athlete", slug, "--all")
    assert code == 0
    result = _out(capsys)
    assert result["analyzed"] == 1
    assert result["skipped"] == 0

    reloaded = next(w for w in store.list_workouts(slug) if str(w.id) == workout_id)
    assert reloaded.analytics is not None
    assert len(reloaded.laps) == 1
    # Untouched fields preserved.
    assert reloaded.id == workout.id
    assert reloaded.date == workout.date
    assert reloaded.sport == workout.sport


def test_analyze_workout_id_prefix_matches(athlete_tree, capsys):
    workout_id = _ingest_fit(athlete_tree, capsys, FIT_POOL)
    capsys.readouterr()

    code = _run(
        athlete_tree["base_dir"],
        "analyze",
        "--athlete",
        athlete_tree["slug"],
        "--workout-id",
        workout_id[:8],
    )
    assert code == 0
    result = _out(capsys)
    assert result["analyzed"] == 1
    assert result["results"][0]["n_lengths"] == 71


def test_analyze_missing_raw_file_warns_and_skips(athlete_tree, capsys):
    workout_id = _ingest_fit(athlete_tree, capsys, FIT_KAYAK)
    capsys.readouterr()

    store = athlete_tree["store"]
    slug = athlete_tree["slug"]
    # Simulate the raw file having been deleted/moved out from under us.
    raw_path = Path(next(w for w in store.list_workouts(slug) if str(w.id) == workout_id).raw_ref)
    raw_path.unlink()

    code = _run(athlete_tree["base_dir"], "analyze", "--athlete", slug, "--all")
    assert code == 0
    result = _out(capsys)
    assert result["analyzed"] == 0
    assert result["skipped"] == 1
    assert "skipped" in result["results"][0]

    # Workout file must still exist -- analyze never deletes.
    assert len(store.list_workouts(slug)) == 1


def test_analyze_unknown_workout_id_errors(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"],
        "analyze",
        "--athlete",
        athlete_tree["slug"],
        "--workout-id",
        "deadbeef",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_analyze_requires_workout_id_or_all(athlete_tree):
    import pytest as _pytest

    with _pytest.raises(SystemExit):
        _run(athlete_tree["base_dir"], "analyze", "--athlete", athlete_tree["slug"])


# --- backfill-sport-detail (historical backfill closing the gap PR #116 left) -------


def _save_workout(athlete_tree, **overrides):
    fields = {
        "id": uuid.uuid4(),
        "athlete_id": athlete_tree["athlete"].id,
        "date": date(2026, 6, 1),
        "sport": "cross_train",
        "source": "fit",
        "distance_m": 1000,
        "duration_min": 20.0,  # 0.833 m/s -- below the walk/run threshold
        "sport_detail": "running",
    }
    fields.update(overrides)
    workout = Workout(**fields)
    athlete_tree["store"].save_workout(athlete_tree["slug"], workout)
    return workout


def test_backfill_sport_detail_dry_run_does_not_save(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    workout = _save_workout(athlete_tree)

    code = _run(athlete_tree["base_dir"], "backfill-sport-detail", "--athlete", slug)
    assert code == 0
    result = _out(capsys)
    assert result["applied"] is False
    assert result["scanned"] == 1
    assert result["changed"] == 1
    change = result["changes"][0]
    assert change["workout_id"] == str(workout.id)
    assert change["old_sport_detail"] == "running"
    assert change["new_sport_detail"] == "walking"

    # Dry run must not persist anything.
    reloaded = athlete_tree["store"].list_workouts(slug)[0]
    assert reloaded.sport_detail == "running"


def test_backfill_sport_detail_apply_persists_change(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    workout = _save_workout(athlete_tree, sport_detail="running/trail")

    code = _run(athlete_tree["base_dir"], "backfill-sport-detail", "--athlete", slug, "--apply")
    assert code == 0
    result = _out(capsys)
    assert result["applied"] is True
    assert result["changed"] == 1

    reloaded = next(w for w in athlete_tree["store"].list_workouts(slug) if w.id == workout.id)
    assert reloaded.sport_detail == "walking/trail"
    # Untouched fields preserved -- label-only backfill.
    assert reloaded.sport == "cross_train"
    assert reloaded.distance_m == workout.distance_m
    assert reloaded.duration_min == workout.duration_min


def test_backfill_sport_detail_no_changes_reports_zero(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    # A genuinely fast run -- above the gait-transition threshold.
    _save_workout(athlete_tree, distance_m=5000, duration_min=20.0)

    code = _run(athlete_tree["base_dir"], "backfill-sport-detail", "--athlete", slug, "--apply")
    assert code == 0
    result = _out(capsys)
    assert result["scanned"] == 1
    assert result["changed"] == 0
    assert result["changes"] == []


def test_backfill_sport_detail_leaves_non_running_workouts_alone(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    _save_workout(athlete_tree, sport="swim_pool", sport_detail=None, distance_m=2000, duration_min=40.0)
    _save_workout(athlete_tree, sport_detail="cycling/mountain", distance_m=10000, duration_min=30.0)

    code = _run(athlete_tree["base_dir"], "backfill-sport-detail", "--athlete", slug, "--apply")
    assert code == 0
    result = _out(capsys)
    assert result["scanned"] == 2
    assert result["changed"] == 0


def test_backfill_sport_detail_unknown_athlete_errors(tmp_path, capsys):
    code = _run(tmp_path, "backfill-sport-detail", "--athlete", "nobody")
    assert code == 1
    result = _out(capsys)
    assert "error" in result


# --- backfill-cross-train-sport (historical cross_train workouts that were really bike,
# predating the engine/cycling-coach Part C bike carve-out) -- DRY-RUN ONLY, no --apply --


def test_backfill_cross_train_sport_dry_run_reports_without_saving(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    workout = _save_workout(
        athlete_tree, sport="cross_train", sport_detail="cycling/mountain",
        distance_m=15000, duration_min=60.0,
    )

    code = _run(athlete_tree["base_dir"], "backfill-cross-train-sport", "--athlete", slug)
    assert code == 0
    result = _out(capsys)
    assert result["dry_run"] is True
    assert result["scanned"] == 1
    assert result["changed"] == 1
    change = result["changes"][0]
    assert change["workout_id"] == str(workout.id)
    assert change["current_sport"] == "cross_train"
    assert change["would_become_sport"] == "bike"
    assert change["sport_detail"] == "cycling/mountain"

    # Never persists -- report only.
    reloaded = athlete_tree["store"].list_workouts(slug)[0]
    assert reloaded.sport == "cross_train"


def test_backfill_cross_train_sport_never_writes_across_a_mixed_fixture_set(athlete_tree, capsys):
    # A small set spanning the real shapes this backfill must tell apart:
    # a stale cycling cross_train entry (the target), an already-correct
    # bike workout, a genuinely-different cross_train activity (kayaking),
    # and a swim -- none but the first should ever change, and NOTHING
    # should ever be written regardless.
    stale_bike = _save_workout(
        athlete_tree, sport="cross_train", sport_detail="cycling/road",
        distance_m=20000, duration_min=45.0,
    )
    already_bike = _save_workout(
        athlete_tree, sport="bike", sport_detail="cycling/road",
        distance_m=20000, duration_min=45.0,
    )
    kayak = _save_workout(
        athlete_tree, sport="cross_train", sport_detail="paddling/kayaking",
        distance_m=5000, duration_min=60.0,
    )
    swim = _save_workout(
        athlete_tree, sport="swim_pool", sport_detail=None,
        distance_m=2000, duration_min=40.0,
    )

    code = _run(
        athlete_tree["base_dir"], "backfill-cross-train-sport", "--athlete", athlete_tree["slug"]
    )
    assert code == 0
    result = _out(capsys)
    assert result["scanned"] == 4
    assert result["changed"] == 1
    assert result["changes"][0]["workout_id"] == str(stale_bike.id)

    # Nothing in the store changed, for any of the four workouts.
    by_id = {w.id: w for w in athlete_tree["store"].list_workouts(athlete_tree["slug"])}
    assert by_id[stale_bike.id].sport == "cross_train"
    assert by_id[already_bike.id].sport == "bike"
    assert by_id[kayak.id].sport == "cross_train"
    assert by_id[swim.id].sport == "swim_pool"


def test_backfill_cross_train_sport_no_changes_reports_zero(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    _save_workout(athlete_tree, sport="cross_train", sport_detail="paddling/kayaking")

    code = _run(athlete_tree["base_dir"], "backfill-cross-train-sport", "--athlete", slug)
    assert code == 0
    result = _out(capsys)
    assert result["scanned"] == 1
    assert result["changed"] == 0
    assert result["changes"] == []


def test_backfill_cross_train_sport_unknown_athlete_errors(tmp_path, capsys):
    code = _run(tmp_path, "backfill-cross-train-sport", "--athlete", "nobody")
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_backfill_cross_train_sport_has_no_apply_flag(athlete_tree):
    # Deliberately different from backfill-sport-detail's precedent: this
    # command has NO --apply path at all -- passing one is a parser error,
    # not a mutation switch.
    with pytest.raises(SystemExit):
        _run(
            athlete_tree["base_dir"], "backfill-cross-train-sport",
            "--athlete", athlete_tree["slug"], "--apply",
        )


# --- validate-load-model (C3b: read-only planned-vs-actual load diagnostic) -----


def _save_week_with_session(athlete_tree, iso_week, **session_overrides):
    """Save a one-session WeekPlan under `athlete_tree`'s athlete, returning
    the saved `Session` for the caller to build a matching workout against."""
    athlete = athlete_tree["athlete"]
    fields = dict(
        id=uuid.uuid4(),
        athlete_id=athlete.id,
        date=date(2026, 6, 1),
        sport="swim_pool",
        source="pool_coach",
        duration_min=60.0,
        distance_m=3000,
        intensity={"zone": "Z3", "anchor": "css_pace"},
        purpose="test set",
    )
    fields.update(session_overrides)
    session = Session(**fields)
    week = WeekPlan(
        id=uuid.uuid4(),
        athlete_id=athlete.id,
        iso_week=iso_week,
        meso_block="base",
        focus="test week",
        target_volume_m=session.distance_m or 0,
        sessions=[session],
    )
    athlete_tree["store"].save_week(athlete_tree["slug"], week)
    return session


def test_validate_load_model_matched_workout_reports_delta(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    session = _save_week_with_session(athlete_tree, "2026-W22")
    # rpe=8 -> actual sRPE load = 60 * 8 = 480; target = 60 * ZONE_ASSUMED_RPE["Z3"] = 360.
    _save_workout(
        athlete_tree,
        date=session.date,
        sport=session.sport,
        distance_m=session.distance_m,
        duration_min=session.duration_min,
        rpe=8,
        sport_detail=None,
    )

    code = _run(athlete_tree["base_dir"], "validate-load-model", "--athlete", slug)
    assert code == 0
    result = _out(capsys)
    assert result["athlete"] == slug
    assert result["scanned"] == 1
    assert result["matched"] == 1
    expected_delta = round((480.0 - 60.0 * ZONE_ASSUMED_RPE["Z3"]) / (60.0 * ZONE_ASSUMED_RPE["Z3"]) * 100, 1)
    assert result["mean_delta_pct"] == pytest.approx(expected_delta)
    assert result["median_delta_pct"] == pytest.approx(expected_delta)
    assert result["pct_within_20pct_band"] == 0.0  # 33.3% over target, outside the +-20% band


def test_validate_load_model_zero_matched_workouts_reports_none_stats(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    # A workout exists but on a date/sport with no planned session at all.
    _save_workout(athlete_tree, date=date(2026, 6, 2), sport="cross_train", sport_detail=None)

    code = _run(athlete_tree["base_dir"], "validate-load-model", "--athlete", slug)
    assert code == 0
    result = _out(capsys)
    assert result["athlete"] == slug
    assert result["scanned"] == 1
    assert result["matched"] == 0
    assert result["mean_delta_pct"] is None
    assert result["median_delta_pct"] is None
    assert result["pct_within_20pct_band"] is None


def test_validate_load_model_never_writes_anything(athlete_tree, capsys):
    """Purely a report -- no --apply flag exists at all, and nothing on
    disk changes as a result of running it."""
    slug = athlete_tree["slug"]
    session = _save_week_with_session(athlete_tree, "2026-W23")
    workout = _save_workout(
        athlete_tree,
        date=session.date,
        sport=session.sport,
        distance_m=session.distance_m,
        duration_min=session.duration_min,
        rpe=6,
        sport_detail=None,
    )

    code = _run(athlete_tree["base_dir"], "validate-load-model", "--athlete", slug)
    assert code == 0

    reloaded = next(w for w in athlete_tree["store"].list_workouts(slug) if w.id == workout.id)
    assert reloaded.rpe == 6  # untouched


def test_validate_load_model_unknown_athlete_errors(tmp_path, capsys):
    code = _run(tmp_path, "validate-load-model", "--athlete", "nobody")
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_validate_load_model_has_no_apply_flag(athlete_tree, capsys):
    # argparse rejects the unrecognized flag outright (SystemExit(2)) --
    # there is no escape hatch to make this command write anything.
    with pytest.raises(SystemExit):
        main(
            [
                "--base-dir", str(athlete_tree["base_dir"]),
                "validate-load-model", "--athlete", athlete_tree["slug"], "--apply",
            ]
        )


# --- invite / list-invites / revoke-invite (Slice 1: verified identity) ------


def test_invite_adds_allowlist_entry(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    code = _run(
        athlete_tree["base_dir"],
        "invite",
        "Beta.User@Example.COM",
        "--athlete",
        slug,
        "--note",
        "first tester",
    )
    assert code == 0
    result = _out(capsys)
    assert result["invited"] == "beta.user@example.com"  # normalized
    assert result["athlete"] == slug
    assert result["note"] == "first tester"
    # persisted, and readable back through the store
    assert athlete_tree["store"].get_allowed_email("beta.user@example.com") is not None


def test_invite_unknown_athlete_errors(athlete_tree, capsys):
    code = _run(
        athlete_tree["base_dir"], "invite", "x@example.com", "--athlete", "nobody"
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result
    # no entry was created for the bad athlete
    assert athlete_tree["store"].list_allowed_emails() == []


def test_list_invites_round_trip(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    _run(athlete_tree["base_dir"], "invite", "a@example.com", "--athlete", slug)
    _run(athlete_tree["base_dir"], "invite", "b@example.com", "--athlete", slug)
    capsys.readouterr()  # drop the invite output
    code = _run(athlete_tree["base_dir"], "list-invites")
    assert code == 0
    result = _out(capsys)
    assert result["count"] == 2
    assert {i["email"] for i in result["invites"]} == {"a@example.com", "b@example.com"}


def test_revoke_invite_removes_entry(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    _run(athlete_tree["base_dir"], "invite", "gone@example.com", "--athlete", slug)
    capsys.readouterr()
    code = _run(athlete_tree["base_dir"], "revoke-invite", "GONE@example.com")
    assert code == 0
    result = _out(capsys)
    assert result["revoked"] == "gone@example.com"
    assert athlete_tree["store"].get_allowed_email("gone@example.com") is None


def test_revoke_invite_absent_email_errors(athlete_tree, capsys):
    code = _run(athlete_tree["base_dir"], "revoke-invite", "never@example.com")
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_invite_without_athlete_creates_pending_invite(athlete_tree, capsys):
    # Slice 1 of self-service onboarding: --athlete is optional. With none
    # given, no athlete needs to exist -- the invite is PENDING.
    code = _run(
        athlete_tree["base_dir"], "invite", "future.athlete@example.com", "--note", "beta wave 2"
    )
    assert code == 0
    result = _out(capsys)
    assert result["invited"] == "future.athlete@example.com"
    assert result["athlete"] is None
    assert result["pending"] is True
    assert result["note"] == "beta wave 2"
    entry = athlete_tree["store"].get_allowed_email("future.athlete@example.com")
    assert entry is not None
    assert entry.athlete_slug is None


def test_list_invites_shows_pending_entry(athlete_tree, capsys):
    slug = athlete_tree["slug"]
    _run(athlete_tree["base_dir"], "invite", "bound@example.com", "--athlete", slug)
    capsys.readouterr()
    _run(athlete_tree["base_dir"], "invite", "pending@example.com")
    capsys.readouterr()

    code = _run(athlete_tree["base_dir"], "list-invites")
    assert code == 0
    result = _out(capsys)
    assert result["count"] == 2
    by_email = {i["email"]: i for i in result["invites"]}
    assert by_email["bound@example.com"]["athlete"] == slug
    assert by_email["bound@example.com"]["pending"] is False
    assert by_email["pending@example.com"]["athlete"] is None
    assert by_email["pending@example.com"]["pending"] is True


# --- invite / list-invites / revoke-invite target DbStore with --database-url --


class _FakeDbStore:
    """Stands in for swim_coach.store_db.DbStore so these tests never need a
    real Postgres -- they only assert *which* store the CLI constructed and
    called, not DbStore's own SQL (that's tests/integration's job)."""

    instances: list["_FakeDbStore"] = []

    def __init__(self, dsn):
        self.dsn = dsn
        self.calls: list[tuple] = []
        _FakeDbStore.instances.append(self)

    def add_allowed_email(self, email, *, athlete=None, note=None):
        normalized = email.strip().lower()
        self.calls.append(("add_allowed_email", athlete, normalized, note))
        return AllowedEmail(
            email=normalized,
            athlete_slug=athlete,
            note=note,
            created_at=datetime.now(timezone.utc),
        )

    def list_allowed_emails(self):
        self.calls.append(("list_allowed_emails",))
        return [
            AllowedEmail(
                email=e, athlete_slug="wife", note=None, created_at=datetime.now(timezone.utc)
            )
            for e in getattr(self, "_seed_emails", [])
        ]

    def remove_allowed_email(self, email):
        normalized = email.strip().lower()
        self.calls.append(("remove_allowed_email", normalized))
        return getattr(self, "_remove_result", True)


@pytest.fixture(autouse=True)
def _reset_fake_dbstore_instances():
    _FakeDbStore.instances.clear()
    yield
    _FakeDbStore.instances.clear()


def test_invite_uses_dbstore_when_database_url_flag_given(monkeypatch, capsys):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _FakeDbStore)
    code = main(
        [
            "invite",
            "Beta@Example.com",
            "--athlete",
            "wife",
            "--database-url",
            "postgresql://user:s3cret@host/db",
        ]
    )
    assert code == 0
    assert len(_FakeDbStore.instances) == 1
    fake = _FakeDbStore.instances[0]
    assert fake.dsn == "postgresql://user:s3cret@host/db"
    assert fake.calls == [("add_allowed_email", "wife", "beta@example.com", None)]
    result = _out(capsys)
    assert result["invited"] == "beta@example.com"
    # the DSN (it carries a password) must never be echoed back
    assert "s3cret" not in capsys.readouterr().out


def test_invite_uses_dbstore_from_database_url_env_var(monkeypatch, capsys):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _FakeDbStore)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@host/db")
    code = main(["invite", "env@example.com", "--athlete", "wife"])
    assert code == 0
    assert len(_FakeDbStore.instances) == 1
    assert _FakeDbStore.instances[0].dsn == "postgresql://user:pw@host/db"


def test_invite_database_url_flag_overrides_env(monkeypatch):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _FakeDbStore)
    monkeypatch.setenv("DATABASE_URL", "postgresql://envuser@envhost/db")
    main(
        [
            "invite",
            "x@example.com",
            "--athlete",
            "wife",
            "--database-url",
            "postgresql://flaguser@flaghost/db",
        ]
    )
    assert _FakeDbStore.instances[0].dsn == "postgresql://flaguser@flaghost/db"


def test_invite_without_database_url_uses_filestore_not_dbstore(athlete_tree, monkeypatch, capsys):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _FakeDbStore)
    code = _run(
        athlete_tree["base_dir"], "invite", "x@example.com", "--athlete", athlete_tree["slug"]
    )
    assert code == 0
    assert _FakeDbStore.instances == []
    # actually landed in the FileStore tree
    assert athlete_tree["store"].get_allowed_email("x@example.com") is not None


def test_non_invite_command_ignores_database_url_env(athlete_tree, monkeypatch, capsys):
    """--database-url/$DATABASE_URL only affects the invite family -- every
    other command (validate here) must keep using FileStore untouched."""
    monkeypatch.setattr("swim_coach.store_db.DbStore", _FakeDbStore)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@host/db")
    code = _run(athlete_tree["base_dir"], "validate", "--athlete", athlete_tree["slug"])
    assert code == 0
    assert _FakeDbStore.instances == []


def test_list_invites_uses_dbstore_and_prints_its_entries(monkeypatch, capsys):
    class _SeededDbStore(_FakeDbStore):
        def __init__(self, dsn):
            super().__init__(dsn)
            self._seed_emails = ["a@example.com", "b@example.com"]

    monkeypatch.setattr("swim_coach.store_db.DbStore", _SeededDbStore)
    code = main(["list-invites", "--database-url", "postgresql://x/db"])
    assert code == 0
    result = _out(capsys)
    assert result["count"] == 2
    assert {i["email"] for i in result["invites"]} == {"a@example.com", "b@example.com"}


def test_revoke_invite_uses_dbstore(monkeypatch, capsys):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _FakeDbStore)
    code = main(["revoke-invite", "x@example.com", "--database-url", "postgresql://x/db"])
    assert code == 0
    result = _out(capsys)
    assert result["revoked"] == "x@example.com"
    assert _FakeDbStore.instances[0].calls == [("remove_allowed_email", "x@example.com")]


def test_revoke_invite_dbstore_absent_email_errors(monkeypatch, capsys):
    class _EmptyDbStore(_FakeDbStore):
        def __init__(self, dsn):
            super().__init__(dsn)
            self._remove_result = False

    monkeypatch.setattr("swim_coach.store_db.DbStore", _EmptyDbStore)
    code = main(["revoke-invite", "never@example.com", "--database-url", "postgresql://x/db"])
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_invite_dbstore_construction_error_returns_json_not_traceback(monkeypatch, capsys):
    class _BoomDbStore:
        def __init__(self, dsn):
            raise ValueError("boom")

    monkeypatch.setattr("swim_coach.store_db.DbStore", _BoomDbStore)
    code = main(
        ["invite", "x@example.com", "--athlete", "wife", "--database-url", "postgresql://x/db"]
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result
    assert "postgresql://x/db" not in result["error"]


def test_invite_help_documents_database_url_flag(capsys):
    with pytest.raises(SystemExit):
        main(["invite", "--help"])
    out = capsys.readouterr().out
    assert "--database-url" in out
    assert "DATABASE_URL" in out


# --- onboard (Tier C: one-command athlete provisioning, #61) -----------------


def _write_profile_yaml(path, **overrides):
    data = {
        "slug": "newkid",
        "name": "New Kid",
        "css_pace_s_per_100m": 95.0,
        "pool_schedule": ["tue", "thu", "fri"],
        "constraints": {},
    }
    data.update(overrides)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return data


def _write_events_yaml(path, events):
    path.write_text(yaml.safe_dump(events, sort_keys=False), encoding="utf-8")


def _future_event(**overrides):
    event = {
        "name": "Catalina Channel",
        "event_date": (date.today() + timedelta(weeks=24)).isoformat(),
        "distance_m": 20000,
        "water_temp_c": 18.0,
        "wetsuit": False,
        "priority": "A",
    }
    event.update(overrides)
    return event


def test_onboard_full_inputs_creates_complete_athlete(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    events_path = tmp_path / "events.yaml"
    _write_profile_yaml(profile_path)
    _write_events_yaml(events_path, [_future_event()])
    base_dir = tmp_path / "store"

    code = _run(
        base_dir,
        "onboard",
        "--profile",
        str(profile_path),
        "--events",
        str(events_path),
        "--current-volume",
        "6000",
        "--email",
        "New.Athlete@Example.COM",
        "--note",
        "first tester",
    )
    assert code == 0
    result = _out(capsys)
    assert result["athlete"] == "newkid"
    uuid.UUID(result["athlete_id"])  # a real UUID was minted
    assert result["created"]["zones"] is True
    assert result["created"]["events"] == 1
    assert result["created"]["macro"] is True
    assert result["created"]["first_week"] is not None
    assert result["allowlisted_email"] == "new.athlete@example.com"
    assert result["skipped"] == []

    from swim_coach.store import FileStore

    store = FileStore(base_dir=base_dir)
    athlete = store.load_athlete("newkid")
    assert athlete.zones is not None
    assert store.load_macro("newkid") is not None
    assert store.get_allowed_email("new.athlete@example.com") is not None

    # the local input file itself is untouched (no id injected back into it)
    assert "id" not in yaml.safe_load(profile_path.read_text(encoding="utf-8"))


def test_onboard_generates_a_fresh_id_when_profile_omits_one(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    _write_profile_yaml(profile_path, slug="freshid")
    base_dir = tmp_path / "store"

    code = _run(
        base_dir, "onboard", "--profile", str(profile_path), "--email", "x@example.com"
    )
    assert code == 0
    result = _out(capsys)
    uuid.UUID(result["athlete_id"])


def test_onboard_rerun_reuses_existing_athlete_id(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    _write_profile_yaml(profile_path, slug="rerunner")
    base_dir = tmp_path / "store"

    code = _run(base_dir, "onboard", "--profile", str(profile_path), "--email", "a@example.com")
    assert code == 0
    first_id = _out(capsys)["athlete_id"]

    code = _run(base_dir, "onboard", "--profile", str(profile_path), "--email", "b@example.com")
    assert code == 0
    second_id = _out(capsys)["athlete_id"]

    assert first_id == second_id


def test_onboard_without_events_degrades_but_still_creates_athlete(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    _write_profile_yaml(profile_path, slug="bare")
    base_dir = tmp_path / "store"

    code = _run(base_dir, "onboard", "--profile", str(profile_path), "--email", "x@example.com")
    assert code == 0
    result = _out(capsys)
    assert result["created"]["macro"] is False
    assert result["created"]["first_week"] is None
    assert result["skipped"]

    from swim_coach.store import FileStore

    store = FileStore(base_dir=base_dir)
    assert store.load_athlete("bare").zones is not None
    assert store.get_allowed_email("x@example.com") is not None


def test_onboard_computes_css_from_test_times(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    data = _write_profile_yaml(profile_path, slug="tested")
    del data  # profile.yaml intentionally has a css_pace_s_per_100m already;
    # --test-400/--test-200 must override it, same as the `zones` subcommand.
    base_dir = tmp_path / "store"

    code = _run(
        base_dir,
        "onboard",
        "--profile",
        str(profile_path),
        "--email",
        "x@example.com",
        "--test-400",
        "6:40",
        "--test-200",
        "2:55",
    )
    assert code == 0

    from swim_coach.store import FileStore

    store = FileStore(base_dir=base_dir)
    assert store.load_athlete("tested").css_pace_s_per_100m == 112.5


def test_onboard_multiple_events_without_event_flag_errors(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    events_path = tmp_path / "events.yaml"
    _write_profile_yaml(profile_path, slug="ambiguous")
    _write_events_yaml(
        events_path, [_future_event(name="Event A"), _future_event(name="Event B")]
    )
    base_dir = tmp_path / "store"

    code = _run(
        base_dir,
        "onboard",
        "--profile",
        str(profile_path),
        "--events",
        str(events_path),
        "--current-volume",
        "6000",
        "--email",
        "x@example.com",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_onboard_event_flag_selects_among_multiple(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    events_path = tmp_path / "events.yaml"
    _write_profile_yaml(profile_path, slug="picksone")
    _write_events_yaml(
        events_path, [_future_event(name="Event A"), _future_event(name="Event B")]
    )
    base_dir = tmp_path / "store"

    code = _run(
        base_dir,
        "onboard",
        "--profile",
        str(profile_path),
        "--events",
        str(events_path),
        "--event",
        "Event B",
        "--current-volume",
        "6000",
        "--email",
        "x@example.com",
    )
    assert code == 0
    result = _out(capsys)
    assert result["created"]["macro"] is True


def test_onboard_unknown_event_query_errors(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    events_path = tmp_path / "events.yaml"
    _write_profile_yaml(profile_path, slug="noevent")
    _write_events_yaml(events_path, [_future_event()])
    base_dir = tmp_path / "store"

    code = _run(
        base_dir,
        "onboard",
        "--profile",
        str(profile_path),
        "--events",
        str(events_path),
        "--event",
        "does not exist",
        "--current-volume",
        "6000",
        "--email",
        "x@example.com",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_onboard_missing_profile_file_errors(tmp_path, capsys):
    base_dir = tmp_path / "store"
    code = _run(
        base_dir, "onboard", "--profile", str(tmp_path / "nope.yaml"), "--email", "x@example.com"
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_onboard_profile_missing_slug_errors(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    profile_path.write_text(yaml.safe_dump({"name": "No Slug"}), encoding="utf-8")
    base_dir = tmp_path / "store"

    code = _run(
        base_dir, "onboard", "--profile", str(profile_path), "--email", "x@example.com"
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result


def test_onboard_insufficient_runway_errors_but_athlete_already_provisioned(tmp_path, capsys):
    profile_path = tmp_path / "profile.yaml"
    events_path = tmp_path / "events.yaml"
    _write_profile_yaml(profile_path, slug="tooclose")
    _write_events_yaml(
        events_path,
        [_future_event(event_date=(date.today() + timedelta(weeks=3)).isoformat())],
    )
    base_dir = tmp_path / "store"

    code = _run(
        base_dir,
        "onboard",
        "--profile",
        str(profile_path),
        "--events",
        str(events_path),
        "--current-volume",
        "6000",
        "--email",
        "x@example.com",
    )
    assert code == 1
    result = _out(capsys)
    assert "error" in result

    from swim_coach.store import FileStore

    store = FileStore(base_dir=base_dir)
    assert store.load_athlete("tooclose") is not None


def test_onboard_missing_email_errors():
    with pytest.raises(SystemExit):
        _run(Path("/tmp"), "onboard", "--profile", "/no/such/file.yaml")


def test_onboard_help_documents_fk_self_sufficiency(capsys):
    with pytest.raises(SystemExit):
        main(["onboard", "--help"])
    out = capsys.readouterr().out
    assert "--database-url" in out
    assert "DATABASE_URL" in out


# --- onboard targets DbStore with --database-url ----------------------------


class _FakeProvisionDbStore:
    """Stands in for swim_coach.store_db.DbStore for onboard's DB-routing
    tests -- implements just enough of StoreInterface for provision_athlete
    to run against it, tracking calls so tests can assert the CLI actually
    drove DbStore (not FileStore) without needing a real Postgres."""

    instances: list["_FakeProvisionDbStore"] = []

    def __init__(self, dsn):
        self.dsn = dsn
        self.calls: list[tuple] = []
        self._athletes: dict[str, object] = {}
        _FakeProvisionDbStore.instances.append(self)

    def load_athlete(self, slug):
        self.calls.append(("load_athlete", slug))
        if slug in self._athletes:
            return self._athletes[slug]
        raise FileNotFoundError(f"no athlete with slug {slug!r}")

    def save_athlete(self, athlete):
        self.calls.append(("save_athlete", athlete.slug))
        self._athletes[athlete.slug] = athlete

    def save_events(self, slug, events):
        self.calls.append(("save_events", slug, len(events)))

    def save_macro(self, slug, macro):
        self.calls.append(("save_macro", slug))

    def save_week(self, slug, week):
        self.calls.append(("save_week", slug, week.iso_week))

    def add_allowed_email(self, email, *, athlete=None, note=None):
        normalized = email.strip().lower()
        self.calls.append(("add_allowed_email", athlete, normalized, note))
        return AllowedEmail(
            email=normalized,
            athlete_slug=athlete,
            note=note,
            created_at=datetime.now(timezone.utc),
        )


@pytest.fixture(autouse=True)
def _reset_fake_provision_dbstore_instances():
    _FakeProvisionDbStore.instances.clear()
    yield
    _FakeProvisionDbStore.instances.clear()


def test_onboard_uses_dbstore_when_database_url_flag_given(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _FakeProvisionDbStore)
    profile_path = tmp_path / "profile.yaml"
    _write_profile_yaml(profile_path, slug="dbkid")

    code = main(
        [
            "onboard",
            "--profile",
            str(profile_path),
            "--email",
            "x@example.com",
            "--database-url",
            "postgresql://user:s3cret@host/db",
        ]
    )
    assert code == 0
    assert len(_FakeProvisionDbStore.instances) == 1
    fake = _FakeProvisionDbStore.instances[0]
    assert fake.dsn == "postgresql://user:s3cret@host/db"
    assert ("save_athlete", "dbkid") in fake.calls
    assert ("add_allowed_email", "dbkid", "x@example.com", None) in fake.calls

    out = capsys.readouterr().out
    assert "s3cret" not in out


def test_onboard_without_database_url_uses_filestore(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _FakeProvisionDbStore)
    profile_path = tmp_path / "profile.yaml"
    _write_profile_yaml(profile_path, slug="filekid")
    base_dir = tmp_path / "store"

    code = _run(
        base_dir, "onboard", "--profile", str(profile_path), "--email", "x@example.com"
    )
    assert code == 0
    assert _FakeProvisionDbStore.instances == []

    from swim_coach.store import FileStore

    assert FileStore(base_dir=base_dir).load_athlete("filekid") is not None


# --- STORE_BACKEND=db (engine-side mirror of app/store_factory.make_store) --
#
# Fixes the DB-blindness regression: production has run with STORE_BACKEND=db
# since Phase 2.5, but validate/zones/scaffold-macro/plan-week/summarize/adapt
# (what /plan-week, /adapt, /onboard-athlete shell out to) only ever
# constructed a FileStore, so those skills were silently writing to a local
# YAML tree production never reads. See `_select_store` in cli.py.


class _RecordingDbStore:
    """Minimal stand-in for swim_coach.store_db.DbStore -- only records its
    constructor's dsn. Deliberately implements NONE of StoreInterface's real
    methods: these tests only need to prove *which* store class main()
    selected, not exercise DbStore's own SQL (that's tests/integration's
    job), and a bare AttributeError from an unimplemented method is exactly
    what proves `_error_label`'s non-FileStore fallback doesn't crash."""

    instances: list["_RecordingDbStore"] = []

    def __init__(self, dsn):
        self.dsn = dsn
        _RecordingDbStore.instances.append(self)


@pytest.fixture(autouse=True)
def _reset_recording_dbstore_instances():
    _RecordingDbStore.instances.clear()
    yield
    _RecordingDbStore.instances.clear()


def test_store_backend_db_selects_dbstore(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _RecordingDbStore)
    monkeypatch.setenv("STORE_BACKEND", "db")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:s3cret@host/db")

    code = _run(tmp_path, "validate", "--athlete", "nobody")

    assert len(_RecordingDbStore.instances) == 1
    assert _RecordingDbStore.instances[0].dsn == "postgresql://user:s3cret@host/db"
    # the stub has no load_athlete -- proves the CLI reports a clean JSON
    # error (via _error_label's non-FileStore fallback) instead of crashing
    assert code == 1
    result = _out(capsys)
    assert "error" in result
    assert result["file"] == "nobody/profile.yaml"


def test_store_backend_db_without_database_url_fails_fast(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("STORE_BACKEND", "db")

    code = _run(tmp_path, "validate", "--athlete", "nobody")

    assert code == 1
    result = _out(capsys)
    assert "error" in result
    assert "DATABASE_URL" in result["error"]
    assert "AttributeError" not in result["error"]
    assert "KeyError" not in result["error"]


def test_store_backend_unset_still_uses_filestore(monkeypatch, athlete_tree, capsys):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _RecordingDbStore)

    code = _run(athlete_tree["base_dir"], "validate", "--athlete", athlete_tree["slug"])

    assert code == 0
    assert _RecordingDbStore.instances == []


def test_store_backend_file_explicit_still_uses_filestore(monkeypatch, athlete_tree, capsys):
    monkeypatch.setattr("swim_coach.store_db.DbStore", _RecordingDbStore)
    monkeypatch.setenv("STORE_BACKEND", "file")

    code = _run(athlete_tree["base_dir"], "validate", "--athlete", athlete_tree["slug"])

    assert code == 0
    assert _RecordingDbStore.instances == []


def test_store_backend_db_applies_to_plan_week_too(monkeypatch, tmp_path, capsys):
    """Not just `validate` -- the whole point of this slice is that every
    command _select_store touches (plan-week, adapt, etc.) picks up
    STORE_BACKEND=db, not only the invite family's own --database-url flag."""
    monkeypatch.setattr("swim_coach.store_db.DbStore", _RecordingDbStore)
    monkeypatch.setenv("STORE_BACKEND", "db")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@host/db")

    _run(tmp_path, "plan-week", "--athlete", "nobody", "--week", "2026-W30")

    assert len(_RecordingDbStore.instances) == 1
    assert _RecordingDbStore.instances[0].dsn == "postgresql://user:pw@host/db"


# --- _error_label -----------------------------------------------------------


def test_error_label_filestore_returns_real_path(tmp_path):
    from swim_coach.cli import _error_label
    from swim_coach.store import FileStore

    store = FileStore(base_dir=tmp_path)
    assert _error_label(store, "renee", "profile.yaml") == str(
        tmp_path / "renee" / "profile.yaml"
    )


def test_error_label_non_filestore_returns_plain_fallback():
    from swim_coach.cli import _error_label

    store = _RecordingDbStore(dsn="postgresql://user:pw@host/db")
    assert _error_label(store, "renee", "profile.yaml") == "renee/profile.yaml"
