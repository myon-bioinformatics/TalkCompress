"""Exact standalone packet, complete cost and bounded decoder regression."""
import json
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import zlib

import pytest

import talkcompress
from RulePeerCodec.json_packet import MAX_JSON_BYTES

ROOT = Path(__file__).resolve().parents[1]


def example():
    row = r'{"long_predicate_name":"<urn:ontology:日本語>","long_predicate_name":"~0;","\u006b":1.2300e+2}'
    return ("[\r\n" + ",\r\n".join([row] * 70) + "\r\n]\r\n").encode("utf-8")


def test_self_contained_packet_preserves_exact_lexical_bytes():
    raw = example()
    report, packet = talkcompress.pack_json(raw)
    assert report["status"] == "verified_packet" and report["roundtrip_verified"]
    assert report["source_sha256"] == hashlib.sha256(raw).hexdigest()
    assert report["selected"]["packet_utf8_bytes"] == len(packet) < len(raw)
    assert report["selected"]["packet_zlib_bytes"] == len(zlib.compress(packet))
    assert report["source_zlib_bytes"] == len(zlib.compress(raw))
    assert talkcompress.unpack_json(packet) == raw
    assert json.loads(packet)["entries"]
    assert talkcompress.pack_json(raw)[1] == packet


def test_require_saving_includes_the_complete_zlib_envelope():
    raw = example()
    report, packet = talkcompress.pack_json(raw, require_zlib_saving=True)
    if packet is None:
        assert report["status"] == "no_saving"
        assert not any(row["eligible"] for row in report["candidates"])
    else:
        assert len(zlib.compress(packet)) < len(zlib.compress(raw))
        assert len(packet) < len(raw)
        assert talkcompress.unpack_json(packet) == raw


def test_raw_fallback_limits_and_invalid_json():
    report, packet = talkcompress.pack_json(b'{"small":1}')
    assert report["status"] == "no_saving" and packet is None
    report, packet = talkcompress.pack_json(b"x" * (MAX_JSON_BYTES + 1))
    assert report["status"] == "over_limit" and packet is None
    for source in (b"NaN", b"invalid", b"\xff"):
        with pytest.raises(ValueError):
            talkcompress.pack_json(source)


@pytest.mark.parametrize("key,value", [
    ("sha256", "0" * 64), ("source_bytes", True), ("source_bytes", 0),
    ("payload", "~999;"), ("entries", ['not a lexeme']), ("schema", "other"),
])
def test_corrupt_packet_fails_closed(key, value):
    _, packet = talkcompress.pack_json(example())
    document = json.loads(packet)
    document[key] = value
    with pytest.raises(ValueError):
        talkcompress.unpack_json(json.dumps(document).encode())


def test_duplicate_envelope_keys_and_expansion_limit():
    with pytest.raises(ValueError, match="duplicate"):
        talkcompress.unpack_json(b'{"schema":1,"schema":2}')
    document = {"schema": "talkcompress-json-packet/1", "sha256": "0" * 64,
                "source_bytes": MAX_JSON_BYTES,
                "entries": ['"' + "x" * 1000 + '"'],
                "payload": "[" + ",".join(["~0;"] * 300) + "]"}
    with pytest.raises(ValueError, match="byte limit"):
        talkcompress.unpack_json(json.dumps(document).encode())


def test_sparse_public_cli_roundtrip_and_no_unprofitable_packet(tmp_path):
    checkout = tmp_path / "TalkCompress"
    (checkout / "RulePeerCodec").mkdir(parents=True)
    for name in ("talkcompress.py", "RulePeerCodec/snapshot_delta.py",
                 "RulePeerCodec/json_lexicon.py", "RulePeerCodec/json_packet.py"):
        shutil.copyfile(ROOT / name, checkout / name)
    source, packet, restored = (tmp_path / name for name in ("source", "packet", "restored"))
    source.write_bytes(example())
    def run(*args):
        return subprocess.run([sys.executable, "-S", str(checkout / "talkcompress.py"),
                               "pack-json", *args], cwd=tmp_path, capture_output=True,
                              text=True, timeout=20)
    encoded = run("--mode", "encode", "--input", str(source), "--output", str(packet))
    assert encoded.returncode == 0, encoded.stderr
    assert json.loads(encoded.stdout)["roundtrip_verified"]
    decoded = run("--mode", "decode", "--input", str(packet), "--output", str(restored))
    assert decoded.returncode == 0, decoded.stderr
    assert restored.read_bytes() == source.read_bytes()
    assert run("--mode", "decode", "--input", str(packet), "--output", str(source)).returncode == 2
    small, unused = tmp_path / "small", tmp_path / "unused"
    small.write_bytes(b"{}")
    result = run("--mode", "encode", "--input", str(small), "--output", str(unused))
    assert result.returncode == 0 and json.loads(result.stdout)["status"] == "no_saving"
    assert not unused.exists()
