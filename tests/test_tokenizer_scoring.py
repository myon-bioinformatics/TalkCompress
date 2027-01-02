"""o200k_base build-time scoring, runtime independence, agreement + compat reports."""

from __future__ import annotations

import ast, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from scripts import roundtrip as rt  # noqa: E402
from scripts import tense_matrix as tm  # noqa: E402
from scripts import tokenizer_compat as tc  # noqa: E402
from talklib import tokenizer

BANK = json.loads(tm.BANK_PATH.read_text(encoding="utf-8"))


def test_runtime_does_not_import_tiktoken():
    tree = ast.parse((ROOT / "SentenceCalibratedMosaic/sentence_calibrated_mosaic.py").read_text(encoding="utf-8"))
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
             for a in getattr(n, "names", [])} | {
        (n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not names & {"tiktoken", "tokenizers"}


def test_en_baselines_include_contractions():
    assert "we've seen" in tm.en_baselines("we have seen")
    assert "he's going" in tm.en_baselines("he is going")
    assert "I'll take" in tm.en_baselines("I will take")
    assert "they're doing" in tm.en_baselines("they are doing")


def test_english_ranking_preserves_byte_tie_break_and_strict_win():
    count = lambda _: 1
    assert tm.best_english("we have seen", count) == "we've seen"
    assert tm.beats_english("x", "we have seen", count)
    assert not tm.beats_english("we've seen", "we have seen", count)
    assert tm.utf8_size("é") == 2


def test_compat_does_not_rebuild_a_missing_bank(monkeypatch, tmp_path):
    import pytest

    monkeypatch.setattr(tc, "load_tokenizers", lambda: ({}, {}))
    monkeypatch.setattr(tm, "BANK_PATH", tmp_path / "missing.json")

    def forbidden():
        pytest.fail("compatibility reporting must not rebuild the canonical bank")

    monkeypatch.setattr(tm, "build", forbidden)
    with pytest.raises(FileNotFoundError):
        tc.compat()


def test_leading_space_scoring():
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    assert tm.o200k_tokens("zagen") == len(enc.encode(" zagen"))


def test_every_entry_prescored_and_beats_en_cheapest():
    for e in BANK["entries"]:
        assert e["scored_by"] == "o200k_base" and len(e["candidates"]) == 1
        src, to = e["from"][0], e["to"]
        en = min(tm.en_baselines(src), key=lambda f: (tm.o200k_tokens(f), len(f.encode())))
        assert (tm.o200k_tokens(to), len(to.encode())) < (tm.o200k_tokens(en), len(en.encode())), e["id"]


def test_agreement_metric_reported():
    r = tc.agreement()
    assert r["sample_n"] > 30 and r["matrix_n"] > 1000
    assert 0 <= r["sample_exact"] <= r["sample_n"] and 0 <= r["winner_flips"] <= r["cells_judged"]
    # regression floor (main before calibration: sample 15/37, matrix 798/3097, flips 100/1211;
    # calibrated: 25/37, 3091/3097, 0/1211); raise as estimate_tokens improves
    # matrix floor as a miss count: dropped cells shrink matrix_n, not accuracy
    assert r["sample_exact"] >= 25 and r["matrix_n"] - r["matrix_exact"] <= 7
    assert r["winner_flips"] == 0


def test_compat_report_matches_bank():
    d = tc.read_report()
    assert {r["id"] for r in d["cells"]} == {e["id"] for e in BANK["entries"]}
    assert d["beats_en_count"]["o200k_base"] == d["adopted"]
    for n, (repo, rev) in tokenizer.HF_TOKENIZERS.items():
        if n in d["tokenizers"]:
            assert d["tokenizers"][n] == {"kind": "hf", "repo": repo, "revision": rev}


def test_hf_tokenizers_optional_offline(monkeypatch, tmp_path):
    monkeypatch.setattr(tokenizer, "CACHE", tmp_path)

    def boom(*a, **k):
        raise OSError("offline")

    monkeypatch.setattr(tokenizer.urllib.request, "urlopen", boom)
    toks, skipped = tc.load_tokenizers()
    assert set(skipped) == set(tokenizer.HF_TOKENIZERS) and "o200k_base" in toks


def test_roundtrip_doc_up_to_date(capsys, monkeypatch):
    import hashlib
    import pytest

    expected = rt.impact_doc(rt.load())
    assert hashlib.sha256(expected.encode("utf-8")).hexdigest() == "786787966dcbf81203e7933ea63054344496da2d42896a255331222cd32e9da2"

    def forbidden(*args, **kwargs):
        pytest.fail("rendering a report must not run inference")

    monkeypatch.setattr(rt, "run", forbidden)
    assert rt.main(["--render-report"]) == 0
    assert capsys.readouterr().out == expected

def test_provider_preserves_two_framing_policies_and_invalid_measurements(monkeypatch):
    import pytest

    seen = []

    def loader(name, *, leading_space=True):
        seen.append((name, leading_space))
        return lambda text: True if text == "invalid" else len(text) + int(leading_space)

    monkeypatch.setattr(tokenizer, "tiktoken_counter", loader)
    mid, reason = tokenizer.load_counter("o200k_base")
    assert reason is None and mid("") == 0 and mid("ABC") == 4
    wire, reason = tokenizer.load_counter("o200k_base", exact_wire=True)
    assert reason is None and wire("") == 0 and wire("ABC") == 3
    assert seen == [("o200k_base", True), ("o200k_base", False)]
    for count in (mid, wire):
        with pytest.raises(ValueError, match="invalid token count"):
            count("invalid")



def test_required_and_optional_tokenizers_share_checked_loader(monkeypatch):
    import pytest

    def load(name, *, exact_wire=False):
        assert not exact_wire
        if name in tokenizer.TIKTOKEN:
            return len, None
        return None, "offline"

    monkeypatch.setattr(tokenizer, "load_counter", load)
    counters, skipped = tc.load_tokenizers()
    assert set(counters) == set(tokenizer.TIKTOKEN)
    assert skipped == dict.fromkeys(tokenizer.HF_TOKENIZERS, "offline")

    monkeypatch.setattr(tokenizer, "load_counter", lambda name: (None, "missing"))
    with pytest.raises(RuntimeError, match="required tokenizer o200k_base unavailable"):
        tc.load_tokenizers()


def test_invalid_warmup_is_unmeasured(monkeypatch):
    monkeypatch.setattr(tokenizer, "tiktoken_counter", lambda name: lambda text: True)
    count, reason = tokenizer.load_counter("o200k_base")
    assert count is None and "invalid token count" in reason


def test_literal_wire_counts_match_reference_on_mixed_strings():
    import tiktoken

    texts = ("", "東京ABC🧬 café", "e\u0301\r\n", "<|endoftext|>", '{"日本語":"ABC🧬"}')
    for name in tokenizer.TIKTOKEN:
        reference = tiktoken.get_encoding(name)
        count = tokenizer.tiktoken_counter(name, leading_space=False)
        assert [count(text) for text in texts] == [len(reference.encode_ordinary(text)) for text in texts]
    from talklib import paragraph_roundtrip
    assert [paragraph_roundtrip.o200k(text) for text in texts] == [
        len(tiktoken.get_encoding("o200k_base").encode_ordinary(text)) for text in texts
    ]


def test_native_reports_render_offline_without_scoring(monkeypatch, tmp_path, capsys):
    """Both canonical reports retain every value and the existing Markdown projections."""
    import subprocess
    import sys
    import pytest
    from shared import json_structure

    codec = json_structure()
    for module, path_attr, renderer in (
        (tm, "REPORT_PATH", lambda report: tm._markdown(report["cells"])),
        (tc, "COMPAT_REPORT", tc.compat_md),
    ):
        source = getattr(module, path_attr)
        original = source.read_bytes()
        report = module.read_report()
        assert codec.dump_toon(report).encode("utf-8") == original
        assert codec.parse_json(json.dumps(report, ensure_ascii=False)) == report

        def forbidden(*args, **kwargs):
            pytest.fail("rendering a saved report must not measure or rebuild")

        monkeypatch.setattr(tm, "build", forbidden)
        monkeypatch.setattr(tc, "compat", forbidden)
        monkeypatch.setattr(tc, "agreement", forbidden)
        assert module.main(["--render-report"]) == 0
        expected = renderer(report)
        assert capsys.readouterr().out == expected
        cli = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-X", "utf8",
             str(ROOT / "scripts" / (module.__name__.split(".")[-1] + ".py")), "--render-report"],
            cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", check=True,
        )
        assert cli.stdout == expected
        assert source.read_bytes() == original

        bad = tmp_path / source.name
        monkeypatch.setattr(module, path_attr, bad)
        for malformed in (b"cells[2]: a\n", b"cells[1]: a\ncells[1]: b\n"):
            bad.write_bytes(malformed)
            with pytest.raises(ValueError):
                module.read_report()
        monkeypatch.setattr(module, path_attr, source)
