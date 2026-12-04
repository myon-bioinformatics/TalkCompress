"""括弧表記の opt-in 実験（talklib/bracket_chunk.py / bracket_roles.py）。

- bracket_chunk: Opt-in bracket-chunk experiment (talklib/bracket_chunk.py).
- bracket_roles: Role-differentiated bracket experiment (talklib/bracket_roles.py).
"""

from __future__ import annotations

import unicodedata
import subprocess
import sys
from pathlib import Path

from talklib import bracket_chunk as bc, bracket_roles as br

import pytest


# ──── bracket_chunk ───────────────────────────────────────────────

"""Opt-in bracket-chunk experiment (talklib/bracket_chunk.py)."""


ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests/fixtures/pd_corpus"
CORPUS_ARGS = ["--corpus", str(CORPUS)]


def test_canonical_imports_do_not_register_legacy_names():
    assert br.bc is bc
    subprocess.run(
        [sys.executable, "-S", "-c",
         "import sys; from talklib import bracket_chunk, bracket_roles; "
         "assert bracket_roles.bc is bracket_chunk; "
         "assert 'bracket_chunk' not in sys.modules; "
         "assert 'bracket_roles' not in sys.modules; "
         "assert 'scripts.bracket_chunk' not in sys.modules; "
         "assert 'scripts.bracket_roles' not in sys.modules"],
        cwd=ROOT, check=True,
    )


def test_wrap_forms():
    s = "in possession of good fortune, must"
    assert bc.wrap(s, "()") == "in(possession) of(good fortune), must"
    assert bc.wrap(s, "[]", "space") == "in [possession] of [good fortune], must"
    assert bc.wrap("go to the store.", "「」", "keep", True) == "go to「store」."
    assert bc.wrap("go to the store.", "()", "none", True) == "go to store."
    assert bc.wrap("go to the store.", "()") == "go to(the store)."


def test_wrap_rejects_unknown_form():
    with pytest.raises(ValueError):
        bc.wrap("x", "()", "bogus")


def test_chunks_stop_and_skip():
    assert bc.chunks("said to him one day") == []
    assert bc.chunks("for Mrs. Long") == []
    assert bc.chunks("of ça truth") == []
    assert bc.chunks("of fooça") == []
    assert bc.chunks("of a b c d e") == []
    assert [c[3] for c in bc.chunks("of a b c, x")] == ["a b c"]
    assert [c[3] for c in bc.chunks("in want of wife")] == ["want", "wife"]
    assert bc.chunks("of") == [] and bc.chunks("") == []


def test_measure_and_corpus():
    texts = {"x.txt": "go to the store."}
    res = bc.measure(texts, lambda t: t.replace(" the", ""), len)
    rows = res["rows"]
    assert rows["comp:base"]["tokens"] == len("go to store.")
    assert rows["comp:keep()"]["tokens"] == len("go to(store).")
    assert rows["raw:keep「」"]["bytes"] == len("go to「store」.".encode())
    assert res["chunks_comp"] == 1 and res["chunks_raw"] == 1
    assert res["merge"]["()"] == {"extra_tokens": 3, "samples": 3}
    corpus = bc.load_corpus(CORPUS)
    assert len(corpus) >= 40


def test_main_runs(capsys):
    pytest.importorskip("tiktoken")
    assert bc.main(CORPUS_ARGS) == 0
    assert "comp:base" in capsys.readouterr().out
    assert bc.main([*CORPUS_ARGS, "--json"]) == 0
    assert '"rows"' in capsys.readouterr().out


@pytest.mark.parametrize(
    "src",
    ["in Zu\u0308rich", "to the cafe\u0301", "of Malmo\u0308 now", "for nin\u0303o", "in Cre\u0300me", "of Sa\u0303o Paulo"],
)
def test_nfd_accents_not_split(src):
    import unicodedata

    nfc = unicodedata.normalize("NFC", src)
    out = bc.wrap(src, "()")
    assert out == bc.wrap(nfc, "()") and unicodedata.is_normalized("NFC", out)
    assert all(not unicodedata.combining(out[e]) for _p, _s, e, _i in bc.chunks(src) if e < len(out))
    assert bc.chunks("in Zu\u0308rich") == [] and bc.chunks("to cafe\u0301") == []
    assert bc.wrap("in Zu\u0308rich", "()") == "in Zürich"
    assert bc.wrap("in Gödel", "()") == "in Gödel" and bc.wrap("in café", "()") == "in café"


def test_chunk_boundaries():
    assert bc.chunks("of a b c d, x") == []
    assert [c[3] for c in bc.chunks("of a b c, x")] == ["a b c"]
    assert [c[3] for c in bc.chunks("for Paris.")] == ["Paris"]
    assert bc.chunks("for Mrs.") == [] and bc.chunks("for Dr.") == []
    assert [c[3] for c in bc.chunks("for paris.")] == ["paris"]
    assert bc.wrap("of a  b", "()") == "of(a)  b"


# ──── bracket_roles ───────────────────────────────────────────────

"""Role-differentiated bracket experiment (talklib/bracket_roles.py)."""


S = "in possession of good fortune, for Paris, must"


@pytest.mark.parametrize(
    ("variant", "out"),
    [
        ("P1", "in(possession) of(good fortune), for(Paris), must"),
        ("P1m", "in possession of(good fortune), for Paris, must"),
        ("P2", "in(possession) of({good fortune}), for(Paris), must"),
        ("P3«»", "in«possession» of«good fortune», for«Paris», must"),
        ("P3‹›", "in‹possession› of‹good fortune›, for‹Paris›, must"),
        ("P3«»m", "in possession of«good fortune», for Paris, must"),
        ("P3‹›m", "in possession of‹good fortune›, for Paris, must"),
    ],
)
def test_variants(variant, out):
    assert br.apply(S, variant) == out


def test_quotes_and_unknown():
    assert br.apply('he said “go now” and "stay"', "Q「」") == "he said 「go now」 and 「stay」"
    assert br.apply("he said “go”", 'Q""') == 'he said "go"'
    for bad in ("P9", "Qxx", "P1x"):
        with pytest.raises(ValueError):
            br.apply("in good fortune", bad)


def test_nfc_safe():
    src = "in Zu\u0308rich for Paris, now"
    out = br.apply(src, "P1")
    assert out == "in Zürich for(Paris), now" and unicodedata.is_normalized("NFC", out)
    assert br.apply("in cafe\u0301 x", "P3«»") == "in café x"


def test_measure_and_main(capsys):
    rows = br.measure({"x.txt": "go to the store."}, lambda t: t.replace(" the", ""), len)
    assert rows["A"] == {"tokens": len("go to store."), "bytes": len("go to store.")}
    assert rows["P1"]["tokens"] == len("go to(store).")
    assert rows["P3«»"]["bytes"] == len("go to«store».".encode())
    assert rows["P1m"] == rows["A"]
    pytest.importorskip("tiktoken")
    assert br.main(CORPUS_ARGS) == 0 and "P2:" in capsys.readouterr().out
    assert br.main([*CORPUS_ARGS, "--json"]) == 0 and '"A"' in capsys.readouterr().out


def test_noun_and_quote_experiments_share_canonical_morpho():
    from MorphoGrammarMinimal import morpho_grammar_minimal as morpho
    from scripts import noun_case, quote_roundtrip

    assert noun_case.morpho is quote_roundtrip.morpho is morpho
    subprocess.run(
        [sys.executable, "-S", "-c",
         "import sys; from scripts import noun_case, quote_roundtrip; "
         "assert noun_case.morpho is quote_roundtrip.morpho; "
         "assert 'morpho_grammar_minimal' not in sys.modules; "
         "assert 'noun_case' not in sys.modules and 'quote_roundtrip' not in sys.modules"],
        cwd=ROOT, check=True,
    )


def test_explicit_corpus_outside_checkout(tmp_path, monkeypatch):
    corpus = tmp_path / "日本語 corpus"
    corpus.mkdir()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="empty corpus"):
        bc.load_corpus(corpus)
    with pytest.raises(FileNotFoundError):
        bc.load_corpus(tmp_path / "missing")
    (corpus / "sample.txt").write_text("go to the store.", encoding="utf-8")
    assert bc.load_corpus(corpus) == {"sample.txt": "go to the store."}
    assert bc.wrap("go to the store.", "()") == "go to(the store)."
    assert br.apply("in good fortune", "P1") == "in(good fortune)"


def test_old_bracket_entry_files_are_removed():
    assert not (ROOT / "scripts/bracket_chunk.py").exists()
    assert not (ROOT / "scripts/bracket_roles.py").exists()
    assert (ROOT / "talklib/bracket_chunk.py").is_file()
    assert (ROOT / "talklib/bracket_roles.py").is_file()
