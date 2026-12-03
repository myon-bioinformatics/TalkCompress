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

_INTEGER_HEADER = struct.Struct('>4sIIB')
_INTEGER_FORMATS = {1: 'b', 2: 'h', 4: 'i', 8: 'q'}


def pack_integer_rows(rows, *, columns):
    """Store integer grid indices exactly, using the smallest signed width.

    TNI1 stores shape and one common width (1, 2, 4 or 8 bytes per value).
    This does not quantize floats or choose a physical resolution.
    """
    _shape(0, columns)
    values = []
    count = 0
    low = high = 0
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) != columns:
            raise ValueError('integer row width mismatch')
        count += 1
        _shape(count, columns)
        for value in row:
            if type(value) is not int or not -(1 << 63) <= value < (1 << 63):
                raise ValueError('expected signed 64-bit integer')
            low, high = min(low, value), max(high, value)
            values.append(value)
    width = next(w for w in _INTEGER_FORMATS
                 if -(1 << (8*w-1)) <= low and high < (1 << (8*w-1)))
    scalar = struct.Struct('>' + _INTEGER_FORMATS[width])
    payload = bytearray(len(values)*width)
    for i, value in enumerate(values):
        scalar.pack_into(payload, i*width, value)
    return _INTEGER_HEADER.pack(b'TNI1', count, columns, width) + payload


def unpack_integer_rows(packet):
    """Restore the exact integer rows; no float coercion or scale inference."""
    if type(packet) is not bytes or len(packet) < _INTEGER_HEADER.size:
        raise ValueError('invalid integer row packet')
    magic, rows, columns, width = _INTEGER_HEADER.unpack_from(packet)
    if magic != b'TNI1' or width not in _INTEGER_FORMATS:
        raise ValueError('unexpected integer packet version or width')
    _shape(rows, columns)
    if len(packet) != _INTEGER_HEADER.size + width*rows*columns:
        raise ValueError('integer row length mismatch')
    return columns, [list(row) for row in struct.iter_unpack(
        '>' + _INTEGER_FORMATS[width]*columns, memoryview(packet)[_INTEGER_HEADER.size:])]
