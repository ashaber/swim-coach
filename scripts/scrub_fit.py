"""Blank the private parts of a Garmin .fit file so a REAL activity can be a public test fixture.

Works in place on the file's own bytes (same frames, same sizes; only values change), so the result
is still the device's file, not a synthetic one. It is an ALLOWLIST: only the fields in `KEEP_FIELDS`
survive, plus every timestamp. Everything else -- GPS positions, bounding boxes, the user profile
(weight, height, sleep times), profile names, calories, HR zones, serial numbers, device info,
developer fields and any field the FIT profile does not name -- is overwritten with that type's FIT "invalid" value,
which every reader treats as absent. The file CRC is then recomputed.

    python scripts/scrub_fit.py raw.fit tests/unit/fixtures/fit/real_x.fit
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

from fitdecode.profile import MESSAGE_TYPES
from fitdecode.utils import compute_crc

TIMESTAMP_FIELD = 253
_TIMES = frozenset({"start_time", "total_elapsed_time", "total_timer_time"})
_TOTALS = _TIMES | {
    "message_index", "event", "event_type", "sport", "sub_sport", "total_distance", "total_ascent", "total_descent",
    "enhanced_avg_speed", "enhanced_max_speed", "avg_speed", "max_speed", "avg_heart_rate", "max_heart_rate",
    "avg_temperature", "min_temperature", "max_temperature", "avg_power", "avg_cadence", "swim_stroke",
    "num_lengths", "num_active_lengths", "total_strokes",
}
KEEP_FIELDS: dict[str, frozenset[str]] = {
    "file_id": frozenset({"type", "manufacturer", "time_created"}),
    "session": _TOTALS | {"trigger", "first_lap_index", "num_laps", "pool_length", "pool_length_unit"},
    "lap": _TOTALS | {"lap_trigger", "first_length_index"},
    "length": _TIMES | {"message_index", "event", "event_type", "length_type", "swim_stroke", "total_strokes"},
    "record": frozenset({"distance", "speed", "enhanced_speed", "altitude", "enhanced_altitude", "heart_rate",
                         "cadence", "power", "temperature", "grit", "flow"}),
    "event": frozenset({"event", "event_type", "timer_trigger"}),
    "sport": frozenset({"sport", "sub_sport"}),
    "activity": frozenset({"type", "num_sessions", "event", "event_type", "total_timer_time"}),
}

# FIT base type number (low 5 bits) -> (size, little-endian invalid value).
_INVALID: dict[int, bytes] = {
    0: b"\xff", 1: b"\x7f", 2: b"\xff", 3: b"\xff\x7f", 4: b"\xff\xff", 5: b"\xff\xff\xff\x7f", 6: b"\xff" * 4,
    7: b"\x00", 8: b"\xff" * 4, 9: b"\xff" * 8, 10: b"\x00", 11: b"\x00" * 2, 12: b"\x00" * 4, 13: b"\xff",
    14: b"\xff" * 7 + b"\x7f", 15: b"\xff" * 8, 16: b"\x00" * 8,
}


def _invalid_bytes(base_type: int, size: int, big_endian: bool) -> bytes:
    unit = _INVALID[base_type & 0x1F]
    if big_endian:
        unit = unit[::-1]
    return unit * (size // len(unit)) if size % len(unit) == 0 else b"\xff" * size


def _keeps(global_num: int, field_num: int) -> bool:
    if field_num == TIMESTAMP_FIELD:
        return True
    message = MESSAGE_TYPES.get(global_num)
    field = message.fields.get(field_num) if message else None
    return field is not None and field.name in KEEP_FIELDS.get(message.name, frozenset())


def scrub(raw: bytes) -> bytes:
    """`raw` with every private value blanked and the file CRC recomputed (single-file .fit only)."""
    data = bytearray(raw)
    header_size = data[0]
    end = header_size + struct.unpack_from("<I", data, 4)[0]
    if data[8:12] != b".FIT" or end + 2 != len(data):
        raise ValueError("not a single, complete .fit file")
    # local message type -> (global number, big endian?, [(field number, size, base type)], developer bytes)
    definitions: dict[int, tuple[int, bool, list[tuple[int, int, int]], int]] = {}
    pos = header_size
    while pos < end:
        head = data[pos]
        pos += 1
        if not head & 0x80 and head & 0x40:
            big = data[pos + 1] == 1
            global_num = struct.unpack_from(">H" if big else "<H", data, pos + 2)[0]
            count = data[pos + 4]
            pos += 5
            fields = [tuple(data[pos + 3 * i : pos + 3 * i + 3]) for i in range(count)]
            pos += 3 * count
            developer_bytes = 0
            if head & 0x20:
                dev_count = data[pos]
                developer_bytes = sum(data[pos + 2 + 3 * i] for i in range(dev_count))
                pos += 1 + 3 * dev_count
            definitions[head & 0x0F] = (global_num, big, fields, developer_bytes)
            continue
        local = (head >> 5) & 0x03 if head & 0x80 else head & 0x0F
        global_num, big, fields, developer_bytes = definitions[local]
        for number, size, base_type in fields:
            if not _keeps(global_num, number):
                data[pos : pos + size] = _invalid_bytes(base_type, size, big)
            pos += size
        data[pos : pos + developer_bytes] = b"\xff" * developer_bytes
        pos += developer_bytes
    if pos != end:
        raise ValueError("frames do not end at the declared data size")
    struct.pack_into("<H", data, end, compute_crc(bytes(data[:end])))
    return bytes(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args(argv)
    args.target.write_bytes(scrub(args.source.read_bytes()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
