"""Checks that an excerpt really is a quote from the stored source text. No model involved."""

import re
import unicodedata

_SAME_CHARACTER = str.maketrans({
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
})

# (end of the text before a point, start of the text after it). A match means that point falls inside
# a word, number or signed value, so a quote that starts or ends there could change what was said.
# Strict on purpose: when unsure it rejects, and quoting a little more text fixes it.
_CUTS = tuple((re.compile(before), re.compile(after)) for before, after in (
    (r"\w$", r"\w"),                        # rid|ers, 1|5
    (r"\w$", r"['-]\w"),                    # well|-trained, don|'t, 5|-10
    (r"\w['-]$", r"\w"),                    # non-|significant
    (r"\d$", r"[.,:/·]\d"),                 # 4|.7
    (r"\d[,:/·]$", r"\d"),                  # 1,|200
    (r"(?<![^\W\d])\.$", r"\d"),            # 4.|7, .|5 (but not a footnote: "power.|5")
    (r"\d$", r"\s\d{3}(?!\d)"),             # 1| 200
    (r"\d\s$", r"\d{3}(?!\d)"),             # 1 |200
    (r"\S$", r"[\^⁺⁻]"),                    # 10|^2, 10|⁻⁶
    (r"[\^⁺⁻]$", r"\S"),                    # 10^|2
    (r"\d$", r"\s?%"),                      # 15|%
    (r"\d%?$", r"\s?[-±×]\s?\.?\d"),        # 5| - 10, 5%|-10%, 1288.7| ± 62.6
    (r"[-+±×<>≤≥=~≈∼≃≅≦≧⩽⩾≪≫]\s?$", r"\.?\d"),  # -|1.4, p < |0.05
))
_CUT_CONTEXT = 5  # characters a pattern above can look at on either side


def normalize(text: str) -> str:
    """Make typographic variants equal without changing what the text says.

    NFC, not NFKC: NFKC turns 10² into 102, so a changed number could pass.
    """
    visible = "".join(c for c in text if unicodedata.category(c) != "Cf")  # e.g. soft hyphens
    text = unicodedata.normalize("NFC", visible).translate(_SAME_CHARACTER)
    return re.sub(r"\s+", " ", text).strip()


def excerpt_in_source(excerpt: str, source_text: str) -> bool:
    """Whether the excerpt appears in the source as one unbroken run of whole words and numbers."""
    needle, source = normalize(excerpt), normalize(source_text)
    if not needle:
        return False
    start = source.find(needle)
    while start != -1:
        if not _is_cut(source, start) and not _is_cut(source, start + len(needle)):
            return True
        start = source.find(needle, start + 1)
    return False


def _is_cut(source: str, position: int) -> bool:
    before = source[max(0, position - _CUT_CONTEXT):position]
    after = source[position:position + _CUT_CONTEXT]
    return any(b.search(before) and a.match(after) for b, a in _CUTS)
