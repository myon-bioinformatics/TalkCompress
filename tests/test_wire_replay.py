"""Round-trip one complete request through the existing packet and xray APIs."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from RulePeerCodec.json_packet import MAX_JSON_BYTES, pack_json, unpack_json
from RulePeerCodec.snapshot_delta import packet_json
from talklib.compression_xray import compression_xray
from talklib.tokenizer import load_counter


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
        for side, text in (("before", before), ("after", wire)):
            self.assertEqual(section[side]["tokens"], count(text))
        print(json.dumps(report, ensure_ascii=False))
