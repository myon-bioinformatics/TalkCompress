"""Section-level transport efficiency and exact restoration (stdlib core)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from talklib import tokenizer as token_provider


def _ratio(before: int | None, after: int | None) -> float | None:
    if before is None or after is None:
        return None
    if before == 0:
        return 1.0 if after == 0 else None
    return after / before


def compression_xray(
    before_sections: Iterable[str],
    after_sections: Iterable[str],
    *,
    min_retention: float = 0.25,
    tokenizer: str = "none",
    restore: Callable[[str], str | bytes] | None = None,
    bases: Iterable[str | None] | None = None,
) -> dict[str, Any]:
    """Compare aligned original texts and actual transmitted section strings.

    The retention waves are size ratios, not information/meaning measures.
    Compare exact UTF-8 bytes, without stripping or normalizing. With no
    decoder the after text itself is the restoration (identity). Pass bases
    to use RulePeerCodec.apply_update with one receiver snapshot per section
    (None for a full packet), or pass a unary decoder such as CCCC unspell.
    The decoder must use the actual wire and caller-owned receiver state;
    a verified decoder packet for a different original is still a mismatch.

    Low retention alone is never an anomaly. Shadowed sections have both
    low character retention and failed exact restoration. Summary changes
    are not certified as semantic errors or semantic preservation.

    Tokens are optional real exact-wire counts, never estimates; unavailable
    counts and undefined ratios are null. Counts are per section, not additive
    whole-request counts. Include envelopes/setup in the input if measuring
    those costs; shared receiver state is not automatically charged here.
    """
    if isinstance(before_sections, (str, bytes)) or not hasattr(before_sections, "__iter__"):
        raise ValueError("before_sections must be an iterable of strings")
    if isinstance(after_sections, (str, bytes)) or not hasattr(after_sections, "__iter__"):
        raise ValueError("after_sections must be an iterable of strings")
    if type(min_retention) not in (int, float) or not 0 < min_retention <= 1:
        raise ValueError("min_retention must be in (0, 1]")
    if not isinstance(tokenizer, str) or not tokenizer:
        raise ValueError("tokenizer must be a non-empty name")
    if restore is not None and not callable(restore):
        raise ValueError("restore must be callable")

    before = list(before_sections)
    after = list(after_sections)
    if not before or len(before) != len(after):
        raise ValueError("before_sections and after_sections must be non-empty and equal length")
    if any(not isinstance(s, str) for s in before + after):
        raise ValueError("every section must be a string")

    receiver_bases = None
    if bases is not None:
        if restore is not None:
            raise ValueError("choose bases (snapshot codec) or restore (unary decoder), not both")
        if isinstance(bases, (str, bytes)) or not hasattr(bases, "__iter__"):
            raise ValueError("bases must be an iterable of receiver snapshots")
        receiver_bases = list(bases)
        if len(receiver_bases) != len(before) or any(b is not None and type(b) is not str for b in receiver_bases):
            raise ValueError("bases must contain one string or None per section")
        from RulePeerCodec.snapshot_delta import apply_update

    count, tokenizer_error = token_provider.load_counter(tokenizer, exact_wire=True)
    provenance = None
    if count is not None:
        try:
            provenance = token_provider.tokenizer_provenance(tokenizer)
        except Exception as exc:  # optional backend metadata
            count = None
            tokenizer_error = f"{type(exc).__name__}: {exc}"

    sections: list[dict[str, Any]] = []
    low_retention_sections: list[int] = []
    shadowed_sections: list[int] = []
    mismatch_sections: list[int] = []
    for idx, (original, wire) in enumerate(zip(before, after)):
        original_bytes, wire_bytes = original.encode("utf-8"), wire.encode("utf-8")
        b_tokens = a_tokens = None
        token_error = tokenizer_error
        if count is not None:
            try:
                b_tokens, a_tokens = count(original), count(wire)
            except Exception as exc:  # optional backend measurement
                b_tokens = a_tokens = None
                token_error = f"{type(exc).__name__}: {exc}"

        restoration_error = None
        try:
            if receiver_bases is not None:
                restored = apply_update(receiver_bases[idx], wire)
            else:
                restored = wire if restore is None else restore(wire)
            if isinstance(restored, str):
                restored = restored.encode("utf-8")
            if not isinstance(restored, bytes):
                raise TypeError("restore must return str or bytes")
            exact = restored == original_bytes
            status = ("identical" if restore is None and receiver_bases is None else "verified") if exact else "mismatch"
        except (ValueError, TypeError) as exc:
            exact = False
            status = "decode_error"
            restoration_error = f"{type(exc).__name__}: {exc}"

        char_ratio = _ratio(len(original), len(wire))
        low = char_ratio is not None and char_ratio < min_retention
        if low:
            low_retention_sections.append(idx)
        if not exact:
            mismatch_sections.append(idx)
            if low:
                shadowed_sections.append(idx)

        sections.append({
            "index": idx,
            "before": {"characters": len(original), "utf8_bytes": len(original_bytes), "tokens": b_tokens},
            "after": {"characters": len(wire), "utf8_bytes": len(wire_bytes), "tokens": a_tokens},
            "character_retention": char_ratio,
            "utf8_retention": _ratio(len(original_bytes), len(wire_bytes)),
            "token_retention": _ratio(b_tokens, a_tokens),
            "token_error": token_error,
            "exact_restoration": exact,
            "restoration_status": status,
            "restoration_error": restoration_error,
        })

    return {
        "anomaly_detected": bool(mismatch_sections),
        "complete_restoration": not mismatch_sections,
        "retention_wave": [s["character_retention"] for s in sections],
        "utf8_retention_wave": [s["utf8_retention"] for s in sections],
        "token_retention_wave": [s["token_retention"] for s in sections],
        # Zero is exact; one is mismatch or decoder rejection. Unlike size
        # waves this is derived from strict evidence, not a signal heuristic.
        "integrity_wave": [int(not s["exact_restoration"]) for s in sections],
        "low_retention_sections": low_retention_sections,
        "shadowed_sections": shadowed_sections,
        "mismatch_sections": mismatch_sections,
        "min_retention": float(min_retention),
        "tokenizer": tokenizer,
        "tokenizer_exact_wire": True,
        "tokenizer_provenance": provenance,
        "tokenizer_error": tokenizer_error,
        "sections": sections,
    }
