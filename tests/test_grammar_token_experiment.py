"""Regression tests for the real transient grammar and shared session counter."""
from __future__ import annotations

import json
import pytest

from RulePeerCodec.session_cost import measure_transformed_session
from scripts.grammar_token_experiment import ALPHABETS, _break_even, cases, experiment, load_counter


class ExistingStyleFakeCodec:
    """Test double in the same shape as temporary_grammar's existing FakeCodec."""

    @staticmethod
    def alphabet_encode(data, alphabet):
        assert len(set(alphabet)) == 64
        return "K" + data.hex()

    @staticmethod
    def alphabet_decode(text, alphabet):
        if not text.startswith("K"):
            raise ValueError("invalid spell")
        return bytes.fromhex(text[1:])


class ExistingStyleFakeSSIS:
    @staticmethod
    def pack_sequence(seq, kind):
        allowed = {"dna": "ACGT", "rna": "ACGU", "protein": "ACDEFGHIKLMNPQRSTVWY"}[kind]
        if set(seq) - set(allowed):
            raise ValueError("unsupported residue")
        return b"SQS1:" + kind.encode() + b":" + seq.encode("ascii")

    @staticmethod
    def unpack_sequence(data, *, expected_kind):
        prefix = b"SQS1:" + expected_kind.encode() + b":"
        if not data.startswith(prefix):
            raise ValueError("wrong kind")
        return expected_kind, data[len(prefix):].decode("ascii")


def test_five_alphabets_are_distinct_nfc_safe_and_size_64():
    import unicodedata
    assert set(ALPHABETS) == {"hiragana", "katakana", "kanji", "emoji", "mixed"}
    for alphabet in ALPHABETS.values():
        assert len(alphabet) == len(set(alphabet)) == 64
        assert unicodedata.normalize("NFC", alphabet) == alphabet
        assert not any(c.isspace() for c in alphabet)


def test_fixed_inputs_cover_four_kinds():
    data = cases()
    assert set(data) == {"dna", "rna", "protein", "json"}
    assert set(data["dna"]) == set(b"ACGT")
    assert set(data["rna"]) == set(b"ACGU")
    assert b"ACDEFGHIKLMNPQRSTVWY" in data["protein"]
    assert "🍠" in data["json"].decode("utf-8")


def test_real_grammar_roundtrip_and_costs_are_separate():
    result = experiment(codec=ExistingStyleFakeCodec, packer=ExistingStyleFakeSSIS,
                        repeats=4)
    rows = [r for r in result["results"] if r["status"] == "measured"]
    assert len(rows) == 5 * (3 * 5 + 3)
    assert all(row["exact_roundtrip"] for row in rows)
    assert all(row["tokenizer_tokens"] is None and row["session_tokens"] is None for row in rows)
    assert all(row["session_utf8"]["setup"] == row["grammar_share_utf8_bytes"] for row in rows)
    assert all(row["session_utf8"]["original_total"] == row["original_utf8_bytes"] * 4 for row in rows)
    assert all(row["session_utf8"]["per_turn"]["exact_roundtrip"] for row in rows)
    emoji_dna = next(row for row in rows if row["kind"] == "dna"
                     and row["charset"] == "emoji" and row["method"] == "text.map")
    assert emoji_dna["utf8_bytes"] == 4 * emoji_dna["display_codepoints"]
    assert emoji_dna["utf8_bytes"] > emoji_dna["original_utf8_bytes"]
    assert emoji_dna["break_even_utf8"] is None


def test_actual_counter_used_for_setup_payload_and_turns():
    calls = []

    def tokenizer(text):
        calls.append(text)
        return len(text) // 3 + (1 if text else 0)

    result = experiment(codec=ExistingStyleFakeCodec, tokenizer=tokenizer,
                        tokenizer_name="test-double", repeats=2)
    row = next(row for row in result["results"] if row["method"] == "text.map")
    assert row["tokenizer_tokens"] == tokenizer("x" * row["display_codepoints"])
    assert row["grammar_share_tokens"] == row["session_tokens"]["setup"]
    assert row["session_tokens"]["original_total"] == 2 * row["session_tokens"]["per_turn"]["original"]
    assert row["session_tokens"]["exact_roundtrip"]
    assert len(calls) > 0


def test_break_even_is_strict_and_can_exceed_repeats():
    assert _break_even(10, 6, 4) == 6
    assert _break_even(10, 4, 4) is None
    assert _break_even(10, 4, 6) is None
    session = measure_transformed_session(
        ["AAAA"] * 5, setup_wire="1234567890", encode=lambda _: "AA",
        decode=lambda _: "AAAA", recovery_messages=["A"] * 5,
    )
    assert session["setup"] == 10
    assert session["net_saved"] == -5
    assert session["first_saving_turn"] is None
    with pytest.raises(ValueError, match="recovery"):
        measure_transformed_session(["a"], setup_wire="", encode=lambda x: x,
                                    decode=lambda x: x, recovery_messages=[])


def test_false_roundtrip_must_not_be_marked_beneficial():
    session = measure_transformed_session(
        ["AAAA"] * 4, setup_wire="", encode=lambda _: "X", decode=lambda _: "BAD",
    )
    assert session["exact_roundtrip"] is False
    assert session["beneficial"] is False
    assert session["first_saving_turn"] is None


def test_no_fabricated_token_measurement_without_tokenizer(monkeypatch):
    assert load_counter("none") == (None, "tokenizer not requested")
    import scripts.tokenizer_compat as tc

    def unavailable(_):
        raise ImportError("tiktoken missing")

    monkeypatch.setattr(tc, "_tik", unavailable)
    counter, reason = load_counter("o200k_base")
    assert counter is None and "ImportError" in reason
    result = experiment(codec=ExistingStyleFakeCodec, repeats=1, tokenizer=counter)
    assert result["tokenizer_tokens"] is None


def test_missing_packer_never_approximates_ssis():
    result = experiment(codec=ExistingStyleFakeCodec, repeats=1)
    assert not any(row["method"].startswith("ssis.pack") for row in result["results"])


def test_output_serializes_unicode_and_null_without_nan():
    report = experiment(codec=ExistingStyleFakeCodec, repeats=1)
    blob = json.dumps(report, ensure_ascii=False, allow_nan=False)
    assert "🍠" not in blob
    assert "tokenizer_tokens" in blob
    assert "null" in blob

def test_existing_base64_baselines_and_full_recovery_are_accounted():
    result = experiment(codec=ExistingStyleFakeCodec, repeats=3)
    assert set(result["baselines"]) == {"dna", "rna", "protein", "json"}
    assert all([m["method"] for m in methods] == ["base64url", "base64url-deflate"]
               for methods in result["baselines"].values())
    row = next(r for r in result["results"] if r["status"] == "measured")
    expected = row["session_utf8"]["compressed_total"] + 3 * row["original_utf8_bytes"]
    assert row["session_utf8_full_resend"]["compressed_total"] == expected
    assert row["session_utf8_full_resend"]["beneficial"] is False
    assert row["session_tokens_full_resend"] is None


def test_mixed_substitution_uses_all_four_scripts_even_for_four_symbols():
    from scripts.grammar_token_experiment import _map_grammar

    target = _map_grammar("ACGT", ALPHABETS["mixed"])["steps"][0]["target"]
    assert len(target) == 4
    for charset in ("hiragana", "katakana", "kanji", "emoji"):
        assert len(set(target) & set(ALPHABETS[charset])) == 1


@pytest.mark.parametrize("setup,original,encoded,recovered,profitable", [
    (10, 6, 4, 5, 6), (11, 6, 4, 6, 6), (0, 6, 4, 1, 1),
    (10, 4, 4, None, None), (0, 4, 4, 1, None), (0, 3, 4, None, None),
])
def test_equality_and_first_strict_saving(setup, original, encoded, recovered, profitable):
    assert _break_even(setup, original, encoded, strict=False) == recovered
    assert _break_even(setup, original, encoded) == profitable


def test_qwen_loader_and_unavailable_measurement(monkeypatch):
    from scripts import tokenizer_compat

    names = []

    def load(name):
        names.append(name)
        return len

    monkeypatch.setattr(tokenizer_compat, "_hf", load)
    counter, reason = load_counter("qwen3")
    assert names == ["qwen3"]
    assert reason is None and counter("") == 0 and counter("abc") == 3

    def offline(name):
        raise OSError("tokenizer file unavailable")

    monkeypatch.setattr(tokenizer_compat, "_hf", offline)
    counter, reason = load_counter("qwen3")
    assert counter is None and "unavailable" in reason
    row = experiment(codec=ExistingStyleFakeCodec, tokenizer=counter, repeats=1)["results"][0]
    assert all(row[k] is None for k in ("tokenizer_tokens", "grammar_share_tokens",
                                        "cost_recovered_tokens", "break_even_tokens"))
    assert row["grammar_share_utf8_bytes"] > 0 and row["exact_roundtrip"]


@pytest.mark.parametrize("name", ["o200k_base", "cl100k_base", "qwen3"])
def test_measured_matrix_with_real_checkouts(name):
    import csv
    import os
    from pathlib import Path
    from scripts.compare_spell_alphabets import _load_codec, _load_packer

    cccc = os.environ.get("TALKCOMPRESS_CCCC_ROOT")
    ssis = os.environ.get("TALKCOMPRESS_SSIS_ROOT")
    if not (cccc and ssis):
        pytest.skip("set TALKCOMPRESS_CCCC_ROOT and TALKCOMPRESS_SSIS_ROOT for the measured matrix")
    counter, reason = load_counter(name)
    if counter is None:
        pytest.skip(reason)
    _, codec = _load_codec(cccc)
    result = experiment(codec=codec, packer=_load_packer(ssis), tokenizer=counter,
                        tokenizer_name=name, repeats=64)

    path = Path(__file__).resolve().parents[1] / "docs/grammar-token-measurements.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        expected = [r for r in csv.DictReader(stream) if r["tokenizer"] == name]
    assert len(result["results"]) == len(expected) == 90
    for row, reference in zip(result["results"], expected, strict=True):
        assert row["exact_roundtrip"]
        for key, value in reference.items():
            if key != "tokenizer":
                assert ("" if row[key] is None else str(row[key])) == value, (name, key, row["kind"])
        for unit in ("tokens", "utf8"):
            session = row[f"session_{unit}"]
            expected_first = row[f"break_even_{unit}"]
            assert session["first_saving_turn"] == (
                expected_first if expected_first is not None and expected_first <= 64 else None)
            assert session["compressed_total"] == session["setup"] + 64 * session["per_turn"]["encoded"]


def test_inline_json_and_grammar_cli_preserve_wire(capsys, monkeypatch):
    from scripts import grammar_token_experiment as bench

    monkeypatch.setattr(bench, "_load_codec", lambda _: (None, ExistingStyleFakeCodec))
    source = ' "日本" '
    grammar = json.dumps({"version": 1, "steps": [{"op": "cccc.spell",
                                                  "alphabet": ALPHABETS["hiragana"]}]},
                         ensure_ascii=False, indent=2)
    bench.main(["--cccc-root", ".", "--input-json", source, "--grammar-json", grammar,
                "--tokenizer", "none", "--repeats", "2"])
    doc = json.loads(capsys.readouterr().out)
    assert doc["dataset"] == "inline-json"
    row, = doc["results"]
    assert row["exact_roundtrip"] and row["original_utf8_bytes"] == len(source.encode())
    assert row["grammar_share_utf8_bytes"] == len(grammar.encode())
    assert row["session_utf8"]["setup"] == len(grammar.encode())


@pytest.mark.parametrize("options", [
    {"input_json": "invalid"}, {"input_json": '"漢"' * 8192},
    {"grammar_json": "{}"}, {"input_json": "0", "grammar_json": "null"},
])
def test_inline_invalid_inputs(options):
    with pytest.raises(ValueError):
        experiment(codec=ExistingStyleFakeCodec, **options)
