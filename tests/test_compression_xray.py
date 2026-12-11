"""Unit tests for talklib.compression_xray."""

from __future__ import annotations

import math
import unittest

from talklib.compression_xray import compression_xray


class CompressionXrayTests(unittest.TestCase):
    def test_detects_over_pruned_shadowed_section(self) -> None:
        before = ["Introduction with enough context", "Critical constraint details here", "Summary line"]
        after = ["Intro with enough context", "x", "Summary"]
        res = compression_xray(before, after, min_retention=0.25)
        self.assertTrue(res["anomaly_detected"])
        self.assertEqual(res["shadowed_sections"], [1])
        self.assertGreater(res["retention_wave"][0], 0.5)
        self.assertLess(res["retention_wave"][1], 0.25)

    def test_balanced_compression_passes(self) -> None:
        before = ["Alpha beta gamma", "Delta epsilon zeta"]
        after = ["Alpha beta", "Delta epsilon"]
        res = compression_xray(before, after, min_retention=0.4)
        self.assertFalse(res["anomaly_detected"])
        self.assertEqual(res["shadowed_sections"], [])

    def test_invalid_inputs_rejected(self) -> None:
        with self.assertRaises(ValueError):
            compression_xray([], [])
        with self.assertRaises(ValueError):
            compression_xray(["a"], ["a", "b"])
        with self.assertRaises(ValueError):
            compression_xray(["a"], ["a"], min_retention=math.nan)
        with self.assertRaises(ValueError):
            compression_xray(["a"], [123])  # type: ignore[list-item]


if __name__ == "__main__":
    unittest.main()
