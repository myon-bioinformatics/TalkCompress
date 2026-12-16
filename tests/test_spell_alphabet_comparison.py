"""📜 talklib/compare_spell_alphabets.py: compare (base64url · DEFLATE · CCCC spell · SSIS SQS1), grammar (allowlisted reversible
steps) and experiment (real tokens and the grammar's sharing cost)."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zlib

import pytest

from RulePeerCodec.session_cost import measure_transformed_session
from talklib.compare_spell_alphabets import (ALPHABETS, _break_even, _load_codec, _load_packer, _map_grammar, cases,
                                             compare_bytes, compare_sequence, decode, encode, experiment,
                                             samples, validate)
from talklib.tokenizer import load_counter

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "talkcompress.py"


class DummyCodec:
    @staticmethod
    def alphabet_validate(symbols):
        if not isinstance(symbols, str) or len(set(symbols)) != len(symbols):
            raise ValueError("invalid symbols")
        return symbols

    @staticmethod
    def alphabet_encode(raw, symbols):
        return "漢" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    @staticmethod
    def alphabet_decode(text, symbols):
        return base64.urlsafe_b64decode(text[1:] + "=" * (-(len(text)-1) % 4))


def test_samples_are_deterministic_and_synthetic():
    assert samples() == samples()
    assert set(samples()) == {"dna-acgt", "protein-20-aa", "world-json", "entropy-bytes"}
    assert all(len(b) <= 8192 for b in samples().values())


def test_codepoints_are_not_utf8_bytes_and_deflate_is_explicit():
    metrics = compare_bytes(b"ACGT" * 250, alphabet="漢😀", codec=DummyCodec)
    assert [m["method"] for m in metrics] == ["base64url", "base64url-deflate", "cccc-spell", "cccc-spell-deflate"]
    baseline, zipped, spa, spa_zip = metrics
    assert baseline["display_codepoints"] == baseline["utf8_bytes"]
    assert spa["utf8_bytes"] > spa["display_codepoints"]
    assert zipped["deflate"]
    assert zipped["encoded_payload_bytes"] < baseline["source_bytes"]
    assert spa_zip["deflate"]
    assert all(m["source_bytes"] == 1000 for m in metrics)


def test_no_deflate_when_it_cannot_shorten_bytes():
    raw = bytes(range(256))
    cases = compare_bytes(raw, alphabet="漢😀", codec=DummyCodec)
    assert all(not case["deflate"] for case in cases)
    assert all(case["source_bytes"] == 256 for case in cases)


def test_invalid_roundtrip_fails_not_a_false_measurement():
    class Broken(DummyCodec):
        @staticmethod
        def alphabet_decode(text, symbols):
            return b"wrong"
    with pytest.raises(ValueError, match="failed lossless round trip"):
        compare_bytes(b"ACGT", alphabet="漢😀", codec=Broken)
    with pytest.raises(ValueError):
        compare_bytes(b"x" * 8193, alphabet="漢😀", codec=DummyCodec)


@pytest.mark.parametrize("entry", ("cacherecycle", "cccc", "renamed_codec_42"))
def test_loads_only_explicit_cccc_module(tmp_path, entry):
    repo = tmp_path / "CCC"
    repo.mkdir()
    (repo / "pyproject.toml").write_text(
        f'[project.scripts]\ncacherecycle = "{entry}:main"\n', encoding="utf-8")
    for other in {"cacherecycle", "cccc"} - {entry}:
        (repo / f"{other}.py").write_text('raise AssertionError("not declared")', encoding="utf-8")
    (repo / f"{entry}.py").write_text(
        'def spell(data, alphabet, *, wrap=True): return "漢" + data.hex()\n'
        'def unspell(text, alphabet): return bytes.fromhex(text[1:])\n'
        'def spell_alphabet(kinds): return "漢字"\n',
        encoding="utf-8",
    )
    module, codec = _load_codec(repo)
    assert Path(module.__file__).resolve() == (repo / f"{entry}.py").resolve()
    assert module.spell_alphabet(64) == "漢字"
    assert codec.alphabet_decode(codec.alphabet_encode(b"ACGT", "漢字"), "漢字") == b"ACGT"


@pytest.mark.parametrize("manifest, expected", (
    (None, "pyproject.toml"),
    ("project = 1\n", "CaChereCyCle console entry"),
    ("[project]\nscripts = []\n", "CaChereCyCle console entry"),
    ('[project]\nscripts = "wrong"\n', "CaChereCyCle console entry"),
))
def test_cli_rejects_implicit_or_unavailable_cccc_checkout(tmp_path, manifest, expected):
    if manifest is not None:
        (tmp_path / "pyproject.toml").write_text(manifest, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-S", str(SCRIPT), "compare", "--cccc-root", str(tmp_path)],
        capture_output=True, text=True, cwd=ROOT, timeout=15,
    )
    assert proc.returncode == 2
    assert expected in proc.stderr
    assert "Traceback" not in proc.stderr


@pytest.mark.parametrize("entry", ("../elsewhere:main", "cccc:other", "cccc:main"))
def test_cccc_rejects_invalid_or_missing_declared_entry(tmp_path, entry):
    (tmp_path / "pyproject.toml").write_text(
        f'[project.scripts]\ncacherecycle = "{entry}"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="CaChereCyCle console entry"):
        _load_codec(tmp_path)


def test_optional_ssis_packer_explicitly_reduces_sequence_bytes():
    class MockSQS1:
        @staticmethod
        def pack_sequence(seq, kind):
            assert kind == "dna"
            return b"SQS1" + zlib.compress(seq.encode("ascii"), 9)

        @staticmethod
        def unpack_sequence(data, *, expected_kind):
            assert data.startswith(b"SQS1")
            return expected_kind, zlib.decompress(data[4:]).decode("ascii")

    raw = b"ACGT" * 256
    metrics = compare_sequence(raw, kind="dna", alphabet="漢😀", codec=DummyCodec,
                               packer=MockSQS1)
    assert [m["method"] for m in metrics] == ["sqs1-base64url", "sqs1-cccc-spell"]
    assert all(m["source_bytes"] == len(raw) for m in metrics)
    assert all(m["encoded_payload_bytes"] < len(raw) for m in metrics)

    class BrokenSQS1(MockSQS1):
        @staticmethod
        def unpack_sequence(data, *, expected_kind):
            return expected_kind, "wrong"
    with pytest.raises(ValueError, match="SSIS bitpacking failed"):
        compare_sequence(raw, kind="dna", alphabet="漢😀", codec=DummyCodec,
                         packer=BrokenSQS1)

def test_real_counter_hook_populates_only_measured_token_values():
    calls = []

    def concrete_counter(text):
        calls.append(text)
        return len(text)

    raw = b"ACGT" * 20
    baseline = compare_bytes(raw, alphabet="漢😀", codec=DummyCodec)
    assert all(m["tokenizer_tokens"] is None for m in baseline)
    counted = compare_bytes(raw, alphabet="漢😀", codec=DummyCodec,
                            count=concrete_counter)
    assert len(calls) == len(counted)
    assert [m["tokenizer_tokens"] for m in counted] == [
        m["display_codepoints"] for m in counted]
    assert all(m["tokenizer_tokens"] is not None for m in counted)


# ── 🧩 grammar ──

class FakeCodec:
    @staticmethod
    def alphabet_encode(data, alphabet):
        if alphabet not in (64, 4096, "ACGT"):
            raise ValueError("invalid alphabet")
        return "K" + data.hex()

    @staticmethod
    def alphabet_decode(text, alphabet):
        if not text.startswith("K"):
            raise ValueError("damaged spell")
        return bytes.fromhex(text[1:])


class FakeSSIS:
    @staticmethod
    def pack_sequence(sequence, kind):
        if kind == "dna" and set(sequence) - set("ACGT"):
            raise ValueError("ambiguous DNA")
        if kind == "rna" and set(sequence) - set("ACGU"):
            raise ValueError("ambiguous RNA")
        if kind == "protein" and set(sequence) - set("ACDEFGHIKLMNPQRSTVWY"):
            raise ValueError("unsupported protein")
        return b"SQS1:" + kind.encode() + b":" + sequence.encode("ascii")

    @staticmethod
    def unpack_sequence(data, *, expected_kind):
        prefix = b"SQS1:" + expected_kind.encode() + b":"
        if not data.startswith(prefix):
            raise ValueError("bad SQS1 kind")
        return expected_kind, data[len(prefix):].decode("ascii")


@pytest.mark.parametrize("kind,data", [
    ("dna", b"ACGT" * 200), ("rna", b"ACGU" * 70),
    ("protein", b"ACDEFGHIKLMNPQRSTVWY" * 35),
])
def test_ssis_deflate_cccc_composition_is_reversible(kind, data):
    grammar = {"version": 1, "verify": "roundtrip", "steps": [
        {"op": "ssis.pack", "kind": kind}, {"op": "deflate"},
        {"op": "cccc.spell", "alphabet": 4096},
    ]}
    encoded = encode(data, grammar, codec=FakeCodec, packer=FakeSSIS)
    assert type(encoded) is str
    assert decode(encoded, grammar, codec=FakeCodec, packer=FakeSSIS) == data


def test_mapping_unicode_and_emoji_are_reversible_without_global_registration():
    grammar = {"version": 1, "steps": [
        {"op": "text.map", "source": "ACGT", "target": "🍎🍊🍇🍓"},
    ]}
    assert encode(b"ACGT", grammar) == "🍎🍊🍇🍓"
    assert decode("🍎🍊🍇🍓", grammar) == b"ACGT"
    assert encode(b"ACGT", grammar) == "🍎🍊🍇🍓"
    other = {"version": 1, "steps": [
        {"op": "text.map", "source": "ACGT", "target": "🐉🍠⭐🌊"},
    ]}
    assert encode(b"ACGT", other) != encode(b"ACGT", grammar)
    assert decode(encode(b"ACGT", other), other) == b"ACGT"


@pytest.mark.parametrize("grammar", [
    {"version": 2, "steps": [{"op": "text.map", "source": "AC", "target": "🍎🍊"}]},
    {"version": True, "steps": [{"op": "text.map", "source": "AC", "target": "🍎🍊"}]},
    {"version": 1, "steps": []},
    {"version": 1, "steps": [{"op": "eval", "expr": "print(1)"}]},
    {"version": 1, "verify": "none", "steps": [{"op": "text.map", "source": "AC", "target": "🍎🍊"}]},
    {"version": 1, "steps": [{"op": "text.map", "source": "AC", "target": "🍎🍊", "shell": "x"}]},
    {"version": 1, "steps": [{"op": "text.map", "source": "AA", "target": "🍎🍊"}]},
    {"version": 1, "steps": [{"op": "text.map", "source": "AC", "target": "🍎🍎"}]},
    {"version": 1, "steps": [{"op": "text.map", "source": "AC", "target": "A\u0301"}]},
    {"version": 1, "steps": [{"op": "deflate"}]},
    {"version": 1, "steps": [
        {"op": "text.map", "source": "AC", "target": "🍎🍊"}, {"op": "deflate"}]},
])
def test_invalid_or_irreversible_grammar_is_rejected(grammar):
    with pytest.raises((ValueError, TypeError)):
        validate(grammar)


def test_unknown_characters_corruption_and_missing_dependencies_fail():
    mapping = {"version": 1, "steps": [
        {"op": "text.map", "source": "ACGT", "target": "🍎🍊🍇🍓"},
    ]}
    with pytest.raises(ValueError):
        encode(b"ACGN", mapping)
    with pytest.raises(ValueError):
        decode("🍎🍊🍇💥", mapping)
    with pytest.raises(ValueError):
        encode(b"A" * 8193, mapping)
    with pytest.raises(ValueError):
        decode("🍎" * 65537, mapping)
    grammar = {"version": 1, "steps": [{"op": "cccc.spell", "alphabet": 4096}]}
    with pytest.raises(ValueError, match="CCCC"):
        encode(b"ok", grammar)
    with pytest.raises(ValueError):
        decode("broken", grammar, codec=FakeCodec)
    with pytest.raises(ValueError, match="SSIS"):
        encode(b"ACGT", {"version": 1, "steps": [
            {"op": "ssis.pack", "kind": "dna"}, {"op": "text.map", "source": "AC", "target": "🍎🍊"},
        ]})


def test_deflate_bomb_truncation_and_trailing_bytes_are_rejected():
    grammar = {"version": 1, "steps": [
        {"op": "deflate"}, {"op": "cccc.spell", "alphabet": 64},
    ]}
    for invalid in (zlib.compress(b"A" * 70000), zlib.compress(b"ACGT")[:-1],
                    zlib.compress(b"ACGT") + b"extra"):
        with pytest.raises(ValueError):
            decode("K" + invalid.hex(), grammar, codec=FakeCodec)
    for payload in (b"", b"\x00", b"\x00\xff", bytes(range(255))):
        text = encode(payload, grammar, codec=FakeCodec)
        assert decode(text, grammar, codec=FakeCodec) == payload


def test_real_cli_map_only_roundtrip_and_metrics(tmp_path):
    spec = tmp_path / "grammar.json"
    raw = tmp_path / "input.bin"
    spell = tmp_path / "result.txt"
    restored = tmp_path / "restored.bin"
    spec.write_text(json.dumps({"version": 1, "steps": [
        {"op": "text.map", "source": "ACGT", "target": "🍎🍊🍇🍓"},
    ]}, ensure_ascii=False), encoding="utf-8")
    raw.write_bytes(b"ACGT" * 3)
    def run(mode, source, target):
        return subprocess.run([sys.executable, "-S", str(SCRIPT), "grammar",
            "--grammar", str(spec), "--input", str(source), "--output", str(target),
            "--mode", mode], capture_output=True, text=True, timeout=15)
    encoded = run("encode", raw, spell)
    assert encoded.returncode == 0, encoded.stderr
    metadata = json.loads(encoded.stdout)
    assert metadata["roundtrip_verified"] is True
    assert metadata["source_bytes"] == 12
    assert metadata["display_codepoints"] == 12
    assert metadata["utf8_bytes"] == 48
    assert run("decode", spell, restored).returncode == 0
    assert restored.read_bytes() == raw.read_bytes()
    assert spec.exists()


def test_cli_real_loaders_are_called_only_when_explicit(tmp_path):
    cccc = tmp_path / "cccc"
    ssis = tmp_path / "ssis" / "ssislib"
    cccc.mkdir()
    ssis.mkdir(parents=True)
    (cccc / "pyproject.toml").write_text(
        '[project.scripts]\ncacherecycle = "cccc:main"\n', encoding="utf-8")
    (cccc / "cccc.py").write_text(
        "def spell(data, alphabet, *, wrap=False): return 'K' + data.hex()\n"
        "def unspell(text, alphabet): return bytes.fromhex(text[1:])\n",
        encoding="utf-8")
    (ssis / "sequence_bitpack.py").write_text(
        "def pack_sequence(seq, kind): return b'SQS1:' + seq.encode('ascii')\n"
        "def unpack_sequence(data, *, expected_kind): return expected_kind, data[5:].decode('ascii')\n",
        encoding="utf-8")
    grammar = tmp_path / "grammar.json"
    grammar.write_text(json.dumps({"version": 1, "steps": [
        {"op": "ssis.pack", "kind": "dna"}, {"op": "cccc.spell", "alphabet": 64},
    ]}), encoding="utf-8")
    data = tmp_path / "data"
    data.write_bytes(b"ACGT")
    output = tmp_path / "out"
    args = [sys.executable, "-S", str(SCRIPT), "grammar", "--grammar", str(grammar),
            "--input", str(data), "--output", str(output), "--mode", "encode"]
    missing = subprocess.run(args, capture_output=True, text=True, timeout=15)
    assert missing.returncode == 2 and "--cccc-root" in missing.stderr
    assert not output.exists()
    ok = subprocess.run(args + ["--cccc-root", str(cccc),
        "--ssis-root", str(tmp_path / "ssis")], capture_output=True, text=True, timeout=15)
    assert ok.returncode == 0, ok.stderr
    assert output.read_text(encoding="utf-8") == "K" + b"SQS1:ACGT".hex()


def test_cli_leaves_existing_output_and_inputs_untouched(tmp_path):
    spec = tmp_path / "grammar.json"
    raw = tmp_path / "input.txt"
    encoded = tmp_path / "encoded.txt"
    spec.write_text(json.dumps({"version": 1, "steps": [
        {"op": "text.map", "source": "ab", "target": "xy"},
    ]}), encoding="utf-8")
    raw.write_bytes(b"ab")
    encoded.write_bytes(b"xy")
    snapshots = {p: p.read_bytes() for p in (spec, raw, encoded)}
    cases = [("encode", raw, raw), ("encode", raw, spec), ("decode", encoded, raw)]
    for mode, source, destination in cases:
        result = subprocess.run([sys.executable, "-S", str(SCRIPT), "grammar",
            "--grammar", str(spec), "--input", str(source), "--output", str(destination),
            "--mode", mode], capture_output=True, text=True, timeout=15)
        assert result.returncode == 2, result.stderr
        assert {p: p.read_bytes() for p in snapshots} == snapshots

    oversized = tmp_path / "oversized.json"
    oversized.write_bytes(b" " * (65536 + 1))
    output = tmp_path / "not-created.txt"
    result = subprocess.run([sys.executable, "-S", str(SCRIPT), "grammar",
        "--grammar", str(oversized), "--input", str(raw), "--output", str(output),
        "--mode", "encode"], capture_output=True, text=True, timeout=15)
    assert result.returncode == 2 and "grammar too large" in result.stderr
    assert not output.exists()


# ── 🧪 experiment ──

class ExistingStyleFakeCodec:
    """Test double in the same shape as the grammar tests' FakeCodec."""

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
    from talklib import tokenizer as tc

    def unavailable(_):
        raise ImportError("tiktoken missing")

    monkeypatch.setattr(tc, "tiktoken_counter", unavailable)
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
    from talklib import tokenizer

    names = []

    def load(name):
        names.append(name)
        return len

    monkeypatch.setattr(tokenizer, "hf_counter", load)
    counter, reason = load_counter("qwen3")
    assert names == ["qwen3"]
    assert reason is None and counter("") == 0 and counter("abc") == 3

    def offline(name):
        raise OSError("tokenizer file unavailable")

    monkeypatch.setattr(tokenizer, "hf_counter", offline)
    counter, reason = load_counter("qwen3")
    assert counter is None and "unavailable" in reason
    row = experiment(codec=ExistingStyleFakeCodec, tokenizer=counter, repeats=1)["results"][0]
    assert all(row[k] is None for k in ("tokenizer_tokens", "grammar_share_tokens",
                                        "cost_recovered_tokens", "break_even_tokens"))
    assert row["grammar_share_utf8_bytes"] > 0 and row["exact_roundtrip"]


@pytest.mark.parametrize("name", ["o200k_base", "cl100k_base", "qwen3"])
def test_measured_matrix_with_real_checkouts(name):
    import csv
    import io
    import os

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

    doc = (ROOT / "docs/spell-alphabet-comparison.md").read_text(encoding="utf-8")
    table = doc.split("```csv\n", 1)[1].split("```", 1)[0]                    # 📊 the pinned measurements
    expected = [r for r in csv.DictReader(io.StringIO(table)) if r["tokenizer"] == name]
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
    from talklib import compare_spell_alphabets as bench

    monkeypatch.setattr(bench, "_load_codec", lambda _: (None, ExistingStyleFakeCodec))
    source = ' "日本" '
    grammar = json.dumps({"version": 1, "steps": [{"op": "cccc.spell",
                                                  "alphabet": ALPHABETS["hiragana"]}]},
                         ensure_ascii=False, indent=2)
    bench.main(["experiment", "--cccc-root", ".", "--input-json", source, "--grammar-json", grammar,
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


def test_selection_requires_strict_saving_and_exact_roundtrip():
    from talklib.compare_spell_alphabets import _select_session

    def row(method, total, exact=True):
        return {"method": method, "charset": "mixed", "grammar_sha256": method,
                "session": {"original_total": 100, "compressed_total": total,
                            "exact_roundtrip": exact}}

    assert _select_session([row("tie", 100), row("larger", 101),
                            row("broken", 1, False)], "session")["method"] == "raw"
    selected = _select_session([row("z", 70), row("a", 70), row("b", 80)], "session")
    assert selected["method"] == "a" and selected["net_saved"] == 30
    missing = _select_session([], "session")
    assert missing["method"] == "raw" and missing["status"] == "unavailable"
    assert missing["selected_total"] is None


def test_compact_json_value_and_original_bytes_are_distinct():
    from talklib.compare_spell_alphabets import compact_json_baseline

    original = ' { "日本語": "🧬", "n": 1.25 } '
    compact = compact_json_baseline(original, count=len)
    assert compact["json_value_equal"] and not compact["original_bytes_equal"]
    assert compact["utf8_bytes"] < compact["original_utf8_bytes"]
    assert not compact["eligible_for_lossless_selection"]
    assert compact_json_baseline('{"x":1}')["original_bytes_equal"]
    assert not compact_json_baseline('{"x":0.123456789012345678901}')["json_value_equal"]
    for source in ('{"x":1,"x":2}', '{"x":NaN}'):
        assert compact_json_baseline(source)["status"] == "not_applicable"


def test_framed_experiment_with_mixed_text_and_distinct_token_counter():
    wire_calls = []
    def wire_count(value):
        wire_calls.append(value)
        assert isinstance(json.loads(value), dict)
        return len(value)

    source = 'こんにちは、東京。status=OK 🧬 café\n'
    result = experiment(codec=ExistingStyleFakeCodec, tokenizer=len,
                        tokenizer_name="test-double", input_text=source,
                        repeats=3, framed=True, wire_tokenizer=wire_count)
    assert result["dataset"] == "inline-text"
    rows = [r for r in result["results"] if r["status"] == "measured"]
    assert rows and all(r["framed_tokens"]["exact_roundtrip"] for r in rows)
    assert all(r["original_utf8_bytes"] == len(source.encode()) for r in rows)
    # Batch counts two frames; reuse and resend count two actual frames
    # per request. Check each transmitted frame, not only the call count.
    repeats = 3
    frames_per_row = 2 + 4 * repeats
    assert len(wire_calls) == frames_per_row * len(rows)
    for i, row in enumerate(rows):
        frames = wire_calls[i * frames_per_row:(i + 1) * frames_per_row]
        raw, encoded = map(json.loads, frames[:2])
        assert raw == {"messages": [source] * repeats}
        assert "grammar" in encoded and len(encoded["messages"]) == repeats
        assert row["framed_tokens"]["original_total"] == len(frames[0])
        assert row["framed_tokens"]["compressed_total"] == len(frames[1])
        for mode, start in (("reuse", 2), ("resend", 2 + 2 * repeats)):
            requests = frames[start:start + 2 * repeats]
            costs = row["request_costs"][mode]["tokens"]
            assert costs["request_count"] == repeats
            assert costs["exact_roundtrip"]
            assert costs["original_total"] == sum(map(len, requests[::2]))
            assert costs["compressed_total"] == sum(map(len, requests[1::2]))
            for turn in range(repeats):
                raw, encoded = map(json.loads, requests[2 * turn:2 * turn + 2])
                assert raw == {"messages": [source]}
                assert len(encoded["messages"]) == 1
                assert ("grammar" in encoded) == (turn == 0 or mode == "resend")
            assert costs["setup_transmissions"] == (1 if mode == "reuse" else repeats)
    chosen = result["selections"]["text"]
    for key in ("separate_tokens", "framed_tokens", "framed_utf8"):
        assert chosen[key]["selected_total"] <= chosen[key]["original_total"]
    assert result["llm_readability"] == "not_measured"


def test_framed_missing_tokenizer_is_not_estimated():
    result = experiment(codec=ExistingStyleFakeCodec, input_text="日本語🙂", repeats=1, framed=True)
    selected = result["selections"]["text"]
    assert selected["framed_tokens"]["status"] == "unavailable"
    assert selected["framed_tokens"]["net_saved"] is None
    assert selected["framed_utf8"]["status"] == "measured"


def test_exact_wire_counter_uses_no_added_leading_space(monkeypatch):
    from talklib import tokenizer

    calls = []
    def load(name, *, leading_space=True):
        calls.append((name, leading_space))
        return len

    monkeypatch.setattr(tokenizer, "tiktoken_counter", load)
    counter, reason = load_counter("o200k_base", exact_wire=True)
    assert reason is None and counter('{"messages":["東京"]}') == len('{"messages":["東京"]}')
    assert calls == [("o200k_base", False)]


def test_cli_framed_text_and_exclusive_input(capsys, monkeypatch):
    from talklib import compare_spell_alphabets as bench

    monkeypatch.setattr(bench, "_load_codec", lambda _: (None, ExistingStyleFakeCodec))
    args = ["experiment", "--cccc-root", ".", "--input-text", "東京とABC🧬",
            "--tokenizer", "none", "--repeats", "2", "--framed"]
    assert bench.main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["dataset"] == "inline-text"
    assert result["selections"]["text"]["framed_tokens"]["method"] == "raw"
    with pytest.raises(SystemExit):
        bench.main(args + ["--input-json", "{}"])


def test_structured_json_experiment_uses_existing_measured_selection_and_framing():
    source = json.dumps([{"subject": "<urn:otl:東京>", "predicate": "<urn:otl:label>",
                          "object": '"東京"@ja'}] * 24, ensure_ascii=False, indent=2)
    report = experiment(codec=ExistingStyleFakeCodec, tokenizer=len,
                        tokenizer_name="test-double", repeats=3, input_json=source,
                        structured=True, framed=True, wire_tokenizer=len)
    rows = [row for row in report["results"] if row["method"].startswith("json.lexicon-")]
    assert rows and all(row["exact_roundtrip"] for row in rows)
    assert all(row["framed_tokens"]["exact_roundtrip"] for row in rows)
    assert all(row["grammar_share_utf8_bytes"] > 0 for row in rows)
    assert all(row["original_utf8_bytes"] == len(source.encode()) for row in rows)
    for cost in report["selections"]["json"].values():
        assert cost["selected_total"] <= cost["original_total"]
    old = experiment(codec=ExistingStyleFakeCodec, input_json=source, repeats=1)
    assert not any(row["method"].startswith("json.lexicon-") for row in old["results"])


def test_structured_file_cli_preserves_crlf_and_trailing_newline(tmp_path, capsys, monkeypatch):
    from talklib import compare_spell_alphabets as bench

    monkeypatch.setattr(bench, "_load_codec", lambda _: (None, ExistingStyleFakeCodec))
    path = tmp_path / "input.json"
    raw = '[\r\n{"long_key":"東京"},\r\n{"long_key":"東京"}\r\n]\r\n'.encode()
    path.write_bytes(raw)
    assert bench.main(["experiment", "--cccc-root", ".", "--input-json-file", str(path),
                       "--structured", "--tokenizer", "none", "--repeats", "2"]) == 0
    report = json.loads(capsys.readouterr().out)
    rows = [row for row in report["results"] if row["method"].startswith("json.lexicon-")]
    assert rows and all(row["original_sha256"] == hashlib.sha256(raw).hexdigest() for row in rows)
    assert all(row["original_utf8_bytes"] == len(raw) for row in rows)


def test_lexicon_grammar_cli_needs_no_sibling_checkout(tmp_path):
    source = tmp_path / "source.json"
    raw = '[\r\n{"predicate":"夜間"},{"predicate":"夜間"}]\r\n'.encode()
    source.write_bytes(raw)
    spec = tmp_path / "grammar.json"
    spec.write_text(json.dumps({"version": 1, "steps": [
        {"op": "json.lexicon", "entries": ['"predicate"', '"夜間"']},
    ]}, ensure_ascii=False), encoding="utf-8")
    wire = tmp_path / "wire"
    restored = tmp_path / "restored"
    for mode, src, dest in (("encode", source, wire), ("decode", wire, restored)):
        result = subprocess.run([sys.executable, "-S", str(SCRIPT), "grammar", "--mode", mode,
                                 "--grammar", str(spec), "--input", str(src), "--output", str(dest)],
                                capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr
    assert restored.read_bytes() == raw


def _reuse_curve_fixture():
    row = {f"field_{i}_日本語": f"値_{i}🙂/A" for i in range(10)}
    return json.dumps([row] * 3, ensure_ascii=False, indent=2) + "\r\n"


def test_reuse_curve_measures_exact_wire_and_fine_dictionary_sizes():
    source = _reuse_curve_fixture()
    wire_calls = []

    def counter(text):
        wire_calls.append(text)
        # Nonadditive test double: a full wire is not the sum of its parts.
        return len(text) + bool(text)

    result = experiment(codec=ExistingStyleFakeCodec, input_json=source, repeats=1,
                        structured=True, reuse_curve=True, wire_tokenizer=counter)
    assert result["reuse_curve"]["counts"] == [1, 2, 4, 8, 16, 32, 64]
    rows = [r for r in result["results"] if r["method"].startswith("json.lexicon-")]
    assert {1, 2, 4, 8}.issubset({r["grammar_entries"] for r in rows})
    for n, selected in result["reuse_curve"]["selections"]["json"].items():
        raw_frame = json.dumps({"messages": [source] * int(n)}, ensure_ascii=False,
                               separators=(",", ":"))
        assert raw_frame in wire_calls
        assert selected["framed_tokens"]["original_total"] == counter(raw_frame)
        for metric in selected.values():
            assert metric["selected_total"] <= metric["original_total"]
        for row in rows:
            costs = row["reuse_curve"][n]
            assert all(cost["exact_roundtrip"] for cost in costs.values())
            assert costs["separate_utf8"]["setup"] == row["grammar_share_utf8_bytes"]
            assert costs["separate_tokens"]["compressed_total"] == (
                costs["separate_tokens"]["setup"]
                + int(n) * costs["separate_tokens"]["per_turn"]["encoded"])
            assert costs["framed_tokens"]["original_total"] == len(raw_frame) + 1
    assert all(r["original_sha256"] == hashlib.sha256(source.encode()).hexdigest() for r in rows)


def test_reuse_curve_missing_tokenizer_and_raw_fallback():
    result = experiment(codec=ExistingStyleFakeCodec, input_text="日本語🙂", repeats=1,
                        reuse_curve=True)
    selections = result["reuse_curve"]["selections"]["text"]
    assert selections["1"]["framed_utf8"]["method"] == "raw"
    for metrics in selections.values():
        for key in ("separate_tokens", "framed_tokens"):
            assert metrics[key]["status"] == "unavailable"
            assert metrics[key]["selected_total"] is None


def test_reuse_curve_cli_uses_existing_entry(capsys, monkeypatch):
    from talklib import compare_spell_alphabets as bench

    monkeypatch.setattr(bench, "_load_codec", lambda _: (None, ExistingStyleFakeCodec))
    assert bench.main(["experiment", "--cccc-root", ".", "--input-json", _reuse_curve_fixture(),
                       "--structured", "--reuse-curve", "--tokenizer", "none",
                       "--repeats", "1"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["framed_policy"] is not None
    assert "64" in result["reuse_curve"]["selections"]["json"]


@pytest.mark.parametrize("name", ["o200k_base", "cl100k_base", "qwen3"])
def test_reuse_curve_real_tokenizers_if_explicit_checkout(name):
    import os

    cccc = os.environ.get("TALKCOMPRESS_CCCC_ROOT")
    if not cccc:
        pytest.skip("set TALKCOMPRESS_CCCC_ROOT for the real reuse curve")
    counter, reason = load_counter(name, exact_wire=True)
    if counter is None:
        pytest.skip(reason)
    _, codec = _load_codec(cccc)
    result = experiment(codec=codec, input_json=_reuse_curve_fixture(), repeats=1,
                        structured=True, reuse_curve=True, wire_tokenizer=counter)
    rows = [r for r in result["results"] if r["status"] == "measured"]
    assert rows
    for n, selection in result["reuse_curve"]["selections"]["json"].items():
        assert selection["framed_tokens"]["status"] == "measured"
        assert selection["framed_tokens"]["selected_total"] <= selection["framed_tokens"]["original_total"]
        assert all(r["reuse_curve"][n]["framed_tokens"]["exact_roundtrip"] for r in rows)
    print(name, json.dumps(result["reuse_curve"]["selections"], ensure_ascii=False))
