"""Bit-exact dictionary wire contract and bounded intermediate allocation."""
import math
import struct
import unittest

from shared import load_vendored
from talkcompress import (
    pack_integer_rows, pack_numeric_rows, pack_numeric_dictionary_rows,
    unpack_numeric_dictionary_rows,
)


class NumericDictionaryResourcesTests(unittest.TestCase):
    def test_wire_bytes_and_single_pass_input(self):
        rows = [(-0., 0., 1.25), (-1.25, 0., -0.)]
        expected = (
            struct.pack('>4sII4d', b'TNR1', 4, 1, 0., 1.25, -0., -1.25),
            struct.pack('>4sIIBB', b'TNB1', 2, 3, 2, 0) + b'\x87\x20',
        )
        iterator = iter(rows)
        self.assertEqual(pack_numeric_dictionary_rows(iterator, columns=3), expected)
        self.assertEqual(list(iterator), [])
        width, restored = unpack_numeric_dictionary_rows(*expected)
        self.assertEqual(width, 3)
        self.assertEqual(pack_numeric_rows(restored, columns=width),
                         pack_numeric_rows(rows, columns=3))
        self.assertEqual(pack_numeric_dictionary_rows(restored, columns=width), expected)

    def test_existing_codecs_are_wire_oracle(self):
        for distinct in (0, 1, 2, 3, 255, 256, 257, 1025):
            for columns in (1, 3, 64):
                with self.subTest(distinct=distinct, columns=columns):
                    pool = [-0., 0., math.nextafter(0., 1.), -1e300] + [
                        float(i) for i in range(1, distinct + 1)]
                    pool = pool[:distinct]
                    flat = (pool[::-1] * columns) if distinct else []
                    rows = [flat[i:i+columns] for i in range(0, len(flat), columns)]
                    keys = sorted({struct.pack('>d', x) for x in flat})
                    lookup = {key: i for i, key in enumerate(keys)}
                    expected = (
                        pack_numeric_rows((struct.unpack('>d', key) for key in keys), columns=1),
                        pack_integer_rows(([lookup[struct.pack('>d', x)] for x in row]
                                           for row in rows), columns=columns,
                                          bits=max(1, (len(keys)-1).bit_length()), signed=False),
                    )
                    self.assertEqual(pack_numeric_dictionary_rows(iter(rows), columns=columns), expected)
                    width, restored = unpack_numeric_dictionary_rows(*expected)
                    self.assertEqual(width, columns)
                    self.assertEqual(pack_numeric_rows(restored, columns=width),
                                     pack_numeric_rows(rows, columns=columns))

    def test_early_rejection_and_nonfinite_symbols(self):
        valid, index = pack_numeric_dictionary_rows([[1.]], columns=1)
        empty, empty_index = pack_numeric_dictionary_rows([], columns=1)
        wrong_kind = pack_integer_rows([[0]], columns=1)
        for pair in ((empty, index), (valid, empty_index), (valid, wrong_kind),
                     (valid, bytearray(index)), (bytearray(valid), index),
                     (valid[:12] + struct.pack('>d', math.inf), index),
                     (valid[:12] + struct.pack('>d', math.nan), index),
                     (valid, struct.pack('>4sIIBB', b'TNB1', 1_000_001, 1, 1, 0))):
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                unpack_numeric_dictionary_rows(*pair)

    def test_repeated_values_resource_budget(self):
        # Exclude prepared inputs/oracle packets; include complete returned output.
        # Budgets have headroom above CPython 3.13 measured peaks (1.63 / 1.61 MB)
        # and reject the pre-change 6.53 / 3.22 MB intermediate allocations.
        probe = load_vendored('talkcompress_xprobe', 'vendor/xprobe.py')
        columns, count = 8, 12_500
        values = [(1.25,) * columns] * count
        raw = pack_numeric_rows(values, columns=columns)
        expected = (struct.pack('>4sIId', b'TNR1', 1, 1, 1.25),
                    struct.pack('>4sIIBB', b'TNB1', count, columns, 1, 0) +
                    bytes(count * columns // 8))
        # Prepare format caches before tracing, but warm only a small input.
        warm = pack_numeric_dictionary_rows(values[:1], columns=columns)
        unpack_numeric_dictionary_rows(*warm)
        encode = probe.resource_probe(
            lambda: pack_numeric_dictionary_rows(iter(values), columns=columns),
            check=lambda result: result == expected,
            input_bytes=len(raw), max_peak_bytes=2_500_000)
        decode = probe.resource_probe(
            lambda: unpack_numeric_dictionary_rows(*expected),
            check=lambda result: result[0] == columns and
            pack_numeric_rows(result[1], columns=columns) == raw,
            input_bytes=sum(map(len, expected)), max_peak_bytes=2_100_000)
        for phase, receipt in (('encode', encode), ('decode', decode)):
            with self.subTest(phase=phase):
                self.assertTrue(receipt['passed'], receipt)
