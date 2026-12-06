"""Opt-in experiment: role-differentiated brackets modelled on code syntax.

Builds on ``bracket_chunk.chunks`` (NFC-normalised).  Applied to compressed
MorphoGrammarMinimal output; baseline is the unchanged output (lowercase variant A).

* ``P1``   — call form ``prep(obj)``: ``in(Zürich)``
* ``P1m``  — ``P1`` only for multi-word objects, single words untouched
* ``P2``   — ``prep(obj)``, multi-word noun phrase as variable ``prep({a b})``
* ``P3«»`` / ``P3‹›`` — object as variable ``prep«obj»``; ``m`` = multi-word only
* ``Q「」`` / ``Q""`` — quoted literals ``“…”`` / ``"…"`` rewritten as ``「…」`` / ``"…"``

Usage::

    uv run python -m talklib.bracket_roles --corpus tests/fixtures/pd_corpus [--json]
"""

from __future__ import annotations

import argparse, json, re, unicodedata
from pathlib import Path
from typing import Callable

from . import bracket_chunk as bc
from . import corpus as text_corpus


_QUOTE_RE = re.compile(r"[\"“]([^\"“”\n]*)[\"”]")


def _fmt(variant: str, inner: str) -> str | None:
    if variant not in VARIANTS[:7]:
        raise ValueError(f"unknown variant {variant!r}")
    multi = " " in inner
    if variant.endswith("m") and not multi:
        return None
    if variant.startswith("P1"):
        return f"({inner})"
    if variant == "P2":
        return f"({{{inner}}})" if multi else f"({inner})"
    return variant[2] + inner + variant[3]


def apply(text: str, variant: str) -> str:
    """Rewrite ``text`` (NFC) per ``variant``; unknown variants raise."""
    text = unicodedata.normalize("NFC", text)
    if variant.startswith("Q"):
        if variant not in ('Q「」', 'Q""'):
            raise ValueError(f"unknown variant {variant!r}")
        left, right = variant[1], variant[2]
        return _QUOTE_RE.sub(lambda m: left + m.group(1) + right, text)
    parts: list[str] = []
    last = 0
    for prep_end, _s, end, inner in bc.chunks(text):
        rep = _fmt(variant, inner)
        if rep is None:
            continue
        parts.append(text[last:prep_end] + rep)
        last = end
    parts.append(text[last:])
    return "".join(parts)


VARIANTS = ("P1", "P1m", "P2", "P3«»", "P3‹›", "P3«»m", "P3‹›m", "Q「」", 'Q""')


def measure(texts: dict[str, str], compress: Callable[[str], str], count: Callable[[str], int]) -> dict[str, dict[str, int]]:
    rows: dict[str, dict[str, int]] = {}
    for name in sorted(texts):
        comp = unicodedata.normalize("NFC", compress(texts[name]))
        for key, s in [("A", comp)] + [(v, apply(comp, v)) for v in VARIANTS]:
            r = rows.setdefault(key, {"tokens": 0, "bytes": 0})
            r["tokens"] += count(s)
            r["bytes"] += len(s.encode("utf-8"))
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    from talklib import tokenizer

    from MorphoGrammarMinimal import morpho_grammar_minimal as mz
    count = tokenizer.tiktoken_counter("o200k_base", leading_space=False)
    rows = measure(text_corpus.load_text_corpus(args.corpus), mz.compress, count)
    if args.json:
        print(json.dumps(rows, indent=1, ensure_ascii=False))
        return 0
    base = rows["A"]
    for k, v in rows.items():
        dt, db = v["tokens"] - base["tokens"], v["bytes"] - base["bytes"]
        print(f"{k}: tokens={v['tokens']} ({dt:+d}, {dt / base['tokens']:+.1%}) bytes={v['bytes']} ({db:+d})")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
