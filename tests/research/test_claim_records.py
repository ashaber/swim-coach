import pytest
from pydantic import ValidationError

from swim_research.records import ClaimRecord, Verdict

RECORD = {
    "claim_id": "48-stimulus-progression#short-intervals-01",
    "claim": "Short intervals improved 20-minute power more than long intervals.",
    "claimed_population": "trained cyclists",
    "source_id": "S01",
    "source_citation": "Superior performance improvements in elite cyclists, Ronnestad et al., 2020",
    "source_scope": "abstract",
    "excerpt": "mean power output during the 20-min all-out trial",
}
VERDICT = {
    "reason": "The source reports the same comparison and result.",
    "verdict": "supported",
    "gap": None,
    "population_match": "same",
    "population_note": None,
}


def test_record_accepts_a_complete_claim() -> None:
    assert ClaimRecord(**RECORD).claim_id == RECORD["claim_id"]


def test_record_rejects_an_unknown_field() -> None:
    with pytest.raises(ValidationError):
        ClaimRecord(**RECORD, study_population="63 trained cyclists")


@pytest.mark.parametrize("field", [f for f in RECORD if f != "source_scope"])
@pytest.mark.parametrize("blank", ["", " \n"])
def test_record_rejects_a_blank_field(field: str, blank: str) -> None:
    with pytest.raises(ValidationError):
        ClaimRecord(**{**RECORD, field: blank})


def test_record_rejects_an_unknown_source_scope() -> None:
    with pytest.raises(ValidationError):
        ClaimRecord(**{**RECORD, "source_scope": "summary"})


@pytest.mark.parametrize(
    "identifier",
    ["https://example.com/paper", "www.example.com", "example.com/paper", "nih.gov", "pubmed.ncbi.nlm.nih.gov/11726481", "PMC1234567", "PMID 11726481", "PubMed: 11726481", "doi:10.1234/x", "10.1234/x"],
)
def test_record_rejects_a_url_or_database_id_in_the_citation(identifier: str) -> None:
    with pytest.raises(ValidationError, match="title, authors and year"):
        ClaimRecord(**{**RECORD, "source_citation": f"A title, An Author, 2020, {identifier}"})


def test_record_accepts_a_journal_named_like_a_website() -> None:
    citation = "A title, An Author, 2015, E-balonmano.com: Revista de Ciencias del Deporte"
    assert ClaimRecord(**{**RECORD, "source_citation": citation}).source_citation == citation


def test_verdict_accepts_a_supported_claim_with_no_gap() -> None:
    assert Verdict(**VERDICT).gap is None


def test_verdict_rejects_an_unknown_field() -> None:
    with pytest.raises(ValidationError):
        Verdict(**VERDICT, confidence=0.9)


def test_verdict_rejects_a_gap_on_a_supported_claim() -> None:
    with pytest.raises(ValidationError, match="gap"):
        Verdict(**{**VERDICT, "gap": "Something is missing."})


@pytest.mark.parametrize("verdict", ["overstated", "unsupported", "contradicted", "unclear"])
@pytest.mark.parametrize("gap", [None, "", "  "])
def test_verdict_needs_a_gap_unless_supported(verdict: str, gap: str | None) -> None:
    with pytest.raises(ValidationError, match="gap"):
        Verdict(**{**VERDICT, "verdict": verdict, "gap": gap})


def test_supported_claim_can_still_explain_a_different_population() -> None:
    note = "The source studied runners, not swimmers."
    result = Verdict(**{**VERDICT, "population_match": "different", "population_note": note})
    assert (result.verdict, result.gap, result.population_note) == ("supported", None, note)


@pytest.mark.parametrize("match", ["adjacent", "different", "unclear"])
@pytest.mark.parametrize("note", [None, "", "  "])
def test_verdict_needs_a_population_note_unless_same(match: str, note: str | None) -> None:
    with pytest.raises(ValidationError, match="population_note"):
        Verdict(**{**VERDICT, "population_match": match, "population_note": note})


def test_verdict_rejects_a_population_note_when_same() -> None:
    with pytest.raises(ValidationError, match="population_note"):
        Verdict(**{**VERDICT, "population_note": "They differ."})
