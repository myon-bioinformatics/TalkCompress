"""Compare reversible alphabet text against base64url and optional DEFLATE.

Uses PSWB's actual codec through an explicit checkout. No clone, vendoring,
compression algorithm copy, new runtime dependency, network or token estimate.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import sys
import zlib

MAX_BYTES = 8192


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


def _metric(name, text, *, compressed, source_length, payload_length, payload):
    return {
        "method": name, "display_codepoints": len(text),
        "utf8_bytes": len(text.encode("utf-8")),
        "source_bytes": source_length, "encoded_payload_bytes": payload_length,
        "deflate": compressed, "payload_sha256": hashlib.sha256(payload).hexdigest(),
    }


def compare_bytes(raw, *, alphabet, codec):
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
                         ("spa1", decoder(direct, alphabet)),
                         ("spa1-deflate", zlib.decompress(decoder(deflated, alphabet)) if compressed else decoder(deflated, alphabet))):
        if result != raw:
            raise ValueError(name + " failed lossless round trip")

    return [
        _metric("base64url", baseline, compressed=False, source_length=len(raw), payload_length=len(raw), payload=raw),
        _metric("base64url-deflate", baseline_zip, compressed=compressed, source_length=len(raw), payload_length=len(prepared), payload=prepared),
        _metric("spa1", direct, compressed=False, source_length=len(raw), payload_length=len(raw), payload=raw),
        _metric("spa1-deflate", deflated, compressed=compressed, source_length=len(raw), payload_length=len(prepared), payload=prepared),
    ]


def compare_sequence(raw, *, kind, alphabet, codec, packer):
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
        raise ValueError("SQS1/SPА1 byte round trip failed")
    b64 = base64.urlsafe_b64encode(packed).decode("ascii").rstrip("=")
    if base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)) != packed:
        raise ValueError("SQS1/Base64 round trip failed")
    return [
        _metric("sqs1-base64url", b64, compressed=False, source_length=len(raw),
                payload_length=len(packed), payload=packed),
        _metric("sqs1-spa1", text, compressed=False, source_length=len(raw),
                payload_length=len(packed), payload=packed),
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
    path = Path(root).resolve(strict=True) / "alphabet_codec.py"
    if not path.is_file():
        raise ValueError("--pswb-root must contain alphabet_codec.py")
    spec = importlib.util.spec_from_file_location("compare_pswb_alphabet", path)
    if spec is None or spec.loader is None:
        raise ValueError("cannot load PSWB alphabet codec")
    codec = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(codec)
    return codec


def _load_profile(path, codec):
    with Path(path).open(encoding="utf-8") as handle:
        text = handle.read(128 * 1024 + 1)
    if len(text) > 128 * 1024:
        raise ValueError("profile is too large")
    profile = json.loads(text)
    if not isinstance(profile, dict) or profile.get("schema") != "spell-alphabet-profile/1":
        raise ValueError("expected spell-alphabet-profile/1")
    alphabet = codec.alphabet_validate(profile.get("alphabet"))
    expected = hashlib.sha256(alphabet.encode("utf-8")).hexdigest()
    if expected != profile.get("alphabet_sha256"):
        raise ValueError("profile alphabet SHA256 mismatch")
    return profile, alphabet


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare equal-input lossless spell representations")
    parser.add_argument("--pswb-root", type=Path, required=True, help="explicit PSWB checkout containing SPA1 codec")
    parser.add_argument("--profile", type=Path, required=True, help="approved CCCC spell-alphabet-profile/1 JSON")
    parser.add_argument("--ssis-root", type=Path, help="optional SSIS checkout for DNA/RNA/protein SQS1 packing")
    parser.add_argument("--kind", choices=("dna", "rna", "protein"), help="kind of --input for optional SQS1 comparison")
    parser.add_argument("--input", type=Path, help="optional local input file, otherwise deterministic synthetic cases")
    parser.add_argument("--output", type=Path, help="exclusive JSON output, otherwise stdout")
    args = parser.parse_args(argv)
    try:
        codec = _load_codec(args.pswb_root)
        profile, alphabet = _load_profile(args.profile, codec)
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
            metrics = compare_bytes(raw, alphabet=alphabet, codec=codec)
            if packer and (kind := (args.kind if args.input else sequence_kinds.get(name))):
                metrics.extend(compare_sequence(raw, kind=kind, alphabet=alphabet,
                                                codec=codec, packer=packer))
            reports.append({"name": name, "original_sha256": hashlib.sha256(raw).hexdigest(),
                            "original_bytes": len(raw), "methods": metrics})
        result = {
            "schema": "talkcompress-spell-comparison/1",
            "profile": profile["id"],
            "alphabet_sha256": profile["alphabet_sha256"],
            "alphabet_codepoints": len(alphabet),
            "tokenizer_tokens": None,
            "tokenizer_note": "Requires a concrete tokenizer; no guessed token counts",
            "cases": reports,
            "limitations": "SPA1 represents bytes with Unicode, not source compression; synthetic sequence inputs unless --input",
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


if __name__ == "__main__":
    raise SystemExit(main())
