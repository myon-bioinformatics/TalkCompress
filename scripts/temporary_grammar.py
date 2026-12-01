"""Transient, allowlisted reversible grammar; codecs remain in CCCC and SSIS."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import unicodedata
import zlib

if __package__:
    from .compare_spell_alphabets import _load_codec, _load_packer
else:
    from compare_spell_alphabets import _load_codec, _load_packer

MAX_SOURCE = 8192
MAX_INTERMEDIATE = 65536
_OPS = {"deflate": {"op"}, "ssis.pack": {"op", "kind"},
        "cccc.spell": {"op", "alphabet"}, "text.map": {"op", "source", "target"}}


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
    if data_type != "text":
        raise ValueError("the last step must be cccc.spell or text.map")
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
    if type(value) is not bytes or len(value) > MAX_SOURCE:
        raise ValueError("decoded source exceeds byte limit")
    return value


def _forward(value, steps, *, codec, packer):
    for step in steps:
        value = _limit(_apply(value, step, inverse=False, codec=codec, packer=packer))
    return value


def encode(data, grammar, *, codec=None, packer=None):
    steps = validate(grammar, codec=codec, packer=packer)
    if type(data) is not bytes or len(data) > MAX_SOURCE:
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


def main(argv=None):
    parser = argparse.ArgumentParser(description="Transient reversible grammar; no persistent registry")
    parser.add_argument("--grammar", required=True, type=Path)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--mode", required=True, choices=("encode", "decode"))
    parser.add_argument("--cccc-root", type=Path)
    parser.add_argument("--ssis-root", type=Path)
    args = parser.parse_args(argv)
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
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(text)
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


if __name__ == "__main__":
    raise SystemExit(main())
