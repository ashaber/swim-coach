"""Cross-country skiing as a first-class sport: model, parser, matching, load."""

from __future__ import annotations

import uuid
from datetime import date
from typing import get_args

import pytest
from swim_coach.models import Athlete, Sport, Workout


def _workout(**overrides) -> Workout:
    fields = {
        "id": uuid.uuid4(), "athlete_id": uuid.uuid4(), "date": date(2026, 12, 29), "sport": "xc_ski",
        "source": "fit", "distance_m": 10_000, "duration_min": 75.0,
    }
    return Workout(**{**fields, **overrides})


def test_xc_ski_is_a_sport_and_technique_defaults_to_skate() -> None:
    assert "xc_ski" in get_args(Sport)
    assert _workout().ski_technique == "skate"
    assert _workout(ski_technique="classic").ski_technique == "classic"


def test_other_sports_never_carry_a_ski_technique() -> None:
    assert _workout(sport="bike", ski_technique="classic").ski_technique is None
    assert _workout(sport="swim_pool").ski_technique is None


def test_weekly_template_slot_accepts_an_xc_ski_sport() -> None:
    template = {"sat": [{"kind": "ski", "sport": "xc_ski", "duration_min": 60}]}
    athlete = Athlete.model_validate({"id": str(uuid.uuid4()), "slug": "a", "name": "A", "weekly_template": template})
    slot = athlete.weekly_template["sat"][0]
    assert slot["sport"] == "xc_ski"
    assert "_note" not in slot


def test_cli_ingest_sport_choices_include_xc_ski() -> None:
    from swim_coach.cli import build_parser

    args = build_parser().parse_args(["ingest", "--athlete", "a", "--file", "f.fit", "--sport", "xc_ski"])
    assert args.sport == "xc_ski"
