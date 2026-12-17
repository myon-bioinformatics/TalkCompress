"""Round-trip one complete request through the existing packet and xray APIs."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from RulePeerCodec.json_packet import MAX_JSON_BYTES, pack_json, unpack_json
from RulePeerCodec.snapshot_delta import packet_json
from talklib.compression_xray import compression_xray
from talklib.tokenizer import exact_wire_encoder, load_counter


def request_pair():
    item = '{"text":"ひらがな カタカナ 漢字 ABC123 😀 👩‍💻 が か\u3099","z":-0.0,"a":1e0}'
    raw = '[\r\n' + ',\r\n'.join([item] * 32) + '\r\n]'
    _, packet = pack_json(raw.encode())
    before = packet_json({"source": raw})
    after = packet_json({"instruction": "Restore source with RulePeerCodec.unpack_json",
                         "packet": packet.decode()})
    return before, after


def restore(wire):
    packet = json.loads(wire)["packet"].encode()
    return packet_json({"source": unpack_json(packet).decode()})


class RequestReplay(unittest.TestCase):
    def test_cache_contract_without_optional_assets(self):
        calls = []
        def encode(text):
            calls.append(text)
            return [len(text), 0]
        with patch("talklib.tokenizer._hf_encoder", return_value=encode) as loader:
            cached = exact_wire_encoder("qwen3", cache=True)
            self.assertEqual(cached("が"), (1, 0))
            self.assertEqual(cached("が"), (1, 0))
            self.assertEqual(calls, ["が"])
            loader.assert_called_once_with("qwen3", leading_space=False)
        # These stand-in IDs test only cache mechanics, not tokenization quality.

    def test_hf_compiles_v1_once(self):
        from talklib import tokenizer
        class Editable:
            def compile(self):
                compiled_calls.append("compile")
                return SimpleNamespace(encode=lambda text, add_special_tokens:
                                       SimpleNamespace(ids=[len(text)]))
        compiled_calls = []
        with tempfile.TemporaryDirectory() as directory:
            _, rev = tokenizer.HF_TOKENIZERS["qwen3"]
            asset = Path(directory) / "qwen3" / rev / "tokenizer.json"
            asset.parent.mkdir(parents=True)
            asset.write_text("{}", encoding="utf-8")
            backend = SimpleNamespace(Tokenizer=SimpleNamespace(from_file=lambda _: Editable()))
            with patch.object(tokenizer, "CACHE", Path(directory)), patch.dict(
                    sys.modules, {"tokenizers": backend}):
                encode = exact_wire_encoder("qwen3")
                self.assertEqual(encode("が"), (1,))
                self.assertEqual(encode("か\u3099"), (2,))
                self.assertEqual(compiled_calls, ["compile"])

    def test_source_limit(self):
        item = '"日本語😀",'.encode()
        prefix = b'[' + item * ((MAX_JSON_BYTES - 4) // len(item)) + b'0]'
        for delta in (-1, 0, 1):
            raw = prefix.ljust(MAX_JSON_BYTES + delta)
            report, packet = pack_json(raw)
            if delta > 0:
                self.assertEqual(report["status"], "over_limit")
                self.assertIsNone(packet)
            else:
                self.assertEqual(unpack_json(packet), raw)

    def test_persist_corrupt_delete(self):
        before, wire = request_pair()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "request"
            path.write_bytes(wire.encode())
            saved = path.read_bytes().decode()
            self.assertEqual(saved, wire)
            self.assertEqual(restore(saved).encode(), before.encode())
            envelope = json.loads(saved)
            packet = json.loads(envelope["packet"])
            packet["sha256"] = "0" * 64
            envelope["packet"] = packet_json(packet)
            bad = packet_json(envelope)
            report = compression_xray([before] * 3, [saved, bad, saved], restore=restore)
            self.assertEqual(report["integrity_wave"], [0, 1, 0])
            self.assertEqual(report["sections"][0]["after"]["utf8_bytes"], len(wire.encode()))
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                path.read_bytes()

    @unittest.skipUnless(os.getenv("TALK_WIRE_TOKENIZER"), "opt-in real tokenizer")
    def test_real_counter(self):
        name = os.environ["TALK_WIRE_TOKENIZER"]
        before, wire = request_pair()
        count, error = load_counter(name, exact_wire=True)
        self.assertIsNone(error)
        report = compression_xray([before], [wire], restore=restore, tokenizer=name)
        self.assertTrue(report["complete_restoration"])
        section, = report["sections"]
        uncached = exact_wire_encoder(name)
        cached = exact_wire_encoder(name, cache=True)
        for side, text in (("before", before), ("after", wire)):
            ids = uncached(text)
            self.assertEqual(ids, cached(text))
            self.assertEqual(ids, cached(text))
            self.assertEqual(section[side]["tokens"], len(ids))
            self.assertEqual(len(ids), count(text))
            section[side]["token_ids_sha256"] = hashlib.sha256(json.dumps(ids).encode()).hexdigest()
        self.assertEqual(cached.cache_info().hits, 2)
        report["token_cache"] = cached.cache_info()._asdict()
        report["chat_template_included"] = False
        print(json.dumps(report, ensure_ascii=False))


def wire_evidence(name, reference):
    """Compare real ID sequences and warmed exact-request cache costs.

    The cache holds the two complete request strings. Timings exclude loading
    the model assets, and do not represent generation latency or energy.
    """
    from time import perf_counter_ns, process_time_ns
    from talklib.tokenizer import tokenizer_provenance

    before, wire = request_pair()
    exact = exact_wire_encoder(name)
    cached = exact_wire_encoder(name, cache=True)
    evidence = {"source": tokenizer_provenance(name), "chat_template": False}
    for side, value in (("before", before), ("after", wire), ("mixed", "が か\u3099 👩‍💻\r\n")):
        expected = tuple(reference(value))
        assert exact(value) == cached(value) == cached(value) == expected
        evidence[side] = {"tokens": len(expected), "utf8_bytes": len(value.encode()),
                          "ids_sha256": hashlib.sha256(json.dumps(expected).encode()).hexdigest()}
    assert cached.cache_info().hits == 3
    assert cached.cache_info().currsize == 2
    evidence["cache"] = cached.cache_info()._asdict()

    # Two fixed requests fit in the bounded cache; no new tokenizer load.
    inputs = (before, wire)
    expected = tuple(exact(value) for value in inputs)
    cached.cache_clear()
    for value in inputs:
        cached(value)
    samples = {"uncached": [], "warm_cache": []}
    for trial in range(3):
        order = (("uncached", exact), ("warm_cache", cached))
        if trial % 2:
            order = order[::-1]
        for label, encode in order:
            wall, cpu = perf_counter_ns(), process_time_ns()
            for _ in range(32):
                assert tuple(encode(value) for value in inputs) == expected
            samples[label].append({"wall_ns": perf_counter_ns() - wall,
                                   "cpu_ns": process_time_ns() - cpu})
    assert cached.cache_info().hits == 3 * 32 * 2
    assert cached.cache_info().misses == 2
    evidence["timing"] = {"calls_per_sample": 64, "samples": samples,
                          "cache_after": cached.cache_info()._asdict(),
                          "energy_joules": None}
    assert restore(wire).encode() == before.encode()
    return evidence


def test_real_tiktoken_ids(record_property):
    if not importlib.util.find_spec("tiktoken"):
        import pytest
        pytest.skip("optional tiktoken")
    import tiktoken
    for name in ("o200k_base", "cl100k_base"):
        reference = tiktoken.get_encoding(name)
        evidence = wire_evidence(name, reference.encode_ordinary)
        record_property(name, json.dumps(evidence, sort_keys=True))


def qwen3_baseline():
    path = Path(__file__).resolve().parents[1] / "docs/evidence/qwen3-wire-20261217.jsonl"
    with path.open(encoding="utf-8") as stream:
        return json.loads(next(stream))["measurements"]


def test_real_qwen3_ids(record_property):
    if not importlib.util.find_spec("tokenizers"):
        import pytest
        pytest.skip("optional tokenizers")
    from tokenizers import Tokenizer
    from talklib.tokenizer import CACHE, HF_TOKENIZERS

    name = "qwen3"
    counter, error = load_counter(name, exact_wire=True)
    if counter is None:
        import pytest
        record_property("qwen3_unavailable", error)
        pytest.skip(error)
    _, revision = HF_TOKENIZERS[name]
    path = CACHE / name / revision / "tokenizer.json"
    reference = Tokenizer.from_file(str(path))
    if hasattr(reference, "compile"):
        reference = reference.compile()
    evidence = wire_evidence(name, lambda text: reference.encode(text, add_special_tokens=False).ids)
    evidence["source"]["tokenizer_json_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    baseline = qwen3_baseline()["qwen3"]
    assert evidence["source"]["revision"] == baseline["source"]["revision"]
    assert evidence["source"]["tokenizer_json_sha256"] == baseline["source"]["tokenizer_json_sha256"]
    for side in ("before", "after", "mixed"):
        assert evidence[side] == baseline[side]
    before, wire = request_pair()
    assert evidence["before"]["tokens"] == counter(before)
    assert evidence["after"]["tokens"] == counter(wire)
    record_property(name, json.dumps(evidence, sort_keys=True))



def test_real_qwen3_chat_template(record_property):
    """Opt-in cross-runtime comparison with MAKIMONO's delivered ESM.

    This test never downloads model weights or installs a second runtime.
    The caller supplies the ESM and official pinned tokenizer_config.json.
    """
    esm = os.getenv("TALK_WIRE_TRANSFORMERS_ESM")
    config = os.getenv("TALK_WIRE_HF_CONFIG")
    if not esm or not config:
        import pytest
        pytest.skip("requires verified MAKIMONO ESM and pinned Qwen3 config")
    import subprocess
    from talklib.tokenizer import CACHE, HF_TOKENIZERS, tokenizer_provenance

    name = "qwen3"
    exact = exact_wire_encoder(name)
    _, revision = HF_TOKENIZERS[name]
    asset = CACHE / name / revision / "tokenizer.json"
    config = Path(config).resolve(strict=True)
    esm = Path(esm).resolve(strict=True)
    config_sha = hashlib.sha256(config.read_bytes()).hexdigest()
    assert config_sha == "d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101"
    script = """
import fs from 'node:fs';
const { PreTrainedTokenizer, env } = await import(process.argv[1]);
const read = path => JSON.parse(fs.readFileSync(path, 'utf8'));
const tokenizer = new PreTrainedTokenizer(read(process.argv[2]), read(process.argv[3]));
const results = read(0).map(content => {
    const messages = [{role: 'user', content}];
    const options = {add_generation_prompt: true, enable_thinking: false};
    const text = tokenizer.apply_chat_template(messages, {...options, tokenize: false});
    const ids = tokenizer.apply_chat_template(messages, {...options, tokenize: true,
        return_tensor: false, return_dict: false});
    return {text, ids};
});
console.log(JSON.stringify({version: env.version, results}));
"""
    before, wire = request_pair()
    result = subprocess.run(["node", "--input-type=module", "-e", script, esm.as_uri(),
                             str(asset), str(config)], input=json.dumps([before, wire]),
                            capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    reply = json.loads(result.stdout)
    evidence = {"source": tokenizer_provenance(name), "transformers_js": reply["version"],
                "esm_sha256": hashlib.sha256(esm.read_bytes()).hexdigest(),
                "tokenizer_config_sha256": config_sha,
                "tokenizer_json_sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
                "options": {"add_generation_prompt": True, "enable_thinking": False}}
    for side, original, row in zip(("before", "after"), (before, wire), reply["results"], strict=True):
        assert original in row["text"]
        ids = exact(row["text"])
        assert list(ids) == row["ids"]
        evidence[side] = {"tokens": len(ids), "utf8_bytes": len(row["text"].encode()),
                          "ids_sha256": hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
                          "wire_sha256": hashlib.sha256(row["text"].encode()).hexdigest()}
    assert restore(wire).encode() == before.encode()
    baseline = qwen3_baseline()["qwen3_chat_template"]
    for side in ("before", "after"):
        assert evidence[side] == baseline[side]
    record_property("qwen3_chat_template", json.dumps(evidence, sort_keys=True))
