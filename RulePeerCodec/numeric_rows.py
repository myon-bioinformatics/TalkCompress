"""Bounded lossless binary64 rows for coordinates, matrices and measurements.

Numerical representation only. The caller owns IDs, units, missingness and
semantic schema; CCCC owns verified compression/persistence. No quantization.
"""
import math
import struct

MAGIC = b'TNR1'
HEADER = struct.Struct('>4sII')
MAX_VALUES = 1_000_000
MAX_COLUMNS = 64


def _shape(rows, columns):
    if type(columns) is not int or not 1 <= columns <= MAX_COLUMNS:
        raise ValueError('columns must be 1..64')
    if type(rows) is not int or not 0 <= rows <= MAX_VALUES // columns:
        raise ValueError('numeric rows exceed value limit')


def pack_numeric_rows(rows, *, columns):
    """Encode a rectangular iterable as big-endian IEEE-754 binary64.

    Reject booleans, NaN/Inf and integer values not exactly representable
    as binary64. Preserve signed zero. The caller must keep axis order,
    units and row IDs separately. An empty array has an explicit width.
    """
    _shape(0, columns)
    scalar = struct.Struct('>d')
    body = bytearray()
    count = 0
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) != columns:
            raise ValueError('numeric row width mismatch')
        count += 1
        _shape(count, columns)
        for value in row:
            if type(value) not in (float, int):
                raise ValueError('expected finite binary64 value')
            try:
                converted = float(value)
            except OverflowError as error:
                raise ValueError('numeric value out of range') from error
            if not math.isfinite(converted) or (type(value) is int and int(converted) != value):
                raise ValueError('value must be exactly representable as finite binary64')
            body.extend(scalar.pack(converted))
    return HEADER.pack(MAGIC, count, columns) + body


def unpack_numeric_rows(packet):
    """Restore row lists, including the explicitly stored column count."""
    if type(packet) is not bytes or len(packet) < HEADER.size:
        raise ValueError('invalid numeric row packet')
    magic, rows, columns = HEADER.unpack_from(packet)
    if magic != MAGIC:
        raise ValueError('unexpected numeric row packet version')
    _shape(rows, columns)
    if len(packet) != HEADER.size + 8 * rows * columns:
        raise ValueError('numeric row length mismatch')
    result = []
    for row in struct.iter_unpack('>' + 'd' * columns, memoryview(packet)[HEADER.size:]):
        if not all(math.isfinite(value) for value in row):
            raise ValueError('nonfinite numeric packet value')
        result.append(list(row))
    return columns, result
