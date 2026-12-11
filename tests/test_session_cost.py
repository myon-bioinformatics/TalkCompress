import unittest

from RulePeerCodec.rulebook import RuleBook
from RulePeerCodec.session_cost import measure_session


class SessionCostTests(unittest.TestCase):
    def setUp(self):
        self.book = RuleBook(auto_adopt=False)
        self.phrase = "please run the regression tests before merging"
        self.book.declare(self.phrase, "r1")

    def test_setup_amortization_and_recovery(self):
        one = measure_session(self.book, [self.phrase])
        many = measure_session(self.book, [self.phrase] * 32)
        retry = measure_session(self.book, [self.phrase] * 32,
                                recovery_messages=[self.phrase] * 32)
        self.assertFalse(one["beneficial"])
        self.assertTrue(many["beneficial"])
        self.assertGreater(many["first_saving_turn"], 1)
        self.assertFalse(retry["beneficial"])
        self.assertEqual(retry["compressed_total"] - many["compressed_total"],
                         len(self.phrase.encode()) * 32)

    def test_collision_and_case_loss_are_not_success(self):
        for message in ["r1", self.phrase.upper()]:
            result = measure_session(self.book, [message] * 32)
            self.assertFalse(result["exact_roundtrip"])
            self.assertFalse(result["beneficial"])

    def test_unicode_empty_and_no_mutation(self):
        before = self.book.export_rules()
        result = measure_session(self.book, ["日本語", ""])
        self.assertEqual(result["original_total"], 9)
        self.assertTrue(result["exact_roundtrip"])
        self.assertEqual(before, self.book.export_rules())
        self.assertIsNone(measure_session(self.book, [])["first_saving_turn"])

    def test_counter_and_validation(self):
        result = measure_session(self.book, ["日本語"], count=len, unit="characters")
        self.assertEqual(result["original_total"], 3)
        with self.assertRaises(ValueError):
            measure_session(self.book, ["a"], recovery_messages=[])
        for value in [-1, 1.5, True]:
            with self.assertRaises(ValueError):
                measure_session(self.book, [], count=lambda _: value)


class FramedSessionTests(unittest.TestCase):
    def test_counts_actual_json_frames_and_checks_roundtrip(self):
        import json
        from RulePeerCodec.session_cost import measure_framed_session

        calls = []
        original = '日本語 🧬\n"'
        setup = '{"rule":"日本語"}'
        def count(value):
            calls.append(value)
            return len(value.encode("utf-8"))

        result = measure_framed_session([original] * 3, setup_wire=setup,
                                         encode=lambda _: "X", decode=lambda _: original,
                                         count=count)
        self.assertEqual(len(calls), 2)
        self.assertEqual(json.loads(calls[0]), {"messages": [original] * 3})
        self.assertEqual(json.loads(calls[1]), {"grammar": setup, "messages": ["X"] * 3})
        self.assertEqual(result["compressed_total"], len(calls[1].encode()))
        self.assertTrue(result["exact_roundtrip"])
        self.assertEqual(result["net_saved"], result["original_total"] - result["compressed_total"])

    def test_rejects_false_roundtrip_invalid_count_and_oversized_frame(self):
        from RulePeerCodec.session_cost import measure_framed_session

        result = measure_framed_session(["日本語" * 30], setup_wire="",
                                         encode=lambda _: "X", decode=lambda _: "bad")
        self.assertFalse(result["exact_roundtrip"])
        self.assertFalse(result["beneficial"])
        with self.assertRaisesRegex(ValueError, "wire byte limit"):
            measure_framed_session(["日本語"], setup_wire="", encode=str, decode=str,
                                   max_wire_bytes=20)
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            measure_framed_session(["x"], setup_wire="", encode=str, decode=str,
                                   count=lambda _: True)


    def test_actual_request_frames_charge_setup_once_or_every_time(self):
        import json
        from RulePeerCodec.session_cost import measure_framed_session

        message = 'ひらがなカタカナ漢字 A1 👩\u200d💻\r\n"'
        setup = json.dumps({"X": message}, ensure_ascii=False)
        for mode, setup_count in (("reuse", 1), ("resend", 3)):
            calls = []

            def count(text):
                calls.append(text)
                return len(text.encode("utf-8"))

            result = measure_framed_session(
                [message] * 3, setup_wire=setup, encode=lambda _: "X",
                decode=lambda _: message, count=count, request_mode=mode,
            )
            assert len(calls) == 6
            raw, compressed = calls[::2], calls[1::2]
            assert all(json.loads(wire) == {"messages": [message]} for wire in raw)
            assert [json.loads(wire) for wire in compressed] == [
                {"messages": ["X"], **({"grammar": setup} if i == 0 or mode == "resend" else {})}
                for i in range(3)
            ]
            assert result["request_count"] == 3
            assert result["setup_transmissions"] == setup_count
            assert result["original_total"] == sum(len(wire.encode()) for wire in raw)
            assert result["compressed_total"] == sum(len(wire.encode()) for wire in compressed)
            assert result["exact_roundtrip"]
            assert result["beneficial"] is (mode == "reuse")
            assert result["first_saving_turn"] == (2 if mode == "reuse" else None)


    def test_reuses_validated_frame_byte_lengths(self):
        from unittest.mock import patch
        from RulePeerCodec.session_cost import measure_framed_session, utf8_bytes

        messages = ['日本語 👩\u200d💻\r\n"\\', "", "e\u0301"]
        for mode in ("batch", "reuse", "resend"):
            for payloads in (messages, []):
                with self.subTest(mode=mode, payloads=payloads):
                    full_frames = []

                    def reference_count(text):
                        full_frames.append(text)
                        return len(text.encode("utf-8"))

                    kwargs = dict(setup_wire='{"rule":"🧬"}', encode=str,
                                  decode=str, request_mode=mode)
                    expected = measure_framed_session(payloads, count=reference_count, **kwargs)
                    self.assertEqual(measure_framed_session(payloads, **kwargs), expected)
                    with patch("RulePeerCodec.session_cost.utf8_bytes", wraps=utf8_bytes) as counter:
                        actual = measure_framed_session(payloads, count=counter, **kwargs)
                    self.assertEqual(actual, expected)
                    scanned = [call.args[0] for call in counter.call_args_list]
                    self.assertFalse(set(scanned).intersection(full_frames))
                    if full_frames:
                        limit = max(map(utf8_bytes, full_frames))
                        self.assertEqual(measure_framed_session(
                            payloads, max_wire_bytes=limit, **kwargs), expected)
                        with self.assertRaisesRegex(ValueError, "wire byte limit"):
                            measure_framed_session(payloads, max_wire_bytes=limit - 1, **kwargs)

    def test_request_mode_late_loss_invalidates_break_even(self):
        from RulePeerCodec.session_cost import measure_framed_session

        messages = ["日本語" * 30, "が"]
        answers = iter([messages[0], "か\u3099"])
        result = measure_framed_session(
            messages, setup_wire="rule", encode=lambda _: "X",
            decode=lambda _: next(answers), request_mode="reuse",
        )
        assert result["net_saved"] > 0
        assert not result["exact_roundtrip"] and not result["beneficial"]
        assert result["first_saving_turn"] is None
        with self.assertRaisesRegex(ValueError, "unknown request mode"):
            measure_framed_session([], setup_wire="", encode=str, decode=str, request_mode="unknown")
