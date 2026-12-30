import pytest

from swim_research.excerpt import excerpt_in_source

SOURCE = "Power rose 4.7% in one group. Neither group improved VO2max."


@pytest.mark.parametrize(
    ("excerpt", "source"),
    [
        ("Power rose 4.7% in one group.", SOURCE),
        (SOURCE, SOURCE),
        ("Power rose\n  4.7% in", SOURCE),
        ("the athletes' \"easy\" pace", "Riders kept the athletes\u2019 \u201ceasy\u201d pace."),
        ("a 5-10% gain", "They saw a 5\u201310% gain."),
        ("changed by -1.4%", "Power changed by \u22121.4%."),
        ("p < 0.05", "The effect was real (p < 0.05)."),
        ("10^2 cells", "about 10^2 cells"),
        # Invisible characters, such as soft hyphens, are ignored.
        ("an insignificant change", "an in\u00adsignificant\u200b change"),
        # A footnote number run onto the end of a sentence is not a decimal.
        ("It improved performance.", "It improved performance.5 Others disagree."),
        ("peak 1288.7 \u00b1 62.6 W", "a peak 1288.7 \u00b1 62.6 W was seen"),
        # An earlier, cut-off occurrence doesn't hide a later whole one.
        ("5% faster", "One was 15% faster, the other 5% faster."),
    ],
)
def test_accepts_an_unbroken_quote(excerpt: str, source: str) -> None:
    assert excerpt_in_source(excerpt, source)


@pytest.mark.parametrize(
    ("excerpt", "source"),
    [
        ("Power rose 4.8% in one group.", SOURCE),
        ("Power rose 4.7% ... improved VO2max.", SOURCE),
        ("In one group power rose 4.7%", SOURCE),
        ("", SOURCE),
        (" \n", SOURCE),
        ("Power rose", ""),
        ("102", "10\u00b2"),
        ("10\u00b2", "102"),
    ],
)
def test_rejects_text_the_source_does_not_contain(excerpt: str, source: str) -> None:
    assert not excerpt_in_source(excerpt, source)


@pytest.mark.parametrize(
    ("excerpt", "source"),
    [
        ("5% faster", "Riders were 15% faster"),
        ("5% faster", "Riders were 12.5% faster"),
        (".5% faster", "Riders were 12.5% faster"),
        ("200 metres", "They swam 1,200 metres"),
        ("rose by 4", "It rose by 4.7%"),
        ("rose by 4.", "It rose by 4.7%"),
        ("rose by 15", "It rose by 15%"),
        ("rose by 15", "It rose by 15 %"),
        ("about 10", "about 10^2 cells"),
        ("about 10", "about 10\u00b2 cells"),
        ("2 cells", "about 10^2 cells"),
        ("30 s work", "15/30 s work"),
        ("trained men", "untrained men"),
        ("the ride", "the riders"),
        ("significant change", "a non-significant change"),
        ("riders were well", "riders were well-trained"),
        ("significant change", "an in\u00adsignificant change"),
        ("riders don", "riders don\u2019t improve"),
        ("5% faster", "Riders were .5% faster"),
        ("05 for power", "p < .05 for power"),
        ("200 metres", "They swam 1 200 metres"),
        ("200 metres", "They swam 1\u2009200 metres"),
        ("They swam 1", "They swam 1 200 metres"),
        ("rose by 4", "It rose by 4\u00b77%"),
        ("7% rise", "a 4\u00b77% rise"),
        ("about 10", "about 10\u207b\u2076 M"),
        ("rose by 1.5", "rose by 1.5 \u00d7 10^6"),
    ],
)
def test_rejects_a_quote_cut_inside_a_word_or_number(excerpt: str, source: str) -> None:
    assert not excerpt_in_source(excerpt, source)


@pytest.mark.parametrize(
    ("excerpt", "source"),
    [
        ("1.4% change", "a \u22121.4% change"),
        ("1.4% change", "a \u2212 1.4% change"),
        ("10% gain", "a 5\u201310% gain"),
        ("-10% gain", "a 5\u201310% gain"),
        ("0.05 for power", "p < 0.05 for power"),
        ("the p value was <", "the p value was <0.05"),
        ("0.05 for power", "p <= 0.05 for power"),
        ("20 riders", "\u2248 20 riders"),
        ("rose by 5", "rose by 5 \u2013 10%"),
        ("peak 1288.7", "peak 1288.7 \u00b1 62.6 W"),
        ("rose by 5%", "rose by 5%\u201310%"),
        ("rose by 5%", "rose by 5% \u00b1 2%"),
        *(("20 riders", f"{sign}20 riders") for sign in "\u223c\u2243\u2245\u2266\u2267\u2a7d\u2a7e\u226a\u226b"),
    ],
)
def test_rejects_a_quote_that_drops_a_sign_range_or_comparison(excerpt: str, source: str) -> None:
    assert not excerpt_in_source(excerpt, source)
