"""The claim being checked, and the answer the validator may give."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, model_validator

NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

# An earlier research pass invented links and database IDs, so sources are named by title, authors
# and year (library/00-conventions.md).
_LINK_OR_DATABASE_ID = re.compile(
    r"https?://|\bwww\.|\.(?:com|gov|net|org)/|\bnih\.gov\b|"
    r"\bPMC\d+|\b(?:PMID|PubMed)\s*:?\s*\d+|\bdoi\s*:|\b10\.\d{4,}/", re.IGNORECASE
)


class ClaimRecord(BaseModel):
    """One claim and the one source passage cited for it."""

    model_config = ConfigDict(extra="forbid")

    claim_id: NonBlank
    claim: NonBlank
    claimed_population: NonBlank
    source_id: NonBlank
    source_citation: NonBlank
    source_scope: Literal["abstract", "full_text"]
    excerpt: NonBlank

    @field_validator("source_citation")
    @classmethod
    def citation_has_no_link_or_database_id(cls, value: str) -> str:
        if _LINK_OR_DATABASE_ID.search(value):
            raise ValueError("cite by title, authors and year, not by link or database ID")
        return value


class Verdict(BaseModel):
    """What the validator concluded. A failed call is never a Verdict."""

    model_config = ConfigDict(extra="forbid")

    reason: NonBlank
    verdict: Literal["supported", "overstated", "unsupported", "contradicted", "unclear"]
    gap: str | None
    population_match: Literal["same", "adjacent", "different", "unclear"]
    population_note: str | None

    @model_validator(mode="after")
    def explanations_match_the_answers(self) -> "Verdict":
        _require_explanation("gap", self.gap, needed=self.verdict != "supported", unless="supported")
        _require_explanation(
            "population_note", self.population_note, needed=self.population_match != "same", unless="same"
        )
        return self


def _require_explanation(field: str, value: str | None, *, needed: bool, unless: str) -> None:
    if needed and not (value and value.strip()):
        raise ValueError(f"{field} must be filled in unless the answer is '{unless}'")
    if not needed and value is not None:
        raise ValueError(f"{field} must be null when the answer is '{unless}'")
