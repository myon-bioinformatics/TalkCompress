"""Numeric coordinates and other dense arrays keep their exact binary64 bits."""
import math
import struct
import unittest

from talkcompress import pack_numeric_rows, unpack_numeric_rows


class NumericRowsTests(unittest.TestCase):
    def test_xyz_exact_bits_and_shape(self):
        rows = [[-0., 1.25, -3.5], [math.nextafter(0., 1.), 2**53, 1e300]]
        packet = pack_numeric_rows(rows, columns=3)
        self.assertEqual(len(packet), 12 + 48)
        width, restored = unpack_numeric_rows(packet)
        self.assertEqual(width, 3)
        self.assertEqual(struct.pack('>6d', *sum(rows, [])),
                         struct.pack('>6d', *sum(restored, [])))
        self.assertEqual(pack_numeric_rows(restored, columns=width), packet)
        self.assertEqual(unpack_numeric_rows(pack_numeric_rows([], columns=3)), (3, []))
        self.assertEqual(unpack_numeric_rows(pack_numeric_rows([[1, 2]], columns=2)),
                         (2, [[1., 2.]]))

    def test_reject_lossy_or_malformed(self):
        for bad in ([[True]], [[float('nan')]], [[float('inf')]], [[2**53 + 1]], [[10**400]],
                    [[1, 2]], [['1']]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pack_numeric_rows(bad, columns=1)
        for width in (0, 65, True):
            with self.assertRaises(ValueError):
                pack_numeric_rows([], columns=width)
        packet = pack_numeric_rows([[1.]], columns=1)
        for malformed in (packet[:-1], packet + b'x', b'bad!' + packet[4:],
                          struct.pack('>4sII', b'TNR1', 1000001, 1),
                          packet[:12] + struct.pack('>d', float('inf'))):
            with self.subTest(packet=malformed), self.assertRaises(ValueError):
                unpack_numeric_rows(malformed)

    def test_integer_grid_widths_and_exact_restoration(self):
        from talkcompress import pack_integer_rows, unpack_integer_rows
        for rows, width in (([[-128,127]],1), ([[-129,128]],2),
                            ([[-32768,32767]],2), ([[-32769,32768]],4),
                            ([[-(1<<63),(1<<63)-1]],8)):
            with self.subTest(rows=rows):
                packet = pack_integer_rows(rows, columns=2)
                self.assertEqual(len(packet), 13 + 2*width)
                self.assertEqual(unpack_integer_rows(packet), (2, rows))
        self.assertEqual(unpack_integer_rows(pack_integer_rows([], columns=3)), (3, []))

    def test_integer_grid_rejects_invalid_packets(self):
        from talkcompress import pack_integer_rows, unpack_integer_rows
        for bad in ([[True]], [[1.0]], [[1<<63]], [[-(1<<63)-1]], [[1,2]]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pack_integer_rows(bad, columns=1)
        packet = pack_integer_rows([[123,257,389]], columns=3)
        for bad in (packet[:-1], packet+b'x', packet[:12]+b'\x03'+packet[13:],
                    b'bad!'+packet[4:]):
            with self.assertRaises(ValueError):
                unpack_integer_rows(bad)
