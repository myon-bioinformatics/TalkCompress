import hashlib,io,json,math,random,struct,unittest,wave
from unittest.mock import patch
from RulePeerCodec.snapshot_delta import packet_json
from talkcompress import (pack_waveform,unpack_waveform,unpack_waveform_range,
                          pack_integer_rows,pack_predictive_rows,unpack_predictive_rows_range)


def pcm(rows,width,signed):
    return b''.join(v.to_bytes(width,'little',signed=signed) for row in rows for v in row)


def riff(payload,width,channels,rate=8000,*,before=b'',after=b'',pad=b'\0'):
    fmt=struct.pack('<HHIIHH',1,channels,rate,rate*width*channels,width*channels,width*8)
    def chunk(tag,data):return tag+struct.pack('<I',len(data))+data+(pad if len(data)%2 else b'')
    body=b'WAVE'+before+chunk(b'fmt ',fmt)+chunk(b'data',payload)+after
    return b'RIFF'+struct.pack('<I',len(body))+body


class WaveformTests(unittest.TestCase):
    def check(self,raw,expected,frames,expected_channels,width,**kw):
        result=pack_waveform(raw,**kw);chosen=result['selected'];parts,receipt=chosen['parts'],chosen['receipt']
        self.assertEqual(unpack_waveform(parts,receipt),raw)
        self.assertEqual(result['source_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertLessEqual(chosen['total_bytes'],result['identity_total_bytes'])
        for a,b in ((0,0),(0,min(frames,1)),(max(0,frames-3),frames),(frames,frames),(0,frames)):
            for verify in (False,True):
                row=unpack_waveform_range(parts,receipt,start=a,stop=b,verify_source=verify)
                self.assertEqual(row['pcm'],expected[a*expected_channels*width:b*expected_channels*width])
                self.assertEqual(row['slice_sha256'],hashlib.sha256(row['pcm']).hexdigest())
                self.assertEqual(row['source_sha256_verified'],verify or (a,b)==(0,frames) or chosen['method']=='identity')
                self.assertTrue(row['encoded_sha256_verified'])
        return result

    def test_order_1_to_16_and_widths_channels(self):
        for p in range(1,17):
            for width in (1,2,3,4):
                for c in (1,2):
                    signed=width!=1;lo=-(1<<(8*width-1)) if signed else 0;hi=(1<<(8*width-int(signed)))-1
                    rows=[[lo+(hi-lo)*((i+j)%p)//max(p-1,1) for j in range(c)] for i in range(p)]
                    frames=129+p;raw=pcm([rows[i%p] for i in range(frames)],width,signed)
                    with self.subTest(p=p,width=width,c=c):self.check(raw,raw,frames,c,width,period_frames=p,sample_width=width,channels=c,sample_rate=8000)

    def test_wav_header_duplicate_pattern_nonzero_pad_and_trailer(self):
        payload=bytes([0,255,128])*1001;pre=b'JUNK'+struct.pack('<I',len(payload))+payload+b'Z';post=b'JUNK'+struct.pack('<I',3)+b'end'+b'X'
        raw=riff(payload,1,1,before=pre,after=post,pad=b'Q');result=self.check(raw,payload,len(payload),1,1,period_frames=3)
        chosen=result['selected'];self.assertEqual(unpack_waveform(chosen['parts'],chosen['receipt']),raw)
        if chosen['method']=='prediction':
            self.assertTrue(chosen['parts']['prefix'].endswith(struct.pack('<I',len(payload))))
            self.assertEqual(chosen['parts']['suffix'],b'Q'+post)
        malformed=riff(b'abcde',2,2);r=pack_waveform(malformed,period_frames=1);s=r['selected'];self.assertEqual(r['meta']['format'],'opaque');self.assertEqual(unpack_waveform(s['parts'],s['receipt']),malformed)
        with self.assertRaises(ValueError):unpack_waveform_range(s['parts'],s['receipt'])

    def test_harmonic_drift_noise_tail_and_long_period(self):
        rng=random.Random(2027);p=257;frames=4*p+13;table=[round(12000*math.sin(math.tau*i/p)+1000*math.sin(3*math.tau*i/p)) for i in range(p)]
        for kind in ('exact','drift','noise'):
            rows=[[table[i%p]+(0 if kind=='exact' else i//p if kind=='drift' else rng.randrange(-100,101))] for i in range(frames)]
            raw=pcm(rows,2,True);self.check(raw,raw,frames,1,2,period_frames=p,sample_width=2,channels=1)

    def test_unknown_tiny_empty_invalid_and_tamper(self):
        for raw in (b'opaque\0data',b'',b'RIFF\x01',bytes.fromhex('524946460c000000574156454c4953544e000000958ccb242096a8c387566e')):
            r=pack_waveform(raw,period_frames=1);s=r['selected'];self.assertEqual(s['method'],'identity');self.assertEqual(unpack_waveform(s['parts'],s['receipt']),raw)
        self.check(b'',b'',0,1,2,sample_width=2,channels=1,period_frames=1)
        for kw in ({'period_frames':0},{'sample_width':2,'channels':0},{'sample_width':2,'channels':1},{'period_frames':True}):
            with self.assertRaises(ValueError):pack_waveform(b'x',**kw)
        raw=b'\x01\x00\x02\x00'*4000;r=pack_waveform(raw,sample_width=2,channels=1,period_frames=2);s=r['selected'];parts,receipt=s['parts'],s['receipt'];self.assertEqual(s['method'],'prediction')
        for name in parts:
            with self.assertRaises(ValueError):unpack_waveform_range({**parts,name:parts[name]+b'x'},receipt,start=0,stop=1)
        doc=json.loads(receipt)
        for meta in ({'period_frames':3},{'channels':2},{'frames':1},{'sample_width':1}):
            with self.assertRaises(ValueError):unpack_waveform(parts,packet_json({**doc,'meta':{**doc['meta'],**meta}}).encode())
        for a,b in ((-1,2),(2,1),(0,8001),(True,2)):
            with self.assertRaises(ValueError):unpack_waveform_range(parts,receipt,start=a,stop=b)
        with self.assertRaises(ValueError):unpack_waveform(parts,receipt+b' ')
        wrong=packet_json({**doc,'sha256':'0'*64}).encode()
        self.assertFalse(unpack_waveform_range(parts,wrong,start=1,stop=2)['source_sha256_verified'])
        with self.assertRaises(ValueError):unpack_waveform_range(parts,wrong,start=1,stop=2,verify_source=True)

    def test_explicit_signed_and_unsigned_pcm(self):
        for width,signed,values in ((1,True,[-128,127]),(2,False,[0,65535]),(4,False,[0,4294967295])):
            raw=pcm([[v] for v in values]*1000,width,signed)
            self.check(raw,raw,2000,1,width,period_frames=2,sample_width=width,channels=1,signed=signed)

    def test_wav_native_endian_exact_original_span(self):
        import sys
        payload=bytes.fromhex('0100000102000002')*3000
        raw=riff(payload,2,1);little=pack_waveform(raw,period_frames=4)['selected']
        self.assertEqual(little['method'],'prediction')
        with patch.object(sys,'byteorder','big'):
            big=pack_waveform(raw,period_frames=4)['selected']
            for selected in (little,big):
                self.assertEqual(unpack_waveform(selected['parts'],selected['receipt']),raw)
                self.assertEqual(unpack_waveform_range(selected['parts'],selected['receipt'],start=1,stop=3)['pcm'],payload[2:6])
            identity=pack_waveform(raw)['selected']
            self.assertEqual(unpack_waveform_range(identity['parts'],identity['receipt'],start=1,stop=3)['pcm'],payload[2:6])
            with patch.object(wave.Wave_read,'readframes',return_value=bytes([255])*len(payload)):
                r=pack_waveform(raw,period_frames=4);self.assertEqual(r['meta']['format'],'opaque')

    def test_measure_complete_fallback(self):
        raw=b'\x01\x00\x02\x00'*2000
        def measure(parts,*,receipt):
            size=1 if 'source' in parts and not parts['source'].startswith(b'TNI1') else 100000
            return {'ccz_bytes':size,'receipt_bytes':len(receipt),'total_bytes':size+len(receipt)}
        self.assertEqual(pack_waveform(raw,period_frames=2,sample_width=2,channels=1,measure=measure)['selected']['method'],'identity')

    def test_integer_phase_table_direct_range(self):
        table=[[1,2],[3,4],[5,6]];source=pack_integer_rows([table[i%3] for i in range(1000)],columns=2);p=pack_integer_rows(table,columns=2)
        r=pack_predictive_rows(source,predictor=p,phase_stride=1)['selected'];self.assertEqual(unpack_predictive_rows_range(r['parts'],r['receipt'],start=998,stop=1000)['packet'],pack_integer_rows([table[998%3],table[999%3]],columns=2))
        with self.assertRaises(ValueError):pack_predictive_rows(source,predictor=p,phase_stride=1,permutation=[1,0])

if __name__=='__main__':unittest.main()
