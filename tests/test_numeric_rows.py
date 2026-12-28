"""Numeric coordinates and other dense arrays keep their exact binary64 bits."""
import math
import random
import struct
import unittest

from talkcompress import (pack_numeric_rows, unpack_numeric_rows,
                          select_integer_transform, unpack_integer_rows,
                          pack_integer_rows, pack_modular_power_rows, unpack_modular_power_rows)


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

    def test_explicit_bit_rows_every_width_and_signedness(self):
        from talkcompress import pack_integer_rows, unpack_integer_rows
        for bits in range(1, 65):
            for signed in (False, True):
                low = -(1 << (bits-1)) if signed else 0
                high = (1 << (bits-1))-1 if signed else (1 << bits)-1
                rows = [[low, 0, high], [high, low, 0], [0, high, low]]
                packet = pack_integer_rows(rows, columns=3, bits=bits, signed=signed)
                self.assertEqual(packet[:4], b'TNB1')
                self.assertEqual(len(packet), 14 + (9*bits+7)//8)
                self.assertEqual(unpack_integer_rows(packet), (3, rows))
                # Independent bit-string oracle for the payload.
                stream = ''.join(f'{v & ((1 << bits)-1):0{bits}b}' for row in rows for v in row)
                stream += '0' * (-len(stream) % 8)
                self.assertEqual(packet[14:], bytes(int(stream[i:i+8], 2)
                                                   for i in range(0, len(stream), 8)))
                for value in (low-1, high+1):
                    with self.assertRaises(ValueError):
                        pack_integer_rows([[value]], columns=1, bits=bits, signed=signed)
        self.assertEqual(unpack_integer_rows(pack_integer_rows([], columns=3, bits=6, signed=False)), (3, []))

    def test_explicit_bits_reject_malformed_and_keep_default(self):
        from talkcompress import pack_integer_rows, unpack_integer_rows
        packet = pack_integer_rows([[15, 0, 3]], columns=3, bits=4, signed=False)
        self.assertEqual(packet[14:], b'\xf0\x30')
        for bad in (packet[:-1], packet+b'\0', packet[:-1]+b'\x31',
                    packet[:12]+b'\0'+packet[13:], packet[:13]+b'\x02'+packet[14:]):
            with self.assertRaises(ValueError):
                unpack_integer_rows(bad)
        for bits in (0, 65, True, 3.0):
            with self.assertRaises(ValueError):
                pack_integer_rows([[0]], columns=1, bits=bits)
        for value in (True, 1.0, None):
            with self.assertRaises(ValueError):
                pack_integer_rows([[value]], columns=1, bits=6)
        with self.assertRaises(ValueError):
            pack_integer_rows([[1]], columns=1, signed=False)
        self.assertEqual(pack_integer_rows([[1]], columns=1)[:4], b'TNI1')

    def test_numeric_dictionary_bit_exact_and_deterministic(self):
        from talkcompress import pack_numeric_dictionary_rows, unpack_numeric_dictionary_rows
        for rows, columns in (([], 3), ([[-0., 0.], [-0., math.nextafter(0., 1.)]], 2),
                              ([[1.]]*7, 1), ([[float(j)] for j in range(257)], 1)):
            with self.subTest(rows=len(rows), columns=columns):
                dictionary, indices = pack_numeric_dictionary_rows(iter(rows), columns=columns)
                self.assertEqual(dictionary[:4], b'TNR1')
                self.assertEqual(indices[:4], b'TNB1')
                width, restored = unpack_numeric_dictionary_rows(dictionary, indices)
                self.assertEqual(width, columns)
                self.assertEqual(pack_numeric_rows(restored, columns=width),
                                 pack_numeric_rows(rows, columns=columns))
                self.assertEqual(pack_numeric_dictionary_rows(restored, columns=width),
                                 (dictionary, indices))
        for bad in ([[True]], [[float('nan')]], [[float('inf')]], [[2**53+1]], [[1, 2]]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pack_numeric_dictionary_rows(bad, columns=1)

    def test_numeric_dictionary_rejects_structural_mutations(self):
        from talkcompress import (pack_numeric_dictionary_rows, unpack_numeric_dictionary_rows,
                                  pack_integer_rows)
        from shared import load_vendored
        probe = load_vendored('talkcompress_xprobe', 'vendor/xprobe.py')
        p, q = pack_numeric_dictionary_rows([[1., 2., 3.]], columns=3)
        def index(rows, bits=2, signed=False):
            return pack_integer_rows(rows, columns=3, bits=bits, signed=signed)
        invalid = [
            ('truncated-dictionary', p[:-1], q),
            ('truncated-indices', p, q[:-1]),
            ('trailing-indices', p, q+b'\0'),
            ('out-of-range', p, index([[0, 1, 3]])),
            ('unused-symbol', p, index([[0, 1, 1]])),
            ('duplicate-symbol', pack_numeric_rows([[1.], [1.], [3.]], columns=1), q),
            ('wrong-order', pack_numeric_rows([[2.], [1.], [3.]], columns=1), q),
            ('signed-indices', p, index([[0, 1, 2]], 3, True)),
            ('nonminimal-width', p, index([[0, 1, 2]], 3)),
            ('wrong-dictionary-width', pack_numeric_rows([[1., 2., 3.]], columns=3), q),
            ('padding', p, q[:-1]+bytes([q[-1] | 1])),
        ]
        cases = [dict(name=name, value=(a, b), raises=ValueError) for name, a, b in invalid]
        cases.append(dict(name='valid', value=(p, q), expected=(3, [[1., 2., 3.]])))
        report = probe.run_cases(lambda pair: unpack_numeric_dictionary_rows(*pair), cases)
        self.assertTrue(report['passed'], report)


class IntegerResourcesTests(unittest.TestCase):
    def test_integer_single_pass_wire_contract(self):
        from talkcompress import pack_integer_rows, unpack_integer_rows
        for bits, signed, rows in (
                (None, True, [[-128, 127], [-129, 32767]]),
                (None, True, [[-(1 << 63), (1 << 63)-1]]),
                (64, False, [[0, (1 << 64)-1]]),
                (64, True, [[-(1 << 63), (1 << 63)-1]]),
                (3, False, [[0, 7], [3, 5]]),
                (None, True, []), (1, False, [])):
            with self.subTest(bits=bits, signed=signed, rows=rows):
                source = (tuple(row) for row in rows)
                packet = pack_integer_rows(source, columns=2, bits=bits, signed=signed)
                self.assertEqual(list(source), [])
                self.assertEqual(unpack_integer_rows(packet), (2, rows))
                flat = [value for row in rows for value in row]
                if bits is None:
                    width, fmt = next((w, f) for w, f in ((1, 'b'), (2, 'h'), (4, 'i'), (8, 'q'))
                                      if all(-(1 << (8*w-1)) <= x < (1 << (8*w-1)) for x in flat))
                    expected = (struct.pack('>4sIIB', b'TNI1', len(rows), 2, width) +
                                struct.pack('>' + fmt*len(flat), *flat))
                else:
                    stream = ''.join(f'{x & ((1 << bits)-1):0{bits}b}' for x in flat)
                    stream += '0' * (-len(stream) % 8)
                    expected = (struct.pack('>4sIIBB', b'TNB1', len(rows), 2, bits, signed) +
                                bytes(int(stream[i:i+8], 2) for i in range(0, len(stream), 8)))
                self.assertEqual(packet, expected)
        for bad in (([0, 1], [2]), ([0, 1], [True, 0]), ([0, 1], [2, 1 << 64])):
            for bits in (None, 64):
                with self.subTest(bad=bad, bits=bits), self.assertRaises(ValueError):
                    pack_integer_rows(iter(bad), columns=2, bits=bits)

    def test_integer_generator_resource_budget(self):
        from talkcompress import pack_integer_rows
        from shared import load_vendored
        probe = load_vendored('talkcompress_xprobe', 'vendor/xprobe.py')
        columns, count = 8, 12_500
        total = columns * count
        # Independently derive expected bytes; row and scalar objects are
        # generated inside the observed function, not retained by the caller.
        def rows():
            return (tuple(range(i, i+columns)) for i in range(1000, 1000+total, columns))
        explicit = 17
        flat = range(1000, 1000+total)
        stream = ''.join(f'{value:017b}' for value in flat)
        expected_bits = (struct.pack('>4sIIBB', b'TNB1', count, columns, explicit, 0) +
                         int(stream, 2).to_bytes(len(stream)//8, 'big'))
        expected_auto = (struct.pack('>4sIIB', b'TNI1', count, columns, 4) +
                         struct.pack('>' + 'i'*total, *flat))
        for bits, signed, expected, budget in ((explicit, False, expected_bits, 1_000_000),
                                               (None, True, expected_auto, 2_500_000)):
            with self.subTest(bits=bits):
                pack_integer_rows([(1000,)*columns], columns=columns, bits=bits, signed=signed)
                receipt = probe.resource_probe(
                    lambda: pack_integer_rows(rows(), columns=columns, bits=bits, signed=signed),
                    check=lambda result: result == expected,
                    input_bytes=total*8, max_peak_bytes=budget)
                self.assertTrue(receipt['passed'], receipt)


class IntegerTransformSelectionTests(unittest.TestCase):
    @staticmethod
    def _measure(parts, *, receipt):
        n = sum(map(len, parts.values()))
        return dict(ccz_bytes=n, receipt_bytes=len(receipt), total_bytes=n+len(receipt))

    @staticmethod
    def _receipt(method, encoding, original, packet):
        return b'fixed receipt'

    def test_selects_smallest_verified_candidate_and_bit_width(self):
        values = [1000]*100
        def forward(xs):
            return [xs[0], *[b-a for a,b in zip(xs,xs[1:])]]
        def inverse(ds):
            from itertools import accumulate
            return list(accumulate(ds))
        result = select_integer_transform(iter(values), transforms={'delta': (forward, inverse)},
                                          measure=self._measure, receipt_for=self._receipt)
        self.assertEqual(len(result['candidates']), 4)
        self.assertEqual(result['selected']['total_bytes'], min(r['total_bytes'] for r in result['candidates']))
        self.assertEqual(result['selected']['method'], 'identity')
        self.assertEqual(result['selected']['encoding'], 'TNB1')
        self.assertEqual(result['selected']['bits'], 11)
        self.assertEqual(unpack_integer_rows(result['selected']['packet']), (1, [[x] for x in values]))
        neg = lambda xs: [-x for x in xs]
        row = select_integer_transform([0,1]*100, transforms={'negate': (neg,neg)},
                                       measure=self._measure, receipt_for=self._receipt)['selected']
        self.assertEqual((row['method'],row['encoding'],row['bits']), ('negate','TNB1',1))
        self.assertEqual([row[0] for row in unpack_integer_rows(row['packet'])[1]], [0,-1]*100)
        # Exact signed bit boundaries and identity tie for a small packet.
        for values, bits in (([-1,0]*100,1), ([-2,1]*100,2), ([-4,3]*100,3), ([-8,7]*100,4)):
            row = select_integer_transform(values, transforms={}, measure=self._measure,
                                           receipt_for=self._receipt)['selected']
            self.assertEqual(row['bits'], bits)
        row = select_integer_transform([], transforms={'same': (tuple,tuple)}, measure=self._measure,
                                       receipt_for=self._receipt)['selected']
        self.assertEqual((row['method'],row['encoding']), ('identity','TNI1'))

    def test_receipt_overhead_and_unavailable_transform(self):
        def wide(xs):
            return [x+(1<<100) for x in xs]
        def narrow(xs):
            return [x-(1<<100) for x in xs]
        def receipt(method, encoding, original, packet):
            return b'x'*10000 if encoding == 'TNB1' else b''
        result = select_integer_transform([-(1<<63),(1<<63)-1], transforms={'wide':(wide,narrow)},
                                          measure=self._measure, receipt_for=receipt)
        self.assertEqual(result['selected']['encoding'], 'TNI1')
        self.assertEqual(result['candidates'][-1], dict(method='wide',status='unavailable',reason='signed-int64-overflow'))

    def test_broken_inverse_and_invalid_controls_raise(self):
        for pair in ((lambda xs: [0]*len(xs),tuple), (lambda xs: [True]*len(xs),tuple),
                     (lambda xs: list(xs)+[0],tuple), (tuple,lambda xs: [False]*len(xs))):
            with self.assertRaises(ValueError):
                select_integer_transform([1,2], transforms={'bad':pair}, measure=self._measure,
                                         receipt_for=self._receipt)
        for transforms in ({'identity': (tuple,tuple)}, {'bad': (tuple,)}, {'': (tuple,tuple)}):
            with self.assertRaises(ValueError):
                select_integer_transform([1], transforms=transforms, measure=self._measure,
                                         receipt_for=self._receipt)
        with self.assertRaises(ValueError):
            select_integer_transform([1], transforms={}, measure=lambda *a,**kw: dict(ccz_bytes=1,receipt_bytes=0,total_bytes=0),
                                     receipt_for=self._receipt)


class ModularPowerRowsTests(unittest.TestCase):
    @staticmethod
    def independent_rows(seeds, first, count):
        # Independent arbitrary-precision power, not the provider's pow/mod helper.
        return [[struct.unpack("<q", (b**e & ((1 << 64)-1)).to_bytes(8, "little"))[0]
                 for b in seeds] for e in range(first, first+count)]

    def test_all_256_seeds_and_exponent_boundaries(self):
        for first, count in ((1, 1), (1, 64), (11, 10), (64, 1)):
            for low in range(0, 256, 64):
                with self.subTest(first=first, count=count, low=low):
                    seeds = list(range(low, low+64))
                    options = dict(exponent_first=first, exponent_count=count)
                    original_packet = pack_integer_rows([seeds], columns=64, bits=8, signed=False)
                    rows = self.independent_rows(seeds, first, count)
                    self.assertEqual(unpack_modular_power_rows(original_packet, **options), (64, rows))
                    candidate = pack_modular_power_rows(iter(rows), columns=64, **options)
                    self.assertIsNotNone(candidate)
                    self.assertEqual(len(candidate), 14+64)
                    self.assertEqual(unpack_modular_power_rows(candidate, **options), (64, rows))
                    self.assertEqual(pack_modular_power_rows(rows, columns=64, **options), candidate)

    def test_canonical_alias_and_signed_overflow(self):
        options = dict(exponent_first=11, exponent_count=10)
        # 64**11 vanishes modulo 2**64; 0 and 64 have identical entire columns.
        seeds = [64, 0, 255, 127, 3, 2]
        rows = self.independent_rows(seeds, 11, 10)
        self.assertTrue(any(v < 0 for row in rows for v in row))
        candidate = pack_modular_power_rows(rows, columns=len(seeds), **options)
        width, values = unpack_integer_rows(candidate)
        self.assertEqual(width, len(seeds))
        self.assertEqual(values[0][:2], [0, 0])
        self.assertEqual(unpack_modular_power_rows(candidate, **options), (width, rows))
        alternative = pack_integer_rows([seeds], columns=width, bits=8, signed=False)
        self.assertNotEqual(candidate, alternative)
        self.assertEqual(unpack_modular_power_rows(alternative, **options), (width, rows))

    def test_actual_shape_sizes_nonrepresentable_and_identity(self):
        options = dict(exponent_first=11, exponent_count=10)
        for width in (54, 57):
            with self.subTest(width=width):
                seeds = [i % 256 for i in range(width)]
                rows = self.independent_rows(seeds, 11, 10)
                packet = pack_modular_power_rows(rows, columns=width, **options)
                self.assertEqual(len(packet), 14+width)
                self.assertEqual(unpack_modular_power_rows(packet, **options), (width, rows))
                changed = [r[:] for r in rows]
                changed[0][0] ^= 1
                rng = random.Random(20261228+width)
                arbitrary = [[rng.randrange(-(1<<63), 1<<63) for _ in seeds] for _ in range(10)]
                for invalid in (changed, arbitrary):
                    self.assertIsNone(pack_modular_power_rows(invalid, columns=width, **options))
                    self.assertEqual(unpack_integer_rows(pack_integer_rows(invalid, columns=width)),
                                     (width, invalid))

    def test_strict_shape_value_and_exponent_metadata(self):
        options = dict(exponent_first=11, exponent_count=10)
        rows = self.independent_rows([0, 1], 11, 10)
        packet = pack_modular_power_rows(rows, columns=2, **options)
        for first, count in ((0, 10), (65, 1), (64, 2), (11, 0), (11, 55),
                             (True, 1), (1, False), (11.0, 10), (11, 10.0)):
            with self.subTest(first=first, count=count), self.assertRaises(ValueError):
                pack_modular_power_rows(rows, columns=2, exponent_first=first, exponent_count=count)
            with self.assertRaises(ValueError):
                unpack_modular_power_rows(packet, exponent_first=first, exponent_count=count)
        for width in (0, 65, True, 2.0):
            with self.subTest(width=width), self.assertRaises(ValueError):
                pack_modular_power_rows(rows, columns=width, **options)
        # Invalid input must fail even if its first column already fails the family test.
        for invalid in (None, [], rows[:-1], rows+[rows[0]], [r[:1] for r in rows],
                        [list(r)+[0] for r in rows], [[0, True]]+rows[1:],
                        [[0, 3.0]]+rows[1:], [[0, 1<<63]]+rows[1:],
                        [[0, -(1<<63)-1]]+rows[1:],
                        [[1, 0]]+rows[1:-1]+[[0, "bad"]]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                pack_modular_power_rows(invalid, columns=2, **options)

    def test_strict_packet_format(self):
        options = dict(exponent_first=11, exponent_count=10)
        packet = pack_integer_rows([[0, 255]], columns=2, bits=8, signed=False)
        self.assertEqual(unpack_modular_power_rows(packet, **options),
                         (2, self.independent_rows([0, 255], 11, 10)))
        for bad in (None, bytearray(packet), packet[:-1], packet+b"x", b"BAD!"+packet[4:],
                    pack_integer_rows([[0, 1]], columns=2),
                    pack_integer_rows([[0, 1]], columns=2, bits=8, signed=True),
                    pack_integer_rows([[0, 1]], columns=2, bits=7, signed=False),
                    pack_integer_rows([[0, 1]], columns=2, bits=16, signed=False),
                    pack_integer_rows([], columns=2, bits=8, signed=False),
                    pack_integer_rows([[0, 1], [0, 1]], columns=2, bits=8, signed=False)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                unpack_modular_power_rows(bad, **options)
        # The packet doesn't bind its external valid exponent metadata; a
        # caller must compare an independent source digest after reconstruction.
        self.assertNotEqual(unpack_modular_power_rows(packet, **options),
                            unpack_modular_power_rows(packet, exponent_first=12, exponent_count=10))
