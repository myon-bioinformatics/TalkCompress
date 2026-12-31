import hashlib,json,unittest
from shared import json_structure
from talkcompress import pack_toon_rotation,unpack_toon_rotation
from RulePeerCodec.snapshot_delta import packet_json


def dump(model):
    return json_structure().dump_toon(model).encode()


class ToonRotationTests(unittest.TestCase):
    def check(self, raw, **kw):
        result=pack_toon_rotation(raw,**kw);chosen=result['selected']
        self.assertEqual(unpack_toon_rotation(chosen['parts'],chosen['receipt']),raw)
        self.assertEqual(result['source_sha256'], hashlib.sha256(raw).hexdigest())
        self.assertLessEqual(chosen['total_bytes'],result['identity_total_bytes'])
        return chosen

    def test_all_orders_and_phases(self):
        for n in range(1,17):
            for k in range(n):
                with self.subTest(n=n,k=k):
                    rows=[[(j+t*k)%n for j in range(n)] for t in range(128)]
                    raw=dump({'label':'日本語','data':{'rows':rows},'unit':'phase'})
                    self.check(raw,path=['data','rows'],permutation=list(range(n)),modulus=n,phases=[k]*n)

    def test_table_field_order_and_metadata(self):
        raw=dump({'schema':'example','tables':[{'label':'\u00e9','points':[{'b':2,'a':1},{'b':1,'a':2}]*1000}], 'tail':'0'})
        chosen=self.check(raw,path=['tables',0,'points'],permutation=[1,0])
        self.assertEqual(chosen['method'],'rows')
        self.assertNotIn('source',chosen['parts'])
        self.assertEqual(json.loads(chosen['receipt'])['fields'],['b','a'])

    def test_identity_fallback(self):
        for raw in (dump({'rows':[[1,2]]}),dump({'rows':[[1.25,-0.5]]*200}),b'rows[1]:\n  - [2]: 1.0,-0.0\n',
                    dump({'rows':[[True,False]]*200}),dump({'rows':[[1,2],[2,1]]*200}).replace(b'\n',b'\r\n'),
                    dump({'rows':[{'b':2,'a':1},{'a':2,'b':1}]})):
            with self.subTest(raw=raw[:20]):
                self.assertEqual(self.check(raw,path=['rows'],permutation=[1,0])['method'],'identity')

    def test_invalid_path_generator_and_tampering(self):
        raw=dump({'rows':[[1,2],[2,1]]*1000})
        for kwargs in ({'path':['missing'],'permutation':[1,0]}, {'path':['rows'],'permutation':[0,0]}, {'path':['rows'],'permutation':[1,0],'modulus':0,'phases':[0,0]}):
            with self.assertRaises(ValueError):pack_toon_rotation(raw,**kwargs)
        chosen=self.check(raw,path=['rows'],permutation=[1,0]);parts=chosen['parts'];r=json.loads(chosen['receipt'])
        for k in parts:
            with self.assertRaises(ValueError):unpack_toon_rotation({**parts,k:parts[k]+b'x'},chosen['receipt'])
        for changes in ({'sha256':'0'*64},{'bytes':1},{'path':['missing']},{'fields':['a','a']},{'method':None}):
            with self.assertRaises(ValueError):unpack_toon_rotation(parts,packet_json({**r,**changes}).encode())

    def test_noncanonical_and_malformed_receipt(self):
        raw=dump({'rows':[[1,2],[2,1]]*1000})
        for chosen in (self.check(raw,path=['rows'],permutation=[1,0]),
                       self.check(dump({'rows':[[1,2]]}),path=['rows'],permutation=[1,0])):
            receipt=chosen['receipt']; doc=json.loads(receipt)
            for bad in (json.dumps(doc,indent=2).encode(),receipt+b' ',
                        b'['*1200+b'0'+b']'*1200,b'{"schema":"a","schema":"b"}',
                        b'\xff',b'{"nan":NaN}', b' '*8193):
                with self.subTest(method=chosen['method'],prefix=bad[:25]):
                    with self.assertRaises(ValueError):unpack_toon_rotation(chosen['parts'],bad)

    def test_complete_measured_cost_not_raw_savings(self):
        raw=dump({'rows':[[1,2],[2,1]]*200})
        def measure(parts,*,receipt):
            size=1 if 'source' in parts else 1000
            return {'ccz_bytes':size,'receipt_bytes':len(receipt),'total_bytes':size+len(receipt)}
        self.assertEqual(self.check(raw,path=['rows'],permutation=[1,0],measure=measure)['method'],'identity')

if __name__=='__main__':unittest.main()
