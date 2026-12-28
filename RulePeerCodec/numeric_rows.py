"""Bounded lossless binary64 rows for coordinates, matrices and measurements.

Numerical representation only. The caller owns IDs, units, missingness and
semantic schema; CCCC owns verified compression/persistence. No quantization.
"""
from array import array
from itertools import islice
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


def _numeric_row_shape(packet):
    if type(packet) is not bytes or len(packet) < HEADER.size:
        raise ValueError('invalid numeric row packet')
    magic, rows, columns = HEADER.unpack_from(packet)
    if magic != MAGIC:
        raise ValueError('unexpected numeric row packet version')
    _shape(rows, columns)
    if len(packet) != HEADER.size + 8 * rows * columns:
        raise ValueError('numeric row length mismatch')
    return rows, columns


def unpack_numeric_rows(packet):
    """Restore row lists, including the explicitly stored column count."""
    _, columns = _numeric_row_shape(packet)
    result = []
    for row in struct.iter_unpack('>' + 'd' * columns, memoryview(packet)[HEADER.size:]):
        if not all(math.isfinite(value) for value in row):
            raise ValueError('nonfinite numeric packet value')
        result.append(list(row))
    return columns, result

_INTEGER_HEADER = struct.Struct('>4sIIB')
_INTEGER_FORMATS = {1: 'b', 2: 'h', 4: 'i', 8: 'q'}


_BIT_HEADER = struct.Struct('>4sIIBB')


def _pack_bits(values, bits, signed):
    mask = (1 << bits) - 1
    low = -(1 << (bits-1)) if signed else 0
    high = (1 << (bits-1)) - 1 if signed else mask
    out = bytearray()
    acc = used = 0
    for value in values:
        if not low <= value <= high:
            raise ValueError('integer does not fit explicit bit width')
        acc = (acc << bits) | (value & mask)
        used += bits
        while used >= 8:
            used -= 8
            out.append(acc >> used)
            acc &= (1 << used) - 1
    if used:
        out.append(acc << (8-used))
    return out


def _bit_row_shape(packet):
    if type(packet) is not bytes or len(packet) < _BIT_HEADER.size:
        raise ValueError('truncated bit row header')
    magic, rows, columns, bits, signed = _BIT_HEADER.unpack_from(packet)
    if magic != b'TNB1' or not 1 <= bits <= 64 or signed not in (0, 1):
        raise ValueError('invalid bit row header')
    _shape(rows, columns)
    count = rows * columns
    size = (count * bits + 7) // 8
    if len(packet) != _BIT_HEADER.size + size:
        raise ValueError('bit row length mismatch')
    pad = (-count * bits) % 8
    if pad and packet[-1] & ((1 << pad) - 1):
        raise ValueError('nonzero bit row padding')
    return rows, columns, bits, signed


def _iter_bit_values(packet, count, bits, signed):
    acc = used = 0
    mask = (1 << bits) - 1
    for byte in memoryview(packet)[_BIT_HEADER.size:]:
        acc = (acc << 8) | byte
        used += 8
        while used >= bits and count:
            used -= bits
            value = (acc >> used) & mask
            acc &= (1 << used) - 1
            if signed and value & (1 << (bits-1)):
                value -= 1 << bits
            count -= 1
            yield value
    if count:
        raise ValueError('bit row count mismatch')


def _unpack_bit_rows(packet):
    rows, columns, bits, signed = _bit_row_shape(packet)
    values = _iter_bit_values(packet, rows * columns, bits, signed)
    return columns, [list(islice(values, columns)) for _ in range(rows)]


def pack_integer_rows(rows, *, columns, bits=None, signed=True):
    """Store integer grid indices exactly, using the smallest signed width.

    TNI1 stores shape and one common width (1, 2, 4 or 8 bytes per value).
    Explicit bits=1..64 uses TNB1, with caller-selected signedness. This
    does not quantize floats or choose a physical resolution.
    """
    _shape(0, columns)
    if type(signed) is not bool or (bits is None and not signed):
        raise ValueError('unsigned integers require an explicit bit width')
    if bits is not None and (type(bits) is not int or not 1 <= bits <= 64):
        raise ValueError('bits must be 1..64')
    count = 0

    def iter_values():
        nonlocal count
        for row in rows:
            if not isinstance(row, (tuple, list)) or len(row) != columns:
                raise ValueError('integer row width mismatch')
            count += 1
            _shape(count, columns)
            for value in row:
                if type(value) is not int or not -(1 << 63) <= value < (1 << 64):
                    raise ValueError('expected bounded integer')
                if bits is None and value >= 1 << 63:
                    raise ValueError('expected signed 64-bit integer')
                yield value

    if bits is not None:
        payload = _pack_bits(iter_values(), bits, signed)
        return _BIT_HEADER.pack(b'TNB1', count, columns, bits, signed) + payload
    # Width is not known until the one-shot input is exhausted. Retain compact
    # signed scalars, not references to every Python integer object.
    values = array('q', iter_values())
    low, high = min(values, default=0), max(values, default=0)
    width = next(w for w in _INTEGER_FORMATS
                 if -(1 << (8*w-1)) <= low and high < (1 << (8*w-1)))
    scalar = struct.Struct('>' + _INTEGER_FORMATS[width])
    payload = bytearray(len(values)*width)
    for i, value in enumerate(values):
        scalar.pack_into(payload, i*width, value)
    return _INTEGER_HEADER.pack(b'TNI1', count, columns, width) + payload


def unpack_integer_rows(packet):
    """Restore the exact integer rows; no float coercion or scale inference."""
    if type(packet) is not bytes:
        raise ValueError('invalid integer row packet')
    if packet.startswith(b'TNB1'):
        return _unpack_bit_rows(packet)
    if len(packet) < _INTEGER_HEADER.size:
        raise ValueError('invalid integer row packet')
    magic, rows, columns, width = _INTEGER_HEADER.unpack_from(packet)
    if magic != b'TNI1' or width not in _INTEGER_FORMATS:
        raise ValueError('unexpected integer packet version or width')
    _shape(rows, columns)
    if len(packet) != _INTEGER_HEADER.size + width*rows*columns:
        raise ValueError('integer row length mismatch')
    return columns, [list(row) for row in struct.iter_unpack(
        '>' + _INTEGER_FORMATS[width]*columns, memoryview(packet)[_INTEGER_HEADER.size:])]


def _modular_power_exponents(exponent_first, exponent_count):
    if (type(exponent_first) is not int or type(exponent_count) is not int
            or not 1 <= exponent_first <= 64
            or not 1 <= exponent_count <= 65 - exponent_first):
        raise ValueError('modular power exponents must lie in 1..64')
    return range(exponent_first, exponent_first + exponent_count)


def _modular_power_column(seed, exponents):
    modulus = 1 << 64
    sign = 1 << 63
    return tuple((pow(seed, exponent, modulus) + sign) % modulus - sign
                 for exponent in exponents)


def pack_modular_power_rows(rows, *, columns, exponent_first, exponent_count):
    """Recognize exact signed-int64 columns generated by powers of seed bytes.

    The finite family is b**e mod 2**64 for b in 0..255 and consecutive
    exponents in 1..64, interpreted as signed two's-complement integers.
    Return an existing one-row unsigned 8-bit TNB1 packet, or None if the
    well-formed matrix is outside this family. Invalid shapes/types/ranges
    raise ValueError, even if an earlier column is not representable.

    Equal columns may have multiple seed bytes: choose the lowest byte.
    This preserves the matrix, not the original seed text. It is a candidate
    representation, not a guarantee of smaller complete storage. The caller
    owns the exponent metadata, independent expected matrix digest, and
    measurement/selection against ordinary integer packets.
    """
    exponents = _modular_power_exponents(exponent_first, exponent_count)
    _shape(exponent_count, columns)
    matrix = []
    try:
        source = iter(rows)
    except TypeError as error:
        raise ValueError('expected integer rows') from error
    for row in source:
        if (len(matrix) == exponent_count or not isinstance(row, (tuple, list))
                or len(row) != columns):
            raise ValueError('modular power matrix shape mismatch')
        if any(type(v) is not int or not -(1 << 63) <= v < (1 << 63) for v in row):
            raise ValueError('expected signed 64-bit integer')
        matrix.append(tuple(row))
    if len(matrix) != exponent_count:
        raise ValueError('modular power matrix shape mismatch')

    lookup = {}
    for seed in range(256):
        lookup.setdefault(_modular_power_column(seed, exponents), seed)
    seeds = []
    for column in zip(*matrix, strict=True):
        seed = lookup.get(column)
        if seed is None:
            return None
        seeds.append(seed)
    return pack_integer_rows([seeds], columns=columns, bits=8, signed=False)


def unpack_modular_power_rows(packet, *, exponent_first, exponent_count):
    """Expand an existing one-row unsigned 8-bit TNB1 seed packet exactly.

    Exponents are explicit caller metadata; no model, exponent or format
    inference is performed. An equivalent noncanonical seed remains valid
    and repacking the resulting matrix selects the canonical lowest byte.
    Caller must independently verify matrix shape/digest and metadata.
    """
    exponents = _modular_power_exponents(exponent_first, exponent_count)
    count, columns, bits, signed = _bit_row_shape(packet)
    if (count, bits, signed) != (1, 8, 0):
        raise ValueError('expected one unsigned 8-bit seed row')
    _, rows = unpack_integer_rows(packet)
    vectors = [_modular_power_column(seed, exponents) for seed in rows[0]]
    return columns, [list(row) for row in zip(*vectors, strict=True)]


def select_integer_transform(values, *, transforms, measure, receipt_for):
    """Compare verified signed-integer representations by caller storage cost.

    transforms maps up to eight nonempty method IDs to (forward, inverse)
    callables on immutable 1-D tuples. Include identity automatically. Each
    transform must preserve count and integer type; signed-64-bit overflow is
    an unavailable candidate, not truncation. Compare existing TNI1 and
    minimum signed-width TNB1 packets through measure(parts, receipt=bytes),
    e.g. CCCC.measure_binary_cache. receipt_for(method, encoding, original,
    packet) supplies the caller's metadata, including any required bindings.
    Return the best packet/receipt and all measured or unavailable candidates.
    Ties prefer identity, then lexicographic method ID, then TNI1. A broken
    inverse or failed measurement raises instead of masquerading as overflow.
    No new wire format, implicit transform registry, or storage engine.
    """
    if (type(transforms) is not dict or len(transforms) > 8 or 'identity' in transforms
            or any(type(k) is not str or not k.strip() or not isinstance(v, (tuple, list))
                   or len(v) != 2 or not all(callable(f) for f in v)
                   for k, v in transforms.items())):
        raise ValueError('expected up to eight named reversible transforms')
    if not callable(measure) or not callable(receipt_for):
        raise ValueError('expected measurement and receipt callables')
    if isinstance(values, (str, bytes, bytearray)):
        raise ValueError('expected signed integer values')
    original = pack_integer_rows(([x] for x in values), columns=1)
    _, rows = unpack_integer_rows(original)
    source = tuple(row[0] for row in rows)
    del rows
    candidates, best = [], None

    def exact_sequence(result):
        result = tuple(islice(result, len(source) + 1))
        if len(result) != len(source) or any(type(x) is not int for x in result):
            raise ValueError('transform must preserve integer count and type')
        return result

    for method, (forward, inverse) in [('identity', (tuple, tuple)), *sorted(transforms.items())]:
        coeff = exact_sequence(forward(source))
        if exact_sequence(inverse(coeff)) != source:
            raise ValueError(f'nonreversible integer transform: {method}')
        bits = max(1, max(((x if x >= 0 else ~x).bit_length() + 1 for x in coeff), default=1))
        if bits > 64:
            candidates.append({'method': method, 'status': 'unavailable', 'reason': 'signed-int64-overflow'})
            continue
        for encoding, width in (('TNI1', None), ('TNB1', bits)):
            packet = pack_integer_rows(([x] for x in coeff), columns=1, bits=width)
            columns, packed = unpack_integer_rows(packet)
            restored = exact_sequence(inverse(tuple(row[0] for row in packed)))
            if columns != 1 or restored != source:
                raise ValueError(f'integer packet roundtrip mismatch: {method}/{encoding}')
            del packed
            receipt = receipt_for(method, encoding, original, packet)
            if type(receipt) is not bytes:
                raise ValueError('receipt must be bytes')
            measured = measure({'coefficients': packet}, receipt=receipt)
            ccz, overhead, total = (measured[k] for k in ('ccz_bytes', 'receipt_bytes', 'total_bytes'))
            if (any(type(x) is not int or x < 0 for x in (ccz, overhead, total))
                    or overhead != len(receipt) or total != ccz + overhead):
                raise ValueError('invalid storage measurement')
            candidate = {'method': method, 'encoding': encoding, 'bits': width,
                         'status': 'verified', 'packet_bytes': len(packet),
                         'ccz_bytes': ccz, 'receipt_bytes': overhead, 'total_bytes': total}
            candidates.append(candidate)
            if best is None or total < best['total_bytes']:
                best = {**candidate, 'packet': packet, 'receipt': receipt}
    return {'selected': best, 'candidates': candidates}


def pack_numeric_dictionary_rows(rows, *, columns):
    """Return existing TNR1 dictionary and unsigned TNB1 index packets.

    Sort unique binary64 bit strings, preserving signed zero. No new wire
    envelope, quantization, compression policy or implicit shared dictionary.
    Callers must measure both packets and any binding/persistence overhead.
    """
    packet = pack_numeric_rows(rows, columns=columns)
    count, _ = _numeric_row_shape(packet)
    body = memoryview(packet)[HEADER.size:]
    # One table serves both deduplication and index assignment. Unsigned
    # big-endian integers sort identically to their eight-byte bit strings.
    lookup = dict.fromkeys(key for (key,) in struct.iter_unpack('>Q', body))
    bits = max(1, (len(lookup)-1).bit_length())
    dictionary = bytearray(HEADER.size + 8 * len(lookup))
    HEADER.pack_into(dictionary, 0, MAGIC, len(lookup), 1)
    scalar = struct.Struct('>Q')
    for i, key in enumerate(sorted(lookup)):
        scalar.pack_into(dictionary, HEADER.size + 8*i, key)
        lookup[key] = i
    dictionary = bytes(dictionary)
    indices = _BIT_HEADER.pack(b'TNB1', count, columns, bits, 0) + _pack_bits(
        (lookup[key] for (key,) in struct.iter_unpack('>Q', body)), bits, False)
    return dictionary, indices


def unpack_numeric_dictionary_rows(dictionary, indices):
    """Restore ordered binary64 rows from the canonical two-packet candidate.

    Persistence must bind both packets to independently trusted evidence;
    this validates structure, not the authenticity of a different valid pair.
    """
    size, width = _numeric_row_shape(dictionary)
    if width != 1:
        raise ValueError('dictionary must have one column')
    rows, columns, bits, signed = _bit_row_shape(indices)
    if signed or bits != max(1, (size-1).bit_length()):
        raise ValueError('dictionary indices must use canonical unsigned bit width')
    if size > rows * columns:
        raise ValueError('unused dictionary symbol')
    values = []
    previous = None
    for (key,) in struct.iter_unpack('>8s', memoryview(dictionary)[HEADER.size:]):
        if previous is not None and key <= previous:
            raise ValueError('dictionary symbols must be unique and sorted by bits')
        value, = struct.unpack('>d', key)
        if not math.isfinite(value):
            raise ValueError('nonfinite numeric packet value')
        values.append(value)
        previous = key
    used = bytearray(size)
    result = []
    stream = _iter_bit_values(indices, rows * columns, bits, signed)
    for _ in range(rows):
        row = []
        for index in islice(stream, columns):
            if index >= size:
                raise ValueError('dictionary index out of range')
            used[index] = 1
            row.append(values[index])
        result.append(row)
    if 0 in used:
        raise ValueError('unused dictionary symbol')
    return columns, result
