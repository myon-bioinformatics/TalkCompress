"""Exact TOON text adapter for explicitly declared rectangular integer rotations.

Ironmate owns TOON syntax; numeric_rows owns the rotation and integrity checks.
Metadata is a canonical TOON skeleton, not a second grammar or source copy.
"""
from __future__ import annotations

import hashlib
import json

from shared import json_structure
from .numeric_rows import (
    MAX_COLUMNS, MAX_VALUES, _ROTATION_RECEIPT_MAX, _measured_parts_storage,
    _read_numeric_receipt, _rotation_generator,
    pack_rotation_rows, unpack_integer_rows, unpack_rotation_rows,
)
from .snapshot_delta import packet_json

_SCHEMA = 'talkcompress-toon-rotation/1'
_MAX_BYTES = 16 * 1024 * 1024
_MAX_RECEIPT = _ROTATION_RECEIPT_MAX


def _hash(b):
    return hashlib.sha256(b).hexdigest()


def _dump(model):
    return json_structure().dump_toon(model).encode('utf-8')


def _path_parent(model, path):
    if (type(path) not in (tuple, list) or not 1 <= len(path) <= 32
            or any(not ((type(p) is str and 1 <= len(p) <= 256)
                        or (type(p) is int and 0 <= p <= MAX_VALUES)) for p in path)):
        raise ValueError('expected explicit bounded TOON row path')
    value = model
    for key in path[:-1]:
        value = _child(value, key)
    _child(value, path[-1])
    return value, path[-1]


def _child(node, key):
    if type(node) is dict and type(key) is str and key in node:
        return node[key]
    if type(node) is list and type(key) is int and 0 <= key < len(node):
        return node[key]
    raise ValueError('TOON row path does not identify an existing value')


def _rows(value, columns):
    if type(value) is not list or not value or len(value) > MAX_VALUES // columns:
        return None, None
    fields = list(value[0]) if type(value[0]) is dict else None
    if fields is not None and len(fields) != columns:
        return None, None
    rows = []
    for row in value:
        if fields is not None:
            if type(row) is not dict or list(row) != fields:
                return None, None
            row = list(row.values())
        if (type(row) is not list or len(row) != columns
                or any(type(v) is not int or not -(1 << 63) <= v < 1 << 63 for v in row)):
            return None, None
        rows.append(row)
    return rows, fields


def _receipt(source, method, parts, **extra):
    return packet_json({'schema': _SCHEMA, 'method': method, 'bytes': len(source),
                        'sha256': _hash(source), 'parts': {k: _hash(v) for k,v in parts.items()},
                        **extra}).encode('utf-8')


def unpack_toon_rotation(parts, receipt):
    """Restore exact original UTF-8 bytes with all part and source digests checked."""
    doc = _read_numeric_receipt(receipt)
    base = {'schema', 'method', 'bytes', 'sha256', 'parts'}
    if (type(doc) is not dict or doc.get('schema') != _SCHEMA
            or type(doc.get('bytes')) is not int or not 0 <= doc['bytes'] <= _MAX_BYTES
            or doc.get('method') not in ('identity', 'rows')
            or type(doc.get('parts')) is not dict or type(parts) is not dict
            or set(parts) != set(doc['parts']) or any(type(v) is not bytes for v in parts.values())
            or sum(map(len,parts.values())) > _MAX_BYTES
            or any(_hash(v) != doc['parts'][k] for k,v in parts.items())):
        raise ValueError('invalid TOON rotation receipt or packet digest')
    if doc['method'] == 'identity' and set(doc) == base and set(parts) == {'source'}:
        raw = parts['source']
        json_structure().parse_toon(raw)
    elif (doc['method'] == 'rows' and set(doc) == base | {'path','fields','rows'}
          and set(parts) == {'template','coefficients'}):
        model = json_structure().parse_toon(parts['template'])
        if _dump(model) != parts['template']:
            raise ValueError('noncanonical TOON rotation template')
        parent, key = _path_parent(model, doc['path'])
        if parent[key] != []:
            raise ValueError('TOON row template must be empty')
        numeric = doc['rows']
        # Bound expansion by the declared source text as well as the numerical codec.
        if (type(numeric) is not dict or type(numeric.get('rows')) is not int
                or type(numeric.get('columns')) is not int
                or numeric['rows'] < 0 or not 1 <= numeric['columns'] <= MAX_COLUMNS
                or numeric['rows'] * numeric['columns'] > doc['bytes']):
            raise ValueError('TOON rows exceed declared source length')
        binary = unpack_rotation_rows(parts['coefficients'], packet_json(numeric).encode('utf-8'))
        columns, rows = unpack_integer_rows(binary)
        fields = doc['fields']
        if fields is not None:
            if (type(fields) is not list or len(fields) != columns
                    or any(type(f) is not str for f in fields) or len(set(fields)) != columns):
                raise ValueError('invalid TOON field list')
            rows = [dict(zip(fields,row,strict=True)) for row in rows]
        parent[key] = rows
        raw = _dump(model)
    else:
        raise ValueError('invalid TOON rotation method')
    if len(raw) != doc['bytes'] or _hash(raw) != doc['sha256']:
        raise ValueError('TOON source digest or length mismatch')
    return raw


def pack_toon_rotation(raw, *, path, permutation, modulus=None, phases=None, measure=None):
    """Select complete text identity or canonical row-template transport.

    `path` uses object keys/list indices. Only uniform signed-integer rows or
    records with identical ordered integer fields qualify. Noncanonical text,
    mixed/floating rows, or unhelpful measured cost retain original bytes.
    The caller explicitly supplies the already-known group action; no search.
    `measure` is the existing verified CCCC measurement callback if supplied.
    """
    if type(raw) is not bytes or len(raw) > _MAX_BYTES:
        raise ValueError('expected bounded TOON UTF-8 bytes')
    if not isinstance(permutation,(tuple,list)):
        raise ValueError('expected explicit permutation')
    columns = len(permutation)
    _rotation_generator(columns, permutation, modulus, phases)
    model = json_structure().parse_toon(raw)
    parent,key = _path_parent(model,path)
    rows,fields = _rows(parent[key], columns)
    candidates = []
    def candidate(method, parts, receipt):
        if unpack_toon_rotation(parts,receipt) != raw:
            raise ValueError('TOON rotation candidate roundtrip mismatch')
        raw_size = sum(map(len, parts.values())) + len(receipt)
        total = raw_size if measure is None else _measured_parts_storage(parts,receipt,measure)[2]
        result = {'method':method,'parts':parts,'receipt':receipt,
                  'raw_total_bytes':raw_size,'total_bytes':total}
        candidates.append({'method':method,'raw_total_bytes':raw_size,'total_bytes':total})
        return result
    parts={'source':raw}
    best=candidate('identity',parts,_receipt(raw,'identity',parts))
    baseline=best['total_bytes']
    try:
        canonical = rows is not None and _dump(model) == raw
    except ValueError:
        canonical = False
    if canonical:
        parent[key]=[]
        template=_dump(model)
        # The outer receipt adds a constant-size row wrapper to all numerical
        # candidates. Include the template CCZ in comparison; verify complete cost below.
        def row_measure(parts, *, receipt):
            return measure({**parts,'template':template},receipt=receipt)
        result=pack_rotation_rows(rows,columns=columns,permutation=permutation,
                                  modulus=modulus,phases=phases,
                                  measure=None if measure is None else row_measure)['selected']
        parts={'template':template,'coefficients':result['packet']}
        receipt=_receipt(raw,'rows',parts,path=list(path),fields=fields,rows=json.loads(result['receipt']))
        if len(receipt)<=_MAX_RECEIPT and sum(map(len,parts.values()))<=_MAX_BYTES:
            row=candidate('rows',parts,receipt)
            if row['total_bytes']<best['total_bytes']:
                best=row
    return {'source_sha256':_hash(raw),'source_bytes':len(raw),'identity_total_bytes':baseline,
            'saving_vs_identity':baseline-best['total_bytes'],'selected':best,'candidates':candidates}
