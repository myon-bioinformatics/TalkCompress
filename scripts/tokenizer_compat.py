"""Tokenizer agreement / compatibility reports (build-time / CI only).

Primary scoring of the matrix is o200k_base (scripts/tense_matrix.py). This
script adds two reporting layers; neither changes any winner:

* ``--agreement``: stdlib ``token_cost_heuristic.estimate_tokens`` vs o200k_base on the
  fixed sample (fixtures/token_agreement_sample.json) and on every matrix string
  (EN source, EN cheapest baseline, adopted / best form). Prints exact-match rate
  and winner-flip count (cells whose adopt/EN verdict differs when the stdlib
  estimate replaces o200k). The yardstick for eventually dropping tiktoken; the
  stdlib path is a deliberately tokenizer-independent measure.
* ``--compat``: per adopted cell, which pinned tokenizers the winner strictly
  beats EN's cheapest spelling on (tokens, then utf8). Optional HF tokenizers are
  downloaded once into ~/.cache/talkcompress/tokenizers; offline → skipped.
  Losing on some tokenizer is recorded, not disqualifying.

    uv run python scripts/tokenizer_compat.py --agreement
    uv run python scripts/tokenizer_compat.py --compat     # rewrites docs/tokenizer-compat.toon
    python -S scripts/tokenizer_compat.py --render-report > /tmp/tokenizer-compat.md
"""

from __future__ import annotations

import argparse, json, sys
from collections import Counter; from concurrent.futures import ThreadPoolExecutor; from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import tense_matrix as tm  # noqa: E402
from talklib import tokenizer
from shared import json_structure

SAMPLE_PATH = ROOT / "SentenceCalibratedMosaic/fixtures/token_agreement_sample.json"
COMPAT_REPORT = ROOT / "docs/tokenizer-compat.toon"

def read_report():
    return json_structure().parse_toon(COMPAT_REPORT.read_bytes())

def _report_cells() -> list[dict]:
    return tm.read_report()["cells"]


def agreement() -> dict:
    from TokenCostHeuristic.token_cost_heuristic import estimate_tokens as est
    o = tm.o200k_tokens
    est_sp = lambda s: est(" " + s)  # noqa: E731  same mid-sentence framing
    sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))["sample"]
    cells = _report_cells()
    strings = sorted({s for c in cells if "best" in c
                      for s in (c["src"], c.get("en_best", c["src"]), c["best"])} | {c["src"] for c in cells})
    exact = lambda xs: sum(est_sp(s) == o(s) for s in xs)  # noqa: E731
    flips = []
    for c in cells:
        if "best" not in c or c["status"] not in ("adopt", "reject"):
            continue
        if c.get("parity_verb") is not None and c["status"] == "reject":
            continue
        a, b = tm.beats_english(c["best"], c["src"], o), tm.beats_english(c["best"], c["src"], est_sp)
        if a != b:
            flips.append(c["src"])
    return {
        "sample_n": len(sample), "sample_exact": exact(sample),
        "matrix_n": len(strings), "matrix_exact": exact(strings),
        "cells_judged": sum(1 for c in cells if "best" in c), "winner_flips": len(flips),
        "flip_examples": flips[:10],
    }


def load_tokenizers() -> tuple[dict, dict]:
    """name -> counter; name -> skip reason. HF loads in parallel; failures skip."""
    toks, skipped = {}, {}
    for n in tokenizer.TIKTOKEN:
        count, reason = tokenizer.load_counter(n)
        if count is None:
            raise RuntimeError(f"required tokenizer {n} unavailable: {reason}")
        toks[n] = count
    with ThreadPoolExecutor(max_workers=len(tokenizer.HF_TOKENIZERS)) as ex:
        futs = {n: ex.submit(tokenizer.load_counter, n) for n in tokenizer.HF_TOKENIZERS}
        for n, f in futs.items():
            count, reason = f.result()
            if count is None:
                skipped[n] = reason
            else:
                toks[n] = count
    return toks, skipped


def compat() -> dict:
    toks, skipped = load_tokenizers()
    names = list(toks)
    entries = json.loads(tm.BANK_PATH.read_text(encoding="utf-8"))["entries"]
    rows, counts, cats = [], Counter(), Counter()
    for e in entries:
        src, to = e["from"][0], e["to"]
        won = [n for n in names if tm.beats_english(to, src, toks[n])]
        counts.update(won)
        cat = "all" if len(won) == len(names) else "none" if not won else (
            "o200k only" if won == ["o200k_base"] else f"{len(won)}/{len(names)}")
        cats[cat] += 1
        rows.append({"id": e["id"], "src": src, "to": to, "lang": e["lang"], "beats_en_on": won, "category": cat})
    pins = {}
    for n in names:
        source = tokenizer.tokenizer_provenance(n)
        if n in tokenizer.TIKTOKEN:
            pins[n] = {"kind": "tiktoken", "version": source["tiktoken"]}
        else:
            pins[n] = {"kind": "hf", "repo": source["repo"], "revision": source["revision"]}
    return {"tokenizers": pins, "skipped": skipped, "adopted": len(rows),
            "beats_en_count": {n: counts[n] for n in names}, "categories": dict(cats.most_common()), "cells": rows}


def compat_md(d: dict) -> str:
    out = ["# トークナイザー互換レポート（report-only）", "",
           "採点は o200k_base。各採用セルの勝者が英語の最安形（短縮形含む）に (tokens, utf8) で厳密に勝つトークナイザーを記録。負けても不採用にはしない。", "",
           "生成: `uv run python scripts/tokenizer_compat.py --compat`", "", "| tokenizer | pin | 勝ち | / 採用 |", "|---|---|---|---|"]
    for n, p in d["tokenizers"].items():
        pin = p.get("revision", p.get("version"))
        out.append(f"| {n} | {p.get('repo', 'tiktoken')}@{pin[:12]} | {d['beats_en_count'][n]} | {d['adopted']} |")
    if d["skipped"]:
        out += ["", "スキップ: " + ", ".join(d["skipped"])]
    out += ["", "| 区分 | セル数 |", "|---|---|", *[f"| {k} | {v} |" for k, v in d["categories"].items()], ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agreement", action="store_true")
    ap.add_argument("--compat", action="store_true")
    ap.add_argument("--render-report", action="store_true", help="render the committed report without measuring")
    a = ap.parse_args(argv)
    if a.render_report and (a.agreement or a.compat):
        ap.error("--render-report is read-only and cannot be combined with measuring")
    if a.render_report:
        print(compat_md(read_report()), end="")
        return 0
    if a.agreement:
        r = agreement()
        print(f"stdlib vs o200k_base: sample exact {r['sample_exact']}/{r['sample_n']} "
              f"({r['sample_exact'] / r['sample_n']:.1%}), matrix exact {r['matrix_exact']}/{r['matrix_n']} "
              f"({r['matrix_exact'] / r['matrix_n']:.1%}), winner flips {r['winner_flips']}/{r['cells_judged']}")
        print("flip examples:", r["flip_examples"])
    if a.compat:
        d = compat()
        COMPAT_REPORT.write_text(json_structure().dump_toon(d), encoding="utf-8")
        print(compat_md(d))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
