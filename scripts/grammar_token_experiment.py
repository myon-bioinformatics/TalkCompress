"""Cost experiment for #239/#240: reusable reversible grammar, actual tokenizer only.

Uses the canonical CCCC/SSIS loaders, temporary_grammar and RulePeerCodec's
session accounting on fixed synthetic data. Optional tokenizer assets are cached.

    python scripts/grammar_token_experiment.py --cccc-root ../CaChereCyCle \
        --ssis-root ../SciSeqInfSuites --tokenizer o200k_base \
        --repeats 64 --output grammar-token-report.json
"""
from __future__ import annotations

import argparse
from functools import lru_cache, partial
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from RulePeerCodec.session_cost import measure_transformed_session, utf8_bytes
from scripts.compare_spell_alphabets import _load_codec, _load_packer, samples, compare_bytes
from scripts.temporary_grammar import MAX_INTERMEDIATE, MAX_SOURCE, encode, decode
from scripts.tokenizer_compat import HF_TOKENIZERS, TIKTOKEN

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
    """Reuse #239's fixed samples; add a deterministic RNA counterpart."""
    original = samples()
    return {
        "dna": original["dna-acgt"],
        "rna": original["dna-acgt"].replace(b"T", b"U"),
        "protein": original["protein-20-aa"],
        "json": original["world-json"],
    }


def load_counter(name: str):
    """Load only the selected real tokenizer; the compatibility module owns its pin.

    No heuristic fallback: unavailable tokenizers produce null measurements.
    """
    if name == "none":
        return None, "tokenizer not requested"
    try:
        from scripts.tokenizer_compat import _hf, _tik
        counter = _hf(name) if name in HF_TOKENIZERS else _tik(name)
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


def experiment(*, codec, packer=None, tokenizer=None, tokenizer_name="none", repeats=64,
               input_json=None, grammar_json=None):
    if type(repeats) is not int or not 1 <= repeats <= 4096:
        raise ValueError("repeats must be 1..4096")
    inputs = cases()
    if input_json is not None:
        raw = input_json.encode("utf-8")
        if len(raw) > MAX_SOURCE:
            raise ValueError(f"JSON input exceeds {MAX_SOURCE} UTF-8 bytes")
        json.loads(input_json)
        inputs = {"json": raw}
    if grammar_json is not None:
        if input_json is None:
            raise ValueError("--grammar-json requires --input-json")
        if len(grammar_json.encode("utf-8")) > MAX_INTERMEDIATE:
            raise ValueError("grammar too large")
        supplied_grammar = json.loads(grammar_json)
        if not isinstance(supplied_grammar, dict):
            raise ValueError("grammar must be a JSON object")
    report = []
    baselines = {}
    for kind, raw in inputs.items():
        baselines[kind] = [m for m in compare_bytes(raw, alphabet=ALPHABETS["hiragana"],
                                                   codec=codec, count=tokenizer)
                           if m["method"].startswith("base64url")]
        original = raw.decode("utf-8")
        if grammar_json is None:
            variants = ((charset, variant, grammar)
                        for charset, alphabet in ALPHABETS.items()
                        for variant, grammar in _grammars(original, kind, alphabet, packer=packer))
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
            report.append({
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
            })
    return {
        "schema": "talkcompress-grammar-token-experiment/1",
        "dataset": "inline-json" if input_json is not None else "synthetic-fixed",
        "repeats": repeats, "tokenizer": tokenizer_name if tokenizer is not None else None,
        "tokenizer_tokens": "measured" if tokenizer is not None else None,
        "token_policy": "tokenizer_compat: leading space for nonempty text; no chat template",
        "session_policy": "grammar JSON sent once; each message tokenized separately; no retries, framing or codec distribution",
        "baselines": baselines, "results": report,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cccc-root", type=Path, required=True)
    p.add_argument("--ssis-root", type=Path)
    p.add_argument("--tokenizer", choices=("none", *TIKTOKEN, *HF_TOKENIZERS), default="o200k_base")
    p.add_argument("--input-json", help="measure this literal JSON document, preserving whitespace")
    p.add_argument("--grammar-json", help="measure one literal grammar with --input-json")
    p.add_argument("--repeats", type=int, default=64)
    p.add_argument("--output", type=Path)
    args = p.parse_args(argv)
    try:
        _, codec = _load_codec(args.cccc_root)
        packer = _load_packer(args.ssis_root) if args.ssis_root else None
        counter, unavailable = load_counter(args.tokenizer)
        output = experiment(codec=codec, packer=packer, tokenizer=counter,
                            tokenizer_name=args.tokenizer, repeats=args.repeats,
                            input_json=args.input_json, grammar_json=args.grammar_json)
        output["requested_tokenizer"] = args.tokenizer
        output["tokenizer_unavailable_reason"] = unavailable
        if counter is not None:
            if args.tokenizer in HF_TOKENIZERS:
                repo, revision = HF_TOKENIZERS[args.tokenizer]
                output["tokenizer_source"] = {"tokenizers": version("tokenizers"),
                                              "repo": repo, "revision": revision}
            else:
                output["tokenizer_source"] = {"tiktoken": version("tiktoken")}
        payload = json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(payload)
        else:
            print(payload, end="")
    except (OSError, ValueError, TypeError, UnicodeError) as exc:
        p.exit(2, f"{p.prog}: error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
