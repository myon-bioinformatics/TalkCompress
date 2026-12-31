"""Exact residual composition of bounded existing integer/binary64 packets."""
import hashlib
import json
import math
import random
import struct
import unittest
import zlib

from RulePeerCodec.snapshot_delta import packet_json
from talkcompress import (pack_integer_rows, pack_numeric_rows, pack_predictive_rows,
                          unpack_predictive_rows)


def _measure(parts, *, receipt):
    compressed = {k: zlib.compress(v) for k,v in parts.items()}
    assert all(zlib.decompress(compressed[k]) == v for k,v in parts.items())
    stored = sum(map(len, compressed.values()))
    return {'ccz_bytes': stored, 'receipt_bytes': len(receipt), 'total_bytes': stored+len(receipt)}


def _restore(result):
    chosen = result['selected']
    return unpack_predictive_rows(chosen['parts'], chosen['receipt'])


def _matrix_table(n):
    angles = [math.tau*k/n for k in range(n)]
    return [[math.cos(a), -math.sin(a), math.sin(a), math.cos(a)] for a in angles]


class PredictiveRowsTests(unittest.TestCase):
    def test_near_integer_and_existing_exact_fallback(self):
        rows = [[-123, 456, 999], [999,-123,456], [456,999,-123]] * 1000
        seed = pack_integer_rows([rows[0]], columns=3)
        args = {'predictor': seed, 'permutation': [1,2,0]}
        original = pack_integer_rows(rows, columns=3)
        exact = pack_predictive_rows(original, **args)
        self.assertEqual(exact['selected']['method'], 'rotation')
        self.assertEqual(_restore(exact), original)
        rows = [row.copy() for row in rows]
        for i,j in ((31,0),(903,1),(1499,2)):
            rows[i][j] += 1
        original = pack_integer_rows(rows, columns=3)
        near = pack_predictive_rows(original, **args)
        self.assertEqual(near['selected']['method'], 'sparse-residual')
        self.assertGreater(near['saving_vs_baseline'], 0)
        self.assertEqual(_restore(near), original)
        self.assertEqual(pack_predictive_rows(original, **args), near)
        with self.assertRaises(ValueError):
            pack_predictive_rows(pack_integer_rows([[1,2]], columns=2,bits=3), predictor=seed,permutation=[1,0])

    def test_every_phase_1_to_16_including_identity(self):
        # Store the table once. Every decode must recover its exact signed-zero
        # and finite binary64 bits regardless of sin/cos rounding at generation.
        for n in range(1,17):
            table = _matrix_table(n)
            predictor = pack_numeric_rows(table, columns=4)
            for k in range(n):
                with self.subTest(n=n,k=k):
                    rows = [table[(t*k)%n].copy() for t in range(64)]
                    if k==0:
                        self.assertEqual(rows,[table[0]]*len(rows))
                    rows[13][1] = math.nextafter(rows[13][1], math.inf)
                    source = pack_numeric_rows(rows, columns=4)
                    result = pack_predictive_rows(source,predictor=predictor,phase_stride=k,measure=_measure)
                    self.assertEqual(_restore(result),source)
                    self.assertEqual(result['selected']['total_bytes'],min(c['total_bytes'] for c in result['candidates']))
                    # The same n/k orders in exact integer residue rows, with
                    # independent source→destination phase construction.
                    permutation = [(i+k)%3 for i in range(3)]
                    phases = [(k*(i+1))%n for i in range(3)]
                    row = [i%n for i in range(3)]
                    integer = []
                    for _ in range(64):
                        integer.append(row)
                        nxt = [0,0,0]
                        for i,j in enumerate(permutation):
                            nxt[j] = (row[i]+phases[j])%n
                        row = nxt
                    if k==0:
                        self.assertEqual(integer,[integer[0]]*len(integer))
                    seed = pack_integer_rows([integer[0]],columns=3)
                    integer[13] = integer[13].copy()
                    integer[13][1] += 1
                    source = pack_integer_rows(integer,columns=3)
                    result = pack_predictive_rows(source,predictor=seed,permutation=permutation,
                        modulus=n,phases=phases,measure=_measure)
                    self.assertEqual(_restore(result),source)

    def test_bitwise_near_float_positive_and_random_fallback(self):
        rng = random.Random(231231)
        table = _matrix_table(64)
        predictor = pack_numeric_rows(table,columns=4)
        rows = [table[t%64].copy() for t in range(3000)]
        for t in range(15,3000,137):
            i=rng.randrange(4);rows[t][i]=math.nextafter(rows[t][i],math.inf)
        source=pack_numeric_rows(rows,columns=4)
        result=pack_predictive_rows(source,predictor=predictor,phase_stride=1)
        self.assertEqual(result['selected']['method'],'sparse-residual')
        self.assertEqual(_restore(result),source)
        measured=pack_predictive_rows(source,predictor=predictor,phase_stride=1,measure=_measure)
        self.assertGreater(measured['saving_vs_baseline'],0)
        self.assertEqual(_restore(measured),source)
        selected = measured['selected']
        self.assertEqual(selected['total_bytes'],min(c['total_bytes'] for c in measured['candidates']))
        random_source=pack_numeric_rows(([rng.uniform(-1,1) for _ in range(4)] for _ in range(1000)),columns=4)
        random_result=pack_predictive_rows(random_source,predictor=predictor,phase_stride=1,measure=_measure)
        self.assertEqual(random_result['selected']['method'],'identity')
        self.assertEqual(_restore(random_result),random_source)
        tiny=pack_numeric_rows([table[0]],columns=4)
        self.assertEqual(pack_predictive_rows(tiny,predictor=predictor,phase_stride=0)['selected']['method'],'identity')
        for bad in (float('nan'),float('inf'),-float('inf')):
            with self.assertRaises(ValueError):pack_numeric_rows([[bad]],columns=1)

    def test_dense_residual_and_signed_overflow(self):
        rows = [[1000,2000],[2000,1000]] * 2000
        seed = pack_integer_rows([rows[0]],columns=2)
        rows = [[x+1 for x in r] for r in rows]
        original = pack_integer_rows(rows,columns=2)
        # With all residuals nonzero, dense is smaller than sparse. The
        # existing exact rotation candidate still beats both for this input.
        result=pack_predictive_rows(original,predictor=seed,permutation=[1,0])
        candidates={r['method']:r['total_bytes'] for r in result['candidates']}
        self.assertLess(candidates['dense-residual'],candidates['sparse-residual'])
        self.assertEqual(_restore(result),original)
        extreme=pack_integer_rows([[-(1<<63),0],[(1<<63)-1,0]],columns=2)
        predictor=pack_integer_rows([[(1<<63)-1,0]],columns=2)
        result=pack_predictive_rows(extreme,predictor=predictor,permutation=[0,1])
        self.assertEqual(result['residual_unavailable'],'signed-int64-residual-overflow')
        self.assertEqual(_restore(result),extreme)

    def test_fail_closed_receipt_and_malformed_sparse(self):
        table = _matrix_table(4);predictor=pack_numeric_rows(table,columns=4)
        rows = [table[t%4].copy() for t in range(2000)];rows[100][1]=math.nextafter(rows[100][1],math.inf)
        source=pack_numeric_rows(rows,columns=4)
        chosen=pack_predictive_rows(source,predictor=predictor,phase_stride=1)['selected']
        self.assertEqual(chosen['method'],'sparse-residual')
        parts,receipt=chosen['parts'],chosen['receipt'];meta=json.loads(receipt)
        def wire(**changes):return packet_json({**meta,**changes}).encode()
        for bad in (receipt+b' ',b'\xff',b'x'*8193,wire(rows=1_000_001),wire(columns=65),
                    wire(phase_stride=4),wire(source_sha256='0'*64),wire(method='dense-residual'),
                    receipt[:-1]+b',"kind":"binary64"}'):
            with self.subTest(bad=bad[:60]), self.assertRaises(ValueError):unpack_predictive_rows(parts,bad)
        for invalid in ([[1,1],[1,2]],[[1,0]],[[8000,1]],[[3,1],[2,2]]):
            bad=pack_integer_rows(invalid,columns=2,bits=16,signed=False)
            changed={**parts,'residual':bad}
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                unpack_predictive_rows(changed,wire(part_sha256={**meta['part_sha256'],'residual':hashlib.sha256(bad).hexdigest()}))
        # A malicious rebound XOR that creates NaN must not enter TNR1.
        word=struct.unpack('>Q',struct.pack('>d',table[0][0]))[0]
        bad=pack_integer_rows([[0,word^0x7ff8000000000000]],columns=2,bits=64,signed=False)
        changed={**parts,'residual':bad}
        with self.assertRaises(ValueError):unpack_predictive_rows(changed,wire(part_sha256={**meta['part_sha256'],'residual':hashlib.sha256(bad).hexdigest()}))
        with self.assertRaises(ValueError):unpack_predictive_rows({**parts,'extra':b'x'},receipt)
        for stride in (-1,4,True,None):
            with self.assertRaises(ValueError):pack_predictive_rows(source,predictor=predictor,phase_stride=stride)
        giant=pack_integer_rows(([0] for _ in range(10000)),columns=1,bits=1)
        with self.assertRaises(ValueError):pack_predictive_rows(pack_integer_rows([[0]],columns=1),predictor=giant,permutation=[0])
