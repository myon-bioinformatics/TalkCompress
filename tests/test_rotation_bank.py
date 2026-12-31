"""Exact orientation bank and actual existing CCCC cache transaction."""
import hashlib
import io
import json
from pathlib import Path
import random
import tempfile
import unittest

from RulePeerCodec.snapshot_delta import packet_json
from talkcompress import (pack_integer_rows, pack_numeric_rows, pack_rotation_bank,
                          unpack_rotation_bank)
from shared import load_vendored

cccc = load_vendored("talkcompress_rotation_bank_cccc", "vendor/makimonolib/_cacherecycle.py")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def family(n, *, rows=128, columns=16):
    modulus = n * 1009
    rng = random.Random(n)
    seed = [rng.randrange(modulus) for _ in range(columns)]
    cycle = [[(x + 1009*k) % modulus for x in seed] for k in range(n)]
    # Deliberately reverse the logical role order; phase 0 remains its own role.
    roles = {f"phase-{k}": (k, pack_integer_rows([cycle[(k+j)%n] for j in range(rows)], columns=columns))
             for k in reversed(range(n))}
    return roles, dict(cycle=cycle, columns=columns, permutation=list(range(columns)),
                       modulus=modulus, phases=[1009 % modulus]*columns)


def tar_candidate(candidate):
    """Existing CCCC deterministic TAR, not a new binary envelope."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        parts = root / "parts"
        parts.mkdir()
        (root / "receipt.json").write_bytes(candidate["receipt"])
        files = {"receipt.json": candidate["receipt"]}
        for name, packet in candidate["parts"].items():
            (parts / (name + ".bin")).write_bytes(packet)
            files[f"parts/{name}.bin"] = packet
        out = io.BytesIO()
        cccc.archive_write(root, out)
        return out.getvalue(), files


class RotationBankTests(unittest.TestCase):
    def test_all_orders_every_phase_and_exact_receipts(self):
        for n in range(1,17):
            with self.subTest(n=n):
                roles, args = family(n)
                result = pack_rotation_bank(roles, **args, measure=cccc.measure_binary_cache)
                self.assertTrue(result["rotation_eligible"])
                self.assertEqual(result["selected"]["total_bytes"], min(c["total_bytes"] for c in result["candidates"]))
                self.assertGreaterEqual(result["saving_vs_identity"], 0)
                original = {name: packet for name, (_,packet) in roles.items()}
                for candidate in result["candidates"]:
                    restored = unpack_rotation_bank(candidate["parts"], candidate["receipt"])
                    self.assertEqual(list(restored), list(original))
                    self.assertEqual(restored, original)
                    receipt = json.loads(candidate["receipt"])
                    self.assertEqual([role["phase"] for role in receipt["roles"]], list(reversed(range(n))))
                    self.assertEqual([role["sha256"] for role in receipt["roles"]], [digest(v) for v in original.values()])
                    self.assertEqual(candidate["receipt_bytes"], len(candidate["receipt"]))
                self.assertEqual(pack_rotation_bank(roles, **args,measure=cccc.measure_binary_cache),result)
        roles,args=family(1,rows=1,columns=2)
        self.assertEqual(pack_rotation_bank(roles,**args,measure=cccc.measure_binary_cache)["selected"]["method"],"identity")

    def test_distinct_logical_roles_and_canonical_permutation(self):
        cycle = [[23,-99,456],[456,23,-99],[-99,456,23]]
        roles = {"second":(1,pack_integer_rows(cycle[1:]+cycle[:1],columns=3)),
                 "first":(0,pack_integer_rows(cycle,columns=3)),
                 "same-bytes-different-role":(0,pack_integer_rows(cycle,columns=3))}
        result=pack_rotation_bank(roles,cycle=cycle,columns=3,permutation=[1,2,0])
        rotation=result["candidates"][1]
        restored=unpack_rotation_bank(rotation["parts"],rotation["receipt"])
        self.assertEqual(list(restored),list(roles))
        self.assertEqual(restored["first"],restored["same-bytes-different-role"])
        self.assertNotEqual(restored["first"],restored["second"])
        receipt=json.loads(rotation["receipt"])
        self.assertEqual(receipt["origin"],cycle.index(min(cycle)))
        # Same physical bytes do not collapse role or the separately declared phase.
        self.assertEqual(len(receipt["roles"]),3)

    def test_nonmatching_random_identity_fallback_and_invalid_inputs(self):
        roles,args=family(4,rows=16,columns=8)
        rng=random.Random(991)
        arbitrary=pack_integer_rows([[rng.randrange(-10000,10000) for _ in range(8)] for _ in range(16)],columns=8)
        roles["unrelated"]=(0,arbitrary)
        result=pack_rotation_bank(roles,**args,measure=cccc.measure_binary_cache)
        self.assertFalse(result["rotation_eligible"])
        self.assertEqual(len(result["candidates"]),1)
        self.assertEqual(result["selected"]["method"],"identity")
        self.assertEqual(unpack_rotation_bank(result["selected"]["parts"],result["selected"]["receipt"])["unrelated"],arbitrary)
        invalid=[({"../x":(0,arbitrary)},args),({"x":(True,arbitrary)},args),
                 ({"x":(4,arbitrary)},args),({"x":(0,pack_numeric_rows([[1.0]*8],columns=8))},args),
                 ({"x":(0,pack_integer_rows([[1]*8],columns=8,bits=4))},args),
                 ({"x":(0,arbitrary)},{**args,"cycle":[]}),
                 ({"x":(0,arbitrary)},{**args,"cycle":args["cycle"]*5}),
                 ({"x":(0,arbitrary)},{**args,"cycle":args["cycle"][:-1]}),
                 ({"x":(0,arbitrary)},{**args,"permutation":[0]*8})]
        for bad,options in invalid:
            with self.subTest(options=options),self.assertRaises(ValueError):
                pack_rotation_bank(bad,**options)
        # Total bound even with two otherwise valid individually-sized roles.
        packet=pack_integer_rows([[0]]*500001,columns=1)
        with self.assertRaisesRegex(ValueError,"total bank value"):
            pack_rotation_bank({"a":(0,packet),"b":(0,packet)},cycle=[[0]],columns=1,permutation=[0])

    def test_corruption_and_receipt_bounds(self):
        roles,args=family(4)
        result=pack_rotation_bank(roles,**args)
        chosen=result["candidates"][1]
        parts, receipt = chosen["parts"], chosen["receipt"]
        data=json.loads(receipt)
        def mutate(**kwargs):
            return packet_json({**data,**kwargs}).encode()
        for bad in (receipt+b" ", receipt[:-1]+b',"schema":"talkcompress-rotation-bank/1"}',
                    mutate(origin=4), mutate(order=0), mutate(cycle={**data["cycle"],"rows":1000000}),
                    mutate(roles=[*data["roles"],data["roles"][0]]),
                    mutate(roles=[{**data["roles"][0],"phase":(data["roles"][0]["phase"]+1)%4},*data["roles"][1:]]),
                    mutate(roles=[{**data["roles"][0],"sha256":"0"*64},*data["roles"][1:]]),
                    mutate(roles=[{**data["roles"][0],"rows":1000000},*data["roles"][1:]])):
            with self.assertRaises(ValueError):
                unpack_rotation_bank(parts,bad)
        for bad in ({}, {"cycle":parts["cycle"][:-1]}, {"cycle":parts["cycle"]+b"x"},
                    {**parts,"unexpected":b"x"}):
            with self.assertRaises(ValueError):
                unpack_rotation_bank(bad,receipt)

    def test_select_role_phase_and_verified_half_open_range(self):
        roles,args=family(16,rows=64,columns=16)
        result=pack_rotation_bank(roles,**args)
        originals={name:packet for name,(_,packet) in roles.items()}
        for candidate in result["candidates"]:
            parts, receipt=candidate["parts"],candidate["receipt"]
            selected=unpack_rotation_bank(parts,receipt,roles=["phase-0","phase-15"])
            self.assertEqual(list(selected),["phase-15","phase-0"])
            self.assertEqual(selected,{name:originals[name] for name in selected})
            self.assertEqual(unpack_rotation_bank(parts,receipt,phase=0),{"phase-0":originals["phase-0"]})
            for start,stop in ((0,0),(0,64),(3,19),(63,64)):
                from talkcompress import unpack_integer_rows
                _,rows=unpack_integer_rows(originals["phase-15"])
                got=unpack_rotation_bank(parts,receipt,roles="phase-15",row_range=(start,stop))
                self.assertEqual(got,{"phase-15":pack_integer_rows(rows[start:stop],columns=16)})
            for options in ({"roles":[]},{"roles":["phase-0","phase-0"]},{"roles":"absent"},
                            {"phase":True},{"phase":16},{"roles":"phase-0","phase":0},
                            {"row_range":(-1,2)},{"row_range":(3,2)},{"row_range":(0,65)},
                            {"row_range":(False,1)},{"row_range":(0,)}):
                with self.subTest(options=options),self.assertRaises(ValueError):
                    unpack_rotation_bank(parts,receipt,**options)
            data=json.loads(receipt)
            # An unselected identity physical part must still match its SHA.
            if candidate["method"]=="identity":
                with self.assertRaises(ValueError):
                    unpack_rotation_bank({**parts,"phase-15":parts["phase-15"][:-1]},receipt,roles="phase-0")
            else:
                # Only selected logical role SHA is verified during selective
                # rotation restoration; the caller binds the entire receipt.
                # An impossible byte count is a metadata-structure error,
                # even when that logical role is not selected for expansion.
                impossible=json.loads(receipt)
                impossible["roles"][0]["bytes"]=14
                with self.assertRaisesRegex(ValueError,"canonical TNI1 shape"):
                    unpack_rotation_bank(parts,packet_json(impossible).encode(),roles="phase-0")
                data["roles"][0]["sha256"]="0"*64
                wrong=packet_json(data).encode()
                self.assertEqual(unpack_rotation_bank(parts,wrong,roles="phase-0"),{"phase-0":originals["phase-0"]})
                with self.assertRaises(ValueError):
                    unpack_rotation_bank(parts,wrong,roles="phase-15",row_range=(0,1))
                with self.assertRaises(ValueError):
                    unpack_rotation_bank(parts,wrong)
        small,args=family(3,rows=8,columns=2)
        subset={"one":small["phase-0"],"another":small["phase-0"]}
        c=pack_rotation_bank(subset,**args)["candidates"][1]
        self.assertEqual(list(unpack_rotation_bank(c["parts"],c["receipt"],phase=0)),list(subset))
        with self.assertRaisesRegex(ValueError,"no logical role"):
            unpack_rotation_bank(c["parts"],c["receipt"],phase=1)

    def test_actual_one_key_archive_cache_isolation_and_measurement(self):
        roles,args=family(16,rows=512,columns=32)
        result=pack_rotation_bank(roles,**args,measure=cccc.measure_binary_cache)
        self.assertLess(result["candidates"][1]["total_bytes"],result["candidates"][0]["total_bytes"])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);cache=cccc.BinaryCache(root,max_bytes=2<<20)
            candidates=[]
            for candidate in result["candidates"]:
                tar, files=tar_candidate(candidate)
                # Independent caller keys: the physical cache never knows the phases.
                key=digest(("comparison:"+candidate["method"]).encode())
                self.assertNotIn(key,cache)
                with self.assertRaises(KeyError):
                    cache[key]
                cache[key]=tar
                self.assertIn(key,cache)
                restored=cache.restore_verified(key,sha256=digest(tar),size=len(tar))
                index,values=cccc.archive_read_many(restored,files,max_bytes=2<<20,max_total_bytes=2<<20)
                self.assertEqual(values,files)
                self.assertEqual(len(index),len(files))
                receipt=values.pop("receipt.json")
                packets={k.removeprefix("parts/").removesuffix(".bin"):v for k,v in values.items()}
                restored_roles = unpack_rotation_bank(packets,receipt)
                self.assertEqual(restored_roles,{name:p for name,(_,p) in roles.items()})
                self.assertEqual(list(restored_roles),list(roles))
                self.assertEqual(unpack_rotation_bank(packets,receipt,phase=0),{"phase-0":roles["phase-0"][1]})
                from talkcompress import unpack_integer_rows
                _, rows = unpack_integer_rows(roles["phase-0"][1])
                self.assertEqual(unpack_rotation_bank(packets,receipt,roles="phase-0",row_range=(10,20)),
                                 {"phase-0":pack_integer_rows(rows[10:20],columns=32)})
                candidates.append((root.joinpath(key+".ccz").stat().st_size,key,tar,files))
            self.assertLess(candidates[1][0],candidates[0][0])
            _,key,tar,files=candidates[1]
            independent=digest(b"independent caller context")
            self.assertNotIn(independent,cache)
            cache[independent]=tar
            self.assertIn(independent,cache)
            del cache[key]
            self.assertNotIn(key,cache)
            self.assertEqual(cache.restore_verified(independent,sha256=digest(tar),size=len(tar)),tar)
            path=root/(independent+".ccz")
            frame=path.read_bytes()
            path.write_bytes(frame[:-1])
            with self.assertRaises(cccc.IntegrityError):
                cache.restore_verified(independent,sha256=digest(tar),size=len(tar))
            # Valid self-consistent CCZ cannot substitute a malformed archive for
            # the independently expected complete transaction.
            path.unlink()
            cache[independent]=tar[:512]
            with self.assertRaises(cccc.IntegrityError):
                cache.restore_verified(independent,sha256=digest(tar),size=len(tar))
            with self.assertRaises(cccc.IntegrityError):
                cccc.archive_read_many(cache[independent],files,max_bytes=2<<20,max_total_bytes=2<<20)
            with self.assertRaises(ValueError):
                cccc.BinaryCache(root,max_bytes=512)[digest(b"overlimit")]=tar


if __name__ == "__main__":
    unittest.main()
