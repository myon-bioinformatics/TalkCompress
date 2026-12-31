"""Lossless rotation families within one explicitly declared caller-owned bank.

The numeric packet/receipt, rotation generator and storage cost contracts are
the existing TalkCompress APIs. No cache key, persistence or cross-context alias.
"""
import json
import re

from .numeric_rows import (MAX_VALUES, _shape, _rotation_digest, _rotation_generator,
    _rotation_next, _read_numeric_receipt, _measured_parts_storage, _integer_row_shape,
    _INTEGER_HEADER, _INTEGER_FORMATS,
    pack_integer_rows, unpack_integer_rows, pack_rotation_rows, unpack_rotation_rows)
from .predictive_rows import _source
from .snapshot_delta import packet_json

SCHEMA = "talkcompress-rotation-bank/1"
_KEYS = {"schema", "method", "order", "columns", "permutation", "modulus",
         "phases", "origin", "cycle", "roles"}


def _role(name):
    if type(name) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name):
        raise ValueError("expected a bounded logical role name")
    return name


def _phase(phase, order):
    if type(phase) is not int or not 0 <= phase < order:
        raise ValueError("phase must be an integer in the declared cycle")
    return phase


def _cycle(rows, columns, permutation, modulus, phases):
    """Verify the supplied closed row orbit with the existing integer action."""
    if not isinstance(rows, (tuple, list)) or not 1 <= len(rows) <= 16:
        raise ValueError("cycle must contain 1..16 rows without closure")
    inverse, modulus, phases = _rotation_generator(columns, permutation, modulus, phases)
    _, matrix = unpack_integer_rows(pack_integer_rows(rows, columns=columns))
    if modulus is not None and any(not 0 <= x < modulus for row in matrix for x in row):
        raise ValueError("cycle row outside residue domain")
    if any(_rotation_next(row, inverse, modulus, phases) != matrix[(i+1) % len(matrix)]
           for i, row in enumerate(matrix)):
        raise ValueError("cycle does not close under the declared action")
    return matrix


def _integer_source(packet, columns):
    if type(packet) is not bytes or not packet.startswith(b"TNI1"):
        raise ValueError("bank requires canonical TNI1 with the declared columns")
    kind, width, rows = _source(packet)
    if kind != "integer" or width != columns:
        raise ValueError("bank requires canonical TNI1 with the declared columns")
    return rows


def _receipt(common, method, roles, origin=None, cycle=None):
    return packet_json({**common, "schema": SCHEMA, "method": method, "roles": roles,
                        "origin": origin, "cycle": cycle}).encode()


def unpack_rotation_bank(parts, receipt, *, roles=None, phase=None, row_range=None):
    """Restore exact TNI1 role packets in receipt order, optionally selecting.

    roles accepts one name or a nonempty list/tuple of names; phase accepts
    one declared phase instead. With row_range=(start, stop) (half-open),
    verify the *complete selected role* against its original SHA first, then
    return its canonical sliced TNI1 packet; the slice has its own digest.
    The complete receipt and all physical parts are checked even when only
    selected logical roles are regenerated. No partial-source SHA claim.

    The caller independently binds the complete receipt/parts to its own
    cache key, provenance and authorization. Digests are not authentication.
    """
    data = _read_numeric_receipt(receipt)
    if (set(data) != _KEYS or data["schema"] != SCHEMA
            or data["method"] not in ("identity", "rotation")
            or type(parts) is not dict or type(data["roles"]) is not list
            or not 1 <= len(data["roles"]) <= 16
            or type(data["order"]) is not int or not 1 <= data["order"] <= 16):
        raise ValueError("invalid rotation bank receipt")
    order, columns = data["order"], data["columns"]
    _rotation_generator(columns, data["permutation"], data["modulus"], data["phases"])
    metadata, total = {}, 0
    for role in data["roles"]:
        if (type(role) is not dict or set(role) != {"name", "phase", "rows", "bytes", "sha256"}
                or type(role["bytes"]) is not int or not _INTEGER_HEADER.size <= role["bytes"] <= _INTEGER_HEADER.size + 8 * MAX_VALUES
                or type(role["sha256"]) is not str or not re.fullmatch(r"[0-9a-f]{64}", role["sha256"])):
            raise ValueError("invalid bank role receipt")
        name = _role(role["name"])
        _phase(role["phase"], order)
        _shape(role["rows"], columns)
        values = role["rows"] * columns
        if role["bytes"] not in {_INTEGER_HEADER.size + values * width for width in _INTEGER_FORMATS}:
            raise ValueError("bank role byte count cannot match its canonical TNI1 shape")
        total += values
        if name in metadata or total > MAX_VALUES:
            raise ValueError("duplicate role or total bank value limit exceeded")
        metadata[name] = role
    if roles is not None and phase is not None:
        raise ValueError("select roles or phase, not both")
    if roles is not None:
        if isinstance(roles, str):
            roles = [roles]
        if not isinstance(roles, (list, tuple)) or not roles:
            raise ValueError("expected selected logical role names")
        selected = [_role(name) for name in roles]
        if len(set(selected)) != len(selected) or not set(selected) <= set(metadata):
            raise ValueError("unknown or duplicate selected role")
        wanted = {name for name in selected}
    elif phase is not None:
        _phase(phase, order)
        wanted = {name for name, role in metadata.items() if role["phase"] == phase}
        if not wanted:
            raise ValueError("no logical role at this phase")
    else:
        wanted = set(metadata)
    if row_range is not None:
        if (not isinstance(row_range, (list, tuple)) or len(row_range) != 2
                or any(type(i) is not int for i in row_range)
                or not 0 <= row_range[0] <= row_range[1]
                or any(row_range[1] > metadata[name]["rows"] for name in wanted)):
            raise ValueError("row_range must be within each selected original role")
        start, stop = row_range
    origin, inner = data["origin"], data["cycle"]
    if data["method"] == "identity":
        if origin is not None or inner is not None or set(parts) != set(metadata):
            raise ValueError("unexpected identity bank parts")
        cycle = None
        for name, role in metadata.items():
            packet = parts[name]
            if type(packet) is not bytes or len(packet) != role["bytes"] or _rotation_digest(packet) != role["sha256"]:
                raise ValueError("bank role packet identity mismatch")
            nr, nc, _ = _integer_row_shape(packet)
            if (nr, nc) != (role["rows"], columns):
                raise ValueError("bank role shape mismatch")
    else:
        _phase(origin, order)
        if set(parts) != {"cycle"} or type(inner) is not dict:
            raise ValueError("expected one canonical cycle packet")
        # Check the nested shape before expanding any packet.
        if inner.get("rows") != order + 1 or inner.get("columns") != columns:
            raise ValueError("cycle packet shape differs from bank")
        width, rows = unpack_integer_rows(unpack_rotation_rows(parts["cycle"], packet_json(inner).encode()))
        if width != columns or len(rows) != order + 1 or rows[0] != rows[-1]:
            raise ValueError("invalid closed bank cycle packet")
        cycle = _cycle(rows[:-1], columns, data["permutation"], data["modulus"], data["phases"])
        if cycle[0] != min(cycle):
            raise ValueError("noncanonical bank representative")
    result = {}
    for name, role in metadata.items():
        if name not in wanted:
            continue
        count, index = role["rows"], role["phase"]
        if cycle is None:
            packet = parts[name]
            rows = _integer_source(packet, columns)
        else:
            packet = pack_integer_rows((cycle[(index-origin+i) % order] for i in range(count)), columns=columns)
        if len(packet) != role["bytes"] or _rotation_digest(packet) != role["sha256"]:
            raise ValueError("restored bank role digest mismatch")
        if row_range is not None and (start, stop) != (0, count):
            selected_rows = (rows[start:stop] if cycle is None else
                             (cycle[(index-origin+i) % order] for i in range(start, stop)))
            packet = pack_integer_rows(selected_rows, columns=columns)
        result[name] = packet
    return result


def pack_rotation_bank(roles, *, cycle, columns, permutation, modulus=None, phases=None, measure=None):
    """Compare independent canonical TNI1 roles with one canonical closed cycle.

    roles maps distinct names to (declared phase, exact TNI1 bytes) in caller
    order, for one logical transaction only. A valid nonmatching role makes
    the rotation representation ineligible; identity wins ties. The complete
    measured receipt includes the original phase, shape, byte count and SHA
    of every role. The cycle and generator are supplied, never inferred from
    arbitrary bytes. The existing CCCC measure callback is optional.
    """
    if type(roles) is not dict or not 1 <= len(roles) <= 16:
        raise ValueError("bank requires 1..16 logical roles")
    if measure is not None and not callable(measure):
        raise ValueError("expected storage measurement callable")
    cycle = _cycle(cycle, columns, permutation, modulus, phases)
    order = len(cycle)
    common = {"order": order, "columns": columns, "permutation": list(permutation),
              "modulus": modulus, "phases": list(phases) if phases is not None else None}
    originals, receipts, total, total_bytes, eligible = {}, [], 0, 0, True
    for name, entry in roles.items():
        _role(name)
        if not isinstance(entry, (tuple, list)) or len(entry) != 2:
            raise ValueError("bank role requires its declared phase and packet")
        phase, packet = entry
        _phase(phase, order)
        if type(packet) is not bytes:
            raise ValueError("bank requires canonical TNI1 packets")
        total_bytes += len(packet)
        if total_bytes > 8 * MAX_VALUES + _INTEGER_HEADER.size * len(roles):
            raise ValueError("total bank packet byte limit exceeded")
        rows = _integer_source(packet, columns)
        total += len(rows) * columns
        if total > MAX_VALUES:
            raise ValueError("total bank value limit exceeded")
        if any(row != cycle[(phase+i) % order] for i, row in enumerate(rows)):
            eligible = False
        originals[name] = packet
        receipts.append({"name": name, "phase": phase, "rows": len(rows),
                         "bytes": len(packet), "sha256": _rotation_digest(packet)})

    def candidate(method, parts, receipt):
        restored = unpack_rotation_bank(parts, receipt)
        if restored != originals or list(restored) != list(originals):
            raise ValueError("rotation bank candidate roundtrip mismatch")
        overhead = len(receipt)
        stored = sum(map(len, parts.values()))
        raw = stored + overhead
        complete = raw
        if measure is not None:
            stored, overhead, complete = _measured_parts_storage(parts, receipt, measure)
        return {"method": method, "parts": parts, "receipt": receipt,
                "packet_bytes": sum(map(len, parts.values())), "receipt_bytes": overhead,
                "storage_bytes": stored, "raw_total_bytes": raw, "total_bytes": complete}

    identity = candidate("identity", originals, _receipt(common, "identity", receipts))
    candidates = [identity]
    if eligible:
        origin = min(range(order), key=lambda i: cycle[i])
        canonical = cycle[origin:] + cycle[:origin]
        inner = pack_rotation_rows(canonical + canonical[:1], columns=columns, permutation=permutation,
                                   modulus=modulus, phases=phases, measure=measure)["selected"]
        receipt = _receipt(common, "rotation", receipts, origin, json.loads(inner["receipt"]))
        candidates.append(candidate("rotation", {"cycle": inner["packet"]}, receipt))
    best = min(candidates, key=lambda c: c["total_bytes"])
    return {"rotation_eligible": eligible, "cost": "raw" if measure is None else "caller-measured",
            "identity_total_bytes": identity["total_bytes"],
            "saving_vs_identity": identity["total_bytes"] - best["total_bytes"],
            "selected": best, "candidates": candidates}
