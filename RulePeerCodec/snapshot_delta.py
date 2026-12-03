"""Exact UTF-8 snapshot updates, with verified base and target hashes.

This is a transport codec, not RDF reasoning, JSON Patch, or an RDF graph diff.
Copy unchanged slices of the previous text and replace only changed spans.
Offsets are Unicode codepoints. A full packet needs no previous snapshot.
"""
from __future__ import annotations

from difflib import SequenceMatcher
import hashlib
import json

MAX_SNAPSHOT_BYTES = 256 * 1024
MAX_EDITS = 256
MAX_LINES = 4096
MAX_PACKET_BYTES = 6 * MAX_SNAPSHOT_BYTES + 65536


def _wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def snapshot_bytes(text):
    if type(text) is not str:
        raise TypeError("snapshot must be text")
    raw = text.encode("utf-8")
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("snapshot exceeds byte limit")
    return raw


def _digest(text):
    return hashlib.sha256(snapshot_bytes(text)).hexdigest()


def _edit(base, target, offset=0):
    """Trim the unchanged prefix and suffix of one replacement."""
    if base == target:
        return []
    start = 0
    common = min(len(base), len(target))
    while start < common and base[start] == target[start]:
        start += 1
    tail = 0
    while tail < common - start and base[-tail - 1] == target[-tail - 1]:
        tail += 1
    return [[offset + start, offset + len(base) - tail,
             target[start:len(target) - tail]]]


def _line_edits(base, target):
    before, after = base.splitlines(keepends=True), target.splitlines(keepends=True)
    if max(len(before), len(after)) > MAX_LINES:
        return None
    offsets = [0]
    for line in before:
        offsets.append(offsets[-1] + len(line))
    edits = []
    for tag, i, j, k, l in SequenceMatcher(None, before, after).get_opcodes():
        if tag != "equal":
            edits.extend(_edit("".join(before[i:j]), "".join(after[k:l]), offsets[i]))
            if len(edits) > MAX_EDITS:
                return None
    return edits


def update_candidates(base, target):
    """Full, one-splice, and (bounded) line-diff packets, in stable order."""
    target_sha = _digest(target)
    yield "full", _wire({"v": 1, "kind": "full", "sha256": target_sha, "text": target})
    if base is None:
        return
    base_sha = _digest(base)
    seen = set()
    for name, edits in (("splice", _edit(base, target)),
                        ("lines", _line_edits(base, target))):
        if edits is None:
            continue
        wire = _wire({"v": 1, "kind": "delta", "base_sha256": base_sha,
                      "sha256": target_sha, "edits": edits})
        if wire not in seen:
            seen.add(wire)
            yield name, wire


def _cost(count, text):
    value = count(text)
    if type(value) is not int or value < 0:
        raise ValueError("count must return a nonnegative integer")
    return value


def make_update(base, target, *, count=lambda text: len(text.encode("utf-8"))):
    """Return the cheapest exact packet; an equal cost favors a full snapshot."""
    # The candidates are already in preference order; min keeps the first tie.
    _, wire = min(update_candidates(base, target), key=lambda pair: _cost(count, pair[1]))
    if apply_update(base, wire) != target:
        raise ValueError("snapshot roundtrip mismatch")
    return wire


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate packet key")
        value[key] = item
    return value


def apply_update(base, wire):
    """Validate the entire packet and restore without mutating caller state."""
    if type(wire) is not str or len(wire.encode("utf-8")) > MAX_PACKET_BYTES:
        raise ValueError("snapshot packet exceeds wire limit or is not text")
    try:
        packet = json.loads(wire, object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError("snapshot packet nesting exceeds limit") from exc
    if type(packet) is not dict or type(packet.get("v")) is not int or packet["v"] != 1:
        raise ValueError("unknown snapshot packet version")
    kind = packet.get("kind")
    if kind == "full" and set(packet) == {"v", "kind", "sha256", "text"}:
        restored = packet["text"]
    elif kind == "delta" and set(packet) == {"v", "kind", "base_sha256", "sha256", "edits"}:
        if base is None or _digest(base) != packet["base_sha256"]:
            raise ValueError("snapshot base hash mismatch; request full snapshot")
        edits = packet["edits"]
        if type(edits) is not list or len(edits) > MAX_EDITS:
            raise ValueError("invalid snapshot edits")
        parts = []
        size = 0
        cursor = 0

        def append(text):
            nonlocal size
            size += len(text.encode("utf-8"))
            if size > MAX_SNAPSHOT_BYTES:
                raise ValueError("restored snapshot exceeds byte limit")
            parts.append(text)

        previous_start = -1
        for edit in edits:
            if type(edit) is not list or len(edit) != 3:
                raise ValueError("invalid snapshot edit")
            start, end, replacement = edit
            if (type(start) is not int or type(end) is not int or type(replacement) is not str
                    or not cursor <= start <= end <= len(base) or start <= previous_start
                    or base[start:end] == replacement):
                raise ValueError("invalid or overlapping snapshot edit")
            append(base[cursor:start])
            append(replacement)
            previous_start, cursor = start, end
        append(base[cursor:])
        restored = "".join(parts)
    else:
        raise ValueError("unknown snapshot packet fields or kind")
    if _digest(restored) != packet["sha256"]:
        raise ValueError("snapshot target hash mismatch")
    return restored
