"""Account for shared-dictionary setup and recovery over a whole session.

No tokenizer or model is loaded. Supply the target tokenizer's count callable
to measure tokens; the default explicitly measures UTF-8 bytes.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Sequence; from dataclasses import asdict, dataclass

from .rulebook import RuleBook


def utf8_bytes(text: str) -> int:
    return len(text.encode("utf-8"))


@dataclass(frozen=True)
class TurnCost:
    original: int
    encoded: int
    recovery: int
    exact_roundtrip: bool

def measure_transformed_session(
    messages: Sequence[str], *,
    setup_wire: str,
    encode: Callable[[str], str],
    decode: Callable[[str], str],
    count: Callable[[str], int] = utf8_bytes,
    unit: str = "utf8_bytes",
    recovery_messages: Sequence[str] | None = None,
) -> dict:
    """Account for one shared wire grammar and N exact reversible messages.

    Same accounting as RuleBook sessions, but caller supplies an existing
    encoder/decoder. The codec and its binaries are not sent over the wire.
    """
    if recovery_messages is None:
        recovery_messages = [""] * len(messages)
    if len(recovery_messages) != len(messages):
        raise ValueError("one recovery message is required per turn")
    if type(setup_wire) is not str:
        raise TypeError("setup_wire must be text")

    def cost(text: str) -> int:
        if type(text) is not str:
            raise TypeError("encode/decode/count inputs must be text")
        value = count(text)
        if type(value) is not int or value < 0:
            raise ValueError("count must return a nonnegative integer")
        return value

    setup = cost(setup_wire)
    turns = []
    raw_total = 0
    compressed_total = setup
    break_even = None
    exact = True
    for index, (original, recovery) in enumerate(zip(messages, recovery_messages), 1):
        encoded = encode(original)
        roundtrip = decode(encoded) == original
        turn = TurnCost(cost(original), cost(encoded), cost(recovery), roundtrip)
        turns.append(asdict(turn))
        raw_total += turn.original
        compressed_total += turn.encoded + turn.recovery
        exact = exact and roundtrip
        if break_even is None and exact and compressed_total < raw_total:
            break_even = index
    if not exact:
        break_even = None
    return {
        "unit": unit,
        "setup": setup,
        "turns": turns,
        "original_total": raw_total,
        "compressed_total": compressed_total,
        "net_saved": raw_total - compressed_total,
        "first_saving_turn": break_even,
        "exact_roundtrip": exact,
        "beneficial": exact and compressed_total < raw_total,
    }


def measure_framed_session(
    messages: Sequence[str], *,
    setup_wire: str,
    encode: Callable[[str], str],
    decode: Callable[[str], str],
    count: Callable[[str], int] = utf8_bytes,
    unit: str = "utf8_bytes",
    max_wire_bytes: int = 8 * 1024 * 1024,
    request_mode: str = "batch",
) -> dict:
    """Count complete JSON frames, including escaping, setup and delimiters.

    The receiver's decode callable must use the transmitted setup. No chat
    template or model interpretation is implied. Batch sends a single frame;
    reuse sends setup in the first request only; resend sends it every request.
    Reuse assumes retained setup; decoder state is caller-owned in all modes.
    The wire byte limit is per frame.
    """
    if request_mode not in ("batch", "reuse", "resend"):
        raise ValueError("unknown request mode")
    if type(max_wire_bytes) is not int or max_wire_bytes <= 0:
        raise ValueError("max_wire_bytes must be positive")
    if type(setup_wire) is not str:
        raise TypeError("setup_wire must be text")

    def quoted(value: str) -> str:
        if type(value) is not str:
            raise TypeError("frame items must be text")
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    def frame(items, prefix: str) -> tuple[str, int]:
        suffix = "]}"
        size = utf8_bytes(prefix) + utf8_bytes(suffix)
        if size > max_wire_bytes:
            raise ValueError("framed session exceeds wire byte limit")
        parts = []
        for item in items:
            part = quoted(item)
            size += utf8_bytes(part) + bool(parts)
            if size > max_wire_bytes:
                raise ValueError("framed session exceeds wire byte limit")
            parts.append(part)
        return prefix + ",".join(parts) + suffix, size

    def cost(text: str, size: int) -> int:
        value = size if count is utf8_bytes else count(text)
        if type(value) is not int or value < 0:
            raise ValueError("count must return a nonnegative integer")
        return value

    if request_mode != "batch":
        turns = []
        original_total = compressed_total = 0
        original_bytes = compressed_bytes = 0
        exact = True
        first_saving_turn = None
        for index, message in enumerate(messages, 1):
            raw, raw_bytes = frame([message], '{"messages":[')
            send_setup = index == 1 or request_mode == "resend"
            prefix = ('{"grammar":' + quoted(setup_wire) + ',"messages":['
                      if send_setup else '{"messages":[')
            compressed, wire_bytes = frame([encode(message)], prefix)
            received = json.loads(compressed)
            restored = decode(received["messages"][0])
            turn_exact = (restored == message and
                          ("grammar" not in received or received["grammar"] == setup_wire))
            a, b = cost(raw, raw_bytes), cost(compressed, wire_bytes)
            original_total += a
            compressed_total += b
            original_bytes += raw_bytes
            compressed_bytes += wire_bytes
            exact = exact and turn_exact
            if first_saving_turn is None and exact and compressed_total < original_total:
                first_saving_turn = index
            turns.append({"original": a, "encoded": b, "setup_sent": send_setup,
                          "original_wire_utf8_bytes": raw_bytes,
                          "compressed_wire_utf8_bytes": wire_bytes,
                          "exact_roundtrip": turn_exact})
        return {
            "unit": unit, "request_mode": request_mode, "request_count": len(turns),
            "setup_transmissions": sum(turn["setup_sent"] for turn in turns),
            "turns": turns, "original_total": original_total,
            "compressed_total": compressed_total,
            "original_wire_utf8_bytes": original_bytes,
            "compressed_wire_utf8_bytes": compressed_bytes,
            "net_saved": original_total - compressed_total,
            "exact_roundtrip": exact,
            "beneficial": exact and compressed_total < original_total,
            "first_saving_turn": first_saving_turn if exact else None,
        }

    raw, raw_bytes = frame(messages, '{"messages":[')
    compressed, wire_bytes = frame((encode(message) for message in messages),
                                   '{"grammar":' + quoted(setup_wire) + ',"messages":[')
    received = json.loads(compressed)
    exact = (received["grammar"] == setup_wire
             and [decode(item) for item in received["messages"]] == list(messages))

    original_total, compressed_total = cost(raw, raw_bytes), cost(compressed, wire_bytes)
    return {
        "unit": unit, "original_total": original_total,
        "compressed_total": compressed_total,
        "original_wire_utf8_bytes": raw_bytes,
        "compressed_wire_utf8_bytes": wire_bytes,
        "net_saved": original_total - compressed_total,
        "exact_roundtrip": exact,
        "beneficial": exact and compressed_total < original_total,
    }


def measure_session(
    book: RuleBook,
    messages: Sequence[str],
    *,
    count: Callable[[str], int] = utf8_bytes,
    unit: str = "utf8_bytes",
    recovery_messages: Sequence[str] | None = None,
) -> dict:
    """Measure a frozen rulebook, sent once, followed by encoded messages.

Recovery messages are actual caller-supplied retransmissions (one per turn,
empty when absent). A failed exact roundtrip is reported, never counted as
successful merely because the encoded payload is short. Counts are per
message, without transport framing; token callbacks must use unit='tokens'.
The dictionary is the compact export JSON, including its metadata. This is
an offline accounting experiment, not an LLM quality or transport benchmark.
"""
    # Snapshot: peer and sender use the same frozen rules.
    payload = book.export_rules()
    wire = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    peer = RuleBook(auto_adopt=False)
    peer.import_rules(json.loads(wire), merge=False)
    return measure_transformed_session(
        messages, setup_wire=wire, encode=book.encode_with_rules,
        decode=peer.decode_with_rules, count=count, unit=unit,
        recovery_messages=recovery_messages,
    )


def main() -> None:
    """Small reproducible tile/dictionary reuse experiment."""
    book = RuleBook(auto_adopt=False)
    phrase = "please run the regression tests before merging"
    book.declare(phrase, "r1")
    messages = [phrase] * 32
    print(json.dumps({
        "one_turn": measure_session(book, messages[:1]),
        "repeated": measure_session(book, messages),
        "with_recovery": measure_session(
            book, messages, recovery_messages=[phrase] * len(messages)),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
