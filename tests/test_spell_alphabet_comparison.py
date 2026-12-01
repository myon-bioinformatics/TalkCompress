"""Exact round-trip contract and UTF-8-vs-codepoint comparison; no PSWB checkout needed."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zlib

import pytest

from scripts.compare_spell_alphabets import _load_profile, compare_bytes, compare_sequence, samples

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "compare_spell_alphabets.py"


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
    assert [m["method"] for m in metrics] == ["base64url", "base64url-deflate", "spa1", "spa1-deflate"]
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


def test_profile_sha_and_schema_are_checked(tmp_path):
    text = "漢😀🐉"
    path = tmp_path / "profile.json"
    profile = {"schema": "spell-alphabet-profile/1", "id": "test.1", "alphabet": text,
               "alphabet_sha256": hashlib.sha256(text.encode()).hexdigest()}
    path.write_text(json.dumps(profile), encoding="utf-8")
    loaded, alphabet = _load_profile(path, DummyCodec)
    assert loaded == profile and alphabet == text
    path.write_text(json.dumps({**profile, "alphabet_sha256": "0" * 64}), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA256"):
        _load_profile(path, DummyCodec)
    path.write_text(json.dumps({**profile, "schema": "unknown"}), encoding="utf-8")
    with pytest.raises(ValueError, match="spell-alphabet-profile"):
        _load_profile(path, DummyCodec)


def test_cli_rejects_implicit_or_unavailable_pswb_checkout(tmp_path):
    proc = subprocess.run(
        [sys.executable, "-S", str(SCRIPT), "--pswb-root", str(tmp_path),
         "--profile", str(tmp_path / "none.json")],
        capture_output=True, text=True, cwd=ROOT, timeout=15,
    )
    assert proc.returncode == 2
    assert "alphabet_codec.py" in proc.stderr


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
    assert [m["method"] for m in metrics] == ["sqs1-base64url", "sqs1-spa1"]
    assert all(m["source_bytes"] == len(raw) for m in metrics)
    assert all(m["encoded_payload_bytes"] < len(raw) for m in metrics)

    class BrokenSQS1(MockSQS1):
        @staticmethod
        def unpack_sequence(data, *, expected_kind):
            return expected_kind, "wrong"
    with pytest.raises(ValueError, match="SSIS bitpacking failed"):
        compare_sequence(raw, kind="dna", alphabet="漢😀", codec=DummyCodec,
                         packer=BrokenSQS1)
