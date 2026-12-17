"""Round-trip one complete request through the existing packet and xray APIs."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from RulePeerCodec.json_packet import MAX_JSON_BYTES, pack_json, unpack_json
from RulePeerCodec.snapshot_delta import packet_json
from talklib.compression_xray import compression_xray
from talklib.tokenizer import exact_wire_encoder, load_counter


def request_pair():
    item = '{"text":"ひらがな カタカナ 漢字 ABC123 😀 👩‍💻 が か\u3099","z":-0.0,"a":1e0}'
    raw = '[\r\n' + ',\r\n'.join([item] * 32) + '\r\n]'
    _, packet = pack_json(raw.encode())
    before = packet_json({"source": raw})
    after = packet_json({"instruction": "Restore source with RulePeerCodec.unpack_json",
                         "packet": packet.decode()})
    return before, after


def restore(wire):
    packet = json.loads(wire)["packet"].encode()
    return packet_json({"source": unpack_json(packet).decode()})


class RequestReplay(unittest.TestCase):
    def test_cache_contract_without_optional_assets(self):
        calls = []
        def encode(text):
            calls.append(text)
            return [len(text), 0]
        with patch("talklib.tokenizer._hf_encoder", return_value=encode) as loader:
            cached = exact_wire_encoder("qwen3", cache=True)
            self.assertEqual(cached("が"), (1, 0))
            self.assertEqual(cached("が"), (1, 0))
            self.assertEqual(calls, ["が"])
            loader.assert_called_once_with("qwen3", leading_space=False)
        # These stand-in IDs test only cache mechanics, not tokenization quality.

    def test_source_limit(self):
        item = '"日本語😀",'.encode()
        prefix = b'[' + item * ((MAX_JSON_BYTES - 4) // len(item)) + b'0]'
        for delta in (-1, 0, 1):
            raw = prefix.ljust(MAX_JSON_BYTES + delta)
            report, packet = pack_json(raw)
            if delta > 0:
                self.assertEqual(report["status"], "over_limit")
                self.assertIsNone(packet)
            else:
                self.assertEqual(unpack_json(packet), raw)

    def test_persist_corrupt_delete(self):
        before, wire = request_pair()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "request"
            path.write_bytes(wire.encode())
            saved = path.read_bytes().decode()
            self.assertEqual(saved, wire)
            self.assertEqual(restore(saved).encode(), before.encode())
            envelope = json.loads(saved)
            packet = json.loads(envelope["packet"])
            packet["sha256"] = "0" * 64
            envelope["packet"] = packet_json(packet)
            bad = packet_json(envelope)
            report = compression_xray([before] * 3, [saved, bad, saved], restore=restore)
            self.assertEqual(report["integrity_wave"], [0, 1, 0])
            self.assertEqual(report["sections"][0]["after"]["utf8_bytes"], len(wire.encode()))
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                path.read_bytes()

    @unittest.skipUnless(os.getenv("TALK_WIRE_TOKENIZER"), "opt-in real tokenizer")
    def test_real_counter(self):
        name = os.environ["TALK_WIRE_TOKENIZER"]
        before, wire = request_pair()
        count, error = load_counter(name, exact_wire=True)
        self.assertIsNone(error)
        report = compression_xray([before], [wire], restore=restore, tokenizer=name)
        self.assertTrue(report["complete_restoration"])
        section, = report["sections"]
        uncached = exact_wire_encoder(name)
        cached = exact_wire_encoder(name, cache=True)
        for side, text in (("before", before), ("after", wire)):
            ids = uncached(text)
            self.assertEqual(ids, cached(text))
            self.assertEqual(ids, cached(text))
            self.assertEqual(section[side]["tokens"], len(ids))
            self.assertEqual(len(ids), count(text))
            section[side]["token_ids_sha256"] = hashlib.sha256(json.dumps(ids).encode()).hexdigest()
        self.assertEqual(cached.cache_info().hits, 2)
        report["token_cache"] = cached.cache_info()._asdict()
        report["chat_template_included"] = False
        print(json.dumps(report, ensure_ascii=False))


def test_real_tiktoken_ids(record_property):
    if not importlib.util.find_spec('tiktoken'):
        import pytest
        pytest.skip('optional tiktoken')
    import tiktoken
    from talklib.tokenizer import tokenizer_provenance

    before, wire = request_pair()
    for name in ('o200k_base', 'cl100k_base'):
        exact = exact_wire_encoder(name)
        cached = exact_wire_encoder(name, cache=True)
        reference = tiktoken.get_encoding(name)
        evidence = {'source': tokenizer_provenance(name), 'chat_template': False}
        for side, value in (('before', before), ('after', wire), ('mixed', 'が か\u3099 👩‍💻\r\n')):
            expected = tuple(reference.encode_ordinary(value))
            assert exact(value) == cached(value) == cached(value) == expected
            evidence[side] = {'tokens': len(expected), 'utf8_bytes': len(value.encode()),
                              'ids_sha256': hashlib.sha256(json.dumps(expected).encode()).hexdigest()}
        assert cached.cache_info().hits == 3
        assert cached.cache_info().currsize == 2
        evidence['cache'] = cached.cache_info()._asdict()
        record_property(name, json.dumps(evidence, sort_keys=True))
