"""📜 Spells measured: CCCC's spell against base64url and DEFLATE (``compare``), reversible grammars of allowlisted steps
(``grammar``) and their real tokens and sharing cost over a session (``experiment``).

CCCC's spell/unspell and SSIS's SQS1 packer are loaded from explicit checkouts: no clone, vendoring or copy.
The optional JSON lexeme dictionary belongs to RulePeerCodec. No token estimates (a real tokenizer only when asked).

    python -S scripts/compare_spell_alphabets.py compare --cccc-root ../CaChereCyCle [--kinds 4096 | --alphabet …]
    python -S scripts/compare_spell_alphabets.py grammar --mode encode --grammar g.json --input in --output out [--cccc-root …]
    python scripts/compare_spell_alphabets.py experiment --cccc-root ../CaChereCyCle --ssis-root ../SciSeqInfSuites \\
        --tokenizer o200k_base --repeats 64 --output grammar-token-report.json
"""
from __future__ import annotations

import argparse
import base64
from functools import lru_cache, partial
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import random
import sys
import unicodedata
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAX_BYTES = 8192
MAX_INTERMEDIATE = 65536
_OPS = {"deflate": {"op"}, "ssis.pack": {"op", "kind"},
        "cccc.spell": {"op", "alphabet"}, "text.map": {"op", "source", "target"},
        "json.lexicon": {"op", "entries"}}


# ── 📏 compare: one input, several lossless forms ──────────────────────────────────────────────────

def samples():
    """Small deterministic *synthetic* inputs, not real biological datasets."""
    rng = random.Random(42)
    return {
        "dna-acgt": b"ACGT" * 256,
        "protein-20-aa": b"ACDEFGHIKLMNPQRSTVWY" * 50,
        "world-json": json.dumps({"schema": "demo/1", "bag": ["🍠"] * 50,
                                  "hp": 88, "world": "東京"},
                                 ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        "entropy-bytes": bytes(rng.randrange(256) for _ in range(1024)),
    }


def _metric(name, text, *, compressed, source_length, payload_length, payload, count=None):
    return {
        "method": name, "display_codepoints": len(text),
        "utf8_bytes": len(text.encode("utf-8")),
        "source_bytes": source_length, "encoded_payload_bytes": payload_length,
        "deflate": compressed, "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "tokenizer_tokens": count(text) if count is not None else None,
    }


def compare_bytes(raw, *, alphabet, codec, count=None):
    """Measure *lossless* representations; reject an incorrectly decoded value."""
    if type(raw) is not bytes or len(raw) > MAX_BYTES:
        raise ValueError("input must be <= 8192 bytes")
    encoder, decoder = codec.alphabet_encode, codec.alphabet_decode
    packed = zlib.compress(raw, 9)
    compressed = len(packed) < len(raw)
    prepared = packed if compressed else raw
    baseline = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    baseline_zip = base64.urlsafe_b64encode(prepared).decode("ascii").rstrip("=")
    direct = encoder(raw, alphabet)
    deflated = encoder(prepared, alphabet)

    def base64_recover(text):
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))

    for name, result in (("base64url", base64_recover(baseline)),
                         ("base64url-deflate", zlib.decompress(base64_recover(baseline_zip)) if compressed else base64_recover(baseline_zip)),
                         ("cccc-spell", decoder(direct, alphabet)),
                         ("cccc-spell-deflate", zlib.decompress(decoder(deflated, alphabet)) if compressed else decoder(deflated, alphabet))):
        if result != raw:
            raise ValueError(name + " failed lossless round trip")

    return [
        _metric("base64url", baseline, compressed=False, source_length=len(raw), payload_length=len(raw), payload=raw, count=count),
        _metric("base64url-deflate", baseline_zip, compressed=compressed, source_length=len(raw), payload_length=len(prepared), payload=prepared, count=count),
        _metric("cccc-spell", direct, compressed=False, source_length=len(raw), payload_length=len(raw), payload=raw, count=count),
        _metric("cccc-spell-deflate", deflated, compressed=compressed, source_length=len(raw), payload_length=len(prepared), payload=prepared, count=count),
    ]


def compare_sequence(raw, *, kind, alphabet, codec, packer, count=None):
    """Compare SSIS domain packing before text encoding, using exact roundtrips."""
    if type(raw) is not bytes:
        raise TypeError("sequence input must be ASCII bytes")
    sequence = raw.decode("ascii")
    packed = packer.pack_sequence(sequence, kind)
    restored_kind, restored = packer.unpack_sequence(packed, expected_kind=kind)
    if restored_kind != kind or restored.encode("ascii") != raw:
        raise ValueError("SSIS bitpacking failed exact round trip")
    text = codec.alphabet_encode(packed, alphabet)
    returned = codec.alphabet_decode(text, alphabet)
    if returned != packed:
        raise ValueError("SQS1/CCCC spell byte round trip failed")
    b64 = base64.urlsafe_b64encode(packed).decode("ascii").rstrip("=")
    if base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)) != packed:
        raise ValueError("SQS1/Base64 round trip failed")
    return [
        _metric("sqs1-base64url", b64, compressed=False, source_length=len(raw),
                payload_length=len(packed), payload=packed, count=count),
        _metric("sqs1-cccc-spell", text, compressed=False, source_length=len(raw),
                payload_length=len(packed), payload=packed, count=count),
    ]


def _load_packer(root):
    path = Path(root).resolve(strict=True) / "seqlib" / "sequence_bitpack.py"
    if not path.is_file():
        raise ValueError("--ssis-root must contain seqlib/sequence_bitpack.py")
    spec = importlib.util.spec_from_file_location("compare_ssis_sequence", path)
    if spec is None or spec.loader is None:
        raise ValueError("cannot load SSIS sequence packer")
    packer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(packer)
    return packer


def _load_codec(root):
    """Bind CCCC's one canonical spell/unspell implementation by explicit path."""
    path = Path(root).resolve(strict=True) / "cacherecycle.py"
    if not path.is_file():
        raise ValueError("--cccc-root must contain cacherecycle.py")
    spec = importlib.util.spec_from_file_location("compare_cccc_spell", path)
    if spec is None or spec.loader is None:
        raise ValueError("cannot load CCCC spell implementation")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, SimpleNamespace(
        alphabet_encode=lambda data, alphabet: module.spell(data, alphabet, wrap=False),
        alphabet_decode=lambda text, alphabet: module.unspell(text, alphabet),
    )


# ── 🧩 grammar: allowlisted reversible steps ───────────────────────────────────────────────────────

def _maps(step):
    source, target = step["source"], step["target"]
    if not (isinstance(source, str) and isinstance(target, str)
            and 2 <= len(source) == len(target) <= 8192
            and len(set(source)) == len(source)
            and len(set(target)) == len(target)):
        raise ValueError("text.map needs equal-length distinct alphabets")
    for c in source + target:
        if (c.isspace() or unicodedata.category(c)[0] in "CM"
                or unicodedata.normalize("NFC", c) != c):
            raise ValueError("text.map requires stable single-codepoint characters")
    return source, target


def validate(grammar, *, codec=None, packer=None):
    """No arbitrary Python/regex execution; every operation has an inverse."""
    if (type(grammar) is not dict
            or set(grammar) not in ({"version", "steps"}, {"version", "steps", "verify"})):
        raise ValueError("grammar must contain version, steps and optional verify")
    if type(grammar["version"]) is not int or grammar["version"] != 1:
        raise ValueError("unsupported grammar version")
    if grammar.get("verify", "roundtrip") != "roundtrip":
        raise ValueError("only roundtrip verification is permitted")
    steps = grammar["steps"]
    if type(steps) is not list or not 1 <= len(steps) <= 8:
        raise ValueError("grammar needs 1..8 steps")
    data_type = "bytes"
    for step in steps:
        if (type(step) is not dict or type(step.get("op")) is not str
                or set(step) != _OPS.get(step["op"])):
            raise ValueError("unknown operation or unexpected parameters")
        if data_type != "bytes":
            raise ValueError("text-producing operation must be the final step")
        op = step["op"]
        if op == "ssis.pack":
            if type(step["kind"]) is not str or step["kind"] not in ("dna", "rna", "protein") or packer is None:
                raise ValueError("ssis.pack needs a kind and explicit SSIS")
        elif op == "cccc.spell":
            alphabet = step["alphabet"]
            if codec is None or type(alphabet) not in (int, str):
                raise ValueError("cccc.spell needs CCCC and an alphabet")
            if type(alphabet) is int and alphabet not in (64, 128, 4096):
                raise ValueError("kinds must be 64, 128 or 4096")
            codec.alphabet_encode(b"", alphabet)  # CCCC validates its own alphabet
            data_type = "text"
        elif op == "text.map":
            _maps(step)
            data_type = "text"
        elif op == "json.lexicon":
            from RulePeerCodec.json_lexicon import validate_entries
            if len(steps) != 1:
                raise ValueError("json.lexicon must be the sole step")
            validate_entries(step["entries"], max_bytes=MAX_BYTES)
            data_type = "text"
    if data_type != "text":
        raise ValueError("the last step must produce text")
    return steps


def _limit(value):
    if type(value) in (str, bytes) and len(value) <= MAX_INTERMEDIATE:
        return value
    raise ValueError("intermediate payload exceeds limit or has wrong type")


def _inflate(data):
    obj = zlib.decompressobj()
    value = obj.decompress(data, MAX_INTERMEDIATE + 1)
    if (len(value) > MAX_INTERMEDIATE or not obj.eof
            or obj.unconsumed_tail or obj.unused_data):
        raise ValueError("truncated, oversized or trailing compressed data")
    return value


def _apply(value, step, *, inverse, codec, packer):
    op = step["op"]
    if op == "deflate":
        return _inflate(value) if inverse else zlib.compress(value, 9)
    if op == "ssis.pack":
        if inverse:
            kind, seq = packer.unpack_sequence(value, expected_kind=step["kind"])
            if kind != step["kind"]:
                raise ValueError("SSIS kind mismatch")
            return seq.encode("ascii")
        return packer.pack_sequence(value.decode("ascii"), step["kind"])
    if op == "cccc.spell":
        return (codec.alphabet_decode(value, step["alphabet"]) if inverse
                else codec.alphabet_encode(value, step["alphabet"]))
    if op == "json.lexicon":
        from RulePeerCodec.json_lexicon import decode_lexemes, encode_lexemes
        operation = decode_lexemes if inverse else encode_lexemes
        return operation(value, step["entries"], max_bytes=MAX_BYTES)
    source, target = _maps(step)
    if inverse:
        if set(value) - set(target):
            raise ValueError("text.map output has an unexpected character")
        return value.translate(str.maketrans(target, source)).encode("utf-8")
    plain = value.decode("utf-8")
    if set(plain) - set(source):
        raise ValueError("text.map input has an unexpected character")
    return plain.translate(str.maketrans(source, target))


def _reverse(value, steps, *, codec, packer):
    for step in reversed(steps):
        value = _limit(_apply(value, step, inverse=True, codec=codec, packer=packer))
    if type(value) is not bytes or len(value) > MAX_BYTES:
        raise ValueError("decoded source exceeds byte limit")
    return value


def _forward(value, steps, *, codec, packer):
    for step in steps:
        value = _limit(_apply(value, step, inverse=False, codec=codec, packer=packer))
    return value


def encode(data, grammar, *, codec=None, packer=None):
    steps = validate(grammar, codec=codec, packer=packer)
    if type(data) is not bytes or len(data) > MAX_BYTES:
        raise ValueError("source must be bytes of at most 8192 bytes")
    value = _forward(data, steps, codec=codec, packer=packer)
    if _reverse(value, steps, codec=codec, packer=packer) != data:
        raise ValueError("not lossless: roundtrip differs")
    return value


def decode(text, grammar, *, codec=None, packer=None):
    steps = validate(grammar, codec=codec, packer=packer)
    if type(text) is not str or len(text) > MAX_INTERMEDIATE:
        raise ValueError("text exceeds limit")
    raw = _reverse(text, steps, codec=codec, packer=packer)
    if _forward(raw, steps, codec=codec, packer=packer) != text:
        raise ValueError("not canonical: re-encoding differs")
    return raw


# ── 🧪 experiment: real tokens and the grammar's sharing cost ──────────────────────────────────────

# Each alphabet contains exactly 64 distinct, NFC-stable Unicode codepoints.
# Emoji are single-codepoint (no variation selectors or ZWJ clusters).
ALPHABETS = {
    "hiragana": "".join(chr(c) for c in range(0x3041, 0x3081)),
    "katakana": "".join(chr(c) for c in range(0x30A1, 0x30E1)),
    "kanji": "".join(chr(c) for c in range(0x4E00, 0x4E40)),
    "emoji": "".join(chr(c) for c in range(0x1F600, 0x1F640)),
}
ALPHABETS["mixed"] = "".join(symbol for group in zip(*(s[:16] for s in ALPHABETS.values()))
                             for symbol in group)


def cases() -> dict[str, bytes]:
    """The fixed samples, with a deterministic RNA counterpart."""
    original = samples()
    return {
        "dna": original["dna-acgt"],
        "rna": original["dna-acgt"].replace(b"T", b"U"),
        "protein": original["protein-20-aa"],
        "json": original["world-json"],
    }


def load_counter(name: str, *, exact_wire: bool = False):
    """Load only the selected real tokenizer; the compatibility module owns its pin.

    No heuristic fallback: unavailable tokenizers produce null measurements.
    """
    if name == "none":
        return None, "tokenizer not requested"
    try:
        from scripts.tokenizer_compat import HF_TOKENIZERS, _hf, _tik
        loader = _hf if name in HF_TOKENIZERS else _tik
        counter = loader(name, leading_space=False) if exact_wire else loader(name)
        counter("warmup")  # detect broken/missing tokenizer before reporting success
    except Exception as exc:  # optional backend initialization, including native tokenizer errors
        return None, f"{type(exc).__name__}: {exc}"
    cache: dict[str, int] = {"": 0}

    def measured(value: str) -> int:
        if value not in cache:
            measured_value = counter(value)
            if type(measured_value) is not int or measured_value < 0:
                raise ValueError("tokenizer returned invalid token count")
            cache[value] = measured_value
        return cache[value]

    if exact_wire:
        # Avoid retaining all large framed prompts.
        @lru_cache(maxsize=2)
        def measured_wire(value: str) -> int:
            result = counter(value)
            if type(result) is not int or result < 0:
                raise ValueError("tokenizer returned invalid token count")
            return result

        return measured_wire, None
    return measured, None


def _map_grammar(original: str, alphabet: str):
    source = "".join(sorted(set(original)))
    if not (2 <= len(source) <= len(alphabet)):
        return None
    if any(c.isspace() or unicodedata.category(c)[0] in "CM"
           or unicodedata.normalize("NFC", c) != c for c in source):
        return None
    return {"version": 1, "steps": [{"op": "text.map", "source": source,
                                     "target": alphabet[:len(source)]}]}


def _grammars(original: str, kind: str, alphabet: str, *, packer):
    specs = [
        ("text.map", _map_grammar(original, alphabet)),
        ("cccc.spell", {"version": 1, "steps": [
            {"op": "cccc.spell", "alphabet": alphabet}]}),
        ("deflate+cccc.spell", {"version": 1, "steps": [
            {"op": "deflate"}, {"op": "cccc.spell", "alphabet": alphabet}]}),
    ]
    if packer is not None and kind in ("dna", "rna", "protein"):
        specs.extend([
            ("ssis.pack+cccc.spell", {"version": 1, "steps": [
                {"op": "ssis.pack", "kind": kind},
                {"op": "cccc.spell", "alphabet": alphabet}]}),
            ("ssis.pack+deflate+cccc.spell", {"version": 1, "steps": [
                {"op": "ssis.pack", "kind": kind}, {"op": "deflate"},
                {"op": "cccc.spell", "alphabet": alphabet}]}),
        ])
    return specs


def _message_codec(grammar, wire, codec, packer):
    # The receiver gets exactly the JSON counted as setup. Compute each actual
    # transformation once for the repeated fixture and reuse it across units.
    peer_grammar = json.loads(wire)

    @lru_cache(maxsize=1)
    def encode_message(text):
        return encode(text.encode("utf-8"), grammar, codec=codec, packer=packer)

    @lru_cache(maxsize=1)
    def decode_message(text):
        return decode(text, peer_grammar, codec=codec, packer=packer).decode("utf-8")

    return encode_message, decode_message


def _compact(session: dict) -> dict:
    return {k: v for k, v in session.items() if k != "turns"} | {"per_turn": session["turns"][0]}


def _break_even(setup: int, original: int, encoded: int, *, strict=True):
    saving = original - encoded
    if saving <= 0:
        return 1 if saving == setup == 0 and not strict else None
    return setup // saving + 1 if strict else max(1, (setup + saving - 1) // saving)



def _strict_json(text):
    """Reject ambiguous JSON and compare numbers without float rounding."""
    from decimal import Decimal

    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate JSON key")
            value[key] = item
        return value

    def invalid_constant(value):
        raise ValueError("nonstandard JSON constant: " + value)

    return json.loads(text, object_pairs_hook=unique, parse_float=Decimal,
                      parse_int=Decimal, parse_constant=invalid_constant)


def compact_json_baseline(original, *, count=None):
    """Semantic comparison only; minification is not a byte inverse."""
    from decimal import InvalidOperation

    try:
        value = _strict_json(original)
        compact = json.dumps(json.loads(original), ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False)
        raw, packed = original.encode("utf-8"), compact.encode("utf-8")
        equal = _strict_json(compact) == value
    except (ValueError, OverflowError, RecursionError, InvalidOperation) as exc:
        return {"status": "not_applicable", "reason": str(exc)}
    return {
        "status": "measured",
        "original_utf8_bytes": len(raw), "utf8_bytes": len(packed),
        "original_tokenizer_tokens": count(original) if count is not None else None,
        "tokenizer_tokens": count(compact) if count is not None else None,
        "json_value_equal": equal, "original_bytes_equal": raw == packed,
        "eligible_for_lossless_selection": False,
    }


def _select_session(rows, key):
    """Only strictly cheaper verified grammars qualify; ties stay raw."""
    measured = [(row, row[key]) for row in rows if row.get(key) is not None]
    if not measured:
        return {"status": "unavailable", "method": "raw", "charset": None,
                "original_total": None, "selected_total": None, "net_saved": None}
    original = measured[0][1]["original_total"]
    if any(cost["original_total"] != original for _, cost in measured):
        raise ValueError("candidate baseline mismatch")
    eligible = [(row, cost) for row, cost in measured
                if cost["exact_roundtrip"] and cost["compressed_total"] < original]
    if not eligible:
        return {"status": "measured", "method": "raw", "charset": None,
                "original_total": original, "selected_total": original, "net_saved": 0}
    row, cost = min(eligible, key=lambda item: (item[1]["compressed_total"],
                                               item[0]["method"], item[0]["charset"]))
    return {"status": "measured", "method": row["method"], "charset": row["charset"],
            "grammar_sha256": row["grammar_sha256"],
            "original_total": original, "selected_total": cost["compressed_total"],
            "net_saved": original - cost["compressed_total"]}


def experiment(*, codec, packer=None, tokenizer=None, tokenizer_name="none", repeats=64,
               input_json=None, grammar_json=None, input_text=None,
               framed=False, wire_tokenizer=None, structured=False):
    from RulePeerCodec.session_cost import (measure_framed_session,
                                            measure_transformed_session, utf8_bytes)
    if type(repeats) is not int or not 1 <= repeats <= 4096:
        raise ValueError("repeats must be 1..4096")
    inputs = cases()
    if input_text is not None and input_json is not None:
        raise ValueError("input_text and input_json are mutually exclusive")
    if input_text is not None:
        raw = input_text.encode("utf-8")
        if len(raw) > MAX_BYTES:
            raise ValueError(f"text input exceeds {MAX_BYTES} UTF-8 bytes")
        inputs = {"text": raw}
    if input_json is not None:
        raw = input_json.encode("utf-8")
        if len(raw) > MAX_BYTES:
            raise ValueError(f"JSON input exceeds {MAX_BYTES} UTF-8 bytes")
        json.loads(input_json)
        inputs = {"json": raw}
    if structured and (input_text is not None or grammar_json is not None):
        raise ValueError("--structured needs JSON and automatic grammar candidates")
    if grammar_json is not None:
        if input_json is None and input_text is None:
            raise ValueError("--grammar-json requires --input-json or --input-text")
        if len(grammar_json.encode("utf-8")) > MAX_INTERMEDIATE:
            raise ValueError("grammar too large")
        supplied_grammar = json.loads(grammar_json)
        if not isinstance(supplied_grammar, dict):
            raise ValueError("grammar must be a JSON object")
    report = []
    baselines = {}
    json_baselines = {}
    for kind, raw in inputs.items():
        baselines[kind] = [m for m in compare_bytes(raw, alphabet=ALPHABETS["hiragana"],
                                                   codec=codec, count=tokenizer)
                           if m["method"].startswith("base64url")]
        original = raw.decode("utf-8")
        if kind == "json":
            json_baselines[kind] = compact_json_baseline(original, count=tokenizer)
        if grammar_json is None:
            variants = [(charset, variant, grammar)
                        for charset, alphabet in ALPHABETS.items()
                        for variant, grammar in _grammars(original, kind, alphabet, packer=packer)]
            if structured and kind == "json":
                from RulePeerCodec.json_lexicon import candidates
                variants.extend(("json-lexeme", name, {
                    "version": 1, "steps": [{"op": "json.lexicon", "entries": entries}],
                }) for name, entries in candidates(raw, max_bytes=MAX_BYTES))
        else:
            variants = [("custom", "supplied-grammar", supplied_grammar)]
        for charset, variant, grammar in variants:
            if grammar is None:
                report.append({"kind": kind, "charset": charset, "method": variant,
                               "status": "not_applicable", "reason": "unsupported source characters"})
                continue
            wire = grammar_json if grammar_json is not None else json.dumps(grammar, ensure_ascii=False, separators=(",", ":"))
            send, receive = _message_codec(grammar, wire, codec, packer)
            transformed = send(original)
            if receive(transformed).encode("utf-8") != raw:
                raise ValueError("lossless verification failed")
            messages = [original] * repeats
            session = partial(measure_transformed_session, messages, setup_wire=wire,
                              encode=send, decode=receive)
            bytes_session = session(count=utf8_bytes, unit="utf8_bytes")
            token_session = session(count=tokenizer, unit="tokens") if tokenizer is not None else None
            row = {
                "kind": kind, "charset": charset, "method": variant,
                "status": "measured", "original_sha256": hashlib.sha256(raw).hexdigest(),
                "grammar_sha256": hashlib.sha256(wire.encode("utf-8")).hexdigest(),
                "original_codepoints": len(original), "original_utf8_bytes": len(raw),
                "display_codepoints": len(transformed),
                "utf8_bytes": utf8_bytes(transformed),
                "tokenizer_tokens": tokenizer(transformed) if tokenizer is not None else None,
                "original_tokenizer_tokens": tokenizer(original) if tokenizer is not None else None,
                "grammar_share_codepoints": len(wire),
                "grammar_share_utf8_bytes": utf8_bytes(wire),
                "grammar_share_tokens": tokenizer(wire) if tokenizer is not None else None,
                "exact_roundtrip": True,
                "session_utf8": _compact(bytes_session),
                "session_utf8_full_resend": _compact(session(
                    count=utf8_bytes, unit="utf8_bytes", recovery_messages=messages)),
                "session_tokens": _compact(token_session) if token_session else None,
                "session_tokens_full_resend": (_compact(session(
                    count=tokenizer, unit="tokens", recovery_messages=messages)) if tokenizer is not None else None),
                "cost_recovered_utf8": _break_even(utf8_bytes(wire), len(raw),
                                                    utf8_bytes(transformed), strict=False),
                "cost_recovered_tokens": (_break_even(token_session["setup"], tokenizer(original),
                                                      tokenizer(transformed), strict=False)
                                          if token_session else None),
                "break_even_utf8": _break_even(bytes_session["setup"],
                                                bytes_session["turns"][0]["original"],
                                                bytes_session["turns"][0]["encoded"]),
                "break_even_tokens": (_break_even(token_session["setup"],
                                                   token_session["turns"][0]["original"],
                                                   token_session["turns"][0]["encoded"])

                                      if token_session else None),
            }
            if framed:
                frame = partial(measure_framed_session, messages, setup_wire=wire,
                                encode=send, decode=receive)
                row["framed_utf8"] = frame()
                row["framed_tokens"] = (frame(count=wire_tokenizer, unit="tokens")
                                        if wire_tokenizer is not None else None)
                if not row["framed_utf8"]["exact_roundtrip"]:
                    raise ValueError("framed lossless verification failed")
            report.append(row)
    selections = {}
    for kind in inputs:
        rows = [row for row in report if row["kind"] == kind]
        selections[kind] = {
            "separate_utf8": _select_session(rows, "session_utf8"),
            "separate_tokens": _select_session(rows, "session_tokens"),
        }
        if framed:
            selections[kind].update({
                "framed_utf8": _select_session(rows, "framed_utf8"),
                "framed_tokens": _select_session(rows, "framed_tokens"),
            })
    return {
        "schema": "talkcompress-grammar-token-experiment/1",
        "dataset": ("inline-json" if input_json is not None else
                    "inline-text" if input_text is not None else "synthetic-fixed"),
        "repeats": repeats, "tokenizer": tokenizer_name if tokenizer is not None else None,
        "tokenizer_tokens": "measured" if tokenizer is not None else None,
        "token_policy": "tokenizer_compat: leading space for nonempty text; no chat template",
        "session_policy": "grammar JSON sent once; each message tokenized separately; no retries, framing or codec distribution",
        "baselines": baselines, "results": report,
        "compact_json_baselines": json_baselines,
        "selections": selections,
        "selection_policy": "strictly cheaper verified grammar vs raw; base64 and JSON minification are reference-only",
        "framed_policy": ("one compact JSON object; grammar string once; no added leading space or chat template"
                          if framed else None),
        "llm_readability": "not_measured",
        "structured_candidates": structured,
    }


def _compare(args, parser):
    try:
        cccc, codec = _load_codec(args.cccc_root)
        count, token_error = None, None
        if args.tokenizer:
            try:
                from scripts.tokenizer_compat import _tik
                count = _tik(args.tokenizer)
                count("warmup")
            except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
                token_error = f"{type(exc).__name__}: {exc}"
                count = None
        alphabet = args.alphabet if args.alphabet is not None else cccc.spell_alphabet(args.kinds)
        # Let CCCC validate the exact same alphabet contract it uses in spell().
        cccc.spell(b"", alphabet, wrap=False)
        if args.kind and (args.ssis_root is None or args.input is None):
            raise ValueError("--kind requires --input and --ssis-root")
        packer = _load_packer(args.ssis_root) if args.ssis_root else None
        if args.input:
            with args.input.open("rb") as handle:
                raw = handle.read(MAX_BYTES+1)
            cases = {args.input.name: raw}
        else:
            cases = samples()
        reports = []
        sequence_kinds = {"dna-acgt": "dna", "protein-20-aa": "protein"}
        for name, raw in cases.items():
            metrics = compare_bytes(raw, alphabet=alphabet, codec=codec, count=count)
            if packer and (kind := (args.kind if args.input else sequence_kinds.get(name))):
                metrics.extend(compare_sequence(raw, kind=kind, alphabet=alphabet,
                                                codec=codec, packer=packer, count=count))
            reports.append({"name": name, "original_sha256": hashlib.sha256(raw).hexdigest(),
                            "original_bytes": len(raw), "methods": metrics})
        result = {
            "schema": "talkcompress-spell-comparison/1",
            "profile": "custom" if args.alphabet is not None else f"CCCC:{args.kinds}",
            "alphabet_sha256": hashlib.sha256(alphabet.encode("utf-8")).hexdigest(),
            "alphabet_codepoints": len(alphabet),
            "tokenizer_tokens": "per_method" if count is not None else None,
            "tokenizer_name": args.tokenizer if count is not None else None,
            "tokenizer_unavailable_reason": token_error,
            "tokenizer_note": "Requires a concrete tokenizer; no guessed token counts",
            "cases": reports,
            "limitations": "CCCC spells represent bytes with Unicode, not source compression; synthetic sequence inputs unless --input",
        }
        body = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(body)
        else:
            print(body, end="")
    except (ValueError, TypeError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        parser.exit(2, f"{parser.prog}: error: {exc}\n")
    return 0


def _grammar(args, parser):
    try:
        with args.grammar.open("rb") as handle:
            spec_bytes = handle.read(MAX_INTERMEDIATE + 1)
        if len(spec_bytes) > MAX_INTERMEDIATE:
            raise ValueError("grammar too large")
        grammar = json.loads(spec_bytes.decode("utf-8"))
        steps = grammar.get("steps", []) if isinstance(grammar, dict) else []
        ops = {s.get("op") for s in steps if isinstance(s, dict)} if type(steps) is list else set()
        if "cccc.spell" in ops and args.cccc_root is None:
            raise ValueError("cccc.spell needs --cccc-root")
        if "ssis.pack" in ops and args.ssis_root is None:
            raise ValueError("ssis.pack needs --ssis-root")
        codec = _load_codec(args.cccc_root)[1] if "cccc.spell" in ops else None
        packer = _load_packer(args.ssis_root) if "ssis.pack" in ops else None
        with args.input.open("rb") as f:
            incoming = f.read(MAX_INTERMEDIATE * 4 + 1)
        if len(incoming) > MAX_INTERMEDIATE * 4:
            raise ValueError("input too large")
        if args.mode == "encode":
            text = encode(incoming, grammar, codec=codec, packer=packer)
            output = incoming
            with args.output.open("xb") as handle:
                handle.write(text.encode("utf-8"))
        else:
            text = incoming.decode("utf-8")
            output = decode(text, grammar, codec=codec, packer=packer)
            with args.output.open("xb") as handle:
                handle.write(output)
        print(json.dumps({
            "schema": "talkcompress-temporary-grammar/1",
            "mode": args.mode, "roundtrip_verified": True,
            "grammar_sha256": hashlib.sha256(spec_bytes).hexdigest(),
            "original_sha256": hashlib.sha256(output).hexdigest(),
            "source_bytes": len(output), "display_codepoints": len(text),
            "utf8_bytes": len(text.encode("utf-8")),
        }, sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, zlib.error) as exc:
        parser.exit(2, f"{parser.prog}: error: {exc}\n")
    return 0


def _tokenizer_provenance(name):
    from importlib import metadata
    from scripts.tokenizer_compat import HF_TOKENIZERS

    if name in HF_TOKENIZERS:
        repo, revision = HF_TOKENIZERS[name]
        return {"tokenizers": metadata.version("tokenizers"), "repo": repo, "revision": revision}
    return {"tiktoken": metadata.version("tiktoken")}


def _experiment(args, parser):
    try:
        _, codec = _load_codec(args.cccc_root)
        packer = _load_packer(args.ssis_root) if args.ssis_root else None
        counter, unavailable = load_counter(args.tokenizer)
        wire_counter, wire_unavailable = (load_counter(args.tokenizer, exact_wire=True)
                                          if args.framed else (None, None))
        input_json = args.input_json
        if args.input_json_file is not None:
            with args.input_json_file.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError(f"JSON input exceeds {MAX_BYTES} UTF-8 bytes")
            input_json = raw.decode("utf-8")
        output = experiment(codec=codec, packer=packer, tokenizer=counter,
                            tokenizer_name=args.tokenizer, repeats=args.repeats,
                            input_json=input_json, grammar_json=args.grammar_json,
                            input_text=args.input_text, framed=args.framed,
                            wire_tokenizer=wire_counter, structured=args.structured)
        output["framed_tokenizer_unavailable_reason"] = wire_unavailable
        output["requested_tokenizer"] = args.tokenizer
        output["tokenizer_unavailable_reason"] = unavailable
        if counter is not None or wire_counter is not None:
            output["tokenizer_source"] = _tokenizer_provenance(args.tokenizer)
        payload = json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(payload)
        else:
            print(payload, end="")
    except (OSError, ValueError, TypeError, UnicodeError) as exc:
        parser.exit(2, f"{parser.prog}: error: {exc}\n")
    return 0


def _read_utf8(path, limit):
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("input exceeds byte limit")
    return raw.decode("utf-8")


def _snapshot(args, parser):
    from RulePeerCodec.snapshot_delta import (MAX_PACKET_BYTES, MAX_SNAPSHOT_BYTES,
                                               apply_update, make_update)
    from RulePeerCodec.session_cost import utf8_bytes

    try:
        base = _read_utf8(args.base, MAX_SNAPSHOT_BYTES) if args.base else None
        tokenizer_source = packet_tokens = selection_unit = None
        if args.mode == "encode":
            incoming = _read_utf8(args.input, MAX_SNAPSHOT_BYTES)
            counter = utf8_bytes
            if args.tokenizer != "none":
                counter, unavailable = load_counter(args.tokenizer, exact_wire=True)
                if counter is None:
                    raise ValueError("requested tokenizer unavailable: " + str(unavailable))
            wire = make_update(base, incoming, count=counter)
            restored = apply_update(base, wire)
            output = wire
            selection_unit = "utf8_bytes" if args.tokenizer == "none" else "tokens"
            if selection_unit == "tokens":
                tokenizer_source = _tokenizer_provenance(args.tokenizer)
                packet_tokens = counter(wire)
        else:
            if args.tokenizer != "none":
                raise ValueError("decoder does not use a tokenizer")
            wire = _read_utf8(args.input, MAX_PACKET_BYTES)
            restored = apply_update(base, wire)
            output = restored
        packet = json.loads(wire)
        # Validate all data before opening an exclusive output. No text-mode
        # newline conversion, no overwrite of the base, packet or target.
        with args.output.open("xb") as stream:
            stream.write(output.encode("utf-8"))
        print(json.dumps({
            "schema": "talkcompress-snapshot-result/1", "mode": args.mode,
            "kind": packet["kind"], "base_sha256": packet.get("base_sha256"),
            "sha256": packet["sha256"], "packet_utf8_bytes": utf8_bytes(wire),
            "restored_utf8_bytes": utf8_bytes(restored),
            "selection_unit": selection_unit,
            "tokenizer": args.tokenizer if tokenizer_source is not None else None,
            "tokenizer_source": tokenizer_source, "packet_tokenizer_tokens": packet_tokens,
            "roundtrip_verified": True,
        }, sort_keys=True))
    except (OSError, ValueError, TypeError, UnicodeError) as exc:
        parser.exit(2, f"{parser.prog}: error: {exc}\n")
    return 0


def _snapshot_session(args, parser):
    from RulePeerCodec.snapshot_delta import MAX_SNAPSHOT_BYTES
    from scripts.snapshot_session import MAX_SNAPSHOTS, evaluate, evaluate_matrix

    def read(paths):
        if len(paths) > MAX_SNAPSHOTS:
            raise ValueError("at most 16 input files")
        return [_read_utf8(path, MAX_SNAPSHOT_BYTES) for path in paths]

    try:
        snapshots = read(args.input)
        training = read(args.training_json) if args.training_json else None
        if args.tokenizer == "all":
            result = evaluate_matrix(snapshots, lexicon=args.json_lexicon, training=training)
        else:
            counter, unavailable = load_counter(args.tokenizer, exact_wire=True)
            result = evaluate(snapshots, tokenizer=counter, tokenizer_name=args.tokenizer,
                              lexicon=args.json_lexicon, training=training)
            result["requested_tokenizer"] = args.tokenizer
            result["tokenizer_unavailable_reason"] = unavailable
            if counter is not None:
                result["tokenizer_source"] = _tokenizer_provenance(args.tokenizer)
        payload = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(payload)
        else:
            print(payload, end="")
    except (OSError, ValueError, TypeError, UnicodeError) as exc:
        parser.exit(2, f"{parser.prog}: error: {exc}\n")
    return 0


def main(argv=None):
    """⌨️ compare · grammar · experiment · session · snapshot (see documentation)."""
    from scripts.tokenizer_compat import HF_TOKENIZERS, TIKTOKEN
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("compare", help="📏 one input as base64url, DEFLATE and CCCC spells (+ SSIS SQS1)")
    p.add_argument("--cccc-root", type=Path, required=True,
                   help="explicit CaChereCyCle checkout with canonical spell/unspell")
    choice = p.add_mutually_exclusive_group()
    choice.add_argument("--kinds", type=int, choices=(64, 128, 4096), default=4096)
    choice.add_argument("--alphabet", help="ordered plain characters, power-of-two size")
    p.add_argument("--ssis-root", type=Path, help="optional SSIS checkout for DNA/RNA/protein SQS1 packing")
    p.add_argument("--kind", choices=("dna", "rna", "protein"), help="kind of --input for optional SQS1 comparison")
    p.add_argument("--input", type=Path, help="optional local input file, otherwise deterministic synthetic cases")
    p.add_argument("--output", type=Path, help="exclusive JSON output, otherwise stdout")
    p.add_argument("--tokenizer", choices=("o200k_base", "cl100k_base"),
                   help="optional real tokenizer, not a heuristic; requires existing tiktoken")
    p.set_defaults(run=_compare)
    p = sub.add_parser("grammar", help="🧩 encode or decode with a transient reversible grammar (no registry)")
    p.add_argument("--grammar", required=True, type=Path)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--mode", required=True, choices=("encode", "decode"))
    p.add_argument("--cccc-root", type=Path)
    p.add_argument("--ssis-root", type=Path)
    p.set_defaults(run=_grammar)
    p = sub.add_parser("experiment", help="🧪 real tokens and grammar sharing cost over repeated messages")
    p.add_argument("--cccc-root", type=Path, required=True)
    p.add_argument("--ssis-root", type=Path)
    p.add_argument("--tokenizer", choices=("none", *TIKTOKEN, *HF_TOKENIZERS), default="o200k_base")
    inputs = p.add_mutually_exclusive_group()
    inputs.add_argument("--input-json", help="measure this literal JSON document, preserving whitespace")
    inputs.add_argument("--input-text", help="measure literal UTF-8 text, including mixed scripts")
    inputs.add_argument("--input-json-file", type=Path, help="read exact JSON UTF-8 bytes from a file")
    p.add_argument("--structured", action="store_true", help="also compare reversible JSON lexeme dictionaries")
    p.add_argument("--grammar-json", help="measure one literal grammar with a JSON or text input")
    p.add_argument("--framed", action="store_true", help="also count complete JSON session frames")
    p.add_argument("--repeats", type=int, default=64)
    p.add_argument("--output", type=Path)
    p.set_defaults(run=_experiment)
    p = sub.add_parser("snapshot", help="encode or decode a verified snapshot packet")
    p.add_argument("--mode", choices=("encode", "decode"), required=True)
    p.add_argument("--base", type=Path, help="previous snapshot; omit for a full packet")
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--tokenizer", choices=("none", *TIKTOKEN, *HF_TOKENIZERS), default="none",
                   help="encode only: choose by exact tokens instead of UTF-8 bytes")
    p.set_defaults(run=_snapshot)
    p = sub.add_parser("session", help="compare ordered UTF-8 snapshots and shared JSON dictionaries")
    p.add_argument("--input", action="append", type=Path, required=True,
                   help="snapshot file, repeat in chronological order (2..16)")
    p.add_argument("--json-lexicon", action="store_true", help="also evaluate a frozen JSON dictionary")
    p.add_argument("--training-json", action="append", type=Path,
                   help="explicit training JSON file; defaults to first input")
    p.add_argument("--tokenizer", choices=("none", "all", *TIKTOKEN, *HF_TOKENIZERS),
                   default="o200k_base", help="all: o200k_base, cl100k_base and pinned Qwen3")
    p.add_argument("--output", type=Path)
    p.set_defaults(run=_snapshot_session)
    args = parser.parse_args(argv)
    return args.run(args, sub.choices[args.command])


if __name__ == "__main__":
    raise SystemExit(main())
