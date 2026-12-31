"""Receipt-bound direct interval restoration without changing existing packets."""
import hashlib
import json
import math
import random
import struct
import unittest
from unittest.mock import patch

from RulePeerCodec.numeric_rows import _rotation_receipt, _integer_rows_slice
from RulePeerCodec.predictive_rows import _receipt
from RulePeerCodec.snapshot_delta import packet_json
from talkcompress import (pack_integer_rows, pack_numeric_rows, pack_rotation_rows,
    unpack_rotation_rows, unpack_rotation_rows_range, pack_predictive_rows,
    unpack_predictive_rows, unpack_predictive_rows_range)


def sha(packet):
    return hashlib.sha256(packet).hexdigest()


class RestoreRangesTests(unittest.TestCase):
    def check_report(self, result, expected, source, start, stop, count, verified=False):
        self.assertEqual(result['packet'], expected)
        self.assertEqual(result['slice_sha256'], sha(expected))
        self.assertEqual(result['source_sha256'], sha(source))
        self.assertEqual((result['start'], result['stop'], result['source_rows']), (start, stop, count))
        self.assertIs(result['encoded_sha256_verified'], True)
        self.assertIs(result['source_sha256_verified'], verified)

    def test_actual_bit_offsets_every_width_and_signedness(self):
        rng = random.Random(231231)
        for bits in range(1,65):
            for signed in (False, True):
                low = -(1 << (bits-1)) if signed else 0
                # TNB1 unsigned 64 can represent outside canonical TNI1; choose
                # signed-int64-compatible values for this source receipt.
                high = (1 << (bits-1))-1 if signed else min((1 << bits)-1,(1 << 63)-1)
                rows = [[rng.randint(low,high) for _ in range(3)] for _ in range(9)]
                packet=pack_integer_rows(rows,columns=3,bits=bits,signed=signed)
                source=pack_integer_rows(rows,columns=3)
                receipt=_rotation_receipt('identity',packet,sha(source),9,3)
                for start,stop in ((0,0),(0,1),(1,4),(6,8),(8,9),(9,9),(0,9)):
                    with self.subTest(bits=bits,signed=signed,start=start,stop=stop):
                        result=unpack_rotation_rows_range(packet,receipt,start=start,stop=stop)
                        self.check_report(result,pack_integer_rows(rows[start:stop],columns=3),source,start,stop,9,(start,stop)==(0,9))
        # TNI1 byte-aligned ranges of all existing signed widths.
        for value in (127,128,32768,1<<40):
            rows=[[value,-value],[0,1],[1,2]];packet=pack_integer_rows(rows,columns=2)
            receipt=_rotation_receipt('identity',packet,sha(packet),3,2)
            result=unpack_rotation_rows_range(packet,receipt,start=1,stop=3,verify_source=True)
            self.check_report(result,pack_integer_rows(rows[1:],columns=2),packet,1,3,3,True)

    def test_rotation_jump_all_orders_and_identity(self):
        for n in range(1,17):
            for k in range(n):
                with self.subTest(n=n,k=k):
                    permutation=[(i+k)%n for i in range(n)]
                    phases=[(k*(i+1))%n for i in range(n)]
                    row=list(range(n));rows=[]
                    for _ in range(257):
                        rows.append(row)
                        nxt=[0]*n
                        for i,j in enumerate(permutation):nxt[j]=(row[i]+phases[j])%n
                        row=nxt
                    packet=pack_integer_rows([rows[0]],columns=n)
                    source=pack_integer_rows(rows,columns=n)
                    receipt=_rotation_receipt('rotation',packet,sha(source),257,n,permutation,n,phases)
                    if k==0:self.assertEqual(rows,[rows[0]]*257)
                    result=unpack_rotation_rows_range(packet,receipt,start=251,stop=257)
                    self.check_report(result,pack_integer_rows(rows[251:257],columns=n),source,251,257,257)
                    checked=unpack_rotation_rows_range(packet,receipt,start=17,stop=20,verify_source=True)
                    self.check_report(checked,pack_integer_rows(rows[17:20],columns=n),source,17,20,257,True)
        # Without phase arithmetic: signed 64-bit values preserved.
        rows=[[1<<62,-(1<<63)],[-(1<<63),1<<62]]*400
        r=pack_rotation_rows(rows,columns=2,permutation=[1,0])['selected']
        result=unpack_rotation_rows_range(r['packet'],r['receipt'],start=799)
        self.assertEqual(result['packet'],pack_integer_rows(rows[-1:],columns=2))

    def test_predictive_dense_sparse_all_orders(self):
        for n in range(1,17):
            table=[]
            for p in range(n):
                theta=math.tau*p/n;c=math.cos(theta);q=math.sin(theta);table.append([c,-q,q,c])
            predictor=pack_numeric_rows(table,columns=4)
            for k in range(n):
                with self.subTest(n=n,k=k):
                    rows=[table[k*t%n].copy() for t in range(67)]
                    rows[2][0]=math.nextafter(rows[2][0],math.inf)
                    rows[66][1]=math.nextafter(rows[66][1],-math.inf)
                    source=pack_numeric_rows(rows,columns=4)
                    def bits(v):return struct.unpack('>Q',struct.pack('>d',v))[0]
                    rr=[[bits(v)^bits(p) for v,p in zip(row,table[t*k%n])] for t,row in enumerate(rows)]
                    sparse=[[t*4+i,v] for t,row in enumerate(rr) for i,v in enumerate(row) if v]
                    for method,residual,cols in (('dense-residual',rr,4),('sparse-residual',sparse,2)):
                        bitsize=max(1,max(v.bit_length() for row in residual for v in row))
                        parts={'predictor':predictor,'residual':pack_integer_rows(residual,columns=cols,bits=bitsize,signed=False)}
                        receipt=_receipt('binary64',method,parts,source,67,4,phase_stride=k)
                        result=unpack_predictive_rows_range(parts,receipt,start=65,stop=67)
                        self.check_report(result,pack_numeric_rows(rows[65:],columns=4),source,65,67,67)
                        # Select phase zero/signed zero and a nonzero residual.
                        self.assertEqual(unpack_predictive_rows_range(parts,receipt,start=0,stop=3,verify_source=True)['packet'],pack_numeric_rows(rows[:3],columns=4))

    def test_actual_selected_integer_predictive_and_identity(self):
        rows=[[1,2,3],[3,1,2],[2,3,1]]*1000
        rows=[r.copy() for r in rows];rows[100][1]+=1;rows[-1][0]-=1
        source=pack_integer_rows(rows,columns=3)
        r=pack_predictive_rows(source,predictor=pack_integer_rows([rows[0]],columns=3),permutation=[1,2,0])['selected']
        self.assertEqual(r['method'],'sparse-residual')
        self.check_report(unpack_predictive_rows_range(r['parts'],r['receipt'],start=2997),pack_integer_rows(rows[-3:],columns=3),source,2997,3000,3000)
        self.assertEqual(unpack_predictive_rows(r['parts'],r['receipt']),source)
        # Explicit dense integer packet exercises signed offsets irrespective of selection cost.
        baseline=[[1,2,3],[3,1,2],[2,3,1]]*1000
        parts={'predictor':pack_integer_rows([baseline[0]],columns=3), 'residual':pack_integer_rows([[v-p for v,p in zip(a,b)] for a,b in zip(rows,baseline)],columns=3,bits=2,signed=True)}
        receipt=_receipt('integer','dense-residual',parts,source,len(rows),3,permutation=[1,2,0])
        self.check_report(unpack_predictive_rows_range(parts,receipt,start=2997),pack_integer_rows(rows[-3:],columns=3),source,2997,3000,3000)
        # Whole packet identity is valid at the empty and full edges.
        table=[[0.0,-0.0,1.0,-1.0]];pred=pack_numeric_rows(table,columns=4)
        r=pack_predictive_rows(pred,predictor=pred,phase_stride=0)['selected']
        self.assertEqual(r['method'],'identity')
        self.check_report(unpack_predictive_rows_range(r['parts'],r['receipt'],start=0,stop=0),pack_numeric_rows([],columns=4),pred,0,0,1)
        self.check_report(unpack_predictive_rows_range(r['parts'],r['receipt']),pred,pred,0,1,1,True)

    def test_integrity_scope_and_corrupt_outside_range(self):
        rows=[[0,1],[1,0]]*500;source=pack_integer_rows(rows,columns=2)
        r=pack_rotation_rows(rows,columns=2,permutation=[1,0])['selected'];packet,receipt=r['packet'],r['receipt']
        for start,stop in ((-1,1),(0,-1),(2,1),(1001,None),(0,1001),(True,2),(0,False)):
            for verify in (False,True):
                with self.subTest(start=start,stop=stop,verify=verify),self.assertRaises(ValueError):
                    unpack_rotation_rows_range(packet,receipt,start=start,stop=stop,verify_source=verify)
        with self.assertRaises(ValueError):unpack_rotation_rows_range(packet,receipt,start=0,stop=1,verify_source='yes')
        # A rebound whole-source hash is not independently verified by a partial range.
        bad=packet_json({**json.loads(receipt),'source_sha256':'0'*64}).encode()
        partial=unpack_rotation_rows_range(packet,bad,start=500,stop=501)
        self.assertFalse(partial['source_sha256_verified']);self.assertTrue(partial['encoded_sha256_verified'])
        with self.assertRaises(ValueError):unpack_rotation_rows_range(packet,bad,start=500,stop=501,verify_source=True)
        with self.assertRaises(ValueError):unpack_rotation_rows_range(packet,bad)
        with self.assertRaises(ValueError):unpack_rotation_rows_range(packet[:-1],receipt,start=0,stop=0)
        # Sparse residual validation covers every encoded pair, even outside selection.
        pred=pack_numeric_rows([[0.,-0.]],columns=2);source=pack_numeric_rows([[0.,-0.]]*10,columns=2)
        for pairs in ([[0,1],[18,0]],[[18,1],[18,1]],[[21,1]],[[18,1],[17,1]]):
            parts={'predictor':pred,'residual':pack_integer_rows(pairs,columns=2,bits=8,signed=False)}
            receipt=_receipt('binary64','sparse-residual',parts,source,10,2,phase_stride=0)
            with self.subTest(pairs=pairs),self.assertRaises(ValueError):
                unpack_predictive_rows_range(parts,receipt,start=0,stop=1)
        # Dense residual outside selected interval is not decoded or semantically
        # checked; explicitly requested full verification rejects the NaN.
        badword=0x7ff8000000000000
        parts={'predictor':pred,'residual':pack_integer_rows([[0,0]]*9+[[badword,0]],columns=2,bits=64,signed=False)}
        receipt=_receipt('binary64','dense-residual',parts,source,10,2,phase_stride=0)
        result=unpack_predictive_rows_range(parts,receipt,start=0,stop=1)
        self.assertFalse(result['source_sha256_verified'])
        with self.assertRaises(ValueError):unpack_predictive_rows_range(parts,receipt,start=0,stop=1,verify_source=True)

    def test_late_range_does_not_step_full_timeline(self):
        rows=[[1,2,3],[3,1,2],[2,3,1]]*6000
        source=pack_integer_rows(rows,columns=3);seed=pack_integer_rows([rows[0]],columns=3)
        receipt=_rotation_receipt('rotation',seed,sha(source),len(rows),3,[1,2,0])
        from RulePeerCodec import numeric_rows as owner
        original_next=owner._rotation_next
        with patch.object(owner,'_rotation_next',wraps=original_next) as step:
            result=unpack_rotation_rows_range(seed,receipt,start=len(rows)-3)
            self.assertLessEqual(step.call_count,3)
        self.assertEqual(result['packet'],pack_integer_rows(rows[-3:],columns=3))
        # An invalid requested interval with full verification must fail before
        # allocation/expansion, not after a full timeline walk.
        with patch.object(owner,'_rotation_next',wraps=original_next) as step:
            with self.assertRaises(ValueError):unpack_rotation_rows_range(seed,receipt,start=len(rows)+1,verify_source=True)
            self.assertEqual(step.call_count,0)
