"""Regression tests for size waves and exact restoration."""

from __future__ import annotations

import importlib.util
import json
import math
import unittest
from unittest.mock import patch

from RulePeerCodec.snapshot_delta import apply_update, make_update
from talklib.compression_xray import compression_xray


class CompressionXrayTests(unittest.TestCase):
    def test_detects_over_pruned_shadowed_section(self) -> None:
        before = ["Introduction with enough context", "Critical constraint details here", "Summary line"]
        after = ["Intro with enough context", "x", "Summary"]
        res = compression_xray(before, after, min_retention=0.25)
        self.assertTrue(res["anomaly_detected"])
        self.assertEqual(res["shadowed_sections"], [1])
        self.assertEqual(res["mismatch_sections"], [0, 1, 2])
        self.assertGreater(res["retention_wave"][0], 0.5)
        self.assertLess(res["retention_wave"][1], 0.25)

    def test_balanced_summary_does_not_certify_exact_restoration(self) -> None:
        res = compression_xray(["Alpha beta gamma", "Delta epsilon zeta"],
                               ["Alpha beta", "Delta epsilon"], min_retention=0.4)
        self.assertTrue(res["anomaly_detected"])
        self.assertFalse(res["complete_restoration"])
        self.assertEqual(res["shadowed_sections"], [])
        self.assertEqual(res["mismatch_sections"], [0, 1])

    def test_equal_size_waves_hide_content_changes(self) -> None:
        before = ["有効", "limit=10", "x y", "ab", "cd"]
        after = ["無効", "limit=90", "x\ty", "cd", "ab"]
        baseline = compression_xray(before, before)
        changed = compression_xray(before, after)
        for name in ("retention_wave", "utf8_retention_wave"):
            self.assertEqual(changed[name], baseline[name])
            self.assertEqual(changed[name], [1.0] * len(before))
        self.assertTrue(baseline["complete_restoration"])
        self.assertFalse(baseline["anomaly_detected"])
        self.assertFalse(changed["complete_restoration"])
        self.assertTrue(changed["anomaly_detected"])
        self.assertEqual(changed["low_retention_sections"], [])
        self.assertEqual(changed["mismatch_sections"], list(range(len(before))))
        self.assertEqual(changed["integrity_wave"], [1] * len(before))
        self.assertEqual(baseline["integrity_wave"], [0] * len(before))

    def test_whitespace_and_unicode_are_not_normalized(self) -> None:
        before = [" a ", "\r\n", "x y", "é", "😀", ""]
        after = ["a", "", "xy", "e\u0301", "a", " "]
        res = compression_xray(before, after)
        self.assertEqual(res["mismatch_sections"], list(range(len(before))))
        self.assertEqual(res["retention_wave"], [1 / 3, 0.0, 2 / 3, 2.0, 1.0, None])
        self.assertEqual(res["utf8_retention_wave"], [1 / 3, 0.0, 2 / 3, 1.5, 0.25, None])
        self.assertEqual(res["sections"][4]["before"]["utf8_bytes"], 4)
        self.assertEqual(res["sections"][4]["before"]["characters"], 1)
        self.assertTrue(compression_xray(["", " \r\n"], ["", " \r\n"])["complete_restoration"])

    def test_exact_snapshot_delta_below_threshold_is_normal(self) -> None:
        original = ("禁止: limit=10 東京😀\r\n" * 300) + "end "
        base = original.replace("limit=10", "limit=90", 1)
        wire = make_update(base, original)
        self.assertEqual(json.loads(wire)["kind"], "delta")
        res = compression_xray([original], [wire], bases=[base])
        self.assertLess(res["retention_wave"][0], 0.25)
        self.assertLess(res["utf8_retention_wave"][0], 0.25)
        self.assertEqual(res["low_retention_sections"], [0])
        self.assertEqual(res["shadowed_sections"], [])
        self.assertFalse(res["anomaly_detected"])
        self.assertTrue(res["complete_restoration"])
        self.assertEqual(res["sections"][0]["restoration_status"], "verified")
        # Existing byte-returning decoders can be used without a second codec.
        byte_result = compression_xray([original], [original], restore=str.encode)
        self.assertTrue(byte_result["complete_restoration"])
        self.assertEqual(byte_result["sections"][0]["restoration_status"], "verified")
        self.assertEqual(res["integrity_wave"], [0])

    def test_valid_wrong_packet_and_corrupted_packet_are_rejected(self) -> None:
        original = "limit=10 " * 500
        wrong = "limit=90 " + original[9:]
        base = original + "x"
        wire = make_update(base, wrong)
        self.assertEqual(apply_update(base, wire), wrong)
        res = compression_xray([original], [wire], bases=[base])
        self.assertEqual(res["sections"][0]["restoration_status"], "mismatch")
        self.assertEqual(res["mismatch_sections"], [0])
        self.assertTrue(res["anomaly_detected"])
        valid = make_update(base, original)
        packet = json.loads(valid)
        packet["sha256"] = "0" * 64
        for wire, receiver_base in ((json.dumps(packet), base), (valid, "wrong"), ("{}", base)):
            with self.subTest(wire=wire[:60], base=receiver_base[:20]):
                res = compression_xray([original], [wire],
                                       bases=[receiver_base])
                self.assertFalse(res["complete_restoration"])
                self.assertEqual(res["sections"][0]["restoration_status"], "decode_error")
                self.assertTrue(res["sections"][0]["restoration_error"])

    def test_bases_use_section_index_and_actual_wire(self) -> None:
        originals = ["a " * 500, "b " * 500]
        bases = [s + "x" for s in originals]
        wires = [make_update(base, original) for base, original in zip(bases, originals)]
        res = compression_xray(iter(originals), iter(wires),
                               bases=iter(bases))
        self.assertTrue(res["complete_restoration"])
        self.assertFalse(compression_xray(originals, wires[::-1],
                                          bases=bases)["complete_restoration"])

    def test_integrity_wave_localizes_mixed_normal_and_failed_sections(self) -> None:
        originals = ["same", "limit=10", "有効", "same", "unchanged", "tail "]
        wires = ["same", "limit=90", "無効", "same", "unchanged", "tail"]
        report = compression_xray(originals, wires)
        self.assertEqual(report["integrity_wave"], [0, 1, 1, 0, 0, 1])
        self.assertEqual(report["mismatch_sections"], [1, 2, 5])

    def test_undefined_tokens_are_not_estimated(self) -> None:
        res = compression_xray(["日本語"], ["日本語"])
        self.assertEqual(res["token_retention_wave"], [None])
        self.assertIsNone(res["sections"][0]["before"]["tokens"])
        self.assertIsNone(res["sections"][0]["after"]["tokens"])
        self.assertTrue(res["complete_restoration"])
        with patch("talklib.tokenizer.load_counter", return_value=(None, "missing")) as load:
            res = compression_xray(["a"], ["b"], tokenizer="o200k_base")
        load.assert_called_once_with("o200k_base", exact_wire=True)
        self.assertEqual(res["tokenizer_error"], "missing")
        self.assertEqual(res["token_retention_wave"], [None])
        self.assertTrue(res["anomaly_detected"])

    def test_tokenizer_runtime_failure_is_not_a_zero_count(self) -> None:
        with patch("talklib.tokenizer.load_counter", return_value=(lambda _: int("bad"), None)), \
             patch("talklib.tokenizer.tokenizer_provenance", return_value={"tiktoken": "test"}):
            res = compression_xray(["a"], ["a"], tokenizer="o200k_base")
        self.assertEqual(res["token_retention_wave"], [None])
        self.assertIsNone(res["sections"][0]["before"]["tokens"])
        self.assertIsNone(res["sections"][0]["after"]["tokens"])
        self.assertIn("ValueError", res["sections"][0]["token_error"])
        self.assertTrue(res["complete_restoration"])

    @unittest.skipUnless(importlib.util.find_spec("tiktoken"), "optional real tokenizer not installed")
    def test_real_exact_wire_tokens(self) -> None:
        import tiktoken

        before = ["有効", "limit=10", " hello ", "", "😀", ""]
        after = ["無効", "limit=90", "hello", "", "a", "x"]
        for name in ("o200k_base", "cl100k_base"):
            with self.subTest(tokenizer=name):
                enc = tiktoken.get_encoding(name)
                res = compression_xray(before, after, tokenizer=name)
                self.assertIsNone(res["tokenizer_error"])
                self.assertTrue(res["tokenizer_provenance"]["tiktoken"])
                for section, b, a in zip(res["sections"], before, after):
                    b_count, a_count = len(enc.encode_ordinary(b)), len(enc.encode_ordinary(a))
                    self.assertEqual(section["before"]["tokens"], b_count)
                    self.assertEqual(section["after"]["tokens"], a_count)
                    self.assertEqual(section["token_retention"], a_count / b_count if b_count else (None if a_count else 1.0))
                # The tokenizer sees one numeric token on each side; content still changed.
                self.assertEqual(res["token_retention_wave"][1], 1.0)
                self.assertFalse(res["sections"][1]["exact_restoration"])

    def test_invalid_inputs_rejected(self) -> None:
        for before, after in (([], []), (["a"], ["a", "b"]), (["a"], [123]), ("a", "a")):
            with self.subTest(before=before, after=after), self.assertRaises(ValueError):
                compression_xray(before, after)
        for threshold in (math.nan, math.inf, 0, -1, 1.1, True):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                compression_xray(["a"], ["a"], min_retention=threshold)
        with self.assertRaises(ValueError):
            compression_xray(["a"], ["a"], restore=42)
        with self.assertRaises(ValueError):
            compression_xray(["a"], ["a"], tokenizer="")
        for bases in ([], ["a", "b"], [123], "a"):
            with self.subTest(bases=bases), self.assertRaises(ValueError):
                compression_xray(["a"], ["a"], bases=bases)
        with self.assertRaises(ValueError):
            compression_xray(["a"], ["a"], bases=[None], restore=str.encode)
        packet = make_update(None, "a")
        self.assertTrue(compression_xray(["a"], [packet], bases=[None])["complete_restoration"])

        def invalid_decoder(wire):
            return None

        invalid = compression_xray(["a"], ["a"], restore=invalid_decoder)
        self.assertFalse(invalid["complete_restoration"])
        self.assertEqual(invalid["sections"][0]["restoration_status"], "decode_error")


if __name__ == "__main__":
    unittest.main()
