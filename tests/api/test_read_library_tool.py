"""`read_library`: resolution, sections, large-card mode, error shapes, traversal, registration."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.library_tool import LARGE_FILE_CHARS, handle_read_library
from app.router_triage import HAIKU_TOOL_ALLOWLIST
from app.save_claims import READ_ONLY_TOOLS
from app.tools import TOOLS_SCHEMA


def _read(library_dir: Path, **kw):
    return handle_read_library(kw, library_dir=library_dir)


@pytest.mark.parametrize("ref", ["50", "050", "50-goal-setting.md", "50-goal-setting", "goal-setting", "Goal-Setting"])
def test_resolves_by_number_filename_and_slug(library_dir, ref) -> None:
    result = _read(library_dir, file=ref)
    assert result["file"] == "50-goal-setting.md"
    assert result["headings"]
    assert result["text"].strip()


def test_index_resolves(library_dir) -> None:
    for ref in ("INDEX", "index.md"):
        assert _read(library_dir, file=ref)["file"] == "INDEX.md"


def test_section_extraction_is_case_insensitive_substring(library_dir) -> None:
    full = _read(library_dir, file="50")
    heading = full["headings"][1]
    result = _read(library_dir, file="50", section=heading.upper()[:12])
    assert result["section"].lower().startswith(heading.lower()[:12])
    assert result["text"].startswith("## ")
    assert result["text"].count("\n## ") == 0
    assert len(result["text"]) < len(full["text"])


def test_bad_section_lists_headings(library_dir) -> None:
    result = _read(library_dir, file="50", section="zzz-no-such-heading")
    assert "error" in result and result["headings"] == _read(library_dir, file="50")["headings"]


def test_large_file_returns_headings_and_first_section(tmp_path) -> None:
    body = "## Alpha\n" + "a" * 100 + "\n## Beta\n" + "b" * LARGE_FILE_CHARS + "\n"
    (tmp_path / "01-big.md").write_text("# Big\n\n" + body)
    result = handle_read_library({"file": "big"}, library_dir=tmp_path)
    assert result["headings"] == ["Alpha", "Beta"]
    assert "Alpha" in result["text"] and "bbbb" not in result["text"]
    assert "section" in result["text"]
    assert result["truncated"] is True
    assert "bbbb" in handle_read_library({"file": "big", "section": "beta"}, library_dir=tmp_path)["text"]


def test_unknown_file_lists_close_matches(library_dir) -> None:
    result = _read(library_dir, file="goal-settin")
    assert result["code"] == "read_library_error"
    assert "50-goal-setting.md" in result["close_matches"]
    assert "error" in _read(library_dir, file="999")


@pytest.mark.parametrize("bad", [
    "../ROADMAP.md", "../../etc/passwd", "/etc/passwd", "research-dossiers/x.md",
    "review-cards/03-periodization.yaml", "..", "50/../../x", "C:\\x", "50-goal-setting.md\x00",
])
def test_traversal_and_subdirectories_rejected(library_dir, bad) -> None:
    result = _read(library_dir, file=bad)
    assert "error" in result and "text" not in result


def test_missing_args_and_no_library_are_errors(library_dir) -> None:
    assert "error" in _read(library_dir)
    assert "error" in _read(library_dir, file="  ")
    assert "error" in handle_read_library({"file": "50"}, library_dir=None)


def test_registered_read_only_and_schema_is_short() -> None:
    schema = next(t for t in TOOLS_SCHEMA if t["name"] == "read_library")
    assert schema["input_schema"]["required"] == ["file"]
    assert len(schema["description"]) < 400
    assert "read_library" in READ_ONLY_TOOLS and "read_library" in HAIKU_TOOL_ALLOWLIST
