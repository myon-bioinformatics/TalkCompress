"""Exact lexical round trips for JSON dictionaries, including ONTO-shaped data."""
import json
import os
from pathlib import Path

import pytest

from RulePeerCodec.json_lexicon import candidates, decode_lexemes, encode_lexemes
from scripts.compare_spell_alphabets import decode, encode, validate

LIMIT = 8192


def grammar(entries):
    return {"version": 1, "steps": [{"op": "json.lexicon", "entries": entries}]}


def test_exact_json_lexemes_preserve_whitespace_escapes_duplicate_keys_and_numbers():
    raw = (' \r\n{"長いキー" : "~0;","長いキー": "\\u65e5\\u672c",'
           '"subject":"<urn:otl:日本>","object":"<urn:otl:日本>",'
           '"decimal": 1.2300e+4,"different":"日本"}\r\n').encode()
    entries = ['"長いキー"', '"<urn:otl:日本>"', r'"\u65e5\u672c"']
    wire = encode(raw, grammar(entries))
    assert '~0;' in wire and '~~0;' in wire
    assert wire.count("~1;") == 2
    assert decode(wire, grammar(entries)) == raw
    assert '"different":"日本"' in wire
    assert "1.2300e+4" in wire


def test_dictionary_never_rewrites_substrings_or_different_lexical_spellings():
    raw = r'["日本","日本語","\u65e5\u672c","日本"]'.encode()
    entries = ['"日本"']
    wire = encode_lexemes(raw, entries, max_bytes=LIMIT)
    assert wire == r'[~0;,"日本語","\u65e5\u672c",~0;]'
    assert decode_lexemes(wire, entries, max_bytes=LIMIT) == raw


def test_onto_statement_rows_preserve_order_direction_language_type_and_duplicates():
    rows = [
        {"subject": "<urn:otl:A>", "predicate": "<urn:otl:knows>", "object": "<urn:otl:B>"},
        {"subject": "<urn:otl:B>", "predicate": "<urn:otl:knows>", "object": "<urn:otl:A>"},
        {"subject": "<urn:otl:A>", "predicate": "<urn:otl:knows>", "object": "<urn:otl:A>"},
        {"subject": "<urn:otl:A>", "predicate": "<urn:otl:label>", "object": '"夜間"@ja'},
        {"subject": "<urn:otl:A>", "predicate": "<urn:otl:confidence>",
         "object": '"01"^^<http://www.w3.org/2001/XMLSchema#integer>'},
    ]
    # This is a synthetic transport fixture, not a valid duplicate RDF graph.
    # Compression must never deduplicate or 'repair' the source data.
    raw = (json.dumps(rows + rows, ensure_ascii=False, indent=2) + "\n").encode()
    choices = list(candidates(raw, max_bytes=LIMIT))
    assert choices == list(candidates(raw, max_bytes=LIMIT))
    assert choices
    for _, entries in choices:
        wire = encode(raw, grammar(entries))
        restored = decode(wire, grammar(entries))
        assert restored == raw
        assert json.loads(restored) == rows + rows
    assert min(len(encode(raw, grammar(entries)).encode()) for _, entries in choices) < len(raw)


@pytest.mark.parametrize("entries", [[], ['"x"', '"x"'], ['x'], ['"x" "y"'], [1], ['"x\n"']])
def test_invalid_lexical_dictionaries_fail_closed(entries):
    with pytest.raises(ValueError):
        validate(grammar(entries))


@pytest.mark.parametrize("wire", ["~", "~x", "~01;", "~1;", '"x"', "~0;~", "~0;~0;"])
def test_malformed_or_noncanonical_payload(wire):
    with pytest.raises(ValueError):
        decode(wire, grammar(['"x"']))


def test_expansion_cap_invalid_json_and_unsupported_composition():
    with pytest.raises(ValueError, match="byte limit"):
        decode_lexemes("[" + ",".join(["~0;"] * 100) + "]",
                        ['"' + "x" * 100 + '"'], max_bytes=LIMIT)
    for raw in (b'NaN', b'{"bad": Infinity}', b'{broken}', b'\xff'):
        with pytest.raises(ValueError):
            encode(raw, grammar(['"x"']))
    spec = grammar(['"x"'])
    spec["steps"].insert(0, {"op": "deflate"})
    with pytest.raises(ValueError, match="sole step"):
        validate(spec)


def test_real_onto_fixture_if_explicit_checkout():
    root = os.getenv("TALKCOMPRESS_ONTO_ROOT")
    if not root:
        pytest.skip("set TALKCOMPRESS_ONTO_ROOT to an explicit ONTO checkout")
    raw = (Path(root) / "examples/kg-p01.json").read_bytes()
    choices = list(candidates(raw, max_bytes=LIMIT))
    assert choices
    for _, entries in choices:
        assert decode(encode(raw, grammar(entries)), grammar(entries)) == raw


@pytest.mark.parametrize("name", ["o200k_base", "cl100k_base", "qwen3"])
def test_real_tokenizer_onto_session_if_explicit_checkout(name):
    from scripts.compare_spell_alphabets import load_counter
    from RulePeerCodec.session_cost import measure_framed_session

    root = os.getenv("TALKCOMPRESS_ONTO_ROOT")
    if not root:
        pytest.skip("set TALKCOMPRESS_ONTO_ROOT for the real fixture benchmark")
    counter, reason = load_counter(name, exact_wire=True)
    if counter is None:
        pytest.skip(reason)
    raw = (Path(root) / "examples/kg-p01.json").read_bytes()
    original = raw.decode("utf-8")
    for method, entries in candidates(raw, max_bytes=LIMIT):
        spec = grammar(entries)
        setup = json.dumps(spec, ensure_ascii=False, separators=(",", ":"))
        peer = json.loads(setup)
        report = measure_framed_session(
            [original] * 8, setup_wire=setup,
            encode=lambda text: encode(text.encode(), spec),
            decode=lambda text: decode(text, peer).decode(),
            count=counter, unit="tokens",
        )
        assert report["exact_roundtrip"]
        assert report["original_total"] == counter(json.dumps(
            {"messages": [original] * 8}, ensure_ascii=False, separators=(",", ":")))
        assert report["beneficial"] == (report["net_saved"] > 0)
        print(name, method, report)
