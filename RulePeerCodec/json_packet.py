"""Self-contained exact JSON dictionary packets, with a raw fallback.

The existing json_lexicon owns all lexical transformations. This module only
selects and verifies a complete envelope (dictionary included). It never
normalizes, reorders or semantically interprets the original document.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zlib

from .json_lexicon import candidates, decode_lexemes, encode_lexemes
from .snapshot_delta import MAX_SNAPSHOT_BYTES

SCHEMA = "talkcompress-json-packet/1"
MAX_JSON_BYTES = MAX_SNAPSHOT_BYTES


def _wire(document):
    return json.dumps(document, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate packet key")
        value[key] = item
    return value


def unpack_json(packet):
    """Restore original bytes; no base, external dictionary or tokenizer needed."""
    if type(packet) is not bytes or len(packet) > MAX_JSON_BYTES:
        raise ValueError("JSON packet exceeds limit or is not bytes")
    document = json.loads(packet.decode("utf-8"), object_pairs_hook=_unique)
    if (type(document) is not dict
            or set(document) != {"schema", "sha256", "source_bytes", "entries", "payload"}
            or document["schema"] != SCHEMA
            or type(document["source_bytes"]) is not int
            or not 0 <= document["source_bytes"] <= MAX_JSON_BYTES):
        raise ValueError("invalid JSON packet")
    raw = decode_lexemes(document["payload"], document["entries"], max_bytes=MAX_JSON_BYTES)
    if (len(raw) != document["source_bytes"]
            or hashlib.sha256(raw).hexdigest() != document["sha256"]):
        raise ValueError("JSON packet digest or length mismatch")
    return raw


def pack_json(raw, *, require_zlib_saving=False, fine_grained=False):
    """Return (measurement, packet or None); only strictly cheaper packets qualify.

    All measured sizes include the dictionary, escaping, header and SHA-256.
    zlib is an explicit local comparison, not GitHub's artifact ZIP size.
    No tokenizer estimate is made. None means retain the original bytes.
    Fine-grained search expands the candidate set without changing the wire.
    """
    if type(raw) is not bytes:
        raise TypeError("JSON source must be bytes")
    if type(require_zlib_saving) is not bool:
        raise TypeError("require_zlib_saving must be bool")
    if type(fine_grained) is not bool:
        raise TypeError("fine_grained must be bool")
    report = {"schema": "talkcompress-json-packet-measurement/1",
              "status": "over_limit", "source_utf8_bytes": len(raw),
              "source_zlib_bytes": None, "source_sha256": None,
              "require_zlib_saving": require_zlib_saving,
              "fine_grained": fine_grained,
              "roundtrip_verified": None, "selected": None, "candidates": []}
    if len(raw) > MAX_JSON_BYTES:
        return report, None
    digest = hashlib.sha256(raw).hexdigest()
    raw_zlib = len(zlib.compress(raw))
    report.update(status="no_saving", source_sha256=digest,
                  source_zlib_bytes=raw_zlib)
    best = None
    for method, entries in candidates(raw, max_bytes=MAX_JSON_BYTES, fine_grained=fine_grained):
        packet = _wire({"schema": SCHEMA, "sha256": digest, "source_bytes": len(raw),
                        "entries": entries,
                        "payload": encode_lexemes(raw, entries, max_bytes=MAX_JSON_BYTES)})
        packed_zlib = len(zlib.compress(packet))
        eligible = (len(packet) < len(raw)
                    and (not require_zlib_saving or packed_zlib < raw_zlib))
        row = {"method": method, "entries": len(entries),
               "packet_utf8_bytes": len(packet), "packet_zlib_bytes": packed_zlib,
               "eligible": eligible}
        report["candidates"].append(row)
        if eligible:
            key = ((packed_zlib, len(packet), method) if require_zlib_saving
                   else (len(packet), packed_zlib, method))
            if best is None or key < best[0]:
                best = (key, row, packet)
    if best is None:
        return report, None
    _, selected, packet = best
    if unpack_json(packet) != raw:
        raise ValueError("JSON packet roundtrip mismatch")
    report.update(status="verified_packet", selected=selected, roundtrip_verified=True)
    return report, packet


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("encode", "decode"))
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--require-zlib-saving", action="store_true",
                        help="encode: also require a smaller complete zlib-compressed packet")
    parser.add_argument("--fine-grained", action="store_true",
                        help="encode: compare additional bounded dictionary sizes")
    args = parser.parse_args(argv)
    try:
        if args.output.exists() or args.output.is_symlink():
            raise FileExistsError("output already exists")
        with args.input.open("rb") as stream:
            raw = stream.read(MAX_JSON_BYTES + 1)
        if args.mode == "encode":
            report, output = pack_json(raw, require_zlib_saving=args.require_zlib_saving,
                                       fine_grained=args.fine_grained)
            if report["status"] == "over_limit":
                report["source_utf8_bytes"] = args.input.stat().st_size
        else:
            if args.require_zlib_saving or args.fine_grained:
                raise ValueError("require-zlib-saving and fine-grained are encode-only")
            output = unpack_json(raw)
            report = {"schema": "talkcompress-json-packet-measurement/1",
                      "status": "restored", "source_utf8_bytes": len(output),
                      "source_sha256": hashlib.sha256(output).hexdigest(),
                      "roundtrip_verified": True}
        if output is not None:
            with args.output.open("xb") as stream:
                stream.write(output)
        print(json.dumps(report, sort_keys=True))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        parser.exit(2, f"{parser.prog}: error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
