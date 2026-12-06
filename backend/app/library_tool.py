"""`read_library`: the coach reads one library card (or one `## ` section of it) on demand.

Keyword routing in `app.context` is only a preload hint; this tool is the general path for any
topic whose card is not already in the prompt. Resolution is confined to the top-level
`library/*.md` files (no subdirectories, no path components), so a model-supplied name can never
reach research dossiers, review cards, athlete data or anything outside the library."""

from __future__ import annotations

import difflib
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.logging_config import get_logger

log = get_logger(__name__)

# Above this a bare read returns the heading list plus the first section instead of the whole card.
LARGE_FILE_CHARS = 24_000
_NUMBERED = re.compile(r"^(\d+)-.+\.md$")
_H2 = re.compile(r"^## +(.+?)\s*$")
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.\- ]+$")


@lru_cache(maxsize=128)
def _read(path_str: str, mtime_ns: int) -> str:
    return Path(path_str).read_text(encoding="utf-8")


def _cached_text(path: Path) -> str:
    return _read(str(path), path.stat().st_mtime_ns)


def _cards(library_dir: Path) -> list[Path]:
    return sorted(p for p in library_dir.glob("*.md") if p.is_file())


def _slug(path: Path) -> str:
    stem = path.stem
    m = re.match(r"^\d+-(.+)$", stem)
    return m.group(1) if m else stem


def _resolve(raw: str, cards: list[Path]) -> Path | None:
    key = raw.strip().lower()
    if key.endswith(".md"):
        key = key[:-3]
    if key.isdigit():
        number = int(key)
        for p in cards:
            m = _NUMBERED.match(p.name)
            if m and int(m.group(1)) == number:
                return p
        return None
    for p in cards:
        if key in (p.stem.lower(), _slug(p).lower()):
            return p
    return None


def _close_matches(raw: str, cards: list[Path]) -> list[str]:
    key = raw.strip().lower().removesuffix(".md")
    names: dict[str, str] = {}
    for p in cards:
        names[p.stem.lower()] = p.name
        names[_slug(p).lower()] = p.name
    hits = difflib.get_close_matches(key, list(names), n=5, cutoff=0.4)
    hits += [n for n in names if key and key in n and n not in hits]
    out: list[str] = []
    for h in hits:
        if names[h] not in out:
            out.append(names[h])
    return out[:5]


def _split_sections(text: str) -> tuple[str, list[tuple[str, str]]]:
    """(preamble before the first `## `, [(heading, section text including its heading line)])."""
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else _H2.match(line)
        if m:
            sections.append((m.group(1), [line]))
        elif sections:
            sections[-1][1].append(line)
        else:
            preamble.append(line)
    return "\n".join(preamble), [(h, "\n".join(ls).rstrip()) for h, ls in sections]


def _error(message: str, **extra: Any) -> dict[str, Any]:
    return {"error": message, "code": "read_library_error", "input_problem": True, **extra}


def _build(card: Path, section: str | None) -> dict[str, Any]:
    text = _cached_text(card)
    preamble, sections = _split_sections(text)
    headings = [h for h, _ in sections]
    if section is not None and section.strip():
        needle = section.strip().lower()
        for heading, body in sections:
            if needle in heading.lower():
                return {"file": card.name, "section": heading, "text": body, "headings": headings}
        return _error(f"no section of {card.name} matches {section!r}", file=card.name, headings=headings)
    if len(text) <= LARGE_FILE_CHARS or not sections:
        return {"file": card.name, "section": None, "text": text, "headings": headings}
    first = f"{preamble}\n\n{sections[0][1]}".strip()
    note = (
        f"[{card.name} is large ({len(text)} chars); showing the opening and its section list. "
        "Call read_library again with `section` set to one of `headings` to read that section.]"
    )
    return {"file": card.name, "section": None, "text": f"{note}\n\n{first}", "headings": headings, "truncated": True}


def handle_read_library(
    input_data: dict[str, Any], *, library_dir: Path | None, request_id: str | None = None
) -> dict[str, Any]:
    started = time.monotonic()
    file_arg = input_data.get("file")
    section = input_data.get("section")
    if library_dir is None:
        return _error("library unavailable")
    if not isinstance(file_arg, str) or not file_arg.strip():
        return _error("file is required (a card number, filename, slug, or INDEX)")
    if section is not None and not isinstance(section, str):
        return _error("section must be a string")
    raw = file_arg.strip()
    if "/" in raw or "\\" in raw or ".." in raw or not _SAFE_NAME.match(raw):
        return _error("file must be a plain library card name, number or slug (no paths)")
    cards = _cards(library_dir)
    card = _resolve(raw, cards)
    if card is None:
        return _error(f"no library card matches {raw!r}", close_matches=_close_matches(raw, cards))
    result = _build(card, section)
    log.info(
        "read_library",
        file=card.name,
        section=result.get("section") or section,
        chars=len(result.get("text", "")),
        ok="error" not in result,
        duration_ms=round((time.monotonic() - started) * 1000, 1),
        request_id=request_id,
    )
    return result
