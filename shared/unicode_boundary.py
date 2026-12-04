"""Literal regex patterns and Unicode word boundaries for lexical matching."""
import re, sys, unicodedata
from functools import lru_cache


@lru_cache(maxsize=1)
def mark_pattern() -> str:
    """Match one Mn/Mc/Me character using the running Python Unicode database.

    Group adjacent code points to keep compiled regexes small.
    """
    ranges: list[str] = []
    start = end = -1
    for cp in range(sys.maxunicode + 1):
        if not unicodedata.category(chr(cp)).startswith("M"):
            continue
        if cp == end + 1:
            end = cp
            continue
        if start >= 0:
            ranges.append(_range(start, end))
        start = end = cp
    if start >= 0:
        ranges.append(_range(start, end))
    return "[" + "".join(ranges) + "]"


def _range(start: int, end: int) -> str:
    first = re.escape(chr(start))
    return first if start == end else first + "-" + re.escape(chr(end))


# Preserve the existing kana/CJK and symbol substring policy.
_LATIN_EDGE_CH = r"[^\W\u3040-\u30ff\u3400-\u9fff]"
_LATIN_EDGE_END = re.compile(rf"{_LATIN_EDGE_CH}$")


def nonascii_word_pattern(src: str) -> str:
    """Bound letter-like edges by words and all Unicode mark categories."""
    pat = re.escape(src)
    if re.match(_LATIN_EDGE_CH, src):
        pat = rf"(?<!{_LATIN_EDGE_CH})(?<!{mark_pattern()}){pat}"
    if _LATIN_EDGE_END.search(src):
        pat = rf"{pat}(?!{_LATIN_EDGE_CH}|{mark_pattern()})"
    return pat


def ascii_case_pattern(word: str) -> str:
    """Escape *word*; for ASCII words keep IGNORECASE ASCII-only (ı/İ/ſ/K ≠ i/s/k)."""
    return f"(?a:{re.escape(word)})" if word.isascii() else re.escape(word)


def ascii_apostrophe_word_pattern(word: str) -> str:
    """Bound ASCII literals at word and apostrophe edges (including Unicode neighbors)."""
    if not word.isascii():
        raise ValueError("expected ASCII text")
    pat = ascii_case_pattern(word)
    if re.match(r"\w", word):
        pat = r"(?<![\w'’])" + pat
    if re.search(r"\w$", word):
        pat += r"(?![\w'’])"
    return pat
