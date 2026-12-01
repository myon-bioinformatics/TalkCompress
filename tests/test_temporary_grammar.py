"""Transient grammar: exact byte roundtrip, safe dispatch and CLI contract."""
import json
from pathlib import Path
import subprocess
import sys
import zlib

import pytest

from scripts.temporary_grammar import decode, encode, validate

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "temporary_grammar.py"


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
        return subprocess.run([sys.executable, "-S", str(SCRIPT),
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
    ssis = tmp_path / "ssis" / "seqlib"
    cccc.mkdir()
    ssis.mkdir(parents=True)
    (cccc / "cacherecycle.py").write_text(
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
    args = [sys.executable, "-S", str(SCRIPT), "--grammar", str(grammar),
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
        result = subprocess.run([sys.executable, "-S", str(SCRIPT),
            "--grammar", str(spec), "--input", str(source), "--output", str(destination),
            "--mode", mode], capture_output=True, text=True, timeout=15)
        assert result.returncode == 2, result.stderr
        assert {p: p.read_bytes() for p in snapshots} == snapshots

    oversized = tmp_path / "oversized.json"
    oversized.write_bytes(b" " * (65536 + 1))
    output = tmp_path / "not-created.txt"
    result = subprocess.run([sys.executable, "-S", str(SCRIPT),
        "--grammar", str(oversized), "--input", str(raw), "--output", str(output),
        "--mode", "encode"], capture_output=True, text=True, timeout=15)
    assert result.returncode == 2 and "grammar too large" in result.stderr
    assert not output.exists()
