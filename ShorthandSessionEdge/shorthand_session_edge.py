#!/usr/bin/env python3
"""ShorthandSessionEdge (C): slang / abbreviation / emoji / session conventions (layer 3).

Also owns filler stripping, UNIQUE_COMPACT (ascertain→ascrt etc.),
same-language EN contractions (``I will``→``I'll``), spelled EN number
words → digits (``three``→``3``), and the agreed-convention ledger
(``ShorthandSessionEdge/ledger/conventions.json`` — under/below→下, furniture table→机/桌, デコボコ→凹凸, …;
ambiguity gate for wavy conjunction shortenings).
"""

from __future__ import annotations

import argparse, importlib.util, json, re, sys, unicodedata
from pathlib import Path
from functools import lru_cache
# ⚡ compiled once per pattern: these loops build more patterns than re's own cache keeps (512),
# so re.sub / re.search recompiled on almost every call (95% of the pipeline's time)
_rx = lru_cache(maxsize=8192)(re.compile)

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from shared.ledger import apply_ledger_lex  # noqa: E402
from shared import unicode_boundary  # noqa: E402
_MARK_CLASS = unicode_boundary.mark_pattern()
from shared.lex_policy import (  # noqa: E402
    apply_en_contractions,
    apply_spelled_numbers,
    apply_unique_readings,
    strip_fillers,
)


@lru_cache(maxsize=None)
def _json_structure():
    """📜 Ironmate's JSON/TOON reader, pinned in vendor.lock.json (codec beside it in vendor/ironmate/toon_format)."""
    path = _ROOT / "vendor/ironmate/ironlib/json_structure.py"
    spec = importlib.util.spec_from_file_location("talkcompress_json_structure", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_toon(path: Path):
    return _json_structure().parse_toon(path.read_text(encoding="utf-8"))


# 📜 default_map.toon is the original: one OnTautoLogy concept corpus (ontautology-concepts/1). Each concept row
# (id, section, note) hangs its names off the id: 英名 / 和名 are phrases, 略語 is the short form they become.
# Rows with a section are DEFAULT_MAP in file order; packs/*.toon switch further phrases on by name.
def _phrase_maps(corpus: dict) -> tuple[dict[str, str], dict[str, str]]:
    """(every phrase → its concept's 略語, DEFAULT_MAP) from the concept corpus."""
    shorts: dict[str, str] = {}
    default: dict[str, str] = {}
    for concept in corpus["concepts"]:
        names = [name.split(":", 1) for name in corpus["names"][concept["id"]]]
        short = next(form for kind, form in names if kind == "略語")
        for kind, phrase in names:
            if kind in ("英名", "和名"):
                shorts[phrase] = short
                if concept["section"]:
                    default[phrase] = short
    return shorts, default


_SHORT, DEFAULT_MAP = _phrase_maps(_read_toon(Path(__file__).resolve().parent / "default_map.toon"))

_HEREAFTER_RE = re.compile(
    r"(?i)^\s*(?:hereafter|以降)\s+(.+?)\s*=\s*(.+?)\s*$"
)
_THEREFORE_RE = re.compile(
    r"^\s*∴\s*(.+?)\s*=\s*(.+?)\s*$"
)


def _norm_phrase(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())



_PACKS_DIR = Path(__file__).resolve().parent / "packs"


def list_packs() -> list[str]:
    """Built-in pack names (stem of 📜 TOON files under packs/)."""
    if not _PACKS_DIR.is_dir():
        return []
    return sorted(p.stem for p in _PACKS_DIR.glob("*.toon"))


def load_pack(name: str) -> dict[str, str]:
    """Load a domain pack by name (``dev``, ``mcp``, ...) or a path to a pack ``.toon``.

    A pack lists phrases (rows of ``phrases``); each becomes its concept's 略語 in default_map.toon.
    Returns a flat long→short map in the pack's order.
    """
    candidate = Path(name)
    if candidate.suffix == ".toon" and candidate.is_file():
        path = candidate
    else:
        path = _PACKS_DIR / f"{name}.toon"
        if not path.is_file():
            raise FileNotFoundError(f"unknown shorthand pack: {name} (looked in {_PACKS_DIR})")
    rows = _read_toon(path)["phrases"]
    unknown = [row["phrase"] for row in rows if row["phrase"] not in _SHORT]
    if unknown:
        raise ValueError(f"pack {name} names phrases no concept in default_map.toon has: {unknown}")
    return {row["phrase"]: _SHORT[row["phrase"]] for row in rows}


def merge_packs(names: list[str]) -> dict[str, str]:
    """Merge packs in order; later packs override earlier keys."""
    merged: dict[str, str] = {}
    for name in names:
        merged.update(load_pack(name))
    return merged


class Session:
    """Mutable session conventions + lexicon."""

    def __init__(self, base: dict[str, str] | None = None) -> None:
        self.map: dict[str, str] = dict(base or DEFAULT_MAP)
        self.conventions: dict[str, str] = {}  # long → short declared this session

    @property
    def effective(self) -> dict[str, str]:
        m = dict(self.map)
        m.update(self.conventions)
        return m

    def declare(self, long_form: str, short_form: str) -> None:
        self.conventions[_norm_phrase(long_form)] = short_form.strip()

    def ingest_line(self, line: str) -> bool:
        """If line is a hereafter / ∴ declaration, record and return True."""
        for pat in (_HEREAFTER_RE, _THEREFORE_RE):
            m = pat.match(line)
            if m:
                self.declare(m.group(1), m.group(2))
                return True
        return False

    def merge_lexicon(self, mapping: dict[str, str]) -> None:
        """Merge an extra lexicon into the session map (extra keys override defaults)."""
        for k, v in mapping.items():
            self.map[_norm_phrase(str(k))] = str(v)

    def load_lexicon(self, path: str | Path) -> None:
        """Load extra lexicon JSON: flat {long: short} or {\"map\": {...}}."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(data, dict) and "map" in data and isinstance(data["map"], dict):
            self.merge_lexicon(data["map"])
        elif isinstance(data, dict):
            # ignore convention-only files that only have "conventions"
            payload = {k: v for k, v in data.items() if k != "conventions"}
            if payload:
                self.merge_lexicon(payload)

    def load_packs(self, names: list[str]) -> None:
        """Merge domain packs (``dev``, ``mcp``, ...) into the session map."""
        self.merge_lexicon(merge_packs(names))

    def save(self, path: str | Path) -> None:

        Path(path).write_text(
            json.dumps({"conventions": self.conventions}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def load(self, path: str | Path) -> None:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        conv = data.get("conventions") or data
        if isinstance(conv, dict):
            for k, v in conv.items():
                if k == "map":
                    continue
                self.conventions[_norm_phrase(str(k))] = str(v)

    def export_lexicon(self) -> dict:
        """Dump effective map (base + conventions) for serialization."""
        return {
            "map": dict(self.effective),
            "conventions": dict(self.conventions),
        }

    def export_lexicon_to(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps(self.export_lexicon(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


def compress(
    text: str,
    mapping: dict[str, str] | None = None,
    session: Session | None = None,
    *,
    ledger: bool = True,
    prefer_precision: bool = False,
) -> str:
    """Apply conventions then lexicon; longest-match first. Declaration lines are consumed.

    When ``ledger`` is True (default), apply C-owned agreed lex from
    ``ShorthandSessionEdge/ledger/conventions.json`` (under→下, table→机, 凹凸, …).

    ``prefer_precision`` (C ambiguity gate): keep longer conjunctions such as
    ``moreover`` instead of wavy shorts like ``also``.
    """
    if session is not None:
        sess = session
        if mapping is not None:
            sess.map.update({_norm_phrase(k): v for k, v in mapping.items()})
    elif mapping is not None:
        sess = Session(mapping)
    else:
        sess = Session()

    # keepends: CRLF, U+2028 and a trailing newline survive as written
    lines = text.splitlines(keepends=True) or [text]
    kept: list[str] = []
    for raw in lines:
        line = raw.rstrip("\r\n\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")
        end = raw[len(line) :]
        if sess.ingest_line(line):
            continue
        # Same-lang abbrev: 私は will → I'll (before lexicon map)
        line_out = apply_en_contractions(line)
        line_out = strip_fillers(_apply_map(line_out, sess.effective))
        # UNIQUE_READINGS + UNIQUE_COMPACT (C ownership): find out → ascrt
        line_out = apply_unique_readings(line_out, compact=True)
        line_out = apply_spelled_numbers(line_out)
        # Agreed lex ledger (C): under/below→下, デコボコ→凹凸, …
        if ledger:
            line_out = apply_ledger_lex(
                line_out, apply_layer="C", prefer_precision=prefer_precision
            )
        kept.append(line_out + end)
    return "".join(kept)


def _apply_map(text: str, m: dict[str, str]) -> str:
    items = sorted(m.items(), key=lambda kv: len(kv[0]), reverse=True)
    out = text
    for long, short in items:
        if not long:
            continue
        if not long.isascii():
            # Latin edges word-bounded like expand (señor ∌ señora); kana/CJK stay substrings.
            out = _rx(unicode_boundary.nonascii_word_pattern(long)).sub(lambda _m, _s=short: _s, out)
            continue
        pat = _rx(_ascii_phrase_pattern(long), re.IGNORECASE)
        # literal replacement: a short such as ``C:\new`` or ``\g<0>`` is not a template
        out = pat.sub(lambda _m, _s=short: _s, out)
    return out


# Farewell-style phrases: only as a standalone utterance, not mid-clause
# ("to see you" / "see your" must not become "cu" / "cur").
_UTTERANCE_ONLY: frozenset[str] = frozenset({"see you"})


def _ascii_phrase_pattern(long: str) -> str:
    """Add the shorthand-specific standalone farewell restriction."""
    pat = unicode_boundary.ascii_apostrophe_word_pattern(long)
    if long.lower() in _UTTERANCE_ONLY:
        pat = r"(?<![\w'’] )" + pat
    return pat


def expand(text: str, mapping: dict[str, str] | None = None, session: Session | None = None) -> str:
    sess = session or Session()
    if mapping is not None:
        for k, v in mapping.items():
            sess.map[_norm_phrase(k)] = v
    m = sess.effective
    inv: dict[str, str] = {}
    for long, short in sorted(m.items(), key=lambda kv: len(kv[0])):
        inv[short] = long
    # NFC: an NFD accent (Př = P + r + U+030C) must not expose a bare short (Pr).
    out = unicodedata.normalize("NFC", text)
    for short, long in sorted(inv.items(), key=lambda kv: len(kv[0]), reverse=True):
        if not short:
            continue
        if not short.isascii():
            # Latin edges are word-bounded (séc ∌ sécheresse); kana/CJK stay substrings.
            out = _rx(unicode_boundary.nonascii_word_pattern(short)).sub(lambda _m, _l=long: _l, out)
        else:
            pat = unicode_boundary.ascii_apostrophe_word_pattern(short)
            out = _rx(pat).sub(lambda _m, _l=long: _l, out)
            if short.lower() != short:
                out = _rx(pat, re.IGNORECASE).sub(lambda _m, _l=long: _l, out)
    return out



def suggest_hereafter(text: str, *, min_count: int = 2) -> list[dict[str, str | int]]:
    """Heuristic: detect repeated multi-word / CJK phrases and propose hereafter lines.

    Criteria: ≥ ``min_count`` occurrences; phrase is ≥2 whitespace-separated words
    OR a CJK run of length ≥4. Does not auto-apply.
    Returns list of {long, short, count, line} where line is ``hereafter LONG = SHORT``.
    """
    from collections import Counter

    # Scan lowercased sliding windows of 2–4 tokens.
    lowered = text.lower()
    # Combining marks stay in the token: "İ".lower() is i + U+0307, which NFC
    # cannot recompose, so İstanbul must not split into "i stanbul".
    latin_tokens = re.findall(
        r"(?:[^\W_\u3040-\u30ff\u3400-\u9fff]|" + _MARK_CLASS + r"|')+",
        unicodedata.normalize("NFC", lowered),
    )
    candidates: Counter[str] = Counter()
    for n in (2, 3, 4):
        for i in range(len(latin_tokens) - n + 1):
            phrase = " ".join(latin_tokens[i : i + n])
            if len(phrase) < 5:
                continue
            candidates[phrase] += 1
    # CJK runs ≥4 chars appearing ≥min_count
    for m in re.finditer(r"[぀-ヿ㐀-鿿]{4,}", text):
        candidates[m.group(0)] += 1

    # Recount properly for CJK (finditer already counted once per occurrence — OK)
    # For latin ngrams, Counter above already tallied sliding windows.
    suggestions: list[dict[str, str | int]] = []
    used_shorts: set[str] = set()
    for phrase, count in candidates.most_common(40):
        if count < min_count:
            continue
        # Prefer true multi-word or long CJK
        is_cjk = bool(re.search(r"[぀-ヿ㐀-鿿]", phrase))
        if not is_cjk and len(phrase.split()) < 2:
            continue
        if is_cjk and len(phrase) < 4:
            continue
        # Build a short acronym-ish form
        if is_cjk:
            short = phrase[:2]
        else:
            parts = phrase.split()
            short = "".join(p[0] for p in parts if p).upper()
            if len(short) < 2:
                short = phrase[:3]
        base = short
        i = 2
        while short in used_shorts:
            short = f"{base}{i}"
            i += 1
        used_shorts.add(short)
        line = f"hereafter {phrase} = {short}"
        suggestions.append({"long": phrase, "short": short, "count": count, "line": line})
    return suggestions


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="ShorthandSessionEdge: layer-3 human shorthand")
    p.add_argument("mode", nargs="?", default="compress", choices=("compress", "expand", "suggest"))
    p.add_argument("--text", help="input; else stdin")
    p.add_argument("--state", help="JSON file for session conventions (read+write on compress)")
    p.add_argument("--lexicon", help="extra lexicon JSON to merge into session map")
    p.add_argument(
        "--pack",
        action="append",
        default=None,
        dest="pack",
        help="domain pack name under packs/ (repeatable: chat, dev, mcp)",
    )
    p.add_argument("--export-lexicon", dest="export_lexicon", help="write effective map JSON to PATH")
    p.add_argument(
        "--apply-suggestions",
        action="store_true",
        help="with suggest/compress: declare suggested hereafter conventions into session",
    )
    p.add_argument(
        "--no-ledger",
        action="store_true",
        help="skip C ledger lex replacements (下/机/凹凸 …)",
    )
    p.add_argument(
        "--prefer-precision",
        action="store_true",
        help="C ambiguity gate: keep moreover/therefore/… instead of also/so/…",
    )
    args = p.parse_args(argv)
    text = args.text if args.text is not None else sys.stdin.read()
    sess = Session()
    if args.pack:
        sess.load_packs(args.pack)
    if args.lexicon:
        sess.load_lexicon(args.lexicon)
    if args.state and Path(args.state).exists():
        sess.load(args.state)

    if args.mode == "suggest":
        suggestions = suggest_hereafter(text)
        if args.apply_suggestions:
            for s in suggestions:
                sess.declare(str(s["long"]), str(s["short"]))
            if args.state:
                sess.save(args.state)
        for s in suggestions:
            print(s["line"])
        if args.export_lexicon:
            sess.export_lexicon_to(args.export_lexicon)
        return 0

    if args.apply_suggestions:
        for s in suggest_hereafter(text):
            sess.declare(str(s["long"]), str(s["short"]))

    if args.mode == "compress":
        out = compress(
            text,
            session=sess,
            ledger=not args.no_ledger,
            prefer_precision=args.prefer_precision,
        )
        if args.state:
            sess.save(args.state)
        # compress now keeps the input's trailing newline; do not double it
        print(out, end="" if out.endswith("\n") else "\n")
    else:
        out = expand(text, session=sess)
        print(out, end="" if out.endswith("\n") else "\n")
    if args.export_lexicon:
        sess.export_lexicon_to(args.export_lexicon)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
