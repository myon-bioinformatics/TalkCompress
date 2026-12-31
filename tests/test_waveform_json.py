import base64,copy,hashlib,io,json,math,random,unittest,wave

from RulePeerCodec.snapshot_delta import packet_json
from RulePeerCodec.waveform_json import _storage
from talkcompress import pack_waveform_json,restore_waveform_json


def b64(raw):
    return base64.b64encode(raw).decode('ascii')


def wav(pcm, width=2, channels=1):
    stream=io.BytesIO()
    with wave.open(stream,'wb') as out:
        out.setparams((channels,width,24000,0,'NONE','not compressed'))
        out.writeframes(pcm)
    return stream.getvalue()


class WaveformJSONTests(unittest.TestCase):
    def check(self,raw,options=None):
        result=pack_waveform_json(b64(raw),options)
        storage=json.loads(packet_json(result['storage']))
        self.assertEqual(result['stored_bytes'],len(packet_json(storage).encode()))
        self.assertLessEqual(result['stored_bytes'],result['identity_stored_bytes'])
        expected=hashlib.sha256(raw).hexdigest()
        restored=restore_waveform_json(storage,{'expected_source_sha256':expected})
        self.assertEqual(base64.b64decode(restored['raw_b64']),raw)
        self.assertTrue(restored['source_sha256_verified'])
        return result,storage

    def test_actual_deflate_identity_and_frame_seek(self):
        pcm=b'\x01\x00\x02\x00'*10000;raw=wav(pcm)
        result,storage=self.check(raw)
        self.assertEqual(result['method'],'identity')
        self.assertLess(result['stored_bytes'],len(raw))
        self.assertEqual({x['encoding'] for x in storage['objects'].values()},{'deflate'})
        selected=restore_waveform_json(storage,{'start':3,'stop':7,'expected_source_sha256':result['source_sha256']})
        self.assertEqual(base64.b64decode(selected['pcm_b64']),pcm[6:14])
        self.assertEqual(selected['sample_rate'],24000)
        self.assertTrue(selected['source_sha256_verified'])

    def test_declared_drift_predicted_range_and_full_verification(self):
        p=64;n=12000;table=[round(12000*math.sin(math.tau*i/p)) for i in range(p)]
        pcm=b''.join((table[t%p]+(t//p)%53).to_bytes(2,'little',signed=True) for t in range(n))
        raw=wav(pcm);result,storage=self.check(raw,{'period_frames':p})
        self.assertEqual(result['method'],'prediction')
        self.assertLess(result['stored_bytes'],result['identity_stored_bytes'])
        for verify in (False,True):
            selected=restore_waveform_json(storage,{'start':n-17,'stop':n,'verify_source':verify})
            self.assertEqual(base64.b64decode(selected['pcm_b64']),pcm[-34:])
            self.assertEqual(selected['source_sha256_verified'],verify)
            self.assertTrue(selected['encoded_sha256_verified'])

    def test_random_and_opaque_raw_fallback(self):
        rng=random.Random(20270101);raw=rng.randbytes(4096)
        result,storage=self.check(raw,{'sample_width':2,'channels':1,'period_frames':17})
        self.assertEqual(result['method'],'identity')
        self.assertEqual({x['encoding'] for x in storage['objects'].values()},{'raw'})
        _,opaque=self.check(b'unknown data')
        with self.assertRaises(ValueError):restore_waveform_json(opaque,{'start':0,'stop':1})

    def test_named_objects_deduplicate_and_corruption_rejected(self):
        storage=_storage({'a':b'exact','b':b'exact'},b'receipt')
        self.assertEqual(len(storage['objects']),1)
        raw=wav(b'\x01\x00'*8000);result,storage=self.check(raw)
        digest=next(iter(storage['objects']))
        for mutate in (
            lambda s:s['objects'][digest].update(b64='!!!!'),
            lambda s:s['objects'][digest].update(stored_sha256='0'*64),
            lambda s:s['objects'][digest].update(bytes=1),
            lambda s:s['objects'][digest].update(stored_bytes=99999),
            lambda s:s['parts'].update(extra=digest),
            lambda s:s['objects'].update(extra=s['objects'][digest]),
            lambda s:s.update(receipt_b64=b64(base64.b64decode(s['receipt_b64'])+b' ')),
        ):
            bad=copy.deepcopy(storage);mutate(bad)
            with self.assertRaises(ValueError):restore_waveform_json(bad,{'start':0,'stop':1})
        # Rebind the stored digest of a corrupted compressed stream; its
        # original payload SHA, size and exact stream still reject.
        bad=copy.deepcopy(storage);obj=bad['objects'][digest];body=base64.b64decode(obj['b64'])+b'x'
        obj.update(b64=b64(body),stored_sha256=hashlib.sha256(body).hexdigest(),stored_bytes=len(body))
        with self.assertRaises(ValueError):restore_waveform_json(bad)
        for opts in ({'expected_source_sha256':'0'*64},{'verify_source':1},{'start':-1},{'command':'bad'}):
            with self.assertRaises(ValueError):restore_waveform_json(storage,opts)
        for raw64 in ('YQ','YQ==\n','YR==','!!!!'):
            with self.assertRaises(ValueError):pack_waveform_json(raw64)
        with self.assertRaises(ValueError):pack_waveform_json(b64(raw),{'sample_width':2,'channels':0})


if __name__=='__main__':unittest.main()
