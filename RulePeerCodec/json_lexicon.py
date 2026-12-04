"""Exact JSON lexeme dictionary for shared-grammar experiments.

HDT-style term dictionaries inspire this transport-only operation. It neither
interprets RDF nor normalizes JSON. Lexemes retain quotes and escapes; all
other text (including whitespace) remains untouched except tilde escaping.
The output is a custom text representation, NOT valid JSON or RDF.
"""
from __future__ import annotations

import json
import re
from collections import Counter

_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
_KEY_SUFFIX = re.compile(r"[ \t\r\n]*:")
_REFERENCE = re.compile(r"~(?:~|([0-9]{1,3});)")
MAX_ENTRIES = 128


def _reject_constant(value):
    raise ValueError("nonstandard JSON constant: " + value)


def _check_json(text):
    # Numeric lexemes are opaque; no conversion to floating point or big int.
    # Duplicate keys are not collapsed in our output: parsing is validation only.
    try:
        json.loads(text, parse_int=str, parse_float=str,
                   parse_constant=_reject_constant)
    except RecursionError as exc:
        raise ValueError("JSON nesting exceeds parser limit") from exc


def validate_entries(entries, *, max_bytes):
    if type(entries) is not list or not 1 <= len(entries) <= MAX_ENTRIES:
        raise ValueError("json.lexicon needs 1..128 entries")
    seen = set()
    size = 0
    for entry in entries:
        if (type(entry) is not str or not _STRING.fullmatch(entry)
                or type(json.loads(entry)) is not str or entry in seen):
            raise ValueError("entries must be distinct complete JSON string lexemes")
        seen.add(entry)
        size += len(entry.encode("utf-8"))
        if size > max_bytes:
            raise ValueError("lexicon exceeds byte limit")


def _source(raw, max_bytes):
    if type(raw) is not bytes or len(raw) > max_bytes:
        raise ValueError("JSON source exceeds byte limit or is not bytes")
    text = raw.decode("utf-8")
    _check_json(text)
    return text


def candidates(raw, *, max_bytes, fine_grained=False):
    """Deterministic candidate dictionaries, not a tokenizer cost estimate.

    Rank repeated lexemes by gross UTF-8 payload savings. Offer several
    dictionary sizes; the caller's actual session counter decides adoption.
    Keys-only means discover entries from keys, then replace matching string
    lexemes in either position. Never learn from a different corpus implicitly.
    """
    yield from session_candidates((raw,), max_bytes=max_bytes, fine_grained=fine_grained)


def session_candidates(training, *, max_bytes, fine_grained=False):
    """Learn a frozen dictionary from explicitly supplied JSON documents only.

    Fine-grained search is opt-in for experiments; packet production keeps
    its bounded coarse search. The ranking is a byte heuristic, not tokens.
    """
    all_strings = Counter()
    keys = Counter()
    for raw in training:
        text = _source(raw, max_bytes)
        for match in _STRING.finditer(text):
            lexeme = match.group()
            all_strings[lexeme] += 1
            if _KEY_SUFFIX.match(text, match.end()):
                keys[lexeme] += 1
    sizes = (1, 2, 4, 8, 16, 32, 64, MAX_ENTRIES) if fine_grained else (8, 32, MAX_ENTRIES)
    seen = set()
    for label, counts in (("keys", keys), ("strings", all_strings)):
        ranked = sorted(
            (lexeme for lexeme, count in counts.items()
             if count > 1 and len(lexeme.encode("utf-8")) > 5),
            key=lambda lexeme: (
                -counts[lexeme] * (len(lexeme.encode("utf-8")) - 5), lexeme),
        )
        for limit in sizes:
            entries = []
            size = 0
            for entry in ranked:
                length = len(entry.encode("utf-8"))
                if size + length > max_bytes:
                    continue
                entries.append(entry)
                size += length
                if len(entries) == limit:
                    break
            signature = tuple(entries)
            if entries and signature not in seen:
                validate_entries(entries, max_bytes=max_bytes)
                seen.add(signature)
                yield f"json.lexicon-{label}-{limit}", entries


def encode_lexemes(raw, entries, *, max_bytes):
    """Replace only whole JSON string lexemes; escape literal marker chars."""
    validate_entries(entries, max_bytes=max_bytes)
    text = _source(raw, max_bytes)
    index = {entry: i for i, entry in enumerate(entries)}
    parts = []
    end = 0
    for match in _STRING.finditer(text):
        parts.append(text[end:match.start()].replace("~", "~~"))
        lexeme = match.group()
        if lexeme in index:
            parts.append(f"~{index[lexeme]};")
        else:
            parts.append(lexeme.replace("~", "~~"))
        end = match.end()
    parts.append(text[end:].replace("~", "~~"))
    return "".join(parts)


def decode_lexemes(text, entries, *, max_bytes):
    """Bound expansion before appending; reject malformed or noncanonical refs."""
    validate_entries(entries, max_bytes=max_bytes)
    if type(text) is not str or len(text) > 3 * max_bytes:
        raise ValueError("lexicon payload exceeds limit or is not text")
    raw = bytearray()

    def append(part):
        data = part.encode("utf-8")
        if len(raw) + len(data) > max_bytes:
            raise ValueError("decoded JSON exceeds byte limit")
        raw.extend(data)

    pos = 0
    while pos < len(text):
        marker = text.find("~", pos)
        if marker < 0:
            append(text[pos:])
            break
        append(text[pos:marker])
        match = _REFERENCE.match(text, marker)
        if match is None:
            raise ValueError("malformed lexicon reference")
        number = match.group(1)
        if number is None:
            append("~")
        else:
            index = int(number)
            if str(index) != number or index >= len(entries):
                raise ValueError("invalid lexicon reference")
            append(entries[index])
        pos = match.end()

    result = bytes(raw)
    if encode_lexemes(result, entries, max_bytes=max_bytes) != text:
        raise ValueError("noncanonical lexicon payload")
    return result
