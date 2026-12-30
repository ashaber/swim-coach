"""`scripts/scrub_fit.py` and the privacy of the committed ski fixtures (this repo is public)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import fitdecode
import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures" / "fit"
SKI_FIXTURES = ("real_xc_ski_flat.fit", "real_xc_ski_rolling.fit")

_spec = importlib.util.spec_from_file_location("scrub_fit", ROOT / "scripts" / "scrub_fit.py")
scrub_fit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scrub_fit)

TELEMETRY = ("timestamp", "heart_rate", "distance", "enhanced_speed", "speed", "enhanced_altitude", "altitude")


def _frames(source) -> list[tuple[str, dict]]:
    with fitdecode.FitReader(source, check_crc=fitdecode.CrcCheck.RAISE) as fit:
        return [
            (f.name, {x.name: x.value for x in f.fields if _present(x.value)})
            for f in fit
            if f.frame_type == fitdecode.FIT_FRAME_DATA
        ]


def _present(value: object) -> bool:
    if isinstance(value, tuple):
        return any(v is not None for v in value)
    return value is not None


def _private(frames: list[tuple[str, dict]]) -> set[str]:
    """Every present value that is neither a timestamp nor on the scrubber's allowlist."""
    return {
        f"{message}.{name}"
        for message, values in frames
        for name in values
        if name not in ("timestamp", "unknown_253") and name not in scrub_fit.KEEP_FIELDS.get(message, frozenset())
    }


def test_the_allowlist_never_admits_location_identity_or_body_data():
    assert not {"user_profile", "device_info", "time_in_zone", "zones_target"} & set(scrub_fit.KEEP_FIELDS)
    private = ("position", "lat", "long", "serial", "name", "weight", "height", "calories", "product", "zone")
    kept = {f"{message}.{name}" for message, names in scrub_fit.KEEP_FIELDS.items() for name in names}
    assert {k for k in kept if set(k.split(".")[1].split("_")) & set(private)} == set()


@pytest.mark.parametrize("name", SKI_FIXTURES)
def test_ski_fixtures_carry_no_private_data(name):
    assert _private(_frames(FIXTURES / name)) == set()


@pytest.mark.parametrize("name", SKI_FIXTURES)
def test_ski_fixtures_keep_telemetry(name):
    records = [v for m, v in _frames(FIXTURES / name) if m == "record"]
    assert len(records) > 1000
    for key in ("heart_rate", "distance", "enhanced_speed", "enhanced_altitude"):
        assert sum(key in r for r in records) > 0.98 * len(records), key


def test_scrub_removes_private_data_and_keeps_telemetry():
    raw = (FIXTURES / "real_kayak.fit").read_bytes()
    before, after = _frames(raw), _frames(scrub_fit.scrub(raw))
    assert any("position" in p for p in _private(before))
    assert _private(after) == set()
    pick = lambda frames: [[v.get(k) for k in TELEMETRY] for m, v in frames if m == "record"]  # noqa: E731
    assert pick(after) == pick(before)


def test_scrub_rejects_a_truncated_file():
    with pytest.raises(ValueError):
        scrub_fit.scrub((FIXTURES / "real_kayak.fit").read_bytes()[:-10])
